"""Repair visit command line. Global switches go before the command."""

import asyncio
import os
import sqlite3
import sys

import psycopg
import typer
from rich.console import Console
from rich.table import Table

from app.cases import CASES, play
from app.config import ROOT, SLOTS, tomorrow
from app.db.mongo import retry
from app.db.postgres import Database
from app.db.seed import seed as reset
from app.graph import run
from app.llm import Models
from app.offline import FakeModel
from app.services.telephony_sim import Phone
from app.setup import doctor, setup

cli = typer.Typer(
    no_args_is_help=True,
    pretty_exceptions_enable=False,
    help="VisitPilot AI • simulated repair calls. Put --offline or --fixture before the command.",
)
cli.command()(setup)
cli.command()(doctor)
console = Console()


@cli.callback()
def options(
    offline: bool = typer.Option(
        False, help="Isolated SQLite, JSONL and fixture language model."
    ),
    fixture: bool = typer.Option(
        False, help="PostgreSQL and MongoDB with fixture language model."
    ),
):
    global db, models
    db = Database(offline)
    models = FakeModel() if offline or fixture else Models()


def require_model():
    if (
        isinstance(models, Models)
        and not models.providers
        and os.getenv("SIMULATE_LLM_FAILURE") != "1"
    ):
        raise ValueError(
            "Run setup for live extraction or use --offline or --fixture before the command."
        )


@cli.command()
def seed():
    """Reset the mock schedule and open queue for tomorrow."""
    print(f"{tomorrow()} • {reset(db)} visits, 3 technicians, 4 waiting")


def show(s):
    print(s["visit_id"], s["action"], " • ".join(s["reasons"]))
    if s.get("__interrupt__"):
        print("Review", s["priority"], s["__interrupt__"][0].value["id"])


@cli.command()
def call(visit: str):
    """Simulate one interactive call. Empty keypad input means no answer."""
    show(run(db, Phone(), models, visit.upper()))


@cli.command()
def run_day():
    """Run the ten scripts on the same current schedule, without resetting."""
    for n, c in CASES.items():
        show(run(db, Phone(c, True), models, c["visit"], n))
    schedule()


@cli.command()
def run_case(number: int):
    """Reset mock data and show a scripted call, including any paused handoff."""
    require_model()
    ok, result, s = play(db, models, number, True)
    show(s)
    print("PASS" if ok else "FAIL", result)
    if not ok:
        raise typer.Exit(1)


@cli.command()
def run_cases():
    """Run all ten checks, resetting the mock schedule before each case."""
    require_model()
    mock = isinstance(models, FakeModel)
    mode = "Fixture model" if mock else "Live model"
    store = "SQLite + JSONL" if db.offline else "PostgreSQL + MongoDB"
    report = [
        f"# {mode} results",
        "",
        f"{store} · simulated visits for {tomorrow()}",
        "",
        "| Case | Expected | Observed | Result |",
        "|---|---|---|---|",
    ]
    passed = 0
    for n, c in CASES.items():
        ok, actual, _ = play(db, models, n)
        passed += ok
        verdict = "PASS" if ok else "FAIL"
        print(f"{n:02}  {verdict}  {actual}")
        report.append(f"| {n} | {c['expected']} | {actual.replace('|', '/')} | {verdict} |")
    print(f"{passed}/{len(CASES)} passed")
    name = (
        "offline_results.md"
        if db.offline
        else "fixture_results.md"
        if mock
        else "test_results.md"
    )
    (ROOT / "docs" / name).write_text("\n".join(report) + "\n", encoding="utf8")
    if passed != len(CASES):
        raise typer.Exit(1)


@cli.command()
def schedule():
    """Separate safe dispatch from visits that still need review."""
    rows = db.schedule()
    print("VisitPilot AI • Repair visits •", tomorrow(), "IST")
    for status, title in [
        ("confirmed", "Confirmed / dispatch"),
        ("held", "Held / review first"),
    ]:
        items = [r for r in rows if r["status"] == status]
        table = Table(
            title=f"{title}  ({len(items)})",
            title_justify="left",
            header_style="bold cyan",
        )
        for col in ["Tech", "Time", "Visit", "Customer", "Appliance", "Reason"]:
            table.add_column(col)
        for r in items:
            table.add_row(
                r["technician"],
                SLOTS[r["slot"]],
                r["visit_id"],
                r["customer"],
                r["appliance"],
                r["reason"],
            )
        console.print(table)


