import getpass
import os
import subprocess
import tempfile
from uuid import UUID

import httpx
import typer
from dotenv import set_key
from langsmith import tracing_context

from app.config import DEFAULTS, ROOT, setting
from app.db.mongo import mongo
from app.db.postgres import Database
from app.llm import PROVIDERS, Provider, candidates, configured, status

SMITH_REGIONS = {
    prefix + "smith.langchain.com": "https://" + prefix + "api.smith.langchain.com"
    for prefix in ("", "eu.", "apac.", "aws.")
}


class SmithCheckError(Exception):
    """Fixed diagnostic text, never a raw provider response or credential."""


def smith(key, endpoint=None, workspace=None):
    endpoint = (
        endpoint or setting("LANGSMITH_ENDPOINT") or SMITH_REGIONS["smith.langchain.com"]
    ).rstrip("/")
    if endpoint not in SMITH_REGIONS.values():
        raise SmithCheckError("Select the LangSmith site matching your browser address.")
    if key.startswith("lsv2_tr_"):
        raise SmithCheckError(
            "Tracing Only cannot read runs. Use a Personal Access Token for trace links."
        )
    if not key.isascii() or not key.isprintable() or any(c in key for c in " =\"'"):
        raise SmithCheckError(
            "Paste the key alone, without quotes, spaces or a variable name."
        )
    workspace = setting("LANGSMITH_WORKSPACE_ID") if workspace is None else workspace.strip()
    headers = {"x-api-key": key}
    if workspace:
        try:
            workspace = str(UUID(workspace))
        except ValueError:
            raise SmithCheckError(
                "Use the Workspace ID from Settings → General or leave it blank."
            ) from None
        headers["x-tenant-id"] = workspace
    # The SDK wraps some HTTP errors. Check the same project-list endpoint
    # directly so we can explain status codes without exposing the response.
    try:
        response = httpx.get(
            endpoint + "/sessions",
            params={"limit": 1},
            headers=headers,
            timeout=15,
            follow_redirects=False,
        )
    except httpx.TimeoutException:
        raise SmithCheckError(
            "LangSmith timed out. Check your connection and retry."
        ) from None
    except httpx.RequestError:
        raise SmithCheckError(
            "Cannot connect to LangSmith. Check the site and network."
        ) from None
    code = response.status_code
    if code != 200:
        hint = {
            400: "Check the site and Workspace ID under Settings → General.",
            401: "Check the site and paste a complete, active Personal Access Token.",
            403: "Check the site, workspace access and permission to read projects.",
            404: "Check the LangSmith site and Workspace ID.",
            422: "Check the Workspace ID or clear it for the default workspace.",
            429: "Too many requests. Wait a minute and retry.",
        }.get(
            code,
            "LangSmith service unavailable. Retry later."
            if code >= 500
            else "Check the selected LangSmith site.",
        )
        raise SmithCheckError(f"LangSmith {code} — {hint}")
    if "application/json" not in response.headers.get("content-type", ""):
        raise SmithCheckError("Unexpected response. Check your network or sign-in portal.")
    return {"LANGSMITH_ENDPOINT": endpoint, "LANGSMITH_WORKSPACE_ID": workspace}


def choose(provider, key):
    if provider == "LANGSMITH":
        smith(key)
        return ""
    error = ValueError("No eligible model")
    for model in candidates(provider, key):
        try:
            Provider(provider, model, key).probe()
            return model
        except Exception as e:
            error = e
            if status(e) in (401, 403, 429):
                break
    raise error


def describe(exc):
    if isinstance(exc, SmithCheckError):
        return str(exc)
    code = status(exc)
    reason = {
        401: "invalid credentials",
        403: "access denied",
        429: "quota exceeded",
        400: "invalid request",
        404: "model or endpoint unavailable",
    }.get(code, type(exc).__name__)
    return f"{code or ''} {reason}".strip()


def save(values):
    dest = ROOT / ".env"
    with tempfile.NamedTemporaryFile(dir=ROOT, delete=False) as tmp:
        if dest.exists():
            tmp.write(dest.read_bytes())
    try:
        for key, value in values.items():
            set_key(tmp.name, key, value)
        os.chmod(tmp.name, 0o600)
        if os.name == "nt":
            who = subprocess.check_output(["whoami"], text=True).strip()
            subprocess.run(
                ["icacls", tmp.name, "/inheritance:r", "/grant:r", who + ":F"],
                check=True,
                stdout=subprocess.DEVNULL,
            )
        os.replace(tmp.name, dest)
    finally:
        if os.path.exists(tmp.name):
            os.unlink(tmp.name)


def setup():
    """Discover and verify model providers with hidden API key prompts."""
    print(
        "Use free-tier Google and Groq accounts. Their model lists cannot verify your billing plan. Enter skips a provider."
    )
    values = {k: setting(k) for k in DEFAULTS if k not in ("SIMULATE_LLM_FAILURE",)}
    with tracing_context(enabled=False):
        for p, (label, url, *_) in {
            **PROVIDERS,
            "LANGSMITH": ("LangSmith", "https://smith.langchain.com"),
        }.items():
            print(label, url)
            while True:
                key = getpass.getpass(label + " API key (Enter to skip): ").strip()
                if not key:
                    values[p + "_API_KEY"] = ""
                    if p != "LANGSMITH":
                        values[p + "_MODEL"] = ""
                    break
                try:
                    model = choose(p, key)
                except Exception as e:
                    print(label, describe(e), "Retry or press Enter.")
                    continue
                values[p + "_API_KEY"] = key
                if model:
                    values[p + "_MODEL"] = model
                print(label, "verified", model)
                break
    if not any(values[p + "_API_KEY"] for p in PROVIDERS):
        raise typer.BadParameter("One model key is required. Nothing saved.")
    values["LANGSMITH_TRACING"] = "true" if values["LANGSMITH_API_KEY"] else "false"
    save(values)
    print("Saved .env")


def doctor():
    """Test configured providers, databases, the Docker engine and tracing."""
    failed = []

    def check(label, fn, fix):
        try:
            fn()
        except Exception as e:
            failed.append(label)
            print("FAIL", label, describe(e), "-", fix)
        else:
            print("OK", label)

    check(
        "Docker",
        lambda: subprocess.run(["docker", "info"], timeout=8, capture_output=True, check=True),
        "Start Docker Desktop or use native databases.",
    )
    check(
        "Postgres",
        lambda: Database().rows("SELECT 1"),
        "Check POSTGRES_DSN or run docker compose up -d",
    )
    check(
        "MongoDB",
        lambda: mongo().command("ping"),
        "Check MONGO_URI or run docker compose up -d",
    )
    with tracing_context(enabled=False):
        if not configured():
            print("FAIL No provider configured. Run setup.")
            failed.append("keys")
        for p in configured():
            check(
                p.name + " " + p.model,
                p.probe,
                "Run setup to rediscover a working model.",
            )
        if setting("LANGSMITH_API_KEY") and setting("LANGSMITH_TRACING").lower() == "true":
            check(
                "LangSmith",
                lambda: smith(setting("LANGSMITH_API_KEY")),
                "Verify the LangSmith key.",
            )
        else:
            print("FAIL LangSmith disabled. Run setup for traces.")
            failed.append("tracing")
    if failed:
        raise typer.Exit(1)
