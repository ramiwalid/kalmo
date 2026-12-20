"""API contracts. The frontend's TypeScript types are generated from these."""

import uuid
from datetime import date, datetime
from typing import Annotated, Literal, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from app.services.nutrition import Macros, age_on

Meal = Literal["breakfast", "lunch", "dinner", "snack"]
Goal = Literal["cut", "maintain", "lean_bulk"]
Strategy = Literal["even_spread", "rest_day_pull", "absorb"]
GramsField = Annotated[float, Field(gt=0, le=5000)]
KgField = Annotated[float, Field(ge=30, le=350)]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class MacrosOut(Out):
    kcal: float
    protein_g: float
    carb_g: float  # total carbohydrate, fibre included
    fat_g: float
    fiber_g: float = 0.0

    @classmethod
    def of(cls, m: Macros) -> Self:
        return cls.model_validate(m.rounded())


# --- account -------------------------------------------------------------------------------


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=200)


class Registration(Credentials):
    signup_code: str = Field(min_length=1, max_length=200)


class ForgotPassword(BaseModel):
    email: EmailStr


class ResetPassword(BaseModel):
    token: str = Field(max_length=200)
    password: str = Field(min_length=8, max_length=200)


class ProfileFields(BaseModel):
    sex: Literal["male", "female"]
    birth_date: date
    height_cm: float = Field(ge=120, le=230)
    activity: Literal["sedentary", "light", "moderate", "high"]
    goal: Goal
    target_rate_pct: float = Field(ge=-1.0, le=0.5)
    goal_weight_kg: KgField | None = None
    protein_per_kg: float = Field(default=2.0, ge=1.0, le=3.0)
    training_days: list[Annotated[int, Field(ge=0, le=6)]] = []
    units: Literal["metric", "imperial"] = "metric"
    timezone: str = "UTC"


class ProfileIn(ProfileFields):
    weight_kg: KgField | None = None  # required the first time

    @field_validator("timezone")
    @classmethod
    def known_timezone(cls, v: str) -> str:
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError) as e:
            raise ValueError("Unknown timezone") from e
        return v

    @field_validator("training_days")
    @classmethod
    def unique_days(cls, v: list[int]) -> list[int]:
        return sorted(set(v))

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if age_on(self.birth_date, date.today()) < 18:
            raise ValueError("This app sets calorie targets for adults (18+) only")
        sign = {"cut": -1, "maintain": 0, "lean_bulk": 1}[self.goal]
        rate = self.target_rate_pct
        if (rate > 0) - (rate < 0) != sign:
            raise ValueError("The weekly rate doesn't match the goal")
        if self.goal == "cut" and self.goal_weight_kg:
            if self.goal_weight_kg / (self.height_cm / 100) ** 2 < 18.5:
                raise ValueError("That goal weight is below the healthy range for your height")
        return self


class ProfileOut(Out, ProfileFields):
    target_mode: Literal["auto", "custom"]
    net_carbs: bool


class TargetsIn(BaseModel):
    """auto: targets come from the profile. custom: these grams, every day, until changed."""

    mode: Literal["auto", "custom"]
    protein_g: float | None = Field(default=None, ge=0, le=500)
    carb_g: float | None = Field(default=None, ge=0, le=1000)
    fat_g: float | None = Field(default=None, ge=0, le=500)

    @model_validator(mode="after")
    def complete(self) -> Self:
        if self.mode == "custom":
            if self.protein_g is None or self.carb_g is None or self.fat_g is None:
                raise ValueError("Enter protein, carbs and fat")
            kcal = 4 * self.protein_g + 4 * self.carb_g + 9 * self.fat_g
            if not 800 <= kcal <= 8000:
                raise ValueError(f"Those macros come to {kcal:,.0f} kcal. Aim for 800 to 8,000.")
        return self


class PreferencesIn(BaseModel):
    net_carbs: bool


class Me(Out):
    id: int
    email: str
    profile: ProfileOut | None


# --- foods ---------------------------------------------------------------------------------


