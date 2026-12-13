import time

import pytest

from app.services.macro_solver import MAX_FOODS, TOLERANCE_G, SolverFood, default_bounds, solve
from app.services.nutrition import Macros

CHICKEN = SolverFood(1, "Chicken breast", Macros(165, 31, 0, 3.6), 80, 300)
RICE = SolverFood(2, "Rice, cooked", Macros(130, 2.7, 28.2, 0.3), 50, 400)
WHEY = SolverFood(3, "Whey", Macros(375, 78, 8, 4), 15, 70)
PB = SolverFood(4, "Peanut butter", Macros(598, 22, 22, 51), 10, 60)
YOGURT = SolverFood(5, "Greek yogurt", Macros(59, 10.2, 3.6, 0.4), 100, 350)
OIL = SolverFood(6, "Olive oil", Macros(884, 0, 0, 100), 5, 30)
PANTRY = [CHICKEN, RICE, WHEY, PB, YOGURT]


def target(p: float, c: float, f: float) -> Macros:
    return Macros(4 * p + 4 * c + 9 * f, p, c, f)


@pytest.mark.parametrize(
    "t", [target(60, 70, 18), target(45, 100, 12), target(90, 60, 25), target(30, 30, 15)]
)
def test_hits_reachable_targets_within_tolerance(t: Macros) -> None:
    s = solve(PANTRY, t)
    assert s.status == "exact"
    for got, want in [
        (s.total.protein_g, t.protein_g),
        (s.total.carb_g, t.carb_g),
        (s.total.fat_g, t.fat_g),
    ]:
        assert abs(got - want) <= TOLERANCE_G + 1e-6


def test_portions_are_absent_or_within_bounds_in_whole_grams() -> None:
    by_key = {f.key: f for f in PANTRY}
    for t in [target(60, 70, 18), target(20, 15, 5), target(200, 300, 90)]:
        for p in solve(PANTRY, t).portions:
            assert by_key[p.key].min_g <= p.grams <= by_key[p.key].max_g
            assert p.grams == int(p.grams)


def test_impossible_target_returns_the_closest_answer_and_says_why() -> None:
    s = solve([OIL], target(50, 0, 10))
    assert s.status == "closest"
    assert s.miss.protein_g == pytest.approx(-50)
    assert "Protein" in s.notes[0] and "under" in s.notes[0]


def test_macro_already_exceeded_is_treated_as_zero() -> None:
    s = solve(PANTRY, Macros(300, 50, 20, -12))
    assert s.target.fat_g == 0
    assert s.total.fat_g < 8


def test_nothing_left_to_solve() -> None:
    assert solve(PANTRY, Macros(-200, -5, 0, 1)).status == "nothing_to_solve"
    assert solve([], target(40, 40, 10)).status == "nothing_to_solve"


def test_required_food_is_always_used() -> None:
    oil = SolverFood(6, "Olive oil", OIL.per_100g, 5, 30, required=True)
    s = solve([*PANTRY, oil], target(60, 70, 18))
    assert any(p.key == 6 for p in s.portions)
    assert s.status == "exact"


def test_bad_bounds_and_too_many_foods_are_rejected() -> None:
    with pytest.raises(ValueError, match="limits"):
        solve([SolverFood(1, "x", Macros(100, 10, 10, 2), 200, 100)], target(10, 10, 5))
    with pytest.raises(ValueError, match="at most"):
        solve([CHICKEN] * (MAX_FOODS + 1), target(10, 10, 5))


def test_a_full_pantry_is_fast() -> None:
    foods = [
        SolverFood(i, f"f{i}", Macros(0, 3 + 2.3 * i, 40 - 3.1 * i, 1 + 0.9 * i), 20, 250)
        for i in range(MAX_FOODS)
    ]
    t0 = time.perf_counter()
    solve(foods, target(70, 80, 25))
    assert time.perf_counter() - t0 < 2.5


def test_default_bounds_follow_energy_density() -> None:
    assert default_bounds(OIL.per_100g)[1] < default_bounds(PB.per_100g)[1]
    assert default_bounds(PB.per_100g)[1] < default_bounds(RICE.per_100g)[1]
