"""Tests for the scheduler jobs."""
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.scheduler.jobs import JOBS, run_job


def test_jobs_registry_has_all_jobs():
    """The job registry should contain all expected jobs."""
    for name in [
        "daily_discovery",
        "daily_qualification",
        "daily_outreach_queue",
        "daily_outreach_send",
        "daily_followups",
        "daily_backlink_check",
    ]:
        assert name in JOBS, f"Missing job: {name}"


def test_run_job_unknown_raises():
    """Unknown job names should raise ValueError."""
    try:
        run_job("nonexistent_job")
        assert False, "Should have raised ValueError"
    except ValueError as e:
        assert "Unknown job" in str(e)


def test_run_job_discovery_dispatches():
    """Run job should dispatch to the daily_discovery function."""
    result = run_job("daily_discovery")
    # With no search sources configured, returns 0 discovered with no errors
    assert "discovered" in result
    assert result["discovered"] >= 0


def test_run_job_backlink_check_dispatches():
    # With no contacted prospects, returns empty summary
    result = run_job("daily_backlink_check")
    assert "checked" in result
    assert result["checked"] >= 0


def test_job_functions_are_callable():
    """All registered job functions should be callable."""
    for name, fn in JOBS.items():
        assert callable(fn), f"{name} is not callable"