"""Spam detection for prospects.

Assigns a spam_score (0-100, higher = more likely spam) based on
heuristics about the URL, title, and content.
"""
import logging
import re
from dataclasses import dataclass
from typing import List

logger = logging.getLogger(__name__)

HEAVY_PENALTY_PATTERNS = [
    r"casino",
    r"poker",
    r"gambl",
    r"betting",
    r"sportsbook",
    r"adult",
    r"xxx",
    r"porn",
    r"escort",
    r"dating",
    r"crypto.*(signup|bonus|airdrop|giveaway)",
    r"bitcoin.*(bonus|giveaway)",
    r"forex.*(signals|robot|expert)",
    r"buy.*(backlink|links|guest.?post)",
    r"sell.*(backlink|links|guest.?post)",
    r"cheap.*(links|backlink|guest.?post)",
    r"guest.?post.*(cheap|price|buy|sell)",
    r"paid.*(links|backlinks)",
    r"link.*(package|sale|seller)",
    r"essay.*(writing|service|cheap|help)",
    r"term.?paper.*(writing|service)",
    r"pay.?for.*(essay|homework|paper)",
    r"do.?my.*(homework|essay)",
    r"viagra",
    r"cialis",
    r"levitra",
    r"pharmacy.*online",
    r"free.*(bitcoin|crypto|ethereum)",
    r"make.*money.*fast",
    r"get.?rich",
    r"work.?from.?home.*(earn|money|fast)",
    r"penis",
    r"male.*enhancement",
    r"weight.?loss.*(pill|supplement|gimmick)",
    r"replica.*(watch|bag|sunglasses)",
    r"crack.*(software|password)",
    r"keygen",
    r"hack.*(instagram|whatsapp|facebook|password)",
    r"cheat.*(exam|test|game)",
    r"test.?answers",
    r"exam.*answers",
    r"dumps.*(exam|test)",
]

MEDIUM_PENALTY_PATTERNS = [
    r"free.*(lead|traffic|visitor)",
    r"buy.*traffic",
    r"seo.*(cheap|package|services)",
    r"link.*building.*(service|cheap)",
    r"directory.*(free|submit)",
    r"web.?directory",
    r"article.*directory",
    r"social.?bookmark",
    r"guest.?post.*(service|platform|market)",
    r"spinner",
    r"article.*spinner",
    r"autoblog",
    r"content.*spinning",
]


@dataclass
class SpamAnalysis:
    score: float
    signals: List[str] = None

    def __post_init__(self):
        if self.signals is None:
            self.signals = []


def analyze_spam(url: str, title: str = "", snippet: str = "", body_text: str = "") -> SpamAnalysis:
    """Compute a spam score (0-100). Higher = more likely spam."""
    text = " ".join([url, title, snippet, body_text[:2000]]).lower()
    signals: List[str] = []
    score = 0.0

    for pattern in HEAVY_PENALTY_PATTERNS:
        if re.search(pattern, text):
            signals.append(f"heavy_pattern:{pattern}")
            score += 35

    for pattern in MEDIUM_PENALTY_PATTERNS:
        if re.search(pattern, text):
            signals.append(f"medium_pattern:{pattern}")
            score += 15

    # Quick signals
    if "pbn" in text or "private blog network" in text:
        signals.append("pbn")
        score += 40

    if "link farm" in text or "linkfarm" in text:
        signals.append("link_farm")
        score += 40

    if "do follow" in text or "dofollow" in text:
        signals.append("dofollow_mention")
        score += 10

    if "reciprocal" in text and "link" in text:
        signals.append("reciprocal_links")
        score += 10

    # URL heuristics
    if re.search(r"\d{4,}", url):  # many digits in URL
        signals.append("digits_in_url")
        score += 5

    if re.search(r"(?=.*\d)(?=.*[a-z])[a-z0-9-]{20,}\.html?$", url):
        signals.append("randomized_slug")
        score += 5

    # Cap at 100
    score = min(score, 100.0)
    return SpamAnalysis(score=round(score, 1), signals=signals)


def is_probably_spam(analysis: SpamAnalysis, threshold: float = 35.0) -> bool:
    """Whether a prospect should be auto-rejected for spam.

    A single heavy penalty pattern (>=35) is enough to trigger rejection.
    """
    return analysis.score >= threshold
