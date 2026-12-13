"""Trend weight and adaptive TDEE.

Trend weight is a Kalman filter over a local linear trend (state: weight, kg/day), not an
EWMA. During a steady cut an EWMA sits (1 - a)/a days behind the truth, and while it warms up
that lag shrinks the measured weight change, which biases TDEE low. Carrying the slope in the
state removes the lag, and a missed weigh-in is simply a predict step with no update.

Two views of the same model:
* filtered: uses data up to each day. Drawn on the chart, so history never rewrites itself.
* smoothed: RTS backward pass over the window. Used for the weight change inside TDEE.
"""

import statistics
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta

from app.services.nutrition import KCAL_PER_KG

SCALE_NOISE_KG = 0.6  # day-to-day water, glycogen and gut content
LEVEL_NOISE_KG = 0.05
SLOPE_NOISE_KG = 0.004
INITIAL_SLOPE_SD = 0.1  # kg/day
OUTLIER_SIGMA = 2.5

WINDOW_DAYS = 28
WARM_UP_DAYS = 42
MIN_SPAN_DAYS = 14
MIN_LOGGED_DAYS = 10
MIN_WEIGH_INS = 6
PRIOR_SD_KCAL = 300.0  # how wrong a formula TDEE usually is
MODEL_SD_KCAL = 60.0  # food-label and energy-density error that more data won't remove

MIN_STEP_KCAL, MAX_STEP_KCAL = 50.0, 150.0


@dataclass(frozen=True)
class TrendPoint:
    date: date
    raw_kg: float | None
    trend_kg: float
    slope_kg_per_day: float


@dataclass(frozen=True)
class _State:
    w: float
    v: float
    pww: float
    pwv: float
    pvv: float


def _predict(s: _State) -> _State:
    return _State(
        s.w + s.v,
        s.v,
        s.pww + 2 * s.pwv + s.pvv + LEVEL_NOISE_KG**2,
        s.pwv + s.pvv,
        s.pvv + SLOPE_NOISE_KG**2,
    )


def _update(s: _State, z: float) -> _State:
    r = SCALE_NOISE_KG**2
    innovation = z - s.w
    # Huber-style: a wild reading is down-weighted rather than trusted or thrown away.
    sigma = (s.pww + r) ** 0.5
    if abs(innovation) > OUTLIER_SIGMA * sigma:
        r *= (abs(innovation) / (OUTLIER_SIGMA * sigma)) ** 2
    total = s.pww + r
    kw, kv = s.pww / total, s.pwv / total
    return _State(
        s.w + kw * innovation,
        s.v + kv * innovation,
        (1 - kw) * s.pww,
        (1 - kw) * s.pwv,
        s.pvv - kv * s.pwv,
    )


def _filter(
    weights: Mapping[date, float], end: date
) -> tuple[list[date], list[_State], list[_State]]:
    """Daily filtered and one-step-predicted states from the first weigh-in to `end`."""
    readings = {d: w for d, w in weights.items() if d <= end}
    if not readings:
        return [], [], []
    start = min(readings)
    s = _State(readings[start], 0.0, SCALE_NOISE_KG**2, 0.0, INITIAL_SLOPE_SD**2)
    days, filtered, predicted = [start], [s], [s]
    for i in range(1, (end - start).days + 1):
        d = start + timedelta(days=i)
        p = _predict(s)
        s = _update(p, readings[d]) if d in readings else p
        days.append(d)
        predicted.append(p)
        filtered.append(s)
    return days, filtered, predicted


def _smooth(filtered: list[_State], predicted: list[_State]) -> list[_State]:
    out = filtered[:]
    for i in range(len(filtered) - 2, -1, -1):
        f, p, n = filtered[i], predicted[i + 1], out[i + 1]
        det = p.pww * p.pvv - p.pwv**2
        # C = P_f F' inv(P_p), with F = [[1, 1], [0, 1]]
        a, b = f.pww + f.pwv, f.pwv
        c, d = f.pwv + f.pvv, f.pvv
        c11, c12 = (a * p.pvv - b * p.pwv) / det, (b * p.pww - a * p.pwv) / det
        c21, c22 = (c * p.pvv - d * p.pwv) / det, (d * p.pww - c * p.pwv) / det
        dw, dv = n.w - p.w, n.v - p.v
        eww, ewv, evv = n.pww - p.pww, n.pwv - p.pwv, n.pvv - p.pvv
        out[i] = _State(
            f.w + c11 * dw + c12 * dv,
            f.v + c21 * dw + c22 * dv,
            f.pww + c11**2 * eww + 2 * c11 * c12 * ewv + c12**2 * evv,
            f.pwv + c11 * c21 * eww + (c11 * c22 + c12 * c21) * ewv + c12 * c22 * evv,
            f.pvv + c21**2 * eww + 2 * c21 * c22 * ewv + c22**2 * evv,
        )
    return out


