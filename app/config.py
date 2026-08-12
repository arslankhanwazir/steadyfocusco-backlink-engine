"""Application configuration loaded from environment variables."""
import os
from pathlib import Path
from typing import List

from dotenv import load_dotenv

# Load .env from project root
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class ConfigError(Exception):
    """Raised when required configuration is missing or invalid."""


def _get_bool(name: str, default: bool = False) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")


def _get_int(name: str, default: int) -> int:
    val = os.getenv(name)
    if val is None or val.strip() == "":
        return default
    try:
        return int(val)
    except ValueError:
        raise ConfigError(f"Environment variable {name} must be an integer, got: {val!r}")


def _get_float(name: str, default: float) -> float:
    val = os.getenv(name)
    if val is None or val.strip() == "":
        return default
    try:
        return float(val)
    except ValueError:
        raise ConfigError(f"Environment variable {name} must be a number, got: {val!r}")


class Settings:
    """Central settings object. Validated at startup."""

    def __init__(self) -> None:
        # Core
        self.automation_enabled: bool = _get_bool("AUTOMATION_ENABLED", True)
        self.kill_switch: bool = _get_bool("KILL_SWITCH", False)

        # Database
        self.database_path: str = os.getenv("DATABASE_PATH", "data/backlink_engine.db")
        if not self.database_path:
            raise ConfigError("DATABASE_PATH must not be empty")

        # Discovery
        self.discovery_rate_limit: float = _get_float("DISCOVERY_RATE_LIMIT", 3.0)
        self.discovery_timeout: int = _get_int("DISCOVERY_TIMEOUT", 15)
        self.discovery_max_results: int = _get_int("DISCOVERY_MAX_RESULTS_PER_QUERY", 10)
        self.duckduckgo_enabled: bool = _get_bool("DUCKDUCKGO_ENABLED", False)
        self.brave_api_key: str = os.getenv("BRAVE_API_KEY", "").strip()
        self.serper_api_key: str = os.getenv("SERPER_API_KEY", "").strip()

        # Qualification
        self.min_overall_score: int = _get_int("MIN_OVERALL_SCORE", 75)
        self.page_match_confidence: float = _get_float("PAGE_MATCH_CONFIDENCE", 0.6)

        # Outreach
        self.daily_new_email_limit: int = _get_int("DAILY_NEW_EMAIL_LIMIT", 5)
        self.max_followups: int = _get_int("MAX_FOLLOWUPS_PER_PROSPECT", 2)
        self.followup1_days: int = _get_int("FOLLOWUP1_DAYS", 4)
        self.followup2_days: int = _get_int("FOLLOWUP2_DAYS", 7)

        # Email / SMTP
        self.smtp_host: str = os.getenv("SMTP_HOST", "").strip()
        self.smtp_port: int = _get_int("SMTP_PORT", 587)
        self.smtp_user: str = os.getenv("SMTP_USER", "").strip()
        self.smtp_password: str = os.getenv("SMTP_PASSWORD", "").strip()
        self.smtp_from: str = os.getenv("SMTP_FROM", "").strip()
        self.smtp_from_name: str = os.getenv("SMTP_FROM_NAME", "SteadyFocusCo").strip()
        self.smtp_use_tls: bool = _get_bool("SMTP_USE_TLS", True)

        # Dashboard
        self.dashboard_host: str = os.getenv("DASHBOARD_HOST", "127.0.0.1")
        self.dashboard_port: int = _get_int("DASHBOARD_PORT", 8000)

        # Logging
        self.log_level: str = os.getenv("LOG_LEVEL", "INFO").upper()

        # SteadyFocusCo target pages
        self.target_pages: List[dict] = [
            {
                "slug": "brain-dump",
                "title": "Brain Dump",
                "url": "https://steadyfocusco.relaxin.workers.dev/tools/brain-dump/",
                "keywords": ["brain dump", "brain dumping", "ADHD overwhelm", "mental clutter"],
            },
            {
                "slug": "adhd",
                "title": "ADHD",
                "url": "https://steadyfocusco.relaxin.workers.dev/adhd/",
                "keywords": ["ADHD", "ADHD resources", "ADHD tools", "ADHD organization"],
            },
            {
                "slug": "students",
                "title": "Students",
                "url": "https://steadyfocusco.relaxin.workers.dev/students/",
                "keywords": ["student organization", "student productivity", "study skills"],
            },
            {
                "slug": "productivity",
                "title": "Productivity",
                "url": "https://steadyfocusco.relaxin.workers.dev/productivity/",
                "keywords": ["productivity", "productivity tools", "focus"],
            },
            {
                "slug": "weekly-reset",
                "title": "Weekly Reset",
                "url": "https://steadyfocusco.relaxin.workers.dev/tools/weekly-reset/",
                "keywords": ["weekly planning", "weekly reset", "weekly review"],
            },
            {
                "slug": "homework-breakdown",
                "title": "Homework Breakdown",
                "url": "https://steadyfocusco.relaxin.workers.dev/tools/homework-breakdown/",
                "keywords": ["homework", "homework help", "assignment breakdown", "study plan"],
            },
            {
                "slug": "morning-routine",
                "title": "Morning Routine",
                "url": "https://steadyfocusco.relaxin.workers.dev/tools/morning-routine/",
                "keywords": ["morning routine", "morning routine ADHD", "daily routine"],
            },
            {
                "slug": "printables",
                "title": "Printables",
                "url": "https://steadyfocusco.relaxin.workers.dev/printables/",
                "keywords": ["printables", "printable planner", "printable worksheets"],
            },
            {
                "slug": "guides",
                "title": "Guides",
                "url": "https://steadyfocusco.relaxin.workers.dev/guides/",
                "keywords": ["ADHD guide", "productivity guide", "study guide"],
            },
        ]

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host and self.smtp_user and self.smtp_password and self.smtp_from)

    def validate(self) -> None:
        """Validate configuration at startup. Raises ConfigError on problems."""
        if self.discovery_rate_limit < 1.0:
            raise ConfigError("DISCOVERY_RATE_LIMIT must be >= 1.0 second (conservative rate)")
        if self.daily_new_email_limit < 1:
            raise ConfigError("DAILY_NEW_EMAIL_LIMIT must be >= 1")
        if self.max_followups < 0 or self.max_followups > 2:
            raise ConfigError("MAX_FOLLOWUPS_PER_PROSPECT must be between 0 and 2")
        if not (0 <= self.min_overall_score <= 100):
            raise ConfigError("MIN_OVERALL_SCORE must be between 0 and 100")
        if not (0.0 <= self.page_match_confidence <= 1.0):
            raise ConfigError("PAGE_MATCH_CONFIDENCE must be between 0.0 and 1.0")
        if self.followup1_days < 1 or self.followup2_days < 1:
            raise ConfigError("Follow-up day settings must be >= 1")

    def target_page_by_slug(self, slug: str) -> dict | None:
        for page in self.target_pages:
            if page["slug"] == slug:
                return page
        return None


settings = Settings()
