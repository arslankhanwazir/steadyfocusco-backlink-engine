"""Quality scoring and overall prospect scoring for prospects.

Computes:
  - quality_score (0-100): how trustworthy/substantive a site appears
  - overall_score  (0-100): weighted combination of relevance, quality,
    and (100 - spam)
"""
import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

from app.config import settings
from app.qualification.relevance import RelevanceAnalysis
from app.qualification.spam_filter import SpamAnalysis

logger = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (compatible; SteadyFocusCoBacklinkEngine/1.0; "
    "+https://steadyfocusco.relaxin.workers.dev/; respectful-bot)"
)

# Weight configuration for overall score (transparent)
WEIGHTS = {
    "relevance": 0.50,
    "quality": 0.30,
    "not_spam": 0.20,  # (100 - spam_score) / 100
}


@dataclass
class ContentSignal:
    """Signals extracted from fetching a page."""

    has_substantive_text: bool = False
    word_count: int = 0
    has_editorial_content: bool = False
    has_resource_section: bool = False
    outbound_links: int = 0
    has_contact_page: bool = False
    has_about_page: bool = False
    page_title: str = ""
    meta_description: str = ""
    body_text: str = ""
    fetched: bool = False
    fetch_error: str = ""


def fetch_page(url: str, timeout: Optional[int] = None) -> Optional[requests.Response]:
    """Fetch a page conservatively (timeout, no aggressive behavior)."""
    timeout = timeout or settings.discovery_timeout
    try:
        resp = requests.get(
            url,
            headers={"User-Agent": USER_AGENT},
            timeout=timeout,
            allow_redirects=True,
        )
        if resp.status_code == 200:
            return resp
        logger.debug("Fetch %s returned status %s", url, resp.status_code)
        return None
    except requests.RequestException as e:
        logger.debug("Fetch %s failed: %s", url, e)
        return None


def extract_content_signal(url: str) -> ContentSignal:
    """Fetch a page and extract signals relevant to quality scoring."""
    signal = ContentSignal()
    resp = fetch_page(url)
    if resp is None:
        signal.fetch_error = "fetch_failed"
        return signal
    signal.fetched = True

    try:
        soup = BeautifulSoup(resp.text, "lxml")
    except Exception as e:
        signal.fetch_error = f"parse_failed:{e}"
        return signal

    # Title
    title_tag = soup.find("title")
    signal.page_title = title_tag.get_text(strip=True) if title_tag else ""

    # Meta description
    meta = soup.find("meta", attrs={"name": "description"})
    signal.meta_description = meta.get("content", "") if meta else ""

    # Main body text
    for unwanted in soup.find_all(["script", "style", "noscript", "header", "footer", "nav"]):
        unwanted.decompose()
    body_text = soup.get_text(separator=" ", strip=True)
    signal.body_text = body_text
    words = body_text.split()
    signal.word_count = len(words)
    signal.has_substantive_text = signal.word_count >= 300

    # Outbound links (a href to other domains)
    links = set()
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if href.startswith("http"):
            host = urlparse(href).netloc
            if host and host != urlparse(url).netloc:
                links.add(host)
    signal.outbound_links = len(links)

    # Editorial/resource section detection
    text_lower = body_text.lower()
    signal.has_editorial_content = any(
        term in text_lower for term in ["article", "blog", "guide", "about us", "our story"]
    )
    signal.has_resource_section = any(
        term in text_lower for term in ["resources", "tools", "recommended", "helpful links"]
    )

    # Contact and about links
    for a in soup.find_all("a", href=True):
        href_lower = a["href"].lower()
        text_lower2 = a.get_text().lower()
        if "contact" in href_lower or "contact" in text_lower2:
            signal.has_contact_page = True
        if "/about" in href_lower or "about" in text_lower2:
            signal.has_about_page = True

    return signal


