"""Search abstraction supporting multiple public discovery sources.

Sources are tried in order; if one is unavailable the system continues
with the next. All requests are conservative (rate-limited, timeouts,
no aggressive scraping).
"""
import logging
import time
from dataclasses import dataclass, field
from typing import List, Optional
from urllib.parse import quote_plus, urlparse

import requests
from bs4 import BeautifulSoup

from app.config import settings

logger = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (compatible; SteadyFocusCoBacklinkEngine/1.0; "
    "+https://steadyfocusco.relaxin.workers.dev/; respectful-bot)"
)


@dataclass
class SearchResult:
    url: str
    title: str = ""
    snippet: str = ""
    source: str = ""


class SearchError(Exception):
    """Raised when a search source fails."""


# Phrases that indicate a human-verification / CAPTCHA challenge page.
# We never attempt to bypass these; we treat the source as unavailable.
CHALLENGE_PHRASES = [
    "complete the following challenge",
    "unfortunately, bots use",
    "captcha",
    "verify you are human",
    "are you a robot",
    "anomaly detected",
    "access denied",
    "challenge platform",
    "please complete the security check",
]


def is_challenge_response(text: str) -> bool:
    """Detect whether a response body is a human-verification/CAPTCHA challenge.

    Returns True if the text looks like a bot challenge. We never attempt to
    solve or bypass these; callers should treat the source as unavailable.
    """
    if not text:
        return False
    lower = text.lower()
    return any(phrase in lower for phrase in CHALLENGE_PHRASES)


def normalize_url(url: str) -> str:
    """Normalize a URL for deduplication: lowercase scheme/host/path, strip fragments."""
    try:
        parsed = urlparse(url.strip())
        scheme = (parsed.scheme or "https").lower()
        host = (parsed.netloc or "").lower()
        # Remove default ports
        if host.endswith(":80") and scheme == "http":
            host = host[:-3]
        elif host.endswith(":443") and scheme == "https":
            host = host[:-4]
        path = parsed.path or "/"
        # Remove trailing slash except root
        if len(path) > 1 and path.endswith("/"):
            path = path[:-1]
        query = parsed.query
        fragment = ""
        return f"{scheme}://{host}{path}" + (f"?{query}" if query else "") + fragment
    except Exception:
        return url.strip()


def canonical_domain(url: str) -> str:
    """Extract the registrable-ish domain (host minus www)."""
    try:
        host = urlparse(url).netloc.lower()
        if host.startswith("www."):
            host = host[4:]
        return host
    except Exception:
        return url


class _RateLimiter:
    """Simple conservative rate limiter."""

    def __init__(self, min_interval: float) -> None:
        self.min_interval = min_interval
        self._last = 0.0

    def wait(self) -> None:
        elapsed = time.monotonic() - self._last
        if elapsed < self.min_interval:
            time.sleep(self.min_interval - elapsed)
        self._last = time.monotonic()


class DuckDuckGoSource:
    """Free DuckDuckGo HTML search. No API key required."""

    name = "duckduckgo"
    base_url = "https://html.duckduckgo.com/html/"

    def __init__(self, rate_limiter: _RateLimiter) -> None:
        self.rate_limiter = rate_limiter

    def search(self, query: str, max_results: int) -> List[SearchResult]:
        self.rate_limiter.wait()
        params = {"q": query, "kl": "us-en"}
        headers = {"User-Agent": USER_AGENT}
        try:
            resp = requests.get(
                self.base_url,
                params=params,
                headers=headers,
                timeout=settings.discovery_timeout,
            )
            resp.raise_for_status()
        except requests.RequestException as e:
            raise SearchError(f"DuckDuckGo request failed: {e}")

        # If DuckDuckGo returns a human-verification/CAPTCHA challenge,
        # we do NOT attempt to bypass it. We treat the source as unavailable.
        if is_challenge_response(resp.text):
            raise SearchError(
                "DuckDuckGo returned a human-verification challenge; "
                "treating source as unavailable (no bypass attempted)"
            )

        soup = BeautifulSoup(resp.text, "lxml")
        results: List[SearchResult] = []
        for result in soup.select(".result")[:max_results]:
            link = result.select_one("a.result__a")
            if not link:
                continue
            url = link.get("href", "")
            # DuckDuckGo wraps URLs in redirect links
            if "uddg=" in url:
                from urllib.parse import parse_qs, urlparse as _up

                qs = parse_qs(_up(url).query)
                url = qs.get("uddg", [""])[0]
            title = link.get_text(strip=True)
            snippet_el = result.select_one(".result__snippet")
            snippet = snippet_el.get_text(strip=True) if snippet_el else ""
            if url:
                results.append(
                    SearchResult(url=url, title=title, snippet=snippet, source=self.name)
                )
        return results


