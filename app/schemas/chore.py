from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, computed_field

from app.schemas.common import (
    ChoreClassification,
    Frequency,
    PartnerSlot,
    Preference,
    SwapStatus,
    new_id,
)


class Chore(BaseModel):
    id: str = Field(default_factory=new_id)
    household_id: str
    room_id: str
    room_name: str = "Kitchen"
    assigned_partner_id: Optional[str] = None
    assigned_slot: Optional[PartnerSlot] = None
    name: str
    frequency: Frequency = "weekly"
    weekly_occurrences: float = 1.0
    scheduled_days: list[str] = Field(default_factory=list)
    estimated_minutes: int = 15
    rotatable: bool = True
    preference_partner_a: Preference = "its_fine"
    preference_partner_b: Preference = "its_fine"
    last_owner: Optional[PartnerSlot] = None
    swap_target_chore_id: Optional[str] = None
    rationale: str = ""

    @computed_field
    @property
    def swap_status(self) -> SwapStatus:
        return "pending" if self.swap_target_chore_id else "none"


class ChoreCompletion(BaseModel):
    id: str = Field(default_factory=new_id)
    household_id: str
    chore_id: str
    completed_by_partner_id: str
    partner_slot: PartnerSlot
    week_number: int = 1
    completed_day: str = "Monday"
    actual_minutes: Optional[int] = None
    preference_rating: Optional[Preference] = None
    skipped: bool = False
    created_at: str = ""


class ChoreCreateRequest(BaseModel):
    household_id: str
    room_name: str = "Kitchen"
    name: str
    frequency: Frequency = "weekly"
    weekly_occurrences: float = Field(default=1.0, gt=0.0, le=14.0)
    scheduled_days: list[str] = Field(default_factory=lambda: ["Wednesday"])
    estimated_minutes: int = Field(default=15, ge=5, le=240)
    assigned_slot: PartnerSlot = "A"
    preference_partner_a: Preference = "its_fine"
    preference_partner_b: Preference = "its_fine"
    rotatable: bool = True
    source: str = "tap"


class ChoreUpdateRequest(BaseModel):
    name: Optional[str] = None
    frequency: Optional[Frequency] = None
    weekly_occurrences: Optional[float] = Field(default=None, gt=0.0, le=14.0)
    scheduled_days: Optional[list[str]] = None
    estimated_minutes: Optional[int] = Field(default=None, ge=5, le=240)
    assigned_slot: Optional[PartnerSlot] = None
    preference_partner_a: Optional[Preference] = None
    preference_partner_b: Optional[Preference] = None
    rotatable: Optional[bool] = None
    source: str = "tap"


class ChoreCompleteRequest(BaseModel):
    partner_slot: PartnerSlot
    actual_minutes: Optional[int] = Field(
        default=None,
        ge=1,
        le=300,
        description="Actual minutes spent (1-300); blended via EMA 0.7*old + 0.3*actual unless skipped",
    )
    preference_rating: Optional[Preference] = Field(
        default=None,
        description="How heavy this chore feels: love_it (0.7x), happy_to_do_it (0.85x), its_fine (1.0x), rather_skip_it (1.15x), too_tough (1.3x)",
    )
    completed_day: Optional[str] = "Wednesday"
    skipped: bool = False
    source: str = "tap"


class ChoreCompleteResponse(BaseModel):
    completion: ChoreCompletion
    chore: Chore
    old_estimated_minutes: int
    new_estimated_minutes: int
    first_time_feedback_recorded: bool


class SwapInitiateRequest(BaseModel):
    household_id: str
    source_chore_id: str
    target_chore_id: str
    requested_by: PartnerSlot = "A"
    source: str = "tap"


class SwapRespondRequest(BaseModel):
    household_id: str
    source_chore_id: str
    action: Literal["confirm", "decline"]
    responded_by: PartnerSlot = "B"
    source: str = "tap"


class SwapActionResponse(BaseModel):
    status: Literal["pending", "confirmed", "declined"]
    source_chore: Chore
    target_chore: Chore
    message: str


class HetusBenchmark(BaseModel):
    label: str
    participation_pct: float
    avg_minutes_day: int
    doer_minutes_day: int


class ChoreTemplateItem(BaseModel):
    id: str
    name: str
    room_name: str
    popularity_rank: int = Field(default=1, ge=1)
    classification: ChoreClassification = "recurring"
    frequency: Frequency
    weekly_occurrences: float
    estimated_minutes: int
    default_days: list[str]
    is_essential: bool = False
    hetus_code: str


class TemplatesResponse(BaseModel):
    rooms: list[str]
    starter_chores: list[ChoreTemplateItem]
    optional_room_chores: list[ChoreTemplateItem]
    recommended_for_rooms: list[ChoreTemplateItem]
    hetus_fallback_chores: list[ChoreTemplateItem]
    hetus_benchmarks: dict[str, HetusBenchmark] = Field(default_factory=dict)
    catalogue: list[ChoreTemplateItem]
    by_room: dict[str, list[ChoreTemplateItem]]
