"""Tests for page matching."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.matching.page_matcher import match_page


def test_match_brain_dump():
    result = match_page(
        title="How to Brain Dump Your Thoughts",
        snippet="Brain dumping technique to clear mental clutter and reduce overwhelm.",
    )
    assert not result.needs_review
    assert result.target_slug == "brain-dump"


def test_match_adhd():
    result = match_page(
        title="ADHD Resources and Tools",
        snippet="A list of ADHD tools and organization tips for adults with executive function issues.",
    )
    assert not result.needs_review
    assert result.target_slug == "adhd"


def test_match_homework():
    result = match_page(
        title="Homework Help Strategies",
        snippet="Tips for breaking down assignments into manageable steps for students.",
    )
    assert not result.needs_review
    assert result.target_slug == "homework-breakdown"


def test_match_weekly_reset():
    result = match_page(
        title="Weekly Reset Routine",
        snippet="How to plan and reset your week with a weekly review.",
    )
    assert not result.needs_review
    assert result.target_slug == "weekly-reset"


def test_match_morning_routine():
    result = match_page(
        title="Morning Routine Ideas",
        snippet="Build a daily routine and morning ritual to start your day.",
    )
    assert not result.needs_review
    assert result.target_slug == "morning-routine"


def test_no_match_needs_review():
    result = match_page(
        title="Synthetic oil reviews",
        snippet="Car engine maintenance tips",
        url="https://example.com/oil",
    )
    assert result.needs_review
    assert result.target_slug == ""


def test_low_confidence_needs_review():
    # Only a weak signal
    result = match_page(
        title="A blog about things",
        snippet="General productivity thoughts",
    )
    # "productivity" is a match but very weak - should need review
    assert result.needs_review or result.confidence < 0.6