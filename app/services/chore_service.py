from __future__ import annotations

from app.db.events import EventBus
from app.db.repository import SQLiteStore
from app.schemas import (
    Chore,
    ChoreCompleteRequest,
    ChoreCompleteResponse,
    ChoreCompletion,
    ChoreCreateRequest,
    ChoreUpdateRequest,
    Room,
    SwapActionResponse,
    SwapInitiateRequest,
    SwapRespondRequest,
    frequency_to_weekly_occurrences,
)
from app.services.chore_catalog import WEEKDAYS_ORDER, normalize_room_name
from app.services.fairshare_solver import ema_duration


def add_chore(req: ChoreCreateRequest, store: SQLiteStore, event_bus: EventBus) -> Chore:
    """Create a custom chore inside a household room and emit CHORE_ADDED."""
    snapshot = store.get_snapshot(req.household_id)
    if snapshot is None:
        raise LookupError("Household not found")

    owner = {p.slot: p for p in snapshot.partners}[req.assigned_slot]
    resolved_room = normalize_room_name(req.room_name) or "Whole Home"
    room = next((r for r in snapshot.rooms if r.name.lower() == resolved_room.lower()), None)
    if room is None:
        room = Room(household_id=req.household_id, name=resolved_room, is_active=True)
        store.upsert_room(room)

    resolved_occ = (
        req.weekly_occurrences
        if "weekly_occurrences" in req.model_fields_set
        else frequency_to_weekly_occurrences(req.frequency)
    )
    chore = Chore(
        household_id=req.household_id,
        room_id=room.id,
        room_name=room.name,
        assigned_partner_id=owner.id,
        assigned_slot=req.assigned_slot,
        name=req.name,
        frequency=req.frequency,
        weekly_occurrences=resolved_occ,
        scheduled_days=list(req.scheduled_days),
        estimated_minutes=req.estimated_minutes,
        rotatable=req.rotatable,
        vibe_partner_a=req.vibe_partner_a,
        vibe_partner_b=req.vibe_partner_b,
        last_owner=req.assigned_slot,
        rationale=f"Added for {owner.name} ({req.estimated_minutes}m)",
    )
    store.upsert_chore(chore)
    event_bus.emit(req.household_id, "CHORE_ADDED", req.source, {"chore_id": chore.id, "name": chore.name})
    return chore


def edit_chore(
    chore_id: str, req: ChoreUpdateRequest, store: SQLiteStore, event_bus: EventBus
) -> Chore:
    """Update chore fields, frequency, or owner and emit CHORE_UPDATED."""
    chore = store.get_chore(chore_id)
    if chore is None:
        raise LookupError("Chore not found")

    if req.name is not None:
        chore.name = req.name
    if req.frequency is not None:
        chore.frequency = req.frequency
        if req.weekly_occurrences is None:
            chore.weekly_occurrences = frequency_to_weekly_occurrences(req.frequency)
    if req.weekly_occurrences is not None:
        chore.weekly_occurrences = req.weekly_occurrences
    if req.scheduled_days is not None:
        chore.scheduled_days = req.scheduled_days
    if req.estimated_minutes is not None:
        chore.estimated_minutes = req.estimated_minutes
    if req.vibe_partner_a is not None:
        chore.vibe_partner_a = req.vibe_partner_a
    if req.vibe_partner_b is not None:
        chore.vibe_partner_b = req.vibe_partner_b
    if req.rotatable is not None:
        chore.rotatable = req.rotatable
    if req.assigned_slot is not None:
        partners = {p.slot: p for p in store.get_partners(chore.household_id)}
        chore.assigned_slot = req.assigned_slot
        chore.assigned_partner_id = partners[req.assigned_slot].id

    store.upsert_chore(chore)
    event_bus.emit(chore.household_id, "CHORE_UPDATED", req.source, {"chore_id": chore.id, "name": chore.name})
    return chore


