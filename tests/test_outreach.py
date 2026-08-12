"""Tests for outreach generation and validation."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.outreach.generator import (
    OutreachMessage,
    generate_outreach,
    validate_message,
)


def test_generate_outreach_references_real_fact():
    msg = generate_outreach(
        prospect_title="ADHD Resources for Adults",
        prospect_snippet="A curated list of ADHD tools and organization tips.",
        target_slug="adhd",
    )
    assert "ADHD Resources for Adults" in msg.body
    assert msg.prospect_fact == "ADHD Resources for Adults"


def test_generate_outreach_no_forbidden_phrases():
    msg = generate_outreach(
        prospect_title="Brain Dump Techniques",
        prospect_snippet="How to clear mental clutter.",
        target_slug="brain-dump",
    )
    problems = validate_message(msg)
    assert problems == []


def test_generate_outreach_no_backlink_demand():
    msg = generate_outreach(
        prospect_title="Student Organization Tips",
        prospect_snippet="Helpful study skills.",
        target_slug="students",
    )
    assert "backlink" not in msg.body.lower()
    assert "link to" not in msg.body.lower()


def test_generate_outreach_short():
    msg = generate_outreach(
        prospect_title="Weekly Planning Guide",
        prospect_snippet="Plan your week.",
        target_slug="weekly-reset",
    )
    assert len(msg.body.split()) < 150


def test_generate_outreach_with_contact_name():
    msg = generate_outreach(
        prospect_title="Morning Routine Ideas",
        prospect_snippet="Daily habits.",
        target_slug="morning-routine",
        contact_name="Sarah",
    )
    assert "Hi Sarah" in msg.body


def test_validate_message_rejects_forbidden():
    bad = OutreachMessage(
        subject="Test",
        body="I saw your page and I love your content. We spoke before.",
    )
    problems = validate_message(bad)
    assert len(problems) > 0


def test_validate_message_rejects_dear_webmaster():
    bad = OutreachMessage(
        subject="Test",
        body="Dear webmaster, please add my link.",
    )
    problems = validate_message(bad)
    assert any("generic_greeting" in p for p in problems)


def test_validate_message_rejects_backlink_demand():
    bad = OutreachMessage(
        subject="Test",
        body="Please add a backlink to my site.",
    )
    problems = validate_message(bad)
    assert any("demands_backlink" in p for p in problems)