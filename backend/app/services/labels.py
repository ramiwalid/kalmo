"""Nutrition-label data from outside sources: whether to trust it, and its serving sizes.

Shared by the USDA ingest and Open Food Facts barcode lookups, so both accept the same foods.
"""

import re

_HOUSEHOLD = re.compile(r"^\s*(\d+(?:\.\d+)?|\d+/\d+)\s*([a-z][a-z .\-]*)", re.I)
# "30 g", "(240 ml)", "1 oz (28g)": weights already shown next to the label.
_WEIGHT = re.compile(r"\(?\s*\d+(?:[.,]\d+)?\s*(?:g|gr|grams?|ml|oz|fl\.? ?oz)\b\.?\s*\)?", re.I)


def plausible(kcal: float, protein: float, carb: float, fat: float) -> bool:
    """Per-100 g numbers a real food could have. Labels are often typed in by hand."""
    if not 0 <= kcal <= 905 or min(protein, carb, fat) < 0:
        return False
    if max(protein, carb, fat) > 100.5 or protein + carb + fat > 106:
        return False
    # Fibre and sugar alcohols explain kcal below Atwater; far outside it is a typo.
    atwater = 4 * protein + 4 * carb + 9 * fat
    return atwater * 0.5 - 25 <= kcal <= atwater * 1.25 + 25


def serving_portions(grams: float, household: str) -> list[tuple[str, float]]:
    """The label's serving, then one of its household unit: ("serving (2 slices)", 60),
    ("slices", 30). Empty when the weight isn't believable."""
    if not 0 < grams < 1000:
        return []
    household = _WEIGHT.sub(" ", household.strip().lower())
    household = re.sub(r"\s+", " ", household).strip(" ,.()")
    portions = [(f"serving ({household})" if household else "serving", round(grams, 2))]
    m = _HOUSEHOLD.match(household)
    if m:
        top, _, bottom = m[1].partition("/")
        count = float(top) / float(bottom or 1) if float(bottom or 1) else 0
        unit = m[2].strip(" .")
        if count > 0 and unit:
            portions.append((unit, round(grams / count, 2)))
    return portions