def log_chore_completion(
    chore_id: str, req: ChoreCompleteRequest, store: SQLiteStore, event_bus: EventBus
) -> ChoreCompleteResponse:
    """Log completion (or skip), update EMA duration + vibe, and emit CHORE_COMPLETED."""
    chore = store.get_chore(chore_id)
    if chore is None:
        raise LookupError("Chore not found")

    snapshot = store.get_snapshot(chore.household_id)
    assert snapshot is not None
    partner = {p.slot: p for p in snapshot.partners}[req.partner_slot]

    old_est = new_est = chore.estimated_minutes
    first_time = False
    recorded_vibe = None

    if not req.skipped:
        if req.actual_minutes is not None:
            new_est = ema_duration(old_est, req.actual_minutes)
            chore.estimated_minutes = new_est

        if req.vibe_rating is not None:
            if req.partner_slot == "A":
                first_time = not chore.feedback_recorded_a
                chore.vibe_partner_a, chore.feedback_recorded_a = req.vibe_rating, True
            else:
                first_time = not chore.feedback_recorded_b
                chore.vibe_partner_b, chore.feedback_recorded_b = req.vibe_rating, True
            recorded_vibe = req.vibe_rating

        if req.completed_day:
            canonical_day = {d.lower(): d for d in WEEKDAYS_ORDER}.get(req.completed_day.strip().lower())
            if canonical_day and canonical_day not in partner.active_weekdays:
                partner.active_weekdays.append(canonical_day)
                store.upsert_partner(partner)

        store.upsert_chore(chore)

    completion = ChoreCompletion(
        household_id=chore.household_id,
        chore_id=chore.id,
        completed_by_partner_id=partner.id,
        partner_slot=req.partner_slot,
        week_number=snapshot.household.current_week,
        completed_day=req.completed_day or "Wednesday",
        actual_minutes=None if req.skipped else req.actual_minutes,
        vibe_rating=None if req.skipped else recorded_vibe,
        skipped=req.skipped,
        first_time_feedback=first_time,
    )
    store.add_completion(completion)
    event_bus.emit(
        chore.household_id,
        "CHORE_COMPLETED",
        req.source,
        {
            "chore_id": chore.id,
            "partner_slot": req.partner_slot,
            "old_minutes": old_est,
            "new_minutes": new_est,
            "skipped": req.skipped,
            "vibe_recorded": recorded_vibe,
        },
    )
    return ChoreCompleteResponse(
        completion=completion,
        chore=chore,
        old_estimated_minutes=old_est,
        new_estimated_minutes=new_est,
        first_time_feedback_recorded=first_time,
    )


def request_chore_swap(
    req: SwapInitiateRequest, store: SQLiteStore, event_bus: EventBus
) -> SwapActionResponse:
    """Mark two chores as pending for a partner swap request."""
    src, tgt = store.get_chore(req.source_chore_id), store.get_chore(req.target_chore_id)
    if src is None or tgt is None:
        raise LookupError("Source or target chore not found")

    src.swap_status, src.swap_target_chore_id = "pending", tgt.id
    tgt.swap_status, tgt.swap_target_chore_id = "pending", src.id
    store.upsert_chores([src, tgt])
    event_bus.emit(
        req.household_id,
        "SWAP_REQUESTED",
        req.source,
        {"source_chore_id": src.id, "target_chore_id": tgt.id, "requested_by": req.requested_by},
    )
    return SwapActionResponse(
        status="pending",
        source_chore=src,
        target_chore=tgt,
        message=f"Swap pending between '{src.name}' and '{tgt.name}'.",
    )


def handle_swap_response(
    req: SwapRespondRequest, store: SQLiteStore, event_bus: EventBus
) -> SwapActionResponse:
    """Confirm or decline a pending chore swap and clear pending flags."""
    src = store.get_chore(req.source_chore_id)
    if src is None or not src.swap_target_chore_id:
        raise LookupError("Pending swap not found")
    tgt = store.get_chore(src.swap_target_chore_id)
    if tgt is None:
        raise LookupError("Target chore not found")

    if req.action == "confirm":
        src.assigned_slot, tgt.assigned_slot = tgt.assigned_slot, src.assigned_slot
        src.assigned_partner_id, tgt.assigned_partner_id = tgt.assigned_partner_id, src.assigned_partner_id
        src.last_owner, tgt.last_owner = src.assigned_slot, tgt.assigned_slot
        status_out, event_type = "confirmed", "SWAP_CONFIRMED"
        msg = f"Swap confirmed: '{src.name}' and '{tgt.name}'."
    else:
        status_out, event_type = "declined", "SWAP_DECLINED"
        msg = "Swap declined: original owners kept."

    src.swap_status = tgt.swap_status = "none"
    src.swap_target_chore_id = tgt.swap_target_chore_id = None
    store.upsert_chores([src, tgt])
    event_bus.emit(
        req.household_id,
        event_type,  # type: ignore[arg-type]
        req.source,
        {
            "source_chore_id": src.id,
            "target_chore_id": tgt.id,
            "responded_by": req.responded_by,
            "action": req.action,
        },
    )
    return SwapActionResponse(status=status_out, source_chore=src, target_chore=tgt, message=msg)  # type: ignore[arg-type]
