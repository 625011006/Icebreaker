#!/usr/bin/env python3
"""Enrich the roster with research content from OpenAlex.

Input : data/professors.csv          (name, email, department, ... from roster)
Output: data/professors_enriched.json (roster + resolved OpenAlex author + notable paper)
        data/professors_enriched.csv  (flat summary for quick scanning)

The hard part is disambiguation. Our earlier spikes showed that OpenAlex author
search is unreliable and the `last_known_institutions` filter is stale, so we do
NOT trust author-level lookup. Instead:

  1. Query WORKS affiliated with UCI whose raw author string matches the name.
  2. Among those works, tally which OpenAlex author id actually carries the name
     (last name + first initial). The dominant id is the professor.
  3. Confirm with the author's ORCID + topic field vs their department, and emit
     a confidence flag so downstream steps can gate/flag low-confidence rows.
  4. Pick a "notable" paper: recent, cited, and - required - with a real abstract
     we can ground a summary/question on. Flag anyone with no groundable paper.

Politeness: identify via mailto, one query stream, modest volume.
"""

from __future__ import annotations

import csv
import json
import subprocess
import sys
import time
from pathlib import Path

CONTACT = "urquidim@uci.edu"
UCI = "I204250578"
ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"

# Rough department -> expected OpenAlex topic field, for confidence checks.
DEPT_FIELD_HINTS = {
    "Mathematics": {"mathematics"},
    "Physics & Astronomy": {"physics", "astronomy"},
    "Chemistry": {"chemistry", "chemical"},
    "Earth System Science": {"earth", "environmental", "atmospheric", "ocean",
                             "climate", "geo"},
}


_CACHE_PATH = DATA / ".cache_openalex.json"
_CACHE: dict = json.loads(_CACHE_PATH.read_text()) if _CACHE_PATH.exists() else {}


def _save_cache() -> None:
    _CACHE_PATH.write_text(json.dumps(_CACHE))


def curl_json(url: str) -> object:
    """GET with an on-disk cache and 429 backoff.

    OpenAlex enforces ~10 req/s and returns HTTP 429 with an
    {"error": "Rate limit exceeded"} body when a burst overruns it. A naive
    tight loop silently turns those into empty results (and false "no works
    found"), so we cache every successful response and retry rate-limit errors
    with exponential backoff.
    """
    if url in _CACHE:
        return _CACHE[url]
    delay = 1.0
    for attempt in range(5):
        out = subprocess.run(
            ["curl", "-s", "--max-time", "30", url],
            capture_output=True, text=True,
        ).stdout
        try:
            data = json.loads(out) if out else {}
        except json.JSONDecodeError:
            data = {}
        if isinstance(data, dict) and data.get("error"):
            time.sleep(delay)
            delay *= 2
            continue
        _CACHE[url] = data
        return data
    return {}


def reconstruct_abstract(inv: dict | None) -> str:
    if not inv:
        return ""
    pos = {}
    for word, places in inv.items():
        for p in places:
            pos[p] = word
    return " ".join(pos[i] for i in sorted(pos))


def name_matches(author_name: str, first: str, last: str) -> bool:
    a = author_name.lower()
    return last.lower() in a and (first[:1].lower() in a if first else True)


