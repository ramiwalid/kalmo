"""NL-to-USDA resolution accuracy and calorie error, on the full ingested database.

    python -m tests.evals.run_evals                 # rule-based parser (free, offline)
    python -m tests.evals.run_evals --set dev       # the set the rules were tuned on
    python -m tests.evals.run_evals --mode claude   # Claude extraction (uses your API credits)

An item counts as resolved when the matched food satisfies the gold pattern. Calorie error is
measured over every gold item, with a missing item counted as its full calories.
"""

import argparse
import re
import statistics
import sys
import time
import types

from app.core.db import SessionLocal
from app.models.schemas import DraftItem
from app.services import agent, nl_parser
from app.services.assistant_tools import Toolbox
from tests.evals.cases import CASES, HOLDOUT, Expected

_USER = types.SimpleNamespace(id=0)


def draft(box: Toolbox, text: str, mode: str) -> list[DraftItem]:
    if mode == "claude":
        return agent.with_claude(agent._client(), box, text, []).draft
    return box.draft_items(nl_parser.parse(text))


def name(d: DraftItem) -> str:
    return f"{d.food.brand or ''} {d.food.description}".strip() if d.food else ""


def match(
    expected: list[Expected], got: list[DraftItem]
) -> list[tuple[Expected, DraftItem | None]]:
    """Pair gold items with drafted ones: by food first, then whatever is left in order."""
    left, pairs = list(got), {}
    for i, e in enumerate(expected):
        hit = next((d for d in left if re.search(e.food, name(d), re.I)), None)
        if hit:
            pairs[i] = hit
            left.remove(hit)
    for i, _ in enumerate(expected):
        if i not in pairs and left:
            pairs[i] = left.pop(0)
    return [(e, pairs.get(i)) for i, e in enumerate(expected)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["rules", "claude"], default="rules")
    parser.add_argument("--set", choices=["dev", "holdout"], default="holdout")
    parser.add_argument("--min-accuracy", type=float, default=0.0, help="exit 1 below this")
    args = parser.parse_args()
    cases = CASES if args.set == "dev" else HOLDOUT

    flagged = over_flagged = 0
    resolved, asks_right, errors, gold, times = 0, 0, [], [], []
    with SessionLocal() as db:
        import datetime as dt

        ledger = types.SimpleNamespace(db=db, user=_USER, tz=dt.UTC)
        for case in cases:
            started = time.perf_counter()
            got = draft(Toolbox(ledger), case.text, args.mode)  # type: ignore[arg-type]
            times.append(time.perf_counter() - started)
            print(f"\n{case.text}")
            for e, d in match(case.items, got):
                ok = bool(d and re.search(e.food, name(d), re.I))
                asked = bool(d and d.clarification)
                kcal = d.macros.kcal if d else 0.0
                resolved += ok
                asks_right += asked == e.asks
                errors.append(abs(kcal - e.kcal))
                gold.append(e.kcal)
                if not ok:
                    flagged += bool(d is None or not d.confident)
                elif d and not d.confident:
                    over_flagged += 1
                found = name(d)[:58] if d else "(missing)"
                flag = (
                    ""
                    if asked == e.asks
                    else "  [should ask]"
                    if e.asks
                    else "  [needless question]"
                )
                print(
                    f"  {'ok  ' if ok else 'MISS'} {found:<58} {kcal:>5.0f} / {e.kcal:<5.0f}{flag}"
                )

    n = len(errors)
    accuracy = resolved / n
    print(f"\nmode                 {args.mode}")
    print(f"cases / items        {len(cases)} / {n} ({args.set})")
    print(f"food resolution      {resolved}/{n} ({accuracy:.0%})")
    print(f"misses flagged       {flagged}/{n - resolved} (correct items flagged: {over_flagged})")
    print(f"question accuracy    {asks_right}/{n} ({asks_right / n:.0%})")
    print(
        f"calorie MAE          {statistics.fmean(errors):.0f} kcal per item (median {statistics.median(errors):.0f})"
    )
    print(f"calorie error        {sum(errors) / sum(gold):.0%} of gold calories")
    print(f"time per message     {statistics.median(times) * 1000:.0f} ms median")
    return int(accuracy < args.min_accuracy)


if __name__ == "__main__":
    sys.exit(main())
