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

from .profile import build_documents

DATA = Path(__file__).resolve().parents[2] / "data"

# Words that say nothing about a research interest. Without the ordinary function
# words, "chemistry but with coding" would match an abstract for its "but".
STOP = set("""
    a an the and or but if not no nor so than then too very also only just some any
    all both each such other more most own same i im me my mine we our us you your
    he him his she her it its they them their this that these those there who whom
    whose which what when where why how of in on at by for from with without into
    onto out over under up down off to as about between through during before after
    above below while because until again be been being is am are was were do does
    did have has had having can could will would shall should may might must
    research want interested
""".split())


def singular(word: str) -> str:
    """Rough plural folding, so "neutrinos" finds "neutrino"."""
    if len(word) <= 3 or not word.endswith("s") or word.endswith(("ss", "us", "is", "ics")):
        return word
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    return word[:-1]


def words(text: str) -> list[str]:
    # Fold accents so "Niño" and "nino" are the same word.
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return [t for t in re.findall(r"[a-z0-9]+", text) if t not in STOP]


def tokenize(text: str) -> list[str]:
    return [singular(w) for w in words(text)]


@dataclass
class Match:
    name: str
    email: str
    department: str
    confidence: str
    score: float
    matched_terms: list[str]  # the "why", in the student's own words
    matched_papers: list[dict] = field(repr=False)  # up to BEST_PAPERS, best first
    professor: dict = field(repr=False)


class Matcher:
    """Ranks professors against a free-text interest. Does no file I/O.

    Every paper is scored on its own with BM25, and a professor's score is the sum
    of their best few papers. One document per professor would let a long
    publication list water down the papers that fit.
    """

    K1, B = 1.5, 0.75
    BEST_PAPERS = 5

    def __init__(self, professors: list[dict]):
        self.docs = []  # (professor, paper or None, term counts, length)
        for prof in professors:
            for text, paper in build_documents(prof):
                tokens = tokenize(text)
                self.docs.append((prof, paper, Counter(tokens), len(tokens)))
        self.avgdl = sum(d[3] for d in self.docs) / max(len(self.docs), 1)
        self.df = Counter(t for _, _, tf, _ in self.docs for t in tf)

    def _idf(self, term: str) -> float:
        n = self.df[term]
        return math.log((len(self.docs) - n + 0.5) / (n + 0.5) + 1)

    def match(self, interest: str, k: int = 5) -> list[Match]:
        """Top k professors, best first. Empty when no word matches anyone."""
        asked = {singular(w): w for w in words(interest)}  # indexed form -> as typed
        idf = {t: self._idf(t) for t in asked}
        by_prof: dict[int, tuple[dict, list]] = {}
        for prof, paper, tf, length in self.docs:
            hits = [t for t in asked if t in tf]
            if not hits:
                continue
            norm = self.K1 * (1 - self.B + self.B * length / self.avgdl)
            score = sum(idf[t] * tf[t] * (self.K1 + 1) / (tf[t] + norm) for t in hits)
            by_prof.setdefault(id(prof), (prof, []))[1].append((score, hits, paper))

        matches = []
        for prof, scored in by_prof.values():
            best = sorted(scored, key=lambda s: -s[0])[:self.BEST_PAPERS]
            found = {t for _, hits, _ in best for t in hits}
            matches.append(Match(
                prof["name"], prof.get("email") or "", prof.get("department") or "",
                prof.get("confidence") or "none", sum(s for s, _, _ in best),
                [word for t, word in asked.items() if t in found],
                [paper for _, _, paper in best if paper], prof))
        matches.sort(key=lambda m: -m.score)
        return matches[:k]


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
