import json
from pathlib import Path

from app.config import DATA, tomorrow
from app.db.postgres import uid


def seed(db):
    data = json.loads((DATA / "mock.json").read_text())
    day = tomorrow()
    schema = Path(__file__).with_name("schema.sql").read_text()
    with db.tx() as t:
        if db.offline:
            schema = schema.replace(
                " CHECK(acceptable_slots <@ ARRAY['S1','S2','S3','S4']::text[])", ""
            ).replace("text[]", "text")
        for statement in schema.split(";"):
            if statement.strip():
                t.execute(statement)
        if t.one("SELECT id FROM customers WHERE phone NOT LIKE ? LIMIT 1", "SIM-%"):
            raise ValueError("Refusing to reset a non-demo database.")
        for table in (
            "handoffs",
            "call_responses",
            "waiting_list",
            "schedule",
            "visits",
            "technicians",
            "customers",
        ):
            t.execute("DELETE FROM " + table)
        for tech, name in data["technicians"]:
            t.execute("INSERT INTO technicians VALUES(?,?)", tech, name)
        for vid, name, appliance, lang, tech, slot in data["visits"]:
            cid = "C" + vid[1:]
            t.execute(
                "INSERT INTO customers(id,name,phone,language) VALUES(?,?,?,?)",
                cid,
                name,
                "SIM-0" + vid[1:],
                lang,
            )
            t.execute(
                "INSERT INTO visits(id,customer_id,visit_date,appliance,status) VALUES(?,?,?,?,'booked')",
                vid,
                cid,
                day,
                appliance,
            )
            t.execute(
                "INSERT INTO schedule VALUES(?,?,?,?,?,'held','Awaiting call')",
                uid(),
                vid,
                tech,
                day,
                slot,
            )
        for wid, name, priority, appliance, landmark, slots in data["waiting"]:
            cid = "CW" + wid[1:]
            t.execute(
                "INSERT INTO customers(id,name,phone,language) VALUES(?,?,?,'en')",
                cid,
                name,
                "SIM-1" + wid[1:],
            )
            t.execute(
                "INSERT INTO waiting_list VALUES(?,?,?,?,?,?,'waiting')",
                wid,
                cid,
                priority,
                appliance,
                landmark,
                json.dumps(slots) if db.offline else slots,
            )
    return len(db.schedule())
