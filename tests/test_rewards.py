from __future__ import annotations

from fastapi.testclient import TestClient


def test_simplified_household_creation_and_date_ideas(client: TestClient) -> None:
    resp = client.post(
        "/api/households",
        json={
            "household_name": "Homeance",
            "partners": [{"name": "Noor"}, {"name": "Milan"}],
            "rooms": ["Kitchen", "Bathroom", "Living Room", "Bedroom", "Laundry"],
            "date_ideas": [
                {"title": "Movie night", "source": "default", "is_active": True},
                {"title": "Go for a picnic", "source": "default", "is_active": True},
                {"title": "Cook dinner together", "source": "default", "is_active": True},
                {"title": "", "source": "custom", "created_by_partner_id": "uuid-002", "is_active": True},
            ],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["household"]["name"] == "Homeance"
    assert len(data["partners"]) == 2
    assert data["partners"][0]["weekly_available_minutes"] == 175
    assert len(data["rooms"]) == 5

    jar = client.get(f"/api/rewards/{data['household']['id']}/jar").json()
    assert len(jar["active_wheel_slices"]) == 3
    assert all(s["title"].strip() != "" for s in jar["active_wheel_slices"])


def test_independent_joy_jar_and_random_6_slice_spinning_wheel(client: TestClient) -> None:
    created = client.post("/api/households", json={"household_name": "Homeance"}).json()
    hid = created["household"]["id"]

    jar_resp = client.get(f"/api/rewards/{hid}/jar")
    assert jar_resp.status_code == 200
    jar_data = jar_resp.json()
    assert jar_data["can_spin"] is True
    assert jar_data["empty_categories"] == []
    assert jar_data["category_counts"] == {"partner_a_pick": 2, "partner_b_pick": 2, "app_surprise": 2}
    assert len(jar_data["active_wheel_slices"]) == 6
    assert all(s["deg"] == 60.0 for s in jar_data["active_wheel_slices"])

    spin_resp = client.post("/api/rewards/spinning-wheel", json={"household_id": hid, "week_number": 1})
    assert spin_resp.status_code == 200
    selected = spin_resp.json()["selected_reward"]
    assert selected["slice_count"] == 6

    jar_after = client.get(f"/api/rewards/{hid}/jar").json()
    assert jar_after["last_spin_result"]["id"] == selected["id"]

    upd = client.put(
        f"/api/rewards/{hid}/offers",
        json={
            "items": [
                {
                    "title": "Gaming night",
                    "description": "Co-op couch session",
                    "source": "custom",
                    "category": "partner_b_pick",
                    "is_active": True,
                }
            ]
        },
    )
    assert upd.status_code == 200
    assert upd.json()["empty_categories"] == ["partner_a_pick", "app_surprise"]

    client.put(f"/api/rewards/{hid}/offers", json={"items": []})
    empty_spin = client.post("/api/rewards/spinning-wheel", json={"household_id": hid})
    assert empty_spin.status_code == 400
