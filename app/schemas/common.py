from __future__ import annotations

from typing import Annotated, Any, Literal, Optional
from uuid import uuid4

from pydantic import BaseModel, BeforeValidator, Field

Vibe = Literal["enjoy", "like", "neutral", "rather_skip", "dislike"]
FrequencyValue = Literal["daily", "weekly", "biweekly", "monthly", "one_off"]
ChoreClassification = Literal["recurring", "one_off"]
SwapStatus = Literal["none", "pending"]
PartnerSlot = Literal["A", "B"]
RebalanceAction = Literal["apply_from_week_2", "rebalance_current_week", "keep_original"]
RewardCategory = Literal["partner_a_pick", "partner_b_pick", "app_surprise"]
RewardSource = Literal["default", "household", "custom"]
EventType = Literal[
    "HOUSEHOLD_ONBOARDED", "STARTER_PLAN_GENERATED", "CHORE_ADDED", "CHORE_UPDATED",
    "CHORE_COMPLETED", "SWAP_REQUESTED", "SWAP_CONFIRMED", "SWAP_DECLINED",
    "BUSY_WEEK_TOGGLED", "WEEK_REBALANCED", "REWARDS_UPDATED", "WHEEL_SPUN",
]

FREQUENCY_WEEKLY_OCCURRENCES: dict[str, float] = {
    "daily": 7.0,
    "weekly": 1.0,
    "biweekly": 0.5,
    "monthly": 0.25,
    "one_off": 1.0,
}


def new_id() -> str:
    return str(uuid4())


def normalize_frequency(value: str) -> FrequencyValue:
    raw = str(value).strip().lower().replace("-", "_").replace(" ", "_")
    if raw in ("oneoff", "one_off"):
        return "one_off"
    return raw if raw in ("daily", "weekly", "biweekly", "monthly") else "weekly"  # type: ignore[return-value]


def _coerce_frequency(value: Any) -> Any:
    return None if value is None else normalize_frequency(str(value))


Frequency = Annotated[FrequencyValue, BeforeValidator(_coerce_frequency)]


def normalize_vibe(value: Optional[str]) -> Vibe:
    raw = str(value or "").strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {"enjoy_it": "enjoy", "like_it": "like", "rather_skip_it": "rather_skip", "dislike_it": "dislike"}
    raw = aliases.get(raw, raw)
    return raw if raw in ("enjoy", "like", "neutral", "rather_skip", "dislike") else "neutral"  # type: ignore[return-value]


def frequency_to_weekly_occurrences(frequency: Frequency) -> float:
    return FREQUENCY_WEEKLY_OCCURRENCES.get(frequency, 1.0)


def calculate_weekly_workload(
    estimated_minutes: int, frequency: Frequency, weekly_occurrences: Optional[float] = None
) -> float:
    occ = weekly_occurrences if weekly_occurrences is not None else frequency_to_weekly_occurrences(frequency)
    return round(estimated_minutes * occ, 2)


class DomainEventEnvelope(BaseModel):
    id: str = Field(default_factory=new_id)
    household_id: str
    event_type: EventType
    source: str = "tap"
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: str = ""


class EventDispatchRequest(BaseModel):
    household_id: str
    event_type: EventType
    source: str = "tap"
    payload: dict[str, Any] = Field(default_factory=dict)
