"""Backlink monitoring.

Checks known prospect pages for links to SteadyFocusCo pages.
Only checks known prospect URLs (no crawling of entire sites).
"""
import logging
import re
import time
from typing import List, Optional
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

from app.config import settings
from app.database.db import db
from app.database.models import (
    BACKLINK_ERROR,
    BACKLINK_FOUND,
    BACKLINK_NOT_FOUND,
    BACKLINK_REMOVED,
    utc_now,
)

logger = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (compatible; SteadyFocusCoBacklinkEngine/1.0; "
    "+https://steadyfocusco.relaxin.workers.dev/; respectful-bot)"
)

# SteadyFocusCo base domain
STEADYFOCUSCO_DOMAINS = [
    "steadyfocusco.relaxin.workers.dev",
    "steadyfocusco.com",
    "steadyfocus.co",
]


class BacklinkChecker:
    """Checks prospect pages for links to SteadyFocusCo."""

    def __init__(self) -> None:
        self._last_fetch = 0.0

    def _throttle(self) -> None:
        """Conservative rate limiting between page fetches."""
        elapsed = time.monotonic() - self._last_fetch
        min_interval = max(settings.discovery_rate_limit, 2.0)
        if elapsed < min_interval:
            time.sleep(min_interval - elapsed)
        self._last_fetch = time.monotonic()

    def check_page(
        self,
        source_url: str,
        target_urls: Optional[List[str]] = None,
        prospect_id: Optional[int] = None,
    ) -> dict:
        """Check a single page for SteadyFocusCo links.

        Returns:
          {
            "found": bool,
            "anchor_texts": list,
            "matched_targets": list,
            "status": one of found/not_found/error,
            "error": str (optional),
          }
        """
        targets = target_urls or [t["url"] for t in settings.target_pages]
        self._throttle()

        try:
            resp = requests.get(
                source_url,
                headers={"User-Agent": USER_AGENT},
                timeout=settings.discovery_timeout,
                allow_redirects=True,
            )
        except requests.RequestException as e:
            logger.debug("Backlink check %s failed: %s", source_url, e)
            return {"found": False, "anchor_texts": [], "matched_targets": [], "status": "error", "error": str(e)}

        if resp.status_code != 200:
            return {
                "found": False,
                "anchor_texts": [],
                "matched_targets": [],
                "status": "error",
                "error": f"HTTP {resp.status_code}",
            }

        try:
            soup = BeautifulSoup(resp.text, "lxml")
        except Exception as e:
            return {"found": False, "anchor_texts": [], "matched_targets": [], "status": "error", "error": f"parse:{e}"}

        found = False
        anchor_texts: List[str] = []
        matched_targets: List[str] = []

        for a in soup.find_all("a", href=True):
            href = a["href"].strip().lower()
            for domain in STEADYFOCUSCO_DOMAINS:
                if domain in href:
                    matched_targets.append(href)
                    anchor_texts.append(a.get_text(strip=True))
                    found = True
                    break

        if not found:
            # Check for naked mentions of the domain (not just links)
            body_text = soup.get_text().lower()
            for domain in STEADYFOCUSCO_DOMAINS:
                if domain in body_text:
                    found = True
                    anchor_texts.append("<text mention>")
                    break

        if found:
            status = BACKLINK_FOUND
        else:
            status = BACKLINK_NOT_FOUND

        return {
            "found": found,
            "anchor_texts": anchor_texts,
            "matched_targets": matched_targets,
            "status": status,
        }

    def check_contacted_prospects(self) -> dict:
        """Check all contacted prospects for backlinks.

        Returns summary:
          {
            "checked": int,
            "found": int,
            "not_found": int,
            "removed": int,
            "errors": int,
          }
        """
        summary = {"checked": 0, "found": 0, "not_found": 0, "removed": 0, "errors": 0}
        prospects = db.list_prospects(status="contacted", limit=500)
        now = utc_now()

        for prospect in prospects:
            page_url = prospect["page_url"]
            result = self.check_page(page_url, prospect_id=prospect["id"])
            summary["checked"] += 1

            # Update or create backlink record
            existing = db.get_backlink_by_source(page_url)
            if existing:
                new_status = result["status"]
                # If was found and now not found -> removed
                if existing["status"] == BACKLINK_FOUND and new_status == BACKLINK_NOT_FOUND:
                    new_status = BACKLINK_REMOVED
                    summary["removed"] += 1
                elif new_status == BACKLINK_FOUND and existing["status"] != BACKLINK_FOUND:
                    summary["found"] += 1
                elif new_status == BACKLINK_NOT_FOUND and existing["status"] != BACKLINK_NOT_FOUND and existing["status"] != BACKLINK_REMOVED:
                    summary["not_found"] += 1
                elif new_status == BACKLINK_ERROR and existing["status"] != BACKLINK_ERROR:
                    summary["errors"] += 1

                db.update_backlink(
                    existing["id"],
                    {
                        "status": new_status,
                        "last_checked": now,
                        "anchor_text": "; ".join(result["anchor_texts"])[:500],
                    },
                )
            else:
                db.insert_backlink(
                    {
                        "prospect_id": prospect["id"],
                        "target_url": "; ".join(result["matched_targets"])[:500],
                        "source_url": page_url,
                        "anchor_text": "; ".join(result["anchor_texts"])[:500],
                        "status": result["status"],
                        "last_checked": now,
                    }
                )
                if result["status"] == BACKLINK_FOUND:
                    summary["found"] += 1
                elif result["status"] == BACKLINK_NOT_FOUND:
                    summary["not_found"] += 1
                elif result["status"] == BACKLINK_ERROR:
                    summary["errors"] += 1

            # Update prospect last_checked
            db.update_prospect(prospect["id"], {"last_checked": now})

        return summary


backlink_checker = BacklinkChecker()