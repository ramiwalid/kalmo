"""Barcodes, net carbs, the user's own targets, and the supplement checklist."""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.services import barcodes
from tests.integration.conftest import PROFILE, day
from tests.integration.test_api import TestTrends, quick

fill = TestTrends().fill

LAVASH = {
    "status": 1,
    "product": {
        "product_name": "Lavash Bread",
        "brands": "Toufayan",
        "serving_quantity": 57,
        "serving_size": "1 piece (57 g)",
        "nutriments": {
            "energy-kcal_100g": 263,
            "proteins_100g": 8.8,
            "carbohydrates_100g": 52.6,
            "fat_100g": 1.8,
            "fiber_100g": 2.1,
        },
    },
}


def add_food(c: TestClient, **extra: object) -> dict[str, object]:
    body = {
        "description": "High fibre crackers",
        "serving_g": 50,
        "kcal": 180,
        "protein_g": 6,
        "carb_g": 30,
        "fat_g": 4,
        "fiber_g": 10,
    } | extra
    r = c.post("/api/foods", json=body)
    assert r.status_code == 201, r.text
    return dict(r.json())


def log_food(c: TestClient, food_id: object, grams: float) -> str:
    entry = {"id": str(uuid.uuid4()), "food_id": food_id, "grams": grams, "date": day(0)}
    r = c.post("/api/log", json=[entry | {"meal": "lunch"}])
    assert r.status_code == 201, r.text
    return entry["id"]


