"""Turn "2 cups", "a bowl" or "1 medium" of a given food into grams, with a plausible range.

The range is what drives clarification: an exact weight has none, "a bowl" has a wide one.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from app.services.text import singular, tokens

MASS_G = {"g": 1.0, "kg": 1000.0, "oz": 28.35, "lb": 453.6, "mg": 0.001}
VOLUME_ML = {
    "ml": 1.0,
    "l": 1000.0,
    "tsp": 4.93,
    "tbsp": 14.79,
    "fl oz": 29.57,
    "cup": 236.6,
    "pint": 473.0,
}
# (low, usual, high) in ml
VAGUE_ML = {
    "bowl": (240.0, 360.0, 480.0),
    "glass": (200.0, 240.0, 350.0),
    "mug": (240.0, 300.0, 400.0),
    "splash": (5.0, 15.0, 30.0),
    "drizzle": (5.0, 10.0, 15.0),
    "dollop": (15.0, 30.0, 45.0),
    "spoonful": (10.0, 15.0, 25.0),
    "plate": (300.0, 400.0, 600.0),
}
VAGUE_G = {"handful": (25.0, 35.0, 50.0), "pinch": (0.3, 0.5, 1.0)}

_ALIASES = {
    "gram": "g",
    "gr": "g",
    "gm": "g",
    "kilogram": "kg",
    "kilo": "kg",
    "ounce": "oz",
    "pound": "lb",
    "milliliter": "ml",
    "millilitre": "ml",
    "liter": "l",
    "litre": "l",
    "teaspoon": "tsp",
    "tablespoon": "tbsp",
    "tb": "tbsp",
    "tbs": "tbsp",
    "c": "cup",
    "floz": "fl oz",
    "fluid ounce": "fl oz",
    "pc": "piece",
    "bottle": "bottle",
    "tin": "can",
    "rasher": "slice",
    "filet": "fillet",
    "sm": "small",
    "med": "medium",
    "lg": "large",
    "container": "container",
    "pot": "container",
    "tub": "container",
    "pack": "package",
    "packet": "packet",
    "bag": "package",
    "portion": "serving",
    "square": "square",
}
COUNT_UNITS = frozenset(
    "slice piece can bottle container package packet bar scoop fillet breast thigh drumstick wing "
    "stick link patty serving small medium large stalk spear clove strip cookie cracker egg ear "
    "head leaf sandwich bun roll square wedge".split()
)
UNITS = (
    frozenset(MASS_G)
    | frozenset(VOLUME_ML)
    | frozenset(VAGUE_ML)
    | frozenset(VAGUE_G)
    | COUNT_UNITS
)

# Typical weights used only when USDA lists no matching portion.
_FALLBACK_COUNT_G = {
    "scoop": 31.0,
    "slice": 30.0,
    "can": 355.0,
    "bottle": 500.0,
    "bar": 55.0,
    "breast": 172.0,
    "fillet": 170.0,
    "thigh": 110.0,
    "clove": 3.0,
    "egg": 50.0,
}
_MEAT = (
    "Poultry Products",
    "Beef Products",
    "Pork Products",
    "Finfish and Shellfish Products",
    "Lamb, Veal, and Game Products",
)


@dataclass(frozen=True)
class Grams:
    low: float
    value: float
    high: float
    basis: str  # shown to the user, e.g. "2 × slice, 27 g each"


def canonical_unit(word: str | None) -> str | None:
    if not word:
        return None
    w = " ".join(word.lower().strip(" .").split())
    if w in UNITS:
        return w
    if w in _ALIASES:
        return _ALIASES[w]
    w = " ".join(singular(x) for x in w.split())
    if w in UNITS:
        return w
    return _ALIASES.get(w)


Portions = Sequence[tuple[str, float]]


def _density(portions: Portions, category: str | None, fat_per_100g: float) -> Grams:
    """Grams per ml, from any cup/tbsp/tsp portion USDA lists, else from the kind of food."""
    prefixes = {
        "cup": 236.6,
        "tbsp": 14.79,
        "tablespoon": 14.79,
        "tsp": 4.93,
        "teaspoon": 4.93,
        "fl oz": 29.57,
    }
    found = [
        g / ml for label, g in portions for p, ml in prefixes.items() if label.lower().startswith(p)
    ]
    if found:
        return Grams(found[0], found[0], found[0], "")
    if fat_per_100g > 90:
        return Grams(0.92, 0.92, 0.92, "")
    if category and any(w in category for w in ("Beverage", "Milk", "Drink", "Soup", "Juice")):
        return Grams(1.0, 1.0, 1.0, "")
    return Grams(0.4, 0.65, 1.0, "")


def _match(portions: Portions, wanted: str) -> float | None:
    """A portion whose label leads with the wanted word ("slice", "large", "breast, ...")."""
    if wanted == "strip" and (as_slice := _match(portions, "slice")):
        return as_slice
    for label, grams in portions:
        head = label.lower().split(",")[0].split("(")[0]
        words = tokens(head)
        if words and (words[0] == wanted or (len(words) <= 3 and wanted in words)):
            return grams
    return None


def to_grams(
    quantity: float | None,
    unit: str | None,
    *,
    portions: Portions,
    food_words: Sequence[str] = (),
    category: str | None = None,
    fat_per_100g: float = 0.0,
) -> Grams:
    unit = canonical_unit(unit) or (unit and singular(unit.lower())) or None
    stated = quantity is not None
    n = quantity if quantity is not None else 1.0
    count = f"{n:g}"

    if unit in MASS_G:
        exact = n * MASS_G[unit]
        return Grams(exact, exact, exact, f"{count} {unit}")
    if unit in VAGUE_G:
        low, mid, high = VAGUE_G[unit]
        return Grams(n * low, n * mid, n * high, f"{count} {unit}, about {n * mid:.0f} g")
    if unit in VOLUME_ML or unit in VAGUE_ML:
        d = _density(portions, category, fat_per_100g)
        low, mid, high = VAGUE_ML[unit] if unit in VAGUE_ML else (VOLUME_ML[unit],) * 3
        if unit == "glass" and "wine" in food_words:
            low, mid, high = 120.0, 148.0, 200.0
        return Grams(
            n * low * d.low,
            n * mid * d.value,
            n * high * d.high,
            f"{count} {unit}, about {n * mid * d.value:.0f} g",
        )

    # A "breast" or "fillet" varies in size; an egg, a can or a slice of bacon doesn't.
    varies = category in _MEAT and unit not in ("slice", "strip", "can", "link", "patty", "package")
    spread = 0.25 if varies else 0.0
    if unit:
        each = _match(portions, unit) or _FALLBACK_COUNT_G.get(unit)
        if each and unit not in ("serving", "piece"):
            return Grams(
                n * each * (1 - spread),
                n * each,
                n * each * (1 + spread),
                f"{count} × {unit}, {each:.0f} g each",
            )

    if not stated and unit is None:
        assumed = _unstated(portions, food_words, category, fat_per_100g)
        if assumed:
            return assumed

    if unit in (None, "piece", "serving"):
        # "2 eggs", "1 bagel": the ordinary size, then the food's own noun.
        nouns = [w for w in food_words if w not in ("raw", "cooked")]
        for wanted in [
            *["serving"] * (unit == "serving"),
            *["large"] * ("egg" in nouns),
            "medium",
            *reversed(nouns),
            *("item", "sandwich", "container", "each", "whole", "serving"),
        ]:
            found = _match(portions, wanted)
            if found:
                return Grams(
                    n * found * (1 - spread),
                    n * found,
                    n * found * (1 + spread),
                    f"{count} × {wanted}, {found:.0f} g each",
                )

    # Nothing to go on: USDA's first household portion, otherwise 100 g, with an honest range.
    usable = [g for label, g in portions if 15 <= g <= 400 and not label.startswith("oz")]
    guess = n * (usable[0] if usable else 100.0)
    if n >= 4:  # "10 crackers" is one snack, not ten servings
        guess = min(guess, 100.0)
    return Grams(0.5 * guess, guess, 1.6 * guess, f"guessed {guess:.0f} g")


_SPOONED = ("Fats and Oils", "Spread", "Butter", "Dressing", "Condiment", "Syrup", "Jam", "Ketchup")


def _unstated(
    portions: Portions, food_words: Sequence[str], category: str | None, fat_per_100g: float
) -> Grams | None:
    """No amount given at all: "toast with butter", "coffee"."""
    category = category or ""
    if fat_per_100g > 60 or any(w in category for w in _SPOONED):
        tbsp = _match(portions, "tbsp") or _match(portions, "tablespoon") or 14.0
        return Grams(0.5 * tbsp, tbsp, 2 * tbsp, f"assumed 1 tbsp ({tbsp:.0f} g)")
    if "Sweets" in category or "Sauces" in category:
        spoon = _match(portions, "tbsp") or _match(portions, "tablespoon")
        if spoon:
            return Grams(0.5 * spoon, spoon, 2 * spoon, f"assumed 1 tbsp ({spoon:.0f} g)")
    if "Beverage" in category and not {"powder", "whey", "wine", "beer"} & set(food_words):
        ml = VOLUME_ML["cup"] * _density(portions, category, fat_per_100g).value
        return Grams(0.8 * ml, ml, 1.5 * ml, f"assumed 1 cup ({ml:.0f} g)")
    return None
