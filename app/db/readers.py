from __future__ import annotations

import json
import sqlite3
from typing import Any, Optional

from app.db.database import SQLiteDatabase
from app.schemas import (
    Chore,
    ChoreCompletion,
    DomainEventEnvelope,
    Household,
    HouseholdSnapshot,
    Partner,
    RewardItem,
    Room,
    SpinResult,
    WeeklyPlan,
    normalize_preference,
)


class SQLiteReadMixin(SQLiteDatabase):
    """Read-only SQLite query helpers."""

    def _query_all(self, sql: str, params: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
        with self._lock:
            conn = self._connect()
            try:
                return conn.execute(sql, params).fetchall()
            finally:
                self._close_if_needed(conn)

    def _query_one(self, sql: str, params: tuple[Any, ...] = ()) -> Optional[sqlite3.Row]:
        rows = self._query_all(sql, params)
        return rows[0] if rows else None

    def get_latest_household_id(self) -> Optional[str]:
        row = self._query_one("SELECT id FROM households ORDER BY created_at DESC LIMIT 1")
        return row["id"] if row else None

    def get_household(self, household_id: str) -> Optional[Household]:
        r = self._query_one("SELECT * FROM households WHERE id = ?", (household_id,))
        if not r:
            return None
        spin = SpinResult.model_validate_json(r["last_spin_json"]) if r["last_spin_json"] else None
        return Household(id=r["id"], name=r["name"], current_week=r["current_week"], last_spin_result=spin)

    def _row_to_partner(self, r: sqlite3.Row) -> Partner:
        return Partner.model_validate({**dict(r), "active_weekdays": json.loads(r["active_weekdays_json"])})

    def get_partners(self, household_id: str) -> list[Partner]:
        rows = self._query_all("SELECT * FROM partners WHERE household_id = ? ORDER BY slot ASC", (household_id,))
        return [self._row_to_partner(r) for r in rows]

    def get_partner_by_id(self, partner_id: str) -> Optional[Partner]:
        r = self._query_one("SELECT * FROM partners WHERE id = ?", (partner_id,))
        return self._row_to_partner(r) if r else None

    def get_rooms(self, household_id: str) -> list[Room]:
        rows = self._query_all("SELECT * FROM rooms WHERE household_id = ?", (household_id,))
        return [Room.model_validate(dict(r)) for r in rows]

    def _row_to_chore(self, r: sqlite3.Row) -> Chore:
        return Chore.model_validate(
            {
                **dict(r),
                "scheduled_days": json.loads(r["scheduled_days_json"]),
                "preference_partner_a": normalize_preference(r["preference_partner_a"]),
                "preference_partner_b": normalize_preference(r["preference_partner_b"]),
            }
        )

    def get_chores(self, household_id: str) -> list[Chore]:
        rows = self._query_all(
            """
            SELECT c.*, r.name AS room_name, p.slot AS assigned_slot
            FROM chores c
            JOIN rooms r ON r.id = c.room_id
            LEFT JOIN partners p ON p.id = c.assigned_partner_id
            WHERE c.household_id = ?
            """,
            (household_id,),
        )
        return [self._row_to_chore(r) for r in rows]

    def get_chore(self, chore_id: str) -> Optional[Chore]:
        r = self._query_one(
            """
            SELECT c.*, r.name AS room_name, p.slot AS assigned_slot
            FROM chores c
            JOIN rooms r ON r.id = c.room_id
            LEFT JOIN partners p ON p.id = c.assigned_partner_id
            WHERE c.id = ?
            """,
            (chore_id,),
        )
        return self._row_to_chore(r) if r else None

    def get_completions(self, household_id: str) -> list[ChoreCompletion]:
        rows = self._query_all(
            """
            SELECT cc.*, p.slot AS partner_slot
            FROM chore_completions cc
            JOIN partners p ON p.id = cc.completed_by_partner_id
            WHERE cc.household_id = ?
            ORDER BY cc.created_at ASC
            """,
            (household_id,),
        )
        return [
            ChoreCompletion.model_validate(
                {**dict(r), "preference_rating": normalize_preference(r["preference_rating"]) if r["preference_rating"] else None}
            )
            for r in rows
        ]

    def has_partner_feedback(self, chore_id: str, partner_id: str) -> bool:
        row = self._query_one(
            """
            SELECT 1 FROM chore_completions
            WHERE chore_id = ? AND completed_by_partner_id = ?
              AND skipped = 0 AND preference_rating IS NOT NULL
            LIMIT 1
            """,
            (chore_id, partner_id),
        )
        return row is not None

    def get_weekly_plans(self, household_id: str) -> list[WeeklyPlan]:
        rows = self._query_all(
            "SELECT * FROM weekly_plans WHERE household_id = ? ORDER BY week_number ASC", (household_id,)
        )
        plans: list[WeeklyPlan] = []
        for r in rows:
            item = dict(r)
            if item.get("fairness_mode") in ("week2_perceived_disutility", "week2_effort_score"):
                item["fairness_mode"] = "week2_perceived_burden"
            plans.append(WeeklyPlan.model_validate(item))
        return plans

    def get_reward_items(self, household_id: str) -> list[RewardItem]:
        rows = self._query_all("SELECT * FROM reward_offers WHERE household_id = ?", (household_id,))
        return [RewardItem.model_validate(dict(r)) for r in rows]

    def get_recent_events(self, household_id: str, limit: int = 25) -> list[DomainEventEnvelope]:
        rows = self._query_all(
            "SELECT * FROM domain_events WHERE household_id = ? ORDER BY created_at DESC LIMIT ?",
            (household_id, limit),
        )
        return [
            DomainEventEnvelope.model_validate({**dict(r), "payload": json.loads(r["payload_json"])})
            for r in rows
        ]

    def get_snapshot(self, household_id: str) -> Optional[HouseholdSnapshot]:
        household = self.get_household(household_id)
        if household is None:
            return None
        return HouseholdSnapshot(
            household=household,
            partners=self.get_partners(household_id),
            rooms=self.get_rooms(household_id),
            chores=self.get_chores(household_id),
            completions=self.get_completions(household_id),
            weekly_plans=self.get_weekly_plans(household_id),
            reward_items=self.get_reward_items(household_id),
            recent_events=self.get_recent_events(household_id),
        )
