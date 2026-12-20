from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.auth import DB, CurrentUser
from app.core.ratelimit import barcode_lookups
from app.models.schemas import (
    CustomFoodIn,
    FoodOut,
    MacrosOut,
    MealItemOut,
    SavedMealIn,
    SavedMealOut,
)
from app.models.tables import (
    Food,
    FoodBarcode,
    FoodPortion,
    LogEntry,
    SavedMeal,
    SavedMealItem,
    User,
)
from app.services import barcodes, food_search
from app.services.embeddings import embed_documents
from app.services.nutrition import Macros
from app.services.resolver import macros_of
from app.services.text import tokens

router = APIRouter(tags=["foods"])


def visible_foods(db: Session, user: User, ids: list[int]) -> dict[int, Food]:
    """Foods by id, or 404 if any is missing or belongs to someone else."""
    rows = db.scalars(
        select(Food).where(Food.id.in_(ids), (Food.owner_id.is_(None)) | (Food.owner_id == user.id))
    )
    found = {f.id: f for f in rows}
    if missing := set(ids) - set(found):
        raise HTTPException(404, f"Food {min(missing)} doesn't exist")
    return found


@router.get("/foods/search")
def search(
    q: Annotated[str, Query(min_length=2, max_length=120)],
    user: CurrentUser,
    db: DB,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> list[FoodOut]:
    hits = food_search.search(db, user.id, q, limit)
    foods = visible_foods(db, user, [h.id for h in hits])
    return [FoodOut.model_validate(foods[h.id]) for h in hits]


@router.get("/foods/recent")
def recent(user: CurrentUser, db: DB) -> list[FoodOut]:
    ids = db.scalars(
        select(LogEntry.food_id)
        .where(LogEntry.user_id == user.id, LogEntry.food_id.is_not(None))
        .group_by(LogEntry.food_id)
        .order_by(func.max(LogEntry.logged_at).desc())
        .limit(20)
    )
    order = [i for i in ids if i is not None]
    foods = visible_foods(db, user, order)
    return [FoodOut.model_validate(foods[i]) for i in order]


@router.get("/foods/barcode/{code}")
def by_barcode(
    code: Annotated[str, Path(pattern=r"^\d{6,14}$")], user: CurrentUser, db: DB
) -> FoodOut:
    """404 means nobody has this product yet: the app then offers to add it from the label."""
    food = barcodes.find(db, user.id, code)
    if food is None:
        # Only codes we don't know reach Open Food Facts; keep one person from hammering it.
        barcode_lookups.require(db, str(user.id), 60, "That's a lot of new barcodes. Wait a bit.")
        try:
            food = barcodes.lookup(db, user.id, code)
        except barcodes.Unavailable as e:
            raise HTTPException(503, "The barcode database isn't answering. Try search.") from e
    if food is None:
        raise HTTPException(404, "This barcode isn't in the database yet")
    return FoodOut.model_validate(food)


@router.post("/foods", status_code=201)
def create_food(data: CustomFoodIn, user: CurrentUser, db: DB) -> FoodOut:
    per_100 = Macros(data.kcal, data.protein_g, data.carb_g, data.fat_g).scaled(
        100 / data.serving_g
    )
    food = Food(
        owner_id=user.id,
        source="custom",
        description=data.description.strip(),
        kcal=per_100.kcal,
        protein_g=per_100.protein_g,
        carb_g=per_100.carb_g,
        fat_g=per_100.fat_g,
        fiber_g=data.fiber_g * 100 / data.serving_g if data.fiber_g is not None else None,
        search_text=" ".join(tokens(data.description)),
        embedding=next(iter(embed_documents([data.description]))),
        portions=[FoodPortion(seq=0, label="serving", grams=data.serving_g)],
    )
    db.add(food)
    if data.barcode:
        db.flush()
        db.add(FoodBarcode(code=barcodes.normalize(data.barcode), food_id=food.id))
    db.commit()
    return FoodOut.model_validate(food)


def _meal_out(meal: SavedMeal) -> SavedMealOut:
    total = sum((macros_of(i.food, i.grams) for i in meal.items), Macros())
    return SavedMealOut(
        id=meal.id,
        name=meal.name,
        items=[MealItemOut.model_validate(i) for i in meal.items],
        total=MacrosOut.of(total),
    )


@router.get("/meals")
def list_meals(user: CurrentUser, db: DB) -> list[SavedMealOut]:
    rows = db.scalars(
        select(SavedMeal).where(SavedMeal.user_id == user.id).order_by(SavedMeal.name)
    )
    return [_meal_out(m) for m in rows]


@router.post("/meals", status_code=201)
def create_meal(data: SavedMealIn, user: CurrentUser, db: DB) -> SavedMealOut:
    foods = visible_foods(db, user, [i.food_id for i in data.items])
    meal = SavedMeal(
        user_id=user.id,
        name=data.name.strip(),
        items=[SavedMealItem(food=foods[i.food_id], grams=i.grams) for i in data.items],
    )
    db.add(meal)
    db.commit()
    return _meal_out(meal)


@router.delete("/meals/{meal_id}", status_code=204)
def delete_meal(meal_id: int, user: CurrentUser, db: DB) -> None:
    meal = db.get(SavedMeal, meal_id)
    if meal is None or meal.user_id != user.id:
        raise HTTPException(404, "Meal not found")
    db.delete(meal)
    db.commit()
