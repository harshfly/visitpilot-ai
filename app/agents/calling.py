from app.db.mongo import log
from app.services.scheduler import book, waiting

MENU = "Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule."
RESPONSES = {
    "1": ("confirm", "Thank you. I need a few details."),
    "2": ("cancel", "Your visit is cancelled. Thank you for telling us."),
    "3": ("reschedule", "Sure, let us find another time."),
}


def calling(s, db, phone):
    key = phone.ask(s, MENU, "keys")
    s["attempts"] += 1
    outcome, message = RESPONSES.get(key, ("wrong_key" if key else "no_answer", ""))
    db.response(s["run_id"], s["customer_id"], s["visit_id"], s["attempts"], key, outcome)
    s.update(key=key, intent=outcome)
    if message:
        if key != "2":
            phone.say(s, message)
        s.update(route="decision" if key == "2" else "detail")
    else:
        s["wrong_keys"] += bool(key)
        s["reasons"].append(f"Attempt {s['attempts']}: {outcome}")
        exhausted = s["attempts"] >= 3 or s["attempts"] - s["wrong_keys"] >= 2
        s["route"] = "decision" if exhausted else "calling"
        if exhausted:
            s["error"] = "Retry limit reached: " + outcome
    return s


def waitlist(s, db, phone):
    freed = s["freed_slot"]
    why = "No acceptance. Slot remains free."
    for w in waiting(db, freed["slot"]):
        phone.say(s, f"{w['id']} • {freed['slot']} is available.")
        key = phone.ask(s, "Press 1 to accept, 2 to decline", "offers")
        outcome = {"1": "accepted", "2": "declined"}.get(
            key, "wrong_key" if key else "no_answer"
        )
        db.response(s["run_id"], w["customer_id"], s["visit_id"], 1, key, outcome)
        s["reasons"].append(w["id"] + " " + outcome)
        if key == "1":
            why = (
                w["id"] + " accepted the freed slot"
                if book(db, w, freed)
                else "Concurrent change. No duplicate booking."
            )
            break
    s["reasons"].append(why)
    log(
        db,
        s,
        "decision_logs",
        agent="waitlist",
        action="offer",
        reason=why,
        needs_human=False,
        priority="normal",
    )
    return s
