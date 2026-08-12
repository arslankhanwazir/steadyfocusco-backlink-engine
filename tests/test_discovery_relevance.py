"""Tests for the SteadyFocusCo discovery relevance filter."""
from app.discovery.resource_pages import (
    ResourcePageDiscoverer,
    is_excluded,
    is_relevant_topic,
)
from app.discovery.search import SearchResult


class _FakeSearchManager:
    """A search manager stub that returns fixed results for tests."""

    def __init__(self, results):
        self._results = results

    def search(self, query, max_results=None):
        return self._results


def test_relevant_topic_adhd():
    assert is_relevant_topic(
        "https://example.com/adhd-resources",
        "ADHD Resources for Adults",
        "Tools and strategies for executive function",
    )


def test_relevant_topic_student_productivity():
    assert is_relevant_topic(
        "https://example.com/study-tips",
        "Student Productivity Guide",
        "Organizing your study routine",
    )


def test_relevant_topic_printables():
    assert is_relevant_topic(
        "https://example.com/printable-planners",
        "Free Printable Planners",
        "Weekly planner templates",
    )


def test_relevant_topic_false_for_technical():
    assert not is_relevant_topic(
        "https://example.com/dec/pdp11/manual.pdf",
        "List of file formats",
        "External link curated on Wikipedia article",
    )


def test_relevant_topic_false_for_unrelated():
    assert not is_relevant_topic(
        "https://example.com/bitsavers/pdp11",
        "DEC System User Guide",
        "Technical hardware documentation",
    )


def test_excluded_pdf_and_technical():
    # PDFs and irrelevant technical docs must be excluded
    assert is_excluded("https://example.com/file.pdf", "A PDF doc", "")
    assert is_excluded("https://example.com/archive.org/page", "Archive", "")


def test_discover_filters_irrelevant():
    """Discover should drop results that are not relevant to SteadyFocusCo."""
    fake = _FakeSearchManager(
        [
            SearchResult(
                url="https://example.com/adhd-resources",
                title="ADHD Resources",
                snippet="executive function tools for students",
                source="duckduckgo",
            ),
            SearchResult(
                url="https://example.com/irrelevant-tech.pdf",
                title="List of file formats",
                snippet="External link curated on Wikipedia article",
                source="wikipedia",
            ),
        ]
    )
    discoverer = ResourcePageDiscoverer(search_manager=fake)
    results = discoverer.discover(["test"], max_results_per_query=10)
    urls = [r.url for r in results]
    assert "https://example.com/adhd-resources" in urls
    assert "https://example.com/irrelevant-tech.pdf" not in urls


def test_discover_excludes_irrelevant_only():
    """All-irrelevant input should produce zero results."""
    fake = _FakeSearchManager(
        [
            SearchResult(
                url="https://example.com/pdp11-manual",
                title="DEC System Guide",
                snippet="technical hardware documentation",
                source="wikipedia",
            ),
        ]
    )
    discoverer = ResourcePageDiscoverer(search_manager=fake)
    results = discoverer.discover(["test"], max_results_per_query=10)
    assert results == []