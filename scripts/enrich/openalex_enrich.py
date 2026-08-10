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


_last_call = [0.0]
_MIN_INTERVAL = 0.2  # seconds between EVERY request, to smooth per-prof bursts


def curl_json(url: str) -> object:
    """GET with an on-disk cache and 429 backoff.

    OpenAlex enforces ~10 req/s and returns HTTP 429 with an
    {"error": "Rate limit exceeded"} body when a burst overruns it. A naive
    tight loop silently turns those into empty results (and false "no works
    found"), so we (a) space every request by _MIN_INTERVAL to avoid bursts -
    each professor fires several calls, so pacing only between professors is
    not enough - (b) cache every successful response, and (c) retry rate-limit
    errors with exponential backoff.
    """
    if url in _CACHE:
        return _CACHE[url]
    gap = _MIN_INTERVAL - (time.time() - _last_call[0])
    if gap > 0:
        time.sleep(gap)
    delay = 1.0
    for attempt in range(6):
        out = subprocess.run(
            ["curl", "-s", "--max-time", "30", url],
            capture_output=True, text=True,
        ).stdout
        try:
            data = json.loads(out) if out else None
        except json.JSONDecodeError:
            data = None
        _last_call[0] = time.time()
        # A genuine success is a non-empty dict without an error. Empty / null /
        # unparseable bodies are throttle or transport failures - retry them and
        # NEVER cache them (a cached empty response would pin a real professor to
        # "none" forever on every subsequent run).
        if isinstance(data, dict) and data and not data.get("error"):
            _CACHE[url] = data
            return data
        time.sleep(delay)
        delay = min(delay * 2, 30)
    return {}  # exhausted retries; return empty but do not cache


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
        "matched_works": 0, "uci_affiliated": False, "works_count": 0,
        "notable": None, "confidence": "none",
    }
    if not tally:
        return result

    hints = DEPT_FIELD_HINTS.get(dept, set())

    def author_profile(aid: str) -> dict:
        """Fetch the author's own record: ORCID, full affiliation history, topics.
        Affiliation history (not the stale last_known_institution) is our identity
        anchor - a real UCI professor has UCI somewhere in it."""
        a = curl_json(f"https://api.openalex.org/authors/{aid.split('/')[-1]}"
                      f"?mailto={CONTACT}")
        affils = a.get("affiliations") or []
        uci = any(UCI in (af.get("institution") or {}).get("id", "") for af in affils)
        fields = {(t.get("field") or {}).get("display_name", "").lower()
                  for t in a.get("topics", [])}
        topic_ok = (not hints) or any(any(h in f for f in fields if f) for h in hints)
        return {"orcid": a.get("orcid"), "works_count": a.get("works_count", 0),
                "uci": uci, "topic_ok": topic_ok}

    # Score the top few name-matched candidates and pick the best-anchored one.
    # Preference: confirmed UCI affiliation > topic match > track record.
    candidates = sorted(tally.values(), key=lambda s: len(s["works"]), reverse=True)[:3]
    scored = []
    for cand in candidates:
        prof_a = author_profile(cand["id"])
        scored.append((cand, prof_a))
    best, best_a = max(scored, key=lambda cp: (
        cp[1]["uci"], cp[1]["topic_ok"], len(cp[0]["works"]), cp[1]["works_count"]))

    result["openalex_id"] = best["id"]
    result["openalex_name"] = best["name"]
    result["orcid"] = best_a["orcid"]
    result["matched_works"] = len(best["works"])
    result["uci_affiliated"] = best_a["uci"]
    result["works_count"] = best_a["works_count"]
    result["topic_ok"] = best_a["topic_ok"]

    # Notable paper: query the chosen author's OWN works (by author.id) - cleaner
    # than the name-substring slice - and require a groundable abstract.
    w = curl_json(f"https://api.openalex.org/works?"
                  f"filter=author.id:{best['id'].split('/')[-1]},has_abstract:true"
                  f"&per-page=25&sort=cited_by_count:desc&mailto={CONTACT}")
    own = w.get("results", []) if isinstance(w, dict) else []
    notable = None
    if own:
        recent = [x for x in own if (x.get("publication_year") or 0) >= 2019]
        notable = max(recent or own, key=lambda x: x.get("cited_by_count", 0))
        result["notable"] = {
            "title": notable.get("title"),
            "year": notable.get("publication_year"),
            "doi": notable.get("doi"),
            "cited_by": notable.get("cited_by_count"),
            "topics": [t.get("display_name") for t in notable.get("topics", [])[:3]],
            "abstract": reconstruct_abstract(notable.get("abstract_inverted_index"))[:900],
        }

    # Confidence, anchored on identity (UCI affiliation) rather than topic:
    #  high   - confirmed UCI author WITH a groundable notable paper
    #  medium - confirmed UCI author but no groundable paper (identity ok, thin content)
    #  low    - could NOT confirm UCI affiliation (probably a same-name other person)
    #  none   - no candidate author at all (handled above)
    if best_a["uci"] and notable:
        result["confidence"] = "high"
    elif best_a["uci"]:
        result["confidence"] = "medium"
    else:
        result["confidence"] = "low"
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
    cols = ["name", "department", "email", "openalex_id", "orcid", "uci_affiliated",
            "works_count", "matched_works", "confidence", "notable_title", "notable_year"]
    with (DATA / "professors_enriched.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in out:
            n = r.get("notable") or {}
            w.writerow({
                "name": r["name"], "department": r.get("department", ""),
                "email": r.get("email", ""), "openalex_id": r.get("openalex_id") or "",
                "orcid": r.get("orcid") or "", "uci_affiliated": r.get("uci_affiliated", False),
                "works_count": r.get("works_count", 0),
                "matched_works": r.get("matched_works", 0),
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
