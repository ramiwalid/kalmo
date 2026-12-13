"""USDA FoodData Central -> Postgres.

    python -m app.scripts.ingest_usda                 # everything (~450 MB download)
    python -m app.scripts.ingest_usda --skip-branded  # ~9 MB, generic foods only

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

from app.core.config import get_settings
from app.core.db import SessionLocal, engine
from app.models.tables import Food, FoodPortion
from app.scripts.brands import BRANDS, MAX_PER_BRAND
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

_HOUSEHOLD = re.compile(r"^\s*(\d+(?:\.\d+)?|\d+/\d+)\s*([a-z][a-z .\-]*)", re.I)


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


def branded_foods(archive: zipfile.ZipFile) -> list[Row]:
    rows: dict[str, Row] = {}
    for r in read(archive, "branded_food.csv"):
        brand = r["brand_name"] or r["brand_owner"]
        if brand.lower().replace("&", "and").replace("®", "") not in BRANDS:
            continue
        if r["discontinued_date"] or r["market_country"] not in ("United States", "US"):
            continue
        unit = r["serving_size_unit"].lower()
        row = Row(
            int(r["fdc_id"]), "branded", "", r["branded_food_category"] or None, title_case(brand)
        )
        if r["serving_size"] and unit in ("g", "grm", "gm", "ml", "mlt"):
            grams = float(r["serving_size"])
            household = r["household_serving_fulltext"].strip().lower()
            if 0 < grams < 1000:
                row.portions.append((f"serving ({household})" if household else "serving", grams))
                m = _HOUSEHOLD.match(household)
                if m:
                    top, _, bottom = m[1].partition("/")
                    count = float(top) / float(bottom or 1) if float(bottom or 1) else 0
                    if count > 0:
                        row.portions.append((m[2].strip(" ."), round(grams / count, 2)))
        rows[r["fdc_id"]] = row

    for r in read(archive, "food.csv"):
        if r["fdc_id"] in rows:
            rows[r["fdc_id"]].description = title_case(clean(r["description"]))

    # Same product re-submitted over the years: keep the newest (highest fdc_id).
    newest: dict[tuple[str, ...], str] = {}
    for key in sorted(rows, key=int):
        row = rows[key]
        if row.description:
            newest[(normalize(row.brand or ""), *sorted(set(tokens(row.description))))] = key
    per_brand: Counter[str] = Counter()
    kept = {}
    for key in sorted(newest.values(), key=int, reverse=True):
        brand = normalize(rows[key].brand or "")
        if per_brand[brand] < MAX_PER_BRAND:
            per_brand[brand] += 1
            kept[key] = rows[key]
    add_nutrients(archive, kept)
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
    atwater = 4 * protein + 4 * carb + 9 * fat
    if kcal is None:
        kcal = atwater
    if not 0 <= kcal <= 905 or max(protein, carb, fat) > 100.5 or protein + carb + fat > 106:
        return None
    if row.source == "branded":
        # Label data is user-submitted. Fibre and sugar alcohols explain kcal < Atwater.
        if kcal > atwater * 1.25 + 25 or kcal < atwater * 0.5 - 25:
            return None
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
        "fiber_g": n.get(FIBER),
        "search_text": " ".join(words),
    }


def chunks(items: list[Record], size: int) -> Iterable[list[Record]]:
    return (items[i : i + size] for i in range(0, len(items), size))


def load(rows: list[Row]) -> None:
    records = {r.fdc_id: rec for r in rows if (rec := to_record(r))}
    print(f"  {len(records):,} of {len(rows):,} rows have usable nutrition data", flush=True)
    portions = {r.fdc_id: r.portions for r in rows if r.fdc_id in records}
    started, done = time.time(), 0
    with SessionLocal() as db:
        for chunk in chunks(list(records.values()), 2000):
            texts = [f"{r['brand'] or ''} {r['description']}".strip() for r in chunk]
            for rec, vec in zip(chunk, embed_documents(texts), strict=True):
                rec["embedding"] = vec
            stmt = insert(Food).values(chunk)
            updates = {c: stmt.excluded[c] for c in chunk[0] if c != "fdc_id"}
            db.execute(stmt.on_conflict_do_update(index_elements=["fdc_id"], set_=updates))
            ids = defaultdict(
                int,
                db.execute(
                    select(Food.fdc_id, Food.id).where(
                        Food.fdc_id.in_([r["fdc_id"] for r in chunk])
                    )
                ).all(),
            )
            db.execute(delete(FoodPortion).where(FoodPortion.food_id.in_(ids.values())))
            new = [
                {"food_id": food_id, "seq": i, "label": label, "grams": grams}
                for fdc, food_id in ids.items()
                for i, (label, grams) in enumerate(portions[fdc or 0])
            ]
            if new:
                db.execute(insert(FoodPortion), new)
            db.commit()
            done += len(chunk)
            print(f"  {done:,}/{len(records):,} ({time.time() - started:.0f}s)", flush=True)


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
        db.commit()


if __name__ == "__main__":
    main()
