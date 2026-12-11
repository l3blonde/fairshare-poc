from __future__ import annotations

from app.db.events import EventBus
from app.db.repository import SQLiteStore
from app.schemas import (
    Household,
    HouseholdCreateResponse,
    HouseholdSetupRequest,
    Partner,
    PartnerAvailabilityUpdate,
    PartnerSetupInput,
    Room,
)
from app.services.chore_catalog import WEEKDAYS_ORDER, normalize_room_name
from app.services.rewards_service import build_initial_joy_jar_items


def _resolve_partner_capacity(p_in: PartnerSetupInput) -> tuple[int, int]:
    if p_in.weekly_available_minutes is not None:
        weekly = p_in.weekly_available_minutes
        daily = p_in.daily_available_minutes or max(5, min(240, round(weekly / 7)))
        return daily, weekly
    if p_in.daily_available_minutes is not None:
        daily = p_in.daily_available_minutes
        return daily, daily * 7
    return 25, 175


def _normalize_weekdays(days: list[str]) -> list[str]:
    lookup = {d.lower(): d for d in WEEKDAYS_ORDER}
    out: list[str] = []
    for raw in days:
        canonical = lookup.get(raw.strip().lower())
        if canonical and canonical not in out:
            out.append(canonical)
    return out


def create_household_bundle(
    req: HouseholdSetupRequest,
    store: SQLiteStore,
    event_bus: EventBus,
) -> HouseholdCreateResponse:
    """Create Household, Partners, Rooms, and initial Joy Jar items."""
    household = Household(name=req.household_name, current_week=1)
    p_a_in, p_b_in = req.partners[0], req.partners[1]
    daily_a, weekly_a = _resolve_partner_capacity(p_a_in)
    daily_b, weekly_b = _resolve_partner_capacity(p_b_in)

    partner_a = Partner(
        household_id=household.id,
        slot="A",
        name=p_a_in.name,
        role="creator",
        daily_available_minutes=daily_a,
        weekly_available_minutes=weekly_a,
        busy_week=False,
        active_weekdays=_normalize_weekdays(p_a_in.available_weekdays),
    )
    partner_b = Partner(
        household_id=household.id,
        slot="B",
        name=p_b_in.name,
        role="partner",
        daily_available_minutes=daily_b,
        weekly_available_minutes=weekly_b,
        busy_week=False,
        active_weekdays=_normalize_weekdays(p_b_in.available_weekdays),
    )

    rooms: list[Room] = []
    seen: set[str] = set()
    for raw_room in req.rooms:
        norm = normalize_room_name(raw_room)
        if norm and norm.lower() not in seen:
            seen.add(norm.lower())
            rooms.append(Room(household_id=household.id, name=norm, is_active=True))
    if not rooms:
        rooms = [Room(household_id=household.id, name="Whole Home", is_active=True)]

    reward_items = build_initial_joy_jar_items(
        household_id=household.id,
        partner_a=partner_a,
        partner_b=partner_b,
        date_ideas=req.date_ideas,
    )

    store.save_household_bundle(
        household=household,
        partners=[partner_a, partner_b],
        rooms=rooms,
        chores=[],
        weekly_plan=None,
        reward_items=reward_items,
    )
    event_bus.emit(
        household_id=household.id,
        event_type="HOUSEHOLD_ONBOARDED",
        source="tap",
        payload={"rooms": [r.name for r in rooms], "reward_count": len(reward_items)},
    )
    return HouseholdCreateResponse(
        household=household,
        partners=[partner_a, partner_b],
        rooms=rooms,
        reward_items=reward_items,
    )


def update_partner_availability(
    partner_id: str,
    req: PartnerAvailabilityUpdate,
    store: SQLiteStore,
    event_bus: EventBus,
) -> Partner:
    """Update partner weekly capacity, active weekdays, and busy-week flag."""
    partner = store.get_partner_by_id(partner_id)
    if partner is None:
        raise LookupError("Partner not found")

    if req.weekly_available_minutes is not None:
        partner.weekly_available_minutes = req.weekly_available_minutes
        partner.daily_available_minutes = max(5, min(240, round(req.weekly_available_minutes / 7)))
    elif req.daily_available_minutes is not None:
        partner.daily_available_minutes = req.daily_available_minutes
        partner.weekly_available_minutes = req.daily_available_minutes * 7

    if req.available_weekdays is not None:
        partner.active_weekdays = _normalize_weekdays(req.available_weekdays)
    if req.busy_week is not None:
        partner.busy_week = req.busy_week

    store.upsert_partner(partner)
    event_bus.emit(
        household_id=partner.household_id,
        event_type="BUSY_WEEK_TOGGLED",
        source=req.source,
        payload={
            "partner_id": partner.id,
            "slot": partner.slot,
            "daily_available_minutes": partner.daily_available_minutes,
            "weekly_available_minutes": partner.weekly_available_minutes,
            "active_weekdays": partner.active_weekdays,
            "busy_week": partner.busy_week,
        },
    )
    return partner
