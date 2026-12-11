from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app.db.events import EventBus
from app.db.repository import SQLiteStore
from app.dependencies import get_event_bus, get_store
from app.schemas import (
    Chore,
    ChoreCompleteRequest,
    ChoreCompleteResponse,
    ChoreCreateRequest,
    ChoreUpdateRequest,
    DomainEventEnvelope,
    EventDispatchRequest,
    SwapActionResponse,
    SwapInitiateRequest,
    SwapRespondRequest,
    TemplatesResponse,
)
from app.services.chore_catalog import get_templates_catalog
from app.services.chore_service import (
    add_chore,
    edit_chore,
    handle_swap_response,
    log_chore_completion,
    request_chore_swap,
)

router = APIRouter()


@router.get("/api/chores/templates", response_model=TemplatesResponse, tags=["2. Set Up Chores"], summary="List room-based chore catalogue")
def list_chore_templates(
    rooms: Optional[list[str]] = Query(default=None),
    per_room: int = Query(default=2, ge=1, le=10),
    include_one_off: bool = Query(default=True),
) -> TemplatesResponse:
    return get_templates_catalog(selected_rooms=rooms, per_room=per_room, include_one_off=include_one_off)


@router.post("/api/chores", response_model=Chore, tags=["2. Set Up Chores"], summary="Add a chore")
def create_chore(
    req: ChoreCreateRequest,
    store: SQLiteStore = Depends(get_store),
    event_bus: EventBus = Depends(get_event_bus),
) -> Chore:
    try:
        return add_chore(req, store, event_bus)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.patch("/api/chores/{chore_id}", response_model=Chore, tags=["2. Set Up Chores"], summary="Update chore details or preferences")
def update_chore(
    chore_id: str,
    req: ChoreUpdateRequest,
    store: SQLiteStore = Depends(get_store),
    event_bus: EventBus = Depends(get_event_bus),
) -> Chore:
    try:
        return edit_chore(chore_id, req, store, event_bus)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/api/chores/{chore_id}/complete", response_model=ChoreCompleteResponse, tags=["4. Complete & Swap Chores"], summary="Complete chore (or mark skipped) and update EMA time + preference")
def complete_chore(
    chore_id: str,
    req: ChoreCompleteRequest,
    store: SQLiteStore = Depends(get_store),
    event_bus: EventBus = Depends(get_event_bus),
) -> ChoreCompleteResponse:
    try:
        return log_chore_completion(chore_id, req, store, event_bus)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/api/chores/swap", response_model=SwapActionResponse, tags=["4. Complete & Swap Chores"], summary="Request non-blocking swap")
def initiate_swap(
    req: SwapInitiateRequest,
    store: SQLiteStore = Depends(get_store),
    event_bus: EventBus = Depends(get_event_bus),
) -> SwapActionResponse:
    try:
        return request_chore_swap(req, store, event_bus)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/api/chores/swap/respond", response_model=SwapActionResponse, tags=["4. Complete & Swap Chores"], summary="Confirm or decline swap")
def respond_to_swap(
    req: SwapRespondRequest,
    store: SQLiteStore = Depends(get_store),
    event_bus: EventBus = Depends(get_event_bus),
) -> SwapActionResponse:
    try:
        return handle_swap_response(req, store, event_bus)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/api/events", response_model=DomainEventEnvelope, tags=["4. Complete & Swap Chores"], summary="Record a household activity event")
def record_household_event(
    req: EventDispatchRequest,
    store: SQLiteStore = Depends(get_store),
    event_bus: EventBus = Depends(get_event_bus),
) -> DomainEventEnvelope:
    if store.get_household(req.household_id) is None:
        raise HTTPException(status_code=404, detail="Household not found")
    return event_bus.emit(req.household_id, req.event_type, req.source, req.payload)
