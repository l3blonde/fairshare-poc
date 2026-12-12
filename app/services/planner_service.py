from __future__ import annotations

from typing import Optional

from app.db.events import EventBus
from app.db.repository import SQLiteStore
from app.schemas import (
    Chore,
    ChoreAssignmentOut,
    ChoreInput,
    ChoreTemplateItem,
    EnvyAudit,
    HouseholdSetupRequest,
    Partner,
    PartnerInput,
    PartnerSlot,
    RebalanceAction,
    RebalanceRequest,
    RebalanceResponse,
    Room,
    StarterChoreInput,
    StarterPlanResponse,
    WeeklyPlan,
    frequency_to_weekly_occurrences,
)
from app.services.chore_catalog import (
    WEEKDAYS_ORDER,
    get_hetus_fallback_chores,
    get_template_by_id,
    normalize_room_name,
    select_top_chores_for_rooms,
)
from app.services.fairshare_solver import (
    SolverResult,
    evaluate_kept_math,
    solve_rebalance_math,
    solve_starter_50_50,
)
from app.services.household_service import create_household_bundle
from app.services.planner_helpers import (
    assignments_timeline,
    build_chore_rationale,
    chores_timeline,
    preferred_days_for_chore,
)

HEURISTIC_NOTES = [
    "EMA duration smoothing (0.7 * old + 0.3 * actual, min 5m; unchanged if skipped)",
    "Vibe effort multipliers (enjoy=0.7, like=0.85, neutral=1.0, rather_skip=1.15, dislike=1.3)",
    "Mutual-dislike weekly alternation lock",
    "Available-weekday placement",
]


def _chore_to_input(c: Chore, with_vibes: bool = False) -> ChoreInput:
    """Convert a stored Chore into the minimal ChoreInput used by the solver."""
    return ChoreInput(
        id=c.id,
        name=c.name,
        minutes=c.estimated_minutes,
        weekly_occurrences=c.weekly_occurrences,
        vibe_a=c.vibe_partner_a if with_vibes else "neutral",
        vibe_b=c.vibe_partner_b if with_vibes else "neutral",
        last_owner=(c.assigned_slot or c.last_owner) if with_vibes else None,
        room_name=c.room_name,
        scheduled_days=c.scheduled_days,
    )


def _partner_to_input(p: Partner) -> PartnerInput:
    return PartnerInput(
        name=p.name,
        weekly_available_minutes=p.weekly_available_minutes,
        daily_available_minutes=p.daily_available_minutes,
        active_weekdays=p.active_weekdays,
    )


def _get_or_create_room(
    name: str, household_id: str, rooms: list[Room], room_by_name: dict[str, Room], store: SQLiteStore
) -> Room:
    existing = room_by_name.get(name.lower())
    if existing is not None:
        return existing
    room = Room(household_id=household_id, name=name, is_active=True)
    store.upsert_room(room)
    room_by_name[name.lower()] = room
    rooms.append(room)
    return room


def _chore_from_selection(
    sc: StarterChoreInput, household_id: str, rooms: list[Room], room_by_name: dict[str, Room], store: SQLiteStore
) -> Optional[Chore]:
    tpl = get_template_by_id(sc.template_id) if sc.template_id else None
    name = (sc.name or (tpl.name if tpl else "")).strip()
    if not name:
        return None
    fallback = rooms[0]
    norm_room = normalize_room_name(sc.room_name or (tpl.room_name if tpl else fallback.name))
    room_obj = _get_or_create_room(norm_room or fallback.name, household_id, rooms, room_by_name, store)

    freq = sc.frequency or (tpl.frequency if tpl else "weekly")
    occ = sc.weekly_occurrences if sc.weekly_occurrences is not None else frequency_to_weekly_occurrences(freq)
    est = sc.estimated_minutes if sc.estimated_minutes is not None else (tpl.estimated_minutes if tpl else 15)
    if sc.scheduled_days is not None:
        days = list(sc.scheduled_days)
    elif tpl is not None:
        days = list(tpl.default_days)
    else:
        days = list(WEEKDAYS_ORDER) if freq == "daily" else ["Saturday"]

    return Chore(
        household_id=household_id, room_id=room_obj.id, room_name=room_obj.name,
        name=name, frequency=freq, weekly_occurrences=occ, scheduled_days=days, estimated_minutes=est,
    )