def compute_quality_score(signal: ContentSignal) -> float:
    """Compute quality score (0-100) from content signals."""
    if not signal.fetched:
        return max(0.0, 20.0)  # can't fetch, low quality assumption

    score = 30.0  # base

    if signal.has_substantive_text:
        score += 20

    # Word count bonus (capped)
    if signal.word_count >= 1000:
        score += 15
    elif signal.word_count >= 500:
        score += 10

    if signal.has_editorial_content:
        score += 5
    if signal.has_resource_section:
        score += 5
    if signal.has_contact_page:
        score += 5
    if signal.has_about_page:
        score += 5

    # Outbound links: moderate is good, extreme (link farm like) is bad
    if 5 <= signal.outbound_links <= 100:
        score += 10
    elif signal.outbound_links > 1000:
        score -= 30  # likely a directory/link farm

    return max(0.0, min(100.0, round(score, 1)))


@dataclass
class QualificationResult:
    """Full qualification output for one prospect."""

    relevance_score: float
    quality_score: float
    spam_score: float
    overall_score: float
    qualified: bool
    rejected_reasons: List[str] = field(default_factory=list)
    target_page: str = ""
    opportunity_type: str = "unknown"
    fetched_signal: Optional[ContentSignal] = None


def score_prospect(
    url: str,
    title: str = "",
    snippet: str = "",
    relevance: Optional[RelevanceAnalysis] = None,
    spam: Optional[SpamAnalysis] = None,
    fetch_content: bool = True,
) -> QualificationResult:
    """Full qualification pipeline for a single prospect URL."""
    reasons: List[str] = []

    # 1. If not provided, compute relevance and spam from title/snippet
    if relevance is None:
        from app.qualification.relevance import analyze_relevance

        relevance = analyze_relevance(title=title, snippet=snippet, url=url)
    if spam is None:
        from app.qualification.spam_filter import analyze_spam

        spam = analyze_spam(url, title=title, snippet=snippet)

    # 2. Fetch content for quality signals (best effort)
    signal = None
    if fetch_content:
        signal = extract_content_signal(url)
        if signal and signal.fetched:
            # Re-run relevance with actual body text for better accuracy
            relevance = analyze_relevance(
                title=signal.page_title or title,
                snippet=signal.meta_description or snippet,
                body_text=signal.body_text,
                url=url,
            )
            spam = analyze_spam(
                url, title=signal.page_title or title,
                snippet=signal.meta_description or snippet,
                body_text=signal.body_text,
            )

    quality_score = compute_quality_score(signal) if signal else 40.0
    if signal and not signal.fetched:
        reasons.append("page_fetch_failed")

    # 3. Compute overall weighted score
    not_spam_component = (100.0 - spam.score) / 100.0
    overall = (
        WEIGHTS["relevance"] * relevance.relevance_score
        + WEIGHTS["quality"] * quality_score
        + WEIGHTS["not_spam"] * not_spam_component * 100.0
    )

    # 4. Apply strict penalties
    from app.qualification.spam_filter import is_probably_spam

    if is_probably_spam(spam):
        reasons.append("spam_detected")
        overall -= 50

    if relevance.relevance_score < 30:
        reasons.append("low_relevance")
        overall -= 20

    if quality_score < 40 and signal and signal.fetched:
        reasons.append("low_quality")
        overall -= 15

    overall = max(0.0, min(100.0, round(overall, 1)))
    qualified = overall >= settings.min_overall_score and not reasons_in_auto_reject(reasons)

    return QualificationResult(
        relevance_score=round(relevance.relevance_score, 1),
        quality_score=round(quality_score, 1),
        spam_score=round(spam.score, 1),
        overall_score=overall,
        qualified=qualified,
        rejected_reasons=reasons,
        fetched_signal=signal,
    )


def reasons_in_auto_reject(reasons: List[str]) -> bool:
    """Reasons that force rejection regardless of score."""
    return "spam_detected" in reasons