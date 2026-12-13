from datetime import date

import pytest

from app.services import nutrition as n


def test_split_macros_adds_up() -> None:
    m = n.split_macros(2200, 80, 2.0)
    assert m.protein_g == 160
    assert 4 * m.protein_g + 4 * m.carb_g + 9 * m.fat_g == pytest.approx(2200, abs=10)


def test_split_never_goes_negative_at_low_calories() -> None:
    m = n.split_macros(1200, 130, 2.4)
    assert min(m.protein_g, m.carb_g, m.fat_g) >= 0
    assert 4 * m.protein_g + 4 * m.carb_g + 9 * m.fat_g == pytest.approx(1200, abs=10)


def test_shift_takes_carbs_before_fat_and_keeps_protein() -> None:
    base = n.Macros(2200, 160, 250, 62)
    s = n.shift_kcal(base, -200, 80)
    assert (s.protein_g, s.carb_g, s.fat_g) == (160, 200, 62)
    low = n.shift_kcal(n.Macros(1600, 160, 20, 70), -200, 80)
    assert (low.carb_g, low.protein_g) == (0, 160) and low.fat_g < 70


def test_target_respects_floor() -> None:
    assert n.target_kcal(1500, 60, -1.0, "female") == 1200
    assert n.target_kcal(2600, 85, -0.7, "male") == pytest.approx(1950, abs=10)


def test_formula_tdee_and_age() -> None:
    assert n.age_on(date(1990, 6, 15), date(2026, 6, 14)) == 35
    assert n.formula_tdee("male", 80, 180, 30, "moderate") == pytest.approx(2759, abs=1)


def test_days_to_goal() -> None:
    assert n.days_to_goal(85, 80, -500) == 77
    assert n.days_to_goal(85, 80, 300) is None
    assert n.days_to_goal(85, None, -500) is None
    assert n.days_to_goal(80, 80, -500) == 0
