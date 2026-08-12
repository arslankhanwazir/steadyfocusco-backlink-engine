"""Tests for spam filtering."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.qualification.spam_filter import analyze_spam, is_probably_spam


def test_casino_penalty():
    a = analyze_spam(url="https://spam.com/casino", title="Best casino bonuses")
    assert a.score >= 35
    assert is_probably_spam(a)


def test_essay_service_penalty():
    a = analyze_spam(url="https://spam.com/essay-writing", title="Cheap essay writing service")
    assert a.score >= 35


def test_adult_penalty():
    a = analyze_spam(url="https://spam.com/adult", title="Adult content")
    assert a.score >= 35


def test_pbn_detection():
    a = analyze_spam(url="https://pbn-site.com/post", title="PBN links")
    assert a.score >= 40


def test_clean_site_low_score():
    a = analyze_spam(
        url="https://real-blog.com/adhd-resources",
        title="ADHD resources for families",
    )
    assert a.score < 30
    assert not is_probably_spam(a)


def test_signals_captured():
    a = analyze_spam(url="https://spam.com/casino")
    assert any("casino" in sig for sig in a.signals)


def test_foreign_language_blocked():
    from app.discovery.resource_pages import is_foreign_language

    assert is_foreign_language("Это русский текст для проверки")
    assert not is_foreign_language("Just some normal English text")