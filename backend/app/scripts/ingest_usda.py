"""USDA FoodData Central -> Postgres.

    python -m app.scripts.ingest_usda                 # everything (~450 MB download)
    python -m app.scripts.ingest_usda --skip-branded  # ~9 MB, generic foods only

Branded foods: every US product that is still sold, once per brand and name, with all its
barcodes. Brands in brands.py are searched like generic foods; the long tail (store brands,
small bakeries) has its own word index (see tables.Food). The database comes to about 1 GB,
and the embeddings make the first run take about 25 minutes.

Safe to re-run: rows are upserted on fdc_id, so food ids and log history survive.
Set DATABASE_URL to load a hosted database from your own machine.
"""

import argparse
import csv
import io
import re
import sys
import time
import urllib.request
import zipfile
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import delete, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import SessionLocal, engine
from app.models.tables import Food, FoodBarcode, FoodPortion
from app.scripts.brands import BRANDS, MAX_PER_BRAND, MAX_PER_NAME
from app.services import barcodes, labels
from app.services.embeddings import embed_documents
from app.services.text import normalize, prep_state, tokens

BASE_URL = "https://fdc.nal.usda.gov/fdc-datasets"
SR_LEGACY = "FoodData_Central_sr_legacy_food_csv_2018-04.zip"
# Pinned: the 2026-10-29 Foundation archive was published without food.csv/food_nutrient.csv.
FOUNDATION = "FoodData_Central_foundation_food_csv_2026-04-30.zip"
BRANDED = "FoodData_Central_branded_food_csv_2026-10-29.zip"

PROTEIN, FAT, FIBER = "1003", "1004", "1079"
CARB = ("1005", "1050")  # by difference, by summation
ENERGY = ("2048", "1008", "2047")  # Atwater specific, plain kcal, Atwater general
WANTED = {PROTEIN, FAT, FIBER, *CARB, *ENERGY}
SERVING_UNITS = ("g", "grm", "gm", "ml", "mlt")


Record = dict[str, object]


@dataclass
class Row:
    fdc_id: int
    source: str
    description: str
    category: str | None
    brand: str | None = None
    nutrients: dict[str, float] = field(default_factory=dict)
    portions: list[tuple[str, float]] = field(default_factory=list)
    barcodes: set[str] = field(default_factory=set)
    long_tail: bool = False  # see tables.Food


def fetch(name: str, folder: Path) -> zipfile.ZipFile:
    path = folder / name
    if not path.exists():
        print(f"Downloading {name} ...", flush=True)
        partial = path.with_suffix(".part")
        urllib.request.urlretrieve(f"{BASE_URL}/{name}", partial)
        partial.rename(path)
    return zipfile.ZipFile(path)


def read(archive: zipfile.ZipFile, name: str) -> Iterator[dict[str, str]]:
    member = next((n for n in archive.namelist() if n.endswith("/" + name)), None)
    if member is None:
        raise SystemExit(
            f"{archive.filename} has no {name}. USDA sometimes publishes "
            "incomplete archives: pin a different release in ingest_usda.py."
        )
    with archive.open(member) as raw:
        yield from csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8", newline=""))


def clean(description: str) -> str:
    description = re.sub(r"\s*\(Includes foods for USDA.*?\)", "", description)
    return re.sub(r"\s+", " ", description).strip(" ,")


def add_nutrients(archive: zipfile.ZipFile, rows: dict[str, Row]) -> None:
    for r in read(archive, "food_nutrient.csv"):
        if r["nutrient_id"] in WANTED and r["fdc_id"] in rows and r["amount"]:
            rows[r["fdc_id"]].nutrients[r["nutrient_id"]] = float(r["amount"])


def generic_foods(archive: zipfile.ZipFile, data_type: str, source: str) -> list[Row]:
    categories = {r["id"]: r["description"] for r in read(archive, "food_category.csv")}
    units = {r["id"]: r["name"] for r in read(archive, "measure_unit.csv")}
    rows = {
        r["fdc_id"]: Row(
            int(r["fdc_id"]),
            source,
            clean(r["description"]),
            categories.get(r["food_category_id"]),
        )
        for r in read(archive, "food.csv")
        if r["data_type"] == data_type
    }
    add_nutrients(archive, rows)
    for r in read(archive, "food_portion.csv"):
        row = rows.get(r["fdc_id"])
        amount, grams = float(r["amount"] or 1), float(r["gram_weight"] or 0)
        unit = units.get(r["measure_unit_id"], "")
        unit = "" if unit in ("undetermined", "") else unit
        label = " ".join(filter(None, [unit, r["modifier"] or r["portion_description"]])).strip()
        if row and label and grams > 0 and amount > 0 and "racc" not in label.lower():
            row.portions.append((label, round(grams / amount, 2)))
    return list(rows.values())


