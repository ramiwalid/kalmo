"""Macro Tetris: exact gram weights that hit the remaining macros.

A portion is either absent or at least `min_g`, which a plain LP can't express, so this is a
mixed-integer LP (`scipy.optimize.milp`, HiGHS). For each food i:

    grams_i = STEP * n_i        n_i integer, so the answer needs no rounding afterwards
    min_i * y_i <= grams_i <= max_i * y_i      y_i in {0, 1}: is the food used?

and for each macro m, the miss is split into slack inside the +/-2 g tolerance (cheap) and
slack beyond it (expensive):  sum(a_mi * grams_i) + under_m - over_m = target_m.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

from app.services.nutrition import Macros

TOLERANCE_G = 2.0
STEP_G = 1.0
MAX_FOODS = 12
_IN_TOL_COST, _MISS_COST, _FOOD_COST = 1.0, 100.0, 0.5
_NAMES = ("protein", "carbs", "fat")


@dataclass(frozen=True)
class SolverFood:
    key: int
    name: str
    per_100g: Macros
    min_g: float
    max_g: float
    required: bool = False


@dataclass(frozen=True)
class Portion:
    key: int
    grams: float
    macros: Macros


@dataclass(frozen=True)
class Solution:
    status: str  # exact | closest | nothing_to_solve
    portions: list[Portion]
    total: Macros
    target: Macros
    miss: Macros  # total - target
    notes: list[str]


def default_bounds(per_100g: Macros) -> tuple[float, float]:
    """Realistic portion range from energy density: oils small, vegetables large."""
    density = per_100g.kcal
    if density >= 700:
        return 5, 30
    if density >= 500:
        return 10, 60
    if density >= 300:
        return 20, 120
    if density >= 80:
        return 50, 350
    return 50, 400


def _solution(
    status: str, foods: Sequence[SolverFood], grams: Sequence[float], target: Macros
) -> Solution:
    portions = [
        Portion(f.key, float(g), f.per_100g.scaled(g / 100))
        for f, g in zip(foods, grams, strict=True)
        if g > 0
    ]
    total = sum((p.macros for p in portions), Macros())
    return Solution(status, portions, total, target, total - target, [])


def solve(foods: Sequence[SolverFood], target: Macros) -> Solution:
    if len(foods) > MAX_FOODS:
        raise ValueError(f"Pick at most {MAX_FOODS} foods")
    for f in foods:
        if not 0 <= f.min_g <= f.max_g or f.max_g < STEP_G:
            raise ValueError(f"Portion limits for {f.name} are not valid")

    wanted = np.array([target.protein_g, target.carb_g, target.fat_g])
    goal = np.maximum(wanted, 0.0)  # a macro already passed can only be kept near zero
    goal_macros = Macros(target.kcal, *map(float, goal))
    if not foods or (goal.max() <= TOLERANCE_G and not any(f.required for f in foods)):
        return _solution("nothing_to_solve", foods, [0.0] * len(foods), goal_macros)

    n = len(foods)
    # Columns: n_i | y_i | under_tol, over_tol (3 each) | under_miss, over_miss (3 each)
    size = 2 * n + 12
    per_step = np.array(
        [[f.per_100g.protein_g, f.per_100g.carb_g, f.per_100g.fat_g] for f in foods]
    ).T * (STEP_G / 100)

    cost = np.concatenate(
        [np.zeros(n), np.full(n, _FOOD_COST), np.full(6, _IN_TOL_COST), np.full(6, _MISS_COST)]
    )
    balance = np.zeros((3, size))
    balance[:, :n] = per_step
    for m in range(3):
        balance[m, [2 * n + m, 2 * n + 6 + m]] = 1.0
        balance[m, [2 * n + 3 + m, 2 * n + 9 + m]] = -1.0

    link_min, link_max = np.zeros((n, size)), np.zeros((n, size))
    for i, f in enumerate(foods):
        low_steps = max(1.0, np.ceil(f.min_g / STEP_G))
        link_min[i, i], link_min[i, n + i] = 1.0, -low_steps
        link_max[i, i], link_max[i, n + i] = 1.0, -np.floor(f.max_g / STEP_G)

    upper = np.full(size, np.inf)
    upper[n : 2 * n] = 1.0
    upper[2 * n : 2 * n + 6] = TOLERANCE_G
    lower = np.zeros(size)
    lower[n : 2 * n] = [1.0 if f.required else 0.0 for f in foods]
    integrality = np.zeros(size, dtype=np.int64)
    integrality[: 2 * n] = 1

    result = milp(
        cost,
        constraints=[
            LinearConstraint(balance, goal, goal),
            LinearConstraint(link_min, 0, np.inf),
            LinearConstraint(link_max, -np.inf, 0),
        ],
        bounds=Bounds(lower, upper),
        integrality=integrality,
        options={"time_limit": 2.0, "mip_rel_gap": 0.01},
    )
    if result.x is None:  # the slacks make every input feasible, so this is a solver failure
        raise RuntimeError(f"Solver failed: {result.message}")

    grams = np.round(result.x[:n]) * STEP_G
    solution = _solution("closest", foods, list(grams), goal_macros)
    miss = np.array([solution.miss.protein_g, solution.miss.carb_g, solution.miss.fat_g])
    if (np.abs(miss) <= TOLERANCE_G + 1e-6).all():
        return Solution("exact", solution.portions, solution.total, goal_macros, solution.miss, [])
    notes = [
        f"{_NAMES[m].capitalize()} lands {abs(miss[m]):.0f} g "
        + ("under. Add a food that is mostly " + _NAMES[m] if miss[m] < 0 else "over")
        + ("" if miss[m] < 0 else f". These foods can't go lower on {_NAMES[m]}")
        + "."
        for m in range(3)
        if abs(miss[m]) > TOLERANCE_G
    ]
    return Solution("closest", solution.portions, solution.total, goal_macros, solution.miss, notes)
