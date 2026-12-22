#!/usr/bin/env python3
"""IceBreaker demo: a research interest in, matched professors and drafts out.

    python3 backend/demo/find_professors.py "black holes and galaxies"

Matching comes from backend/match and drafts from backend/draft. It runs on the
data files in data/, so it needs no internet connection. It never sends an email.
"""

from __future__ import annotations

import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.draft.email_draft import clean, random_drafts  # noqa: E402
from backend.match.engine import load_matcher  # noqa: E402


def main() -> None:
    interest = " ".join(sys.argv[1:]).strip()
    if not interest:
        print('Usage: python3 backend/demo/find_professors.py "your research interest"')
        sys.exit(1)

    matcher = load_matcher()
    if not any(paper for _, paper, _, _ in matcher.docs):
        print("Note: there is no paper data in data/ yet, so this can only match names "
              "and departments.\nRun backend/enrich/openalex_enrich.py first.")

    matches = matcher.match(interest)
    if not matches:
        print(f"No professor matched {interest!r}. Try other words for the same topic.")
        return

    print(f"\nProfessors matching {interest!r}\n" + "=" * 64)
    for i, match in enumerate(matches, 1):
        [draft] = random_drafts(match, interest, 1)
        print(f"\n[{i}] {match.name}, {match.department}")
        print(f"    matched on: {', '.join(match.matched_terms)}")
        if draft.paper:
            print(f"    paper: {clean(draft.paper.get('title'))} ({draft.paper.get('year')})")
            print(f"    read it: {draft.paper.get('doi') or 'no link available'}")
        if draft.warning:
            print(f"    NOTE: {draft.warning}")
        print("    --- draft, not sent ---")
        print(f"    To: {draft.to or '[no email on file]'}\n    Subject: {draft.subject}\n")
        for line in draft.body.splitlines():
            print(textwrap.fill(line, 84, initial_indent="    ", subsequent_indent="    "))
    print("\n" + "=" * 64)
    print("Read the paper, fill in the [brackets], and swap in your own question if you "
          "have one.")


if __name__ == "__main__":
    main()
