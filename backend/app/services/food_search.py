"""Hybrid food search: pg_trgm for spelling, pgvector for meaning, reranked in Python.

1. Index-backed candidate lists from Postgres: typo-tolerant token matches and nearest
   embeddings among generic foods, popular brands and the user's own, plus the closest few by
   words from the long tail of branded foods (see tables.Food).
2. One transparent score. USDA descriptions run from general to specific ("Chicken, broilers or
   fryers, breast, meat only, cooked, roasted"), so beyond similarity it rewards matches near
   the front and charges for qualifiers the user never asked for.
"""

import math
import re
from collections.abc import Sequence
from dataclasses import dataclass, replace

from sqlalchemy import Row, text
from sqlalchemy.orm import Session

from app.services import spelling
from app.services.embeddings import embed_query
from app.services.staples import Staple, staple_for
from app.services.text import normalize, prep_state, strip_methods, tokens

CANDIDATES = 80
LONG_TAIL_CANDIDATES = 40
# Enough foods with every word and a close meaning that store brands couldn't rank above them.
# Words alone aren't enough: "iced latte" is in a matcha protein powder.
COVERED = 5
COVERED_COSINE = 0.8

# Everyday words -> the words USDA uses. Applied to the query only.
_SYNONYMS: list[tuple[str, str]] = [
    (r"\b(0% fat|fat[- ]free|non[- ]?fat|0%)( fat)?\b", "nonfat"),
    (r"\bjasmine rice\b|\bbasmati rice\b", "white rice long-grain"),
    (r"\bwhite rice\b(?! long)", "white rice long-grain"),
    (
        r"\bsteak\b(?!.*(tuna|salmon|ham|turkey))(?=.*\b(sirloin|ribeye|rib eye|flank|strip)\b)",
        "beef steak",
    ),
    (r"\bribeye\b", "rib eye"),
    (r"\bground beef\b|\bbeef mince\b|\bminced beef\b", "beef ground"),
    (r"\blean ground beef\b", "beef ground 93% lean"),
    (r"\b(oatmeal|porridge)\b", "cereals oats"),
    (r"\b(rolled oats|oats)\b", "cereals oats regular quick"),
    (r"\bwhey( protein)?( powder)?\b|^protein powder$", "whey protein powder"),
    (r"\bprawns?\b", "shrimp"),
    (r"\bcourgette\b", "zucchini"),
    (r"\baubergine\b", "eggplant"),
    (r"\bgarbanzo beans?\b", "chickpeas"),
    (r"\bskim milk\b", "milk nonfat fluid skim"),
    (r"\b2% milk\b", "milk reduced fat fluid 2% milkfat"),
    (r"\bwhole milk\b", "milk whole 3.25% milkfat"),
    (r"\bfrench fries\b|\bfries\b", "french fried potatoes"),
    (r"\bevoo\b", "olive oil"),
    (r"\bpb\b", "peanut butter"),
]
# Qualifiers that describe the ordinary version of a food, so they cost nothing when unasked.
_NEUTRAL = frozenset(
    tokens(
        "raw cooked fresh plain regular commercial commercially prepared broiler broilers or "
        "fryer fryers meat only and with without salt all varieties includes type style whole "
        "roasted boiled drained unsalted enriched unenriched fluid added vitamin a d not "
        "fortified ns as to year round average composite trimmed separable lean fat select "
        "choice grade grades boneless skinless of the in for usda long-grain medium large quick "
        "salad or cooking smooth kernels creamy unprepared ready-to-eat"
    )
)
_SOURCE_PRIOR = {"custom": 0.14, "sr_legacy": 0.05, "foundation": 0.05, "branded": 0.0}


@dataclass(frozen=True)
class Hit:
    id: int
    description: str
    brand: str | None
    source: str
    category: str | None
    prep_state: str | None
    kcal: float
    score: float


def expand(query: str) -> str:
    q = query.lower()
    for pattern, replacement in _SYNONYMS:
        q, hits = re.subn(pattern, replacement, q)
        if hits:
            break
    return normalize(q)


_COLUMNS = """f.id, f.description, f.brand, f.source, f.category, f.prep_state, f.kcal,
              f.search_text, 1 - (f.embedding <=> CAST(:vec AS halfvec)) AS cosine"""
