from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS households (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    current_week INTEGER NOT NULL,
    last_spin_json TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS partners (
    id TEXT PRIMARY KEY,
    household_id TEXT NOT NULL,
    slot TEXT NOT NULL,
    name TEXT NOT NULL,
    role TEXT NOT NULL,
    daily_available_minutes INTEGER NOT NULL,
    weekly_available_minutes INTEGER NOT NULL DEFAULT 175,
    busy_week INTEGER NOT NULL,
    active_weekdays_json TEXT NOT NULL,
    FOREIGN KEY (household_id) REFERENCES households(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS rooms (
    id TEXT PRIMARY KEY,
    household_id TEXT NOT NULL,
    name TEXT NOT NULL,
    is_active INTEGER NOT NULL,
    FOREIGN KEY (household_id) REFERENCES households(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS chores (
    id TEXT PRIMARY KEY,
    household_id TEXT NOT NULL,
    room_id TEXT NOT NULL,
    room_name TEXT NOT NULL,
    assigned_partner_id TEXT,
    assigned_slot TEXT,
    name TEXT NOT NULL,
    frequency TEXT NOT NULL,
    weekly_occurrences REAL NOT NULL,
    scheduled_days_json TEXT NOT NULL,
    estimated_minutes INTEGER NOT NULL,
    rotatable INTEGER NOT NULL,
    vibe_partner_a TEXT NOT NULL,
    vibe_partner_b TEXT NOT NULL,
    feedback_recorded_a INTEGER NOT NULL,
    feedback_recorded_b INTEGER NOT NULL,
    last_owner TEXT,
    swap_status TEXT NOT NULL,
    swap_target_chore_id TEXT,
    rationale TEXT NOT NULL,
    FOREIGN KEY (household_id) REFERENCES households(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS chore_completions (
    id TEXT PRIMARY KEY,
    household_id TEXT NOT NULL,
    chore_id TEXT NOT NULL,
    completed_by_partner_id TEXT NOT NULL,
    partner_slot TEXT NOT NULL,
    week_number INTEGER NOT NULL,
    completed_day TEXT NOT NULL,
    actual_minutes INTEGER,
    vibe_rating TEXT,
    skipped INTEGER NOT NULL DEFAULT 0,
    first_time_feedback INTEGER NOT NULL,
    FOREIGN KEY (household_id) REFERENCES households(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS weekly_plans (
    id TEXT PRIMARY KEY,
    household_id TEXT NOT NULL,
    week_number INTEGER NOT NULL,
    fairness_mode TEXT NOT NULL,
    weight_a REAL NOT NULL,
    weight_b REAL NOT NULL,
    raw_minutes_a INTEGER NOT NULL,
    raw_minutes_b INTEGER NOT NULL,
    effort_score_a REAL NOT NULL,
    effort_score_b REAL NOT NULL,
    is_wef1_valid INTEGER NOT NULL,
    is_pareto_optimal INTEGER NOT NULL,
    FOREIGN KEY (household_id) REFERENCES households(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS reward_offers (
    id TEXT PRIMARY KEY,
    household_id TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    category TEXT NOT NULL DEFAULT 'app_surprise',
    source TEXT NOT NULL DEFAULT 'default',
    created_by_partner_id TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (household_id) REFERENCES households(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS domain_events (
    id TEXT PRIMARY KEY,
    household_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    source TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (household_id) REFERENCES households(id) ON DELETE CASCADE
);
"""


class SQLiteDatabase:
    """Manages SQLite connections, locking, and schema creation."""

    def __init__(self, db_path: str = "homeance.db") -> None:
        self.db_path = db_path
        self._lock = threading.RLock()
        self._memory_conn: Optional[sqlite3.Connection] = None
        if db_path == ":memory:":
            self._memory_conn = sqlite3.connect(":memory:", check_same_thread=False)
            self._memory_conn.row_factory = sqlite3.Row
            self._memory_conn.execute("PRAGMA foreign_keys = ON;")
        else:
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        if self._memory_conn is not None:
            return self._memory_conn
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _close_if_needed(self, conn: sqlite3.Connection) -> None:
        if self._memory_conn is None:
            conn.close()

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn = self._connect()
            try:
                yield conn
                conn.commit()
            finally:
                self._close_if_needed(conn)

    def _init_schema(self) -> None:
        with self._tx() as conn:
            conn.executescript(SCHEMA_SQL)
            cols = {row["name"] for row in conn.execute("PRAGMA table_info(weekly_plans)").fetchall()}
            for old_col, new_col in (("disutility_a", "effort_score_a"), ("disutility_b", "effort_score_b")):
                if old_col in cols and new_col not in cols:
                    conn.execute(f"ALTER TABLE weekly_plans RENAME COLUMN {old_col} TO {new_col}")
