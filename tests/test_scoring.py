"""Tests for relevance, quality, and overall scoring."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.qualification.relevance import analyze_relevance, extract_emails
from app.qualification.scorer import WEIGHTS, compute_quality_score, score_prospect, ContentSignal
from app.qualification.spam_filter import analyze_spam, is_probably_spam


def test_relevance_high_for_adhd_page():
    result = analyze_relevance(
        title="Best ADHD Resources and Tools",
        snippet="A curated list of ADHD tools, organization tips, and resources for adults.",
        url="https://example.com/adhd-resources",
    )
    assert result.relevance_score > 50
    assert "adhd" in result.matched_topics


def test_relevance_zero_for_unrelated():
    result = analyze_relevance(
        title="Synthetic engine oil reviews",
        snippet="Reviews of the best motor oils for cars.",
        url="https://example.com/oil",
    )
    assert result.relevance_score == 0
    assert result.matched_topics == []


def test_relevance_brain_dump():
    result = analyze_relevance(
        title="How to Brain Dump to Clear Mental Clutter",
        snippet="Brain dumping technique to reduce overwhelm and clear your mind.",
        url="https://example.com/brain-dump",
    )
    assert result.relevance_score > 50
    assert "brain_dump" in result.matched_topics


def test_extract_emails():
    emails = extract_emails("Contact us at hello@example.com or support@example.org")
    assert "hello@example.com" in emails
    assert "support@example.org" in emails


def test_spam_detection_casino():
    analysis = analyze_spam(
        url="https://casino-spam.com/best-casino",
        title="Best Online Casino Bonuses",
    )
    assert analysis.score >= 35
    assert is_probably_spam(analysis)


def test_spam_detection_spam_free():
    analysis = analyze_spam(
        url="https://good-site.com/adhd-products",
        title="Helpful ADHD products and tips",
    )
    assert analysis.score < 30
    assert not is_probably_spam(analysis)


def test_quality_score_empty_signal():
    signal = ContentSignal()
    score = compute_quality_score(signal)
    assert score == 20.0  # base assumption for unfetchable


def test_quality_score_substantive():
    signal = ContentSignal(
        fetched=True,
        word_count=1200,
        has_substantive_text=True,
        has_editorial_content=True,
        has_resource_section=True,
        has_contact_page=True,
        has_about_page=True,
        outbound_links=20,
    )
    score = compute_quality_score(signal)
    assert score >= 80


def test_quality_score_link_farm():
    signal = ContentSignal(
        fetched=True,
        word_count=50,
        outbound_links=5000,
    )
    score = compute_quality_score(signal)
    assert score < 50


def test_weights_sum_to_one():
    assert abs(sum(WEIGHTS.values()) - 1.0) < 1e-6


def test_score_prospect_unrelated_no_fetch():
    # Won't fetch URL (no network), tests basic scoring pipeline
    result = score_prospect(
        url="https://example.com/car-parts",
        title="Best car parts",
        snippet="Car parts store",
        fetch_content=False,
    )
    assert result.overall_score < 50
    assert not result.qualified