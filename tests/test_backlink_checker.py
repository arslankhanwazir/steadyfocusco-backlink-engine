"""Tests for backlink detection."""
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.monitoring.backlink_checker import STEADYFOCUSCO_DOMAINS, BacklinkChecker


def test_steadyfocusco_domains_present():
    assert "steadyfocusco.relaxin.workers.dev" in STEADYFOCUSCO_DOMAINS


def _mock_response(html: str, status_code: int = 200):
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = html
    return resp


def test_check_page_finds_link():
    """A page containing a SteadyFocusCo link is detected."""
    html = """
    <html><body>
        <a href="https://steadyfocusco.relaxin.workers.dev/tools/brain-dump/">Brain Dump</a>
    </body></html>
    """
    checker = BacklinkChecker()
    with patch("app.monitoring.backlink_checker.requests.get", return_value=_mock_response(html)):
        result = checker.check_page("https://example.com/resources")
    assert result["found"] is True
    assert result["status"] == "found"
    assert "Brain Dump" in result["anchor_texts"]


def test_check_page_not_found():
    """A page without SteadyFocusCo links is not found."""
    html = "<html><body><a href='https://other.com'>Other</a></body></html>"
    checker = BacklinkChecker()
    with patch("app.monitoring.backlink_checker.requests.get", return_value=_mock_response(html)):
        result = checker.check_page("https://example.com/resources")
    assert result["found"] is False
    assert result["status"] == "not_found"


def test_check_page_error_on_http_error():
    checker = BacklinkChecker()
    with patch(
        "app.monitoring.backlink_checker.requests.get",
        return_value=_mock_response("", status_code=404),
    ):
        result = checker.check_page("https://example.com/missing")
    assert result["status"] == "error"


def test_check_page_error_on_exception():
    checker = BacklinkChecker()
    with patch(
        "app.monitoring.backlink_checker.requests.get",
        side_effect=requests.RequestException("network error"),
    ):
        result = checker.check_page("https://example.com/")
    assert result["status"] == "error"


def test_check_page_finds_text_mention():
    """A page mentioning the domain (not just a link) is detected."""
    html = """
    <html><body>
        <p>Check out steadyfocusco.relaxin.workers.dev for more info.</p>
    </body></html>
    """
    checker = BacklinkChecker()
    with patch("app.monitoring.backlink_checker.requests.get", return_value=_mock_response(html)):
        result = checker.check_page("https://example.com/resources")
    assert result["found"] is True
    assert result["status"] == "found"