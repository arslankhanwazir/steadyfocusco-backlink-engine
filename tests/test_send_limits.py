"""Tests for daily sending limits."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings
from app.database.db import db
from app.database.models import utc_now
from app.outreach.queue import outreach_queue


def test_daily_limit_initial_empty():
    assert db.count_sent_today() == 0


def test_remaining_today_at_default():
    assert outreach_queue.remaining_today() == settings.daily_new_email_limit


def test_sent_today_counts_only_today():
    # Insert a sent outreach dated today
    pid = db.insert_prospect(
        {"domain": "example.com", "page_url": "https://example.com/page", "status": "contacted"}
    )
    db.insert_outreach(
        {
            "prospect_id": pid,
            "campaign_id": 1,
            "subject": "Test",
            "body": "Test",
            "status": "sent",
            "sent_at": utc_now(),
        }
    )
    assert db.count_sent_today() == 1
    assert outreach_queue.remaining_today() == settings.daily_new_email_limit - 1


def test_remaining_never_negative():
    # Exceed the limit
    pid = db.insert_prospect(
        {"domain": "example.com", "page_url": "https://example.com/page", "status": "contacted"}
    )
    for _ in range(settings.daily_new_email_limit + 5):
        db.insert_outreach(
            {
                "prospect_id": pid,
                "campaign_id": 1,
                "subject": "Test",
                "body": "Test",
                "status": "sent",
                "sent_at": utc_now(),
            }
        )
    assert outreach_queue.remaining_today() == 0
    assert not outreach_queue.can_send_today()


def test_can_send_within_limit():
    assert outreach_queue.can_send_today() is True
    # Send up to the limit
    pid = db.insert_prospect(
        {"domain": "example.com", "page_url": "https://example.com/page", "status": "contacted"}
    )
    for _ in range(settings.daily_new_email_limit - 1):
        db.insert_outreach(
            {
                "prospect_id": pid,
                "campaign_id": 1,
                "subject": "Test",
                "body": "Test",
                "status": "sent",
                "sent_at": utc_now(),
            }
        )
    assert outreach_queue.can_send_today() is True


def test_can_not_send_at_limit():
    pid = db.insert_prospect(
        {"domain": "example.com", "page_url": "https://example.com/page", "status": "contacted"}
    )
    for _ in range(settings.daily_new_email_limit):
        db.insert_outreach(
            {
                "prospect_id": pid,
                "campaign_id": 1,
                "subject": "Test",
                "body": "Test",
                "status": "sent",
                "sent_at": utc_now(),
            }
        )
    assert not outreach_queue.can_send_today()