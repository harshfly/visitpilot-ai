import json
from functools import lru_cache

from pymongo import MongoClient
from pymongo.errors import PyMongoError

from app.config import now, setting
from app.db.postgres import uid


@lru_cache
def mongo():
    return MongoClient(
        setting("MONGO_URI"), serverSelectionTimeoutMS=1800, socketTimeoutMS=3000
    ).get_default_database()


def log(db, state, collection, **fields):
    doc = dict(
        _id=uid(),
        run_id=state["run_id"],
        visit_id=state["visit_id"],
        created_at=now(),
        **fields,
    )
    if not db.offline:
        try:
            mongo()[collection].insert_one(doc)
            return
        except PyMongoError:
            pass
    path = db.folder / ("events.jsonl" if db.offline else "retry.jsonl")
    with path.open("a", encoding="utf8") as out:
        out.write(json.dumps([collection, doc], ensure_ascii=False) + "\n")


def retry(db):
    path = db.folder / "retry.jsonl"
    if not path.exists():
        return 0
    lines = path.read_text(encoding="utf8").splitlines()
    for line in lines:
        name, doc = json.loads(line)
        mongo()[name].replace_one({"_id": doc["_id"]}, doc, upsert=True)
    path.unlink()
    return len(lines)
