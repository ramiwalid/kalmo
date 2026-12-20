"""The assistant's tools. Each one runs a deterministic service and returns finished numbers.

None of them writes to the log: the user confirms a draft in the UI, so a misheard message can't
change their history.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from app.models.schemas import (
    ClarificationOut,
    DraftItem,
    FoodOut,
    MacrosOut,
    Meal,
    OptionOut,
)
from app.models.tables import Food
from app.services import food_search, pantry
from app.services.ledger import Ledger
from app.services.nl_parser import ParsedItem
from app.services.nutrition import Macros
from app.services.resolver import Resolved, macros_of, resolve

Json = dict[str, Any]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FoodMention(_Strict):
    text: str
    food: str
    quantity: float | None
    unit: str | None
    prep: Literal["raw", "cooked"] | None
    meal: Meal | None


class DraftArgs(_Strict):
    items: list[FoodMention]


class SearchArgs(_Strict):
    query: str


class NoArgs(_Strict):
    pass


def draft_item(r: Resolved) -> DraftItem:
    ask = r.clarification
    return DraftItem(
        text=r.item.text,
        food=FoodOut.model_validate(r.food) if r.food else None,
        grams=r.grams,
        macros=MacrosOut.of(macros_of(r.food, r.grams) if r.food else Macros()),
        meal=r.item.meal,
        assumption=r.assumption,
        confident=r.confident,
        clarification=ClarificationOut(
            question=ask.question,
            variance_kcal=round(ask.variance_kcal),
            options=[
                OptionOut(
                    label=o.label,
                    food=FoodOut.model_validate(o.food),
                    grams=o.grams,
                    macros=MacrosOut.of(o.macros),
                )
                for o in ask.options
            ],
        )
        if ask
        else None,
        alternatives=[FoodOut.model_validate(f) for f in r.alternatives],
    )


@dataclass
class Toolbox:
    ledger: Ledger
    draft: list[DraftItem] = field(default_factory=list)

    def draft_items(self, items: Sequence[ParsedItem]) -> list[DraftItem]:
        db, user = self.ledger.db, self.ledger.user
        self.draft = [draft_item(resolve(db, user.id, i)) for i in items]
        return self.draft

    def draft_food_log(self, args: DraftArgs) -> Json:
        drafted = self.draft_items(
            [ParsedItem(i.text, i.food, i.quantity, i.unit, i.prep, i.meal) for i in args.items]
        )
        total = Macros()
        for d in drafted:
            m = d.macros
            total = total + Macros(m.kcal, m.protein_g, m.carb_g, m.fat_g, m.fiber_g)
        return {
            "items": [
                {
                    "text": d.text,
                    "matched": d.food.description if d.food else None,
                    "grams": d.grams,
                    **d.macros.model_dump(),
                    "assumed": d.assumption,
                    "confident_match": d.confident,
                    "question": d.clarification.question if d.clarification else None,
                }
                for d in drafted
            ],
            "total": MacrosOut.of(total).model_dump(),
        }

    def search_usda_food(self, args: SearchArgs) -> Json:
        hits = food_search.search(self.ledger.db, self.ledger.user.id, args.query, 6)
        foods = [self.ledger.db.get_one(Food, h.id) for h in hits]
        return {
            "per_100_g": [
                {
                    "food": " ".join(filter(None, [f.brand, f.description])),
                    **MacrosOut.model_validate(f).model_dump(),
                }
                for f in foods
            ]
        }

    def get_day_status(self, _: NoArgs) -> Json:
        day = self.ledger.day(self.ledger.today)

        def counted(m: MacrosOut) -> Json:
            # Net carbs are worked out here, so the model never subtracts fibre itself.
            values = m.model_dump()
            if day.net_carbs:
                values["net_carb_g"] = round(values.pop("carb_g") - values["fiber_g"], 1)
            return values

        return {
            "date": day.date.isoformat(),
            "training_day": day.is_training,
            "carbs_counted": "net (without fibre)" if day.net_carbs else "total",
            "target": counted(day.target),
            "consumed": counted(day.consumed),
            "remaining": counted(day.remaining),
            "over_by_kcal": day.overshoot_kcal,
            "rolling_7_day": {
                "balance_kcal": day.rolling.balance_kcal,
                "status": day.rolling.status,
            },
        }

    def get_trend_summary(self, _: NoArgs) -> Json:
        return self.ledger.trends(7).summary.model_dump(mode="json")

    def get_recovery_options(self, _: NoArgs) -> Json:
        r = self.ledger.recovery(self.ledger.today)
        return {
            "surplus_kcal": r.surplus_kcal,
            "options": [
                {
                    "strategy": o.strategy,
                    "available": o.available,
                    "why_not": o.reason,
                    "daily_change_kcal": {
                        d.date.strftime("%A"): d.delta_kcal for d in o.days if d.delta_kcal
                    },
                    "not_recovered_kcal": o.residual_kcal,
                    "goal_date_before": str(o.goal_date_before or ""),
                    "goal_date_after": str(o.goal_date_after or ""),
                }
                for o in r.options
            ],
        }

    def solve_remaining_macros(self, _: NoArgs) -> Json:
        stock = pantry.items(self.ledger.db, self.ledger.user.id)[:12]
        if not stock:
            return {"error": "The pantry is empty. The user can add staples on the Solver tab."}
        today = self.ledger.today
        left = self.ledger.day_target(today) - self.ledger.day_consumed(today)
        s = pantry.solve(
            self.ledger.db,
            self.ledger.user.id,
            [p.food for p in stock],
            set(),
            left,
            net_carbs=self.ledger.profile.net_carbs,
        )
        return {
            "status": s.status,
            "portions": [
                {"food": p.food.description, "grams": p.grams, **p.macros.model_dump()}
                for p in s.portions
            ],
            "total": s.total.model_dump(),
            "target": s.target.model_dump(),
            "notes": s.notes,
        }

    def get_insights(self, _: NoArgs) -> Json:
        return self.ledger.insights().model_dump()

    def run(self, name: str, raw: object) -> Json:
        spec = next((t for t in TOOLS if t.name == name), None)
        if spec is None:
            raise ValueError(f"Unknown tool {name}")
        return spec.call(self, spec.args.model_validate(raw))


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    args: type[_Strict]
    call: Callable[[Toolbox, Any], Json]

    def definition(self) -> Json:
        schema = self.args.model_json_schema()
        return {
            "name": self.name,
            "description": self.description,
            "strict": True,
            "input_schema": {
                "type": "object",
                "properties": schema.get("properties", {}),
                "required": schema.get("required", []),
                "additionalProperties": False,
                **({"$defs": schema["$defs"]} if "$defs" in schema else {}),
            },
        }


TOOLS = [
    Tool(
        "draft_food_log",
        "Turn foods the user ate into a draft log entry the user can confirm. Call it once with "
        "every food in the message; a second call replaces the draft. Extract, don't estimate: "
        "copy the stated quantity and unit, and use null for anything not stated. `text` is the "
        "user's wording for that item, `food` is the food name with brand and fat percentage if "
        "given but without amounts. Keep vague units such as 'bowl' or 'handful' as the unit. Set "
        "`prep` only if the user said raw, dry or cooked, or named a cooking method. Split "
        "combinations into ingredients only when the user listed them.",
        DraftArgs,
        Toolbox.draft_food_log,
    ),
    Tool(
        "search_usda_food",
        "Look up nutrition per 100 g, for questions about a food the user is not logging.",
        SearchArgs,
        Toolbox.search_usda_food,
    ),
    Tool(
        "get_day_status",
        "Today's target, what has been eaten, what remains, and the rolling 7-day balance.",
        NoArgs,
        Toolbox.get_day_status,
    ),
    Tool(
        "get_trend_summary",
        "Trend weight, weekly rate of change, adaptive TDEE and projected goal date.",
        NoArgs,
        Toolbox.get_trend_summary,
    ),
    Tool(
        "get_recovery_options",
        "The ways to absorb today's calorie overshoot. Use it when the user went over target.",
        NoArgs,
        Toolbox.get_recovery_options,
    ),
    Tool(
        "solve_remaining_macros",
        "Exact gram portions of the user's pantry foods that fill today's remaining macros. Use "
        "it for 'what should I eat' questions.",
        NoArgs,
        Toolbox.solve_remaining_macros,
    ),
    Tool(
        "get_insights",
        "Patterns in the last four weeks of logs, such as when the user tends to go over target.",
        NoArgs,
        Toolbox.get_insights,
    ),
]
