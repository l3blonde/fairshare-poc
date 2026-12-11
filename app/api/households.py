from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.db.events import EventBus
from app.db.repository import SQLiteStore
from app.dependencies import get_event_bus, get_store
from app.schemas import (
    HouseholdCreateResponse,
    HouseholdSetupRequest,
    HouseholdSnapshot,
    Partner,
    PartnerAvailabilityUpdate,
)
from app.services.household_service import (
    create_household_bundle,
    update_partner_availability,
)

router = APIRouter(tags=["1. Set Up Home"])


@router.post(
    "/api/households",
    response_model=HouseholdCreateResponse,
    summary="Create household, partners, rooms & Joy Jar",
)
def create_household(
    req: HouseholdSetupRequest,
    store: SQLiteStore = Depends(get_store),
    event_bus: EventBus = Depends(get_event_bus),
) -> HouseholdCreateResponse:
    return create_household_bundle(req, store, event_bus)


@router.get(
    "/api/households/current",
    response_model=HouseholdSnapshot,
    summary="Get latest household state",
)
def get_current_household(store: SQLiteStore = Depends(get_store)) -> HouseholdSnapshot:
    hid = store.get_latest_household_id()
    if hid is None:
        raise HTTPException(
            status_code=404,
            detail="No household yet. Call POST /api/households or POST /api/fairshare/starter-plan first.",
        )
    snap = store.get_snapshot(hid)
    if snap is None:
        raise HTTPException(status_code=404, detail="Household not found")
    return snap


@router.get(
    "/api/households/{household_id}",
    response_model=HouseholdSnapshot,
    summary="Get household by ID",
)
def get_household(
    household_id: str,
    store: SQLiteStore = Depends(get_store),
) -> HouseholdSnapshot:
    snap = store.get_snapshot(household_id)
    if snap is None:
        raise HTTPException(status_code=404, detail="Household not found")
    return snap


@router.patch(
    "/api/partners/{partner_id}/availability",
    response_model=Partner,
    summary="Update partner weekly availability & available weekdays",
)
def patch_partner_availability(
    partner_id: str,
    req: PartnerAvailabilityUpdate,
    store: SQLiteStore = Depends(get_store),
    event_bus: EventBus = Depends(get_event_bus),
) -> Partner:
    try:
        return update_partner_availability(partner_id, req, store, event_bus)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
