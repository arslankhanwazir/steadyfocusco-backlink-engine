"""Regression tests for backlink quality cleanup.

Ensures archives, social profiles, file/media URLs, irrelevant technical
documents, and duplicate domains are never qualified or queued, while
legitimate relevant resource pages are accepted.
"""
import pytest

from app.database.db import db
from app.database.models import (
    OUTREACH_STATUS_CANCELLED,
    OUTREACH_STATUS_QUEUED,
    PROSPECT_STATUS_QUALIFIED,
    PROSPECT_STATUS_REJECTED,
)
from app.scheduler.jobs import (
    _hard_exclusion_reason,
    _is_duplicate_domain,
    daily_outreach_queue,
    daily_qualification,
)


def _insert_prospect(url, title="", snippet="", status="new", domain=None, score=0.0):
    from app.discovery.search import canonical_domain

    return db.insert_prospect(
        {
            "domain": domain or canonical_domain(url),
            "page_url": url,
            "page_title": title,
            "page_description": snippet,
            "topic": "brain-dump",
            "status": status,
            "overall_score": score,
            "notes": "",
        }
    )


# ---------- Hard exclusion reason ----------

def test_web_archive_rejected():
    p = {
        "page_url": "https://web.archive.org/web/2013/x",
        "page_title": "Archived page",
        "page_description": "old snapshot",
    }
    assert _hard_exclusion_reason(p) != ""


def test_archive_org_rejected():
    p = {
        "page_url": "https://archive.org/details/something",
        "page_title": "Archive item",
        "page_description": "",
    }
    assert _hard_exclusion_reason(p) != ""


def test_social_profile_rejected():
    p = {
        "page_url": "https://www.linkedin.com/in/john-doe",
        "page_title": "John Doe",
        "page_description": "profile",
    }
    assert _hard_exclusion_reason(p) != ""


def test_file_media_rejected():
    p = {
        "page_url": "https://example.com/guide.pdf",
        "page_title": "Guide",
        "page_description": "downloadable file",
    }
    assert _hard_exclusion_reason(p) != ""


def test_irrelevant_technical_rejected():
    p = {
        "page_url": "https://example.com/pdp11/manual",
        "page_title": "DEC System User Guide",
        "page_description": "technical hardware documentation",
    }
    assert _hard_exclusion_reason(p) != ""


def test_legitimate_relevant_accepted():
    p = {
        "page_url": "https://oikos-international.org/",
        "page_title": "Student Organization Resources",
        "page_description": "student productivity and study resources",
    }
    assert _hard_exclusion_reason(p) == ""


# ---------- Domain dedup ----------

def test_www_nonwww_same_domain():
    id1 = _insert_prospect(
        "https://hpsa.org/", "HPSA", "student resources", status=PROSPECT_STATUS_QUALIFIED
    )
    id2 = _insert_prospect(
        "https://www.hpsa.org/", "HPSA", "student resources", status=PROSPECT_STATUS_QUALIFIED
    )
    p2 = db.get_prospect(id2)
    assert _is_duplicate_domain(p2, exclude_id=id2) is True


def test_distinct_domains_not_duplicate():
    id1 = _insert_prospect(
        "https://hpsa.org/", "HPSA", "student resources", status=PROSPECT_STATUS_QUALIFIED
    )
    id2 = _insert_prospect(
        "https://oikos-international.org/", "Oikos", "student resources",
        status=PROSPECT_STATUS_QUALIFIED,
    )
    p2 = db.get_prospect(id2)
    assert _is_duplicate_domain(p2, exclude_id=id2) is False


# ---------- Outreach queue cleanup ----------

