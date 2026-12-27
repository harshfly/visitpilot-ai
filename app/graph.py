import os
from functools import partial
from uuid import UUID, uuid4

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command
from langsmith import tracing_context

from app.agents.calling import calling, waitlist
from app.agents.decision import decide
from app.agents.detail import detail, faq
from app.agents.handoff import handoff
from app.config import setting, tomorrow
from app.db.mongo import log
from app.state import State


def load_visit(s, db):
    v = db.visit(s["visit_id"])
    v["visit_date"] = str(v["visit_date"])
    s.update(visit=v, customer_id=v["customer_id"], language=v["language"], route="calling")
    if (
        v["do_not_call"]
        or not v["slot"]
        or v["visit_date"] != tomorrow()
        or v["status"] != "booked"
    ):
        reason = (
            "Do not call" if v["do_not_call"] else "No active unprocessed booking for tomorrow"
        )
        s.update(route="end", action="skipped", reasons=[reason])
        log(
            db,
            s,
            "decision_logs",
            agent="calling",
            action="skipped",
            reason=reason,
            needs_human=False,
            priority="normal",
        )
    return s


def finish(s, db):
    log(db, s, "transcripts", turns=s["turns"], customer_id=s["customer_id"])
    return s


def build(db, phone, models, checkpointer):
    g = StateGraph(State)
    for name, fn, args in [
        ("load_visit", load_visit, {}),
        ("calling", calling, dict(phone=phone)),
        ("detail", detail, dict(phone=phone, models=models)),
        ("faq", faq, dict(phone=phone, models=models)),
        ("decision", decide, dict(phone=phone)),
        ("waitlist", waitlist, dict(phone=phone)),
        ("finish", finish, {}),
        ("human_handoff", handoff, {}),
    ]:
        g.add_node(name, partial(fn, db=db, **args))
    g.add_edge(START, "load_visit")
    for src, dests in {
        "load_visit": ["calling", "end"],
        "calling": ["calling", "detail", "decision"],
        "detail": ["detail", "faq", "decision"],
        "faq": ["detail", "decision"],
        "decision": ["detail", "waitlist", "finish"],
    }.items():
        g.add_conditional_edges(
            src, lambda s: s["route"], {k: END if k == "end" else k for k in dests}
        )
    g.add_edge("waitlist", "finish")
    g.add_conditional_edges(
        "finish", lambda s: s["needs_human"], {True: "human_handoff", False: END}
    )
    g.add_edge("human_handoff", END)
    return g.compile(checkpointer=checkpointer)


def run(db, phone, models, vid, case=None, resume=None):
    run_id = resume[0] if resume else uuid4().hex
    thread = run_id + "-" + vid
    cfg = {
        "configurable": {"thread_id": thread},
        "tags": [vid, "case-" + str(case or "manual")],
        "run_name": "Repair visit " + vid,
        "recursion_limit": 64,
    }
    initial = State(
        visit_id=vid,
        run_id=run_id,
        turns=[],
        attempts=0,
        wrong_keys=0,
        priority="normal",
        needs_human=False,
        details={},
        clarify_count={},
        offered=[],
        reasons=[],
        freed_slot=None,
    )
    request = Command(resume=resume[1]) if resume else initial
    enabled = (
        not db.offline
        and not getattr(models, "fixture", False)
        and setting("LANGSMITH_TRACING").lower() == "true"
        and bool(setting("LANGSMITH_API_KEY"))
    )
    if enabled and not resume:
        cfg["run_id"] = UUID(run_id)
        if os.getenv("SIMULATE_LLM_FAILURE") == "1":
            cfg["tags"].append("deliberate-failure")
    with (
        tracing_context(enabled=enabled),
        SqliteSaver.from_conn_string(str(db.folder / "graph.sqlite")) as cp,
    ):
        graph = build(db, phone, models, cp)
        if resume and not graph.get_state(cfg).next:
            raise ValueError("No pending checkpoint for this visit")
        return graph.invoke(request, cfg)
