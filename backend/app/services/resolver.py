"""Parsed item -> a specific food in grams, with a question only when the answer matters.

The rule: ask when plausible readings differ by more than 75 kcal. Below that, pick the sensible
default and say what was assumed.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.models.tables import Food
from app.services import food_search
from app.services.nl_parser import ParsedItem
from app.services.nutrition import Macros, for_grams
from app.services.text import strip_methods, tokens
from app.services.units import MASS_G, VAGUE_G, VAGUE_ML, Grams, canonical_unit, to_grams

CLARIFY_KCAL = 75.0
MIN_SCORE = 0.45
IMPLAUSIBLE_KCAL = 1500.0  # for one item; usually a wrong unit
CONFIDENT_SCORE = 0.78  # below this the app says "closest match" instead of implying certainty

_WEIGHT_CHANGES = {
    "Poultry Products",
    "Beef Products",
    "Pork Products",
    "Finfish and Shellfish Products",
    "Lamb, Veal, and Game Products",
    "Cereal Grains and Pasta",
    "Breakfast Cereals",
    "Legumes and Legume Products",
}
_LEAN = re.compile(r"(\d+)\s*%\s*(?:lean|/)|\b(extra lean|lean|fat free)\b|\d+\s*/\s*\d+", re.I)


@dataclass(frozen=True)
class Choice:
    label: str
    food: Food
    grams: float

    @property
    def macros(self) -> Macros:
        return macros_of(self.food, self.grams)


@dataclass(frozen=True)
class Clarification:
    question: str
    options: list[Choice]
    variance_kcal: float


@dataclass(frozen=True)
class Resolved:
    item: ParsedItem
    food: Food | None
    grams: float
    assumption: str | None
    clarification: Clarification | None = None
    confident: bool = True
    alternatives: list[Food] = field(default_factory=list)


def per_100g(food: Food) -> Macros:
    # Some labels list more fibre than carbohydrate; fibre is part of it, so cap it there.
    fiber = min(food.fiber_g or 0.0, food.carb_g)
    return Macros(food.kcal, food.protein_g, food.carb_g, food.fat_g, fiber)


def macros_of(food: Food, grams: float) -> Macros:
    return for_grams(per_100g(food), grams)


def _grams(item: ParsedItem, food: Food) -> Grams:
    return to_grams(
        item.quantity,
        item.unit,
        portions=[(p.label, p.grams) for p in food.portions],
        food_words=tokens(item.query),
        category=food.category,
        fat_per_100g=food.fat_g,
    )


def _clarify(question: str, options: Sequence[Choice]) -> Clarification | None:
    kcals = [o.macros.kcal for o in options]
    variance = max(kcals) - min(kcals) if kcals else 0.0
    if len(options) < 2 or variance <= CLARIFY_KCAL:
        return None
    return Clarification(question, list(options), variance)


def _states(item: ParsedItem, hits: list[Food]) -> tuple[Food | None, Food | None]:
    """The cooked and raw versions of the same food among the top results."""
    top = hits[0]
    lead = tokens(top.description)[:1]
    same = [f for f in hits if f.category == top.category and tokens(f.description)[:1] == lead]
    cooked = next((f for f in same if f.prep_state == "cooked"), None)
    raw = next((f for f in same if f.prep_state == "raw"), None)
    return cooked, raw


def _state_question(item: ParsedItem, hits: list[Food]) -> tuple[Food, Clarification | None, str]:
    top = hits[0]
    cooked, raw = _states(item, hits)
    if item.prep or top.category not in _WEIGHT_CHANGES or not (cooked and raw):
        return top, None, ""
    if top.prep_state is None:  # canned tuna is neither
        return top, None, ""
    if canonical_unit(item.unit) not in MASS_G:
        # "1 cup of rice" or "a chicken breast" is the food on the plate.
        return cooked, None, "cooked"
    grams = _grams(item, cooked).value
    word = (
        "dry" if raw.category and ("Grain" in raw.category or "Cereal" in raw.category) else "raw"
    )
    options = [Choice("Cooked", cooked, grams), Choice(word.capitalize(), raw, grams)]
    if top.prep_state == "raw" or raw.category == "Breakfast Cereals":
        options.reverse()  # oats go on the scale dry
    ask = _clarify(f"Did you weigh the {strip_methods(item.query)} {word} or cooked?", options)
    return options[0].food, ask, f"{options[0].label.lower()} weight"


def _lean_question(
    item: ParsedItem, food: Food, grams: float, pool: list[Food]
) -> Clarification | None:
    """Plain "ground beef" spans 70% to 97% lean."""
    if _LEAN.search(item.query) or "ground" not in food.description.lower():
        return None
    by_lean: dict[int, Food] = {}
    for f in pool:
        m = re.search(r"(\d+)% lean", f.description)
        if m and f.prep_state == food.prep_state and f.category == food.category:
            by_lean.setdefault(int(m[1]), f)
    wanted = [p for p in (93, 85, 80, 70) if p in by_lean][:3]
    return _clarify(
        f"How lean was the {strip_methods(item.query)}?",
        [Choice(f"{p}% lean", by_lean[p], grams) for p in wanted],
    )


def _size_question(item: ParsedItem, food: Food, g: Grams) -> Clarification | None:
    unit = canonical_unit(item.unit)
    noun = unit if unit in VAGUE_ML or unit in VAGUE_G else "portion"
    return _clarify(
        f"How big was the {noun} of {strip_methods(item.query) or item.query}?",
        [
            Choice(f"{size} · {round(x):g} g", food, round(x))
            for size, x in (("Small", g.low), ("Medium", g.value), ("Large", g.high))
        ],
    )


def resolve(db: Session, user_id: int, item: ParsedItem) -> Resolved:
    found = food_search.search(db, user_id, item.query, limit=40, prep=item.prep)
    if not found or found[0].score < MIN_SCORE:
        return Resolved(item, None, 0.0, None)
    by_id = {f.id: f for f in db.query(Food).filter(Food.id.in_([h.id for h in found]))}
    hits = [by_id[h.id] for h in found]

    food, ask_state, assumed = _state_question(item, hits)
    g = _grams(item, food)
    questions = [ask_state, _size_question(item, food, g)]
    if "ground" in food.description.lower():
        more = food_search.search(
            db, user_id, f"{item.query} lean meat crumbles", limit=60, prep=food.prep_state
        )
        pool = [*hits, *db.query(Food).filter(Food.id.in_([h.id for h in more]))]
        questions.append(_lean_question(item, food, g.value, pool))
    # One question per item: the one that moves the number most.
    asked = [q for q in questions if q]
    question = max(asked, key=lambda q: q.variance_kcal) if asked else None

    notes = [g.basis] if canonical_unit(item.unit) not in MASS_G else []
    if assumed and (ask_state is None or question is not ask_state):
        notes.append(assumed)
    return Resolved(
        item=item,
        food=food,
        grams=round(g.value, 1),
        assumption=", ".join(notes) or None,
        clarification=question,
        confident=(
            found[0].score >= CONFIDENT_SCORE and macros_of(food, g.value).kcal <= IMPLAUSIBLE_KCAL
        ),
        alternatives=[f for f in hits if f.id != food.id][:5],
    )
