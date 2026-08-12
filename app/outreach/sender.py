"""Email sending with conservative limits and safety checks.

Respects:
  - AUTOMATION_ENABLED (when false, sending stops)
  - KILL_SWITCH (when true, all automation stops)
  - daily sending limits
  - opt-out / bounce / reply detection
"""
import logging
import smtplib
from email.mime.text import MIMEText
from email.utils import formataddr
from typing import List, Optional

from app.config import settings
from app.database.db import db
from app.database.models import (
    OUTREACH_STATUS_BOUNCED,
    OUTREACH_STATUS_OPTED_OUT,
    OUTREACH_STATUS_REPLIED,
    OUTREACH_STATUS_SENT,
    PROSPECT_STATUS_CONTACTED,
    PROSPECT_STATUS_OPTED_OUT,
    PROSPECT_STATUS_BLOCKED,
    utc_now,
)

logger = logging.getLogger(__name__)

# Opt-out / unsubscribe phrases to detect in replies
OPTOUT_PHRASES = [
    "unsubscribe",
    "opt out",
    "opt-out",
    "remove me",
    "stop emailing",
    "don't contact",
    "do not contact",
    "no more emails",
    "take me off",
    "remove from",
]

# Bounce indicators
BOUNCE_PHRASES = [
    "mail delivery failed",
    "delivery status notification",
    "undeliverable",
    "mailbox unavailable",
    "user unknown",
    "no such user",
    "address rejected",
    "550",
    "permanent failure",
]


class SenderError(Exception):
    """Raised when sending fails."""


def automation_allowed() -> bool:
    """Check whether automation (sending) is currently allowed."""
    if settings.kill_switch:
        logger.warning("KILL_SWITCH is active - sending disabled")
        return False
    if not settings.automation_enabled:
        logger.info("AUTOMATION_ENABLED=false - sending disabled")
        return False
    return True


def detect_optout(text: str) -> bool:
    """Detect opt-out intent in a reply."""
    lower = text.lower()
    return any(phrase in lower for phrase in OPTOUT_PHRASES)


def detect_bounce(text: str) -> bool:
    """Detect bounce indicators in a delivery failure."""
    lower = text.lower()
    return any(phrase in lower for phrase in BOUNCE_PHRASES)


def detect_reply(subject: str, body: str) -> bool:
    """Detect whether a message is a genuine reply (not auto-generated)."""
    lower_subject = subject.lower()
    lower_body = body.lower()
    # Auto-replies
    if "auto" in lower_subject and ("reply" in lower_subject or "response" in lower_subject):
        return False
    if "out of office" in lower_body or "vacation" in lower_body:
        return False
    if "automatic reply" in lower_body:
        return False
    # Genuine reply indicators
    if lower_subject.startswith("re:"):
        return True
    if "thanks" in lower_body or "thank you" in lower_body:
        return True
    if "interested" in lower_body or "sure" in lower_body:
        return True
    if "no thanks" in lower_body or "not interested" in lower_body:
        return True
    return False


class EmailSender:
    """Sends outreach emails via SMTP with safety checks."""

    def send_email(self, to_email: str, subject: str, body: str) -> bool:
        """Send a single email. Returns True on success."""
        if not settings.smtp_configured:
            logger.warning("SMTP not configured - cannot send email")
            return False

        if not automation_allowed():
            return False

        msg = MIMEText(body, "plain", "utf-8")
        msg["Subject"] = subject
        msg["From"] = formataddr((settings.smtp_from_name, settings.smtp_from))
        msg["To"] = to_email

        try:
            if settings.smtp_use_tls:
                server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30)
                server.starttls()
            else:
                server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30)
            server.login(settings.smtp_user, settings.smtp_password)
            server.sendmail(settings.smtp_from, [to_email], msg.as_string())
            server.quit()
            return True
        except Exception as e:
            logger.error("Failed to send email to %s: %s", to_email, e)
            return False

    def send_queued(self, limit: Optional[int] = None) -> int:
        """Send queued outreach up to the daily limit.

        Returns the number of emails actually sent.
        """
        if not automation_allowed():
            return 0

        if not settings.smtp_configured:
            logger.warning("SMTP not configured - dry-run mode, nothing sent")
            return 0

        remaining = outreach_queue.remaining_today()
        if remaining <= 0:
            logger.info("Daily sending limit reached (%s)", settings.daily_new_email_limit)
            return 0

        limit = limit or remaining
        queued = outreach_queue.get_queued(limit=limit)
        sent_count = 0

        for item in queued:
            if sent_count >= remaining:
                break
            prospect = db.get_prospect(item["prospect_id"])
            if not prospect:
                continue
            email = prospect["email"]
            if not email:
                logger.info("Prospect %s has no email, skipping", item["prospect_id"])
                continue
            if prospect["status"] in (PROSPECT_STATUS_OPTED_OUT, PROSPECT_STATUS_BLOCKED):
                logger.info("Prospect %s opted out/blocked, skipping", item["prospect_id"])
                continue

            if self.send_email(email, item["subject"], item["body"]):
                now = utc_now()
                db.update_outreach(
                    item["id"],
                    {"status": OUTREACH_STATUS_SENT, "sent_at": now},
                )
                db.update_prospect(
                    item["prospect_id"],
                    {"status": PROSPECT_STATUS_CONTACTED, "last_checked": now},
                )
                outreach_queue.schedule_followups(item["id"], item["prospect_id"])
                sent_count += 1
            else:
                db.update_outreach(item["id"], {"status": "failed"})

        return sent_count

    def send_due_followups(self) -> int:
        """Send follow-ups that are due (scheduled_for <= now)."""
        if not automation_allowed():
            return 0

        if not settings.smtp_configured:
            logger.warning("SMTP not configured - dry-run mode, no follow-ups sent")
            return 0

        now = utc_now()
        due = db.list_followups(status="queued", due_before=now)
        sent_count = 0

        for fu in due:
            prospect = db.get_prospect(fu["prospect_id"])
            if not prospect:
                continue
            email = prospect["email"]
            if not email:
                continue
            if prospect["status"] in (PROSPECT_STATUS_OPTED_OUT, PROSPECT_STATUS_BLOCKED):
                db.update_followup(fu["id"], {"status": OUTREACH_STATUS_OPTED_OUT})
                continue

            if self.send_email(email, fu["subject"], fu["body"]):
                now_str = utc_now()
                db.update_followup(fu["id"], {"status": OUTREACH_STATUS_SENT, "sent_at": now_str})
                # Update outreach followup count
                outreach = db.get_outreach(fu["outreach_id"])
                if outreach:
                    db.update_outreach(
                        fu["outreach_id"],
                        {
                            "followup_count": outreach["followup_count"] + 1,
                            "last_followup": now_str,
                        },
                    )
                sent_count += 1
            else:
                db.update_followup(fu["id"], {"status": "failed"})

        return sent_count


from app.outreach.queue import outreach_queue

email_sender = EmailSender()