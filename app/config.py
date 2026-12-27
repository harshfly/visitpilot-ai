import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import dotenv_values, load_dotenv

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RUNTIME = ROOT / ".runtime"
RUNTIME.mkdir(exist_ok=True)
load_dotenv(ROOT / ".env")
DEFAULTS = dotenv_values(ROOT / ".env.example")


def setting(key):
    return os.getenv(key) or DEFAULTS.get(key) or ""


def tomorrow():
    return (datetime.now(ZoneInfo("Asia/Kolkata")).date() + timedelta(days=1)).isoformat()


def now():
    return datetime.now(UTC).isoformat()


SLOTS = {"S1": "09–11", "S2": "11–13", "S3": "14–16", "S4": "16–18"}
