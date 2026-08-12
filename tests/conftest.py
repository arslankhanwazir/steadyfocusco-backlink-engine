"""Shared test fixtures."""
import os
import sys
import tempfile
from pathlib import Path

import pytest

# Ensure project root is on path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Set test environment before importing app modules
os.environ.setdefault("DATABASE_PATH", str(Path(tempfile.mkdtemp()) / "test.db"))
os.environ.setdefault("AUTOMATION_ENABLED", "false")
os.environ.setdefault("KILL_SWITCH", "false")
os.environ.setdefault("DUCKDUCKGO_ENABLED", "false")
os.environ.setdefault("DISCOVERY_RATE_LIMIT", "1.0")
os.environ.setdefault("MIN_OVERALL_SCORE", "75")
os.environ.setdefault("PAGE_MATCH_CONFIDENCE", "0.6")
os.environ.setdefault("DAILY_NEW_EMAIL_LIMIT", "5")
os.environ.setdefault("MAX_FOLLOWUPS_PER_PROSPECT", "2")
os.environ.setdefault("FOLLOWUP1_DAYS", "4")
os.environ.setdefault("FOLLOWUP2_DAYS", "7")


@pytest.fixture(autouse=True)
def clean_db():
    """Reset the database for each test."""
    from app.database.db import db

    db._init_schema()
    # Clear all tables in FK-safe order (children first)
    with db.transaction() as conn:
        conn.execute("PRAGMA foreign_keys = OFF")
        for table in [
            "followups", "backlinks", "outreach", "opportunities",
            "contacts", "prospects", "campaigns", "settings", "runs",
        ]:
            conn.execute(f"DELETE FROM {table}")
        conn.execute("PRAGMA foreign_keys = ON")
    yield