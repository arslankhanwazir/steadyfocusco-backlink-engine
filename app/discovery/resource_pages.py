"""Discovery of resource pages and link-worthy content pages."""
import logging
import re
from typing import List, Optional
from urllib.parse import urlparse

from app.config import settings
from app.discovery.search import SearchManager, SearchResult, canonical_domain, normalize_url

logger = logging.getLogger(__name__)

# Patterns that indicate a resource/list page
RESOURCE_PATTERNS = [
    r"resource",
    r"resources",
    r"tools?",
    r"list",
    r"directory",
    r"links",
    r"recommend",
    r"favorite",
    r"best",
    r"top",
    r"roundup",
    r"collection",
    r"curated",
    r"guide",
    r"library",
]

# Patterns that indicate pages we should NOT pursue
EXCLUDE_PATTERNS = [
    r"casino",
    r"poker",
    r"gambl",
    r"betting",
    r"adult",
    r"xxx",
    r"porn",
    r"escort",
    r"crypto.*(signup|bonus|airdrop)",
    r"buy.*(backlink|links)",
    r"sell.*(backlink|links)",
    r"link.*(sale|sell)",
    r"guest.?post.*(buy|sell|price)",
    r"essay.*(writing|service|cheap)",
    r"term.?paper.*(writing|service)",
    r"pay.?for.*(essay|homework)",
    r"viagra",
    r"cialis",
    r"pharmacy.*(online|cheap)",
    r"free.*(bitcoin|crypto)",
    r"make.*money.*fast",
    r"get.*rich",
    r"forex.*(signals|robot)",
    r"penis",
    r"weight.?loss.*(pill|supplement)",
    r"hack",
    r"cheat",
    r"crack",
    r"keygen",
    # Exclude archives, social profiles, Wikipedia, government/medical refs
    r"web\.archive",
    r"archive\.org",
    r"wikipedia\.org",
    r"medlineplus",
    r"nih\.gov",
    r"cdc\.gov",
    r"who\.int",
    r"gov\.",
    r"pinterest",
    r"twitter\.com/i/user",
    r"linkedin\.com/in/",
    r"facebook\.com/",
    r"blogspot",
    r"tumblr",
    r"wordpress\.com/\?s=",
    r"spam",
    r"scam",
    r"parked",
    r"under-construction",
    # Exclude non-resource file/media URLs and streaming/video platforms
    # Word-boundary variants are used because is_excluded() matches against
    # the combined URL+title+snippet text, so end-anchoring alone is unreliable.
    r"\.pdf(?=\s|$|\?)",
    r"\.doc(?=\s|$|\?)",
    r"\.docx(?=\s|$|\?)",
    r"\.xls(?=\s|$|\?)",
    r"\.xlsx(?=\s|$|\?)",
    r"\.png(?=\s|$|\?)",
    r"\.jpg(?=\s|$|\?)",
    r"\.jpeg(?=\s|$|\?)",
    r"\.gif(?=\s|$|\?)",
    r"\.zip(?=\s|$|\?)",
    r"\.rar(?=\s|$|\?)",
    r"\.bz2(?=\s|$|\?)",
    r"\.tar\.gz(?=\s|$|\?)",
    r"\.exe(?=\s|$|\?)",
    r"\.dmg(?=\s|$|\?)",
    r"youtube\.com/",
    r"youtu\.be/",
    r"vimeo\.com/",
    r"slideshare\.net/",
    r"issuu\.com/",
    r"docs\.google\.com/",
    r"drive\.google\.com/",
    r"dropbox\.com/",
    r"media\.",
]

# Topics relevant to SteadyFocusCo. Prospects MUST relate to one of these
# to be considered suitable outreach opportunities.
RELEVANT_TOPICS = [
    "adhd",
    "executive function",
    "student",
    "productivity",
    "planner",
    "printables",
    "routine",
    "organize",
    "organizing",
    "focus",
    "brain dump",
    "weekly reset",
    "homework",
    "morning routine",
    "educational",
    "study",
    "time management",
]


def is_resource_page(url: str, title: str = "", snippet: str = "") -> bool:
    """Heuristic check whether a URL/title looks like a resource page."""
    text = f"{url} {title} {snippet}".lower()
    return any(re.search(p, text) for p in RESOURCE_PATTERNS)


def is_excluded(url: str, title: str = "", snippet: str = "") -> bool:
    """Check whether a URL should be excluded from prospects."""
    text = f"{url} {title} {snippet}".lower()
    return any(re.search(p, text) for p in EXCLUDE_PATTERNS)


def is_relevant_topic(url: str, title: str = "", snippet: str = "") -> bool:
    """Check whether a prospect relates to a SteadyFocusCo-relevant topic.

    A prospect is only considered if it appears to be about ADHD, executive
    function, student productivity, planning, routines, printable planners,
    educational resources, etc. This keeps discovery focused on genuine
    editorial/resource opportunities and filters out irrelevant technical,
    file, or commercial pages.
    """
    text = f"{url} {title} {snippet}".lower()
    return any(re.search(topic, text) for topic in RELEVANT_TOPICS)


def is_foreign_language(text: str) -> bool:
    """Rough heuristic: detect non-Latin scripts (Cyrillic, CJK, Arabic, etc.)."""
    # Count non-ASCII letters
    non_ascii = sum(1 for ch in text if ord(ch) > 127)
    if not text:
        return False
    return (non_ascii / max(len(text), 1)) > 0.3


class ResourcePageDiscoverer:
    """Discovers resource pages via search queries."""

    def __init__(self, search_manager: Optional[SearchManager] = None) -> None:
        self.search = search_manager or SearchManager()

    def discover(
        self,
        queries: List[str],
        max_results_per_query: Optional[int] = None,
    ) -> List[SearchResult]:
        """Run discovery queries and return deduplicated, filtered results."""
        max_results = max_results_per_query or settings.discovery_max_results
        seen: set = set()
        results: List[SearchResult] = []
        for query in queries:
            try:
                query_results = self.search.search(query, max_results)
            except Exception as e:
                logger.warning("Discovery query %r failed: %s", query, e)
                continue
            for r in query_results:
                norm = normalize_url(r.url)
                if not norm or norm in seen:
                    continue
                if is_excluded(r.url, r.title, r.snippet):
                    continue
                if is_foreign_language(f"{r.title} {r.snippet}"):
                    continue
                # Only keep prospects relevant to SteadyFocusCo topics
                if not is_relevant_topic(r.url, r.title, r.snippet):
                    continue
                seen.add(norm)
                results.append(r)
        return results
