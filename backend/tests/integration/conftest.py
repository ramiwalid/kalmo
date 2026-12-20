import hashlib
from collections.abc import Iterable, Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from alembic import command
from app.core.db import SessionLocal, engine
from app.models.tables import Food, FoodPortion
from app.services import embeddings, food_search, spelling
from app.services.text import prep_state, tokens


def fake_vector(value: str) -> np.ndarray:
    """Bag of hashed words: deterministic, and no model download in tests."""
    v = np.full(384, 1e-3)
    for word in tokens(value):
        v[int(hashlib.md5(word.encode()).hexdigest(), 16) % 384] += 1
    return v / np.linalg.norm(v)


# description, category, source, brand, kcal, protein, carb, fat, portions
FOODS = [
    (
        "Chicken, broilers or fryers, breast, meat only, cooked, roasted",
        "Poultry Products",
        "sr_legacy",
        None,
        165,
        31,
        0,
        3.6,
        [("breast, bone and skin removed", 172)],
    ),
    (
        "Chicken, broiler or fryers, breast, skinless, boneless, meat only, raw",
        "Poultry Products",
        "sr_legacy",
        None,
        120,
        22.5,
        0,
        2.6,
        [],
    ),
    (
        "Rice, white, long-grain, regular, enriched, cooked",
        "Cereal Grains and Pasta",
        "sr_legacy",
        None,
        130,
        2.7,
        28.2,
        0.3,
        [("cup", 158)],
    ),
    (
        "Rice, white, long-grain, regular, raw, enriched",
        "Cereal Grains and Pasta",
        "sr_legacy",
        None,
        365,
        7.1,
        80,
        0.7,
        [("cup", 185)],
    ),
    (
        "Oil, olive, salad or cooking",
        "Fats and Oils",
        "sr_legacy",
        None,
        884,
        0,
        0,
        100,
        [("tablespoon", 13.5)],
    ),
    (
        "Egg, whole, raw, fresh",
        "Dairy and Egg Products",
        "sr_legacy",
        None,
        143,
        12.6,
        0.7,
        9.5,
        [("large", 50), ("medium", 44)],
    ),
    (
        "Bananas, raw",
        "Fruits and Fruit Juices",
        "sr_legacy",
        None,
        89,
        1.1,
        22.8,
        0.3,
        [('medium (7" to 7-7/8" long)', 118)],
    ),
    ("Beverages, Protein powder whey based", "Beverages", "sr_legacy", None, 352, 78, 6.3, 1.6, []),
    (
        "Peanut butter, smooth style, with salt",
        "Legumes and Legume Products",
        "sr_legacy",
        None,
        598,
        22.2,
        22.3,
        51.4,
        [("tbsp", 16)],
    ),
    (
        "Yogurt, Greek, plain, nonfat",
        "Dairy and Egg Products",
        "sr_legacy",
        None,
        59,
        10.2,
        3.6,
        0.4,
        [("container", 170)],
    ),
    (
        "Protein Bar, Chocolate Chip",
        "Snack, Energy & Granola Bars",
        "branded",
        "Quest",
        350,
        35,
        37,
        13,
        [("serving (1 bar)", 60), ("bar", 60)],
    ),
    (
        "Broccoli, raw",
        "Vegetables and Vegetable Products",
        "sr_legacy",
        None,
        34,
        2.8,
        6.6,
        0.4,
        [("cup chopped", 91)],
    ),
]


@pytest.fixture(scope="session", autouse=True)
def database() -> Iterator[None]:
    if "fitness_test" not in str(engine.url) and "test" not in str(engine.url.database):
        pytest.exit("Refusing to run integration tests outside a test database")
    try:
        engine.connect().close()
    except OperationalError:
        pytest.skip("No test database. Create it with: createdb fitness_test")
    command.upgrade(Config(str(Path(__file__).parents[2] / "alembic.ini")), "head")
    with SessionLocal() as db:
        db.execute(text("TRUNCATE users, foods RESTART IDENTITY CASCADE"))
        for d, cat, source, brand, kcal, p, c, f, portions in FOODS:
            words = " ".join(tokens(f"{brand or ''} {d}"))
            db.add(
                Food(
                    description=d,
                    category=cat,
                    source=source,
                    brand=brand,
                    kcal=kcal,
                    protein_g=p,
                    carb_g=c,
                    fat_g=f,
                    search_text=words,
                    embedding=fake_vector(words),
                    prep_state=prep_state(d),
                    portions=[
                        FoodPortion(seq=i, label=label, grams=g)
                        for i, (label, g) in enumerate(portions)
                    ],
                )
            )
        db.commit()
        db.execute(text("REFRESH MATERIALIZED VIEW food_words"))
        db.commit()
    yield


@pytest.fixture(autouse=True)
def offline_embeddings(monkeypatch: pytest.MonkeyPatch) -> None:
    def many(texts: Iterable[str]) -> Iterator[np.ndarray]:
        return (fake_vector(t) for t in texts)

    monkeypatch.setattr(embeddings, "embed_query", fake_vector)
    monkeypatch.setattr(food_search, "embed_query", fake_vector)
    monkeypatch.setattr("app.api.foods.embed_documents", many)
    monkeypatch.setattr("app.services.barcodes.embed_documents", many)
    spelling._vocabulary.clear()


@pytest.fixture(autouse=True)
def fresh_limits(database: None) -> None:
    with SessionLocal() as db:
        db.execute(text("TRUNCATE rate_limits"))
        db.commit()


_count = 0


@pytest.fixture
def client(offline_embeddings: None) -> Iterator[TestClient]:
    """Signed in, with a cutting profile: 85 kg, male, rest days Tue/Thu/Sat/Sun."""
    global _count
    _count += 1
    from app.main import app

    with TestClient(app) as c:
        r = c.post(
            "/api/auth/register",
            json={
                "email": f"u{_count}@example.com",
                "password": "correct horse",
                "signup_code": "let-me-in",
            },
        )
        assert r.status_code == 201, r.text
        r = c.put("/api/me/profile", json=PROFILE)
        assert r.status_code == 200, r.text
        yield c


PROFILE = {
    "sex": "male",
    "birth_date": "1992-05-01",
    "height_cm": 180,
    "activity": "moderate",
    "goal": "cut",
    "target_rate_pct": -0.7,
    "goal_weight_kg": 78,
    "protein_per_kg": 2.0,
    "training_days": [0, 2, 4],
    "units": "metric",
    "timezone": "UTC",
    "weight_kg": 85,
}


def today() -> date:
    return datetime.now(UTC).date()


def day(offset: int) -> str:
    return (today() + timedelta(days=offset)).isoformat()
