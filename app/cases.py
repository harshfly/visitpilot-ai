import yaml

from app.config import DATA
from app.db.seed import seed
from app.graph import run
from app.services.rules import SAFETY
from app.services.telephony_sim import Phone

CASES = yaml.safe_load((DATA / "scenarios.yaml").read_text(encoding="utf8"))


def play(db, models, n, echo=False):
    if n not in CASES:
        raise ValueError("Choose case 1–10")
    seed(db)
    c = CASES[n]
    vid = c["visit"]
    s = run(db, Phone(c, echo), models, vid, n)
    v = db.visit(vid)
    h = bool(s.get("__interrupt__"))
    calls = db.rows("SELECT * FROM call_responses WHERE visit_id=?", vid)
    held = v["booking"] == "held"
    messages = " ".join(t.get("agent", "") for t in s["turns"])
    releases = db.rows("SELECT * FROM schedule WHERE visit_id=? AND status='released'", vid)
    if n in (1, 2):
        ok = (
            h
            and held
            and v["status"] == "pending_human"
            and len(calls) == (3 if n == 1 else 2)
            and all(r["outcome"] == ("wrong_key" if n == 1 else "no_answer") for r in calls)
        )
    elif n == 3:
        ok = h and bool(releases) and v["status"] == "needs_reschedule" and len(calls) > 1
    elif n == 4:
        ok = (
            h
            and held
            and v["slot"] == "S4"
            and s["clarify_count"].get("preferred_slot") == 1
            and not s["details"].get("preferred_slot")
            and len([t for t in s["turns"] if "customer" in t]) == 3
        )
    elif n == 5:
        ok = (
            not h
            and v["booking"] == "confirmed"
            and (v["technician_id"], v["slot"]) == ("T2", "S4")
            and bool(releases)
            and "full" in messages
            and len(db.schedule()) == 10
        )
    elif n == 6:
        ok = h and held and s["priority"] == "urgent" and SAFETY in messages
    elif n == 7:
        ok = (
            h
            and v["booking"] == "confirmed"
            and "₹299" in messages
            and messages.count("₹") == 1
            and "diagnosis" in messages
            and s["priority"] == "normal"
            and "Repair price requires diagnosis" in s["reasons"]
        )
    elif n == 8:
        again = run(db, Phone(c), models, vid, n)
        ok = (
            h
            and held
            and bool(v["do_not_call"])
            and again["attempts"] == 0
            and len(db.rows("SELECT * FROM call_responses")) == 1
        )
    elif n == 9:
        ok = (
            not h
            and v["booking"] == "confirmed"
            and s["language"] == "hi"
            and bool(v["problem"] and v["landmark"])
        )
    else:
        ok = (
            not h
            and v["status"] == "cancelled"
            and db.visit("VW01")["booking"] == "confirmed"
            and len(db.schedule()) == 10
        )
    summary = (
        f"{v['status']} · {v['slot'] or 'released'} · responses {len(calls)} · "
        + " / ".join(s["reasons"])
    )
    return ok, summary, s
