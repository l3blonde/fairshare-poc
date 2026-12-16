from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


SCHEMA_VERSION = 3

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS households (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    current_week INTEGER NOT NULL DEFAULT 1 CHECK (current_week >= 1),
    last_spin_json TEXT,
    created_at TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS partners (
    id TEXT PRIMARY KEY,
    household_id TEXT NOT NULL REFERENCES households(id) ON DELETE CASCADE,
    slot TEXT NOT NULL CHECK (slot IN ('A', 'B')),
    name TEXT NOT NULL,
    weekly_available_minutes INTEGER NOT NULL DEFAULT 175 CHECK (weekly_available_minutes > 0),
    active_weekdays_json TEXT NOT NULL DEFAULT '[]',
    UNIQUE (household_id, slot)
) STRICT;

CREATE TABLE IF NOT EXISTS rooms (
    id TEXT PRIMARY KEY,
    household_id TEXT NOT NULL REFERENCES households(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    UNIQUE (household_id, name)
) STRICT;

CREATE TABLE IF NOT EXISTS chores (
    id TEXT PRIMARY KEY,
    household_id TEXT NOT NULL REFERENCES households(id) ON DELETE CASCADE,
    room_id TEXT NOT NULL REFERENCES rooms(id) ON DELETE CASCADE,
    assigned_partner_id TEXT REFERENCES partners(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    frequency TEXT NOT NULL,
    weekly_occurrences REAL NOT NULL CHECK (weekly_occurrences > 0),
    scheduled_days_json TEXT NOT NULL DEFAULT '[]',
    estimated_minutes INTEGER NOT NULL CHECK (estimated_minutes > 0),
    rotatable INTEGER NOT NULL DEFAULT 1 CHECK (rotatable IN (0, 1)),
    preference_partner_a TEXT NOT NULL DEFAULT 'its_fine' CHECK (preference_partner_a IN ('love_it', 'happy_to_do_it', 'its_fine', 'rather_skip_it', 'too_tough')),
    preference_partner_b TEXT NOT NULL DEFAULT 'its_fine' CHECK (preference_partner_b IN ('love_it', 'happy_to_do_it', 'its_fine', 'rather_skip_it', 'too_tough')),
    last_owner TEXT CHECK (last_owner IS NULL OR last_owner IN ('A', 'B')),
    swap_target_chore_id TEXT REFERENCES chores(id) ON DELETE SET NULL,
    rationale TEXT NOT NULL DEFAULT ''
) STRICT;

CREATE TABLE IF NOT EXISTS chore_completions (
    id TEXT PRIMARY KEY,
    household_id TEXT NOT NULL REFERENCES households(id) ON DELETE CASCADE,
    chore_id TEXT NOT NULL REFERENCES chores(id) ON DELETE CASCADE,
    completed_by_partner_id TEXT NOT NULL REFERENCES partners(id) ON DELETE CASCADE,
    week_number INTEGER NOT NULL CHECK (week_number >= 1),
    completed_day TEXT NOT NULL,
    actual_minutes INTEGER CHECK (actual_minutes IS NULL OR actual_minutes > 0),
    preference_rating TEXT CHECK (preference_rating IS NULL OR preference_rating IN ('love_it', 'happy_to_do_it', 'its_fine', 'rather_skip_it', 'too_tough')),
    skipped INTEGER NOT NULL DEFAULT 0 CHECK (skipped IN (0, 1)),
    created_at TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS weekly_plans (
    id TEXT PRIMARY KEY,
    household_id TEXT NOT NULL REFERENCES households(id) ON DELETE CASCADE,
    week_number INTEGER NOT NULL CHECK (week_number >= 1),
    fairness_mode TEXT NOT NULL,
    weight_a REAL NOT NULL CHECK (weight_a >= 0.0 AND weight_a <= 1.0),
    raw_minutes_a INTEGER NOT NULL CHECK (raw_minutes_a >= 0),
    raw_minutes_b INTEGER NOT NULL CHECK (raw_minutes_b >= 0),
    burden_a REAL NOT NULL CHECK (burden_a >= 0.0),
    burden_b REAL NOT NULL CHECK (burden_b >= 0.0),
    is_wef1_valid INTEGER NOT NULL CHECK (is_wef1_valid IN (0, 1)),
    UNIQUE (household_id, week_number)
) STRICT;

CREATE TABLE IF NOT EXISTS reward_offers (
    id TEXT PRIMARY KEY,
    household_id TEXT NOT NULL REFERENCES households(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT,
    category TEXT NOT NULL DEFAULT 'app_surprise' CHECK (category IN ('partner_a_pick', 'partner_b_pick', 'app_surprise')),
    source TEXT NOT NULL DEFAULT 'default' CHECK (source IN ('default', 'custom')),
    created_by_partner_id TEXT REFERENCES partners(id) ON DELETE SET NULL,
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))
) STRICT;

CREATE TABLE IF NOT EXISTS domain_events (
    id TEXT PRIMARY KEY,
    household_id TEXT NOT NULL REFERENCES households(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    source TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
) STRICT;

CREATE INDEX IF NOT EXISTS idx_partners_household ON partners(household_id);
CREATE INDEX IF NOT EXISTS idx_rooms_household ON rooms(household_id);
CREATE INDEX IF NOT EXISTS idx_chores_household ON chores(household_id);
CREATE INDEX IF NOT EXISTS idx_completions_chore_partner ON chore_completions(chore_id, completed_by_partner_id);
CREATE INDEX IF NOT EXISTS idx_completions_household ON chore_completions(household_id, week_number);
CREATE INDEX IF NOT EXISTS idx_weekly_plans_household ON weekly_plans(household_id, week_number);
CREATE INDEX IF NOT EXISTS idx_rewards_household ON reward_offers(household_id);
CREATE INDEX IF NOT EXISTS idx_events_household_time ON domain_events(household_id, created_at DESC);
"""


class SQLiteDatabase:
    """Manages SQLite connections, locking, and schema creation."""

    def __init__(self, db_path: str = "homeance.db") -> None:
        self.db_path = db_path
        self._lock = threading.RLock()
        self._memory_conn: Optional[sqlite3.Connection] = None
        if db_path == ":memory:":
            self._memory_conn = sqlite3.connect(":memory:", check_same_thread=False)
            self._configure_connection(self._memory_conn)
        else:
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _configure_connection(self, conn: sqlite3.Connection) -> None:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        if self.db_path != ":memory:":
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA synchronous = NORMAL;")

    def _connect(self) -> sqlite3.Connection:
        if self._memory_conn is not None:
            return self._memory_conn
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._configure_connection(conn)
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
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version < SCHEMA_VERSION:
                legacy = conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='households'"
                ).fetchone()
                if legacy is not None:
                    conn.execute("PRAGMA foreign_keys = OFF;")
                    conn.executescript(
                        """
                        DROP TABLE IF EXISTS domain_events;
                        DROP TABLE IF EXISTS chore_completions;
                        DROP TABLE IF EXISTS reward_offers;
                        DROP TABLE IF EXISTS weekly_plans;
                        DROP TABLE IF EXISTS chores;
                        DROP TABLE IF EXISTS rooms;
                        DROP TABLE IF EXISTS partners;
                        DROP TABLE IF EXISTS households;
                        """
                    )
                conn.executescript(SCHEMA_SQL)
                conn.execute("PRAGMA foreign_keys = ON;")
                conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION};")
