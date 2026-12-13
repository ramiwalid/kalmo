from datetime import date, timedelta

import pytest

from app.services import rebalancer as r

MON = date(2026, 3, 2)


def week(
    training: tuple[int, ...] = (1, 3, 5), base: float = 2200, existing: float = 0
) -> list[r.DayBudget]:
    days = [MON + timedelta(days=i) for i in range(1, 7)]
    return [r.DayBudget(d, base, existing, d.weekday() in training) for d in days]


def options(surplus: float, days: list[r.DayBudget], **kw: float | None) -> dict[str, r.Option]:
    args: dict[str, float | None] = {
        "floor_kcal": 1500,
        "weight_kg": 85,
        "goal_kg": 80,
        "daily_balance": -500,
    } | kw
    return {o.strategy: o for o in r.recovery_options(surplus, days, **args)}  # type: ignore[arg-type]


def test_even_spread_recovers_everything() -> None:
    o = options(600, week())[r.EVEN]
    assert [d.delta_kcal for d in o.days] == [-100] * 6
    assert (o.recovered_kcal, o.residual_kcal) == (600, 0)
    assert o.goal_days_after == o.goal_days_before


def test_rest_day_pull_leaves_training_days_alone() -> None:
    o = options(600, week())[r.REST]
    assert all(d.delta_kcal == 0 for d in o.days if d.is_training)
    assert sum(d.delta_kcal for d in o.days) == -600


def test_absorb_moves_the_goal_date() -> None:
    o = options(1000, week())[r.ABSORB]
    assert o.days == []
    assert o.goal_days_before == 77 and o.goal_days_after == 79


def test_surplus_on_a_bulk_brings_the_goal_closer() -> None:
    o = options(1000, week(), goal_kg=90, daily_balance=250)[r.ABSORB]
    assert o.goal_days_before is not None and o.goal_days_after == o.goal_days_before - 4


def test_huge_surplus_is_capped_and_the_rest_is_absorbed() -> None:
    o = options(5000, week())[r.EVEN]
    assert all(d.delta_kcal >= -0.15 * 2200 - 1 for d in o.days)
    assert o.residual_kcal == pytest.approx(5000 - 6 * 330, abs=3)
    assert o.goal_days_after is not None and o.goal_days_before is not None
    assert o.goal_days_after > o.goal_days_before


def test_never_trims_below_the_calorie_floor() -> None:
    o = options(1500, week(base=1600))[r.EVEN]
    assert all(d.new_kcal >= 1500 for d in o.days)


def test_days_already_at_the_floor_make_trimming_unavailable() -> None:
    o = options(400, week(base=1500))
    assert not o[r.EVEN].available and not o[r.REST].available
    assert o[r.ABSORB].available


def test_stacked_plans_share_one_daily_cap() -> None:
    o = options(1200, week(existing=-200))[r.EVEN]
    assert all(-200 + d.delta_kcal >= -0.15 * 2200 - 1 for d in o.days)


def test_no_rest_days_left() -> None:
    o = options(500, week(training=tuple(range(7))))[r.REST]
    assert not o.available and o.reason and "rest days" in o.reason


def test_small_overshoot_is_ignored_and_no_goal_is_fine() -> None:
    assert (
        r.recovery_options(
            40, week(), floor_kcal=1500, weight_kg=85, goal_kg=None, daily_balance=-500
        )
        == []
    )
    assert options(500, week(), goal_kg=None)[r.ABSORB].goal_days_after is None


class TestRollingBudget:
    base = {MON + timedelta(days=i): 2000.0 for i in range(-6, 1)}

    def test_unlogged_days_are_not_counted_as_fasting(self) -> None:
        b = r.rolling_budget({MON - timedelta(days=1): 2000}, self.base, MON)
        assert (b.balance_kcal, b.logged_days, b.status) == (0, 1, "on_track")

    def test_unfinished_today_does_not_look_under(self) -> None:
        b = r.rolling_budget({MON: 300, MON - timedelta(days=1): 2000}, self.base, MON)
        assert b.balance_kcal == 0

    def test_trimmed_days_pay_back_an_overshoot(self) -> None:
        eaten = {MON - timedelta(days=4): 2600.0} | {
            MON - timedelta(days=i): 1800.0 for i in (1, 2, 3)
        }
        assert r.rolling_budget(eaten, self.base, MON).balance_kcal == 0

    def test_over(self) -> None:
        assert r.rolling_budget({MON: 2900}, self.base, MON).status == "over"
