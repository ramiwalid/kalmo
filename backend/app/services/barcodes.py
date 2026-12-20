"""Barcode -> food. USDA's branded foods first; then Open Food Facts, whose answer is kept.

Open Food Facts (openfoodfacts.org) is a free, worldwide product database under the Open Database
License. It is only asked about codes we don't have, so the app keeps working without it.
"""

import json
import logging
import re
import urllib.error
import urllib.request
from dataclasses import dataclass

from sqlalchemy import case, select
from sqlalchemy.orm import Session

from app.models.tables import Food, FoodBarcode, FoodPortion
from app.services import labels
from app.services.embeddings import embed_documents
from app.services.text import tokens

logger = logging.getLogger(__name__)

API = "https://world.openfoodfacts.org/api/v2/product/{code}.json?fields={fields}"
FIELDS = "product_name,product_name_en,generic_name,brands,nutriments,serving_quantity,serving_size"
# Open Food Facts asks apps to name themselves.
USER_AGENT = "Kalmo/1.0 (nutrition tracker)"
TIMEOUT_S = 6


class Unavailable(Exception):
    """Open Food Facts didn't answer, so we can't say the product doesn't exist."""


def normalize(code: str) -> str:
    """UPC-A, EAN-13 and GTIN-14 spellings of one product differ only in leading zeros."""
    return re.sub(r"\D", "", code).lstrip("0")


def find(db: Session, user_id: int, code: str) -> Food | None:
    """The user's own food for this code first, then USDA's, then one fetched earlier."""
    return db.scalars(
        select(Food)
        .join(FoodBarcode, FoodBarcode.food_id == Food.id)
        .where(
            FoodBarcode.code == normalize(code),
            Food.owner_id.is_(None) | (Food.owner_id == user_id),
        )
        .order_by(
            Food.owner_id.is_(None),
            case((Food.source == "off", 1), else_=0),
            Food.id.desc(),
        )
        .limit(1)
    ).first()


@dataclass(frozen=True)
class Product:
    name: str
    brand: str | None
    kcal: float
    protein_g: float
    carb_g: float
    fat_g: float
    fiber_g: float | None
    portions: list[tuple[str, float]]


def _number(value: object) -> float | None:
    try:
        x = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return x if x == x else None  # NaN


def parse(data: dict[str, object]) -> Product | None:
    """A usable product from an Open Food Facts answer, or None if its numbers can't be trusted."""
    if data.get("status") != 1 or not isinstance(data.get("product"), dict):
        return None
    p: dict[str, object] = data["product"]  # type: ignore[assignment]
    n = p.get("nutriments")
    if not isinstance(n, dict):
        return None
    name = next(
        (
            str(p[k]).strip()
            for k in ("product_name_en", "product_name", "generic_name")
            if p.get(k)
        ),
        "",
    )
    protein, carb, fat = (_number(n.get(f"{k}_100g")) for k in ("proteins", "carbohydrates", "fat"))
    kcal = _number(n.get("energy-kcal_100g"))
    if kcal is None and (kj := _number(n.get("energy_100g"))) is not None:
        kcal = kj / 4.184
    if not name or protein is None or carb is None or fat is None or kcal is None:
        return None
    if not labels.plausible(kcal, protein, carb, fat):
        return None
    brand = str(p.get("brands") or "").split(",")[0].strip() or None
    fiber = _number(n.get("fiber_100g"))
    serving = _number(p.get("serving_quantity"))
    portions = labels.serving_portions(serving, str(p.get("serving_size") or "")) if serving else []
    return Product(
        name=name[:200],
        brand=brand[:80] if brand else None,
        kcal=round(kcal, 1),
        protein_g=round(protein, 2),
        carb_g=round(carb, 2),
        fat_g=round(fat, 2),
        fiber_g=round(min(fiber, carb), 2) if fiber is not None and fiber >= 0 else None,
        portions=portions,
    )


def fetch(code: str) -> dict[str, object] | None:
    """Open Food Facts' answer for one code; None when it has no such product."""
    request = urllib.request.Request(
        API.format(code=code, fields=FIELDS), headers={"User-Agent": USER_AGENT}
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            answer: dict[str, object] = json.load(response)
            return answer
    except urllib.error.HTTPError as e:
        if e.code == 404:  # its answer for an unknown product
            return None
        logger.warning("Open Food Facts answered %s for a barcode", e.code)
        raise Unavailable from e
    except (OSError, ValueError) as e:
        logger.warning("Could not reach Open Food Facts: %s", e)
        raise Unavailable from e


def lookup(db: Session, user_id: int, code: str) -> Food | None:
    """A known food, or one imported from Open Food Facts for everyone. None: nobody knows it."""
    if food := find(db, user_id, code):
        return food
    data = fetch(re.sub(r"\D", "", code))
    product = parse(data) if data else None
    if product is None:
        return None
    label = f"{product.brand or ''} {product.name}".strip()
    food = Food(
        owner_id=None,
        source="off",
        description=product.name,
        brand=product.brand,
        kcal=product.kcal,
        protein_g=product.protein_g,
        carb_g=product.carb_g,
        fat_g=product.fat_g,
        fiber_g=product.fiber_g,
        search_text=" ".join(tokens(label)),
        embedding=next(iter(embed_documents([label]))),
        portions=[
            FoodPortion(seq=i, label=label, grams=grams)
            for i, (label, grams) in enumerate(product.portions)
        ],
    )
    db.add(food)
    db.flush()
    db.add(FoodBarcode(code=normalize(code), food_id=food.id))
    db.commit()
    return food
