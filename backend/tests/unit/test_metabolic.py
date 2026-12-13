import random
import statistics
from datetime import date, timedelta

import pytest

from app.services import metabolic as m
from app.services.nutrition import KCAL_PER_KG

D0 = date(2026, 1, 1)


def simulate(
    days: int,
    intake: float,
    tdee: float,
    start_kg: float = 85.0,
    noise: float = 0.4,
    missed: tuple[int, ...] = (),
    spikes: dict[int, float] | None = None,
    seed: int = 7,
) -> tuple[dict[date, float], dict[date, float], list[float]]:
    rng = random.Random(seed)
    weights, eaten, true = {}, {}, []
    kg = start_kg
    for i in range(days):
        d = D0 + timedelta(days=i)
        true.append(kg)
        if i not in missed:
            weights[d] = kg + rng.gauss(0, noise) + (spikes or {}).get(i, 0.0)
        kcal = intake + rng.gauss(0, 120)
        eaten[d] = kcal
        kg += (kcal - tdee) / KCAL_PER_KG
    return weights, eaten, true


def test_cut_with_missed_weigh_ins_and_water_spike() -> None:
    """The blueprint scenario: 21-day cut, 3 missed weigh-ins, a 2 lb water spike."""
    spike = {10: 0.9, 11: 0.9}
    weights, eaten, true = simulate(21, 2000, 2600, missed=(4, 9, 16), spikes=spike)
    trend = m.trend_weight(weights)

    assert len(trend) == 21  # one point per calendar day, missed ones included
    assert [p.raw_kg is None for p in trend].count(True) == 3
    # The 0.9 kg spike moves the trend by a small fraction of itself.
    assert trend[11].trend_kg - trend[9].trend_kg < 0.35
    assert abs(trend[-1].trend_kg - true[-1]) < 0.4

    est = m.adaptive_tdee(weights, eaten, prior_tdee=2450, today=D0 + timedelta(days=21))
    assert est.status == "adaptive"
    assert abs(est.tdee - 2600) < 200
    assert abs(est.tdee - 2600) < 3 * est.sd


@pytest.mark.parametrize(("intake", "tdee"), [(2000, 2600), (3100, 2750), (2400, 2400)])
def test_tdee_is_unbiased_across_many_runs(intake: float, tdee: float) -> None:
    errors = []
    for seed in range(40):
        weights, eaten, _ = simulate(42, intake, tdee, noise=0.5, seed=seed)
        est = m.adaptive_tdee(weights, eaten, prior_tdee=tdee, today=D0 + timedelta(days=42))
        errors.append(est.tdee - tdee)
    assert abs(statistics.fmean(errors)) < 40
    assert statistics.pstdev(errors) < 150


def test_data_overrides_a_wrong_formula() -> None:
    weights, eaten, _ = simulate(42, 2200, 2900)
    est = m.adaptive_tdee(weights, eaten, prior_tdee=2400, today=D0 + timedelta(days=42))
    assert est.data_weight > 0.75
    assert abs(est.tdee - 2900) < 200


def test_trend_has_no_steady_state_lag() -> None:
    weights = {D0 + timedelta(days=i): 90 - 0.1 * i for i in range(40)}
    assert abs(m.trend_weight(weights)[-1].trend_kg - (90 - 3.9)) < 0.05


def test_half_logged_days_do_not_drag_tdee_down() -> None:
    weights, eaten, _ = simulate(28, 2300, 2300)
    for i in (5, 12, 19):
        eaten[D0 + timedelta(days=i)] = 350
    est = m.adaptive_tdee(weights, eaten, prior_tdee=2300, today=D0 + timedelta(days=28))
    assert est.logged_days == 25
    assert abs(est.tdee - 2300) < 150


def test_too_little_data_falls_back_to_the_formula() -> None:
    weights, eaten, _ = simulate(9, 2000, 2600)
    est = m.adaptive_tdee(weights, eaten, prior_tdee=2450, today=D0 + timedelta(days=9))
    assert (est.status, est.tdee, est.data_weight) == ("calibrating", 2450, 0.0)


def test_no_data_at_all() -> None:
    assert m.trend_weight({}) == []
    assert m.adaptive_tdee({}, {}, 2500, D0).status == "calibrating"


def test_single_weigh_in_and_long_gap() -> None:
    assert len(m.trend_weight({D0: 80.0})) == 1
    trend = m.trend_weight({D0: 80.0, D0 + timedelta(days=30): 79.0})
    assert len(trend) == 31
    assert 78.8 < trend[-1].trend_kg < 80.2


def test_todays_partial_intake_is_ignored() -> None:
    weights, eaten, _ = simulate(28, 2300, 2300)
    today = D0 + timedelta(days=28)
    before = m.adaptive_tdee(weights, eaten, 2300, today)
    assert m.adaptive_tdee(weights, {**eaten, today: 150}, 2300, today) == before


class TestWeeklyAdjustment:
    def test_steps_are_bounded(self) -> None:
        a = m.weekly_adjustment(2400, 85, -0.7, 2300, 1500)
        assert a.delta_kcal == -150

    def test_small_gap_holds(self) -> None:
        ideal = 2600 - 0.007 * 85 * KCAL_PER_KG / 7
        a = m.weekly_adjustment(2600, 85, -0.7, ideal + 30, 1500)
        assert (a.delta_kcal, a.reason) == (0, "hold")

    def test_raises_calories_when_losing_too_fast(self) -> None:
        assert m.weekly_adjustment(3000, 85, -0.5, 2200, 1500).delta_kcal == 150

    def test_never_goes_below_the_floor(self) -> None:
        a = m.weekly_adjustment(1500, 55, -1.0, 1250, 1200)
        assert a.new_target_kcal >= 1200
        assert m.weekly_adjustment(1500, 55, -1.0, 1200, 1200).reason == "at_floor"
