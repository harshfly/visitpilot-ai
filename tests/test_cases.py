import pytest

from app.cases import play
from app.graph import run
from app.offline import FakeModel
from app.services.rag import UNKNOWN, answer
from app.services.telephony_sim import Phone


@pytest.mark.parametrize("n", range(1, 11))
def test_case(db, n):
    ok, result, s = play(db, FakeModel(), n)
    assert ok, (result, s["turns"])


def test_resume(db):
    _, _, s = play(db, FakeModel(), 6)
    result = run(
        db,
        Phone({}),
        FakeModel(),
        "V06",
        resume=(s["run_id"], "Escalated to supervisor"),
    )
    assert result["resolution"] == "Escalated to supervisor"
    assert len(db.rows("SELECT * FROM handoffs WHERE resolved_at IS NOT NULL")) == 1
    assert len(db.rows("SELECT * FROM call_responses")) == 1


def test_failure(db, monkeypatch):
    monkeypatch.setenv("SIMULATE_LLM_FAILURE", "1")
    _, _, s = play(db, FakeModel(), 9)
    assert s["needs_human"] and db.visit("V09")["booking"] == "held"


def test_unknown(db):
    s = run(db, Phone(dict(keys=["1"], replies=["Is the moon green?"])), FakeModel(), "V02")
    assert s["needs_human"] and {"agent": UNKNOWN} in s["turns"]


def test_known(db):
    assert "30 days" in answer("Service warranty?", FakeModel(), offline=True)[0]
    s = run(
        db,
        Phone(
            dict(
                keys=["1"],
                replies=["Service warranty?", "AC not cooling, near SBI, 9 to 11"],
            )
        ),
        FakeModel(),
        "V01",
    )
    assert s["action"] == "confirmed"


def test_override(db):
    s = run(
        db,
        Phone(dict(keys=["1"], replies=["Cancel kar do"], offers=["2"])),
        FakeModel(),
        "V01",
    )
    assert s["action"] == "cancelled"


def test_decline(db):
    s = run(
        db,
        Phone(dict(keys=["3"], replies=["2 to 4 instead", "No thanks"])),
        FakeModel(),
        "V01",
    )
    assert s["needs_human"] and db.visit("V01")["slot"] == "S1"
