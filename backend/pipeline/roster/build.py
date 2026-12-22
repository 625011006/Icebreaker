"""Roster build entrypoint — runs every adapter and writes data/professors.csv.

    python -m backend.pipeline.roster.build
    python -m backend.pipeline.roster.build --only physical_sciences
    python -m backend.pipeline.roster.build --no-cache      # actually re-fetch
    python -m backend.pipeline.roster.build --dry-run       # report, write nothing

The coverage report is the part that matters. A portal yielding 200 professors
with 40% missing emails is worse than one yielding 80 complete rows, and you
want to see that here rather than when a student gets a blank email draft.
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path

from ...enrich.names import tokens
from .adapters import ADAPTERS
from .fetch import FetchError, clear_cache
from .models import CSV_COLUMNS, Professor

DATA_DIR = Path(__file__).resolve().parents[3] / "data"
OUTPUT = DATA_DIR / "professors.csv"

# One person whom two schools list under different addresses: other -> kept.
# Two rows for one person must not stay, because paper matching then rejects both.
SAME_PERSON = {
    # Elizabeth Bess (Chemistry; Molecular Biology and Biochemistry). Which
    # address is current is unconfirmed. This keeps the Physical Sciences one.
    "enbess@uci.edu": "elizabeth.bess@uci.edu",
    # Michael T. Green (Chemistry; Molecular Biology and Biochemistry). Same doubt.
    "michatg1@uci.edu": "m.green@uci.edu",
    # John S. Lowengrub (Mathematics; Systems Biology).
    "lowengrb@math.uci.edu": "jlowengr@uci.edu",
    # James S. Nowick (Chemistry; Molecular Biology and Biochemistry). The Physical
    # Sciences site gives an address that does not fit his name.
    "rdnewman@uci.edu": "jsnowick@uci.edu",
    # Donald N. Forthal (Molecular Biology and Biochemistry; Medicine).
    "d.forthal@uci.edu": "dnfortha@uci.edu",
}


def run_adapters(names: list[str], *, use_cache: bool) -> tuple[list[Professor], dict]:
    """Run each adapter, isolating failures so one dead portal doesn't stop the run."""
    kept: list[Professor] = []
    stats: dict[str, dict] = {}

    for name in names:
        collect = ADAPTERS[name]
        try:
            rows = list(collect(use_cache=use_cache))
        except FetchError as exc:
            print(f"[{name}] FAILED: {exc}", file=sys.stderr)
            stats[name] = {"status": "failed", "error": str(exc)}
            continue
        except Exception as exc:  # noqa: BLE001 - a parser bug in one adapter
            print(f"[{name}] CRASHED: {type(exc).__name__}: {exc}", file=sys.stderr)
            stats[name] = {"status": "crashed", "error": f"{type(exc).__name__}: {exc}"}
            continue

        problems = Counter()
        usable = []
        for prof in rows:
            errors = prof.validation_errors()
            for err in errors:
                # Bucket by error kind, not by the specific bad value.
                problems[err.split(":")[0]] += 1
            # Department is nice to have; name and email are non-negotiable,
            # since the whole product is "email this specific person".
            if prof.name.strip() and prof.email.strip():
                usable.append(prof)

        # Retired faculty are valid rows, just not people to email about joining
        # a lab. Count them separately so they don't lower the coverage figure.
        active = [prof for prof in usable if not prof.is_emeritus]

        stats[name] = {
            "status": "ok",
            "returned": len(rows),
            "usable": len(usable),
            "emeritus": len(usable) - len(active),
            "problems": dict(problems),
        }
        kept.extend(active)

    return kept, stats


def dedupe(profs: list[Professor]) -> list[Professor]:
    """Email is the natural key — one address, one person.

    Joint appointments genuinely appear under two schools. Keeping the first
    occurrence is arbitrary but stable; if cross-listing matters later, merge
    the departments instead of dropping the row.
    """
    seen: set[str] = set()
    out = []
    for prof in profs:
        key = prof.email.strip().lower()
        key = SAME_PERSON.get(key, key)
        if key in seen:
            continue
        seen.add(key)
        if prof.email.strip().lower() in SAME_PERSON:
            prof = replace(prof, email=key)
        out.append(prof)
    return out