# "NOT f.long_tail" is written as the partial indexes are, so Postgres uses them.
_VISIBLE = "NOT f.long_tail AND (f.owner_id IS NULL OR f.owner_id = :uid)"


def _lexical(words: list[str]) -> str:
    # Rank first, join for the vector maths after: cosine is only computed for the survivors.
    clause = " AND ".join(f"f.search_text %> :t{i}" for i in range(len(words)))
    coverage = " + ".join(f"word_similarity(:t{i}, f.search_text)" for i in range(len(words)))
    return f"""
        WITH best AS (
            SELECT f.id FROM foods f WHERE {_VISIBLE} AND ({clause})
            ORDER BY ({coverage}) DESC, length(f.search_text) LIMIT {CANDIDATES})
        SELECT {_COLUMNS} FROM foods f JOIN best USING (id)"""


_SEMANTIC = f"""
    SELECT {_COLUMNS} FROM foods f WHERE {_VISIBLE}
    ORDER BY f.embedding <=> CAST(:vec AS halfvec) LIMIT {CANDIDATES}"""
# The long tail: a phrase goes by whole words, which intersect in a few index pages. A single
# word or a typo goes to the GiST index, which hands back the nearest rows by word similarity
# without scoring every match ("bread" is in 30,000 of them). For a phrase it reads most of the
# index, up to a second on Neon, so it's kept for words no food spells that way.
_LONG_TAIL_WORDS = f"""
    WITH hits AS (
        SELECT f.id, f.search_text FROM foods f
        WHERE f.long_tail
          AND to_tsvector('simple', f.search_text) @@ plainto_tsquery('simple', :whole)
        LIMIT 400),
    best AS (SELECT id FROM hits ORDER BY length(search_text) LIMIT {LONG_TAIL_CANDIDATES})
    SELECT {_COLUMNS} FROM foods f JOIN best USING (id)"""
_LONG_TAIL = f"""
    WITH near AS (
        SELECT f.id FROM foods f WHERE f.long_tail AND f.search_text %> :whole
        ORDER BY f.search_text <->> :whole LIMIT {LONG_TAIL_CANDIDATES})
    SELECT {_COLUMNS} FROM foods f JOIN near USING (id)"""
_STAPLE = f"""
    SELECT {_COLUMNS} FROM foods f
    WHERE f.id IN (SELECT min(id) FROM foods
                   WHERE description = ANY(:staples) AND source = 'sr_legacy'
                      OR description = ANY(:staples) AND source = 'foundation'
                   GROUP BY description)"""


def _candidates(
    db: Session, user_id: int, query: str, words: list[str], staple: Staple | None
) -> list[Row]:  # type: ignore[type-arg]
    params: dict[str, object] = {
        "uid": user_id,
        "whole": " ".join(words),
        "vec": "[" + ",".join(f"{x:.6f}" for x in embed_query(query)) + "]",
        "staples": [d for d in (staple.eaten, staple.raw) if d] if staple else [],
        **{f"t{i}": w for i, w in enumerate(words)},
    }
    db.execute(text("SET LOCAL pg_trgm.word_similarity_threshold = 0.45"))
    db.execute(text(f"SET LOCAL hnsw.ef_search = {CANDIDATES}"))
    rows = list(db.execute(text(_SEMANTIC), params))
    # Need every word first. If that finds too little, drop the most common word and retry:
    # an OR would scan thousands of "protein" rows to find one "kirkland".
    active, found = words, 0
    while active:
        matches = list(db.execute(text(_lexical(active)), params))
        rows += matches
        found += len(matches)
        if found >= 5 or len(active) == 1:
            break
        commonest = max(active, key=lambda w: spelling.frequency(db, w))
        active = [w for w in active if w != commonest]
        params |= {f"t{i}": w for i, w in enumerate(active)}
    if staple:
        rows += db.execute(text(_STAPLE), params)
    wanted = set(words)
    covered = sum(
        wanted <= set(r.search_text.split()) and r.cosine >= COVERED_COSINE
        for r in {r.id: r for r in rows}.values()
    )
    if len(words) == 1:
        rows += db.execute(text(_LONG_TAIL), params)
    elif covered < COVERED:
        rows += db.execute(text(_LONG_TAIL_WORDS), params)
        if any(len(w) >= 4 and not spelling.frequency(db, w) for w in words):
            rows += db.execute(text(_LONG_TAIL), params)
    return list({r.id: r for r in rows}.values())


