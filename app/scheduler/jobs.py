"""Scheduled jobs for the backlink engine.

Each job is a standalone function that can be called from cron,
GitHub Actions, or the CLI.
"""
import logging
from typing import List, Optional

from app.config import settings
from app.database.db import db
from app.database.models import (
    OUTREACH_STATUS_CANCELLED,
    OUTREACH_STATUS_QUEUED,
    PROSPECT_STATUS_NEEDS_REVIEW,
    PROSPECT_STATUS_QUALIFIED,
    PROSPECT_STATUS_REJECTED,
)
from app.discovery.resource_pages import (
    ResourcePageDiscoverer,
    is_excluded,
    is_relevant_topic,
)
from app.discovery.search import SearchResult, canonical_domain, normalize_url
from app.matching.page_matcher import match_page
from app.monitoring.backlink_checker import backlink_checker
from app.outreach.generator import generate_outreach
from app.outreach.queue import outreach_queue
from app.outreach.sender import email_sender
from app.qualification.scorer import score_prospect

logger = logging.getLogger(__name__)

# Campaign 1: brain-dump
CAMPAIGN_1 = {
    "name": "brain-dump",
    "target_page": "/tools/brain-dump/",
    "description": "ADHD brain dump resource outreach",
    "queries": [
        "ADHD resources",
        "ADHD tools",
        "ADHD organization",
        "ADHD overwhelm",
        "executive function resources",
        "brain dumping",
        "ADHD productivity",
        "student organization",
        "student productivity",
        "ADHD resource list",
        "ADHD tools for adults",
        "brain dump technique",
        "ADHD overwhelm tips",
        "executive function tools",
        "student productivity tools",
        "ADHD organization tips",
        "brain dump worksheet",
        "ADHD coping strategies",
        "student organization tools",
        "ADHD planning tools",
    ],
}


def _ensure_campaign(name: str, target_page: str, description: str) -> int:
    """Get or create a campaign, returning its ID."""
    existing = db.get_campaign_by_name(name)
    if existing:
        return existing["id"]
    return db.insert_campaign(
        {"name": name, "target_page": target_page, "description": description}
    )


def _hard_exclusion_reason(prospect) -> str:
    """Return a reason string if a prospect must be permanently excluded.

    Returns "" if the prospect is acceptable. Archives, social profiles,
    file/media URLs, irrelevant technical documents, and spam/social pages
    must never become outreach prospects regardless of their score.
    """
    url = prospect["page_url"] or ""
    title = prospect["page_title"] or ""
    snippet = prospect["page_description"] or ""
    if is_excluded(url, title, snippet):
        return "excluded:archive_or_social_or_media"
    if not is_relevant_topic(url, title, snippet):
        return "excluded:irrelevant_topic"
    return ""


def _is_duplicate_domain(prospect, exclude_id: int) -> bool:
    """Return True if another qualified prospect shares the same canonical domain.

    Treats hpsa.org and www.hpsa.org as the same domain so duplicate outreach
    opportunities for effectively-identical pages are never queued.
    """
    canon = canonical_domain(prospect["page_url"])
    if not canon:
        return False
    others = db.list_prospects(status=PROSPECT_STATUS_QUALIFIED, limit=1000)
    for o in others:
        if o["id"] == exclude_id:
            continue
        if canonical_domain(o["page_url"]) == canon:
            return True
    return False


def _reject_prospect(prospect_id: int, reason: str) -> None:
    """Demote a prospect to rejected, preserving its history/notes."""
    db.update_prospect(
        prospect_id,
        {
            "status": PROSPECT_STATUS_REJECTED,
            "notes": reason,
        },
    )


