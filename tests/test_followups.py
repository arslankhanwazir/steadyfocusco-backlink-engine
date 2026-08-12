"""Tests for follow-up scheduling."""
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings
from app.database.db import db
from app.outreach.queue import outreach_queue


def _create_sent_outreach():
    """Create a prospect and sent outreach, return IDs."""
    pid = db.insert_prospect(
        {"domain": "example.com", "page_url": "https://example.com/page", "status": "contacted"}
    )
    oid = db.insert_outreach(
        {
            "prospect_id": pid,
            "campaign_id": 1,
            "subject": "Test subject",
            "body": "Test body",
            "status": "sent",
            "sent_at": "2026-01-01T00:00:00Z",
        }
    )
    return pid, oid


def test_schedule_followups_creates_two():
    pid, oid = _create_sent_outreach()
    outreach_queue.schedule_followups(oid, pid)
    followups = db.list_followups(status="queued")
    assert len(followups) == 2


def test_followup1_scheduled_4_days_later():
    pid, oid = _create_sent_outreach()
    outreach_queue.schedule_followups(oid, pid)
    followups = db.list_followups(status="queued")
    fu1 = [f for f in followups if f["followup_number"] == 1][0]
    sent_dt = datetime(2026, 1, 1)
    scheduled = datetime.fromisoformat(fu1["scheduled_for"].replace("Z", "+00:00"))
    expected = sent_dt + timedelta(days=settings.followup1_days)
    assert scheduled.date() == expected.date()


def test_followup2_scheduled_7_days_later():
    pid, oid = _create_sent_outreach()
    outreach_queue.schedule_followups(oid, pid)
    followups = db.list_followups(status="queued")
    fu2 = [f for f in followups if f["followup_number"] == 2][0]
    sent_dt = datetime(2026, 1, 1)
    scheduled = datetime.fromisoformat(fu2["scheduled_for"].replace("Z", "+00:00"))
    expected = sent_dt + timedelta(days=settings.followup2_days)
    assert scheduled.date() == expected.date()


def test_max_two_followups():
    """Ensure we never schedule more than 2 follow-ups."""
    pid, oid = _create_sent_outreach()
    outreach_queue.schedule_followups(oid, pid)
    followups = db.list_followups(status="queued")
    assert len(followups) <= 2
    assert all(f["followup_number"] <= 2 for f in followups)