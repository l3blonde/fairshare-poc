from __future__ import annotations

import random
from datetime import datetime, timezone
from typing import Optional

from app.schemas import (
    DateIdeaInput,
    JoyJarResponse,
    Partner,
    RewardCategory,
    RewardItem,
    SpinResult,
    SpinWheelResponse,
    WheelSlice,
)

DEFAULT_REWARDS: dict[RewardCategory, list[tuple[str, str]]] = {
    "partner_a_pick": [
        ("Go for a picnic", "Grab pastries and stroll to the nearest park."),
        ("Coffee & bakery walk", "Morning espresso and croissants nearby."),
    ],
    "partner_b_pick": [
        ("Board game night", "Two-player game night with hot drinks."),
        ("Sunset walk", "Golden-hour walk with zero screens."),
    ],
    "app_surprise": [
        ("Movie night", "Turn off phones, dim the lights, and pick a film together."),
        ("Cook dinner together", "Pick a new recipe and cook side by side."),
    ],
}

WHEEL_CATEGORIES: tuple[RewardCategory, ...] = ("partner_a_pick", "partner_b_pick", "app_surprise")


def build_initial_joy_jar_items(
    household_id: str,
    partner_a: Partner,
    partner_b: Partner,
    date_ideas: Optional[list[DateIdeaInput]] = None,
) -> list[RewardItem]:
    """Seed the household Joy Jar with default or user-provided reward options."""
    if not date_ideas:
        owners = {"partner_a_pick": partner_a.id, "partner_b_pick": partner_b.id, "app_surprise": None}
        return [
            RewardItem(
                household_id=household_id,
                title=title,
                description=desc,
                category=cat,
                source="default",
                created_by_partner_id=owners[cat],
                is_active=True,
            )
            for cat, pairs in DEFAULT_REWARDS.items()
            for title, desc in pairs
        ]

    resolved: list[RewardItem] = []
    for idea in date_ideas:
        clean_title = idea.title.strip()
        cat = idea.category
        if cat is None:
            if idea.created_by_partner_id == partner_a.id or (
                idea.created_by_partner_id and "001" in idea.created_by_partner_id
            ):
                cat = "partner_a_pick"
            elif idea.created_by_partner_id is not None:
                cat = "partner_b_pick"
            else:
                cat = "app_surprise"

        if idea.created_by_partner_id in (partner_a.id, partner_b.id):
            creator_id = idea.created_by_partner_id
        elif cat == "partner_a_pick":
            creator_id = partner_a.id
        elif cat == "partner_b_pick":
            creator_id = partner_b.id
        else:
            creator_id = None

        resolved.append(
            RewardItem(
                household_id=household_id,
                title=clean_title or "(Custom reward slot)",
                description=idea.description,
                category=cat,
                source=idea.source,
                created_by_partner_id=creator_id,
                is_active=bool(idea.is_active and clean_title),
            )
        )
    return resolved


def _select_active_wheel_items(
    items: list[RewardItem],
) -> tuple[list[RewardItem], dict[str, int], list[str]]:
    active_by_cat: dict[RewardCategory, list[RewardItem]] = {cat: [] for cat in WHEEL_CATEGORIES}
    for item in items:
        if item.is_active and item.title.strip():
            active_by_cat[item.category].append(item)

    counts = {cat: len(active_by_cat[cat]) for cat in WHEEL_CATEGORIES}
    empty_categories = [cat for cat in WHEEL_CATEGORIES if counts[cat] == 0]

    selected = [item for cat in WHEEL_CATEGORIES for item in active_by_cat[cat][:2]]
    if len(selected) < 6:
        seen = {item.id for item in selected}
        for cat in WHEEL_CATEGORIES:
            for item in active_by_cat[cat][2:]:
                if len(selected) >= 6:
                    break
                if item.id not in seen:
                    selected.append(item)
                    seen.add(item.id)

    return selected, counts, empty_categories


def _build_equal_slices(selected: list[RewardItem]) -> list[WheelSlice]:
    n = len(selected)
    if n == 0:
        return []
    weight = round(1.0 / n, 4)
    deg = round(360.0 / n, 1)
    slices: list[WheelSlice] = []
    cursor = 0.0
    for idx, item in enumerate(selected):
        start_deg = round(cursor, 1)
        end_deg = 360.0 if idx == n - 1 else round(cursor + deg, 1)
        cursor = end_deg
        slices.append(
            WheelSlice(
                index=idx,
                reward_id=item.id,
                title=item.title,
                description=item.description,
                category=item.category,
                source=item.source,
                created_by_partner_id=item.created_by_partner_id,
                weight=weight,
                deg=deg,
                start_deg=start_deg,
                end_deg=end_deg,
            )
        )
    return slices


def build_joy_jar_view(
    household_id: str,
    items: list[RewardItem],
    last_spin: Optional[SpinResult] = None,
) -> JoyJarResponse:
    selected, counts, empty_categories = _select_active_wheel_items(items)
    slices = _build_equal_slices(selected)
    can_spin = len(slices) > 0
    note = (
        "Add at least one active reward to the Joy Jar to spin."
        if not can_spin
        else (
            f"{len(slices)} active wheel slices ready (uniform random). "
            f"Empty categories: {', '.join(empty_categories)}."
            if empty_categories
            else f"{len(slices)}-slice Joy Jar wheel ready (2 Partner A, 2 Partner B, 2 App Surprises — uniform random selection)."
        )
    )
    return JoyJarResponse(
        household_id=household_id,
        items=items,
        active_wheel_slices=slices,
        category_counts=counts,
        empty_categories=empty_categories,
        can_spin=can_spin,
        last_spin_result=last_spin,
        note=note,
    )


def spin_joy_jar_wheel(
    household_id: str,
    items: list[RewardItem],
    week_number: int = 1,
) -> SpinWheelResponse:
    """Randomly select one active reward from the Joy Jar (independent of chore effort)."""
    selected, counts, empty_categories = _select_active_wheel_items(items)
    if not selected:
        raise ValueError("Cannot spin: Joy Jar has no active reward items.")

    slices = _build_equal_slices(selected)
    winner = random.choice(selected)
    spin_result = SpinResult(
        household_id=household_id,
        week_number=week_number,
        selected_reward_id=winner.id,
        title=winner.title,
        description=winner.description,
        category=winner.category,
        source=winner.source,
        created_by_partner_id=winner.created_by_partner_id,
        slice_count=len(slices),
        spun_at=datetime.now(timezone.utc).isoformat(),
    )
    return SpinWheelResponse(
        household_id=household_id,
        week_number=week_number,
        selected_reward=spin_result,
        wheel_slices=slices,
        category_counts=counts,
        empty_categories=empty_categories,
        note=f"Randomly selected '{spin_result.title}' ({spin_result.category}) from {len(slices)} active Joy Jar slices.",
    )