class BraveSource:
    """Brave Search API (free tier). Requires BRAVE_API_KEY."""

    name = "brave"
    base_url = "https://api.search.brave.com/res/v1/web/search"

    def __init__(self, api_key: str, rate_limiter: _RateLimiter) -> None:
        self.api_key = api_key
        self.rate_limiter = rate_limiter

    def search(self, query: str, max_results: int) -> List[SearchResult]:
        if not self.api_key:
            raise SearchError("Brave API key not configured")
        self.rate_limiter.wait()
        headers = {
            "X-Subscription-Token": self.api_key,
            "Accept": "application/json",
        }
        params = {"q": query, "count": min(max_results, 20)}
        try:
            resp = requests.get(
                self.base_url,
                headers=headers,
                params=params,
                timeout=settings.discovery_timeout,
            )
            resp.raise_for_status()
            data = resp.json()
        except requests.RequestException as e:
            raise SearchError(f"Brave request failed: {e}")
        except ValueError as e:
            raise SearchError(f"Brave returned invalid JSON: {e}")

        results: List[SearchResult] = []
        for item in data.get("web", {}).get("results", [])[:max_results]:
            results.append(
                SearchResult(
                    url=item.get("url", ""),
                    title=item.get("title", ""),
                    snippet=item.get("description", ""),
                    source=self.name,
                )
            )
        return results


class SerperSource:
    """Serper.dev API (free tier). Requires SERPER_API_KEY."""

    name = "serper"
    base_url = "https://google.serper.dev/search"

    def __init__(self, api_key: str, rate_limiter: _RateLimiter) -> None:
        self.api_key = api_key
        self.rate_limiter = rate_limiter

    def search(self, query: str, max_results: int) -> List[SearchResult]:
        if not self.api_key:
            raise SearchError("Serper API key not configured")
        self.rate_limiter.wait()
        headers = {
            "X-API-KEY": self.api_key,
            "Content-Type": "application/json",
        }
        payload = {"q": query, "num": min(max_results, 20)}
        try:
            resp = requests.post(
                self.base_url,
                headers=headers,
                json=payload,
                timeout=settings.discovery_timeout,
            )
            resp.raise_for_status()
            data = resp.json()
        except requests.RequestException as e:
            raise SearchError(f"Serper request failed: {e}")
        except ValueError as e:
            raise SearchError(f"Serper returned invalid JSON: {e}")

        results: List[SearchResult] = []
        for item in data.get("organic", [])[:max_results]:
            results.append(
                SearchResult(
                    url=item.get("link", ""),
                    title=item.get("title", ""),
                    snippet=item.get("snippet", ""),
                    source=self.name,
                )
            )
        return results


