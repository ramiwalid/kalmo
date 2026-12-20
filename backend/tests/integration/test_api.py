import uuid
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from tests.integration.conftest import PROFILE, day, today


def food_id(c: TestClient, q: str) -> int:
    return int(c.get("/api/foods/search", params={"q": q}).json()[0]["id"])


def log(c: TestClient, q: str, grams: float, on: int = 0, **extra: object) -> str:
    item = {
        "id": str(uuid.uuid4()),
        "food_id": food_id(c, q),
        "grams": grams,
        "date": day(on),
        "meal": "lunch",
    }
    r = c.post("/api/log", json=[item | extra])
    assert r.status_code == 201, r.text
    return str(item["id"])


def quick(c: TestClient, kcal: float, on: int = 0, **extra: object) -> str:
    entry = {"id": str(uuid.uuid4()), "date": day(on), "meal": "dinner", "kcal": kcal} | extra
    r = c.post("/api/log/quick", json=entry)
    assert r.status_code == 201, r.text
    return str(entry["id"])


class TestAccount:
    def test_requires_sign_in(self, client: TestClient) -> None:
        client.cookies.clear()
        for path in ("/api/me", f"/api/days/{day(0)}", "/api/trends", "/api/foods/search?q=egg"):
            assert client.get(path).status_code == 401

    def test_sign_out_revokes_the_session(self, client: TestClient) -> None:
        token = client.cookies["session"]
        assert client.post("/api/auth/logout").status_code == 204
        client.cookies.set("session", token)
        assert client.get("/api/me").status_code == 401

    def test_wrong_password_and_duplicate_email(self, client: TestClient) -> None:
        email = client.get("/api/me").json()["email"]
        bad = {"email": email, "password": "not the password"}
        assert client.post("/api/auth/login", json=bad).status_code == 401
        again = bad | {"signup_code": "let-me-in"}
        assert client.post("/api/auth/register", json=again).status_code == 409
        good = {"email": email.upper(), "password": "correct horse"}
        assert client.post("/api/auth/login", json=good).status_code == 200

    @pytest.mark.parametrize(
        "change",
        [
            {"birth_date": (today() - timedelta(days=365 * 16)).isoformat()},
            {"target_rate_pct": 0.3},
            {"target_rate_pct": -2},
            {"goal_weight_kg": 50},
            {"timezone": "Mars/Olympus"},
        ],
    )
    def test_unsafe_or_inconsistent_profiles_are_rejected(
        self, client: TestClient, change: dict[str, object]
    ) -> None:
        assert client.put("/api/me/profile", json=PROFILE | change).status_code == 422


class TestLog:
    def test_macros_come_from_the_food_row(self, client: TestClient) -> None:
        log(client, "chicken breast", 200)
        d = client.get(f"/api/days/{day(0)}").json()
        assert d["consumed"] == {
            "kcal": 330,
            "protein_g": 62,
            "carb_g": 0,
            "fat_g": 7.2,
            "fiber_g": 0,
        }
        assert d["remaining"]["kcal"] == d["target"]["kcal"] - 330

    def test_resending_an_entry_does_not_duplicate_it(self, client: TestClient) -> None:
        item = {
            "id": str(uuid.uuid4()),
            "food_id": food_id(client, "egg"),
            "grams": 100,
            "date": day(0),
            "meal": "breakfast",
        }
        first = client.post("/api/log", json=[item])
        second = client.post("/api/log", json=[item])
        assert (len(first.json()), len(second.json())) == (1, 0)
        assert len(client.get(f"/api/days/{day(0)}").json()["entries"]) == 1

    def test_edit_and_delete(self, client: TestClient) -> None:
        entry = log(client, "chicken breast", 200)
        assert client.patch(f"/api/log/{entry}", json={"grams": 100}).status_code == 204
        assert client.get(f"/api/days/{day(0)}").json()["consumed"]["kcal"] == 165
        assert client.delete(f"/api/log/{entry}").status_code == 204
        assert client.get(f"/api/days/{day(0)}").json()["entries"] == []

    def test_users_cannot_touch_each_others_data(self, client: TestClient) -> None:
        entry = log(client, "egg", 100)
        custom = client.post(
            "/api/foods",
            json={
                "description": "Secret stew",
                "serving_g": 300,
                "kcal": 450,
                "protein_g": 30,
                "carb_g": 40,
                "fat_g": 18,
            },
        ).json()
        client.cookies.clear()
        client.post(
            "/api/auth/register",
            json={
                "email": f"{uuid.uuid4()}@example.com",
                "password": "another pass",
                "signup_code": "let-me-in",
            },
        )
        client.put("/api/me/profile", json=PROFILE)
        assert client.delete(f"/api/log/{entry}").status_code == 404
        assert client.patch(f"/api/log/{entry}", json={"grams": 1}).status_code == 404
        item = {
            "id": str(uuid.uuid4()),
            "food_id": custom["id"],
            "grams": 100,
            "date": day(0),
            "meal": "lunch",
        }
        assert client.post("/api/log", json=[item]).status_code == 404
        found = client.get("/api/foods/search", params={"q": "secret stew"}).json()
        assert all(f["id"] != custom["id"] for f in found)

    def test_custom_food_and_saved_meal(self, client: TestClient) -> None:
        food = client.post(
            "/api/foods",
            json={
                "description": "Mum's lasagne",
                "serving_g": 300,
                "kcal": 450,
                "protein_g": 30,
                "carb_g": 40,
                "fat_g": 18,
            },
        ).json()
        assert food["kcal"] == 150
        assert (
            client.get("/api/foods/search", params={"q": "lasagne"}).json()[0]["id"] == food["id"]
        )
        meal = client.post(
            "/api/meals", json={"name": "Dinner", "items": [{"food_id": food["id"], "grams": 300}]}
        ).json()
        assert meal["total"]["kcal"] == 450
        assert client.delete(f"/api/meals/{meal['id']}").status_code == 204