def daily_discovery(max_queries: Optional[int] = None) -> dict:
    """Run discovery for the brain-dump campaign."""
    run_id = db.start_run("daily_discovery")
    errors = 0
    discovered = 0

    campaign_id = _ensure_campaign(
        CAMPAIGN_1["name"], CAMPAIGN_1["target_page"], CAMPAIGN_1["description"]
    )

    queries = CAMPAIGN_1["queries"]
    if max_queries:
        queries = queries[:max_queries]

    discoverer = ResourcePageDiscoverer()
    results: List[SearchResult] = []
    try:
        results = discoverer.discover(queries)
    except Exception as e:
        logger.error("Discovery failed: %s", e)
        errors += 1

    for r in results:
        norm = normalize_url(r.url)
        if db.prospect_exists(norm):
            continue
        db.insert_prospect(
            {
                "domain": canonical_domain(norm),
                "page_url": norm,
                "page_title": r.title,
                "page_description": r.snippet,
                "topic": "brain-dump",
                "status": "new",
                "notes": f"source:{r.source}",
            }
        )
        discovered += 1

    db.finish_run(run_id, items_discovered=discovered, errors=errors)
    return {"discovered": discovered, "errors": errors}


def daily_qualification(limit: int = 50) -> dict:
    """Qualify new prospects."""
    run_id = db.start_run("daily_qualification")
    qualified = 0
    rejected = 0
    needs_review = 0
    errors = 0

    prospects = db.list_prospects(status="new", limit=limit)
    for prospect in prospects:
        # Hard exclusion: archives, social profiles, media/files, irrelevant
        # technical documents and duplicate domains must never be qualified.
        hard_reason = _hard_exclusion_reason(prospect)
        if hard_reason:
            _reject_prospect(prospect["id"], hard_reason)
            rejected += 1
            continue
        if _is_duplicate_domain(prospect, exclude_id=prospect["id"]):
            _reject_prospect(prospect["id"], "excluded:duplicate_domain")
            rejected += 1
            continue

        try:
            result = score_prospect(
                url=prospect["page_url"],
                title=prospect["page_title"],
                snippet=prospect["page_description"],
                fetch_content=True,
            )
        except Exception as e:
            logger.error("Qualification failed for %s: %s", prospect["page_url"], e)
            errors += 1
            continue

        if result.rejected_reasons and "spam_detected" in result.rejected_reasons:
            db.update_prospect(
                prospect["id"],
                {
                    "status": PROSPECT_STATUS_REJECTED,
                    "relevance_score": result.relevance_score,
                    "quality_score": result.quality_score,
                    "spam_score": result.spam_score,
                    "overall_score": result.overall_score,
                    "notes": "; ".join(result.rejected_reasons),
                },
            )
            rejected += 1
            continue

        if not result.qualified:
            db.update_prospect(
                prospect["id"],
                {
                    "status": PROSPECT_STATUS_REJECTED,
                    "relevance_score": result.relevance_score,
                    "quality_score": result.quality_score,
                    "spam_score": result.spam_score,
                    "overall_score": result.overall_score,
                    "notes": "; ".join(result.rejected_reasons),
                },
            )
            rejected += 1
            continue

        # Qualified - now match to a target page
        body_text = result.fetched_signal.body_text if result.fetched_signal else ""
        match = match_page(
            title=prospect["page_title"],
            snippet=prospect["page_description"],
            body_text=body_text,
            url=prospect["page_url"],
        )

        if match.needs_review:
            db.update_prospect(
                prospect["id"],
                {
                    "status": PROSPECT_STATUS_NEEDS_REVIEW,
                    "relevance_score": result.relevance_score,
                    "quality_score": result.quality_score,
                    "spam_score": result.spam_score,
                    "overall_score": result.overall_score,
                    "notes": "needs_review: page match confidence below threshold",
                },
            )
            needs_review += 1
            continue

        db.update_prospect(
            prospect["id"],
            {
                "status": PROSPECT_STATUS_QUALIFIED,
                "relevance_score": result.relevance_score,
                "quality_score": result.quality_score,
                "spam_score": result.spam_score,
                "overall_score": result.overall_score,
                "target_page": match.target_slug,
                "notes": f"matched:{match.target_slug} conf:{match.confidence}",
            },
        )
        qualified += 1

    db.finish_run(
        run_id,
        items_qualified=qualified,
        items_rejected=rejected + needs_review,
        errors=errors,
    )
    return {"qualified": qualified, "rejected": rejected, "needs_review": needs_review, "errors": errors}


