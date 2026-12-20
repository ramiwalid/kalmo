from fastapi import APIRouter, HTTPException

from app.api.foods import visible_foods
from app.core.auth import DB, CurrentUser
from app.models.schemas import PantryIn, PantryOut, SolveIn, SolveOut
from app.models.tables import PantryItem
from app.services import macro_solver, nutrition, pantry
from app.services.ledger import Ledger
from app.services.resolver import per_100g

router = APIRouter(tags=["solver"])


@router.get("/pantry")
def get_pantry(user: CurrentUser, db: DB) -> list[PantryOut]:
    return [PantryOut.model_validate(p) for p in pantry.items(db, user.id)]


@router.put("/pantry")
def put_pantry_item(data: PantryIn, user: CurrentUser, db: DB) -> PantryOut:
    food = visible_foods(db, user, [data.food_id])[data.food_id]
    low, high = macro_solver.default_bounds(per_100g(food))
    low = data.min_g if data.min_g is not None else low
    high = data.max_g if data.max_g is not None else high
    if low > high:
        raise HTTPException(422, "The minimum portion is larger than the maximum")
    item = db.merge(PantryItem(user_id=user.id, food_id=food.id, min_g=low, max_g=high))
    db.commit()
    db.refresh(item)
    return PantryOut.model_validate(item)


@router.delete("/pantry/{food_id}", status_code=204)
def delete_pantry_item(food_id: int, user: CurrentUser, db: DB) -> None:
    item = db.get(PantryItem, (user.id, food_id))
    if item is None:
        raise HTTPException(404, "That food isn't in your pantry")
    db.delete(item)
    db.commit()


@router.post("/solver")
def solve(data: SolveIn, user: CurrentUser, db: DB) -> SolveOut:
    foods = visible_foods(db, user, data.food_ids)
    ledger = Ledger.of(db, user)
    if data.target:
        # Typed in as the user counts carbs, so with net carbs on these are already net.
        t = data.target
        target = nutrition.from_grams(t.protein_g, t.carb_g, t.fat_g)
    else:
        target = ledger.day_target(ledger.today) - ledger.day_consumed(ledger.today)
    try:
        return pantry.solve(
            db,
            user.id,
            [foods[i] for i in dict.fromkeys(data.food_ids)],
            set(data.required_ids),
            target,
            net_carbs=ledger.profile.net_carbs,
        )
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
