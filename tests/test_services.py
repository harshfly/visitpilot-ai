import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pymongo.errors import AutoReconnect

from app import llm, setup
from app.db import mongo
from app.graph import run
from app.llm import Models, Provider, Unavailable
from app.offline import FakeModel
from app.services import rag, scheduler
from app.services.telephony_sim import Phone
from app.state import Answer


def test_rate_limit_fallback(monkeypatch):
    monkeypatch.setattr(llm.time, "sleep", Mock())
    monkeypatch.setenv("SIMULATE_LLM_FAILURE", "0")
    first = Provider("GOOGLE", "model1", "fixture")
    second = Provider("GROQ", "model2", "fixture")
    error = Exception("quota")
    error.status_code = 429
    first.invoke = Mock(side_effect=error)
    second.invoke = Mock(return_value=FakeModel().extract(llm.SAMPLE))
    m = Models()
    m.providers = [first, second]
    assert m.extract(llm.SAMPLE).preferred_slot == "S2"
    assert first.invoke.call_count == 2 and m.used == ("GROQ", "model2")


def test_invalid_output(monkeypatch):
    monkeypatch.setattr(llm.time, "sleep", Mock())
    monkeypatch.setenv("SIMULATE_LLM_FAILURE", "0")
    provider = Provider("GOOGLE", "fixture", "not-a-key")
    provider.invoke = Mock(side_effect=ValueError("bad JSON"))
    m = Models()
    m.providers = [provider]
    with pytest.raises(Unavailable, match="twice"):
        m.extract("hello")
    assert provider.invoke.call_count == 2


def test_simulated_failure_skips_all_providers(monkeypatch):
    monkeypatch.setenv("SIMULATE_LLM_FAILURE", "1")
    m = Models()
    p = Mock()
    m.providers = [p]
    with pytest.raises(Unavailable, match="Deliberate"):
        m.extract("hello")
    p.invoke.assert_not_called()


def test_untrusted_answer(monkeypatch):
    monkeypatch.setattr(
        rag, "retrieve", lambda q: {"warranty": "Service warranty is 30 days."}
    )
    models = Mock()
    for ids, text in [(["made-up"], "30 days"), (["warranty"], "90 days")]:
        models.answer.return_value = Answer(found=True, answer=text, source_ids=ids)
        assert rag.answer("Warranty?", models) == (rag.UNKNOWN, [], True)
    models.answer.return_value = Answer(found=True, answer="30 days", source_ids=["warranty"])
    assert rag.answer("Warranty?", models) == ("30 days", ["warranty"], False)


def test_failed_mongo_write_is_replayable(monkeypatch, tmp_path):
    db = SimpleNamespace(offline=False, folder=tmp_path)
    table = Mock()
    table.insert_one.side_effect = AutoReconnect()
    monkeypatch.setattr(mongo, "mongo", lambda: {"decision_logs": table})
    mongo.log(db, dict(run_id="fixture", visit_id="V01"), "decision_logs", action="confirmed")
    path = tmp_path / "retry.jsonl"
    _, doc = json.loads(path.read_text())
    assert mongo.retry(db) == 1
    table.replace_one.assert_called_once_with({"_id": doc["_id"]}, doc, upsert=True)
    assert not path.exists()


def test_waitlist_consent(db):
    with db.tx() as t:
        t.execute("UPDATE customers SET do_not_call=true WHERE id='CW01'")
    assert [r["id"] for r in scheduler.waiting(db, "S3")] == ["W02", "W03"]


@pytest.mark.parametrize(
    "text", ["मुझे दोबारा कॉल मत करना", "Microwave se jalne ki badbu aa rahi hai"]
)
def test_guard_never_waits_for_model(db, text):
    model = FakeModel()
    model.extract = Mock(side_effect=AssertionError)
    s = run(db, Phone({"keys": ["1"], "replies": [text]}), model, "V09")
    assert s["needs_human"] and s["priority"] == ("urgent" if "badbu" in text else "normal")
    model.extract.assert_not_called()


