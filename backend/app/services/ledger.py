"""Loads a user's rows and runs the pure services on them. The only place they meet."""

import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.schemas import (
    CheckInOut,
    DayChangeOut,
    DayOut,
    InsightOut,
    InsightsOut,
    LogEntryOut,
    MacrosOut,
    ProfileIn,
    RecoveryOptionOut,
    RecoveryOut,
    RollingDay,
    RollingOut,
    TdeePoint,
    TrendsOut,
    TrendSummary,
    WeightPoint,
)
from app.models.tables import CheckIn, LogEntry, Profile, RebalancePlan, Target, User, WeighIn
from app.services import insights, metabolic, nutrition, rebalancer
from app.services.nutrition import Macros

CHECK_IN_DAYS = 7


@dataclass
class Ledger:
    db: Session
    user: User
    profile: Profile

    @classmethod
    def of(cls, db: Session, user: User) -> "Ledger":
        if user.profile is None:
            raise HTTPException(409, "Finish setting up your profile first")
        return cls(db, user, user.profile)

    # --- basics ----------------------------------------------------------------------------

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.profile.timezone)

    @property
    def today(self) -> date:
        return datetime.now(self.tz).date()

    @property
    def floor_kcal(self) -> float:
        return nutrition.KCAL_FLOOR[self.profile.sex]

    def is_training(self, day: date) -> bool:
        return day.weekday() in self.profile.training_days

    def weights(self) -> dict[date, float]:
        rows = self.db.execute(
            select(WeighIn.date, WeighIn.weight_kg).where(WeighIn.user_id == self.user.id)
        )
        return {r.date: r.weight_kg for r in rows}

    def intake(self, start: date | None = None) -> dict[date, float]:
        query = (
            select(LogEntry.date, func.sum(LogEntry.kcal).label("kcal"))
            .where(LogEntry.user_id == self.user.id)
            .group_by(LogEntry.date)
        )
        if start:
            query = query.where(LogEntry.date >= start)
        return {r.date: float(r.kcal) for r in self.db.execute(query)}

    def current_weight(self) -> float:
        trend = metabolic.trend_weight(self.weights())
        if not trend:
            raise HTTPException(409, "Log your weight first")
        return trend[-1].trend_kg

    # --- targets ---------------------------------------------------------------------------

    def base_targets(self, days: Iterable[date]) -> dict[date, Macros]:
        rows = list(
            self.db.scalars(
                select(Target).where(Target.user_id == self.user.id).order_by(Target.effective_from)
            )
        )
        if not rows:
            raise HTTPException(409, "Finish setting up your profile first")
        out = {}
        for day in days:
            t = next((t for t in reversed(rows) if t.effective_from <= day), rows[0])
            out[day] = Macros(t.kcal, t.protein_g, t.carb_g, t.fat_g)
        return out

    def _plans(self) -> list[RebalancePlan]:
        return list(
            self.db.scalars(select(RebalancePlan).where(RebalancePlan.user_id == self.user.id))
        )

    def adjustments(self, except_from: date | None = None) -> dict[date, float]:
        """Total kcal change per day from recovery plans."""
        out: dict[date, float] = defaultdict(float)
        for plan in self._plans():
            if plan.source_date != except_from:
                for day, delta in plan.deltas.items():
                    out[date.fromisoformat(day)] += delta
        return out

    @property
    def custom_targets(self) -> bool:
        return self.profile.target_mode == "custom"

    def set_target(self, kcal: float, source: str) -> None:
        self._store_target(
            nutrition.split_macros(kcal, self.current_weight(), self.profile.protein_per_kg), source
        )

    def set_custom_target(self, protein_g: float, carb_g: float, fat_g: float) -> None:
        """The user's own numbers, from today on. Earlier days keep the targets they had."""
        self.profile.target_mode = "custom"
        self._store_target(nutrition.from_grams(protein_g, carb_g, fat_g), "custom")

    def use_calculated_targets(self) -> None:
        self.profile.target_mode = "auto"
        weight = self.current_weight()
        p = self.profile
        self.set_target(
            nutrition.target_kcal(self.tdee().tdee, weight, p.target_rate_pct, p.sex), "profile"
        )

    def _store_target(self, macros: Macros, source: str) -> None:
        values = {
            "kcal": macros.kcal,
            "protein_g": macros.protein_g,
            "carb_g": macros.carb_g,
            "fat_g": macros.fat_g,
            "source": source,
        }
        self.db.execute(
            insert(Target)
            .values(user_id=self.user.id, effective_from=self.today, **values)
            .on_conflict_do_update(index_elements=["user_id", "effective_from"], set_=values)
        )

    # --- one day ---------------------------------------------------------------------------

    def entries(self, start: date, end: date) -> list[LogEntry]:
        return list(
            self.db.scalars(
                select(LogEntry)
                .where(LogEntry.user_id == self.user.id, LogEntry.date.between(start, end))
                .order_by(LogEntry.date, LogEntry.logged_at)
            )
        )

    def day_target(self, day: date) -> Macros:
        base = self.base_targets([day])[day]
        return nutrition.shift_kcal(base, self.adjustments().get(day, 0.0), self.current_weight())

    def day_consumed(self, day: date) -> Macros:
        return sum(
            (
                Macros(e.kcal, e.protein_g, e.carb_g, e.fat_g, e.fiber_g)
                for e in self.entries(day, day)
            ),
            Macros(),
        )

    def day(self, day: date) -> DayOut:
        today = self.today
        entries = self.entries(day, day)
        consumed = self.day_consumed(day)
        base = self.base_targets([day])[day]
        target = self.day_target(day)

        window = [day - timedelta(days=i) for i in range(rebalancer.WINDOW)]
        bases = {d: m.kcal for d, m in self.base_targets(window).items()}
        intake = {d: k for d, k in self.intake(window[-1]).items() if d <= day}
        rolling = rebalancer.rolling_budget(intake, bases, day, finished=day < today)

        plan = next((p for p in self._plans() if p.source_date == day), None)
        over = consumed.kcal - target.kcal
        recent = timedelta(0) <= today - day < timedelta(days=rebalancer.WINDOW - 1)
        return DayOut(
            date=day,
            is_today=day == today,
            is_training=self.is_training(day),
            net_carbs=self.profile.net_carbs,
            base_kcal=base.kcal,
            adjustment_kcal=round(target.kcal - base.kcal),
            target=MacrosOut.of(target),
            consumed=MacrosOut.of(consumed),
            remaining=MacrosOut.of(target - consumed),
            entries=[LogEntryOut.model_validate(e) for e in entries],
            rolling=RollingOut(
                balance_kcal=round(rolling.balance_kcal),
                consumed_kcal=round(rolling.consumed_kcal),
                budget_kcal=round(rolling.budget_kcal),
                logged_days=rolling.logged_days,
                status=rolling.status,
                days=[
                    RollingDay(
                        date=d,
                        consumed_kcal=round(intake.get(d, 0)),
                        target_kcal=round(bases[d]),
                        is_training=self.is_training(d),
                    )
                    for d in reversed(window)
                ],
            ),
            overshoot_kcal=round(over) if recent and over >= rebalancer.MIN_SURPLUS_KCAL else 0,
            active_plan=plan.strategy if plan else None,
        )

    # --- expenditure -----------------------------------------------------------------------

    def formula_tdee(self, weight_kg: float, day: date) -> float:
        p = self.profile
        age = nutrition.age_on(p.birth_date, day)
        return nutrition.formula_tdee(p.sex, weight_kg, p.height_cm, age, p.activity)

    def tdee(self) -> metabolic.TdeeEstimate:
        prior = self.formula_tdee(self.current_weight(), self.today)
        return metabolic.adaptive_tdee(self.weights(), self.intake(), prior, self.today)

    def daily_balance(self) -> float:
        """Planned kcal per day relative to expenditure: negative on a cut."""
        return self.base_targets([self.today])[self.today].kcal - self.tdee().tdee

    def _goal_date(self, days: int | None) -> date | None:
        return self.today + timedelta(days=days) if days is not None and days < 1500 else None

    def trends(self, days: int) -> TrendsOut:
        weights, intake, today = self.weights(), self.intake(), self.today
        start = today - timedelta(days=days - 1)
        trend = metabolic.trend_weight(weights, today if weights else None)
        by_date = {p.date: p for p in trend}

        tdee = []
        for i in range(days):
            day = start + timedelta(days=i)
            if day not in by_date:
                continue
            e = metabolic.adaptive_tdee(
                weights, intake, self.formula_tdee(by_date[day].trend_kg, day), day
            )
            if e.status == "adaptive":
                tdee.append(
                    TdeePoint(
                        date=day,
                        tdee_kcal=round(e.tdee),
                        low_kcal=round(e.tdee - e.sd),
                        high_kcal=round(e.tdee + e.sd),
                        intake_kcal=round(intake[day]) if day in intake and day < today else None,
                    )
                )

        now = self.tdee()
        last = trend[-1] if trend else None
        week_ago = by_date.get(today - timedelta(days=7))
        change = last.trend_kg - week_ago.trend_kg if last and week_ago else None
        goal_days = (
            nutrition.days_to_goal(last.trend_kg, self.profile.goal_weight_kg, self.daily_balance())
            if last
            else None
        )
        return TrendsOut(
            weight=[
                WeightPoint(date=p.date, raw_kg=p.raw_kg, trend_kg=round(p.trend_kg, 2))
                for p in trend
                if p.date >= start
            ],
            tdee=tdee,
            summary=TrendSummary(
                trend_kg=round(last.trend_kg, 2) if last else None,
                weekly_change_kg=round(change, 2) if change is not None else None,
                weekly_change_pct=(
                    round(100 * change / last.trend_kg, 2) if change is not None and last else None
                ),
                target_rate_pct=self.profile.target_rate_pct,
                tdee_kcal=round(now.tdee),
                tdee_margin_kcal=round(now.sd),
                tdee_status=now.status,
                logged_days=now.logged_days,
                logged_days_needed=metabolic.MIN_LOGGED_DAYS,
                weigh_ins=now.weigh_ins,
                weigh_ins_needed=metabolic.MIN_WEIGH_INS,
                goal_kg=self.profile.goal_weight_kg,
                goal_date=self._goal_date(goal_days),
            ),
        )

    # --- weekly check-in -------------------------------------------------------------------

    def check_in(self) -> CheckInOut:
        last = self.db.scalar(select(func.max(CheckIn.date)).where(CheckIn.user_id == self.user.id))
        estimate = self.tdee()
        weight = self.current_weight()
        current = self.base_targets([self.today])[self.today].kcal
        change = metabolic.weekly_adjustment(
            estimate.tdee, weight, self.profile.target_rate_pct, current, self.floor_kcal
        )
        ready = estimate.status == "adaptive"
        next_due = last + timedelta(days=CHECK_IN_DAYS) if last else None
        return CheckInOut(
            # Custom targets are the user's to change: no suggestions.
            due=ready and not self.custom_targets and (next_due is None or self.today >= next_due),
            next_due=next_due,
            ready=ready,
            tdee_kcal=round(estimate.tdee),
            current_kcal=current,
            delta_kcal=change.delta_kcal,
            new_target=MacrosOut.of(
                nutrition.split_macros(change.new_target_kcal, weight, self.profile.protein_per_kg)
            ),
            reason=change.reason,
        )

    def decide_check_in(self, accept: bool) -> CheckInOut:
        proposal = self.check_in()
        if not proposal.due:
            raise HTTPException(409, "No check-in is due")
        self.db.add(
            CheckIn(
                user_id=self.user.id,
                date=self.today,
                tdee_kcal=proposal.tdee_kcal,
                delta_kcal=proposal.delta_kcal,
                accepted=accept,
            )
        )
        if accept and proposal.delta_kcal:
            self.set_target(proposal.current_kcal + proposal.delta_kcal, "checkin")
        self.db.commit()
        return self.check_in()

    # --- recovery plans --------------------------------------------------------------------

    def _recovery(self, day: date) -> tuple[float, list[rebalancer.Option]]:
        today = self.today
        if not timedelta(0) <= today - day < timedelta(days=rebalancer.WINDOW - 1):
            return 0.0, []
        surplus = self.day_consumed(day).kcal - self.day_target(day).kcal
        # A day already in progress can still be trimmed, unless it is the overshoot itself.
        first = max(day + timedelta(days=1), today)
        end = day + timedelta(days=rebalancer.WINDOW - 1)
        dates = [first + timedelta(days=i) for i in range((end - first).days + 1)]
        bases, existing = self.base_targets(dates), self.adjustments(except_from=day)
        upcoming = [
            rebalancer.DayBudget(d, bases[d].kcal, existing.get(d, 0.0), self.is_training(d))
            for d in dates
        ]
        return surplus, rebalancer.recovery_options(
            surplus,
            upcoming,
            floor_kcal=self.floor_kcal,
            weight_kg=self.current_weight(),
            goal_kg=self.profile.goal_weight_kg,
            daily_balance=self.daily_balance(),
        )

    def recovery(self, day: date) -> RecoveryOut:
        surplus, options = self._recovery(day)
        plan = next((p for p in self._plans() if p.source_date == day), None)
        return RecoveryOut(
            date=day,
            surplus_kcal=round(max(0.0, surplus)),
            active=plan.strategy if plan else None,
            options=[
                RecoveryOptionOut(
                    strategy=o.strategy,
                    available=o.available,
                    reason=o.reason,
                    days=[DayChangeOut.model_validate(d) for d in o.days],
                    recovered_kcal=round(o.recovered_kcal),
                    residual_kcal=round(o.residual_kcal),
                    goal_date_before=self._goal_date(o.goal_days_before),
                    goal_date_after=self._goal_date(o.goal_days_after),
                )
                for o in options
            ],
        )

    def apply_recovery(self, day: date, strategy: str) -> None:
        surplus, options = self._recovery(day)
        option = next((o for o in options if o.strategy == strategy), None)
        if option is None or not option.available:
            raise HTTPException(409, "That option isn't available for this day")
        values = {
            "strategy": strategy,
            "surplus_kcal": surplus,
            "residual_kcal": option.residual_kcal,
            "deltas": option.deltas,
        }
        self.db.execute(
            insert(RebalancePlan)
            .values(user_id=self.user.id, source_date=day, **values)
            .on_conflict_do_update(index_elements=["user_id", "source_date"], set_=values)
        )
        self.db.commit()
        self.db.expire_all()

    def cancel_recovery(self, day: date) -> None:
        self.db.execute(
            delete(RebalancePlan).where(
                RebalancePlan.user_id == self.user.id, RebalancePlan.source_date == day
            )
        )
        self.db.commit()
        self.db.expire_all()

    def log_changed(self, days: Iterable[date]) -> None:
        """Keep a recovery plan in step when the day it came from is edited afterwards."""
        for day in set(days):
            plan = next((p for p in self._plans() if p.source_date == day), None)
            if plan is None:
                continue
            surplus, options = self._recovery(day)
            if abs(surplus - plan.surplus_kcal) < 1:
                continue
            option = next((o for o in options if o.strategy == plan.strategy), None)
            if option and option.available:
                self.apply_recovery(day, plan.strategy)
            elif surplus < rebalancer.MIN_SURPLUS_KCAL:
                self.cancel_recovery(day)

    # --- insights --------------------------------------------------------------------------

    def insights(self, window: int = 28) -> InsightsOut:
        today = self.today
        start = today - timedelta(days=window)
        complete = metabolic.complete_days(
            {d: k for d, k in self.intake(start).items() if d < today}
        )
        grouped: dict[date, list[LogEntry]] = defaultdict(list)
        for e in self.entries(start, today - timedelta(days=1)):
            grouped[e.date].append(e)
        bases, adjusted = self.base_targets(complete), self.adjustments()
        days = [
            insights.Day(
                date=d,
                target_kcal=bases[d].kcal + adjusted.get(d, 0.0),
                target_protein_g=bases[d].protein_g,
                target_carb_g=bases[d].carb_g,
                is_training=self.is_training(d),
                meals=[
                    insights.Meal(
                        (t := e.logged_at.astimezone(self.tz)).hour + t.minute / 60,
                        e.kcal,
                        e.protein_g,
                        e.carb_g - e.fiber_g if self.profile.net_carbs else e.carb_g,
                    )
                    for e in grouped[d]
                ],
            )
            for d in sorted(complete)
        ]
        return InsightsOut(
            logged_days=len(days),
            days_needed=insights.MIN_DAYS,
            insights=[InsightOut.model_validate(i) for i in insights.analyse(days)],
        )


