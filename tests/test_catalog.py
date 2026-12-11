from __future__ import annotations

from fastapi.testclient import TestClient

from app.services import chore_catalog
from app.services.chore_catalog import (
    CHORE_CATALOGUE,
    HETUS_BE_2010,
    ROOM_CATEGORIES,
    normalize_room_name,
    select_top_chores_for_rooms,
)


def test_uk_english_seventeen_room_catalogue_and_ranking(client: TestClient) -> None:
    expected_rooms = [
        "Kitchen",
        "Bathroom",
        "Home Office",
        "Living Room",
        "Bedroom",
        "Laundry",
        "Garage",
        "Hallway",
        "Basement",
        "Closet",
        "Gym",
        "Balcony",
        "Terrace",
        "Stairs",
        "Veranda",
        "Attic",
        "Whole Home",
    ]
    assert len(ROOM_CATEGORIES) == 17
    assert ROOM_CATEGORIES == expected_rooms
    assert {item.room_name for item in CHORE_CATALOGUE} == set(expected_rooms)

    assert normalize_room_name("General") == "Whole Home"
    assert normalize_room_name("Whole Whole") == "Whole Home"
    assert normalize_room_name("Hallway") == "Hallway"
    assert normalize_room_name("Garden") == "Terrace"

    assert not hasattr(chore_catalog, "build_initial_joy_jar_items")
    assert all(item.hetus_code in HETUS_BE_2010 for item in CHORE_CATALOGUE)
    assert all("bins" not in item.name.lower() for item in CHORE_CATALOGUE)

    forbidden_us_terms = ("organize", "countertop", "stovetop", "baseboard", "cabinet")
    for item in CHORE_CATALOGUE:
        words = item.name.split()
        assert 1 <= len(words) <= 3, f"Chore name exceeds 3 words: {item.name}"
        lower_name = item.name.lower()
        for us_term in forbidden_us_terms:
            assert us_term not in lower_name, f"US term '{us_term}' found in '{item.name}'"

    for room in expected_rooms:
        room_items = [item for item in CHORE_CATALOGUE if item.room_name == room]
        ranks = sorted(item.popularity_rank for item in room_items)
        assert ranks == list(range(1, len(room_items) + 1))
        assert sum(1 for item in room_items if item.classification == "recurring") >= 4

    assert {item.classification for item in CHORE_CATALOGUE} == {"recurring", "one_off"}

    picked = select_top_chores_for_rooms(["Kitchen", "Bathroom", "Office"], per_room=2)
    assert len(picked) == 6
    assert [p.room_name for p in picked] == ["Kitchen", "Kitchen", "Bathroom", "Bathroom", "Home Office", "Home Office"]
    assert picked[0].name == "Wash dishes"
    assert picked[2].name == "Clean toilet"
    assert picked[4].name == "Wipe desk"

    overridden = select_top_chores_for_rooms(["Kitchen"], per_room=2, ranking_overrides={"kitchen-05": 0})
    assert overridden[0].id == "kitchen-05"

    bed_2 = client.get("/api/chores/templates?rooms=Bedroom&per_room=2").json()
    assert [c["name"] for c in bed_2["recommended_for_rooms"]] == ["Change bedsheets", "Put away clothes"]
    bed_4 = client.get("/api/chores/templates?rooms=Bedroom&per_room=4").json()
    assert [c["name"] for c in bed_4["recommended_for_rooms"]] == [
        "Change bedsheets",
        "Put away clothes",
        "Make bed",
        "Vacuum bedroom",
    ]

    tpl_resp = client.get("/api/chores/templates?rooms=Kitchen&rooms=Terrace&per_room=2")
    assert tpl_resp.status_code == 200
    tpl_json = tpl_resp.json()
    assert len(tpl_json["recommended_for_rooms"]) == 4
    assert {c["room_name"] for c in tpl_json["recommended_for_rooms"]} == {"Kitchen", "Terrace"}
    assert [c["id"] for c in tpl_json["hetus_fallback_chores"]] == ["kitchen-01", "whole-home-01"]
    assert "evidence_score" not in tpl_json["catalogue"][0]
    assert "hetus_provenance" not in tpl_json["catalogue"][0]
    assert len(tpl_json["hetus_benchmarks"]) == 7
    assert tpl_json["hetus_benchmarks"]["AC313"]["participation_pct"] == 50.2
