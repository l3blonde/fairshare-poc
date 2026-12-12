from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator

from app.schemas.chore import Chore, ChoreCompletion
from app.schemas.common import DomainEventEnvelope, PartnerSlot, RebalanceAction, SwapStatus, Vibe, new_id
from app.schemas.household import Household, Partner, Room
from app.schemas.reward import RewardItem


class WeeklyPlan(BaseModel):
    id: str = Field(default_factory=new_id)
    household_id: str
    week_number: int = 1
    fairness_mode: Literal[
        "week1_50_50_minutes",
        "week2_perceived_disutility",
        "week2_busy_week_wef1",
    ] = "week1_50_50_minutes"
    weight_a: float = 0.5
    weight_b: float = 0.5
    raw_minutes_a: int = 0
    raw_minutes_b: int = 0
    disutility_a: float = 0.0
    disutility_b: float = 0.0
    is_wef1_valid: bool = True
    is_pareto_optimal: bool = True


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
    vibe: Optional[Vibe] = None
    skipped: bool = False


class ChoreFeedbackPair(BaseModel):
    partner_a: Optional[PartnerChoreFeedback] = None
    partner_b: Optional[PartnerChoreFeedback] = None


class ChoreInput(BaseModel):
    id: str
    name: str
    minutes: int = Field(ge=1, le=240)
    weekly_occurrences: float = Field(default=1.0, gt=0.0, le=14.0)
    vibe_a: Vibe = "neutral"
    vibe_b: Vibe = "neutral"
    last_owner: Optional[PartnerSlot] = None
    room_name: str = "Whole Home"
    scheduled_days: list[str] = Field(default_factory=list)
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
    disutility_for_assignee: float
    rotated: bool
    scheduled_days: list[str]
    rationale: str


class EnvyAudit(BaseModel):
    a_own_disutility: float
    a_views_b_disutility: float
    a_envy_free_exact: bool
    b_own_disutility: float
    b_views_a_disutility: float
    b_envy_free_exact: bool
    is_wef1: bool
    is_pareto_optimal: bool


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
        "week2_perceived_disutility",
        "week2_busy_week_wef1",
    ]
    weights: dict[str, float]
    raw_minutes: dict[str, int]
    raw_minute_split_pct: dict[str, float]
    before_disutility: dict[str, float]
    after_disutility: dict[str, float]
    joint_disutility_before: float
    joint_disutility_after: float
    joint_disutility_drop_pct: float
    is_wef1: bool
    is_pareto_optimal: bool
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