def _chore_from_template(tpl: ChoreTemplateItem, household_id: str, room_by_name: dict[str, Room], fallback: Room) -> Chore:
    room_obj = room_by_name.get(tpl.room_name.lower(), fallback)
    return Chore(
        household_id=household_id, room_id=room_obj.id, room_name=tpl.room_name, name=tpl.name,
        frequency=tpl.frequency, weekly_occurrences=tpl.weekly_occurrences,
        scheduled_days=list(tpl.default_days), estimated_minutes=tpl.estimated_minutes,
    )


def _resolve_starter_chores(
    req: HouseholdSetupRequest, household_id: str, rooms: list[Room], store: SQLiteStore
) -> tuple[list[Chore], bool]:
    room_by_name = {r.name.lower(): r for r in rooms}
    if req.selected_chores:
        picked = [c for sc in req.selected_chores if (c := _chore_from_selection(sc, household_id, rooms, room_by_name, store))]
        if picked:
            return picked, False

    templates = select_top_chores_for_rooms(req.rooms, per_room=req.chores_per_room, include_one_off=False) if req.rooms else []
    fallback_used = not templates
    if fallback_used:
        templates = get_hetus_fallback_chores()
    return [_chore_from_template(t, household_id, room_by_name, rooms[0]) for t in templates], fallback_used


def generate_starter_plan(req: HouseholdSetupRequest, store: SQLiteStore, event_bus: EventBus) -> StarterPlanResponse:
    """Create household and compute the Week-1 50/50 raw-minute starter plan."""
    bundle = create_household_bundle(req, store, event_bus)
    household, partner_a, partner_b = bundle.household, bundle.partners[0], bundle.partners[1]
    rooms = list(bundle.rooms)

    chores, fallback_used = _resolve_starter_chores(req, household.id, rooms, store)
    chore_inputs = [_chore_to_input(c) for c in chores]

    total_avail = max(1, partner_a.weekly_available_minutes + partner_b.weekly_available_minutes)
    w_a = partner_a.weekly_available_minutes / total_avail
    bundle_a_set = set(solve_starter_50_50(chore_inputs, w_a=w_a, w_b=1.0 - w_a)[0])

    raw_a = raw_b = 0
    for idx, c in enumerate(chores):
        slot: PartnerSlot = "A" if idx in bundle_a_set else "B"
        owner = partner_a if slot == "A" else partner_b
        c.assigned_slot, c.assigned_partner_id, c.last_owner = slot, owner.id, slot
        weekly_min = round(c.estimated_minutes * c.weekly_occurrences)
        if slot == "A":
            raw_a += weekly_min
        else:
            raw_b += weekly_min
        c.rationale = f"Week 1 50/50 starter split -> {owner.name} ({weekly_min}m/wk, baseline 1.0x)"

    weekly_plan = WeeklyPlan(
        household_id=household.id, week_number=1, fairness_mode="week1_50_50_minutes",
        weight_a=round(w_a, 3), weight_b=round(1.0 - w_a, 3),
        raw_minutes_a=raw_a, raw_minutes_b=raw_b, effort_score_a=float(raw_a), effort_score_b=float(raw_b),
    )
    store.upsert_chores(chores)
    store.upsert_weekly_plan(weekly_plan)
    event_bus.emit(
        household.id, "STARTER_PLAN_GENERATED", "system",
        {"raw_minutes_a": raw_a, "raw_minutes_b": raw_b, "chore_count": len(chores), "hetus_fallback_used": fallback_used},
    )

    prefix = "No rooms or chores selected -> suggested 2 common Eurostat HETUS chores (AC313 & AC321). " if fallback_used else ""
    return StarterPlanResponse(
        household=household, partners=[partner_a, partner_b], rooms=rooms, chores=chores,
        weekly_plan=weekly_plan, timeline_by_day=chores_timeline(chores, partner_a.name, partner_b.name),
        reward_items=bundle.reward_items, hetus_fallback_used=fallback_used,
        fairness_note=(
            f"{prefix}Week 1 starter split: {partner_a.name} {raw_a}m vs "
            f"{partner_b.name} {raw_b}m (baseline 1.0x; optionally add weekly availability & weekdays next or skip to keep 50/50)."
        ),
    )


