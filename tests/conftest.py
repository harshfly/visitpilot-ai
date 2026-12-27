import os

import pytest

os.environ["LANGSMITH_TRACING"] = "false"
os.environ["SIMULATE_LLM_FAILURE"] = "0"
from app.db.postgres import Database
from app.db.seed import seed


@pytest.fixture
def db(tmp_path):
    db = Database(offline=os.getenv("REPAIR_TEST_POSTGRES") != "1", folder=tmp_path)
    assert seed(db) == 10
    return db
