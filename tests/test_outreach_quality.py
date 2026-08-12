"""Tests for improved outreach generation quality.

Verifies natural subject lines, target URL inclusion, no fabricated facts,
grammatically correct phrasing, HTML escaping, cancellation safety, and no
duplicate outreach for existing queued prospects.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database.db import db
from app.database.models import (
    OUTREACH_STATUS_CANCELLED,
    OUTREACH_STATUS_QUEUED,
)
from app.outreach.generator import generate_outreach, validate_message
from app.scheduler.jobs import daily_outreach_queue


def _insert_prospect(url, title="", snippet="", status="qualified", score=90.0):
    from app.discovery.search import canonical_domain

    return db.insert_prospect(
        {
            "domain": canonical_domain(url),
            "page_url": url,
            "page_title": title,
            "page_description": snippet,
            "topic": "brain-dump",
            "status": status,
            "overall_score": score,
            "notes": "",
        }
    )


# ---------- Subject lines ----------

def test_subject_natural_not_templated():
    msg = generate_outreach(
        prospect_title="Student Doctor Network",
        prospect_snippet="Student resources and community.",
        target_slug="students",
    )
    # Must not be the old generic "Resource idea for Students"
    assert "Resource idea for" not in msg.subject
    assert msg.subject.strip() != ""
    assert "student" in msg.subject.lower() or "planning" in msg.subject.lower()


def test_subject_adhd_campaign():
    msg = generate_outreach(
        prospect_title="ADHD Resources for Adults",
        prospect_snippet="Curation of ADHD tools.",
        target_slug="adhd",
    )
    assert "adhd" in msg.subject.lower()


# ---------- Target URL inclusion ----------

def test_target_url_included():
    msg = generate_outreach(
        prospect_title="Student Resources",
        prospect_snippet="Student planning tools.",
        target_slug="students",
    )
    assert "steadyfocusco.relaxin.workers.dev/students/" in msg.body


# ---------- No fabricated facts ----------

def test_no_fabricated_fact():
    msg = generate_outreach(
        prospect_title="",
        prospect_snippet="",
        prospect_body="",
        target_slug="students",
        prospect_domain="example.com",
    )
    # Must not invent a prospect-page title/fact
    assert "I saw your" not in msg.body
    assert "I noticed your" not in msg.body
    assert validate_message(msg) == []


def test_references_only_real_fact():
    msg = generate_outreach(
        prospect_title="HPSA Student Resources",
        prospect_snippet="A list of student planning resources.",
        target_slug="students",
    )
    assert "HPSA Student Resources" in msg.body
    assert msg.prospect_fact == "HPSA Student Resources"


# ---------- No awkward grammar ----------

def test_no_awkward_students_tool_grammar():
    msg = generate_outreach(
        prospect_title="Student Resources",
        prospect_snippet="Student planning tools.",
        target_slug="students",
    )
    assert "a students tool" not in msg.body.lower()
    assert "it's a students" not in msg.body.lower()


# ---------- HTML escaping ----------

def test_html_escaping():
    import html

    msg = generate_outreach(
        prospect_title="<script>alert('x')</script>",
        prospect_snippet="Page",
        target_slug="students",
    )
    # The prospect title must be HTML-escaped so raw <script> never leaks.
    assert "<script>" not in msg.body
    assert html.escape("<script>") in msg.body


# ---------- Cancellation safety ----------

def test_cancelled_outreach_not_sent_or_generated():
    """A cancelled outreach row must never be resent or duplicated."""
    pid = _insert_prospect(
        "https://oikos-international.org/", "Oikos", "student resources"
    )
    db.insert_outreach(
        {"prospect_id": pid, "campaign_id": 0, "subject": "s", "body": "b",
         "status": OUTREACH_STATUS_CANCELLED}
    )
    # The prospect already has (cancelled) outreach; requeue must not duplicate.
    daily_outreach_queue(limit=20)
    row = db.get_outreach_by_prospect(pid)
    assert row is not None
    assert row["status"] == OUTREACH_STATUS_CANCELLED


# ---------- No duplicate for existing queued ----------

def test_existing_queued_not_duplicated():
    pid = _insert_prospect(
        "https://hpsa.org/", "HPSA", "student resources"
    )
    db.insert_outreach(
        {"prospect_id": pid, "campaign_id": 0, "subject": "s", "body": "b",
         "status": OUTREACH_STATUS_QUEUED}
    )
    daily_outreach_queue(limit=20)
    row = db.get_outreach_by_prospect(pid)
    assert row is not None
    assert row["status"] == OUTREACH_STATUS_QUEUED
