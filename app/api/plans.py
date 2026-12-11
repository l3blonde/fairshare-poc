from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.db.events import EventBus
from app.db.repository import SQLiteStore
from app.dependencies import get_event_bus, get_store
from app.schemas import (
    HouseholdSetupRequest,
    RebalanceRequest,
    RebalanceResponse,
    StarterPlanResponse,
)
from app.services.planner_service import (
    generate_starter_plan,
    rebalance_household,
    rebalance_inline,
)

router = APIRouter(tags=["3. Plan & Share Chores"])


@router.post(
    "/api/fairshare/starter-plan",
    response_model=StarterPlanResponse,
    summary="Generate Week-1 50/50 starter plan",
)
def create_starter_plan(
    req: HouseholdSetupRequest,
    store: SQLiteStore = Depends(get_store),
    event_bus: EventBus = Depends(get_event_bus),
) -> StarterPlanResponse:
    return generate_starter_plan(req, store, event_bus)


@router.post(
    "/api/fairshare/rebalance",
    response_model=RebalanceResponse,
    summary="Rebalance Week 2+ with EMA, Kujibuntan solver and WEF1",
)
def rebalance_plan(
    req: RebalanceRequest,
    store: SQLiteStore = Depends(get_store),
    event_bus: EventBus = Depends(get_event_bus),
) -> RebalanceResponse:
    if req.chores is not None and req.partner_a is not None and req.partner_b is not None:
        return rebalance_inline(req)

    hid = req.household_id or store.get_latest_household_id()
    if hid is None:
        raise HTTPException(
            status_code=400,
            detail="Provide either inline chores + partner_a + partner_b or a valid household_id.",
        )
    try:
        return rebalance_household(hid, req, store, event_bus)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
