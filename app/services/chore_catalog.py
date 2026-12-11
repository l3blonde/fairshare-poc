from __future__ import annotations

from typing import Optional

from app.schemas import (
    ChoreTemplateItem,
    Frequency,
    HetusBenchmark,
    TemplatesResponse,
    frequency_to_weekly_occurrences,
)

WEEKDAYS_ORDER = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]

DEFAULT_STARTER_ROOMS = ["Kitchen", "Bathroom", "Living Room", "Bedroom", "Laundry"]

# Official Eurostat HETUS Belgium 2010 (tus_00age, sex=T, age=TOTAL, updated 2024-03-22)
# https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/tus_00age?geo=BE&sex=T&age=TOTAL&time=2010
HETUS_BE_2010: dict[str, HetusBenchmark] = {
    "AC313": HetusBenchmark(label="Dish washing", participation_pct=50.2, avg_minutes_day=17, doer_minutes_day=33),
    "AC32A": HetusBenchmark(label="Household upkeep except cleaning dwelling", participation_pct=44.8, avg_minutes_day=25, doer_minutes_day=56),
    "AC321": HetusBenchmark(label="Cleaning dwelling", participation_pct=20.3, avg_minutes_day=12, doer_minutes_day=58),
    "AC331": HetusBenchmark(label="Laundry", participation_pct=12.7, avg_minutes_day=4, doer_minutes_day=35),
    "AC332": HetusBenchmark(label="Ironing", participation_pct=12.5, avg_minutes_day=8, doer_minutes_day=62),
    "AC34A": HetusBenchmark(label="Gardening; other pet care", participation_pct=9.8, avg_minutes_day=10, doer_minutes_day=106),
    "AC35": HetusBenchmark(label="Construction and repairs", participation_pct=8.8, avg_minutes_day=8, doer_minutes_day=94),
}

