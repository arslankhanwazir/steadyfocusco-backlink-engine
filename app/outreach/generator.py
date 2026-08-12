"""Personalized outreach message generation.

Generates concise, natural, professional outreach that references only
facts actually present on the prospect page. Never fabricates facts.
"""
import html
import logging
import re
from dataclasses import dataclass
from typing import List, Optional

from app.config import settings

logger = logging.getLogger(__name__)

# Phrases that indicate fabricated claims - never use these
FORBIDDEN_PHRASES = [
    "I saw your",
    "I noticed your",
    "I came across your page",
    "I've been following",
    "I love your",
    "I'm a big fan",
    "we spoke before",
    "we talked earlier",
    "as we discussed",
    "you mentioned",
    "you said",
    "your team told me",
    "I was referred by",
    "my friend",
    "my colleague",
    "I've been reading your blog for years",
    "I've been a loyal reader",
    "I've been following your work",
]

# Per-target templates. Each provides grammatically correct, natural
# phrasing for the specific SteadyFocusCo resource.
TARGET_TEMPLATES = {
    "brain-dump": {
        "topic": "brain-dump and mental-clutter resources",
        "subject": "A free brain-dump tool for your readers",
        "resource_desc": "a free brain-dump tool that helps people clear mental clutter and reduce overwhelm",
        "audience_fit": "If your readers deal with ADHD or mental clutter, it may be a useful addition to your resource list.",
    },
    "adhd": {
        "topic": "ADHD resources",
        "subject": "A free ADHD resource for your community",
        "resource_desc": "a free ADHD resource with practical tools for organization and focus",
        "audience_fit": "If your audience includes people managing ADHD, it may be a helpful addition to your resource page.",
    },
    "students": {
        "topic": "student resources",
        "subject": "A free planning resource for students",
        "resource_desc": "a free planning resource that helps students stay organized and productive",
        "audience_fit": "If your readers are students, it may be a useful addition to your student resources.",
    },
    "productivity": {
        "topic": "productivity resources",
        "subject": "A free productivity resource for your readers",
        "resource_desc": "a free productivity resource that helps people focus and get more done",
        "audience_fit": "If your readers are interested in productivity, it may be a helpful addition to your resource list.",
    },
    "weekly-reset": {
        "topic": "weekly-planning resources",
        "subject": "A free weekly-planning resource for your readers",
        "resource_desc": "a free weekly-planning resource that helps people plan and reset their week",
        "audience_fit": "If your readers plan their weeks, it may be a useful addition to your resource page.",
    },
    "homework-breakdown": {
        "topic": "homework and study resources",
        "subject": "A free homework-planning resource for students",
        "resource_desc": "a free homework-planning resource that helps students break assignments into manageable steps",
        "audience_fit": "If your readers are students, it may be a helpful addition to your study resources.",
    },
    "morning-routine": {
        "topic": "morning-routine resources",
        "subject": "A free morning-routine resource for your readers",
        "resource_desc": "a free morning-routine resource that helps people build a calmer start to the day",
        "audience_fit": "If your readers are working on routines, it may be a useful addition to your resource list.",
    },
    "printables": {
        "topic": "printable planner resources",
        "subject": "A free printable planner for your readers",
        "resource_desc": "a free printable planner with useful planners and checklists",
        "audience_fit": "If your readers enjoy printables, it may be a helpful addition to your resource page.",
    },
    "guides": {
        "topic": "practical strategy resources",
        "subject": "A free guide for your readers",
        "resource_desc": "a free guide with practical strategies for organization and focus",
        "audience_fit": "If your readers are looking for practical strategies, it may be a useful addition to your resource list.",
    },
}

DEFAULT_TEMPLATE = {
    "topic": "organization and focus resources",
    "subject": "A free resource for your readers",
    "resource_desc": "a free resource that helps people stay organized and focused",
    "audience_fit": "If your readers are interested in organization and focus, it may be a useful addition to your resource list.",
}


@dataclass
class OutreachMessage:
    """Generated outreach message."""

    subject: str
    body: str
    target_resource: str = ""
    reason_for_relevance: str = ""
    prospect_fact: str = ""  # the actual fact referenced from the page


def _extract_prospect_fact(title: str, snippet: str, body_text: str) -> str:
    """Extract a real, verifiable fact from the prospect page.

    Prefers the page title or a snippet fragment. Returns empty string
    if nothing usable is found.
    """
    if title and len(title) > 5:
        return title.strip()
    if snippet and len(snippet) > 10:
        return snippet.strip()[:120]
    if body_text and len(body_text) > 20:
        return body_text.strip()[:120]
    return ""


def _clean_text(text: str) -> str:
    """Clean up whitespace and truncate."""
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _target_page_info(slug: str) -> dict:
    page = settings.target_page_by_slug(slug)
    if page:
        return page
    return {"title": slug, "url": "", "keywords": []}


def _template_for(slug: str) -> dict:
    return TARGET_TEMPLATES.get(slug, DEFAULT_TEMPLATE)


def generate_outreach(
    prospect_title: str = "",
    prospect_snippet: str = "",
    prospect_body: str = "",
    target_slug: str = "",
    prospect_domain: str = "",
    contact_name: str = "",
) -> OutreachMessage:
    """Generate a natural, professional outreach message.

    References only facts actually present in the prospect's page
    (title/snippet/body). Never fabricates relationships or claims.
    """
    target = _target_page_info(target_slug)
    target_title = target.get("title", target_slug)
    target_url = target.get("url", "")
    template = _template_for(target_slug)

    fact = _extract_prospect_fact(prospect_title, prospect_snippet, prospect_body)
    if not fact:
        # No usable fact - fall back to a conservative, honest opener
        fact = "your site"

    # Escape user-supplied text to prevent HTML injection in the draft.
    safe_fact = html.escape(fact)
    safe_contact = html.escape(contact_name) if contact_name else ""

    greeting = "Hi"
    if safe_contact:
        greeting = f"Hi {safe_contact}"

    subject = template["subject"]

    body_lines = [
        f"{greeting},",
        "",
        f"I found {safe_fact} while looking for {template['topic']}. "
        f"It looks like a helpful resource for your readers, so I wanted to "
        f"share a free option from SteadyFocusCo.",
        "",
        f"SteadyFocusCo offers {template['resource_desc']}. It's completely "
        f"free to use, and you can see it here: {target_url}",
        "",
        f"{template['audience_fit']} There's no obligation — I just thought "
        f"it might be worth adding if it fits your site.",
        "",
        "Thanks for your time,",
        "SteadyFocusCo",
    ]
    body = "\n".join(body_lines)

    return OutreachMessage(
        subject=subject,
        body=body,
        target_resource=target_title,
        reason_for_relevance=f"Prospect page covers {template['topic']}",
        prospect_fact=fact,
    )


def validate_message(message: OutreachMessage) -> List[str]:
    """Check a generated message for forbidden/fabricated content.

    Returns a list of problems (empty = valid).
    """
    problems: List[str] = []
    full_text = f"{message.subject} {message.body}".lower()
    for phrase in FORBIDDEN_PHRASES:
        if phrase.lower() in full_text:
            problems.append(f"forbidden_phrase:{phrase}")
    if "dear webmaster" in full_text:
        problems.append("generic_greeting")
    if "backlink" in message.body.lower():
        problems.append("demands_backlink")
    if "link to" in message.body.lower() and "add" not in message.body.lower():
        problems.append("demands_link")
    return problems