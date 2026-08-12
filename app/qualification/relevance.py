"""Topic and page relevance scoring for prospects."""
import logging
import re
from dataclasses import dataclass, field
from typing import Dict, List

from app.config import settings

logger = logging.getLogger(__name__)

# Topic keyword clusters relevant to SteadyFocusCo
TOPIC_KEYWORDS: Dict[str, List[str]] = {
    "adhd": [
        "adhd", "attention deficit", "executive function", "neurodivergent",
        "adult adhd", "adhd organization", "adhd overwhelm", "adhd tools",
    ],
    "brain_dump": [
        "brain dump", "brain dumping", "mental clutter", "mind dump",
        "brain drain", "thought dumping", "mental overload", "overwhelm",
        "clear your mind", "download your brain",
    ],
    "productivity": [
        "productivity", "focus", "concentration", "time management",
        "deep work", "getting things done", "gtd", "pomodoro",
        "task management", "prioritization", "distraction",
    ],
    "students": [
        "student", "study", "homework", "assignments", "exam prep",
        "school", "college", "university", "study skills", "study habits",
        "revision", "note-taking", "academic",
    ],
    "weekly_reset": [
        "weekly reset", "weekly review", "weekly planning", "weekly reflection",
        "weekly check-in", "weekly routine", "sunday reset", "weekly goals",
    ],
    "morning_routine": [
        "morning routine", "morning habits", "daily routine", "morning ritual",
        "morning checklist", "start your day", "daily habits",
    ],
    "printables": [
        "printables", "printable", "planner", "worksheets", "templates",
        "printable planner", "checklist", "tracker",
    ],
    "organization": [
        "organization", "organize", "declutter", "organizing tips",
        "organization system", "getting organized", "systems",
    ],
}


@dataclass
class RelevanceAnalysis:
    """Result of relevance scoring."""

    relevance_score: float = 0.0
    matched_topics: List[str] = field(default_factory=list)
    matched_keywords: List[str] = field(default_factory=list)
    resource_page_intent: float = 0.0


def _tokenize(text: str) -> str:
    """Lowercase and normalize text for matching."""
    return text.lower()


def extract_emails(text: str) -> List[str]:
    """Extract email addresses from text (used for contact discovery)."""
    pattern = r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"
    return list(set(re.findall(pattern, text)))


def analyze_relevance(
    title: str = "",
    snippet: str = "",
    body_text: str = "",
    url: str = "",
) -> RelevanceAnalysis:
    """Score how relevant a page is to SteadyFocusCo topics.

    Returns a relevance score 0-100 and matched topics/keywords.
    """
    text = _tokenize(" ".join([title, snippet, body_text[:3000], url]))
    matched_topics: List[str] = []
    all_matched_keywords: List[str] = []

    for topic, keywords in TOPIC_KEYWORDS.items():
        topic_matches = [kw for kw in keywords if kw in text]
        if topic_matches:
            matched_topics.append(topic)
            all_matched_keywords.extend(topic_matches)

    # No matches at all
    if not all_matched_keywords:
        return RelevanceAnalysis(relevance_score=0.0)

    # Base relevance from matched keyword count (weighted)
    keyword_hits = len(all_matched_keywords)
    topic_hits = len(matched_topics)

    # Score: 0-70 from keyword density/coverage
    keyword_score = min(70.0, keyword_hits * 8.0 + topic_hits * 4.0)

    # Resource-page intent bonus
    resource_intent = 0.0
    resource_text = _tokenize(text)
    resource_terms = [
        "resource", "resources", "tools", "list of", "collection", "roundup",
        "best", "top", "guide", "recommend", "favorite", "curated",
        "directory", "links", "library", "free resources", "helpful",
    ]
    resource_hits = sum(1 for term in resource_terms if term in resource_text)
    resource_intent = min(20.0, resource_hits * 4.0)

    # Strong topic signals
    strong_topics = {"adhd", "brain_dump", "students"}
    strong_hits = sum(1 for t in matched_topics if t in strong_topics)
    strong_bonus = min(10.0, strong_hits * 7.0)

    relevance = min(100.0, keyword_score + resource_intent + strong_bonus)
    return RelevanceAnalysis(
        relevance_score=round(relevance, 1),
        matched_topics=matched_topics,
        matched_keywords=all_matched_keywords,
        resource_page_intent=round(resource_intent, 1),
    )