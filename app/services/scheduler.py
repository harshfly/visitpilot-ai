import json
import sqlite3

import psycopg

from app.config import SLOTS
from app.db.postgres import uid


class Conflict(Exception):
    pass


def available(db, day):
    taken = db.rows(
        "SELECT technician_id,slot FROM schedule WHERE visit_date=? AND status!='released'",
        day,
    )
    techs = db.rows("SELECT id FROM technicians ORDER BY id")
    return {
        s: [t["id"] for t in techs if dict(technician_id=t["id"], slot=s) not in taken]
        for s in SLOTS
    }


def update(db, visit, status, reason, details=None, slot=None, opt_out=False):
    """Compare the version, release and rebook inside the same transaction."""
    vid = visit["id"]
    day = str(visit["visit_date"])
    old = visit["slot"]
    tech = visit["technician_id"]
    details = details or {}
    move = slot and slot != old
    release = move or status in ("cancelled", "needs_reschedule")
    if move:
        free = available(db, day)[slot]
        if not free:
            raise Conflict("Slot full")
        target = tech if tech in free else free[0]
    try:
        with db.tx() as t:
            changed = t.execute(
                """UPDATE visits SET status=?,version=version+1,problem=coalesce(?,problem),
                landmark=coalesce(?,landmark) WHERE id=? AND version=?""",
                status,
                details.get("problem"),
                details.get("landmark"),
                vid,
                visit["version"],
            )
            if changed.rowcount != 1:
                raise Conflict("Visit changed")
            if opt_out:
                t.execute(
                    "UPDATE customers SET do_not_call=true WHERE id=?",
                    visit["customer_id"],
                )
            state = "released" if release else "confirmed" if status == "confirmed" else "held"
            row = t.execute(
                "UPDATE schedule SET status=?,reason=? WHERE visit_id=? AND status!='released'",
                state,
                reason,
                vid,
            )
            if row.rowcount != 1:
                raise Conflict("Booking no longer active")
            if move:
                t.execute(
                    "INSERT INTO schedule VALUES(?,?,?,?,?,'confirmed',?)",
                    uid(),
                    vid,
                    target,
                    day,
                    slot,
                    reason,
                )
    except (psycopg.errors.UniqueViolation, sqlite3.IntegrityError) as e:
        raise Conflict("Slot claimed during booking") from e
    if release:
        return dict(technician_id=tech, slot=old, visit_date=day)


def waiting(db, slot):
    return [
        r
        for r in db.rows("""SELECT w.* FROM waiting_list w JOIN customers c ON c.id=w.customer_id
        WHERE NOT c.do_not_call AND w.status='waiting' ORDER BY priority,w.id""")
        if slot in (json.loads(r["acceptable_slots"]) if db.offline else r["acceptable_slots"])
    ]


def book(db, w, freed):
    slots = json.loads(w["acceptable_slots"]) if db.offline else w["acceptable_slots"]
    if freed["slot"] not in slots:
        return False
    try:
        with db.tx() as t:
            r = t.execute(
                """UPDATE waiting_list SET status='booked' WHERE id=? AND status='waiting'
                AND customer_id IN (SELECT id FROM customers WHERE NOT do_not_call)""",
                w["id"],
            )
            if not r.rowcount:
                return False
            vid = "V" + w["id"]
            t.execute(
                """INSERT INTO visits(id,customer_id,visit_date,appliance,status,landmark)
                VALUES(?,?,?,?,'confirmed',?)""",
                vid,
                w["customer_id"],
                freed["visit_date"],
                w["appliance"],
                w["landmark"],
            )
            t.execute(
                "INSERT INTO schedule VALUES(?,?,?,?,?,'confirmed','Accepted waitlist offer')",
                uid(),
                vid,
                freed["technician_id"],
                freed["visit_date"],
                freed["slot"],
            )
        return True
    except (psycopg.errors.UniqueViolation, sqlite3.IntegrityError):
        return False