class TestSearch:
    def test_typo_and_frequency(self, client: TestClient) -> None:
        hits = client.get("/api/foods/search", params={"q": "brocoli"}).json()
        assert hits[0]["description"] == "Broccoli, raw"
        before = client.get("/api/foods/search", params={"q": "protein"}).json()
        target = next(f for f in before[1:] if f["brand"] == "Quest")
        for _ in range(6):
            item = {
                "id": str(uuid.uuid4()),
                "food_id": target["id"],
                "grams": 60,
                "date": day(0),
                "meal": "snack",
            }
            client.post("/api/log", json=[item])
        after = client.get("/api/foods/search", params={"q": "protein"}).json()
        assert after[0]["id"] == target["id"]


class TestRecovery:
    def overshoot(self, c: TestClient, by: float = 600) -> str:
        target = c.get(f"/api/days/{day(0)}").json()["target"]["kcal"]
        return quick(c, target + by)

    def test_apply_changes_future_targets_and_cancel_restores_them(
        self, client: TestClient
    ) -> None:
        self.overshoot(client)
        offer = client.get(f"/api/recovery/{day(0)}").json()
        assert offer["surplus_kcal"] == 600
        assert [o["strategy"] for o in offer["options"]] == [
            "even_spread",
            "rest_day_pull",
            "absorb",
        ]
        client.post("/api/recovery", json={"date": day(0), "strategy": "even_spread"})
        tomorrow = client.get(f"/api/days/{day(1)}").json()
        assert tomorrow["adjustment_kcal"] == -100
        assert (
            tomorrow["target"]["protein_g"]
            == client.get(f"/api/days/{day(0)}").json()["target"]["protein_g"]
        )
        assert client.get(f"/api/days/{day(0)}").json()["active_plan"] == "even_spread"
        assert client.delete(f"/api/recovery/{day(0)}").status_code == 204
        assert client.get(f"/api/days/{day(1)}").json()["adjustment_kcal"] == 0

    def test_plan_follows_later_edits_to_the_day(self, client: TestClient) -> None:
        entry = self.overshoot(client)
        client.post("/api/recovery", json={"date": day(0), "strategy": "even_spread"})
        quick(client, 300)
        assert client.get(f"/api/days/{day(1)}").json()["adjustment_kcal"] == -150
        client.delete(f"/api/log/{entry}")
        assert client.get(f"/api/days/{day(1)}").json()["adjustment_kcal"] == 0
        assert client.get(f"/api/days/{day(0)}").json()["active_plan"] is None

    def test_rest_day_pull_keeps_training_days(self, client: TestClient) -> None:
        self.overshoot(client)
        client.post("/api/recovery", json={"date": day(0), "strategy": "rest_day_pull"})
        for i in range(1, 7):
            d = client.get(f"/api/days/{day(i)}").json()
            assert (d["adjustment_kcal"] == 0) == d["is_training"]

    def test_nothing_to_recover(self, client: TestClient) -> None:
        assert client.get(f"/api/recovery/{day(0)}").json()["options"] == []
        r = client.post("/api/recovery", json={"date": day(0), "strategy": "absorb"})
        assert r.status_code == 409