def test_outreach_queue_demotes_archive_and_duplicate():
    # Insert a legitimate qualified prospect (high score so it can be queued)
    good = _insert_prospect(
        "https://oikos-international.org/", "Oikos", "student productivity resources",
        status=PROSPECT_STATUS_QUALIFIED, score=90.0,
    )
    # Insert an archive qualified prospect (must be demoted)
    archive = _insert_prospect(
        "https://web.archive.org/web/2013/x", "Archived", "old",
        status=PROSPECT_STATUS_QUALIFIED, score=90.0,
    )
    # Insert a duplicate-domain qualified prospect (www vs non-www)
    dup = _insert_prospect(
        "https://www.oikos-international.org/", "Oikos", "student productivity resources",
        status=PROSPECT_STATUS_QUALIFIED, score=90.0,
    )

    result = daily_outreach_queue(limit=20)

    # Archive and duplicate must be rejected
    assert db.get_prospect(archive)["status"] == PROSPECT_STATUS_REJECTED
    assert db.get_prospect(dup)["status"] == PROSPECT_STATUS_REJECTED
    # Legitimate one stays qualified and gets queued
    assert db.get_prospect(good)["status"] == PROSPECT_STATUS_QUALIFIED
    assert result["queued"] == 1


def test_outreach_queue_no_duplicate_outreach_for_same_domain():
    # Two qualified prospects, same canonical domain, both high score
    id1 = _insert_prospect(
        "https://hpsa.org/", "HPSA", "student resources",
        status=PROSPECT_STATUS_QUALIFIED, score=90.0,
    )
    id2 = _insert_prospect(
        "https://www.hpsa.org/", "HPSA", "student resources",
        status=PROSPECT_STATUS_QUALIFIED, score=90.0,
    )
    result = daily_outreach_queue(limit=20)
    # Only one should be queued (the other demoted as duplicate)
    assert result["queued"] == 1
    queued = db.list_outreach(status="queued")
    assert len(queued) == 1


def test_outreach_queue_voids_stale_queued_for_demoted_prospect():
    # Insert a bad (archive) prospect and a legit prospect, both "qualified"
    # at the score threshold, and create queued outreach for both.
    bad = _insert_prospect(
        "https://web.archive.org/web/2013/x", "Archived", "old",
        status=PROSPECT_STATUS_QUALIFIED, score=90.0,
    )
    good = _insert_prospect(
        "https://oikos-international.org/", "Oikos", "student productivity resources",
        status=PROSPECT_STATUS_QUALIFIED, score=90.0,
    )
    db.insert_outreach({"prospect_id": bad, "campaign_id": 0,
                        "subject": "s", "body": "b", "status": OUTREACH_STATUS_QUEUED})
    db.insert_outreach({"prospect_id": good, "campaign_id": 0,
                        "subject": "s", "body": "b", "status": OUTREACH_STATUS_QUEUED})

    daily_outreach_queue(limit=20)

    # The archive prospect is demoted and its stale queued row is cancelled;
    # the legitimate prospect keeps a queued row.
    assert db.get_prospect(bad)["status"] == PROSPECT_STATUS_REJECTED
    cancelled = [o for o in db.list_outreach() if o["status"] == OUTREACH_STATUS_CANCELLED]
    queued = db.list_outreach(status=OUTREACH_STATUS_QUEUED)
    assert len(cancelled) == 1
    assert all(o["prospect_id"] == bad for o in cancelled)
    assert all(o["prospect_id"] == good for o in queued)


# ---------- Qualification rejects bad new prospects ----------

def test_qualification_rejects_archive_new(monkeypatch):
    # Monkeypatch score_prospect so no network is needed
    from app.qualification import scorer as scorer_mod

    class FakeResult:
        relevance_score = 90.0
        quality_score = 90.0
        spam_score = 0.0
        overall_score = 90.0
        qualified = True
        rejected_reasons = []
        fetched_signal = None

    monkeypatch.setattr(scorer_mod, "score_prospect", lambda *a, **k: FakeResult())

    pid = _insert_prospect(
        "https://web.archive.org/web/2013/x", "Archived", "old", status="new"
    )
    result = daily_qualification(limit=50)
    assert db.get_prospect(pid)["status"] == PROSPECT_STATUS_REJECTED
    assert result["qualified"] == 0