# Chores per room ordered from most popular (#1) to least popular.
# Format: (name, frequency, estimated_minutes, hetus_code)
# Durations are practical per-task starter priors refined per household via EMA.
ROOM_CHORES: dict[str, list[tuple[str, Frequency, int, str]]] = {
    "Kitchen": [
        ("Wash dishes", "daily", 10, "AC313"),
        ("Wipe worktops", "daily", 5, "AC313"),
        ("Clean kitchen sink", "weekly", 10, "AC321"),
        ("Mop kitchen floor", "weekly", 15, "AC321"),
        ("Clean hob", "weekly", 10, "AC321"),
        ("Wipe dining table", "daily", 5, "AC313"),
        ("Put away dishes", "daily", 5, "AC313"),
        ("Load dishwasher", "daily", 10, "AC313"),
        ("Clean microwave", "biweekly", 10, "AC321"),
        ("Clean fridge", "monthly", 20, "AC321"),
        ("Clear expired food", "one_off", 10, "AC32A"),
        ("Clean oven", "one_off", 30, "AC321"),
        ("Clean extractor hood", "one_off", 20, "AC321"),
        ("Organise cupboards", "one_off", 25, "AC32A"),
    ],
    "Bathroom": [
        ("Clean toilet", "weekly", 10, "AC321"),
        ("Clean shower", "weekly", 15, "AC321"),
        ("Clean sink taps", "weekly", 10, "AC321"),
        ("Clean mirrors", "weekly", 5, "AC321"),
        ("Replace towels", "weekly", 5, "AC331"),
        ("Mop bathroom floor", "weekly", 10, "AC321"),
        ("Wipe bathroom surfaces", "weekly", 5, "AC321"),
        ("Wash bathmats", "biweekly", 10, "AC331"),
        ("Wash shower curtain", "one_off", 15, "AC331"),
        ("Organise toiletries", "one_off", 15, "AC32A"),
    ],
    "Home Office": [
        ("Wipe desk", "weekly", 10, "AC321"),
        ("Sort paperwork", "weekly", 15, "AC32A"),
        ("Clean computer screen", "biweekly", 5, "AC321"),
        ("Vacuum office floor", "weekly", 10, "AC321"),
        ("Organise desk drawers", "one_off", 15, "AC32A"),
        ("Organise office shelves", "one_off", 20, "AC32A"),
    ],
    "Living Room": [
        ("Vacuum living room", "weekly", 15, "AC321"),
        ("Dust surfaces", "weekly", 10, "AC321"),
        ("Tidy sofa cushions", "weekly", 5, "AC321"),
        ("Wipe coffee table", "weekly", 5, "AC321"),
        ("Water indoor plants", "weekly", 10, "AC34A"),
        ("Mop living room", "biweekly", 15, "AC321"),
        ("Vacuum upholstery", "one_off", 20, "AC321"),
        ("Organise bookshelves", "one_off", 20, "AC32A"),
    ],
    "Bedroom": [
        ("Change bedsheets", "weekly", 15, "AC321"),
        ("Put away clothes", "weekly", 10, "AC332"),
        ("Make bed", "daily", 5, "AC321"),
        ("Vacuum bedroom", "weekly", 15, "AC321"),
        ("Dust bedroom", "weekly", 10, "AC321"),
        ("Wash bedding covers", "monthly", 20, "AC331"),
        ("Organise wardrobe", "one_off", 25, "AC32A"),
        ("Clean television", "one_off", 5, "AC321"),
    ],
    "Laundry": [
        ("Wash laundry", "weekly", 20, "AC331"),
        ("Hang out washing", "weekly", 15, "AC331"),
        ("Fold dry clothes", "weekly", 15, "AC332"),
        ("Iron clothes", "weekly", 20, "AC332"),
        ("Wash household linen", "biweekly", 20, "AC331"),
        ("Clean washing machine", "one_off", 20, "AC321"),
    ],
    "Garage": [
        ("Sweep garage floor", "biweekly", 15, "AC321"),
        ("Tidy tools", "monthly", 15, "AC32A"),
        ("Tidy garage", "monthly", 15, "AC32A"),
        ("Dust garage shelves", "monthly", 15, "AC321"),
        ("Vacuum car interior", "one_off", 20, "AC35"),
        ("Wash car exterior", "one_off", 25, "AC35"),
        ("Organise garage storage", "one_off", 30, "AC32A"),
    ],
    "Hallway": [
        ("Vacuum hallway", "weekly", 10, "AC321"),
        ("Tidy shoes", "weekly", 5, "AC32A"),
        ("Mop hallway floor", "weekly", 10, "AC321"),
        ("Shake doormat", "weekly", 5, "AC321"),
        ("Wipe front door", "one_off", 10, "AC321"),
        ("Organise coat rack", "one_off", 15, "AC32A"),
    ],
    "Basement": [
        ("Sweep basement floor", "biweekly", 15, "AC321"),
        ("Tidy basement shelves", "monthly", 15, "AC32A"),
        ("Clear basement cobwebs", "monthly", 10, "AC321"),
        ("Air out basement", "weekly", 5, "AC321"),
        ("Sort stored boxes", "one_off", 30, "AC32A"),
        ("Check damp corners", "one_off", 10, "AC321"),
    ],
    "Closet": [
        ("Tidy hanging clothes", "weekly", 10, "AC332"),
        ("Vacuum closet floor", "biweekly", 10, "AC321"),
        ("Refold shelf items", "biweekly", 10, "AC332"),
        ("Dust closet shelves", "monthly", 10, "AC321"),
        ("Sort seasonal clothes", "one_off", 25, "AC32A"),
        ("Declutter unused items", "one_off", 25, "AC32A"),
    ],
    "Gym": [
        ("Wipe gym equipment", "weekly", 10, "AC321"),
        ("Clean exercise mats", "weekly", 10, "AC321"),
        ("Mop gym floor", "weekly", 15, "AC321"),
        ("Tidy weights", "weekly", 5, "AC32A"),
        ("Clean gym mirrors", "one_off", 10, "AC321"),
        ("Wash gym towels", "one_off", 15, "AC331"),
    ],
    "Balcony": [
        ("Sweep balcony", "weekly", 10, "AC32A"),
        ("Water balcony plants", "weekly", 10, "AC34A"),
        ("Wipe balcony railing", "biweekly", 10, "AC32A"),
        ("Wipe outdoor chairs", "biweekly", 10, "AC32A"),
        ("Wash balcony floor", "one_off", 20, "AC32A"),
        ("Clean balcony glass", "one_off", 15, "AC321"),
    ],
    "Terrace": [
        ("Sweep terrace", "weekly", 15, "AC32A"),
        ("Water terrace plants", "weekly", 15, "AC34A"),
        ("Wipe terrace furniture", "biweekly", 15, "AC32A"),
        ("Clear fallen leaves", "biweekly", 15, "AC32A"),
        ("Clean barbecue", "one_off", 25, "AC32A"),
        ("Wash terrace tiles", "one_off", 30, "AC32A"),
    ],
    "Stairs": [
        ("Vacuum stairs", "weekly", 15, "AC321"),
        ("Wipe handrail", "weekly", 5, "AC321"),
        ("Mop stairs", "biweekly", 15, "AC321"),
        ("Dust spindles", "monthly", 10, "AC321"),
        ("Wipe stair risers", "one_off", 15, "AC321"),
        ("Clean landing lights", "one_off", 10, "AC321"),
    ],
    "Veranda": [
        ("Sweep veranda floor", "weekly", 10, "AC321"),
        ("Clean veranda glass", "biweekly", 20, "AC321"),
        ("Water veranda plants", "weekly", 10, "AC34A"),
        ("Wipe veranda furniture", "biweekly", 10, "AC321"),
        ("Mop veranda floor", "one_off", 15, "AC321"),
        ("Clean window tracks", "one_off", 15, "AC321"),
    ],
    "Attic": [
        ("Vacuum attic floor", "monthly", 15, "AC321"),
        ("Tidy storage boxes", "monthly", 15, "AC32A"),
        ("Clear attic cobwebs", "monthly", 10, "AC321"),
        ("Dust attic beams", "monthly", 10, "AC321"),
        ("Sort seasonal items", "one_off", 30, "AC32A"),
        ("Check roof windows", "one_off", 10, "AC321"),
    ],
    "Whole Home": [
        ("Vacuum floors", "weekly", 20, "AC321"),
        ("Mop floors", "weekly", 20, "AC321"),
        ("Tidy rooms", "weekly", 15, "AC32A"),
        ("Wipe door handles", "monthly", 10, "AC321"),
        ("Clean windows", "one_off", 30, "AC321"),
        ("Wipe skirting boards", "one_off", 20, "AC321"),
        ("Clean radiators", "one_off", 20, "AC321"),
        ("Dust light fittings", "one_off", 15, "AC321"),
        ("Wash curtains", "one_off", 30, "AC331"),
    ],
}

