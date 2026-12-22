"""Turn one professor row into the text that gets indexed."""

from __future__ import annotations

# Rows whose OpenAlex identity is confirmed. Anything else may carry a same-name
# stranger's paper, so its paper text must never be indexed.
TRUSTED = {"high", "medium"}

TITLE_WEIGHT = 2


def build_profile(prof: dict) -> str:
    """One weighted text document per professor.

    Every paper in the row counts the same, so the index deepens by itself if the
    enrichment step keeps more of them. Titles say most per word, so they are
    repeated. Repetition happens on lists, not strings: "deep learning" * 2 would give
    "deep learningdeep learning" and invent the word "learningdeep".
    """
    parts = [prof.get("name"), prof.get("department")]
    if prof.get("confidence") in TRUSTED:
        summary = prof.get("summary") or {}
        parts += prof.get("research_topics") or []
        # Files made before `papers` existed only have the notable one.
        for paper in prof.get("papers") or [prof.get("notable") or {}]:
            parts += [paper.get("title")] * TITLE_WEIGHT
            parts.append(paper.get("abstract"))
        parts += [summary.get("research_summary"), summary.get("notable_finding")]
    return " ".join(p for p in parts if p)