def daily_outreach_queue(limit: int = 20) -> dict:
    """Generate and queue outreach for qualified prospects."""
    run_id = db.start_run("daily_outreach_queue")
    queued = 0
    errors = 0

    campaign = db.get_campaign_by_name(CAMPAIGN_1["name"])
    campaign_id = campaign["id"] if campaign else 0

    # Cleanup + dedup operate on ALL qualified prospects regardless of score,
    # so archives/social/media/irrelevant/duplicate records are always demoted
    # even if they were qualified before these rules existed. History is kept.
    all_qualified = db.list_prospects(status=PROSPECT_STATUS_QUALIFIED, limit=1000)
    for prospect in all_qualified:
        hard_reason = _hard_exclusion_reason(prospect)
        if hard_reason:
            _reject_prospect(prospect["id"], hard_reason)

    # Domain-level dedup: drop the www/non-www duplicate, keeping the first.
    all_qualified = db.list_prospects(status=PROSPECT_STATUS_QUALIFIED, limit=1000)
    seen_domains = set()
    dedup_prospects = []
    for prospect in all_qualified:
        canon = canonical_domain(prospect["page_url"])
        if canon in seen_domains:
            _reject_prospect(prospect["id"], "excluded:duplicate_domain")
            continue
        seen_domains.add(canon)
        dedup_prospects.append(prospect)

    # Queue only prospects that meet the minimum score threshold.
    # Void any stale queued outreach whose prospect is no longer qualified
    # (archive, social, media, irrelevant, duplicate, or otherwise demoted).
    # History is preserved; the row is only moved to a terminal status.
    queued_outreach = db.list_outreach(status=OUTREACH_STATUS_QUEUED, limit=1000)
    valid_ids = {p["id"] for p in dedup_prospects}
    for o in queued_outreach:
        if o["prospect_id"] not in valid_ids:
            db.update_outreach(o["id"], {"status": OUTREACH_STATUS_CANCELLED})

    for prospect in dedup_prospects:
        if prospect["overall_score"] < settings.min_overall_score:
            continue
        try:
            # Check if already queued/contacted
            existing = db.get_outreach_by_prospect(prospect["id"])
            if existing:
                continue

            message = generate_outreach(
                prospect_title=prospect["page_title"],
                prospect_snippet=prospect["page_description"],
                target_slug=prospect["target_page"],
                prospect_domain=prospect["domain"],
            )
            outreach_id = outreach_queue.queue_prospect(
                prospect["id"], campaign_id, message
            )
            if outreach_id:
                queued += 1
        except Exception as e:
            logger.error("Outreach queue failed for prospect %s: %s", prospect["id"], e)
            errors += 1

    db.finish_run(run_id, emails_queued=queued, errors=errors)
    return {"queued": queued, "errors": errors}


def daily_outreach_send() -> dict:
    """Send queued outreach (respects daily limits and kill switch)."""
    run_id = db.start_run("daily_outreach_send")
    sent = email_sender.send_queued()
    db.finish_run(run_id, emails_sent=sent)
    return {"sent": sent}


def daily_followups() -> dict:
    """Send due follow-ups."""
    run_id = db.start_run("daily_followups")
    sent = email_sender.send_due_followups()
    db.finish_run(run_id, emails_sent=sent)
    return {"sent": sent}


def daily_backlink_check() -> dict:
    """Check contacted prospects for backlinks."""
    run_id = db.start_run("daily_backlink_check")
    summary = backlink_checker.check_contacted_prospects()
    db.finish_run(
        run_id,
        items_discovered=summary["checked"],
        items_qualified=summary["found"],
        errors=summary["errors"],
        notes=f"found:{summary['found']} removed:{summary['removed']}",
    )
    return summary


# Job registry
JOBS = {
    "daily_discovery": daily_discovery,
    "daily_qualification": daily_qualification,
    "daily_outreach_queue": daily_outreach_queue,
    "daily_outreach_send": daily_outreach_send,
    "daily_followups": daily_followups,
    "daily_backlink_check": daily_backlink_check,
}


def run_job(name: str) -> dict:
    """Run a job by name."""
    if name not in JOBS:
        raise ValueError(f"Unknown job: {name}")
    return JOBS[name]()