from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, computed_field, model_validator

from app.schemas.chore import Chore, ChoreCompletion
from app.schemas.common import DomainEventEnvelope, PartnerSlot, Preference, RebalanceAction, SwapStatus, new_id
from app.schemas.household import Household, Partner, Room
from app.schemas.reward import RewardItem


class WeeklyPlan(BaseModel):
    id: str = Field(default_factory=new_id)
    household_id: str
    week_number: int = 1
    fairness_mode: Literal[
        "week1_50_50_minutes",
        "week2_perceived_burden",
        "week2_busy_week_wef1",
    ] = "week1_50_50_minutes"
    weight_a: float = 0.5
    raw_minutes_a: int = 0
    raw_minutes_b: int = 0
    burden_a: float = 0.0
    burden_b: float = 0.0
    is_wef1_valid: bool = True

    @computed_field
    @property
    def weight_b(self) -> float:
        return round(1.0 - self.weight_a, 3)


class DayScheduleItem(BaseModel):
    day: str
    chore_id: str
    chore_name: str
    room_name: str
    assigned_slot: PartnerSlot
    assigned_name: str
    estimated_minutes: int
    swap_status: SwapStatus = "none"
    rationale: str = ""


class StarterPlanResponse(BaseModel):
    household: Household
    partners: list[Partner]
    rooms: list[Room]
    chores: list[Chore]
    weekly_plan: WeeklyPlan
    timeline_by_day: dict[str, list[DayScheduleItem]]
    reward_items: list[RewardItem]
    hetus_fallback_used: bool = False
    fairness_note: str


class PartnerChoreFeedback(BaseModel):
    actual_minutes: Optional[int] = Field(default=None, ge=1, le=300)
    preference: Optional[Preference] = None
    skipped: bool = False


class ChoreFeedbackPair(BaseModel):
    partner_a: Optional[PartnerChoreFeedback] = None
    partner_b: Optional[PartnerChoreFeedback] = None


class ChoreInput(BaseModel):
    id: str
    name: str
    minutes: int = Field(ge=1, le=240)
    weekly_occurrences: float = Field(default=1.0, gt=0.0, le=14.0)
    preference_a: Preference = "its_fine"
    preference_b: Preference = "its_fine"
    last_owner: Optional[PartnerSlot] = None
    room_name: str = "Whole Home"
    scheduled_days: list[str] = Field(default_factory=list)
    rotatable: bool = True
    feedback: Optional[ChoreFeedbackPair] = None


class PartnerInput(BaseModel):
    name: str = "Partner"
    weekly_available_minutes: Optional[int] = Field(default=None, ge=15, le=1680)
    daily_available_minutes: int = Field(default=25, ge=5, le=240)
    active_weekdays: list[str] = Field(default_factory=list)
    available_weekdays: Optional[list[str]] = None

    @model_validator(mode="after")
    def _sync_partner_input(self) -> "PartnerInput":
        if self.available_weekdays is not None and not self.active_weekdays:
            self.active_weekdays = list(self.available_weekdays)
        if (
            self.weekly_available_minutes is not None
            and "daily_available_minutes" not in self.model_fields_set
        ):
            self.daily_available_minutes = max(
                5, min(240, round(self.weekly_available_minutes / 7))
            )
        return self


class ChoreAssignmentOut(BaseModel):
    chore_id: str
    name: str
    room_name: str
    assigned_to: PartnerSlot
    assigned_name: str
    weekly_minutes: float
    perceived_burden: float
    rotated: bool
    scheduled_days: list[str]
    rationale: str


class EnvyAudit(BaseModel):
    a_own_burden: float
    a_views_b_burden: float
    a_envy_free_exact: bool
    b_own_burden: float
    b_views_a_burden: float
    b_envy_free_exact: bool
    is_wef1: bool


class RebalanceRequest(BaseModel):
    household_id: Optional[str] = None
    target_week: int = Field(default=2, ge=1)
    action: RebalanceAction = "apply_from_week_2"
    chores: Optional[list[ChoreInput]] = None
    partner_a: Optional[PartnerInput] = None
    partner_b: Optional[PartnerInput] = None
    persist: bool = True


class RebalanceResponse(BaseModel):
    household_id: Optional[str] = None
    week_number: int
    action_applied: RebalanceAction = "apply_from_week_2"
    fairness_mode: Literal[
        "week1_50_50_minutes",
        "week2_perceived_burden",
        "week2_busy_week_wef1",
    ]
    weights: dict[str, float]
    raw_minutes: dict[str, int]
    raw_minute_split_pct: dict[str, float]
    before_burden: dict[str, float]
    after_burden: dict[str, float]
    joint_burden_before: float
    joint_burden_after: float
    joint_burden_drop_pct: float
    is_wef1: bool
    solver_type: Literal["kajibuntan_adjusted_winner"] = "kajibuntan_adjusted_winner"
    mathematical_guarantees: list[str] = Field(default_factory=list)
    heuristic_components: list[str] = Field(default_factory=list)
    envy_audit: EnvyAudit
    assigned_A: list[str]
    assigned_B: list[str]
    rotated_chores: list[str]
    assignments: list[ChoreAssignmentOut]
    timeline_by_day: dict[str, list[DayScheduleItem]] = Field(default_factory=dict)
    summary: str


class HouseholdSnapshot(BaseModel):
    household: Household
    partners: list[Partner]
    rooms: list[Room]
    chores: list[Chore]
    completions: list[ChoreCompletion]
    weekly_plans: list[WeeklyPlan]
    reward_items: list[RewardItem]
    recent_events: list[DomainEventEnvelope] = Field(default_factory=list)
