from __future__ import annotations

from fastapi.testclient import TestClient

from app.services.fairshare_solver import VIBE_MULT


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
    assert VIBE_MULT == {"enjoy": 0.7, "like": 0.85, "neutral": 1.0, "rather_skip": 1.15, "dislike": 1.3}

    chores_payload = [
        {
            "id": "c1",
            "name": "Wash dishes",
            "minutes": 10,
            "weekly_occurrences": 7.0,
            "last_owner": "A",
            "scheduled_days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
            "feedback": {
                "partner_a": {"actual_minutes": 10, "vibe": "dislike"},
                "partner_b": {"actual_minutes": 10, "vibe": "enjoy"},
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
                "partner_a": {"vibe": "dislike"},
                "partner_b": {"actual_minutes": 32, "vibe": "dislike"},
            },
        },
        {
            "id": "c3",
            "name": "Vacuum living room",
            "minutes": 20,
            "weekly_occurrences": 1.0,
            "last_owner": "A",
            "scheduled_days": ["Wednesday"],
            "feedback": {"partner_a": {"skipped": True, "actual_minutes": 99, "vibe": "dislike"}},
        },
        {
            "id": "c4",
            "name": "Wash laundry",
            "minutes": 20,
            "weekly_occurrences": 1.0,
            "last_owner": "B",
            "scheduled_days": ["Thursday"],
            "feedback": {"partner_a": {"vibe": "like"}, "partner_b": {"vibe": "dislike"}},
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
    assert data["is_pareto_optimal"] is True
    assert data["solver_type"] == "kajibuntan_adjusted_winner"
    assert set(data["assigned_A"]) == {"Clean shower", "Vacuum living room", "Wash laundry"}
    assert set(data["assigned_B"]) == {"Wash dishes"}
    assert data["after_disutility"] == {"A": 63.0, "B": 49.0}
    assert data["joint_disutility_before"] == 163.0
    assert data["joint_disutility_after"] == 112.0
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

    # 20-chore household scales in O(n log n) with WEF1 + PO intact
    large_chores = [
        {"id": f"lc{i}", "name": f"Chore {i}", "minutes": 10 + (i % 4) * 5, "weekly_occurrences": 1.0, "vibe_a": "like" if i % 2 == 0 else "dislike", "vibe_b": "dislike" if i % 2 == 0 else "like", "last_owner": "A" if i % 2 == 0 else "B"}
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
    assert ldata["is_pareto_optimal"] is True