def same_name(profs: list[Professor]) -> list[list[Professor]]:
    """People listed twice under different addresses. Usually one person in two
    schools, which paper matching would reject; add those to SAME_PERSON."""
    by_name: dict[tuple, list[Professor]] = {}
    for prof in profs:
        parts = tokens(prof.name)
        if parts:
            by_name.setdefault((parts[0], parts[-1]), []).append(prof)
    return [group for group in by_name.values() if len(group) > 1]


def shared_email(profs: list[Professor]) -> list[list[Professor]]:
    """Different surnames on one address. dedupe() would keep only the first, so a
    shared or wrong address would silently remove someone."""
    by_email: dict[str, list[Professor]] = {}
    for prof in profs:
        by_email.setdefault(prof.email.strip().lower(), []).append(prof)
    return [group for group in by_email.values()
            if len({tokens(p.name)[-1] for p in group if tokens(p.name)}) > 1]


def report(stats: dict, profs: list[Professor]) -> None:
    print("\n" + "=" * 72)
    print("ROSTER COVERAGE")
    print("=" * 72)

    for name, s in sorted(stats.items()):
        if s["status"] != "ok":
            print(f"  {name:<24} {s['status'].upper()}: {s['error'][:60]}")
            continue
        returned, usable = s["returned"], s["usable"]
        pct = (usable / returned * 100) if returned else 0.0
        flag = "  <-- CHECK THIS" if returned and pct < 80 else ""
        print(f"  {name:<24} {usable:>4} usable / {returned:>4} returned "
              f"({pct:5.1f}%){flag}")
        if s["emeritus"]:
            print(f"      {s['emeritus']:>4} emeritus, left out of the roster")
        for problem, count in sorted(s["problems"].items()):
            print(f"      {count:>4} {problem}")

    print("-" * 72)
    by_school = Counter(p.school for p in profs)
    for school, count in by_school.most_common():
        print(f"  {school:<40} {count:>4}")

    missing_dept = sum(1 for p in profs if not p.department.strip())
    print("-" * 72)
    print(f"  TOTAL {len(profs)} professors across {len(by_school)} school(s)")
    if missing_dept:
        print(f"  {missing_dept} row(s) missing department — these will be "
              f"ambiguous in the OpenAlex join for common surnames.")
    for group in same_name(profs):
        print("  SAME NAME, different email: "
              + "; ".join(f"{p.name} <{p.email}> ({p.department})" for p in group))


def write_csv(profs: list[Professor], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for prof in profs:
            writer.writerow(prof.to_row())


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the UCI faculty roster.")
    parser.add_argument("--only", nargs="*", metavar="ADAPTER",
                        help=f"Run a subset. Available: {', '.join(sorted(ADAPTERS))}")
    parser.add_argument("--no-cache", action="store_true",
                        help="Bypass the disk cache and actually hit the portals")
    parser.add_argument("--clear-cache", action="store_true",
                        help="Delete all cached responses, then exit")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print the coverage report without writing the CSV")
    parser.add_argument("--out", type=Path, default=OUTPUT)
    args = parser.parse_args()

    if args.clear_cache:
        print(f"Removed {clear_cache()} cached responses.")
        return

    names = args.only or list(ADAPTERS)
    unknown = [n for n in names if n not in ADAPTERS]
    if unknown:
        parser.error(f"unknown adapter(s): {', '.join(unknown)}")

    profs, stats = run_adapters(names, use_cache=not args.no_cache)
    before = len(profs)
    shared = shared_email(profs)
    profs = dedupe(profs)
    if before != len(profs):
        print(f"\nDeduped {before - len(profs)} row(s) sharing an email "
              f"(joint appointments).", file=sys.stderr)

    report(stats, profs)
    for group in shared:
        print("  SHARED EMAIL, only the first is kept: "
              + "; ".join(f"{p.name} <{p.email}> ({p.department})" for p in group))

    if args.dry_run:
        print("\n--dry-run: nothing written.")
        return

    if not profs:
        print("\nRefusing to write an empty roster — every adapter failed. "
              "The existing CSV is left untouched.", file=sys.stderr)
        raise SystemExit(1)

    write_csv(profs, args.out)
    print(f"\nWrote {len(profs)} professors -> {args.out}")


if __name__ == "__main__":
    main()
