"""Score the matcher on the golden queries.

    python3 -m backend.match.eval

Many professors can tie on score, most of all when only the roster is loaded and
a whole department matches equally. Their order is then arbitrary, so the numbers
are averaged over shuffled professor orders instead of rewarding a lucky one.
"""

from __future__ import annotations

import json
import random
from pathlib import Path

from .engine import Matcher, load_professors
from .profile import TRUSTED

GOLDEN = Path(__file__).with_name("golden.json")
SHUFFLES = 20


def evaluate(matcher, golden: list[dict], k: int = 5) -> dict:
    """Recall@k, coverage@k and MRR over the golden queries.

    As in docs/MATCHING_ENGINE.md, a query counts as recalled when at least one
    expected professor is in the top k, not when all of them are. Coverage is the
    stricter view: the share of the expected professors found, out of the k that fit.
    """
    per_query = []
    for g in golden:
        ranked = [m.name for m in matcher.match(g["query"], k=k)]
        rank = next((i for i, n in enumerate(ranked, 1) if n in g["expected"]), None)
        found = len(set(ranked) & set(g["expected"])) / min(k, len(g["expected"]))
        per_query.append({"query": g["query"], "returned": len(ranked), "rank": rank,
                          "coverage": found})
    n = len(golden)
    return {
        "recall_at_k": sum(q["rank"] is not None for q in per_query) / n,
        "coverage_at_k": sum(q["coverage"] for q in per_query) / n,
        "mrr": sum(1 / q["rank"] for q in per_query if q["rank"]) / n,
        "n": n,
        "per_query": per_query,
    }


def main(k: int = 5) -> None:
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    profs = load_professors()
    with_papers = sum(p.get("confidence") in TRUSTED and bool(p.get("notable"))
                      for p in profs)
    print(f"{len(profs)} professors, {with_papers} with usable paper data")
    if not with_papers:
        print("WARNING: no paper data. Interests can match names and departments, "
              "not research.\nThis does not measure how good the engine is.")

    rng = random.Random(0)
    matcher = Matcher(profs)
    runs = []
    for _ in range(SHUFFLES):
        rng.shuffle(matcher.docs)  # changes the order of ties only
        runs.append(evaluate(matcher, golden, k))

    print(f"\n{'hit rate':>8}  {'returned':>8}  query")
    for i, g in enumerate(golden):
        rows = [r["per_query"][i] for r in runs]
        rate = sum(r["rank"] is not None for r in rows) / len(rows)
        print(f"{rate:>8.0%}  {rows[0]['returned']:>8}  {g['query']}")

    recall, coverage, mrr = (sum(r[key] for r in runs) / len(runs)
                             for key in ("recall_at_k", "coverage_at_k", "mrr"))
    print(f"\nRecall@{k} {recall:.2f}   Coverage@{k} {coverage:.2f}   MRR {mrr:.2f}   "
          f"n={len(golden)}")


if __name__ == "__main__":
    main()
