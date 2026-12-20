import datetime as dt
import uuid

from fastapi import APIRouter, HTTPException
from sqlalchemy.orm import Session

from app.api.foods import visible_foods
from app.core.auth import DB, CurrentUser
from app.models.schemas import DayOut, LogIn, LogPatch, QuickAddIn
from app.models.tables import LogEntry, User
from app.services.ledger import Ledger, insert_entries
from app.services.resolver import macros_of

router = APIRouter(tags=["log"])


def _own(db: Session, user: User, entry_id: uuid.UUID) -> LogEntry:
    entry = db.get(LogEntry, entry_id)
    if entry is None or entry.user_id != user.id:
        raise HTTPException(404, "Entry not found")
    return entry


@router.get("/days/{day}")
def get_day(day: dt.date, user: CurrentUser, db: DB) -> DayOut:
    return Ledger.of(db, user).day(day)


@router.post("/log", status_code=201)
def add_entries(items: list[LogIn], user: CurrentUser, db: DB) -> list[uuid.UUID]:
    """Log foods. Macros are computed here from the food row, never taken from the client."""
    if not 1 <= len(items) <= 50:
        raise HTTPException(422, "Send between 1 and 50 items")
    ledger = Ledger.of(db, user)
    foods = visible_foods(db, user, [i.food_id for i in items])
    rows = []
    for item in items:
        food = foods[item.food_id]
        m = macros_of(food, item.grams)
        name = food.description
        if food.brand and food.brand.lower() not in name.lower():
            name = f"{food.brand} {name}"
        rows.append(
            {
                "id": item.id,
                "user_id": user.id,
                "food_id": food.id,
                "date": item.date,
                "logged_at": item.logged_at or dt.datetime.now(dt.UTC),
                "meal": item.meal,
                "description": name,
                "grams": item.grams,
                "kcal": m.kcal,
                "protein_g": m.protein_g,
                "carb_g": m.carb_g,
                "fat_g": m.fat_g,
                "fiber_g": m.fiber_g,
                "source": item.source,
            }
        )
    stored = insert_entries(db, rows)
    db.commit()
    ledger.log_changed(i.date for i in items)
    return stored


@router.post("/log/quick", status_code=201)
def quick_add(item: QuickAddIn, user: CurrentUser, db: DB) -> list[uuid.UUID]:
    ledger = Ledger.of(db, user)
    row = item.model_dump() | {
        "user_id": user.id,
        "food_id": None,
        "grams": None,
        "fiber_g": 0.0,
        "source": "quick",
        "logged_at": item.logged_at or dt.datetime.now(dt.UTC),
    }
    stored = insert_entries(db, [row])
    db.commit()
    ledger.log_changed([item.date])
    return stored


@router.patch("/log/{entry_id}", status_code=204)
def edit_entry(entry_id: uuid.UUID, data: LogPatch, user: CurrentUser, db: DB) -> None:
    entry = _own(db, user, entry_id)
    if data.meal:
        entry.meal = data.meal
    if data.grams:
        if not entry.grams:
            raise HTTPException(422, "A quick-add entry has no weight to change")
        # Scale the snapshot, so the entry keeps the nutrition it was logged with.
        k = data.grams / entry.grams
        entry.grams = data.grams
        entry.kcal *= k
        entry.protein_g *= k
        entry.carb_g *= k
        entry.fat_g *= k
        entry.fiber_g *= k
    db.commit()
    Ledger.of(db, user).log_changed([entry.date])


@router.delete("/log/{entry_id}", status_code=204)
def delete_entry(entry_id: uuid.UUID, user: CurrentUser, db: DB) -> None:
    entry = _own(db, user, entry_id)
    day = entry.date
    db.delete(entry)
    db.commit()
    Ledger.of(db, user).log_changed([day])
