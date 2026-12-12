from __future__ import annotations

import json
import sqlite3
from typing import Any, Optional

from app.db.database import utc_now_iso
from app.db.readers import SQLiteReadMixin
from app.schemas import (
    Chore,
    ChoreCompletion,
    DomainEventEnvelope,
    EventType,
    Household,
    Partner,
    RewardItem,
    Room,
    WeeklyPlan,
)


class SQLiteStore(SQLiteReadMixin):
    """SQLite CRUD repository for Homeance entities and domain events."""

    def save_household_bundle(
        self,
        household: Household,
        partners: list[Partner],
        rooms: list[Room],
        chores: list[Chore],
        weekly_plan: Optional[WeeklyPlan],
        reward_items: list[RewardItem],
    ) -> None:
        with self._tx() as conn:
            self._upsert_household_conn(conn, household)
            for p in partners:
                self._upsert_partner_conn(conn, p)
            for r in rooms:
                self._upsert_room_conn(conn, r)
            for c in chores:
                self._upsert_chore_conn(conn, c)
            if weekly_plan is not None:
                self._upsert_weekly_plan_conn(conn, weekly_plan)
            self._replace_reward_items_conn(conn, household.id, reward_items)

    def _upsert_household_conn(self, conn: sqlite3.Connection, h: Household) -> None:
        last_spin = h.last_spin_result.model_dump_json() if h.last_spin_result else None
        conn.execute(
            "INSERT OR REPLACE INTO households (id, name, current_week, last_spin_json, created_at) VALUES (?, ?, ?, ?, ?)",
            (h.id, h.name, h.current_week, last_spin, utc_now_iso()),
        )

    def update_household(self, h: Household) -> None:
        last_spin = h.last_spin_result.model_dump_json() if h.last_spin_result else None
        with self._tx() as conn:
            conn.execute(
                "UPDATE households SET name = ?, current_week = ?, last_spin_json = ? WHERE id = ?",
                (h.name, h.current_week, last_spin, h.id),
            )

    def _upsert_partner_conn(self, conn: sqlite3.Connection, p: Partner) -> None:
        conn.execute(
            """
            INSERT OR REPLACE INTO partners
            (id, household_id, slot, name, role, daily_available_minutes,
             weekly_available_minutes, busy_week, active_weekdays_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                p.id, p.household_id, p.slot, p.name, p.role,
                p.daily_available_minutes, p.weekly_available_minutes,
                int(p.busy_week), json.dumps(p.active_weekdays),
            ),
        )

    def upsert_partner(self, partner: Partner) -> None:
        with self._tx() as conn:
            self._upsert_partner_conn(conn, partner)

    def _upsert_room_conn(self, conn: sqlite3.Connection, room: Room) -> None:
        conn.execute(
            "INSERT OR REPLACE INTO rooms (id, household_id, name, is_active) VALUES (?, ?, ?, ?)",
            (room.id, room.household_id, room.name, int(room.is_active)),
        )

    def upsert_room(self, room: Room) -> None:
        with self._tx() as conn:
            self._upsert_room_conn(conn, room)

    def _upsert_chore_conn(self, conn: sqlite3.Connection, c: Chore) -> None:
        conn.execute(
            """
            INSERT OR REPLACE INTO chores
            (id, household_id, room_id, room_name, assigned_partner_id, assigned_slot,
             name, frequency, weekly_occurrences, scheduled_days_json, estimated_minutes,
             rotatable, vibe_partner_a, vibe_partner_b, feedback_recorded_a, feedback_recorded_b,
             last_owner, swap_status, swap_target_chore_id, rationale)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                c.id, c.household_id, c.room_id, c.room_name, c.assigned_partner_id,
                c.assigned_slot, c.name, c.frequency, c.weekly_occurrences,
                json.dumps(c.scheduled_days), c.estimated_minutes, int(c.rotatable),
                c.vibe_partner_a, c.vibe_partner_b, int(c.feedback_recorded_a),
                int(c.feedback_recorded_b), c.last_owner, c.swap_status,
                c.swap_target_chore_id, c.rationale,
            ),
        )

    def upsert_chore(self, chore: Chore) -> None:
        self.upsert_chores([chore])

    def upsert_chores(self, chores: list[Chore]) -> None:
        with self._tx() as conn:
            for c in chores:
                self._upsert_chore_conn(conn, c)

    def add_completion(self, comp: ChoreCompletion) -> None:
        with self._tx() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO chore_completions
                (id, household_id, chore_id, completed_by_partner_id, partner_slot,
                 week_number, completed_day, actual_minutes, vibe_rating, skipped,
                 first_time_feedback)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    comp.id, comp.household_id, comp.chore_id, comp.completed_by_partner_id,
                    comp.partner_slot, comp.week_number, comp.completed_day,
                    comp.actual_minutes, comp.vibe_rating, int(comp.skipped),
                    int(comp.first_time_feedback),
                ),
            )

    def _upsert_weekly_plan_conn(self, conn: sqlite3.Connection, plan: WeeklyPlan) -> None:
        conn.execute(
            """
            INSERT OR REPLACE INTO weekly_plans
            (id, household_id, week_number, fairness_mode, weight_a, weight_b,
             raw_minutes_a, raw_minutes_b, effort_score_a, effort_score_b,
             is_wef1_valid, is_pareto_optimal)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                plan.id, plan.household_id, plan.week_number, plan.fairness_mode,
                plan.weight_a, plan.weight_b, plan.raw_minutes_a, plan.raw_minutes_b,
                plan.effort_score_a, plan.effort_score_b, int(plan.is_wef1_valid),
                int(plan.is_pareto_optimal),
            ),
        )

    def upsert_weekly_plan(self, plan: WeeklyPlan) -> None:
        with self._tx() as conn:
            self._upsert_weekly_plan_conn(conn, plan)

    def _replace_reward_items_conn(
        self, conn: sqlite3.Connection, household_id: str, items: list[RewardItem]
    ) -> None:
        conn.execute("DELETE FROM reward_offers WHERE household_id = ?", (household_id,))
        for item in items:
            conn.execute(
                """
                INSERT INTO reward_offers
                (id, household_id, title, description, category, source, created_by_partner_id, is_active)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item.id, item.household_id, item.title, item.description,
                    item.category, item.source, item.created_by_partner_id, int(item.is_active),
                ),
            )

    def replace_reward_items(self, household_id: str, items: list[RewardItem]) -> None:
        with self._tx() as conn:
            self._replace_reward_items_conn(conn, household_id, items)

    def append_event(
        self, household_id: str, event_type: EventType, source: str, payload: dict[str, Any]
    ) -> DomainEventEnvelope:
        envelope = DomainEventEnvelope(
            household_id=household_id, event_type=event_type,
            source=source, payload=payload, created_at=utc_now_iso(),
        )
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO domain_events (id, household_id, event_type, source, payload_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (envelope.id, envelope.household_id, envelope.event_type, envelope.source, json.dumps(envelope.payload), envelope.created_at),
            )
        return envelope

    def reset_all(self) -> None:
        with self._tx() as conn:
            conn.executescript(
                """
                DELETE FROM domain_events;
                DELETE FROM chore_completions;
                DELETE FROM reward_offers;
                DELETE FROM weekly_plans;
                DELETE FROM chores;
                DELETE FROM rooms;
                DELETE FROM partners;
                DELETE FROM households;
                """
            )
