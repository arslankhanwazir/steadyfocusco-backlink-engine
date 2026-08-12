"""Database schema definitions for the backlink engine."""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

# Table names
PROSPECTS = "prospects"
CONTACTS = "contacts"
OPPORTUNITIES = "opportunities"
OUTREACH = "outreach"
FOLLOWUPS = "followups"
BACKLINKS = "backlinks"
CAMPAIGNS = "campaigns"
SETTINGS = "settings"
RUNS = "runs"

# Prospect statuses
PROSPECT_STATUS_NEW = "new"
PROSPECT_STATUS_QUALIFIED = "qualified"
PROSPECT_STATUS_REJECTED = "rejected"
PROSPECT_STATUS_NEEDS_REVIEW = "needs_review"
PROSPECT_STATUS_CONTACTED = "contacted"
PROSPECT_STATUS_OPTED_OUT = "opted_out"
PROSPECT_STATUS_BLOCKED = "blocked"

# Outreach statuses
OUTREACH_STATUS_QUEUED = "queued"
OUTREACH_STATUS_SENT = "sent"
OUTREACH_STATUS_FAILED = "failed"
OUTREACH_STATUS_REPLIED = "replied"
OUTREACH_STATUS_BOUNCED = "bounced"
OUTREACH_STATUS_OPTED_OUT = "opted_out"
OUTREACH_STATUS_CANCELLED = "cancelled"

# Backlink statuses
BACKLINK_NOT_FOUND = "not_found"
BACKLINK_FOUND = "found"
BACKLINK_REMOVED = "removed"
BACKLINK_ERROR = "error"

# Opportunity types
OPPORTUNITY_RESOURCE_PAGE = "resource_page"
OPPORTUNITY_BLOG_POST = "blog_post"
OPPORTUNITY_GUEST_POST = "guest_post"
OPPORTUNITY_DIRECTORY = "directory"
OPPORTUNITY_UNKNOWN = "unknown"


@dataclass
class Prospect:
    id: Optional[int] = None
    domain: str = ""
    page_url: str = ""
    page_title: str = ""
    page_description: str = ""
    topic: str = ""
    opportunity_type: str = OPPORTUNITY_UNKNOWN
    contact_url: str = ""
    email: str = ""
    relevance_score: float = 0.0
    quality_score: float = 0.0
    spam_score: float = 0.0
    overall_score: float = 0.0
    target_page: str = ""
    status: str = PROSPECT_STATUS_NEW
    first_seen: str = ""
    last_checked: str = ""
    notes: str = ""


@dataclass
class Contact:
    id: Optional[int] = None
    prospect_id: int = 0
    name: str = ""
    email: str = ""
    role: str = ""
    source: str = ""
    verified: bool = False
    created_at: str = ""


@dataclass
class Opportunity:
    id: Optional[int] = None
    prospect_id: int = 0
    type: str = OPPORTUNITY_UNKNOWN
    description: str = ""
    target_page: str = ""
    confidence: float = 0.0
    created_at: str = ""


@dataclass
class Outreach:
    id: Optional[int] = None
    prospect_id: int = 0
    campaign_id: int = 0
    subject: str = ""
    body: str = ""
    status: str = OUTREACH_STATUS_QUEUED
    sent_at: str = ""
    followup_count: int = 0
    last_followup: str = ""
    response_status: str = ""


@dataclass
class Followup:
    id: Optional[int] = None
    outreach_id: int = 0
    prospect_id: int = 0
    followup_number: int = 1
    subject: str = ""
    body: str = ""
    status: str = OUTREACH_STATUS_QUEUED
    scheduled_for: str = ""
    sent_at: str = ""


@dataclass
class Backlink:
    id: Optional[int] = None
    prospect_id: int = 0
    target_url: str = ""
    source_url: str = ""
    anchor_text: str = ""
    first_seen: str = ""
    last_checked: str = ""
    status: str = BACKLINK_NOT_FOUND


@dataclass
class Campaign:
    id: Optional[int] = None
    name: str = ""
    target_page: str = ""
    description: str = ""
    status: str = "active"
    created_at: str = ""
    updated_at: str = ""


@dataclass
class Setting:
    key: str = ""
    value: str = ""
    updated_at: str = ""


@dataclass
class Run:
    id: Optional[int] = None
    job: str = ""
    start_time: str = ""
    end_time: str = ""
    items_discovered: int = 0
    items_qualified: int = 0
    items_rejected: int = 0
    emails_queued: int = 0
    emails_sent: int = 0
    errors: int = 0
    notes: str = ""


def utc_now() -> str:
    """Return current UTC time as ISO string."""
    return datetime.utcnow().isoformat() + "Z"