def _format_rebalance_response(
    chores: list[ChoreInput], partner_a: PartnerInput, partner_b: PartnerInput,
    solved: SolverResult, week_number: int, action: RebalanceAction, household_id: Optional[str],
) -> RebalanceResponse:
    vec, kept = solved.vectors, action == "keep_original"
    ea_after = round(sum(vec.effort_a[i] for i in solved.best_a), 1)
    eb_after = round(sum(vec.effort_b[i] for i in solved.best_b), 1)
    ea_views_b = round(sum(vec.effort_a[i] for i in solved.best_b), 1)
    eb_views_a = round(sum(vec.effort_b[i] for i in solved.best_a), 1)

    prev_a = {i for i, c in enumerate(chores) if (c.last_owner if c.last_owner in ("A", "B") else ("A" if i % 2 == 0 else "B")) == "A"}
    ea_before = round(sum(vec.effort_a[i] for i in prev_a), 1)
    eb_before = round(sum(vec.effort_b[i] for i in range(len(chores)) if i not in prev_a), 1)
    joint_before, joint_after = round(ea_before + eb_before, 1), round(ea_after + eb_after, 1)
    drop_pct = round(((joint_before - joint_after) / joint_before) * 100.0, 1) if joint_before > 0 else 0.0

    raw_a = round(sum(vec.weekly_minutes[j] for j in solved.best_a))
    raw_b = round(sum(vec.weekly_minutes[j] for j in solved.best_b))
    total_raw = max(1, raw_a + raw_b)
    busy_slot: Optional[PartnerSlot] = "A" if vec.avail_a < vec.avail_b else ("B" if vec.avail_b < vec.avail_a else None)

    if kept and week_number == 1 and busy_slot is None:
        fairness_mode = "week1_50_50_minutes"
    elif busy_slot is not None:
        fairness_mode = "week2_busy_week_wef1"
    else:
        fairness_mode = "week2_effort_score"

    best_a_set = set(solved.best_a)
    day_cursor: dict[PartnerSlot, int] = {"A": 0, "B": 0}
    assignments = [
        ChoreAssignmentOut(
            chore_id=c.id, name=c.name, room_name=c.room_name,
            assigned_to=(assignee := "A" if idx in best_a_set else "B"),
            assigned_name=partner_a.name if assignee == "A" else partner_b.name,
            weekly_minutes=round(vec.weekly_minutes[idx], 1),
            effort_score=round(vec.effort_a[idx] if assignee == "A" else vec.effort_b[idx], 1),
            rotated=(not kept) and (idx in solved.locked),
            scheduled_days=preferred_days_for_chore(c, assignee, partner_a, partner_b, day_cursor),
            rationale=build_chore_rationale(
                vec.vibes_a[idx] if assignee == "A" else vec.vibes_b[idx],
                vec.vibes_b[idx] if assignee == "A" else vec.vibes_a[idx],
                c.last_owner, assignee, partner_a.name, partner_b.name,
                (not kept) and (idx in solved.locked), busy_slot, kept,
            ),
        )
        for idx, c in enumerate(chores)
    ]

    envy_audit = EnvyAudit(
        a_own_effort_score=ea_after, a_views_b_effort_score=ea_views_b,
        a_envy_free_exact=(ea_after / vec.w_a) <= (ea_views_b / vec.w_b) + 1e-9,
        b_own_effort_score=eb_after, b_views_a_effort_score=eb_views_a,
        b_envy_free_exact=(eb_after / vec.w_b) <= (eb_views_a / vec.w_a) + 1e-9,
        is_wef1=solved.is_wef1, is_pareto_optimal=solved.is_pareto_optimal,
    )
    guarantees = [
        label for ok, label in (
            (solved.is_wef1, "Weighted Envy-Free up to One Chore (WEF1)"),
            (solved.is_pareto_optimal, "Pareto Optimal (within rotation-valid splits)"),
            (envy_audit.a_envy_free_exact and envy_audit.b_envy_free_exact, "Strict Weighted Envy-Free (verified on this split)"),
        ) if ok
    ]
    summary = (
        f"Week {week_number} original allocation kept untouched ({partner_a.name} {raw_a}m / {partner_b.name} {raw_b}m)."
        if kept
        else f"Week {week_number} Kajibuntan WEF1 + PO cut joint effort score by {drop_pct}% ({joint_before} -> {joint_after})."
    )
    return RebalanceResponse(
        household_id=household_id, week_number=week_number, action_applied=action,
        fairness_mode=fairness_mode,  # type: ignore[arg-type]
        weights={"A": round(vec.w_a, 3), "B": round(vec.w_b, 3)},
        raw_minutes={"A": raw_a, "B": raw_b},
        raw_minute_split_pct={"A": round((raw_a / total_raw) * 100.0, 1), "B": round((raw_b / total_raw) * 100.0, 1)},
        before_effort_score={"A": ea_before, "B": eb_before}, after_effort_score={"A": ea_after, "B": eb_after},
        joint_effort_before=joint_before, joint_effort_after=joint_after, joint_effort_drop_pct=drop_pct,
        is_wef1=solved.is_wef1, is_pareto_optimal=solved.is_pareto_optimal,
        mathematical_guarantees=guarantees, heuristic_components=list(HEURISTIC_NOTES),
        envy_audit=envy_audit,
        assigned_A=[chores[i].name for i in solved.best_a],
        assigned_B=[chores[i].name for i in solved.best_b],
        rotated_chores=[] if kept else [chores[i].name for i in sorted(solved.locked)],
        assignments=assignments, summary=summary,
    )


