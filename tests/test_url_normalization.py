"""Tests for URL normalization and deduplication."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.discovery.search import canonical_domain, normalize_url


def test_normalize_lowercases_scheme_and_host():
    assert normalize_url("HTTPS://Example.COM/Path") == "https://example.com/Path"


def test_normalize_strips_fragment():
    assert normalize_url("https://example.com/page#section") == "https://example.com/page"


def test_normalize_removes_trailing_slash():
    assert normalize_url("https://example.com/page/") == "https://example.com/page"


def test_normalize_keeps_root_slash():
    assert normalize_url("https://example.com") == "https://example.com/"


def test_normalize_removes_default_ports():
    assert normalize_url("https://example.com:443/page") == "https://example.com/page"
    assert normalize_url("http://example.com:80/page") == "http://example.com/page"


def test_normalize_keeps_query():
    assert normalize_url("https://example.com/page?q=1") == "https://example.com/page?q=1"


def test_canonical_domain_strips_www():
    assert canonical_domain("https://www.example.com/page") == "example.com"


def test_canonical_domain_keeps_subdomain():
    assert canonical_domain("https://blog.example.com/page") == "blog.example.com"


def test_dedup_same_url_host_case_normalized():
    # Host case is normalized, path case is preserved (URLs are case-sensitive)
    a = normalize_url("https://Example.com/Page")
    assert a == "https://example.com/Page"
    b = normalize_url("https://example.com/Page")
    assert a == b
