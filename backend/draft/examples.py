"""Every email format filled in for a made-up professor, so students can compare them.

    from backend.draft.examples import example_drafts
    example_drafts()[0].body
"""

from __future__ import annotations

from functools import cache

from backend.draft.email_draft import Draft, all_drafts
from backend.match.engine import Matcher

INTEREST = "coral reefs"
PROFESSOR = {
    "name": "Jordan Example", "last_name": "Example", "email": "",
    "department": "Example Department", "confidence": "high",
    "papers": [{
        "title": "How Coral Reefs Recover After a Heat Wave", "year": 2024, "topics": [],
        "author_count": 3, "led_by_professor": True,
        "abstract": "Here, we find that coral reefs with more kinds of fish recover "
                    "faster after a heat wave."}],
}


@cache
def example_drafts() -> list[Draft]:
    """One for each format, in the order of formats.txt."""
    return all_drafts(Matcher([PROFESSOR]).match_for(PROFESSOR, INTEREST), INTEREST)
