"""Score the matcher on the golden queries.

    python3 -m backend.match.eval

Queries marked "held_out" are never used to tune the matcher. Their score is the
one that says how well it does on interests it hasn't seen.

Without paper data, whole departments tie on score. Their order is then arbitrary,
so the numbers are averaged over shuffled professor orders instead of rewarding a
lucky one.
"""

from __future__ import annotations

import json
import random
from pathlib import Path

from .engine import Matcher, load_professors
from .profile import TRUSTED
from .related import load_related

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

    groups = {"tuning": [g for g in golden if not g.get("held_out")],
              "held out": [g for g in golden if g.get("held_out")]}
    modes = {"own words only": {}, "related words": load_related()}
    rng = random.Random(0)
    runs: dict[tuple[str, str], list[dict]] = {}
    for _ in range(1 if with_papers else SHUFFLES):
        rng.shuffle(profs)  # changes the order of ties only
        for mode, table in modes.items():
            matcher = Matcher(profs, table)
            for group, queries in groups.items():
                runs.setdefault((mode, group), []).append(evaluate(matcher, queries, k))

    def hit_rate(mode: str, group: str, i: int) -> float:
        rows = [run["per_query"][i] for run in runs[mode, group]]
        return sum(r["rank"] is not None for r in rows) / len(rows)

    for group, queries in groups.items():
        print(f"\n{group}: how often an expected professor is in the top {k}"
              f"\n{'own':>5} {'related':>8}")
        for i, g in enumerate(queries):
            own, related = (hit_rate(mode, group, i) for mode in modes)
            print(f"{own:>5.0%} {related:>8.0%}  {g['query']}")

    print()
    for (mode, group), results in runs.items():
        recall, coverage, mrr = (sum(r[key] for r in results) / len(results)
                                 for key in ("recall_at_k", "coverage_at_k", "mrr"))
        print(f"{mode:<15} {group:<9} Recall@{k} {recall:.2f}   Coverage@{k} "
              f"{coverage:.2f}   MRR {mrr:.2f}   n={results[0]['n']}")


if __name__ == "__main__":
    main()
