from langgraph.types import interrupt

from app.config import now
from app.db.mongo import log


def handoff(s, db):
    key = s["run_id"] + "-" + s["visit_id"]
    reason = s["decision_reason"]
    with db.tx() as t:
        t.execute(
            """INSERT INTO handoffs(id,run_id,visit_id,priority,reason,created_at)
          VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING""",
            key,
            s["run_id"],
            s["visit_id"],
            s["priority"],
            reason,
            now(),
        )
    decision = interrupt(
        dict(id=key, visit=s["visit_id"], reason=reason, priority=s["priority"])
    )
    with db.tx() as t:
        changed = t.execute(
            "UPDATE handoffs SET resolution=?,resolved_at=? WHERE id=? AND resolution IS NULL",
            decision,
            now(),
            key,
        )
    if changed.rowcount:
        log(
            db,
            s,
            "decision_logs",
            agent="human",
            action="resolved",
            needs_human=False,
            priority=s["priority"],
            reason=decision,
        )
    return {"resolution": decision, "needs_human": False}
