from __future__ import annotations

from fastapi.testclient import TestClient

from app.services.fairshare_solver import PREFERENCE_MULTIPLIER


def test_week1_starter_plan_rooms_custom_workload_and_hetus_fallback(client: TestClient) -> None:
    resp = client.post(
        "/api/fairshare/starter-plan",
        json={
            "household_name": "Homeance",
            "partners": [{"name": "Noor"}, {"name": "Milan"}],
            "rooms": ["Kitchen", "Bathroom", "Living Room", "Bedroom", "Laundry"],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["household"]["name"] == "Homeance"
    assert data["hetus_fallback_used"] is False
    assert len(data["chores"]) == 10
    assert data["weekly_plan"]["weight_a"] == 0.5
    assert data["weekly_plan"]["weight_b"] == 0.5
    assert data["weekly_plan"]["is_wef1_valid"] is True

    empty_resp = client.post(
        "/api/fairshare/starter-plan",
        json={"household_name": "Homeance", "rooms": []},
    )
    assert empty_resp.status_code == 200
    fb = empty_resp.json()
    assert fb["hetus_fallback_used"] is True
    assert len(fb["chores"]) == 2
    assert {c["name"] for c in fb["chores"]} == {"Wash dishes", "Vacuum floors"}

    custom_resp = client.post(
        "/api/fairshare/starter-plan",
        json={
            "rooms": ["Kitchen", "Terrace"],
            "selected_chores": [
                {"template_id": "kitchen-05", "frequency": "biweekly", "estimated_minutes": 30},
                {"template_id": "terrace-01", "frequency": "weekly", "estimated_minutes": 15},
            ],
        },
    )
    assert custom_resp.status_code == 200
    cdata = custom_resp.json()
    hob = next(c for c in cdata["chores"] if c["name"] == "Clean hob")
    assert hob["frequency"] == "biweekly"
    assert hob["weekly_occurrences"] == 0.5
    assert hob["estimated_minutes"] == 30
    assert cdata["weekly_plan"]["raw_minutes_a"] == 15
    assert cdata["weekly_plan"]["raw_minutes_b"] == 15

    bed4_resp = client.post(
        "/api/fairshare/starter-plan",
        json={"rooms": ["Bedroom"], "chores_per_room": 4},
    )
    assert bed4_resp.status_code == 200
    assert {c["name"] for c in bed4_resp.json()["chores"]} == {
        "Change bedsheets",
        "Put away clothes",
        "Make bed",
        "Vacuum bedroom",
    }


def test_week2_rebalance_actions_and_wef1_math(client: TestClient) -> None:
    assert PREFERENCE_MULTIPLIER == {
        "love_it": 0.7,
        "happy_to_do_it": 0.85,
        "its_fine": 1.0,
        "rather_skip_it": 1.15,
        "too_tough": 1.3,
    }

    chores_payload = [
        {
            "id": "c1",
            "name": "Wash dishes",
            "minutes": 10,
            "weekly_occurrences": 7.0,
            "last_owner": "A",
            "scheduled_days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
            "feedback": {
                "partner_a": {"actual_minutes": 10, "preference": "too_tough"},
                "partner_b": {"actual_minutes": 10, "preference": "love_it"},
            },
        },
        {
            "id": "c2",
            "name": "Clean shower",
            "minutes": 15,
            "weekly_occurrences": 1.0,
            "last_owner": "B",
            "scheduled_days": ["Wednesday"],
            "feedback": {
                "partner_a": {"preference": "too_tough"},
                "partner_b": {"actual_minutes": 32, "preference": "too_tough"},
            },
        },
        {
            "id": "c3",
            "name": "Vacuum living room",
            "minutes": 20,
            "weekly_occurrences": 1.0,
            "last_owner": "A",
            "scheduled_days": ["Wednesday"],
            "feedback": {"partner_a": {"skipped": True, "actual_minutes": 99, "preference": "too_tough"}},
        },
        {
            "id": "c4",
            "name": "Wash laundry",
            "minutes": 20,
            "weekly_occurrences": 1.0,
            "last_owner": "B",
            "scheduled_days": ["Thursday"],
            "feedback": {"partner_a": {"preference": "happy_to_do_it"}, "partner_b": {"preference": "too_tough"}},
        },
    ]

    resp = client.post(
        "/api/fairshare/rebalance",
        json={
            "target_week": 2,
            "action": "apply_from_week_2",
            "chores": chores_payload,
            "partner_a": {"name": "Noor", "weekly_available_minutes": 175, "available_weekdays": ["Saturday", "Sunday"]},
            "partner_b": {"name": "Milan", "weekly_available_minutes": 175, "available_weekdays": ["Tuesday", "Friday"]},
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["is_wef1"] is True
    assert "is_pareto_optimal" not in data
    assert data["solver_type"] == "kajibuntan_adjusted_winner"
    assert set(data["assigned_A"]) == {"Clean shower", "Vacuum living room", "Wash laundry"}
    assert set(data["assigned_B"]) == {"Wash dishes"}
    assert data["after_burden"] == {"A": 63.0, "B": 49.0}
    assert data["joint_burden_before"] == 163.0
    assert data["joint_burden_after"] == 112.0
    assert "Clean shower" in data["rotated_chores"]

    shower_out = next(a for a in data["assignments"] if a["name"] == "Clean shower")
    assert set(shower_out["scheduled_days"]).issubset({"Saturday", "Sunday"})

    busy_resp = client.post(
        "/api/fairshare/rebalance",
        json={
            "target_week": 2,
            "chores": chores_payload,
            "partner_a": {"name": "Noor", "weekly_available_minutes": 175},
            "partner_b": {"name": "Milan", "weekly_available_minutes": 105},
        },
    )
    assert busy_resp.status_code == 200
    assert busy_resp.json()["weights"] == {"A": 0.625, "B": 0.375}
    assert busy_resp.json()["is_wef1"] is True

    s1 = client.post("/api/fairshare/starter-plan", json={"rooms": ["Kitchen", "Bathroom"]}).json()
    hid = s1["household"]["id"]
    orig_owners = {c["id"]: c["assigned_slot"] for c in s1["chores"]}

    kept = client.post("/api/fairshare/rebalance", json={"household_id": hid, "action": "keep_original", "persist": True})
    assert kept.status_code == 200
    assert kept.json()["action_applied"] == "keep_original"
    assert kept.json()["week_number"] == 1
    assert {a["chore_id"]: a["assigned_to"] for a in kept.json()["assignments"]} == orig_owners

    cur_wk = client.post("/api/fairshare/rebalance", json={"household_id": hid, "action": "rebalance_current_week", "persist": True})
    assert cur_wk.status_code == 200
    assert cur_wk.json()["action_applied"] == "rebalance_current_week"
    assert cur_wk.json()["week_number"] == 1

    wk2 = client.post("/api/fairshare/rebalance", json={"household_id": hid, "action": "apply_from_week_2", "target_week": 2, "persist": True})
    assert wk2.status_code == 200
    assert wk2.json()["week_number"] == 2

    # 20-chore household scales in O(n log n) with WEF1 intact
    large_chores = [
        {"id": f"lc{i}", "name": f"Chore {i}", "minutes": 10 + (i % 4) * 5, "weekly_occurrences": 1.0, "preference_a": "happy_to_do_it" if i % 2 == 0 else "too_tough", "preference_b": "too_tough" if i % 2 == 0 else "happy_to_do_it", "last_owner": "A" if i % 2 == 0 else "B"}
        for i in range(20)
    ]
    large_resp = client.post(
        "/api/fairshare/rebalance",
        json={
            "target_week": 2,
            "chores": large_chores,
            "partner_a": {"name": "Noor", "weekly_available_minutes": 175},
            "partner_b": {"name": "Milan", "weekly_available_minutes": 175},
        },
    )
    assert large_resp.status_code == 200
    ldata = large_resp.json()
    assert ldata["solver_type"] == "kajibuntan_adjusted_winner"
    assert ldata["is_wef1"] is True


def test_rotatable_ema_symmetry_neutral_stability_and_sqlite_v3_schema(tmp_path) -> None:
    import sqlite3
    import pytest
    from app.db.repository import SQLiteStore
    from app.schemas import ChoreFeedbackPair, ChoreInput, PartnerChoreFeedback, PartnerInput
    from app.services.fairshare_solver import solve_rebalance_math

    pa = PartnerInput(name="Noor", weekly_available_minutes=175)
    pb = PartnerInput(name="Milan", weekly_available_minutes=175)
    rot_chores = [
        ChoreInput(id="c1", name="Locked chore", minutes=20, preference_a="too_tough", preference_b="too_tough", last_owner="A", rotatable=False),
        ChoreInput(id="c2", name="Rotating chore", minutes=20, preference_a="too_tough", preference_b="too_tough", last_owner="A", rotatable=True),
    ]
    solved = solve_rebalance_math(rot_chores, pa, pb)
    assert 0 not in solved.locked
    assert solved.locked.get(1) == "B"

    # Order-independent EMA when both partners report actual minutes
    c_ab = [ChoreInput(id="d1", name="Wash dishes", minutes=10, weekly_occurrences=7.0, last_owner="A", feedback=ChoreFeedbackPair(partner_a=PartnerChoreFeedback(actual_minutes=30), partner_b=PartnerChoreFeedback(actual_minutes=10)))]
    c_ba = [ChoreInput(id="d1", name="Wash dishes", minutes=10, weekly_occurrences=7.0, last_owner="A", feedback=ChoreFeedbackPair(partner_a=PartnerChoreFeedback(actual_minutes=10), partner_b=PartnerChoreFeedback(actual_minutes=30)))]
    assert solve_rebalance_math(c_ab, pa, pb).vectors.weekly_minutes == solve_rebalance_math(c_ba, pa, pb).vectors.weekly_minutes

    # Neutral stability: equal 25/25 Week-1 split stays 25/25 with all its_fine preferences
    neutral_chores = [
        ChoreInput(id="n1", name="Clean toilet", minutes=10, last_owner="A"),
        ChoreInput(id="n2", name="Clean shower", minutes=15, last_owner="A"),
        ChoreInput(id="n3", name="Vacuum living room", minutes=15, last_owner="B"),
        ChoreInput(id="n4", name="Dust surfaces", minutes=10, last_owner="B"),
    ]
    ns = solve_rebalance_math(neutral_chores, pa, pb)
    assert sum(ns.vectors.weekly_minutes[i] for i in ns.best_a) == 25.0
    assert sum(ns.vectors.weekly_minutes[i] for i in ns.best_b) == 25.0
    assert ns.is_wef1 is True

    db_file = tmp_path / "v3.db"
    store = SQLiteStore(str(db_file))
    with store._tx() as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 3
        cols = {
            t: {r["name"] for r in conn.execute(f"PRAGMA table_info({t})").fetchall()}
            for t in ("partners", "rooms", "chores", "chore_completions", "weekly_plans")
        }
    assert {"role", "busy_week", "daily_available_minutes"}.isdisjoint(cols["partners"])
    assert "is_active" not in cols["rooms"]
    assert {"room_name", "assigned_slot", "feedback_recorded_a", "feedback_recorded_b", "swap_status", "vibe_partner_a", "vibe_partner_b"}.isdisjoint(cols["chores"])
    assert {"rotatable", "preference_partner_a", "preference_partner_b", "swap_target_chore_id"}.issubset(cols["chores"])
    assert {"partner_slot", "first_time_feedback", "vibe_rating"}.isdisjoint(cols["chore_completions"])
    assert "preference_rating" in cols["chore_completions"]
    assert {"weight_b", "effort_score_a", "effort_score_b", "is_pareto_optimal"}.isdisjoint(cols["weekly_plans"])
    assert {"burden_a", "burden_b"}.issubset(cols["weekly_plans"])

    # Upserting an existing household must NOT trigger ON DELETE CASCADE on children
    from app.db.events import EventBus
    from app.schemas import HouseholdSetupRequest
    from app.services.planner_service import generate_starter_plan

    bus = EventBus(store)
    starter = generate_starter_plan(HouseholdSetupRequest(rooms=["Kitchen"]), store, bus)
    hid = starter.household.id
    starter.household.name = "Homeance Updated"
    with store._tx() as conn:
        store._upsert_household_conn(conn, starter.household)
    snap = store.get_snapshot(hid)
    assert snap is not None
    assert snap.household.name == "Homeance Updated"
    assert len(snap.partners) == 2
    assert len(snap.chores) == 2

    # Foreign key constraint rejects unknown room_id
    with pytest.raises(sqlite3.IntegrityError):
        with store._tx() as conn:
            conn.execute(
                """
                INSERT INTO chores
                (id, household_id, room_id, name, frequency, weekly_occurrences, estimated_minutes)
                VALUES ('bad', ?, 'missing-room', 'Test', 'weekly', 1.0, 10)
                """,
                (hid,),
            )
