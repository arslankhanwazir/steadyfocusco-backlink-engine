"""Outreach queue management.

Handles queuing, daily sending limits, and follow-up scheduling.
"""
import logging
from datetime import datetime, timezone, timedelta
from typing import List, Optional

from app.config import settings
from app.database.db import db
from app.database.models import (
    OUTREACH_STATUS_QUEUED,
    OUTREACH_STATUS_SENT,
    PROSPECT_STATUS_CONTACTED,
    PROSPECT_STATUS_OPTED_OUT,
    PROSPECT_STATUS_BLOCKED,
    utc_now,
)
from app.outreach.generator import OutreachMessage, generate_outreach, validate_message

logger = logging.getLogger(__name__)


class OutreachQueue:
    """Manages the outreach queue and sending limits."""

    def queue_prospect(
        self,
        prospect_id: int,
        campaign_id: int,
        message: OutreachMessage,
    ) -> Optional[int]:
        """Queue an outreach message for a prospect.

        Returns the outreach ID, or None if the prospect cannot be queued.
        """
        prospect = db.get_prospect(prospect_id)
        if not prospect:
            logger.warning("Cannot queue outreach: prospect %s not found", prospect_id)
            return None

        # Blocked / opted-out prospects are never contacted
        if prospect["status"] in (PROSPECT_STATUS_OPTED_OUT, PROSPECT_STATUS_BLOCKED):
            logger.info("Skipping prospect %s: status %s", prospect_id, prospect["status"])
            return None

        # Already contacted?
        existing = db.get_outreach_by_prospect(prospect_id)
        if existing:
            logger.info("Prospect %s already has outreach, skipping", prospect_id)
            return None

        # Validate message
        problems = validate_message(message)
        if problems:
            logger.warning("Outreach message for prospect %s invalid: %s", prospect_id, problems)
            return None

        outreach_id = db.insert_outreach(
            {
                "prospect_id": prospect_id,
                "campaign_id": campaign_id,
                "subject": message.subject,
                "body": message.body,
                "status": OUTREACH_STATUS_QUEUED,
            }
        )
        return outreach_id

    def get_queued(self, limit: int = 100) -> List:
        """Get queued outreach messages."""
        return db.list_outreach(status=OUTREACH_STATUS_QUEUED, limit=limit)

    def can_send_today(self) -> bool:
        """Check whether we're within the daily sending limit."""
        sent_today = db.count_sent_today()
        return sent_today < settings.daily_new_email_limit

    def remaining_today(self) -> int:
        """How many more emails can be sent today."""
        sent_today = db.count_sent_today()
        return max(0, settings.daily_new_email_limit - sent_today)

    def schedule_followups(self, outreach_id: int, prospect_id: int) -> None:
        """Schedule follow-ups for a sent outreach message."""
        outreach = db.get_outreach(outreach_id)
        if not outreach:
            return

        sent_at = outreach["sent_at"] or utc_now()
        try:
            sent_dt = datetime.fromisoformat(sent_at.replace("Z", "+00:00"))
        except ValueError:
            sent_dt = datetime.utcnow()

        def _format_utc(dt):
            """Format datetime as UTC iso string without double offset."""
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

        # Follow-up 1
        fu1_date = sent_dt + timedelta(days=settings.followup1_days)
        db.insert_followup(
            {
                "outreach_id": outreach_id,
                "prospect_id": prospect_id,
                "followup_number": 1,
                "subject": f"Re: {outreach['subject']}",
                "body": _followup_body(1),
                "status": OUTREACH_STATUS_QUEUED,
                "scheduled_for": _format_utc(fu1_date),
            }
        )

        # Follow-up 2 (only if max_followups >= 2)
        if settings.max_followups >= 2:
            fu2_date = sent_dt + timedelta(days=settings.followup2_days)
            db.insert_followup(
                {
                    "outreach_id": outreach_id,
                    "prospect_id": prospect_id,
                    "followup_number": 2,
                    "subject": f"Re: {outreach['subject']}",
                    "body": _followup_body(2),
                    "status": OUTREACH_STATUS_QUEUED,
                    "scheduled_for": _format_utc(fu2_date),
                }
            )


def _followup_body(number: int) -> str:
    """Generate a short, polite follow-up body."""
    if number == 1:
        return (
            "Hi,\n\n"
            "Just a quick follow-up on my earlier note about the free "
            "resource. If it's not a fit, no worries at all.\n\n"
            "Thanks,\nSteadyFocusCo"
        )
    return (
        "Hi,\n\n"
        "I wanted to check one last time whether the free resource I "
        "mentioned might be useful for your readers. If not, I completely "
        "understand.\n\n"
        "Thanks,\nSteadyFocusCo"
    )


outreach_queue = OutreachQueue()