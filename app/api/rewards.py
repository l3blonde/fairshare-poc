from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.db.events import EventBus
from app.db.repository import SQLiteStore
from app.dependencies import get_event_bus, get_store
from app.schemas import (
    JoyJarResponse,
    RewardItem,
    RewardUpdateRequest,
    SpinWheelRequest,
    SpinWheelResponse,
)
from app.services.rewards_service import (
    build_initial_joy_jar_items,
    build_joy_jar_view,
    spin_joy_jar_wheel,
)

router = APIRouter(tags=["5. Rewards & Joy Jar"])


@router.get("/api/rewards/{household_id}/jar", response_model=JoyJarResponse, summary="Get Joy Jar rewards & wheel slices")
def get_joy_jar(household_id: str, store: SQLiteStore = Depends(get_store)) -> JoyJarResponse:
    household = store.get_household(household_id)
    if household is None:
        raise HTTPException(status_code=404, detail="Household not found")
    return build_joy_jar_view(household_id, store.get_reward_items(household_id), household.last_spin_result)


@router.put("/api/rewards/{household_id}/offers", response_model=JoyJarResponse, summary="Update Joy Jar reward options")
def update_reward_offers(
    household_id: str,
    req: RewardUpdateRequest,
    store: SQLiteStore = Depends(get_store),
    event_bus: EventBus = Depends(get_event_bus),
) -> JoyJarResponse:
    snapshot = store.get_snapshot(household_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="Household not found")

    pa = next(p for p in snapshot.partners if p.slot == "A")
    pb = next(p for p in snapshot.partners if p.slot == "B")
    new_items: list[RewardItem] = (
        build_initial_joy_jar_items(household_id, pa, pb, date_ideas=req.items) if req.items else []
    )
    store.replace_reward_items(household_id, new_items)
    event_bus.emit(household_id, "REWARDS_UPDATED", "tap", {"item_count": len(new_items)})
    return build_joy_jar_view(household_id, new_items, snapshot.household.last_spin_result)


@router.post("/api/rewards/spinning-wheel", response_model=SpinWheelResponse, summary="Spin 6-slice random reward wheel")
@router.post("/api/fairshare/spinning-wheel", response_model=SpinWheelResponse, include_in_schema=False)
def spin_spinning_wheel(
    req: SpinWheelRequest,
    store: SQLiteStore = Depends(get_store),
    event_bus: EventBus = Depends(get_event_bus),
) -> SpinWheelResponse:
    hid = req.household_id or store.get_latest_household_id()
    if hid is None:
        raise HTTPException(status_code=404, detail="No household found. Create a household first.")
    household = store.get_household(hid)
    if household is None:
        raise HTTPException(status_code=404, detail="Household not found")

    week_num = req.week_number or household.current_week
    try:
        result = spin_joy_jar_wheel(hid, store.get_reward_items(hid), week_number=week_num)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    household.last_spin_result = result.selected_reward
    store.update_household(household)
    event_bus.emit(
        hid,
        "WHEEL_SPUN",
        "tap",
        {
            "week_number": week_num,
            "selected_reward_id": result.selected_reward.selected_reward_id,
            "title": result.selected_reward.title,
            "category": result.selected_reward.category,
        },
    )
    return result