def rebalance_inline(req: RebalanceRequest) -> RebalanceResponse:
    assert req.chores is not None and req.partner_a is not None and req.partner_b is not None
    week = 1 if req.action == "rebalance_current_week" else req.target_week
    solved = evaluate_kept_math(req.chores, req.partner_a, req.partner_b) if req.action == "keep_original" else solve_rebalance_math(req.chores, req.partner_a, req.partner_b)
    res = _format_rebalance_response(req.chores, req.partner_a, req.partner_b, solved, week, req.action, req.household_id)
    res.timeline_by_day = assignments_timeline(res.assignments, req.chores)
    return res


def rebalance_household(household_id: str, req: RebalanceRequest, store: SQLiteStore, event_bus: EventBus) -> RebalanceResponse:
    snapshot = store.get_snapshot(household_id)
    if snapshot is None:
        raise LookupError("Household not found")

    partners = {p.slot: p for p in snapshot.partners}
    pa, pb = partners["A"], partners["B"]
    action = req.action
    resolved_week = (
        snapshot.household.current_week
        if action == "rebalance_current_week" or (action == "keep_original" and "target_week" not in req.model_fields_set)
        else req.target_week
    )

    chore_inputs = [_chore_to_input(c, with_vibes=True) for c in snapshot.chores]
    p_a_in, p_b_in = _partner_to_input(pa), _partner_to_input(pb)
    solved = evaluate_kept_math(chore_inputs, p_a_in, p_b_in) if action == "keep_original" else solve_rebalance_math(chore_inputs, p_a_in, p_b_in)
    result = _format_rebalance_response(chore_inputs, p_a_in, p_b_in, solved, resolved_week, action, household_id)

    if not req.persist:
        result.timeline_by_day = assignments_timeline(result.assignments, chore_inputs)
        return result

    assign_map = {a.chore_id: a for a in result.assignments}
    for c in snapshot.chores:
        out = assign_map[c.id]
        if action != "keep_original":
            c.last_owner = c.assigned_slot or c.last_owner
            c.assigned_slot, c.assigned_partner_id = out.assigned_to, (pa.id if out.assigned_to == "A" else pb.id)
            c.scheduled_days, c.swap_status, c.swap_target_chore_id = out.scheduled_days, "none", None
        c.rationale = out.rationale
    store.upsert_chores(snapshot.chores)

    snapshot.household.current_week = resolved_week
    store.update_household(snapshot.household)
    store.upsert_weekly_plan(
        WeeklyPlan(
            household_id=household_id, week_number=resolved_week, fairness_mode=result.fairness_mode,
            weight_a=result.weights["A"], weight_b=result.weights["B"],
            raw_minutes_a=result.raw_minutes["A"], raw_minutes_b=result.raw_minutes["B"],
            effort_score_a=result.after_effort_score["A"], effort_score_b=result.after_effort_score["B"],
            is_wef1_valid=result.is_wef1, is_pareto_optimal=result.is_pareto_optimal,
        )
    )
    event_bus.emit(
        household_id, "WEEK_REBALANCED", "system",
        {"week_number": resolved_week, "action_applied": action, "joint_effort_before": result.joint_effort_before, "joint_effort_after": result.joint_effort_after, "is_wef1": result.is_wef1},
    )
    result.timeline_by_day = chores_timeline(snapshot.chores, pa.name, pb.name)
    return result