ROOM_CATEGORIES: list[str] = list(ROOM_CHORES.keys())

ROOM_ALIASES: dict[str, str] = {
    "kitchen": "Kitchen",
    "bathroom": "Bathroom",
    "home office": "Home Office",
    "home_office": "Home Office",
    "office": "Home Office",
    "study": "Home Office",
    "living room": "Living Room",
    "living_room": "Living Room",
    "livingroom": "Living Room",
    "lounge": "Living Room",
    "bedroom": "Bedroom",
    "laundry": "Laundry",
    "utility": "Laundry",
    "utility room": "Laundry",
    "garage": "Garage",
    "hallway": "Hallway",
    "entryway": "Hallway",
    "corridor": "Hallway",
    "basement": "Basement",
    "cellar": "Basement",
    "closet": "Closet",
    "wardrobe": "Closet",
    "walk-in closet": "Closet",
    "dressing room": "Closet",
    "gym": "Gym",
    "home gym": "Gym",
    "balcony": "Balcony",
    "terrace": "Terrace",
    "patio": "Terrace",
    "garden": "Terrace",
    "stairs": "Stairs",
    "staircase": "Stairs",
    "stairwell": "Stairs",
    "veranda": "Veranda",
    "conservatory": "Veranda",
    "sunroom": "Veranda",
    "attic": "Attic",
    "loft": "Attic",
    "whole home": "Whole Home",
    "whole_home": "Whole Home",
    "whole whole": "Whole Home",
    "general": "Whole Home",
    "household": "Whole Home",
}

_ROOM_SLUGS = {"Home Office": "office", "Living Room": "living"}
_LEGACY_TEMPLATE_ID_ALIASES: dict[str, str] = {
    **{f"general-{i:02d}": f"whole-home-{i:02d}" for i in range(1, 10)},
    "garden-01": "terrace-02",
    "garden-02": "terrace-01",
}


_WEEKLY_DAYS = ["Saturday", "Sunday", "Wednesday", "Friday"]


def _default_days_for(frequency: Frequency, rank: int) -> list[str]:
    if frequency == "daily":
        return list(WEEKDAYS_ORDER)
    if frequency == "weekly":
        return [_WEEKLY_DAYS[(rank - 1) % len(_WEEKLY_DAYS)]]
    if frequency == "biweekly":
        return ["Saturday"]
    return ["Sunday"]


def _build_catalogue() -> list[ChoreTemplateItem]:
    items: list[ChoreTemplateItem] = []
    for room, chores in ROOM_CHORES.items():
        slug = _ROOM_SLUGS.get(room, room.lower().replace(" ", "-"))
        for idx, (name, freq, minutes, hetus_code) in enumerate(chores, start=1):
            items.append(
                ChoreTemplateItem(
                    id=f"{slug}-{idx:02d}",
                    name=name,
                    room_name=room,
                    popularity_rank=idx,
                    classification="one_off" if freq == "one_off" else "recurring",
                    frequency=freq,
                    weekly_occurrences=frequency_to_weekly_occurrences(freq),
                    estimated_minutes=minutes,
                    default_days=_default_days_for(freq, idx),
                    is_essential=idx <= 2,
                    hetus_code=hetus_code,
                )
            )
    return items


