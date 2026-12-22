"""Turn one professor row into the text that gets indexed."""

from __future__ import annotations

# Rows whose OpenAlex identity is confirmed. Anything else may carry a same-name
# stranger's paper, so its paper text must never be indexed.
TRUSTED = {"high", "medium"}

TOPIC_WEIGHT = 3
TITLE_WEIGHT = 2


def build_profile(prof: dict) -> str:
    """One weighted text document per professor.

    Topics and paper title are the highest-signal fields, so they are repeated.
    Repetition happens on lists, not strings: "deep learning" * 2 would give
    "deep learningdeep learning" and invent the word "learningdeep".
    """
    parts = [prof.get("name"), prof.get("department")]
    if prof.get("confidence") in TRUSTED:
        notable = prof.get("notable") or {}
        summary = prof.get("summary") or {}
        parts += (notable.get("topics") or []) * TOPIC_WEIGHT
        parts += [notable.get("title")] * TITLE_WEIGHT
        parts += [
            summary.get("research_summary"),
            summary.get("notable_finding"),
            notable.get("abstract"),
        ]
    return " ".join(p for p in parts if p)
