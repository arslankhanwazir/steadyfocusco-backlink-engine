"""Tests for opt-out handling."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database.db import db
from app.outreach.sender import detect_bounce, detect_optout, detect_reply


def test_detect_optout_unsubscribe():
    assert detect_optout("Please unsubscribe me from your list")


def test_detect_optout_do_not_contact():
    assert detect_optout("Please do not contact me again")


def test_detect_optout_remove():
    assert detect_optout("Take me off your email list")


def test_detect_optout_negative():
    assert not detect_optout("Thanks for the info, looks interesting")


def test_detect_bounce():
    assert detect_bounce("Mail delivery failed: user unknown")


def test_detect_bounce_negative():
    assert not detect_bounce("Thanks for reaching out")


def test_detect_reply_positive():
    assert detect_reply("Re: Resource idea", "Thanks, looks good")


def test_detect_reply_auto_reply_negative():
    assert not detect_reply("Auto Reply: Out of office", "I am on vacation")


def test_detect_reply_not_interested():
    assert detect_reply("Re: Resource idea", "No thanks, not interested")


def test_opted_out_prospect_not_queued():
    """Opted-out prospects should never be queued for outreach."""
    from app.outreach.generator import generate_outreach
    from app.outreach.queue import outreach_queue

    pid = db.insert_prospect(
        {
            "domain": "example.com",
            "page_url": "https://example.com/page",
            "status": "opted_out",
        }
    )
    msg = generate_outreach(
        prospect_title="ADHD Resources",
        prospect_snippet="ADHD tools",
        target_slug="adhd",
    )
    result = outreach_queue.queue_prospect(pid, 1, msg)
    assert result is None
    assert db.count_outreach() == 0