def save_profile(db: Session, user: User, data: ProfileIn) -> None:
    """Create or update the profile, and recompute targets only if something they use changed."""
    existing = user.profile
    if existing is None and data.weight_kg is None:
        raise HTTPException(422, "Enter your current weight")
    fields = data.model_dump(exclude={"weight_kg"})
    drivers = (
        "sex",
        "birth_date",
        "height_cm",
        "activity",
        "goal",
        "target_rate_pct",
        "protein_per_kg",
    )
    changed = existing is None or (
        existing.target_mode == "auto" and any(getattr(existing, k) != fields[k] for k in drivers)
    )
    if existing is None:
        user.profile = Profile(user_id=user.id, **fields)
    else:
        for k, v in fields.items():
            setattr(existing, k, v)
    db.flush()
    ledger = Ledger.of(db, user)
    if data.weight_kg is not None:
        save_weight(db, user, ledger.today, data.weight_kg)
    if changed:
        weight = ledger.current_weight()
        kcal = nutrition.target_kcal(ledger.tdee().tdee, weight, data.target_rate_pct, data.sex)
        ledger.set_target(kcal, "profile")
    db.commit()


def save_weight(db: Session, user: User, day: date, weight_kg: float) -> None:
    db.execute(
        insert(WeighIn)
        .values(user_id=user.id, date=day, weight_kg=weight_kg)
        .on_conflict_do_update(index_elements=["user_id", "date"], set_={"weight_kg": weight_kg})
    )


def insert_entries(db: Session, rows: Sequence[dict[str, object]]) -> list[uuid.UUID]:
    """Insert, ignoring ids already stored: an offline client may send the same entry twice."""
    result = db.execute(
        insert(LogEntry).values(list(rows)).on_conflict_do_nothing().returning(LogEntry.id)
    )
    return list(result.scalars())