def _history(db: Session, user_id: int, food_ids: Sequence[int]) -> dict[int, float]:
    """Recency-weighted log counts (30-day half-life)."""
    rows = db.execute(
        text("""
            SELECT food_id, sum(exp(-0.0231 * GREATEST(0, current_date - date))) AS uses
            FROM log_entries WHERE user_id = :uid AND food_id = ANY(:ids) GROUP BY food_id"""),
        {"uid": user_id, "ids": list(food_ids)},
    )
    return {r.food_id: float(r.uses) for r in rows}


def _trigrams(word: str) -> set[str]:
    padded = f"  {word} "
    return {padded[i : i + 3] for i in range(len(padded) - 2)}


def _similar(a: str, b: str) -> float:
    if a == b:
        return 1.0
    ta, tb = _trigrams(a), _trigrams(b)
    score = len(ta & tb) / len(ta | tb)
    if len(a) >= 3 and b.startswith(a):  # still typing: "chick" -> "chicken"
        score = max(score, 0.8)
    return score if score >= 0.4 else 0.0


def score(
    query_words: Sequence[str],
    description_words: Sequence[str],
    cosine: float,
    source: str,
    uses: float = 0.0,
) -> float:
    matches = [
        max(((_similar(q, d), -i) for i, d in enumerate(description_words)), default=(0.0, 0))
        for q in query_words
    ]
    n = max(1, len(query_words))
    coverage = sum(m for m, _ in matches) / n
    lead = sum(m / (1 + 0.35 * -i) for m, i in matches) / n
    extras = sum(
        1
        for d in set(description_words)
        if d not in _NEUTRAL and not any(_similar(q, d) > 0.5 for q in query_words)
    )
    return (
        0.50 * coverage
        + 0.15 * lead
        + 0.45 * cosine
        + _SOURCE_PRIOR.get(source, 0.0)
        - 0.035 * min(extras, 8)
        + 0.08 * min(3.0, math.log1p(uses))
    )


def search(
    db: Session, user_id: int, query: str, limit: int = 20, prep: str | None = None
) -> list[Hit]:
    """`prep` ("raw"/"cooked") removes foods known to be in the other state."""
    query = spelling.correct(db, user_id, query)
    prep_hint = prep or prep_state(query)
    staple = staple_for(query)
    if staple is None and (staple := staple_for(strip_methods(query))):
        query = strip_methods(query)
    expanded = expand(query)
    words = tokens(expanded)
    if not words:
        return []
    rows = _candidates(db, user_id, expanded, words, staple)
    if prep:
        rows = [r for r in rows if r.prep_state in (None, prep)]
    uses = _history(db, user_id, [r.id for r in rows])
    hits = [
        Hit(
            r.id,
            r.description,
            r.brand,
            r.source,
            r.category,
            r.prep_state,
            r.kcal,
            score(words, r.search_text.split(), r.cosine or 0.0, r.source, uses.get(r.id, 0.0))
            + (0.08 if prep_hint and r.prep_state == prep_hint else 0.0),
        )
        for r in rows
    ]
    if staple:
        # First among foods the user has no history with; their own habits still win.
        top = max((h.score for h in hits if not uses.get(h.id)), default=0.0)
        order = {staple.eaten: 0.10, staple.raw: 0.12 if prep_hint == "raw" else 0.05}
        if prep_hint == "cooked":
            order.pop(staple.raw, None)
        hits = [
            replace(h, score=max(h.score, top + order[h.description]))
            if h.description in order
            else h
            for h in hits
        ]
    hits.sort(key=lambda h: (-h.score, len(h.description), h.id))
    seen: set[tuple[str, str | None]] = set()
    unique = []
    for h in hits:
        key = (normalize(h.description), h.brand)
        if key not in seen:
            seen.add(key)
            unique.append(h)
    return unique[:limit]