def resolve(prof: dict) -> dict:
    """Resolve one professor to an OpenAlex author + notable paper."""
    name = prof["name"]
    parts = name.split()
    first, last = parts[0], parts[-1]
    dept = prof.get("department", "")

    def query(qname: str) -> list:
        url = (f"https://api.openalex.org/works?"
               f"filter=authorships.institutions.id:{UCI},"
               f"raw_author_name.search:{qname.replace(' ', '%20')}"
               f"&per-page=50&sort=cited_by_count:desc&mailto={CONTACT}")
        d = curl_json(url)
        return d.get("results", []) if isinstance(d, dict) else []

    works = query(name)
    # Fallback: middle names/initials in the roster often prevent a match
    # (e.g. "Mark Ross England" vs indexed "Mark England"). Retry with just
    # first + last before giving up.
    if not works and len(parts) > 2:
        works = query(f"{first} {last}")

    # Tally which OpenAlex author id carries this name across the matched works.
    tally: dict[str, dict] = {}
    for w in works:
        for a in w.get("authorships", []):
            au = a.get("author", {})
            if name_matches(au.get("display_name", ""), first, last):
                aid = au.get("id")
                if not aid:
                    continue
                slot = tally.setdefault(aid, {
                    "id": aid, "name": au.get("display_name"),
                    "orcid": au.get("orcid"), "works": [], "cites": 0,
                })
                slot["works"].append(w)
                slot["cites"] += w.get("cited_by_count", 0)

    result = {
        **prof,
        "openalex_id": None, "openalex_name": None, "orcid": None,
        "matched_works": 0, "notable": None, "confidence": "none",
    }
    if not tally:
        return result

    # Dominant author = most matched works, tie-break by citations.
    best = max(tally.values(), key=lambda s: (len(s["works"]), s["cites"]))
    result["openalex_id"] = best["id"]
    result["openalex_name"] = best["name"]
    result["orcid"] = best["orcid"]
    result["matched_works"] = len(best["works"])

    # Topic-field check against the department.
    fields = set()
    for w in best["works"]:
        for t in w.get("topics", []):
            f = (t.get("field") or {}).get("display_name", "")
            if f:
                fields.add(f.lower())
    hints = DEPT_FIELD_HINTS.get(dept, set())
    topic_ok = (not hints) or any(any(h in f for f in fields) for h in hints)

    # Notable paper: prefer recent (>=2019) with an abstract, else most-cited
    # with an abstract. Require an abstract to be groundable.
    with_abstract = [w for w in best["works"] if w.get("abstract_inverted_index")]
    notable = None
    if with_abstract:
        recent = [w for w in with_abstract if (w.get("publication_year") or 0) >= 2019]
        pool = recent or with_abstract
        notable = max(pool, key=lambda w: w.get("cited_by_count", 0))
        result["notable"] = {
            "title": notable.get("title"),
            "year": notable.get("publication_year"),
            "doi": notable.get("doi"),
            "cited_by": notable.get("cited_by_count"),
            "topics": [t.get("display_name") for t in notable.get("topics", [])[:3]],
            "abstract": reconstruct_abstract(notable.get("abstract_inverted_index"))[:900],
        }

    # Confidence gating. Topic mismatch is the strongest wrong-person signal
    # (e.g. a medical "Cohen" for a chemistry professor, or an ML "Ludwig" for
    # a mathematician), so an off-topic match is always low no matter how many
    # works it has.
    result["topic_ok"] = topic_ok
    if not notable:
        result["confidence"] = "low"          # author but nothing groundable
    elif not topic_ok:
        result["confidence"] = "low"          # likely a same-name different person
    elif result["matched_works"] >= 3:
        result["confidence"] = "high"         # on-topic with a real track record
    else:
        result["confidence"] = "medium"       # on-topic but thin (1-2 works)
    return result


def main() -> None:
    rows = list(csv.DictReader((DATA / "professors.csv").open()))
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else len(rows)
    rows = rows[:limit]
    out = []
    for i, prof in enumerate(rows, 1):
        try:
            out.append(resolve(prof))
        except Exception as exc:
            print(f"  [{prof['name']}] failed: {exc}", file=sys.stderr)
            out.append({**prof, "confidence": "error"})
        if i % 20 == 0:
            print(f"  ...{i}/{len(rows)}", file=sys.stderr)
            _save_cache()
        time.sleep(0.25)  # stay comfortably under OpenAlex's ~10 req/s ceiling
    _save_cache()

    (DATA / "professors_enriched.json").write_text(json.dumps(out, indent=2))
    cols = ["name", "department", "email", "openalex_id", "orcid",
            "matched_works", "confidence", "notable_title", "notable_year"]
    with (DATA / "professors_enriched.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in out:
            n = r.get("notable") or {}
            w.writerow({
                "name": r["name"], "department": r.get("department", ""),
                "email": r.get("email", ""), "openalex_id": r.get("openalex_id") or "",
                "orcid": r.get("orcid") or "", "matched_works": r.get("matched_works", 0),
                "confidence": r.get("confidence"), "notable_title": n.get("title", ""),
                "notable_year": n.get("year", ""),
            })

    # Summary
    from collections import Counter
    c = Counter(r.get("confidence") for r in out)
    print(f"\nEnriched {len(out)} professors. Confidence: {dict(c)}", file=sys.stderr)
    withdoi = sum(1 for r in out if (r.get("notable") or {}).get("abstract"))
    print(f"Have a groundable notable paper: {withdoi}/{len(out)}", file=sys.stderr)


if __name__ == "__main__":
    main()
