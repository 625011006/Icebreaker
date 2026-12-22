"""BM25 matcher over precomputed professor data. No network, stdlib only.

    from backend.match.engine import load_matcher
    load_matcher().match("dark matter", k=5)
"""

from __future__ import annotations

import csv
import json
import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from .profile import build_profile

DATA = Path(__file__).resolve().parents[2] / "data"

STOP = {"the", "a", "an", "and", "or", "of", "in", "on", "for", "to", "with", "is",
        "are", "i", "im", "my", "about", "research", "want", "interested"}


def tokenize(text: str) -> list[str]:
    # Fold accents so "Niño" and "nino" are the same word.
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return [t for t in re.findall(r"[a-z0-9]+", text) if t not in STOP]


@dataclass
class Match:
    name: str
    email: str
    department: str
    confidence: str
    score: float
    matched_terms: list[str]  # the "why", shown to the student
    professor: dict = field(repr=False)


class Matcher:
    """Ranks professors against a free-text interest. Does no file I/O."""

    K1, B = 1.5, 0.75

    def __init__(self, professors: list[dict]):
        self.profs = professors
        docs = [tokenize(build_profile(p)) for p in professors]
        self.tfs = [Counter(d) for d in docs]
        self.lengths = [len(d) for d in docs]
        self.avgdl = sum(self.lengths) / max(len(docs), 1)
        self.df = Counter(t for tf in self.tfs for t in tf)

    def _idf(self, term: str) -> float:
        n = self.df[term]
        return math.log((len(self.profs) - n + 0.5) / (n + 0.5) + 1)

    def match(self, interest: str, k: int = 5) -> list[Match]:
        """Top k professors, best first. Empty when no word matches anyone."""
        terms = list(dict.fromkeys(tokenize(interest)))
        scored = []
        for prof, tf, length in zip(self.profs, self.tfs, self.lengths):
            hits = [t for t in terms if t in tf]
            if not hits:
                continue
            norm = self.K1 * (1 - self.B + self.B * length / self.avgdl)
            score = sum(self._idf(t) * tf[t] * (self.K1 + 1) / (tf[t] + norm)
                        for t in hits)
            scored.append((score, hits, prof))
        scored.sort(key=lambda s: -s[0])
        return [Match(p["name"], p.get("email") or "", p.get("department") or "",
                      p.get("confidence") or "none", score, hits, p)
                for score, hits, p in scored[:k]]


def load_professors(data: Path = DATA) -> list[dict]:
    """Richest professor data available: summarized, else enriched, else roster.

    The first two are generated and git-ignored, so a fresh clone only has the
    roster. Roster rows have no paper data and get confidence "none", which makes
    them findable by name and department only.
    """
    for filename in ("professors_summarized.json", "professors_enriched.json"):
        path = data / filename
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    with (data / "professors.csv").open(newline="", encoding="utf-8") as fh:
        return [{**row, "confidence": "none"} for row in csv.DictReader(fh)]


def load_matcher(data: Path = DATA) -> Matcher:
    return Matcher(load_professors(data))
