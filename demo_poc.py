from __future__ import annotations

"""1-command headless CLI walkthrough of Homeance POC 1."""

import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        app = create_app(db_path=str(Path(tmp) / "demo.db"))
        with TestClient(app) as client:
            print("=== Homeance POC 1 (Headless Engine Walkthrough) ===")

            # 1. Starter Household & Week-1 50/50 split (top 2 recurring per selected room)
            s1 = client.post(
                "/api/fairshare/starter-plan",
                json={
                    "household_name": "Homeance",
                    "partners": [{"name": "Noor"}, {"name": "Milan"}],
                    "rooms": ["Kitchen", "Bathroom", "Living Room", "Bedroom", "Laundry"],
                },
            ).json()
            hid = s1["household"]["id"]
            chores = {c["name"]: c for c in s1["chores"]}
            print(
                f"1. Week 1 Split ({len(chores)} chores): Noor {s1['weekly_plan']['raw_minutes_a']}m | "
                f"Milan {s1['weekly_plan']['raw_minutes_b']}m"
            )

            # 2. Week-1 Completion Feedback & EMA learning (actual minutes + preference)
            res_shower = client.post(
                f"/api/chores/{chores['Clean shower']['id']}/complete",
                json={
                    "partner_slot": "B",
                    "actual_minutes": 32,
                    "preference_rating": "too_tough",
                    "completed_day": "Sunday",
                },
            ).json()
            print(
                f"2. EMA Update: Clean shower {res_shower['old_estimated_minutes']}m -> "
                f"{res_shower['new_estimated_minutes']}m (actual 32m)"
            )

            # Record preferences for Week 2
            client.patch(
                f"/api/chores/{chores['Wash dishes']['id']}",
                json={"preference_partner_a": "too_tough", "preference_partner_b": "love_it"},
            )
            client.patch(
                f"/api/chores/{chores['Clean shower']['id']}",
                json={"preference_partner_a": "too_tough", "preference_partner_b": "too_tough"},
            )
            client.patch(
                f"/api/chores/{chores['Wash laundry']['id']}",
                json={"preference_partner_a": "love_it", "preference_partner_b": "too_tough"},
            )

            # 3. Week-2 WEF1 Rebalance
            w2 = client.post(
                "/api/fairshare/rebalance",
                json={
                    "household_id": hid,
                    "target_week": 2,
                    "action": "apply_from_week_2",
                    "persist": True,
                },
            ).json()
            print(
                f"3. Week 2 Rebalance: Noor {w2['raw_minutes']['A']}m ({w2['after_burden']['A']} burden pts) | "
                f"Milan {w2['raw_minutes']['B']}m ({w2['after_burden']['B']} burden pts)"
            )
            print(
                f"   Joint Burden: {w2['joint_burden_before']} -> {w2['joint_burden_after']} "
                f"(-{w2['joint_burden_drop_pct']}%) | Guarantees: {', '.join(w2['mathematical_guarantees'])}"
            )

            # 4. Independent Joy Jar & Random 6-Slice Spinning Wheel
            wheel = client.post(
                "/api/rewards/spinning-wheel",
                json={"household_id": hid, "week_number": 2},
            ).json()
            sel = wheel["selected_reward"]
            print(
                f"4. Random 6-Slice Spinning Wheel: '{sel['title']}' ({sel['category']}, "
                f"{len(wheel['wheel_slices'])} equal {wheel['wheel_slices'][0]['deg']}° slices)"
            )


if __name__ == "__main__":
    main()