def test_no_key_in_errors_or_repr():
    secret = "example-private-value"
    assert secret not in setup.describe(ValueError(secret))
    assert secret not in repr(Provider("GROQ", "fixture", secret))


def test_provider_discovery(monkeypatch):
    resp = Mock()
    resp.json.return_value = {
        "data": [
            {"id": "demo:free", "pricing": {"prompt": "0", "completion": "0"}},
            {"id": "paid", "pricing": {"prompt": "2", "completion": "2"}},
        ]
    }
    monkeypatch.setattr(llm.httpx, "get", Mock(return_value=resp))
    assert llm.candidates("OPENROUTER", "fake") == ["demo:free"]


def test_setup_file(monkeypatch, tmp_path):
    monkeypatch.setattr(setup, "ROOT", tmp_path)
    setup.save({"GROQ_API_KEY": "fixture-value"})
    assert "fixture-value" in (tmp_path / ".env").read_text()


def test_seed_rejects_non_demo(db):
    from app.db.seed import seed

    with db.tx() as t:
        t.execute("UPDATE customers SET phone='outside-simulator' WHERE id='C01'")
    try:
        with pytest.raises(ValueError, match="non-demo"):
            seed(db)
    finally:
        with db.tx() as t:
            t.execute("UPDATE customers SET phone='SIM-001' WHERE id='C01'")


@pytest.mark.parametrize("code", [400, 401, 403, 429, 503])
def test_langsmith_error_is_actionable_and_private(monkeypatch, code):
    response = Mock(status_code=code, text="sensitive error context")
    monkeypatch.setattr(setup.httpx, "get", Mock(return_value=response))
    with pytest.raises(setup.SmithCheckError) as error:
        setup.smith("test-secret", workspace="")
    message = setup.describe(error.value)
    assert str(code) in message and "sensitive" not in message and "test-secret" not in message


def test_langsmith_region_workspace(monkeypatch):
    fetch = Mock(
        return_value=Mock(status_code=200, headers={"content-type": "application/json"})
    )
    monkeypatch.setattr(setup.httpx, "get", fetch)
    endpoint = "https://eu.api.smith.langchain.com"
    workspace = "327b794d-fc7d-4dba-8431-122ef7da168e"
    values = setup.smith("test-secret", endpoint, workspace)
    assert values == {"LANGSMITH_ENDPOINT": endpoint, "LANGSMITH_WORKSPACE_ID": workspace}
    assert fetch.call_args.args[0] == endpoint + "/sessions"
    assert fetch.call_args.kwargs["headers"]["x-tenant-id"] == workspace
    assert not fetch.call_args.kwargs["follow_redirects"]


def test_langsmith_validation_before_network(monkeypatch):
    fetch = Mock()
    monkeypatch.setattr(setup.httpx, "get", fetch)
    with pytest.raises(setup.SmithCheckError, match="Personal Access Token"):
        setup.smith("lsv2_tr_example")
    with pytest.raises(setup.SmithCheckError, match="Workspace ID"):
        setup.smith("test-secret", workspace="not a workspace")
    with pytest.raises(setup.SmithCheckError, match="site"):
        setup.smith("test-secret", endpoint="https://example.org")
    fetch.assert_not_called()


def test_trace_lookup_retries_when_ingestion_is_delayed(monkeypatch):
    import asyncio
    from unittest.mock import AsyncMock
    from uuid import uuid4

    from app.cli import trace_links

    rid = uuid4()
    project = SimpleNamespace(id=uuid4())
    lookup = AsyncMock(side_effect=[TimeoutError(), SimpleNamespace(url="private-link")])
    client = SimpleNamespace(runs=SimpleNamespace(get_url=lookup))
    monkeypatch.setattr(asyncio, "sleep", AsyncMock())
    assert asyncio.run(trace_links(client, project, [rid.hex])) == ["private-link"]
    assert lookup.await_count == 2
    lookup.assert_awaited_with(
        str(rid), project_id=str(project.id), trace_id=str(rid), timeout=10
    )