CHORE_CATALOGUE: list[ChoreTemplateItem] = _build_catalogue()
_CATALOGUE_BY_ID: dict[str, ChoreTemplateItem] = {item.id: item for item in CHORE_CATALOGUE}

# Two highest-participation household chores in Eurostat HETUS BE 2010 (AC313 & AC321).
HETUS_FALLBACK_IDS: tuple[str, str] = ("kitchen-01", "whole-home-01")


def normalize_room_name(name: str) -> Optional[str]:
    cleaned = " ".join(name.strip().split())
    if not cleaned:
        return None
    return ROOM_ALIASES.get(cleaned.lower(), cleaned)


def get_template_by_id(template_id: str) -> Optional[ChoreTemplateItem]:
    """Return a cloned ChoreTemplateItem by its catalogue ID (supporting legacy IDs)."""
    resolved_id = _LEGACY_TEMPLATE_ID_ALIASES.get(template_id, template_id)
    item = _CATALOGUE_BY_ID.get(resolved_id)
    return item.model_copy(deep=True) if item is not None else None


def get_hetus_fallback_chores() -> list[ChoreTemplateItem]:
    """Return 2 HETUS-backed common chores when no rooms or chores are selected."""
    return [_CATALOGUE_BY_ID[tid].model_copy(deep=True) for tid in HETUS_FALLBACK_IDS]


def select_top_chores_for_rooms(
    selected_rooms: list[str],
    per_room: int = 2,
    include_one_off: bool = False,
    ranking_overrides: Optional[dict[str, int]] = None,
) -> list[ChoreTemplateItem]:
    """Select the top `per_room` highest-ranked chores for each selected room."""
    if not selected_rooms or per_room <= 0:
        return []

    overrides = ranking_overrides or {}
    rank_key = lambda item: (overrides.get(item.id, item.popularity_rank), item.id)
    seen_rooms: set[str] = set()
    chosen: list[ChoreTemplateItem] = []

    for raw_room in selected_rooms:
        room = normalize_room_name(raw_room)
        if not room or room.lower() in seen_rooms:
            continue
        seen_rooms.add(room.lower())

        room_items = [item for item in CHORE_CATALOGUE if item.room_name.lower() == room.lower()]
        if include_one_off:
            candidates = sorted(room_items, key=rank_key)
        else:
            candidates = sorted((i for i in room_items if i.classification == "recurring"), key=rank_key)
            if len(candidates) < per_room:
                candidates.extend(
                    sorted((i for i in room_items if i.classification != "recurring"), key=rank_key)
                )

        chosen.extend(item.model_copy(deep=True) for item in candidates[:per_room])

    return chosen


def get_templates_catalog(
    selected_rooms: Optional[list[str]] = None,
    per_room: int = 2,
    include_one_off: bool = True,
    ranking_overrides: Optional[dict[str, int]] = None,
) -> TemplatesResponse:
    """Build the room-based chore catalogue response with per-room top recommendations."""
    overrides = ranking_overrides or {}
    rank_key = lambda item: (overrides.get(item.id, item.popularity_rank), item.id)

    catalogue = [
        item.model_copy(deep=True)
        for item in CHORE_CATALOGUE
        if include_one_off or item.classification == "recurring"
    ]
    by_room: dict[str, list[ChoreTemplateItem]] = {room: [] for room in ROOM_CATEGORIES}
    for item in catalogue:
        by_room.setdefault(item.room_name, []).append(item)
    for items in by_room.values():
        items.sort(key=rank_key)

    target_rooms = DEFAULT_STARTER_ROOMS if selected_rooms is None else selected_rooms
    if len(target_rooms) == 0:
        recommended = get_hetus_fallback_chores()
    else:
        recommended = select_top_chores_for_rooms(
            target_rooms, per_room=per_room, include_one_off=False, ranking_overrides=overrides
        ) or get_hetus_fallback_chores()

    rec_ids = {item.id for item in recommended}
    optional = [item.model_copy(deep=True) for item in catalogue if item.id not in rec_ids]

    return TemplatesResponse(
        rooms=list(ROOM_CATEGORIES),
        starter_chores=recommended,
        optional_room_chores=optional,
        recommended_for_rooms=recommended,
        hetus_fallback_chores=get_hetus_fallback_chores(),
        hetus_benchmarks={k: v.model_copy(deep=True) for k, v in HETUS_BE_2010.items()},
        catalogue=catalogue,
        by_room=by_room,
    )