def title_case(s: str) -> str:
    return " ".join(w.capitalize() for w in s.split()) if s.isupper() else s


def _brand_key(brand: str) -> str:
    return brand.lower().replace("&", "and").replace("®", "")


def branded_foods(archive: zipfile.ZipFile) -> list[Row]:
    """One row per brand and product name (the newest submission), carrying every barcode the
    product was sold under. Kept lean: the file has two million rows."""
    # fdc_id -> (brand, barcode) for products still on sale in the US.
    listed: dict[str, tuple[str, str]] = {}
    for r in read(archive, "branded_food.csv"):
        if r["discontinued_date"] or r["market_country"] not in ("United States", "US"):
            continue
        brand = sys.intern(r["brand_name"] or r["brand_owner"])
        if brand:
            listed[r["fdc_id"]] = (brand, barcodes.normalize(r["gtin_upc"]))

    # The same product re-submitted over the years: keep the newest (highest fdc_id).
    newest: dict[tuple[str, tuple[str, ...]], tuple[int, str]] = {}
    codes: defaultdict[tuple[str, tuple[str, ...]], set[str]] = defaultdict(set)
    for r in read(archive, "food.csv"):
        if (entry := listed.get(r["fdc_id"])) is None:
            continue
        brand, code = entry
        description = title_case(clean(r["description"]))
        if not description:
            continue
        key = (normalize(brand), tuple(sorted(set(tokens(description)))))
        if code:
            codes[key].add(code)
        if key not in newest or int(r["fdc_id"]) > newest[key][0]:
            newest[key] = (int(r["fdc_id"]), description)

    # Popular brands keep up to MAX_PER_BRAND products. A name sold by many small brands
    # ("Lavash Bread") is kept MAX_PER_NAME times, so search results aren't one food repeated.
    per_brand: Counter[str] = Counter()
    per_name: Counter[tuple[str, ...]] = Counter()
    kept: dict[str, Row] = {}
    for key, (fdc_id, description) in sorted(newest.items(), key=lambda kv: -kv[1][0]):
        brand_norm, name = key
        brand = listed[str(fdc_id)][0]
        popular = _brand_key(brand) in BRANDS
        if popular:
            per_brand[brand_norm] += 1
            if per_brand[brand_norm] > MAX_PER_BRAND:
                continue
        else:
            per_name[name] += 1
            if per_name[name] > MAX_PER_NAME:
                continue
        kept[str(fdc_id)] = Row(
            fdc_id,
            "branded",
            description,
            None,
            title_case(brand),
            barcodes=codes[key],
            long_tail=not popular,
        )
    del listed, newest, codes

    for r in read(archive, "branded_food.csv"):
        if (row := kept.get(r["fdc_id"])) is None:
            continue
        row.category = r["branded_food_category"] or None
        if r["serving_size"] and r["serving_size_unit"].lower() in SERVING_UNITS:
            row.portions = labels.serving_portions(
                float(r["serving_size"]), r["household_serving_fulltext"]
            )
    add_nutrients(archive, kept)
    print(f"  {sum(not r.long_tail for r in kept.values()):,} from listed brands", flush=True)
    return list(kept.values())


def to_record(row: Row) -> Record | None:
    """Per-100 g record, or None when the numbers can't be trusted."""
    n = row.nutrients
    protein, fat = n.get(PROTEIN), n.get(FAT)
    if protein is None or fat is None:
        return None
    carb = next((n[c] for c in CARB if c in n), None)
    kcal = next((n[e] for e in ENERGY if e in n), None)
    if carb is None:
        if row.source == "branded" or kcal is None:
            return None
        carb = 0.0  # plain meat and fish: carbohydrate is not reported
    carb = max(0.0, carb)
    if kcal is None:
        kcal = 4 * protein + 4 * carb + 9 * fat
    if not 0 <= kcal <= 905 or max(protein, carb, fat) > 100.5 or protein + carb + fat > 106:
        return None
    # Label data is user-submitted.
    if row.source == "branded" and not labels.plausible(kcal, protein, carb, fat):
        return None
    fiber = n.get(FIBER)
    words = tokens(f"{row.brand or ''} {row.description}")
    return {
        "fdc_id": row.fdc_id,
        "source": row.source,
        "description": row.description,
        "brand": row.brand,
        "category": row.category,
        "prep_state": prep_state(row.description) if row.source != "branded" else None,
        "kcal": round(kcal, 1),
        "protein_g": round(protein, 2),
        "carb_g": round(carb, 2),
        "fat_g": round(fat, 2),
        "fiber_g": min(fiber, carb) if fiber is not None and fiber >= 0 else None,
        "search_text": " ".join(words),
        "long_tail": row.long_tail,
    }