class TestBarcode:
    def test_open_food_facts_answer_is_kept_for_everyone(
        self, client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        asked: list[str] = []
        monkeypatch.setattr(barcodes, "fetch", lambda code: asked.append(code) or LAVASH)
        r = client.get("/api/foods/barcode/0070734000034")
        assert r.status_code == 200, r.text
        food = r.json()
        assert (food["description"], food["brand"], food["source"]) == (
            "Lavash Bread",
            "Toufayan",
            "off",
        )
        assert food["portions"][0] == {"label": "serving (1 piece)", "grams": 57}
        # Another spelling of the same code, and the name, now find it without asking again.
        again = client.get("/api/foods/barcode/70734000034").json()
        assert again["id"] == food["id"] and len(asked) == 1
        hits = client.get("/api/foods/search", params={"q": "lavash"}).json()
        assert hits[0]["id"] == food["id"]

    def test_unknown_and_unreachable(
        self, client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(barcodes, "fetch", lambda code: None)
        assert client.get("/api/foods/barcode/5000000000001").status_code == 404

        def down(code: str) -> None:
            raise barcodes.Unavailable

        monkeypatch.setattr(barcodes, "fetch", down)
        assert client.get("/api/foods/barcode/5000000000002").status_code == 503
        assert client.get("/api/foods/barcode/12ab").status_code == 422

    def test_a_food_added_from_its_label_is_found_by_its_barcode(
        self, client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(barcodes, "fetch", lambda code: pytest.fail("asked online"))
        food = add_food(client, barcode="0099999000017")
        assert client.get("/api/foods/barcode/99999000017").json()["id"] == food["id"]
        # It's private: someone else's scan doesn't see it.
        client.post(
            "/api/auth/register",
            json={"email": "other-scan@example.com", "password": "correct horse"}
            | {"signup_code": "let-me-in"},
        )
        client.put("/api/me/profile", json=PROFILE)
        monkeypatch.setattr(barcodes, "fetch", lambda code: None)
        assert client.get("/api/foods/barcode/99999000017").status_code == 404

    def test_lookups_of_new_codes_are_limited(
        self, client: TestClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(barcodes, "fetch", lambda code: None)
        answers = [
            client.get(f"/api/foods/barcode/{7000000000 + i}").status_code for i in range(61)
        ]
        assert answers == [404] * 60 + [429]


class TestNetCarbs:
    def test_off_by_default_and_fibre_is_recorded(self, client: TestClient) -> None:
        assert client.get("/api/me").json()["profile"]["net_carbs"] is False
        food = add_food(client)
        assert food["fiber_g"] == 20  # per 100 g
        log_food(client, food["id"], 100)
        d = client.get(f"/api/days/{day(0)}").json()
        assert d["net_carbs"] is False
        assert (d["consumed"]["carb_g"], d["consumed"]["fiber_g"]) == (60, 20)
        assert d["entries"][0]["fiber_g"] == 20

    def test_turning_it_on_counts_carbs_without_fibre(self, client: TestClient) -> None:
        food = add_food(client)
        entry = log_food(client, food["id"], 100)
        r = client.patch("/api/me/preferences", json={"net_carbs": True})
        assert r.json()["profile"]["net_carbs"] is True
        d = client.get(f"/api/days/{day(0)}").json()
        assert d["net_carbs"] is True
        left = d["remaining"]
        assert left["carb_g"] - left["fiber_g"] == d["target"]["carb_g"] - 40
        client.patch(f"/api/log/{entry}", json={"grams": 50})
        assert client.get(f"/api/days/{day(0)}").json()["consumed"]["fiber_g"] == 10

    def test_the_solver_fills_net_carbs(self, client: TestClient) -> None:
        food = add_food(client)
        client.put("/api/pantry", json={"food_id": food["id"]})
        client.patch("/api/me/preferences", json={"net_carbs": True})
        body = {"food_ids": [food["id"]], "target": {"protein_g": 12, "carb_g": 40, "fat_g": 8}}
        s = client.post("/api/solver", json=body).json()
        assert s["portions"][0]["grams"] == pytest.approx(100, abs=3)  # 40 g net carbs


class TestCustomTargets:
    def test_custom_targets_hold_every_day(self, client: TestClient) -> None:
        r = client.put(
            "/api/me/targets", json={"mode": "custom", "protein_g": 180, "carb_g": 200, "fat_g": 60}
        )
        assert r.status_code == 200, r.text
        assert r.json()["profile"]["target_mode"] == "custom"
        for offset in (0, 1, 3):
            t = client.get(f"/api/days/{day(offset)}").json()["target"]
            assert (t["kcal"], t["protein_g"], t["carb_g"], t["fat_g"]) == (2060, 180, 200, 60)

        # Editing the profile doesn't replace them, and no check-in suggests a change.
        body = {k: v for k, v in PROFILE.items() if k != "weight_kg"} | {"activity": "high"}
        client.put("/api/me/profile", json=body)
        assert client.get(f"/api/days/{day(0)}").json()["target"]["kcal"] == 2060
        fill(client)
        assert client.get("/api/checkin").json()["due"] is False
        assert client.post("/api/checkin", json={"accept": True}).status_code == 409

    def test_back_to_calculated(self, client: TestClient) -> None:
        calculated = client.get(f"/api/days/{day(0)}").json()["target"]["kcal"]
        body = {"mode": "custom", "protein_g": 150, "carb_g": 150, "fat_g": 50}
        client.put("/api/me/targets", json=body)
        r = client.put("/api/me/targets", json={"mode": "auto"})
        assert r.json()["profile"]["target_mode"] == "auto"
        assert client.get(f"/api/days/{day(0)}").json()["target"]["kcal"] == calculated

    @pytest.mark.parametrize(
        "body",
        [
            {"mode": "custom", "protein_g": 150},
            {"mode": "custom", "protein_g": 20, "carb_g": 20, "fat_g": 5},  # 205 kcal
            {"mode": "custom", "protein_g": -1, "carb_g": 200, "fat_g": 60},
        ],
    )
    def test_rejects_incomplete_or_unsafe_targets(
        self, client: TestClient, body: dict[str, object]
    ) -> None:
        assert client.put("/api/me/targets", json=body).status_code == 422


class TestSupplements:
    def test_check_off_each_day(self, client: TestClient) -> None:
        creatine = client.post(
            "/api/supplements", json={"name": " Creatine ", "dose": "5 g"}
        ).json()
        vitamin = client.post("/api/supplements", json={"name": "Vitamin D"}).json()
        assert (creatine["name"], creatine["dose"], vitamin["dose"]) == ("Creatine", "5 g", None)

        url = f"/api/supplements/{creatine['id']}/taken/{day(0)}"
        assert client.put(url).status_code == 204
        assert client.put(url).status_code == 204  # sent twice from the offline queue
        today = client.get("/api/supplements", params={"date": day(0)}).json()
        assert [(s["name"], s["taken"]) for s in today] == [
            ("Creatine", True),
            ("Vitamin D", False),
        ]
        yesterday = client.get("/api/supplements", params={"date": day(-1)}).json()
        assert not any(s["taken"] for s in yesterday)

        assert client.delete(url).status_code == 204
        assert client.delete(url).status_code == 204
        assert not client.get("/api/supplements", params={"date": day(0)}).json()[0]["taken"]

    def test_edit_and_remove(self, client: TestClient) -> None:
        s = client.post("/api/supplements", json={"name": "Fish oil"}).json()
        r = client.put(f"/api/supplements/{s['id']}", json={"name": "Omega-3", "dose": "2 caps"})
        assert (r.json()["name"], r.json()["dose"]) == ("Omega-3", "2 caps")
        client.put(f"/api/supplements/{s['id']}/taken/{day(0)}")
        assert client.delete(f"/api/supplements/{s['id']}").status_code == 204
        assert client.get("/api/supplements", params={"date": day(0)}).json() == []
        assert client.post("/api/supplements", json={"name": ""}).status_code == 422

    def test_private(self, client: TestClient) -> None:
        s = client.post("/api/supplements", json={"name": "Magnesium"}).json()
        client.post(
            "/api/auth/register",
            json={"email": "other-supp@example.com", "password": "correct horse"}
            | {"signup_code": "let-me-in"},
        )
        client.put("/api/me/profile", json=PROFILE)
        assert client.get("/api/supplements", params={"date": day(0)}).json() == []
        assert client.put(f"/api/supplements/{s['id']}/taken/{day(0)}").status_code == 404
        assert client.delete(f"/api/supplements/{s['id']}").status_code == 404
        assert client.put(f"/api/supplements/{s['id']}", json={"name": "x"}).status_code == 404


def test_quick_add_still_works_with_net_carbs(client: TestClient) -> None:
    client.patch("/api/me/preferences", json={"net_carbs": True})
    quick(client, 400, carb_g=30)
    consumed = client.get(f"/api/days/{day(0)}").json()["consumed"]
    assert (consumed["carb_g"], consumed["fiber_g"]) == (30, 0)


class TestLongTail:
    """Store brands and small bakeries: found by their words, ranked by meaning like the rest."""

    @pytest.fixture(autouse=True)
    def foods(self) -> None:
        from app.core.db import SessionLocal
        from app.models.tables import Food
        from app.services.text import tokens
        from tests.integration.conftest import fake_vector

        rows = [
            ("Bread, rye", None, False, 259),
            ("Bread, pumpernickel", None, False, 250),
            ("Lavash Bread", "Ahold", True, 270),
            ("Whole Wheat Lavash Bread", "Kermanig", True, 260),
            *[(f"Sandwich Bread No. {i}", f"Bakery {i}", True, 250) for i in range(60)],
        ]
        with SessionLocal() as db:
            if db.query(Food).filter(Food.brand == "Kermanig").count():
                return
            for description, brand, long_tail, kcal in rows:
                words = " ".join(tokens(f"{brand or ''} {description}"))
                db.add(
                    Food(
                        description=description,
                        brand=brand,
                        source="branded" if brand else "sr_legacy",
                        category="Breads & Buns",
                        kcal=kcal,
                        protein_g=9,
                        carb_g=48,
                        fat_g=3,
                        search_text=words,
                        embedding=fake_vector(words),
                        long_tail=long_tail,
                    )
                )
            db.commit()

    def test_a_long_tail_product_outranks_a_generic_cousin(self, client: TestClient) -> None:
        hits = client.get("/api/foods/search", params={"q": "lavash bread"}).json()
        names = [h["description"] for h in hits]
        assert "Whole Wheat Lavash Bread" in names
        lavash = [i for i, n in enumerate(names) if "Lavash" in n]
        assert max(lavash) < names.index("Bread, rye")
        brands = {
            h["brand"] for h in client.get("/api/foods/search", params={"q": "lavash"}).json()
        }
        assert {"Ahold", "Kermanig"} <= brands

    def test_a_common_word_keeps_generic_foods_first(self, client: TestClient) -> None:
        hits = client.get("/api/foods/search", params={"q": "bread"}).json()
        assert hits[0]["source"] == "sr_legacy"
        assert sum(h["source"] == "branded" for h in hits) <= len(hits) - 2
