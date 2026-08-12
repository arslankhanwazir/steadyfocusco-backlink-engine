"""SQLite database layer for the backlink engine."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.config import settings
from app.database.models import (
    BACKLINK_NOT_FOUND,
    BACKLINKS,
    CAMPAIGNS,
    CONTACTS,
    FOLLOWUPS,
    OPPORTUNITIES,
    OUTREACH,
    PROSPECTS,
    RUNS,
    SETTINGS,
    utc_now,
)

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS {PROSPECTS} (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain TEXT NOT NULL,
    page_url TEXT NOT NULL UNIQUE,
    page_title TEXT DEFAULT '',
    page_description TEXT DEFAULT '',
    topic TEXT DEFAULT '',
    opportunity_type TEXT DEFAULT 'unknown',
    contact_url TEXT DEFAULT '',
    email TEXT DEFAULT '',
    relevance_score REAL DEFAULT 0,
    quality_score REAL DEFAULT 0,
    spam_score REAL DEFAULT 0,
    overall_score REAL DEFAULT 0,
    target_page TEXT DEFAULT '',
    status TEXT DEFAULT 'new',
    first_seen TEXT DEFAULT '',
    last_checked TEXT DEFAULT '',
    notes TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS {CONTACTS} (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    prospect_id INTEGER NOT NULL,
    name TEXT DEFAULT '',
    email TEXT DEFAULT '',
    role TEXT DEFAULT '',
    source TEXT DEFAULT '',
    verified INTEGER DEFAULT 0,
    created_at TEXT DEFAULT '',
    FOREIGN KEY (prospect_id) REFERENCES {PROSPECTS}(id)
);

CREATE TABLE IF NOT EXISTS {OPPORTUNITIES} (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    prospect_id INTEGER NOT NULL,
    type TEXT DEFAULT 'unknown',
    description TEXT DEFAULT '',
    target_page TEXT DEFAULT '',
    confidence REAL DEFAULT 0,
    created_at TEXT DEFAULT '',
    FOREIGN KEY (prospect_id) REFERENCES {PROSPECTS}(id)
);

CREATE TABLE IF NOT EXISTS {OUTREACH} (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    prospect_id INTEGER NOT NULL,
    campaign_id INTEGER DEFAULT 0,
    subject TEXT DEFAULT '',
    body TEXT DEFAULT '',
    status TEXT DEFAULT 'queued',
    sent_at TEXT DEFAULT '',
    followup_count INTEGER DEFAULT 0,
    last_followup TEXT DEFAULT '',
    response_status TEXT DEFAULT '',
    FOREIGN KEY (prospect_id) REFERENCES {PROSPECTS}(id)
);

CREATE TABLE IF NOT EXISTS {FOLLOWUPS} (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    outreach_id INTEGER NOT NULL,
    prospect_id INTEGER NOT NULL,
    followup_number INTEGER DEFAULT 1,
    subject TEXT DEFAULT '',
    body TEXT DEFAULT '',
    status TEXT DEFAULT 'queued',
    scheduled_for TEXT DEFAULT '',
    sent_at TEXT DEFAULT '',
    FOREIGN KEY (outreach_id) REFERENCES {OUTREACH}(id)
);

CREATE TABLE IF NOT EXISTS {BACKLINKS} (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    prospect_id INTEGER NOT NULL,
    target_url TEXT DEFAULT '',
    source_url TEXT DEFAULT '',
    anchor_text TEXT DEFAULT '',
    first_seen TEXT DEFAULT '',
    last_checked TEXT DEFAULT '',
    status TEXT DEFAULT 'not_found',
    FOREIGN KEY (prospect_id) REFERENCES {PROSPECTS}(id)
);

CREATE TABLE IF NOT EXISTS {CAMPAIGNS} (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    target_page TEXT DEFAULT '',
    description TEXT DEFAULT '',
    status TEXT DEFAULT 'active',
    created_at TEXT DEFAULT '',
    updated_at TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS {SETTINGS} (
    key TEXT PRIMARY KEY,
    value TEXT DEFAULT '',
    updated_at TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS {RUNS} (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job TEXT DEFAULT '',
    start_time TEXT DEFAULT '',
    end_time TEXT DEFAULT '',
    items_discovered INTEGER DEFAULT 0,
    items_qualified INTEGER DEFAULT 0,
    items_rejected INTEGER DEFAULT 0,
    emails_queued INTEGER DEFAULT 0,
    emails_sent INTEGER DEFAULT 0,
    errors INTEGER DEFAULT 0,
    notes TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_prospects_status ON {PROSPECTS}(status);
CREATE INDEX IF NOT EXISTS idx_prospects_domain ON {PROSPECTS}(domain);
CREATE INDEX IF NOT EXISTS idx_outreach_status ON {OUTREACH}(status);
CREATE INDEX IF NOT EXISTS idx_backlinks_status ON {BACKLINKS}(status);
CREATE INDEX IF NOT EXISTS idx_followups_status ON {FOLLOWUPS}(status);
"""


