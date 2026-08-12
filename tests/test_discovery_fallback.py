"""Tests for discovery fallback and CAPTCHA challenge detection."""
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.discovery.search import (
    DuckDuckGoSource,
    SearchError,
    SearchManager,
    WikipediaSource,
    is_challenge_response,
)


# ---------- Challenge detection ----------

def test_challenge_detection_duckduckgo_message():
    """The exact DuckDuckGo CAPTCHA message should be detected."""
    text = (
        "Unfortunately, bots use DuckDuckGo too. "
        "Please complete the following challenge to continue."
    )
    assert is_challenge_response(text)


def test_challenge_detection_captcha_word():
    assert is_challenge_response("Please enter the captcha to continue")


def test_challenge_detection_verify_human():
    assert is_challenge_response("Verify you are human to access this page")


def test_challenge_detection_negative():
    assert not is_challenge_response("Here are the best ADHD resources and tools")
    assert not is_challenge_response("")


# ---------- DuckDuckGo challenge handling ----------

def _mock_response(text: str, status_code: int = 200):
    import json

    resp = MagicMock()
    resp.status_code = status_code
    resp.text = text
    try:
        resp.json.return_value = json.loads(text)
    except (ValueError, TypeError):
        # Not JSON (e.g., HTML challenge page) - json() will raise naturally
        resp.json.side_effect = ValueError("Invalid JSON")
    return resp


def test_duckduckgo_raises_on_challenge():
    """DuckDuckGo should raise SearchError (not bypass) on a CAPTCHA."""
    source = DuckDuckGoSource(MagicMock())
    challenge_html = (
        "<html><body>Unfortunately, bots use DuckDuckGo too. "
        "Please complete the following challenge.</body></html>"
    )
    with patch(
        "app.discovery.search.requests.get",
        return_value=_mock_response(challenge_html),
    ):
        try:
            source.search("ADHD resources", 5)
            assert False, "Should have raised SearchError"
        except SearchError as e:
            assert "challenge" in str(e).lower()
            assert "bypass" in str(e).lower()


def test_duckduckgo_parses_normal_results():
    """DuckDuckGo should still parse normal results when no challenge."""
    source = DuckDuckGoSource(MagicMock())
    normal_html = """
    <html><body>
        <div class="result">
            <a class="result__a" href="https://example.com/adhd-resources">ADHD Resources</a>
            <a class="result__snippet">A curated list of ADHD tools</a>
        </div>
    </body></html>
    """
    with patch(
        "app.discovery.search.requests.get",
        return_value=_mock_response(normal_html),
    ):
        results = source.search("ADHD resources", 5)
    assert len(results) == 1
    assert results[0].url == "https://example.com/adhd-resources"


# ---------- Wikipedia fallback ----------

def test_wikipedia_source_returns_external_links():
    """Wikipedia source should return external resource URLs, not article URLs."""
    source = WikipediaSource(MagicMock())

    # Mock the two API calls: article search + external links
    search_response = _mock_response(
        '{"query":{"search":[{"title":"ADHD"}]}}'
    )
    extlinks_response = _mock_response(
        '{"query":{"pages":[{"extlinks":['
        '{"url":"https://www.additudemag.com/"},'
        '{"url":"https://chadd.org/"},'
        '{"url":"https://www.understood.org/"}]}]}}'
    )

    with patch(
        "app.discovery.search.requests.get",
        side_effect=[search_response, extlinks_response],
    ):
        results = source.search("ADHD", 3)

    assert len(results) == 3
    assert results[0].url == "https://www.additudemag.com/"
    assert results[0].source == "wikipedia"
    # Should NOT return Wikipedia article URLs
    assert all("wikipedia.org" not in r.url for r in results)


def test_wikipedia_source_handles_empty():
    """Wikipedia source should return empty list when no articles found."""
    source = WikipediaSource(MagicMock())
    empty_response = _mock_response('{"query":{"search":[]}}')
    with patch(
        "app.discovery.search.requests.get",
        return_value=empty_response,
    ):
        results = source.search("nonexistent topic xyz", 5)
    assert results == []


def test_wikipedia_source_raises_on_challenge():
    """Wikipedia source should raise SearchError on a challenge."""
    source = WikipediaSource(MagicMock())
    # Challenge text appears in the raw response body
    challenge = _mock_response(
        'Please complete the security check to continue'
    )
    with patch(
        "app.discovery.search.requests.get",
        return_value=challenge,
    ):
        try:
            source.search("ADHD", 5)
            assert False, "Should have raised SearchError"
        except SearchError as e:
            assert "challenge" in str(e).lower()


# ---------- SearchManager fallback integration ----------

def test_search_manager_has_wikipedia_fallback():
    """SearchManager should always include the Wikipedia fallback source."""
    manager = SearchManager()
    source_names = [s.name for s in manager.sources]
    assert "wikipedia" in source_names


def test_search_manager_continues_when_duckduckgo_challenged():
    """When DuckDuckGo is challenged, SearchManager should fall through to Wikipedia."""
    manager = SearchManager()

    # Replace sources with mocks: DDG raises challenge, Wikipedia returns results
    ddg = MagicMock()
    ddg.name = "duckduckgo"
    ddg.search.side_effect = SearchError(
        "DuckDuckGo returned a human-verification challenge; "
        "treating source as unavailable (no bypass attempted)"
    )
    wiki = MagicMock()
    wiki.name = "wikipedia"
    wiki.search.return_value = [
        MagicMock(url="https://example.com/adhd-resources", title="ADHD Resources", snippet="", source="wikipedia")
    ]

    manager.sources = [ddg, wiki]
    results = manager.search("ADHD resources", 5)

    assert len(results) == 1
    assert results[0].url == "https://example.com/adhd-resources"
    ddg.search.assert_called_once()
    wiki.search.assert_called_once()