@cli.command()
def handoffs():
    """List open reviews, urgent first."""
    rows = db.rows(
        "SELECT * FROM handoffs WHERE resolution IS NULL ORDER BY priority DESC,created_at"
    )
    for r in rows:
        print(r["priority"], r["id"], r["reason"])
    if not rows:
        print("No open handoffs.")


@cli.command()
def resolve(
    id: str,
    decision: str = typer.Option(
        "",
        help="Record an operator disposition. Never dispatches a held visit automatically.",
    ),
):
    """Resume a paused conversation and record the human outcome."""
    rows = db.rows("SELECT * FROM handoffs WHERE id=? AND resolution IS NULL", id)
    if not rows:
        raise ValueError("No open handoff with this ID")
    r = rows[0]
    print(r["visit_id"], r["priority"], r["reason"])
    note = decision.strip() or typer.prompt("Operator decision").strip()
    if not note:
        raise ValueError("Enter a decision")
    result = run(db, Phone({}), models, r["visit_id"], resume=(r["run_id"], note))
    print("Recorded", result["resolution"])


@cli.command()
def retry_logs():
    """Replay deferred MongoDB events while the simulator is idle."""
    print("Replayed", retry(db))


async def trace_links(client, project, run_ids):
    """A freshly uploaded run can take a few seconds to become available."""
    from uuid import UUID

    async def lookup(run_id):
        rid = str(UUID(run_id))
        for delay in (0, 1, 2, 4):
            if delay:
                await asyncio.sleep(delay)
            try:
                result = await client.runs.get_url(
                    rid, project_id=str(project.id), trace_id=rid, timeout=10
                )
                if result.url:
                    return result.url
            except Exception as exc:
                if getattr(exc, "status_code", None) in (400, 401, 403):
                    break
        return None

    return await asyncio.gather(*(lookup(rid) for rid in run_ids))


@cli.command()
def traces():
    """Capture real V09 and deliberate failure traces. Prints private links only."""
    from langchain_core.tracers.langchain import wait_for_all_tracers
    from langsmith import Client

    from app.config import setting

    require_model()
    if (
        isinstance(models, FakeModel)
        or not setting("LANGSMITH_API_KEY")
        or setting("LANGSMITH_TRACING").lower() != "true"
    ):
        raise ValueError("Run setup with a model and LangSmith key before capturing traces.")
    client = Client()
    captured = {}
    for failure in (False, True):
        os.environ["SIMULATE_LLM_FAILURE"] = str(int(failure))
        ok, _, s = play(db, models, 9, True)
        if (not failure and not ok) or (failure and not s.get("__interrupt__")):
            raise ValueError("Unexpected trace outcome. Check doctor and the case output.")
        wait_for_all_tracers()
        label = "Deliberate failure" if failure else "Success"
        captured[label] = s["run_id"]
        print(label, s["run_id"])
    project = next(client.list_projects(name=setting("LANGSMITH_PROJECT"), limit=1), None)
    if not project:
        raise ValueError("Trace project unavailable. Check the workspace and run IDs.")
    urls = asyncio.run(trace_links(client, project, captured.values()))
    for label, url in zip(captured, urls, strict=True):
        print(label, url or f"Link pending for {captured[label]}")
    if not all(urls):
        raise typer.Exit(1)


@cli.command()
def search(question: str):
    """Inspect local MiniLM and Chroma evidence without a provider key."""
    from app.services.rag import retrieve

    hits = retrieve(question)
    for key, answer in hits.items():
        print(key, "•", answer)
    if not hits:
        print("No matching evidence.")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf8")
    try:
        cli()
    except (sqlite3.Error, psycopg.Error):
        print(
            "Storage unavailable or unseeded. Check doctor, then seed the demo database.",
            file=sys.stderr,
        )
        sys.exit(1)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
