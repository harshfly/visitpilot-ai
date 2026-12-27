"""Conversations that cross agent boundaries or span multiple replies."""

from app.graph import run
from app.offline import FakeModel
from app.services.telephony_sim import Phone


def test_one_detail_per_turn(db):
    phone = Phone({"keys": ["1"], "replies": ["AC is leaking", "near SBI bank", "9 to 11"]})
    s = run(db, phone, FakeModel(), "V01")
    assert s["action"] == "confirmed"
    assert db.visit("V01")["landmark"] == "near SBI bank"
    assert s["clarify_count"] == {"landmark": 1, "preferred_slot": 1}
    prompts = [t["agent"] for t in s["turns"] if t.get("agent", "").startswith("Please share")]
    assert prompts[1:] == [
        "Please share nearby landmark.",
        "Please share preferred time slot.",
    ]


def test_confirmation_can_change_to_cancellation_after_an_faq(db):
    phone = Phone({"keys": ["1"], "replies": ["What is the warranty?", "Cancel kar do"]})
    s = run(db, phone, FakeModel(), "V01")
    assert s["action"] == "cancelled"
    assert s["freed_slot"]["slot"] == "S1"


def test_no_waitlist_acceptance_keeps_slot_free(db):
    phone = Phone({"keys": ["2"], "offers": ["2", "", "7"]})
    result = run(db, phone, FakeModel(), "V10")
    assert result["action"] == "cancelled"
    assert len(db.schedule()) == 9
    assert [
        r["outcome"]
        for r in db.rows(
            "SELECT outcome FROM call_responses WHERE visit_id='V10' ORDER BY created_at"
        )
    ] == ["cancel", "declined", "no_answer", "wrong_key"]
    assert db.rows("SELECT id FROM waiting_list WHERE status='booked'") == []


def test_known_details_survive_a_question(db):
    phone = Phone(
        {
            "keys": ["1"],
            "replies": ["AC is leaking", "What is the warranty?", "near SBI bank", "9 to 11"],
        }
    )
    s = run(db, phone, FakeModel(), "V01")
    assert s["action"] == "confirmed"
    assert db.visit("V01")["problem"] == "leaking"
    assert s["clarify_count"] == {"landmark": 1, "preferred_slot": 1}
