"""Create (or reset) a demo account with nine weeks of simulated data.

    python -m app.scripts.seed_demo
    -> demo@example.com / demo-password

The simulated person's true expenditure is 2,740 kcal, so you can watch the adaptive TDEE find it.
"""

import random
import uuid
from datetime import date, datetime, time, timedelta
from pathlib import Path

from sqlalchemy import delete, select

from app.core.auth import hash_password
from app.core.config import get_settings
from app.core.db import SessionLocal, engine
from app.models.schemas import ProfileIn
from app.models.tables import Food, LogEntry, PantryItem, Target, User
from app.services import macro_solver
from app.services.ledger import Ledger, insert_entries, save_profile, save_weight
from app.services.nutrition import KCAL_PER_KG, split_macros
from app.services.resolver import macros_of, per_100g

EMAIL, PASSWORD = "demo@example.com", "demo-password"
TRUE_TDEE, DAYS, START_KG = 2740.0, 63, 88.4

OATS = "Cereals, oats, regular and quick, not fortified, dry"
WHEY = "Beverages, Protein powder whey based"
BANANA = "Bananas, raw"
CHICKEN = "Chicken, broilers or fryers, breast, meat only, cooked, roasted"
RICE = "Rice, white, long-grain, regular, enriched, cooked"
BROCCOLI = "Broccoli, cooked, boiled, drained, without salt"
OIL = "Oil, olive, salad or cooking"
YOGURT = "Yogurt, Greek, plain, nonfat"
ALMONDS = "Nuts, almonds"
SALMON = "Fish, salmon, Atlantic, farmed, cooked, dry heat"
POTATO = "Sweet potato, cooked, baked in skin, flesh, without salt"
PB = "Peanut butter, smooth style, with salt"
PIZZA = 'Fast Food, Pizza Chain, 14" pizza, cheese topping, regular crust'
BEER = "Alcoholic beverage, beer, regular, all"
EGG = "Egg, whole, cooked, scrambled"
BREAD = "Bread, whole-wheat, commercially prepared"
PANTRY = [CHICKEN, RICE, WHEY, YOGURT, PB, OATS, OIL]

Plan = list[tuple[str, float, str, float]]  # food, grams, meal, hour


def menu(day: date, rng: random.Random) -> Plan:
    friday = day.weekday() == 4
    breakfast: Plan = (
        [(OATS, 60, "breakfast", 8), (WHEY, 31, "breakfast", 8), (BANANA, 118, "breakfast", 8)]
        if rng.random() < 0.6
        else [(EGG, 150, "breakfast", 8.5), (BREAD, 64, "breakfast", 8.5)]
    )
    lunch: Plan = [(CHICKEN, 180, "lunch", 12.75), (BROCCOLI, 150, "lunch", 12.75)]
    if not friday:
        lunch.append((RICE, 250, "lunch", 12.75))
    snack: Plan = [(YOGURT, 200, "snack", 16), (ALMONDS, 25, "snack", 16)]
    if friday:
        return [*breakfast, *lunch, *snack, (PIZZA, 560, "dinner", 20), (BEER, 712, "dinner", 20.5)]
    dinner: Plan = [
        (SALMON if rng.random() < 0.4 else CHICKEN, 170, "dinner", 19),
        (POTATO if rng.random() < 0.5 else RICE, 260, "dinner", 19),
        (OIL, 13.5, "dinner", 19),
    ]
    if rng.random() < 0.4:
        dinner.append((PB, 24, "snack", 21))
    return [*breakfast, *lunch, *snack, *dinner]


def main() -> None:
    if get_settings().production or engine.url.host not in (None, "localhost", "127.0.0.1"):
        raise SystemExit("Refusing: the demo password is public, so this only runs locally.")
    rng = random.Random(11)
    with SessionLocal() as db:
        db.execute(delete(User).where(User.email == EMAIL))
        user = User(email=EMAIL, password_hash=hash_password(PASSWORD))
        db.add(user)
        db.commit()

        names = {n for d in range(40) for n, *_ in menu(date(2026, 1, 1) + timedelta(d), rng)}
        foods = {
            f.description: f
            for f in db.scalars(
                select(Food).where(Food.description.in_(names | set(PANTRY)), Food.brand.is_(None))
            )
        }
        if missing := (names | set(PANTRY)) - set(foods):
            raise SystemExit(f"Run ingest_usda first. Missing: {sorted(missing)}")

        today = datetime.now().astimezone().date()
        local = datetime.now().astimezone().tzinfo
        save_profile(
            db,
            user,
            ProfileIn(
                sex="male",
                birth_date=date(1993, 4, 12),
                height_cm=181,
                activity="moderate",
                goal="cut",
                target_rate_pct=-0.6,
                goal_weight_kg=80,
                protein_per_kg=2.0,
                training_days=[0, 1, 3, 5],
                units="metric",
                timezone=_iana(),
                weight_kg=START_KG,
            ),
        )
        macros = split_macros(2350, START_KG, 2.0)
        db.execute(delete(Target).where(Target.user_id == user.id))
        db.add(
            Target(
                user_id=user.id,
                effective_from=today - timedelta(days=DAYS),
                kcal=macros.kcal,
                protein_g=macros.protein_g,
                carb_g=macros.carb_g,
                fat_g=macros.fat_g,
                source="profile",
            )
        )

        kg, water, rows = START_KG, 0.0, []
        for i in range(DAYS, -1, -1):
            day = today - timedelta(days=i)
            water = 0.5 * water + rng.gauss(0, 0.35) + (0.9 if day.weekday() == 5 else 0)
            if rng.random() > 0.15 or i == 0:
                save_weight(db, user, day, round(kg + water, 1))
            eaten = 0.0
            for name, grams, meal, hour in menu(day, rng):
                if i == 0 and hour > 13:
                    continue
                food = foods[name]
                grams = round(grams * rng.uniform(0.9, 1.1), 1)
                m = macros_of(food, grams)
                eaten += m.kcal
                at = datetime.combine(day, time(int(hour), int(hour % 1 * 60)), tzinfo=local)
                rows.append(
                    {
                        "id": uuid.UUID(int=rng.getrandbits(128), version=4),
                        "user_id": user.id,
                        "food_id": food.id,
                        "date": day,
                        "logged_at": at,
                        "meal": meal,
                        "description": food.description,
                        "grams": grams,
                        "kcal": m.kcal,
                        "protein_g": m.protein_g,
                        "carb_g": m.carb_g,
                        "fat_g": m.fat_g,
                        "source": "search",
                    }
                )
            kg += (eaten - TRUE_TDEE) / KCAL_PER_KG
        db.execute(delete(LogEntry).where(LogEntry.user_id == user.id))
        insert_entries(db, rows)
        for name in PANTRY:
            low, high = macro_solver.default_bounds(per_100g(foods[name]))
            db.add(PantryItem(user_id=user.id, food_id=foods[name].id, min_g=low, max_g=high))
        db.commit()

        estimate = Ledger.of(db, user).tdee()
        print(f"Signed up {EMAIL} / {PASSWORD}")
        print(
            f"True TDEE {TRUE_TDEE:.0f}, estimated {estimate.tdee:.0f} +/- {estimate.sd:.0f} kcal"
        )


def _iana() -> str:
    """The system timezone's IANA name (macOS and Linux keep it in the localtime link)."""
    target = str(Path("/etc/localtime").resolve())
    return target.split("zoneinfo/")[-1] if "zoneinfo/" in target else "UTC"


if __name__ == "__main__":
    main()
