"""Runs the macro solver on a user's foods."""

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.schemas import FoodOut, MacrosOut, SolvedPortion, SolveOut
from app.models.tables import Food, PantryItem
from app.services import macro_solver
from app.services.nutrition import Macros
from app.services.resolver import per_100g


def items(db: Session, user_id: int) -> list[PantryItem]:
    rows = db.scalars(select(PantryItem).where(PantryItem.user_id == user_id))
    return sorted(rows, key=lambda p: p.food.description)


def solve(
    db: Session,
    user_id: int,
    foods: Sequence[Food],
    required: set[int],
    target: Macros,
    net_carbs: bool = False,
) -> SolveOut:
    """With `net_carbs`, the carb target is net and each food counts its carbs without fibre."""
    limits = {p.food_id: (p.min_g, p.max_g) for p in items(db, user_id)}
    by_id = {f.id: f for f in foods}
    inputs = []
    for f in foods:
        per_100 = per_100g(f).net() if net_carbs else per_100g(f)
        low, high = limits.get(f.id) or macro_solver.default_bounds(per_100)
        inputs.append(
            macro_solver.SolverFood(f.id, f.description, per_100, low, high, f.id in required)
        )
    result = macro_solver.solve(inputs, target.net() if net_carbs else target)
    return SolveOut(
        status=result.status,
        portions=[
            SolvedPortion(
                food=FoodOut.model_validate(by_id[p.key]),
                grams=p.grams,
                macros=MacrosOut.of(p.macros),
            )
            for p in sorted(result.portions, key=lambda p: -p.macros.kcal)
        ],
        total=MacrosOut.of(result.total),
        target=MacrosOut.of(result.target),
        miss=MacrosOut.of(result.miss),
        notes=result.notes,
    )
