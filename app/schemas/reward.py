from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from app.schemas.common import RewardCategory, RewardSource, new_id


class SpinResult(BaseModel):
    id: str = Field(default_factory=new_id)
    household_id: str
    week_number: int = 1
    selected_reward_id: str
    title: str
    description: Optional[str] = None
    category: RewardCategory
    source: RewardSource
    created_by_partner_id: Optional[str] = None
    slice_count: int
    spun_at: str = ""


class RewardItem(BaseModel):
    id: str = Field(default_factory=new_id)
    household_id: str
    title: str
    description: Optional[str] = None
    category: RewardCategory = "app_surprise"
    source: RewardSource = "default"
    created_by_partner_id: Optional[str] = None
    is_active: bool = True


class DateIdeaInput(BaseModel):
    title: str = ""
    description: Optional[str] = None
    source: RewardSource = "default"
    category: Optional[RewardCategory] = None
    created_by_partner_id: Optional[str] = None
    is_active: bool = True


class WheelSlice(BaseModel):
    index: int
    reward_id: str
    title: str
    description: Optional[str] = None
    category: RewardCategory
    source: RewardSource
    created_by_partner_id: Optional[str] = None
    weight: float
    deg: float
    start_deg: float
    end_deg: float


class JoyJarResponse(BaseModel):
    household_id: str
    items: list[RewardItem]
    active_wheel_slices: list[WheelSlice]
    category_counts: dict[str, int]
    empty_categories: list[str]
    can_spin: bool
    last_spin_result: Optional[SpinResult] = None
    note: str


class RewardUpdateRequest(BaseModel):
    items: list[DateIdeaInput] = Field(default_factory=list)


class SpinWheelRequest(BaseModel):
    household_id: Optional[str] = None
    week_number: Optional[int] = Field(default=None, ge=1)


class SpinWheelResponse(BaseModel):
    household_id: str
    week_number: int
    selected_reward: SpinResult
    wheel_slices: list[WheelSlice]
    category_counts: dict[str, int]
    empty_categories: list[str]
    note: str
