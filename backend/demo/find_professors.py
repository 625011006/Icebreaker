#!/usr/bin/env python3
"""IceBreaker discovery demo - the product's core loop, runnable from a terminal.

Give it a research interest; it finds UCI professors whose published work matches,
shows their most relevant paper, and drafts an outreach email grounded in that paper.

    python3 scripts/demo/find_professors.py "computer vision, machine learning"
    python3 scripts/demo/find_professors.py "nonlinear PDEs image denoising"

What this DOES prove (today):
  - Discovery + relevance ranking work for ANY field, including CS, from OpenAlex.
  - A paper-grounded draft can be produced for a real matched professor.

What this does NOT yet include (see the plan doc):
  - Verified email (needs the per-school roster; only Physical Sciences is built,
    so emails show as a placeholder for other schools).
  - LLM-written summary/question (this demo uses a simple template; a grounded
    LLM call at the summary step makes the question sharper).

It makes a single OpenAlex request, so it will not trip the rate limit.
"""

from __future__ import annotations

import subprocess
import sys
import json
import csv
from collections import defaultdict
from pathlib import Path

CONTACT = "urquidim@uci.edu"
UCI = "I204250578"
ROOT = Path(__file__).resolve().parents[2]
ROSTER = ROOT / "data" / "professors.csv"


def reconstruct_abstract(inv: dict | None) -> str:
    if not inv:
        return ""
    pos = {}
    for word, places in inv.items():
        for p in places:
            pos[p] = word
    return " ".join(pos[i] for i in sorted(pos))


def load_roster_emails() -> dict:
    """Map lowercased name -> verified email, for schools whose roster we have."""
    emails = {}
    if ROSTER.exists():
        for r in csv.DictReader(ROSTER.open()):
            emails[r["name"].strip().lower()] = r.get("email", "")
    return emails


def search(interest: str) -> list:
    url = ("https://api.openalex.org/works"
           f"?search={interest.replace(' ', '%20')}"
           f"&filter=authorships.institutions.id:{UCI},has_abstract:true"
           f"&per-page=50&mailto={CONTACT}")
    out = subprocess.run(["curl", "-s", "--max-time", "30", url],
                         capture_output=True, text=True).stdout
    try:
        data = json.loads(out)
    except json.JSONDecodeError:
        return []
    if isinstance(data, dict) and data.get("error"):
        print(f"OpenAlex error: {data['error']} (rate-limited? wait a minute)",
              file=sys.stderr)
        return []
    return data.get("results", []) if isinstance(data, dict) else []


def draft_email(prof_name: str, paper: dict, interest: str) -> str:
    title = paper.get("title", "")
    year = paper.get("publication_year", "")
    abstract = reconstruct_abstract(paper.get("abstract_inverted_index"))
    first_sentence = abstract.split(". ")[0][:240] if abstract else ""
    last = prof_name.split()[-1]
    return (
        f"Dear Professor {last},\n\n"
        f"My name is [Your Name], and I'm a [year] [major] major at UCI interested "
        f"in {interest}. Your work stood out to me.\n\n"
        f"I've been reading your paper \"{title}\" ({year}). "
        f"{('I found it compelling that ' + first_sentence + '.') if first_sentence else ''} "
        f"[Edit this into one specific question of your own about that paper - this "
        f"is what earns a reply.]\n\n"
        f"I've completed [relevant courses] and have experience with [skills]. I'm "
        f"eager to learn and happy to start with reading or smaller tasks.\n\n"
        f"Would you be open to a brief meeting to discuss whether I could contribute "
        f"to your group? Resume attached.\n\n"
        f"Thank you for your time,\n[Your Name]"
    )


def main() -> None:
    if len(sys.argv) < 2:
        print('Usage: python3 find_professors.py "your research interest"')
        sys.exit(1)
    interest = " ".join(sys.argv[1:])
    print(f"\nSearching UCI faculty for: {interest!r}\n" + "=" * 64)

    works = search(interest)
    if not works:
        print("No results (or rate-limited). Try again in a minute.")
        return

    emails = load_roster_emails()

    # Rank UCI-affiliated authors by how many of the matched papers they wrote,
    # keeping each author's most relevant matched paper (results come back in
    # OpenAlex relevance order, so the first one we see per author is the best).
    authors: dict = defaultdict(lambda: {"name": "", "count": 0, "best": None,
                                         "topics": set()})
    for w in works:
        for a in w.get("authorships", []):
            insts = [i.get("id", "") for i in a.get("institutions", [])]
            if not any(UCI in i for i in insts):
                continue
            au = a.get("author", {})
            key = au.get("id")
            if not key:
                continue
            slot = authors[key]
            slot["name"] = au.get("display_name", "")
            slot["count"] += 1
            if slot["best"] is None:
                slot["best"] = w
            for t in w.get("topics", [])[:2]:
                slot["topics"].add(t.get("display_name", ""))

    ranked = sorted(authors.values(), key=lambda s: s["count"], reverse=True)[:5]
    if not ranked:
        print("Matched papers, but none by a currently UCI-affiliated author.")
        return

    for i, s in enumerate(ranked, 1):
        email = emails.get(s["name"].strip().lower(), "") or "[email: needs roster for this school]"
        paper = s["best"]
        print(f"\n[{i}] {s['name']}   ({s['count']} matching papers)")
        print(f"    email: {email}")
        print(f"    works on: {', '.join(sorted(t for t in s['topics'] if t))}")
        print(f"    most relevant paper: \"{paper.get('title')}\" ({paper.get('publication_year')})")
        snippet = reconstruct_abstract(paper.get("abstract_inverted_index"))[:200]
        print(f"    abstract: {snippet}...")
        print("    --- drafted email ---")
        for line in draft_email(s["name"], paper, interest).splitlines():
            print("    " + line)
    print("\n" + "=" * 64)
    print("Pick a professor, sharpen the bracketed question from the real abstract, send.")


if __name__ == "__main__":
    main()