def trend_weight(weights: Mapping[date, float], end: date | None = None) -> list[TrendPoint]:
    if not weights:
        return []
    days, filtered, _ = _filter(weights, end or max(weights))
    return [TrendPoint(d, weights.get(d), s.w, s.v) for d, s in zip(days, filtered, strict=True)]


@dataclass(frozen=True)
class TdeeEstimate:
    tdee: float
    sd: float
    status: str  # "adaptive" once there is enough data, else "calibrating"
    data_weight: float  # 0..1: share of the estimate that comes from the user's own data
    span_days: int
    logged_days: int
    weigh_ins: int


def complete_days(intake: Mapping[date, float]) -> dict[date, float]:
    """Drop days that look half-logged; counting them would read as under-eating."""
    logged = {d: k for d, k in intake.items() if k > 0}
    if not logged:
        return {}
    cutoff = 0.5 * statistics.median(logged.values())
    return {d: k for d, k in logged.items() if k >= cutoff}


def adaptive_tdee(
    weights: Mapping[date, float],
    intake: Mapping[date, float],
    prior_tdee: float,
    today: date,
    window: int = WINDOW_DAYS,
) -> TdeeEstimate:
    """Energy balance over the window, blended with the formula by how certain each one is.

    TDEE = mean intake - (trend weight change * 7700 / days). `today` is excluded because its
    intake is still being logged.
    """
    end = today - timedelta(days=1)
    floor = end - timedelta(days=window - 1)
    # Warm the trend up on weigh-ins from before the window, when there are any.
    warm = floor - timedelta(days=WARM_UP_DAYS)
    weights = {d: w for d, w in weights.items() if warm <= d <= end}
    days, filtered, predicted = _filter(weights, end)
    logged = complete_days({d: k for d, k in intake.items() if floor <= d <= end})

    start = max([floor] + ([days[0]] if days else []) + ([min(logged)] if logged else []))
    span = (end - start).days + 1 if days and logged else 0
    n_weights = sum(1 for d in weights if start <= d <= end)
    logged = {d: k for d, k in logged.items() if d >= start}

    if span < MIN_SPAN_DAYS or len(logged) < MIN_LOGGED_DAYS or n_weights < MIN_WEIGH_INS:
        return TdeeEstimate(
            prior_tdee, PRIOR_SD_KCAL, "calibrating", 0.0, max(span, 0), len(logged), n_weights
        )

    smoothed = _smooth(filtered, predicted)
    first, last = smoothed[days.index(start)], smoothed[-1]
    elapsed = max(1, span - 1)
    kg_per_day = (last.w - first.w) / elapsed
    mean_intake = statistics.fmean(logged.values())
    observed = mean_intake - kg_per_day * KCAL_PER_KG

    weight_var = (first.pww + last.pww) * (KCAL_PER_KG / elapsed) ** 2
    missing_share = 1 - len(logged) / span
    intake_var = statistics.pvariance(logged.values()) / len(logged) * missing_share
    obs_var = weight_var + intake_var + MODEL_SD_KCAL**2

    k = PRIOR_SD_KCAL**2 / (PRIOR_SD_KCAL**2 + obs_var)
    return TdeeEstimate(
        tdee=prior_tdee + k * (observed - prior_tdee),
        sd=(k * obs_var) ** 0.5,
        status="adaptive",
        data_weight=k,
        span_days=span,
        logged_days=len(logged),
        weigh_ins=n_weights,
    )


@dataclass(frozen=True)
class Adjustment:
    ideal_kcal: float
    delta_kcal: float
    new_target_kcal: float
    reason: str  # hold | step | at_floor


def weekly_adjustment(
    tdee: float, weight_kg: float, rate_pct_per_week: float, current_kcal: float, floor_kcal: float
) -> Adjustment:
    """Move the calorie target toward what the goal rate needs, 50-150 kcal at a time.

    Compares targets, not results: someone who overate their target needs adherence help, not
    a lower target, and this doesn't punish them with one.
    """
    ideal = tdee + rate_pct_per_week / 100 * weight_kg * KCAL_PER_KG / 7
    ideal = max(ideal, floor_kcal)
    gap = ideal - current_kcal
    if abs(gap) < MIN_STEP_KCAL:
        at_floor = current_kcal <= floor_kcal + 1 and gap <= 0
        return Adjustment(ideal, 0.0, current_kcal, "at_floor" if at_floor else "hold")
    step = min(max(abs(gap), MIN_STEP_KCAL), MAX_STEP_KCAL)
    delta = round(step / 10) * 10 * (1 if gap > 0 else -1)
    return Adjustment(ideal, delta, current_kcal + delta, "step")