class PortionOut(Out):
    label: str
    grams: float


class FoodOut(Out):
    id: int
    description: str
    brand: str | None
    source: str
    category: str | None
    prep_state: str | None
    kcal: float
    protein_g: float
    carb_g: float
    fat_g: float
    fiber_g: float | None
    # Ordered so the first that isn't a plain weight is the serving on the label.
    portions: list[PortionOut]


Barcode = Annotated[str, Field(pattern=r"^\d{6,14}$")]


class CustomFoodIn(BaseModel):
    """Entered per serving, the way a label reads; stored per 100 g."""

    description: str = Field(min_length=1, max_length=200)
    serving_g: GramsField
    kcal: float = Field(ge=0, le=5000)
    protein_g: float = Field(ge=0, le=500)
    carb_g: float = Field(ge=0, le=500)
    fat_g: float = Field(ge=0, le=500)
    fiber_g: float | None = Field(default=None, ge=0, le=500)
    barcode: Barcode | None = None  # scanned, so the next scan finds this food

    @model_validator(mode="after")
    def fits_in_serving(self) -> Self:
        if self.protein_g + self.carb_g + self.fat_g > self.serving_g * 1.05:
            raise ValueError("Protein, carbs and fat add up to more than the serving weight")
        if self.fiber_g and self.fiber_g > self.carb_g:
            raise ValueError("Fibre is part of the carbs, so it can't be more than them")
        return self


class MealItemIn(BaseModel):
    food_id: int
    grams: GramsField


class SavedMealIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    items: list[MealItemIn] = Field(min_length=1, max_length=30)


class MealItemOut(Out):
    food: FoodOut
    grams: float


class SavedMealOut(Out):
    id: int
    name: str
    items: list[MealItemOut]
    total: MacrosOut


# --- log -----------------------------------------------------------------------------------


class LogIn(BaseModel):
    id: uuid.UUID  # client-generated, so retries are idempotent
    food_id: int
    grams: GramsField
    date: date
    meal: Meal
    logged_at: AwareDatetime | None = None
    source: Literal["search", "assistant", "solver", "meal"] = "search"


class QuickAddIn(BaseModel):
    id: uuid.UUID
    date: date
    meal: Meal
    logged_at: AwareDatetime | None = None
    description: str = Field(default="Quick add", min_length=1, max_length=120)
    kcal: float = Field(gt=0, le=6000)
    protein_g: float = Field(default=0, ge=0, le=500)
    carb_g: float = Field(default=0, ge=0, le=1000)
    fat_g: float = Field(default=0, ge=0, le=500)


class LogPatch(BaseModel):
    grams: GramsField | None = None
    meal: Meal | None = None


class LogEntryOut(MacrosOut):
    id: uuid.UUID
    food_id: int | None
    date: date
    logged_at: datetime
    meal: Meal
    description: str
    grams: float | None
    source: str


class RollingDay(Out):
    date: date
    consumed_kcal: float
    target_kcal: float
    is_training: bool


class RollingOut(Out):
    balance_kcal: float
    consumed_kcal: float
    budget_kcal: float
    logged_days: int
    status: Literal["on_track", "over", "under"]
    days: list[RollingDay]


class DayOut(BaseModel):
    date: date
    is_today: bool
    is_training: bool
    net_carbs: bool  # show carbs as carb_g - fiber_g
    base_kcal: float
    adjustment_kcal: float
    target: MacrosOut
    consumed: MacrosOut
    remaining: MacrosOut
    entries: list[LogEntryOut]
    rolling: RollingOut
    overshoot_kcal: float  # > 0 when a recovery plan is worth offering
    active_plan: Strategy | None


# --- weight, trends, check-in --------------------------------------------------------------


class WeighInIn(BaseModel):
    date: date
    weight_kg: KgField


class WeightPoint(BaseModel):
    date: date
    raw_kg: float | None
    trend_kg: float


