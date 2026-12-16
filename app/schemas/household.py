from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field, computed_field, model_validator

from app.schemas.common import Frequency, PartnerSlot, new_id
from app.schemas.reward import DateIdeaInput, RewardItem, SpinResult


class Household(BaseModel):
    id: str = Field(default_factory=new_id)
    name: str = "Homeance"
    current_week: int = 1
    last_spin_result: Optional[SpinResult] = None


class Partner(BaseModel):
    id: str = Field(default_factory=new_id)
    household_id: str
    slot: PartnerSlot
    name: str
    weekly_available_minutes: int = 175
    active_weekdays: list[str] = Field(default_factory=list)

    @computed_field
    @property
    def daily_available_minutes(self) -> int:
        return max(5, min(240, round(self.weekly_available_minutes / 7)))

    @model_validator(mode="before")
    @classmethod
    def _sync_availability(cls, data: Any) -> Any:
        if isinstance(data, dict):
            data = dict(data)
            weekly = data.get("weekly_available_minutes")
            daily = data.pop("daily_available_minutes", None)
            if daily is not None and weekly is None:
                data["weekly_available_minutes"] = daily * 7
        return data


class Room(BaseModel):
    id: str = Field(default_factory=new_id)
    household_id: str
    name: str


class PartnerSetupInput(BaseModel):
    name: str
    weekly_available_minutes: Optional[int] = Field(default=None, ge=15, le=1680)
    daily_available_minutes: Optional[int] = Field(default=None, ge=5, le=240)
    available_weekdays: list[str] = Field(default_factory=list)


class StarterChoreInput(BaseModel):
    template_id: Optional[str] = None
    name: Optional[str] = None
    room_name: Optional[str] = None
    frequency: Optional[Frequency] = None
    weekly_occurrences: Optional[float] = Field(default=None, gt=0.0, le=14.0)
    estimated_minutes: Optional[int] = Field(default=None, ge=5, le=240)
    scheduled_days: Optional[list[str]] = None


class HouseholdSetupRequest(BaseModel):
    household_name: str = "Homeance"
    partners: list[PartnerSetupInput] = Field(
        default_factory=lambda: [PartnerSetupInput(name="Noor"), PartnerSetupInput(name="Milan")]
    )
    rooms: list[str] = Field(
        default_factory=lambda: ["Kitchen", "Bathroom", "Living Room", "Bedroom", "Laundry"]
    )
    selected_chores: Optional[list[StarterChoreInput]] = None
    chores_per_room: int = Field(default=2, ge=1, le=10)
    date_ideas: Optional[list[DateIdeaInput]] = None
    partner_a_name: Optional[str] = None
    partner_b_name: Optional[str] = None
    partner_a_daily_minutes: Optional[int] = Field(default=None, ge=5, le=240)
    partner_b_daily_minutes: Optional[int] = Field(default=None, ge=5, le=240)

    @model_validator(mode="after")
    def _normalize_partners(self) -> "HouseholdSetupRequest":
        if self.partner_a_name or self.partner_b_name:
            self.partners = [
                PartnerSetupInput(name=self.partner_a_name or "Noor", daily_available_minutes=self.partner_a_daily_minutes),
                PartnerSetupInput(name=self.partner_b_name or "Milan", daily_available_minutes=self.partner_b_daily_minutes),
            ]
        if not self.partners:
            self.partners = [PartnerSetupInput(name="Noor"), PartnerSetupInput(name="Milan")]
        elif len(self.partners) == 1:
            self.partners.append(PartnerSetupInput(name="Milan"))
        return self


class HouseholdCreateResponse(BaseModel):
    household: Household
    partners: list[Partner]
    rooms: list[Room]
    reward_items: list[RewardItem]


class PartnerAvailabilityUpdate(BaseModel):
    weekly_available_minutes: Optional[int] = Field(default=None, ge=15, le=1680)
    daily_available_minutes: Optional[int] = Field(default=None, ge=5, le=240)
    available_weekdays: Optional[list[str]] = None
    source: str = "tap"
