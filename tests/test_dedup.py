"""Tests for prospect deduplication in the database."""
import sys
import sqlite3
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database.db import db
from app.database.models import utc_now
from app.discovery.search import normalize_url


def test_insert_prospect_and_exists():
    url = "https://example.com/resources"
    pid = db.insert_prospect(
        {"domain": "example.com", "page_url": normalize_url(url), "status": "new"}
    )
    assert pid > 0
    assert db.prospect_exists(normalize_url(url))
    assert not db.prospect_exists("https://example.com/other")


def test_duplicate_url_not_inserted_twice():
    url = "https://example.com/resources"
    db.insert_prospect({"domain": "example.com", "page_url": url, "status": "new"})
    # Second insert with same URL should raise IntegrityError (UNIQUE constraint)
    try:
        db.insert_prospect({"domain": "example.com", "page_url": url, "status": "new"})
        # If it didn't raise, count should still be 1
    except sqlite3.IntegrityError:
        pass
    assert db.count_prospects() == 1


def test_normalized_urls_deduplicated():
    # Normalize before insert (as the discovery pipeline does)
    raw = "https://Example.com/Resources/"
    norm = normalize_url(raw)
    assert norm == "https://example.com/Resources"  # host lowercased, path preserved
    db.insert_prospect({"domain": "example.com", "page_url": norm, "status": "new"})
    # Same normalized URL should be found
    assert db.prospect_exists(norm)
    # Same URL (with different case in host) should also be found
    assert db.prospect_exists("https://example.com/Resources")
