"""Adherence diagnostics: find a pattern, show the count behind it, suggest one change.

Wording follows the product rule: overshooting is a scheduling problem, not a failing.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from statistics import fmean

MIN_DAYS = 10
OVER_SHARE = 1.05  # 5% past target counts as over
_WEEKDAYS = ["Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays"]


@dataclass(frozen=True)
class Meal:
    hour: float  # local time
    kcal: float
    protein_g: float
    carb_g: float


@dataclass(frozen=True)
class Day:
    date: date
    target_kcal: float
    target_protein_g: float
    target_carb_g: float
    is_training: bool
    meals: Sequence[Meal]

    @property
    def kcal(self) -> float:
        return sum(m.kcal for m in self.meals)

    @property
    def protein_g(self) -> float:
        return sum(m.protein_g for m in self.meals)

    @property
    def over(self) -> bool:
        return self.kcal > OVER_SHARE * self.target_kcal

    def kcal_after(self, hour: float) -> float:
        return sum(m.kcal for m in self.meals if m.hour >= hour)

    def carbs_before(self, hour: float) -> float:
        return sum(m.carb_g for m in self.meals if m.hour < hour)


@dataclass(frozen=True)
class Insight:
    kind: str
    title: str
    detail: str
    action: str
    strength: float = 0.0


def _split(days: Sequence[Day], test: Callable[[Day], bool]) -> tuple[list[Day], list[Day]]:
    return [d for d in days if test(d)], [d for d in days if not test(d)]


def _rate(days: Sequence[Day]) -> float:
    return sum(d.over for d in days) / len(days) if days else 0.0


def _over_more_often(group: list[Day], rest: list[Day]) -> bool:
    """At least 3 cases, over on most of them, and clearly more than on other days."""
    return (
        len(group) >= 3
        and len(rest) >= 3
        and sum(d.over for d in group) >= 3
        and _rate(group) >= 0.6
        and _rate(group) >= _rate(rest) + 0.3
    )


def _low_carb_evenings(days: Sequence[Day]) -> Insight | None:
    low, rest = _split(days, lambda d: d.carbs_before(17) < 0.3 * d.target_carb_g)
    if not _over_more_often(low, rest):
        return None
    over = [d for d in low if d.over]
    late = sum(d.kcal_after(19) >= d.kcal - d.target_kcal for d in over)
    if late < 0.6 * len(over):
        return None
    return Insight(
        "low_carb_evenings",
        "Low-carb days catch up with you after 7 PM",
        f"You went past your target on {len(over)} of the {len(low)} days with few carbs before "
        f"5 PM, against {sum(d.over for d in rest)} of {len(rest)} other days.",
        "Move 30-40 g of carbs to lunch or mid-afternoon. The daily total stays the same.",
        _rate(low) - _rate(rest) + 0.1,
    )


def _weekday(days: Sequence[Day]) -> Insight | None:
    found = []
    for wd, name in enumerate(_WEEKDAYS):
        group, rest = _split(days, lambda d, wd=wd: d.date.weekday() == wd)  # type: ignore[misc]
        if _over_more_often(group, rest):
            extra = fmean(d.kcal - d.target_kcal for d in group if d.over)
            found.append((_rate(group) - _rate(rest), extra, name, group))
    if not found:
        return None
    strength, extra, name, group = max(found, key=lambda f: f[:2])
    return Insight(
        "weekday",
        f"{name} tend to run over",
        f"{sum(d.over for d in group)} of your last {len(group)} {name} went over, "
        f"by about {round(extra, -1):.0f} kcal.",
        f"Plan for it: set aside {round(extra / 6, -1):.0f} kcal a day earlier in the week.",
        strength,
    )


def _rest_days(days: Sequence[Day]) -> Insight | None:
    rest, training = _split(days, lambda d: not d.is_training)
    for group, other, name, tip in [
        (
            rest,
            training,
            "rest days",
            "Lead with protein and vegetables on rest days; they fill you up for fewer calories.",
        ),
        (
            training,
            rest,
            "training days",
            "Add a planned carb snack after training so dinner isn't doing all the work.",
        ),
    ]:
        if _over_more_often(group, other):
            return Insight(
                "day_type",
                f"Most overshoots happen on {name}",
                f"{sum(d.over for d in group)} of {len(group)} {name} went over, against "
                f"{sum(d.over for d in other)} of {len(other)} others.",
                tip,
                _rate(group) - _rate(other),
            )
    return None


def _protein(days: Sequence[Day]) -> Insight | None:
    short = [d for d in days if d.protein_g < 0.85 * d.target_protein_g]
    if len(short) < 0.5 * len(days):
        return None
    gap = fmean(d.target_protein_g - d.protein_g for d in short)
    before_noon = fmean(sum(m.protein_g for m in d.meals if m.hour < 12) for d in short)
    where = "before noon" if before_noon < 25 else "in the afternoon"
    return Insight(
        "protein",
        "Protein is coming up short",
        f"{len(short)} of {len(days)} days were about {gap:.0f} g under your protein target.",
        f"Add a 25-30 g serving {where}: a scoop of whey or 250 g of Greek yogurt covers it.",
        len(short) / len(days) - 0.2,
    )


def _on_track(days: Sequence[Day]) -> Insight | None:
    near = sum(abs(d.kcal - d.target_kcal) <= 0.1 * d.target_kcal for d in days)
    if near < 0.7 * len(days):
        return None
    return Insight(
        "on_track",
        "Your days are landing where you planned",
        f"{near} of {len(days)} logged days were within 10% of target.",
        "Nothing to change. Steady data also makes your TDEE estimate sharper.",
        0.2,
    )


def analyse(days: Sequence[Day], limit: int = 3) -> list[Insight]:
    """`days` are complete logged days, today excluded."""
    if len(days) < MIN_DAYS:
        return []
    found = [f(days) for f in (_low_carb_evenings, _weekday, _rest_days, _protein, _on_track)]
    return sorted((i for i in found if i), key=lambda i: -i.strength)[:limit]
