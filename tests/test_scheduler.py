from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from app.config import tomorrow
from app.services.scheduler import Conflict, book, update, waiting


def test_race(db):
    freed = dict(technician_id="T2", slot="S4", visit_date=tomorrow())
    gate = Barrier(2)

    def claim(w):
        gate.wait(timeout=5)
        return book(db, w, freed)

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(claim, waiting(db, "S4")[:2])) == [False, True]
    assert len(db.schedule()) == 11
    assert len(waiting(db, "S4")) == 2


def test_rollback(db, monkeypatch):
    v = db.visit("V05")
    monkeypatch.setattr("app.services.scheduler.available", lambda day_db, day: {"S3": ["T2"]})
    with pytest.raises(Conflict):
        update(db, v, "confirmed", "move", slot="S3")
    assert db.visit("V05") == v


def test_stale(db):
    v = db.visit("V01")
    update(db, v, "confirmed", "ok")
    with pytest.raises(Conflict):
        update(db, v, "cancelled", "late")
    assert db.visit("V01")["status"] == "confirmed"
