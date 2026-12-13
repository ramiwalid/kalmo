"""Rule-based parser for typed or dictated food logs.

Used when no Claude credentials are configured, and as the baseline in the eval suite.
"""

import re
from dataclasses import dataclass

from app.services.units import UNITS, canonical_unit

_FRACTIONS = {"½": "1/2", "¼": "1/4", "¾": "3/4", "⅓": "1/3", "⅔": "2/3", "⅛": "1/8"}
_NUMBER_WORDS = {
    "a": 1.0,
    "an": 1.0,
    "one": 1.0,
    "two": 2.0,
    "three": 3.0,
    "four": 4.0,
    "five": 5.0,
    "six": 6.0,
    "seven": 7.0,
    "eight": 8.0,
    "nine": 9.0,
    "ten": 10.0,
    "dozen": 12.0,
    "half": 0.5,
    "couple": 2.0,
    "few": 3.0,
    "quarter": 0.25,
}
_NUM = r"\d+(?:\.\d+)?(?:\s*/\s*\d+)?(?:\s+\d+/\d+)?"
_MEALS = {
    "breakfast": "breakfast",
    "brekkie": "breakfast",
    "brunch": "breakfast",
    "lunch": "lunch",
    "dinner": "dinner",
    "supper": "dinner",
    "tea": "dinner",
    "snack": "snack",
    "dessert": "snack",
}
# "and"/"with" inside these names doesn't separate two foods.
_COMPOUNDS = [
    "mac and cheese",
    "macaroni and cheese",
    "peanut butter and jelly",
    "half and half",
    "cookies and cream",
    "fish and chips",
    "pork and beans",
    "rice and beans",
    "salt and vinegar",
    "ham and cheese",
    "biscuits and gravy",
    "chicken and waffles",
    "sour cream and onion",
    "bacon egg and cheese",
    "bread and butter pickles",
    "ben and jerry",
]
_LEAD_IN = re.compile(
    r"^(?:(?:grabbed|was|were|is|so|ok|okay|hey|today|yesterday|then|also|plus|and|about|around|roughly|approximately|approx|maybe|just|like"
    r"|i|i've|ive|we|had|ate|eaten|eating|drank|having|log|logged|add|track|got|some|my|the|for|of|was|it)\b[\s,:]*)+",
    re.I,
)
_RAW = re.compile(r"\b(raw|uncooked|dry weight|dry)\b", re.I)
_COOKED = re.compile(
    r"\b(cooked|grilled|baked|roasted|boiled|steamed|broiled|pan[- ]seared|seared|air[- ]fried)\b",
    re.I,
)


@dataclass(frozen=True)
class ParsedItem:
    text: str
    query: str
    quantity: float | None = None
    unit: str | None = None
    prep: str | None = None  # raw | cooked
    meal: str | None = None


def _number(s: str) -> float:
    total = 0.0
    for part in re.sub(r"\s*/\s*", "/", s).split():
        top, _, bottom = part.partition("/")
        total += float(top) / (float(bottom) if bottom and float(bottom) else 1.0)
    return total


def _split(text: str) -> list[str]:
    text = re.sub(r"\bw/o\b", "without", text, flags=re.I)
    text = re.sub(r"\bw/|\bw\b(?=\s)", " with ", text, flags=re.I)
    text = re.sub(r"(?<=\w)\s+n\s+(?=\w)", " and ", text, flags=re.I)
    text = re.sub(r"\bpb ?(?:&|and|n) ?j\b", "peanut butter and jelly sandwich", text, flags=re.I)
    for i, name in enumerate(_COMPOUNDS):
        text = re.sub(rf"\b{name}\b", f"§{i}§", text, flags=re.I)
    parts = re.split(
        r"[,;\n+]|\.(?=\s|$)|\b(?:and|with|plus|then|topped with|on top of)\b|&"
        r"|\bin\b(?=\s+(?:an?\s+)?\d)|\bon\b(?=\s+(?:an?|\d|some|two|toast|white|whole|rye|sourdough)\b)",
        text,
        flags=re.I,
    )
    return [re.sub(r"§(\d+)§", lambda m: _COMPOUNDS[int(m[1])], p).strip() for p in parts]