class TestTrends:
    def fill(
        self, c: TestClient, intake: float = 2200, rate: float = -0.07, days: int = 28
    ) -> None:
        for i in range(days, 0, -1):
            quick(c, intake, on=-i)
            if i % 5:
                w = 85 - rate * (i - 1)
                c.put("/api/weights", json={"date": day(-i), "weight_kg": round(w, 1)})

    def test_adaptive_tdee_and_check_in(self, client: TestClient) -> None:
        before = client.get("/api/checkin").json()
        assert not before["ready"] and not before["due"]
        self.fill(client)
        s = client.get("/api/trends").json()["summary"]
        assert s["tdee_status"] == "adaptive"
        assert 2500 < s["tdee_kcal"] < 2850  # 2200 + 0.07 * 7700 = 2739
        assert s["goal_date"]

        offer = client.get("/api/checkin").json()
        assert offer["due"] and abs(offer["delta_kcal"]) <= 150
        after = client.post("/api/checkin", json={"accept": True}).json()
        assert not after["due"]
        assert after["current_kcal"] == offer["current_kcal"] + offer["delta_kcal"]
        assert client.post("/api/checkin", json={"accept": True}).status_code == 409

    def test_editing_training_days_keeps_the_adjusted_target(self, client: TestClient) -> None:
        self.fill(client)
        adjusted = client.post("/api/checkin", json={"accept": True}).json()["current_kcal"]
        body = {k: v for k, v in PROFILE.items() if k != "weight_kg"} | {"training_days": [1]}
        assert client.put("/api/me/profile", json=body).status_code == 200
        assert client.get("/api/checkin").json()["current_kcal"] == adjusted

    def test_weigh_in_rules(self, client: TestClient) -> None:
        assert client.put("/api/weights", json={"date": day(2), "weight_kg": 84}).status_code == 422
        assert client.delete(f"/api/weights/{day(0)}").status_code == 409

    def test_insights_need_enough_days(self, client: TestClient) -> None:
        assert client.get("/api/insights").json()["insights"] == []
        self.fill(client)
        kinds = [i["kind"] for i in client.get("/api/insights").json()["insights"]]
        assert "protein" in kinds


class TestSolver:
    def test_fills_remaining_macros_from_the_pantry(self, client: TestClient) -> None:
        names = ["chicken breast", "jasmine rice", "whey", "peanut butter", "greek yogurt"]
        ids = [food_id(client, n) for n in names]
        for i in ids:
            assert client.put("/api/pantry", json={"food_id": i}).status_code == 200
        assert len(client.get("/api/pantry").json()) == 5
        target = {"protein_g": 60, "carb_g": 70, "fat_g": 18}
        s = client.post("/api/solver", json={"food_ids": ids, "target": target}).json()
        assert s["status"] == "exact"
        assert all(abs(s["miss"][k]) <= 2 for k in target)

    def test_bad_input(self, client: TestClient) -> None:
        i = food_id(client, "egg")
        assert (
            client.put("/api/pantry", json={"food_id": i, "min_g": 300, "max_g": 100}).status_code
            == 422
        )
        assert client.post("/api/solver", json={"food_ids": [999999]}).status_code == 404


class TestAssistantRules:
    def say(self, c: TestClient, text: str) -> dict:  # type: ignore[type-arg]
        r = c.post("/api/assistant", json={"text": text})
        assert r.status_code == 200, r.text
        return dict(r.json())

    def test_the_blueprint_example(self, client: TestClient) -> None:
        r = self.say(client, "200g chicken breast, 250g jasmine rice, 1 tbsp olive oil")
        chicken, rice, oil = r["draft"]
        assert (chicken["grams"], rice["grams"], oil["grams"]) == (200, 250, 13.5)
        assert "raw or cooked" in chicken["clarification"]["question"]
        assert "dry or cooked" in rice["clarification"]["question"]
        assert oil["clarification"] is None

    def test_no_question_when_it_would_not_matter(self, client: TestClient) -> None:
        item = self.say(client, "50g chicken breast")["draft"][0]
        assert item["clarification"] is None  # 23 kcal between raw and cooked
        assert item["assumption"] == "cooked weight"

    def test_drafting_never_writes_to_the_log(self, client: TestClient) -> None:
        self.say(client, "2 eggs and a banana")
        assert client.get(f"/api/days/{day(0)}").json()["entries"] == []

    def test_questions_are_answered_not_logged(self, client: TestClient) -> None:
        r = self.say(client, "how much do I have left today?")
        assert r["draft"] == [] and "left today" in r["reply"]