class WikipediaSource:
    """Free Wikipedia external-links discovery via the MediaWiki API.

    Uses Wikipedia's public, no-key API to find relevant articles, then
    returns the EXTERNAL links those articles point to. This surfaces
    real, editor-curated resource pages (not Wikipedia articles) that are
    excellent backlink prospects. It is a legitimate, non-CAPTCHA source
    that does not require bypassing any anti-bot protection.
    """

    name = "wikipedia"
    base_url = "https://en.wikipedia.org/w/api.php"

    def __init__(self, rate_limiter: _RateLimiter) -> None:
        self.rate_limiter = rate_limiter

    def _api_get(self, params: dict) -> dict:
        """Perform a rate-limited GET against the MediaWiki API."""
        self.rate_limiter.wait()
        headers = {"User-Agent": USER_AGENT}
        try:
            resp = requests.get(
                self.base_url,
                params=params,
                headers=headers,
                timeout=settings.discovery_timeout,
            )
            resp.raise_for_status()
        except requests.RequestException as e:
            raise SearchError(f"Wikipedia request failed: {e}")

        # If Wikipedia returns a challenge (unlikely), treat as unavailable.
        if is_challenge_response(resp.text):
            raise SearchError(
                "Wikipedia returned a human-verification challenge; "
                "treating source as unavailable (no bypass attempted)"
            )

        try:
            return resp.json()
        except ValueError as e:
            raise SearchError(f"Wikipedia returned invalid JSON: {e}")

    def _find_articles(self, query: str, limit: int) -> List[str]:
        """Find Wikipedia article titles relevant to the query."""
        data = self._api_get(
            {
                "action": "query",
                "list": "search",
                "srsearch": query,
                "srlimit": min(limit, 5),
                "format": "json",
                "formatversion": "2",
            }
        )
        return [item.get("title", "") for item in data.get("query", {}).get("search", [])]

    def _external_links(self, title: str, limit: int) -> List[SearchResult]:
        """Fetch external links from a Wikipedia article."""
        data = self._api_get(
            {
                "action": "query",
                "titles": title,
                "prop": "extlinks",
                "ellimit": min(limit, 20),
                "format": "json",
                "formatversion": "2",
            }
        )
        pages = data.get("query", {}).get("pages", [])
        results: List[SearchResult] = []
        for page in pages:
            for link in page.get("extlinks", [])[:limit]:
                # formatversion=2 returns extlinks as {"url": ...}
                url = link.get("url", "") or link.get("*", "")
                if not url:
                    continue
                results.append(
                    SearchResult(
                        url=url,
                        title=title,
                        snippet="External link curated on Wikipedia article",
                        source=self.name,
                    )
                )
        return results

    def search(self, query: str, max_results: int) -> List[SearchResult]:
        """Return external resource URLs from Wikipedia articles relevant to query."""
        articles = self._find_articles(query, max_results)
        results: List[SearchResult] = []
        for title in articles:
            if len(results) >= max_results:
                break
            try:
                ext = self._external_links(title, max_results - len(results))
            except SearchError as e:
                logger.warning("Wikipedia external links for %r failed: %s", title, e)
                continue
            results.extend(ext)
        return results[:max_results]


class SearchManager:
    """Coordinates multiple search sources with deduplication."""

    def __init__(self) -> None:
        self.rate_limiter = _RateLimiter(settings.discovery_rate_limit)
        self.sources: List = []
        # DuckDuckGo is free (no key). It may occasionally return a CAPTCHA
        # challenge; challenge detection handles that gracefully.
        if settings.duckduckgo_enabled:
            self.sources.append(DuckDuckGoSource(self.rate_limiter))
        # Optional paid/provided search APIs (free tiers).
        if settings.brave_api_key:
            self.sources.append(BraveSource(settings.brave_api_key, self.rate_limiter))
        if settings.serper_api_key:
            self.sources.append(SerperSource(settings.serper_api_key, self.rate_limiter))
        # Wikipedia's public MediaWiki API is a free, no-key, no-CAPTCHA
        # fallback that is always available. It ensures the engine keeps
        # working with $0 cost and no API keys.
        self.sources.append(WikipediaSource(self.rate_limiter))
        if len(self.sources) == 1:
            logger.info(
                "Only the Wikipedia fallback source is configured; "
                "discovery will use Wikipedia external links."
            )

    def search(self, query: str, max_results: Optional[int] = None) -> List[SearchResult]:
        """Search across all configured sources, deduplicating results."""
        max_results = max_results or settings.discovery_max_results
        seen: set = set()
        results: List[SearchResult] = []
        for source in self.sources:
            try:
                source_results = source.search(query, max_results)
            except SearchError as e:
                logger.warning("Search source %s failed: %s", source.name, e)
                continue
            for r in source_results:
                norm = normalize_url(r.url)
                if not norm or norm in seen:
                    continue
                seen.add(norm)
                results.append(r)
            if len(results) >= max_results:
                break
        return results[:max_results]


search_manager = SearchManager()