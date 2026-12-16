from __future__ import annotations

from fastapi.testclient import TestClient

from app.services.fairshare_solver import ema_duration


def test_post_plan_availability_skipped_chores_and_ema(client: TestClient) -> None:
    assert ema_duration(25, 42) == 30
    assert ema_duration(5, 1) == 5

    starter = client.post(
        "/api/fairshare/starter-plan",
        json={"rooms": ["Kitchen", "Bathroom"]},
    ).json()
    p_a, p_b = starter["partners"][0], starter["partners"][1]
    shower = next(c for c in starter["chores"] if c["name"] == "Clean shower")
    assert shower["estimated_minutes"] == 15

    skip_avail = client.patch(f"/api/partners/{p_b['id']}/availability", json={})
    assert skip_avail.status_code == 200
    assert skip_avail.json()["weekly_available_minutes"] == 175

    upd_avail = client.patch(
        f"/api/partners/{p_b['id']}/availability",
        json={
            "weekly_available_minutes": 105,
            "available_weekdays": ["Saturday", "Sunday"],
        },
    )
    assert upd_avail.status_code == 200
    assert upd_avail.json()["weekly_available_minutes"] == 105
    assert upd_avail.json()["daily_available_minutes"] == 15
    assert upd_avail.json()["active_weekdays"] == ["Saturday", "Sunday"]

    client.patch(f"/api/chores/{shower['id']}", json={"preference_partner_b": "happy_to_do_it"})
    skip_chore = client.post(
        f"/api/chores/{shower['id']}/complete",
        json={"partner_slot": "B", "skipped": True},
    )
    assert skip_chore.status_code == 200
    sc_data = skip_chore.json()
    assert sc_data["old_estimated_minutes"] == 15
    assert sc_data["new_estimated_minutes"] == 15
    assert sc_data["chore"]["preference_partner_b"] == "happy_to_do_it"
    assert sc_data["completion"]["skipped"] is True

    comp1 = client.post(
        f"/api/chores/{shower['id']}/complete",
        json={
            "partner_slot": "B",
            "actual_minutes": 32,
            "preference_rating": "too_tough",
            "completed_day": "Sunday",
        },
    )
    assert comp1.status_code == 200
    c1_data = comp1.json()
    assert c1_data["old_estimated_minutes"] == 15
    assert c1_data["new_estimated_minutes"] == 20
    assert c1_data["chore"]["preference_partner_b"] == "too_tough"
    assert c1_data["first_time_feedback_recorded"] is True
    assert p_a["slot"] == "A"

    comp2 = client.post(
        f"/api/chores/{shower['id']}/complete",
        json={
            "partner_slot": "B",
            "actual_minutes": 25,
            "preference_rating": "rather_skip_it",
            "completed_day": "Wednesday",
        },
    )
    assert comp2.status_code == 200
    assert comp2.json()["first_time_feedback_recorded"] is False


def test_swap_workflow_events_openapi_and_dev_reset(client: TestClient) -> None:
    openapi = client.get("/openapi.json").json()
    tag_names = [t["name"] for t in openapi["tags"]]
    assert tag_names == [
        "1. Set Up Home",
        "2. Set Up Chores",
        "3. Plan & Share Chores",
        "4. Complete & Swap Chores",
        "5. Rewards & Joy Jar",
        "6. System",
    ]
    assert client.get("/docs").status_code == 200
    poc_resp = client.get("/poc")
    assert poc_resp.status_code == 200
    assert "Homeance" in poc_resp.text
    assert client.get("/static/homeance-logo.svg").status_code == 200
    assert client.get("/static/poc.js").status_code == 200

    starter = client.post("/api/fairshare/starter-plan", json={"rooms": ["Kitchen", "Bathroom"]}).json()
    hid = starter["household"]["id"]
    c1, c2 = starter["chores"][0], starter["chores"][1]

    swap_req = client.post(
        "/api/chores/swap",
        json={"household_id": hid, "source_chore_id": c1["id"], "target_chore_id": c2["id"], "requested_by": "A"},
    )
    assert swap_req.status_code == 200
    assert swap_req.json()["status"] == "pending"
    assert swap_req.json()["source_chore"]["swap_status"] == "pending"
    assert swap_req.json()["source_chore"]["swap_target_chore_id"] == c2["id"]

    swap_resp = client.post(
        "/api/chores/swap/respond",
        json={"household_id": hid, "source_chore_id": c1["id"], "action": "confirm", "responded_by": "B"},
    )
    assert swap_resp.status_code == 200
    assert swap_resp.json()["status"] == "confirmed"
    assert swap_resp.json()["source_chore"]["swap_status"] == "none"
    assert swap_resp.json()["source_chore"]["swap_target_chore_id"] is None

    ev = client.post(
        "/api/events",
        json={"household_id": hid, "event_type": "CHORE_UPDATED", "source": "tap", "payload": {"test": True}},
    )
    assert ev.status_code == 200

    reset = client.post("/api/dev/reset")
    assert reset.status_code == 200
    assert client.get("/api/households/current").status_code == 404
