"""Keep one set of queries. The offline simulator uses SQLite in its own directory."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row

from app.config import RUNTIME, now, setting, tomorrow


def uid():
    return uuid4().hex


class Transaction:
    def __init__(self, conn, offline):
        self.conn, self.offline = conn, offline

    def execute(self, sql, *args):
        return self.conn.execute(
            sql if self.offline else sql.replace("%", "%%").replace("?", "%s"), args
        )

    def all(self, sql, *args):
        return [dict(row) for row in self.execute(sql, *args).fetchall()]

    def one(self, sql, *args):
        row = self.execute(sql, *args).fetchone()
        return dict(row) if row else None


class Database:
    def __init__(self, offline=False, folder=None):
        self.offline = offline
        self.folder = Path(folder or RUNTIME / ("offline" if offline else "live"))
        self.folder.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def tx(self):
        if self.offline:
            conn = sqlite3.connect(self.folder / "schedule.sqlite", timeout=10)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("BEGIN IMMEDIATE")
        else:
            conn = psycopg.connect(
                setting("POSTGRES_DSN"), row_factory=dict_row, connect_timeout=4
            )
        try:
            with conn:
                yield Transaction(conn, self.offline)
        finally:
            conn.close()

    def rows(self, sql, *args):
        with self.tx() as t:
            return t.all(sql, *args)

    def visit(self, vid):
        rows = self.rows(
            """SELECT v.*,c.name,c.language,c.do_not_call,s.technician_id,s.slot,
            s.status AS booking FROM visits v JOIN customers c ON c.id=v.customer_id
            LEFT JOIN schedule s ON s.visit_id=v.id AND s.status!='released' WHERE v.id=?""",
            vid,
        )
        if not rows:
            raise ValueError(f"Unknown visit {vid}. Run seed first.")
        return rows[0]

    def schedule(self):
        return self.rows(
            """SELECT s.visit_id,t.name technician,c.name customer,s.slot,
         v.appliance,s.status,s.reason FROM schedule s JOIN visits v ON s.visit_id=v.id
         JOIN customers c ON c.id=v.customer_id JOIN technicians t ON s.technician_id=t.id
         WHERE s.status!='released' AND s.visit_date=? ORDER BY t.id,s.slot""",
            tomorrow(),
        )

    def response(self, run, customer, visit, attempt, key, outcome):
        with self.tx() as t:
            t.execute(
                "INSERT INTO call_responses VALUES(?,?,?,?,?,?,?,?)",
                uid(),
                run,
                customer,
                visit,
                attempt,
                key or None,
                outcome,
                now(),
            )
