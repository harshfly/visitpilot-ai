import json

import pytest

from app.config import DATA
from app.services.rules import guard
from app.state import Extraction


@pytest.mark.parametrize(
    "text",
    [
        "smoke",
        "burning",
        "spark",
        "shock",
        "gas smell",
        "fire",
        "jalne ki badbu",
        "dhuan",
        "current lag raha",
        "जलने",
        "धुआं",
        "करंट",
    ],
)
def test_danger(text):
    assert guard(text) == "danger"


@pytest.mark.parametrize(
    "text", ["don't call", "Do not call me again", "call mat karna", "कॉल मत करना"]
)
def test_stop(text):
    assert guard(text) == "opt_out"


def test_samples():
    lines = (DATA / "train_samples.jsonl").read_text(encoding="utf8").splitlines()
    assert len(lines) == 10
    for line in lines:
        user, reply = json.loads(line)["messages"]
        assert user["role"] == "user" and reply["role"] == "assistant"
        Extraction.model_validate_json(reply["content"])
