from app.agents.calling import RESPONSES
from app.agents.detail import local, missing, offer
from app.db.mongo import log
from app.services.rules import SAFETY
from app.services.scheduler import Conflict, available, update


def decide(s, db, phone):
    intent = s["intent"]
    v = s["visit"]
    d = s["details"]
    status = "pending_human"
    why = s.get("error") or "Incomplete details"
    slot = None
    if intent == "opt_out":
        why = "Customer requested no further calls"
    elif intent == "danger":
        s["priority"] = "urgent"
        why = "Customer reports a safety hazard: " + s["turns"][-1]["customer"][:120].replace(
            "\n", " "
        )
        phone.say(s, SAFETY)
        if s["language"] != "en":
            phone.say(
                s,
                "उपकरण का इस्तेमाल बंद करें। सुरक्षित हो तो बंद कर प्लग निकालें। आग या भारी धुएँ में बाहर जाएँ और आपात सेवा को कॉल करें।",
            )
    elif intent == "cancel":
        status, why = "cancelled", "Customer cancelled the visit"
    elif intent == "not_home":
        status, why = "needs_reschedule", "Customer away. Arrange another date."
    elif not missing(s) and (not s.get("error") or why == "Repair price requires diagnosis"):
        slot = d["preferred_slot"]
        if intent in ("confirm", "reschedule"):
            status = "confirmed"
            if not s.get("error"):
                why = (
                    "Confirmed with details"
                    if slot == v["slot"]
                    else "Accepted new slot " + slot
                )
    try:
        s["freed_slot"] = update(db, v, status, why, d, slot, opt_out=intent == "opt_out")
    except Conflict as exc:
        if str(exc).startswith("Slot") and not s["clarify_count"].get("alternative"):
            offer(s, available(db, v["visit_date"]))
            if s["route"] == "detail":
                return s
        why = str(exc) + ". Review current schedule."
        status = "conflict"
    if status == "conflict" and intent == "opt_out":
        # Consent still applies even if the booking was updated by another writer.
        with db.tx() as t:
            t.execute("UPDATE customers SET do_not_call=true WHERE id=?", s["customer_id"])
        why = "Customer opted out during a concurrent change. Verify booking."
    s["needs_human"] = status not in ("confirmed", "cancelled") or bool(s.get("error"))
    s["action"] = status
    s["decision_reason"] = why
    s["reasons"].append(why)
    if status == "cancelled":
        phone.say(s, RESPONSES["2"][1])
    elif status == "confirmed":
        phone.say(
            s,
            local(s, "Visit confirmed.", "आपकी विज़िट पक्की है।", "Visit confirm ho gayi.")
            + " "
            + slot,
        )
    elif intent not in ("danger", "opt_out", "wrong_key", "no_answer") and not s.get(
        "answered"
    ):
        phone.say(
            s,
            local(
                s,
                "A team member will help you.",
                "हमारी टीम आपकी मदद करेगी।",
                "Team aapki help karegi.",
            ),
        )
    log(
        db,
        s,
        "decision_logs",
        agent="decision",
        action="handoff" if s["needs_human"] else status,
        reason=why,
        needs_human=s["needs_human"],
        priority=s["priority"],
        reasons=s["reasons"],
    )
    s["route"] = "waitlist" if s["freed_slot"] else "finish"
    return s
