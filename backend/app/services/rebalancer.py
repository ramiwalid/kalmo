"""Rolling 7-day budget and the three ways to recover from an overshoot day.

"The week" is the 7 days starting on the overshoot day, so there are always six days to work
with. A calendar week would leave none after a Sunday overshoot.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta

from app.services.nutrition import days_to_goal

WINDOW = 7
MIN_SURPLUS_KCAL = 75.0
MAX_TRIM_SHARE = 0.15  # of a day's base target
MAX_REST_TRIM_SHARE = 0.25

EVEN, REST, ABSORB = "even_spread", "rest_day_pull", "absorb"


@dataclass(frozen=True)
class DayBudget:
    date: date
    base_kcal: float
    existing_delta: float  # from other active plans
    is_training: bool


@dataclass(frozen=True)
class DayChange:
    date: date
    is_training: bool
    current_kcal: float
    new_kcal: float
    delta_kcal: float


@dataclass(frozen=True)
class Option:
    strategy: str
    available: bool
    reason: str | None
    days: list[DayChange]
    recovered_kcal: float
    residual_kcal: float
    goal_days_before: int | None
    goal_days_after: int | None
    deltas: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class RollingBudget:
    balance_kcal: float  # > 0 means over
    consumed_kcal: float
    budget_kcal: float
    logged_days: int
    status: str  # on_track | over | under


def rolling_budget(
    consumed: Mapping[date, float],
    base_targets: Mapping[date, float],
    last_day: date,
    finished: bool = False,
) -> RollingBudget:
    """7 days to `last_day` against BASE targets, so trimmed days pay an overshoot back.

    Days with nothing logged are left out of both sides. An unfinished last day only counts
    once it is over target; before that there is nothing to conclude from it.
    """
    days = [last_day - timedelta(days=i) for i in range(WINDOW)]
    logged = [d for d in days if consumed.get(d, 0) > 0]
    balance = sum(
        max(0.0, consumed[d] - base_targets[d])
        if d == last_day and not finished
        else consumed[d] - base_targets[d]
        for d in logged
    )
    budget = sum(base_targets[d] for d in logged)
    past = [base_targets[d] for d in days]
    threshold = 0.05 * sum(past) / len(past) * max(1, len(logged))
    status = "over" if balance > threshold else "under" if balance < -threshold else "on_track"
    return RollingBudget(balance, sum(consumed[d] for d in logged), budget, len(logged), status)


def _fill(surplus: float, capacity: list[float]) -> list[float]:
    """Split `surplus` evenly, passing what a capped day can't take on to the others."""
    trims = [0.0] * len(capacity)
    left = surplus
    open_days = [i for i, c in enumerate(capacity) if c > 0]
    while left > 0.5 and open_days:
        share = left / len(open_days)
        for i in open_days:
            take = min(share, capacity[i] - trims[i])
            trims[i] += take
            left -= take
        open_days = [i for i in open_days if capacity[i] - trims[i] > 0.5]
    return trims


def _trim_option(
    strategy: str,
    surplus: float,
    days: list[DayBudget],
    eligible: list[bool],
    share: float,
    floor_kcal: float,
    goal_before: int | None,
    daily_balance: float,
) -> Option:
    capacity = [
        max(
            0.0,
            min(
                share * d.base_kcal + d.existing_delta, d.base_kcal + d.existing_delta - floor_kcal
            ),
        )
        if ok
        else 0.0
        for d, ok in zip(days, eligible, strict=True)
    ]
    trims = [float(round(t)) for t in _fill(surplus, capacity)]
    recovered = min(surplus, sum(trims))
    residual = surplus - recovered if surplus - recovered >= 5 else 0.0
    changes = [
        DayChange(
            d.date,
            d.is_training,
            d.base_kcal + d.existing_delta,
            d.base_kcal + d.existing_delta - t,
            -t,
        )
        for d, t in zip(days, trims, strict=True)
    ]
    if recovered < 1:
        why = (
            "No rest days left in this window"
            if strategy == REST and not any(eligible)
            else "Your remaining days are already as low as they should go"
        )
        return Option(strategy, False, why, [], 0, surplus, goal_before, goal_before)
    return Option(
        strategy,
        True,
        None,
        changes,
        recovered,
        residual,
        goal_before,
        _shift_goal(goal_before, residual, daily_balance),
        {c.date.isoformat(): c.delta_kcal for c in changes if c.delta_kcal},
    )


def _shift_goal(before: int | None, surplus: float, daily_balance: float) -> int | None:
    """On a cut extra energy delays the goal; on a bulk it brings the goal weight closer."""
    if before is None:
        return None
    return max(0, round(before - surplus / daily_balance))


def recovery_options(
    surplus: float,
    upcoming: list[DayBudget],
    *,
    floor_kcal: float,
    weight_kg: float,
    goal_kg: float | None,
    daily_balance: float,
) -> list[Option]:
    """`upcoming` holds the adjustable days left in the window; `daily_balance` is target-TDEE."""
    if surplus < MIN_SURPLUS_KCAL:
        return []
    before = days_to_goal(weight_kg, goal_kg, daily_balance)
    everyone = [True] * len(upcoming)
    rest_only = [not d.is_training for d in upcoming]
    return [
        _trim_option(
            EVEN, surplus, upcoming, everyone, MAX_TRIM_SHARE, floor_kcal, before, daily_balance
        ),
        _trim_option(
            REST,
            surplus,
            upcoming,
            rest_only,
            MAX_REST_TRIM_SHARE,
            floor_kcal,
            before,
            daily_balance,
        ),
        Option(
            ABSORB,
            True,
            None,
            [],
            0.0,
            surplus,
            before,
            _shift_goal(before, surplus, daily_balance),
        ),
    ]
