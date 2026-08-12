"""Competitor backlink discovery.

Finds pages that link to known competitor/related sites in the ADHD,
productivity, and student space, which are likely to also be relevant
for SteadyFocusCo resources.
"""
import logging
from typing import List, Optional

from app.config import settings
from app.discovery.search import SearchManager, SearchResult, normalize_url

logger = logging.getLogger(__name__)

# Known relevant sites in the space (public, well-known resources)
COMPETITOR_DOMAINS = [
    "additudemag.com",
    "chadd.org",
    "understood.org",
    "childmind.org",
    "verywellmind.com",
    "healthline.com",
    "psychologytoday.com",
    "todoist.com",
    "notion.so",
    "trello.com",
    "asana.com",
    "forestapp.cc",
    "freedom.to",
    "brain.fm",
    "calm.com",
    "headspace.com",
    "khanacademy.org",
    "quizlet.com",
    "studocu.com",
    "coursera.org",
    "edx.org",
]


class CompetitorDiscoverer:
    """Discovers pages linking to competitor/related sites."""

    def __init__(self, search_manager: Optional[SearchManager] = None) -> None:
        self.search = search_manager or SearchManager()

    def discover(
        self,
        domains: Optional[List[str]] = None,
        max_results_per_query: Optional[int] = None,
    ) -> List[SearchResult]:
        """Search for pages that reference known relevant sites."""
        domains = domains or COMPETITOR_DOMAINS
        max_results = max_results_per_query or settings.discovery_max_results
        seen: set = set()
        results: List[SearchResult] = []
        for domain in domains:
            # Query for pages that link to or mention the domain
            queries = [
                f'"{domain}" resources',
                f'"{domain}" tools',
                f'"{domain}" recommended',
                f'"{domain}" links',
            ]
            for query in queries:
                try:
                    query_results = self.search.search(query, max_results)
                except Exception as e:
                    logger.warning("Competitor query %r failed: %s", query, e)
                    continue
                for r in query_results:
                    norm = normalize_url(r.url)
                    if not norm or norm in seen:
                        continue
                    # Skip the competitor's own domain
                    if domain in norm:
                        continue
                    seen.add(norm)
                    results.append(r)
        return results