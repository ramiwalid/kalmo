"""Typo correction against the food vocabulary.

Trigram search survives a typo, but the embedding of a misspelled word is noise. The ingested
data has typos of its own ("Chicken Brest"), so a rare word also gives way to a near-identical
common one.
"""

from collections import Counter
from functools import lru_cache

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.text import normalize, singular

_RARE, _COMMON_RATIO = 4, 25
_vocabulary: Counter[str] = Counter()


def _load(db: Session) -> Counter[str]:
    if not _vocabulary:
        rows = db.execute(
            text("""SELECT word, count(*) AS n
                    FROM foods, unnest(string_to_array(search_text, ' ')) word
                    WHERE owner_id IS NULL AND length(word) >= 4 AND word !~ '[0-9%]'
                    GROUP BY word""")
        )
        _vocabulary.update({r.word: int(r.n) for r in rows})
    return _vocabulary


def frequency(db: Session, word: str) -> int:
    return _load(db)[word]


def distance(a: str, b: str, limit: int) -> int:
    """Damerau-Levenshtein (adjacent swaps cost 1), giving up once past `limit`."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    previous: list[int] = []
    current = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        before, previous = previous, current
        current = [i]
        for j, cb in enumerate(b, 1):
            cost = min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb))
            if i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                cost = min(cost, before[j - 2] + 1)
            current.append(cost)
        if min(current) > limit:
            return limit + 1
    return current[-1]


@lru_cache(maxsize=8192)
def _nearest(word: str) -> str:
    own = _vocabulary[word]
    limit = 1 if len(word) < 7 else 2
    best, best_rank = word, (limit + 1, 0)
    for candidate, count in _vocabulary.items():
        if count < max(10, own * _COMMON_RATIO) or candidate[0] != word[0]:
            continue
        d = distance(word, candidate, limit)
        if d <= limit and (d, -count) < best_rank:
            best, best_rank = candidate, (d, -count)
    return best


def correct(db: Session, user_id: int, query: str) -> str:
    vocabulary = _load(db)
    words = normalize(query).split()
    out = []
    for i, word in enumerate(words):
        stem = singular(word)
        unknown = len(stem) >= 4 and stem.isalpha() and vocabulary[stem] < _RARE
        typing = i == len(words) - 1 and any(
            v.startswith(stem) and n >= 10 for v, n in vocabulary.items()
        )
        if unknown and not typing and not _in_own_foods(db, user_id, stem):
            out.append(_nearest(stem))
        else:
            out.append(word)
    return " ".join(out)


def _in_own_foods(db: Session, user_id: int, word: str) -> bool:
    return bool(
        db.scalar(
            text("SELECT EXISTS (SELECT 1 FROM foods WHERE owner_id = :u AND search_text ~ :w)"),
            {"u": user_id, "w": rf"\m{word}\M"},
        )
    )
