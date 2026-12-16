from __future__ import annotations

from typing import Any, Optional

from app.schemas import (
    Chore,
    ChoreAssignmentOut,
    ChoreInput,
    DayScheduleItem,
    PartnerInput,
    PartnerSlot,
    PreferenceValue,
)
from app.services.chore_catalog import WEEKDAYS_ORDER
from app.services.fairshare_solver import PREFERENCE_MULTIPLIER


def _build_timeline(entries: list[tuple[list[str], dict[str, Any]]]) -> dict[str, list[DayScheduleItem]]:
    timeline: dict[str, list[DayScheduleItem]] = {day: [] for day in WEEKDAYS_ORDER}
    for days, fields in entries:
        for d in days or ["Wednesday"]:
            target = d if d in timeline else "Wednesday"
            timeline[target].append(DayScheduleItem(day=target, **fields))
    return timeline


def chores_timeline(chores: list[Chore], name_a: str, name_b: str) -> dict[str, list[DayScheduleItem]]:
    return _build_timeline([
        (
            c.scheduled_days,
            {
                "chore_id": c.id,
                "chore_name": c.name,
                "room_name": c.room_name,
                "assigned_slot": c.assigned_slot or "A",
                "assigned_name": name_a if (c.assigned_slot or "A") == "A" else name_b,
                "estimated_minutes": c.estimated_minutes,
                "swap_status": c.swap_status,
                "rationale": c.rationale,
            },
        )
        for c in chores
    ])


def assignments_timeline(
    assignments: list[ChoreAssignmentOut], chores: list[ChoreInput]
) -> dict[str, list[DayScheduleItem]]:
    est_by_id = {c.id: c.minutes for c in chores}
    return _build_timeline([
        (
            item.scheduled_days,
            {
                "chore_id": item.chore_id,
                "chore_name": item.name,
                "room_name": item.room_name,
                "assigned_slot": item.assigned_to,
                "assigned_name": item.assigned_name,
                "estimated_minutes": est_by_id.get(item.chore_id, round(item.weekly_minutes)),
                "swap_status": "none",
                "rationale": item.rationale,
            },
        )
        for item in assignments
    ])


def preferred_days_for_chore(
    chore: ChoreInput,
    assignee: PartnerSlot,
    partner_a: PartnerInput,
    partner_b: PartnerInput,
    cursor: dict[PartnerSlot, int],
) -> list[str]:
    if chore.scheduled_days and len(chore.scheduled_days) >= 7:
        return list(chore.scheduled_days)
    target = partner_a if assignee == "A" else partner_b
    available = (
        list(target.available_weekdays)
        if target.available_weekdays is not None
        else list(target.active_weekdays)
    )
    if not available:
        return list(chore.scheduled_days)
    matched = [d for d in chore.scheduled_days if d in available]
    if matched and len(matched) == len(chore.scheduled_days):
        return matched
    needed = max(1, len(chore.scheduled_days))
    chosen = list(matched)
    idx = cursor.get(assignee, 0)
    while len(chosen) < needed:
        day = available[idx % len(available)]
        idx += 1
        if day not in chosen or len(available) < needed:
            chosen.append(day)
        if idx - cursor.get(assignee, 0) > len(available) * needed:
            break
    cursor[assignee] = idx
    return chosen


def build_chore_rationale(
    p_self: PreferenceValue,
    p_other: PreferenceValue,
    last_owner: Optional[PartnerSlot],
    assignee: PartnerSlot,
    name_a: str,
    name_b: str,
    rotated: bool,
    busy_slot: Optional[PartnerSlot],
    kept: bool,
) -> str:
    assignee_name = name_a if assignee == "A" else name_b
    other_name = name_b if assignee == "A" else name_a
    if kept:
        return f"Kept with {assignee_name} per household fairness choice"
    mult = PREFERENCE_MULTIPLIER[p_self]
    if rotated and last_owner in ("A", "B"):
        return f"Assigned to {assignee_name} · mutually tough, rotated fairly from {other_name} last week"
    if p_self in ("love_it", "happy_to_do_it") and p_other in ("too_tough", "rather_skip_it"):
        return f"Assigned to {assignee_name} · matched {assignee_name}'s preference ({mult:g}x) & spared {other_name}'s heavy rating"
    if p_self in ("love_it", "happy_to_do_it"):
        return f"Assigned to {assignee_name} · matched {assignee_name}'s preference ({mult:g}x)"
    if p_other in ("too_tough", "rather_skip_it"):
        return f"Assigned to {assignee_name} · spared {other_name}'s heavy rating ({PREFERENCE_MULTIPLIER[p_other]:g}x)"
    if busy_slot is not None and busy_slot != assignee:
        busy_name = name_a if busy_slot == "A" else name_b
        return f"Assigned to {assignee_name} · protects {busy_name}'s Busy Week capacity"
    return f"Assigned to {assignee_name} · balances perceived weekly WEF1 burden"