class Database:
    """Thin wrapper around SQLite with connection management."""

    def __init__(self, db_path: Optional[str] = None) -> None:
        self.db_path = db_path or settings.database_path
        # Ensure parent directory exists
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA)
            conn.commit()

    @contextmanager
    def transaction(self):
        conn = self._connect()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ---------- Prospects ----------

    def insert_prospect(self, data: Dict[str, Any]) -> int:
        now = utc_now()
        with self.transaction() as conn:
            cur = conn.execute(
                f"""INSERT INTO {PROSPECTS}
                    (domain, page_url, page_title, page_description, topic,
                     opportunity_type, contact_url, email, relevance_score,
                     quality_score, spam_score, overall_score, target_page,
                     status, first_seen, last_checked, notes)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    data.get("domain", ""),
                    data.get("page_url", ""),
                    data.get("page_title", ""),
                    data.get("page_description", ""),
                    data.get("topic", ""),
                    data.get("opportunity_type", "unknown"),
                    data.get("contact_url", ""),
                    data.get("email", ""),
                    data.get("relevance_score", 0),
                    data.get("quality_score", 0),
                    data.get("spam_score", 0),
                    data.get("overall_score", 0),
                    data.get("target_page", ""),
                    data.get("status", "new"),
                    data.get("first_seen", now),
                    data.get("last_checked", now),
                    data.get("notes", ""),
                ),
            )
            return cur.lastrowid

    def get_prospect_by_url(self, page_url: str) -> Optional[sqlite3.Row]:
        with self._connect() as conn:
            return conn.execute(
                f"SELECT * FROM {PROSPECTS} WHERE page_url = ?", (page_url,)
            ).fetchone()

    def get_prospect(self, prospect_id: int) -> Optional[sqlite3.Row]:
        with self._connect() as conn:
            return conn.execute(
                f"SELECT * FROM {PROSPECTS} WHERE id = ?", (prospect_id,)
            ).fetchone()

    def update_prospect(self, prospect_id: int, data: Dict[str, Any]) -> None:
        if not data:
            return
        fields = ", ".join(f"{k} = ?" for k in data.keys())
        values = list(data.values()) + [prospect_id]
        with self.transaction() as conn:
            conn.execute(
                f"UPDATE {PROSPECTS} SET {fields} WHERE id = ?", values
            )

    def list_prospects(
        self,
        status: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
        min_score: Optional[float] = None,
    ) -> List[sqlite3.Row]:
        query = f"SELECT * FROM {PROSPECTS}"
        conditions = []
        params: List[Any] = []
        if status:
            conditions.append("status = ?")
            params.append(status)
        if min_score is not None:
            conditions.append("overall_score >= ?")
            params.append(min_score)
        if conditions:
            query += " WHERE " + " AND ".join(conditions)
        query += " ORDER BY overall_score DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        with self._connect() as conn:
            return conn.execute(query, params).fetchall()

    def count_prospects(self, status: Optional[str] = None) -> int:
        query = f"SELECT COUNT(*) as c FROM {PROSPECTS}"
        params: List[Any] = []
        if status:
            query += " WHERE status = ?"
            params.append(status)
        with self._connect() as conn:
            row = conn.execute(query, params).fetchone()
            return row["c"] if row else 0

    def prospect_exists(self, page_url: str) -> bool:
        return self.get_prospect_by_url(page_url) is not None

    # ---------- Contacts ----------

    def insert_contact(self, data: Dict[str, Any]) -> int:
        with self.transaction() as conn:
            cur = conn.execute(
                f"""INSERT INTO {CONTACTS}
                    (prospect_id, name, email, role, source, verified, created_at)
                    VALUES (?,?,?,?,?,?,?)""",
                (
                    data.get("prospect_id", 0),
                    data.get("name", ""),
                    data.get("email", ""),
                    data.get("role", ""),
                    data.get("source", ""),
                    1 if data.get("verified") else 0,
                    data.get("created_at", utc_now()),
                ),
            )
            return cur.lastrowid

    def list_contacts(self, prospect_id: int) -> List[sqlite3.Row]:
        with self._connect() as conn:
            return conn.execute(
                f"SELECT * FROM {CONTACTS} WHERE prospect_id = ?", (prospect_id,)
            ).fetchall()

    # ---------- Opportunities ----------

    def insert_opportunity(self, data: Dict[str, Any]) -> int:
        with self.transaction() as conn:
            cur = conn.execute(
                f"""INSERT INTO {OPPORTUNITIES}
                    (prospect_id, type, description, target_page, confidence, created_at)
                    VALUES (?,?,?,?,?,?)""",
                (
                    data.get("prospect_id", 0),
                    data.get("type", "unknown"),
                    data.get("description", ""),
                    data.get("target_page", ""),
                    data.get("confidence", 0),
                    data.get("created_at", utc_now()),
                ),
            )
            return cur.lastrowid

    # ---------- Outreach ----------

    def insert_outreach(self, data: Dict[str, Any]) -> int:
        with self.transaction() as conn:
            cur = conn.execute(
                f"""INSERT INTO {OUTREACH}
                    (prospect_id, campaign_id, subject, body, status, sent_at,
                     followup_count, last_followup, response_status)
                    VALUES (?,?,?,?,?,?,?,?,?)""",
                (
                    data.get("prospect_id", 0),
                    data.get("campaign_id", 0),
                    data.get("subject", ""),
                    data.get("body", ""),
                    data.get("status", "queued"),
                    data.get("sent_at", ""),
                    data.get("followup_count", 0),
                    data.get("last_followup", ""),
                    data.get("response_status", ""),
                ),
            )
            return cur.lastrowid

    def get_outreach(self, outreach_id: int) -> Optional[sqlite3.Row]:
        with self._connect() as conn:
            return conn.execute(
                f"SELECT * FROM {OUTREACH} WHERE id = ?", (outreach_id,)
            ).fetchone()

    def get_outreach_by_prospect(self, prospect_id: int) -> Optional[sqlite3.Row]:
        with self._connect() as conn:
            return conn.execute(
                f"SELECT * FROM {OUTREACH} WHERE prospect_id = ? ORDER BY id DESC LIMIT 1",
                (prospect_id,),
            ).fetchone()

    def update_outreach(self, outreach_id: int, data: Dict[str, Any]) -> None:
        if not data:
            return
        fields = ", ".join(f"{k} = ?" for k in data.keys())
        values = list(data.values()) + [outreach_id]
        with self.transaction() as conn:
            conn.execute(f"UPDATE {OUTREACH} SET {fields} WHERE id = ?", values)

    def list_outreach(
        self, status: Optional[str] = None, limit: int = 100, offset: int = 0
    ) -> List[sqlite3.Row]:
        query = f"SELECT * FROM {OUTREACH}"
        params: List[Any] = []
        if status:
            query += " WHERE status = ?"
            params.append(status)
        query += " ORDER BY id DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        with self._connect() as conn:
            return conn.execute(query, params).fetchall()

    def count_outreach(self, status: Optional[str] = None) -> int:
        query = f"SELECT COUNT(*) as c FROM {OUTREACH}"
        params: List[Any] = []
        if status:
            query += " WHERE status = ?"
            params.append(status)
        with self._connect() as conn:
            row = conn.execute(query, params).fetchone()
            return row["c"] if row else 0

    def count_sent_today(self) -> int:
        """Count outreach sent today (UTC)."""
        today = utc_now()[:10]
        with self._connect() as conn:
            row = conn.execute(
                f"SELECT COUNT(*) as c FROM {OUTREACH} WHERE status = 'sent' AND sent_at LIKE ?",
                (f"{today}%",),
            ).fetchone()
            return row["c"] if row else 0

    # ---------- Followups ----------

    def insert_followup(self, data: Dict[str, Any]) -> int:
        with self.transaction() as conn:
            cur = conn.execute(
                f"""INSERT INTO {FOLLOWUPS}
                    (outreach_id, prospect_id, followup_number, subject, body,
                     status, scheduled_for, sent_at)
                    VALUES (?,?,?,?,?,?,?,?)""",
                (
                    data.get("outreach_id", 0),
                    data.get("prospect_id", 0),
                    data.get("followup_number", 1),
                    data.get("subject", ""),
                    data.get("body", ""),
                    data.get("status", "queued"),
                    data.get("scheduled_for", ""),
                    data.get("sent_at", ""),
                ),
            )
            return cur.lastrowid

    def list_followups(
        self, status: Optional[str] = None, due_before: Optional[str] = None
    ) -> List[sqlite3.Row]:
        query = f"SELECT * FROM {FOLLOWUPS}"
        conditions = []
        params: List[Any] = []
        if status:
            conditions.append("status = ?")
            params.append(status)
        if due_before:
            conditions.append("scheduled_for <= ?")
            params.append(due_before)
        if conditions:
            query += " WHERE " + " AND ".join(conditions)
        query += " ORDER BY scheduled_for ASC"
        with self._connect() as conn:
            return conn.execute(query, params).fetchall()

    def update_followup(self, followup_id: int, data: Dict[str, Any]) -> None:
        if not data:
            return
        fields = ", ".join(f"{k} = ?" for k in data.keys())
        values = list(data.values()) + [followup_id]
        with self.transaction() as conn:
            conn.execute(f"UPDATE {FOLLOWUPS} SET {fields} WHERE id = ?", values)

    # ---------- Backlinks ----------

    def insert_backlink(self, data: Dict[str, Any]) -> int:
        now = utc_now()
        with self.transaction() as conn:
            cur = conn.execute(
                f"""INSERT INTO {BACKLINKS}
                    (prospect_id, target_url, source_url, anchor_text,
                     first_seen, last_checked, status)
                    VALUES (?,?,?,?,?,?,?)""",
                (
                    data.get("prospect_id", 0),
                    data.get("target_url", ""),
                    data.get("source_url", ""),
                    data.get("anchor_text", ""),
                    data.get("first_seen", now),
                    data.get("last_checked", now),
                    data.get("status", BACKLINK_NOT_FOUND),
                ),
            )
            return cur.lastrowid

    def get_backlink_by_source(self, source_url: str) -> Optional[sqlite3.Row]:
        with self._connect() as conn:
            return conn.execute(
                f"SELECT * FROM {BACKLINKS} WHERE source_url = ?", (source_url,)
            ).fetchone()

    def update_backlink(self, backlink_id: int, data: Dict[str, Any]) -> None:
        if not data:
            return
        fields = ", ".join(f"{k} = ?" for k in data.keys())
        values = list(data.values()) + [backlink_id]
        with self.transaction() as conn:
            conn.execute(f"UPDATE {BACKLINKS} SET {fields} WHERE id = ?", values)

    def list_backlinks(self, status: Optional[str] = None) -> List[sqlite3.Row]:
        query = f"SELECT * FROM {BACKLINKS}"
        params: List[Any] = []
        if status:
            query += " WHERE status = ?"
            params.append(status)
        query += " ORDER BY last_checked DESC"
        with self._connect() as conn:
            return conn.execute(query, params).fetchall()

    def count_backlinks(self, status: Optional[str] = None) -> int:
        query = f"SELECT COUNT(*) as c FROM {BACKLINKS}"
        params: List[Any] = []
        if status:
            query += " WHERE status = ?"
            params.append(status)
        with self._connect() as conn:
            row = conn.execute(query, params).fetchone()
            return row["c"] if row else 0

    def count_referring_domains(self) -> int:
        with self._connect() as conn:
            row = conn.execute(
                f"SELECT COUNT(DISTINCT source_url) as c FROM {BACKLINKS} WHERE status = 'found'"
            ).fetchone()
            return row["c"] if row else 0

    # ---------- Campaigns ----------

    def insert_campaign(self, data: Dict[str, Any]) -> int:
        now = utc_now()
        with self.transaction() as conn:
            cur = conn.execute(
                f"""INSERT INTO {CAMPAIGNS}
                    (name, target_page, description, status, created_at, updated_at)
                    VALUES (?,?,?,?,?,?)""",
                (
                    data.get("name", ""),
                    data.get("target_page", ""),
                    data.get("description", ""),
                    data.get("status", "active"),
                    data.get("created_at", now),
                    data.get("updated_at", now),
                ),
            )
            return cur.lastrowid

    def get_campaign_by_name(self, name: str) -> Optional[sqlite3.Row]:
        with self._connect() as conn:
            return conn.execute(
                f"SELECT * FROM {CAMPAIGNS} WHERE name = ?", (name,)
            ).fetchone()

    def list_campaigns(self) -> List[sqlite3.Row]:
        with self._connect() as conn:
            return conn.execute(f"SELECT * FROM {CAMPAIGNS} ORDER BY id").fetchall()

    # ---------- Settings ----------

    def get_setting(self, key: str) -> Optional[str]:
        with self._connect() as conn:
            row = conn.execute(
                f"SELECT value FROM {SETTINGS} WHERE key = ?", (key,)
            ).fetchone()
            return row["value"] if row else None

    def set_setting(self, key: str, value: str) -> None:
        with self.transaction() as conn:
            conn.execute(
                f"""INSERT INTO {SETTINGS} (key, value, updated_at)
                    VALUES (?,?,?)
                    ON CONFLICT(key) DO UPDATE SET value = excluded.value,
                    updated_at = excluded.updated_at""",
                (key, value, utc_now()),
            )

    # ---------- Runs ----------

    def start_run(self, job: str) -> int:
        with self.transaction() as conn:
            cur = conn.execute(
                f"INSERT INTO {RUNS} (job, start_time) VALUES (?,?)",
                (job, utc_now()),
            )
            return cur.lastrowid

    def finish_run(
        self,
        run_id: int,
        items_discovered: int = 0,
        items_qualified: int = 0,
        items_rejected: int = 0,
        emails_queued: int = 0,
        emails_sent: int = 0,
        errors: int = 0,
        notes: str = "",
    ) -> None:
        with self.transaction() as conn:
            conn.execute(
                f"""UPDATE {RUNS} SET end_time = ?, items_discovered = ?,
                    items_qualified = ?, items_rejected = ?, emails_queued = ?,
                    emails_sent = ?, errors = ?, notes = ? WHERE id = ?""",
                (
                    utc_now(),
                    items_discovered,
                    items_qualified,
                    items_rejected,
                    emails_queued,
                    emails_sent,
                    errors,
                    notes,
                    run_id,
                ),
            )

    def list_runs(self, limit: int = 20) -> List[sqlite3.Row]:
        with self._connect() as conn:
            return conn.execute(
                f"SELECT * FROM {RUNS} ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()


# Singleton instance
db = Database()