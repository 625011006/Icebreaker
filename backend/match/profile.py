"""Turn one professor row into the texts that get indexed."""

from __future__ import annotations

# Rows whose OpenAlex identity is confirmed. Anything else may carry a same-name
# stranger's paper, so its paper text must never be indexed.
TRUSTED = {"high", "medium"}

TITLE_WEIGHT = 2

# Only the start of an abstract is matched on: it says what the paper is about. On
# the golden queries, whole abstracts scored lower (recall 0.81 against 0.86).
ABSTRACT_CHARS = 900


def build_documents(prof: dict) -> list[tuple[str, dict | None]]:
    """(text, paper) for each of the professor's papers.

    Each document also carries the name and department. A professor without
    trusted papers gets one document with just those, and None for the paper.
    """
    papers = []
    if prof.get("confidence") in TRUSTED:
        # Files made before `papers` existed only have the notable one.
        papers = prof.get("papers") or [prof.get("notable")]
    return [(document_text(prof, paper), paper) for paper in papers or [None]]


def paper_text(paper: dict) -> str:
    # Titles say most per word, so they are repeated. Repeat list items, not
    # strings: "deep learning" * 2 would invent the word "learningdeep".
    parts = [*(paper.get("topics") or []),
             *[paper.get("title")] * TITLE_WEIGHT,
             (paper.get("abstract") or "")[:ABSTRACT_CHARS]]
    return " ".join(p for p in parts if p)


def document_text(prof: dict, paper: dict | None) -> str:
    parts = [prof.get("name"), prof.get("department"), paper_text(paper or {})]
    return " ".join(p for p in parts if p)
