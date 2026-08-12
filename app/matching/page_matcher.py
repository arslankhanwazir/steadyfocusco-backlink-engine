"""Automatically match a prospect to the most relevant SteadyFocusCo page.

Uses keyword overlap between the prospect's content and each target
page's keyword profile. If confidence is below the configured threshold,
the prospect is marked `needs_review` instead of auto-matching.
"""
import logging
from dataclasses import dataclass, field
from typing import List, Optional

from app.config import settings

logger = logging.getLogger(__name__)

# Keyword profiles per target page slug (used for matching)
PAGE_KEYWORDS: dict = {
    "brain-dump": [
        "brain dump", "brain dumping", "mental clutter", "mind dump",
        "overwhelm", "mental overload", "clear your mind", "download your brain",
        "thought dumping", "brain drain", "adhd overwhelm",
    ],
    "adhd": [
        "adhd", "attention deficit", "executive function", "neurodivergent",
        "adult adhd", "adhd organization", "adhd tools", "adhd resources",
        "adhd tips", "adhd strategies",
    ],
    "students": [
        "student", "study", "school", "college", "university",
        "study skills", "study habits", "academic", "student organization",
        "student productivity", "exam prep",
    ],
    "productivity": [
        "productivity", "focus", "concentration", "time management",
        "deep work", "getting things done", "gtd", "pomodoro",
        "task management", "prioritization", "distraction", "focus tools",
    ],
    "weekly-reset": [
        "weekly reset", "weekly review", "weekly planning", "weekly reflection",
        "weekly check-in", "weekly routine", "sunday reset", "weekly goals",
        "weekly planner", "weekly schedule",
    ],
    "homework-breakdown": [
        "homework", "homework help", "assignment", "assignment breakdown",
        "study plan", "homework plan", "break down tasks", "task breakdown",
        "homework routine", "homework strategies",
    ],
    "morning-routine": [
        "morning routine", "morning habits", "daily routine", "morning ritual",
        "morning checklist", "start your day", "daily habits", "morning routine adhd",
    ],
    "printables": [
        "printables", "printable", "planner", "worksheets", "templates",
        "printable planner", "checklist", "tracker", "printable worksheets",
    ],
    "guides": [
        "guide", "guides", "how to", "tutorial", "walkthrough",
        "step by step", "beginner guide", "ultimate guide",
    ],
}


@dataclass
class MatchResult:
    """Result of page matching."""

    target_slug: str = ""
    target_url: str = ""
    confidence: float = 0.0
    matched_keywords: List[str] = field(default_factory=list)
    needs_review: bool = False


def _normalize(text: str) -> str:
    return " ".join(text.lower().split())


def match_page(
    title: str = "",
    snippet: str = "",
    body_text: str = "",
    url: str = "",
    confidence_threshold: Optional[float] = None,
) -> MatchResult:
    """Match a prospect to the best SteadyFocusCo target page.

    Returns a MatchResult. If confidence is below the threshold,
    needs_review is True and target_slug is empty.
    """
    threshold = confidence_threshold if confidence_threshold is not None else settings.page_match_confidence
    text = _normalize(" ".join([title, snippet, body_text[:3000], url]))

    best_slug = ""
    best_score = 0.0
    best_keywords: List[str] = []

    for slug, keywords in PAGE_KEYWORDS.items():
        matches = [kw for kw in keywords if kw in text]
        if not matches:
            continue
        # Score: keyword hits weighted by keyword length (longer = more specific)
        score = sum(len(kw.split()) for kw in matches) + len(matches) * 0.5
        if score > best_score:
            best_score = score
            best_slug = slug
            best_keywords = matches

    if not best_slug:
        return MatchResult(needs_review=True)

    # Normalize confidence to 0-1
    # A strong match (2+ multi-word keywords) should give confidence >= 0.6
    max_possible = 8.0  # heuristic cap
    confidence = min(1.0, best_score / max_possible)

    target_page = settings.target_page_by_slug(best_slug)
    target_url = target_page["url"] if target_page else ""

    needs_review = confidence < threshold
    return MatchResult(
        target_slug=best_slug if not needs_review else "",
        target_url=target_url if not needs_review else "",
        confidence=round(confidence, 3),
        matched_keywords=best_keywords,
        needs_review=needs_review,
    )