def _quantity(words: list[str]) -> tuple[float | None, str | None, list[str]]:
    """Leading "<number> [x] [size/unit] [of]"."""
    value: float | None = None
    while words:
        head = words[0].lower()
        if re.fullmatch(r"\d+(?:\.\d+)?(?:/\d+)?", head):
            value = _number(head) + (value if value and "/" in head else 0.0)
        elif head == "quarter" and canonical_unit(words[1] if words[1:] else "") not in UNITS:
            break  # "quarter pounder"
        elif head in _NUMBER_WORDS and not (value is None and len(words) == 1):
            n = _NUMBER_WORDS[head]
            value = n if value is None or head not in ("dozen", "half", "quarter") else value * n
            if words[1:2] == ["a"] or words[1:2] == ["an"]:
                words = words[1:]
        elif head == "x" and value is not None:
            pass
        else:
            break
        words = words[1:]

    while len(words) > 1 and words[0].lower() in ("of", "heaping", "level", "full"):
        words = words[1:]
    unit = None
    for size in (2, 1):
        candidate = canonical_unit(" ".join(words[:size]))
        # A trailing food word isn't a unit: "2 eggs", "1 chicken breast".
        if candidate and len(words) > size and candidate != "egg":
            unit, words = candidate, words[size:]
            break
    if unit in ("small", "medium", "large") and len(words) > 1:
        inner = canonical_unit(words[0])
        if inner and inner not in ("small", "medium", "large", "egg"):
            unit, words = inner, words[1:]
    while words and words[0].lower() in ("of", "the", "a", "my", "some"):
        words = words[1:]
    return value, unit, words


def parse(text: str) -> list[ParsedItem]:
    for glyph, plain in _FRACTIONS.items():
        text = text.replace(glyph, f" {plain}")
    text = re.sub(r"\bfl\.?\s*oz\b\.?", "floz", text, flags=re.I)
    text = re.sub(
        rf"({_NUM})\s*(g|grams?|kg|oz|ml|lbs?|tbsp|tsp|cups?|floz)\b", r"\1 \2", text, flags=re.I
    )

    # "protein shake: 2 scoops whey, ..." is a title followed by its ingredients.
    text = re.sub(
        r"\b(?!(?:breakfast|lunch|dinner|snack)\b)[a-z][a-z ]{2,30}:\s*(?=\d|an?\b|half\b)",
        "",
        text,
        flags=re.I,
    )

    meal: str | None = None
    items = []
    for part in _split(text):
        said = re.search(rf"\b(?:for |at |as a |as )?({'|'.join(_MEALS)})\b:?", part, re.I)
        if said and not re.search(r"\b(green|iced|black|herbal)\s+tea\b|\btea$", part, re.I):
            meal = _MEALS[said[1].lower()]
            part = (part[: said.start()] + " " + part[said.end() :]).strip()
        part = _LEAD_IN.sub("", part).strip(" .!?-")
        if not part:
            continue
        original = part
        # "chicken breast (200 g)", "chicken breast 200 g"
        trailing = re.search(
            rf"[\s(]+({_NUM})\s*(g|grams?|kg|oz|ml|lbs?|cups?|tbsp|tsp|floz|slices?|scoops?)\s*\)?$",
            part,
            re.I,
        )
        if trailing:
            part = f"{trailing[1]} {trailing[2]} {part[: trailing.start()]}"
        quantity, unit, words = _quantity(part.split())
        food = " ".join(words).strip(" ()")
        if not food or not re.search(r"[a-z]{2}", food, re.I):
            continue
        prep = "raw" if _RAW.search(food) else "cooked" if _COOKED.search(food) else None
        items.append(ParsedItem(original, food, quantity, unit, prep, meal))
    return items