class TdeePoint(BaseModel):
    date: date
    tdee_kcal: float
    low_kcal: float
    high_kcal: float
    intake_kcal: float | None


class TrendSummary(BaseModel):
    trend_kg: float | None
    weekly_change_kg: float | None
    weekly_change_pct: float | None
    target_rate_pct: float
    tdee_kcal: float
    tdee_margin_kcal: float
    tdee_status: Literal["adaptive", "calibrating"]
    logged_days: int
    logged_days_needed: int
    weigh_ins: int
    weigh_ins_needed: int
    goal_kg: float | None
    goal_date: date | None


class TrendsOut(BaseModel):
    weight: list[WeightPoint]
    tdee: list[TdeePoint]
    summary: TrendSummary


class CheckInOut(BaseModel):
    due: bool
    next_due: date | None
    ready: bool
    tdee_kcal: float
    current_kcal: float
    delta_kcal: float
    new_target: MacrosOut
    reason: Literal["hold", "step", "at_floor"]


class CheckInDecision(BaseModel):
    accept: bool


# --- rebalancer ----------------------------------------------------------------------------


class DayChangeOut(Out):
    date: date
    is_training: bool
    current_kcal: float
    new_kcal: float
    delta_kcal: float


class RecoveryOptionOut(BaseModel):
    strategy: Strategy
    available: bool
    reason: str | None
    days: list[DayChangeOut]
    recovered_kcal: float
    residual_kcal: float
    goal_date_before: date | None
    goal_date_after: date | None


class RecoveryOut(BaseModel):
    date: date
    surplus_kcal: float
    active: Strategy | None
    options: list[RecoveryOptionOut]


class RecoveryChoice(BaseModel):
    date: date
    strategy: Strategy


# --- solver --------------------------------------------------------------------------------


class PantryIn(BaseModel):
    food_id: int
    min_g: float | None = Field(default=None, ge=0, le=2000)
    max_g: float | None = Field(default=None, ge=1, le=2000)


class PantryOut(Out):
    food: FoodOut
    min_g: float
    max_g: float


class MacroTarget(BaseModel):
    protein_g: float = Field(ge=0, le=500)
    carb_g: float = Field(ge=0, le=1000)
    fat_g: float = Field(ge=0, le=500)


class SolveIn(BaseModel):
    food_ids: list[int] = Field(min_length=1, max_length=12)
    required_ids: list[int] = []
    target: MacroTarget | None = None  # default: what is left today


class SolvedPortion(BaseModel):
    food: FoodOut
    grams: float
    macros: MacrosOut


class SolveOut(BaseModel):
    status: Literal["exact", "closest", "nothing_to_solve"]
    portions: list[SolvedPortion]
    total: MacrosOut
    target: MacrosOut
    miss: MacrosOut
    notes: list[str]


# --- supplements ---------------------------------------------------------------------------


class SupplementIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    dose: str | None = Field(default=None, max_length=80)


class SupplementOut(Out):
    id: int
    name: str
    dose: str | None
    taken: bool  # on the day asked about


# --- insights and assistant ----------------------------------------------------------------


class InsightOut(Out):
    kind: str
    title: str
    detail: str
    action: str


class InsightsOut(BaseModel):
    logged_days: int
    days_needed: int
    insights: list[InsightOut]


class OptionOut(BaseModel):
    label: str
    food: FoodOut
    grams: float
    macros: MacrosOut


class ClarificationOut(BaseModel):
    question: str
    variance_kcal: float
    options: list[OptionOut]


class DraftItem(BaseModel):
    text: str
    food: FoodOut | None  # None: nothing matched
    grams: float
    macros: MacrosOut
    meal: Meal | None
    assumption: str | None
    confident: bool  # False: show as "closest match"
    clarification: ClarificationOut | None
    alternatives: list[FoodOut]


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(max_length=4000)


class AssistantIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    history: list[ChatTurn] = Field(default=[], max_length=20)


class AssistantOut(BaseModel):
    mode: Literal["claude", "rules"]
    reply: str
    draft: list[DraftItem]