def chunks(items: list[Record], size: int) -> Iterable[list[Record]]:
    return (items[i : i + size] for i in range(0, len(items), size))


def load(rows: list[Row]) -> None:
    records = {r.fdc_id: rec for r in rows if (rec := to_record(r))}
    print(f"  {len(records):,} of {len(rows):,} rows have usable nutrition data", flush=True)
    by_id = {r.fdc_id: r for r in rows if r.fdc_id in records}
    started, done = time.time(), 0
    for chunk in chunks(list(records.values()), 2000):
        # A home connection to a hosted database drops now and then over a long run: start the
        # chunk again on a fresh connection. Each chunk is one transaction, so nothing is half-done.
        for attempt in range(6):
            try:
                with SessionLocal() as db:
                    store(db, chunk, by_id)
                break
            except OperationalError as e:
                if attempt == 5:
                    raise
                print(f"  connection lost ({type(e.orig).__name__}), retrying", flush=True)
                engine.dispose()
                time.sleep(10 * 2**attempt)
        done += len(chunk)
        print(f"  {done:,}/{len(records):,} ({time.time() - started:.0f}s)", flush=True)


def store(db: Session, chunk: list[Record], by_id: dict[int, Row]) -> None:
    text_of = {r["fdc_id"]: f"{r['brand'] or ''} {r['description']}".strip() for r in chunk}
    # Embeddings are most of a run's time. A food already stored under the same words keeps its
    # own, so a second run (or one resuming after an interruption) only embeds what changed.
    stored = db.execute(
        select(Food.fdc_id, Food.brand, Food.description, Food.embedding).where(
            Food.fdc_id.in_(list(text_of)), Food.embedding.is_not(None)
        )
    ).all()
    by_fdc = {r["fdc_id"]: r for r in chunk}
    for fdc, brand, description, vec in stored:
        rec = by_fdc[fdc]
        if "embedding" not in rec and f"{brand or ''} {description}".strip() == text_of[fdc]:
            rec["embedding"] = vec
    missing = [r for r in chunk if "embedding" not in r]
    for rec, vec in zip(
        missing, embed_documents([text_of[r["fdc_id"]] for r in missing]), strict=True
    ):
        rec["embedding"] = vec
    stmt = insert(Food).values(chunk)
    updates = {c: stmt.excluded[c] for c in chunk[0] if c != "fdc_id"}
    db.execute(stmt.on_conflict_do_update(index_elements=["fdc_id"], set_=updates))
    ids = defaultdict(
        int,
        db.execute(
            select(Food.fdc_id, Food.id).where(Food.fdc_id.in_([r["fdc_id"] for r in chunk]))
        ).all(),
    )
    db.execute(delete(FoodPortion).where(FoodPortion.food_id.in_(ids.values())))
    new = [
        {"food_id": food_id, "seq": i, "label": label, "grams": grams}
        for fdc, food_id in ids.items()
        for i, (label, grams) in enumerate(by_id[fdc or 0].portions)
    ]
    if new:
        db.execute(insert(FoodPortion), new)
    db.execute(delete(FoodBarcode).where(FoodBarcode.food_id.in_(ids.values())))
    codes = [
        {"code": code, "food_id": food_id}
        for fdc, food_id in ids.items()
        for code in by_id[fdc or 0].barcodes
    ]
    if codes:
        db.execute(insert(FoodBarcode).on_conflict_do_nothing(), codes)
    db.commit()


def main() -> None:
    csv.field_size_limit(sys.maxsize)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-branded", action="store_true")
    args = parser.parse_args()
    folder = get_settings().data_dir / "usda"
    folder.mkdir(parents=True, exist_ok=True)

    print(f"Loading into {engine.url.host or 'local'}/{engine.url.database}", flush=True)
    print("SR Legacy", flush=True)
    load(generic_foods(fetch(SR_LEGACY, folder), "sr_legacy_food", "sr_legacy"))
    print("Foundation", flush=True)
    load(generic_foods(fetch(FOUNDATION, folder), "foundation_food", "foundation"))
    if not args.skip_branded:
        print("Branded (reads a 1.5 GB nutrient file, about a minute)", flush=True)
        load(branded_foods(fetch(BRANDED, folder)))
    with SessionLocal() as db:
        db.execute(text("ANALYZE foods"))
        db.execute(text("REFRESH MATERIALIZED VIEW CONCURRENTLY food_words"))
        db.commit()


if __name__ == "__main__":
    main()
