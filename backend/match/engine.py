"""BM25 matcher with related words, over precomputed professor data. No network, stdlib only.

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
from .related import load_related, related_words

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
    related_terms: list[str]  # other words of the papers with a close meaning
    matched_papers: list[dict] = field(repr=False)  # up to BEST_PAPERS, best first
    professor: dict = field(repr=False)


class Matcher:
    """Ranks professors against a free-text interest. Does no file I/O.

    Every paper is scored on its own with BM25, and a professor's score is the sum
    of their best few papers. One document per professor would let a long
    publication list water down the papers that fit.

    With a table of related words, a paper that says "tumor" also counts, for
    less, towards "cancer". Without one, only the student's own words count.
    """

    K1, B = 1.5, 0.75
    BEST_PAPERS = 5
    # A related word counts for its similarity to this power, so 0.8 counts for
    # about two thirds of the real word.
    CLOSENESS = 2

    def __init__(self, professors: list[dict], related: dict[str, str] | None = None):
        self.professors = professors
        self.related = related or {}
        self.docs = []  # (professor, paper or None, length)
        self.index: dict[str, list[tuple[int, int]]] = {}  # term -> (doc number, count)
        for prof in professors:
            for text, paper in build_documents(prof):
                tokens = tokenize(text)
                for term, n in Counter(tokens).items():
                    self.index.setdefault(term, []).append((len(self.docs), n))
                self.docs.append((prof, paper, len(tokens)))
        self.avgdl = sum(d[2] for d in self.docs) / max(len(self.docs), 1)
        # Someone's name has no related words: "James" must not find every John,
        # nor "trees" Professor Wood.
        self.names = {t for p in professors for t in tokenize(p.get("name") or "")}

    def _idf(self, n: float) -> float:
        """How telling a term is that n papers have."""
        return math.log((len(self.docs) - n + 0.5) / (n + 0.5) + 1)

    def _weigh(self, n: float, doc: int) -> float:
        """BM25's count of a term: repeats add less and less, more so in long texts."""
        norm = self.K1 * (1 - self.B + self.B * self.docs[doc][2] / self.avgdl)
        return n * (self.K1 + 1) / (n + norm)

    def meanings(self, interest: str) -> dict[str, dict[str, tuple[str, float]]]:
        """For each word asked, the indexed terms that stand for it.

        Each term comes with the word it is folded from and how much it counts:
        1 for the student's own word, less for related ones.
        """
        found = {}
        for term, word in {singular(w): w for w in words(interest)}.items():
            found[word] = {term: (word, 1.0)}
            if term in self.names:
                continue
            for other, similarity in related_words(self.related, word):
                near = singular(other)
                if near in self.index and near not in self.names and other not in STOP:
                    found[word].setdefault(near, (other, similarity ** self.CLOSENESS))
        return found

    def match(self, interest: str, k: int = 5) -> list[Match]:
        """Top k professors, best first. Empty when no word matches anyone."""
        matches = list(self._score(interest).values())
        matches.sort(key=lambda m: -m.score)
        return matches[:k]

    def rank(self, interest: str = "", departments: list[str] | None = None,
             schools: list[str] | None = None) -> list[Match]:
        """Every professor that passes the filters, for the home screen's list.

        Professors who match the interest come first, best first. Everyone else
        follows by last name with score 0, so a student with no interests yet, or
        one whose words match nobody, still sees the whole list. Filters keep
        professors whose department or school is one of those given; leave one
        out (or pass an empty list) to keep everyone.
        """
        def keep(prof: dict, key: str, allowed: list[str] | None) -> bool:
            return not allowed or (prof.get(key) or "").casefold() in {
                a.casefold() for a in allowed}

        scored = self._score(interest) if interest.strip() else {}
        matched, rest = [], []
        for prof in self.professors:
            if not (keep(prof, "department", departments) and keep(prof, "school", schools)):
                continue
            if id(prof) in scored:
                matched.append(scored[id(prof)])
            else:
                rest.append(Match(prof["name"], prof.get("email") or "",
                                  prof.get("department") or "",
                                  prof.get("confidence") or "none", 0.0, [], [], [], prof))
        matched.sort(key=lambda m: -m.score)
        rest.sort(key=lambda m: (_last_name(m.professor).casefold(), m.name.casefold()))
        return matched + rest

    def _score(self, interest: str) -> dict[int, Match]:
        """A Match for each professor with a word of the interest, or a related one."""
        scores: dict[int, float] = Counter()  # doc number -> score
        hits: dict[int, dict[str, list[str]]] = {}  # doc number -> asked word -> terms
        meanings = self.meanings(interest)
        for word, terms in meanings.items():
            own = dict(self.index.get(singular(word), ()))
            counts: dict[int, float] = Counter()
            for term, (_, weight) in terms.items():
                for doc, n in self.index.get(term, ()):
                    counts[doc] += weight * n
                    hits.setdefault(doc, {}).setdefault(word, []).append(term)
            # Related words may lift a paper but never lower one: their own words
            # are what students mean most, and an exact rare word is a strong sign.
            # A paper with only a related word counts as part of a paper here.
            own_idf = self._idf(len(own))
            any_idf = self._idf(sum(min(n, 1) for n in counts.values()))
            for doc, n in counts.items():
                scores[doc] += max(own_idf * self._weigh(own.get(doc, 0), doc),
                                   any_idf * self._weigh(n, doc))

        typed = {singular(word) for word in meanings}
        by_prof: dict[int, list[int]] = {}
        for doc in scores:
            by_prof.setdefault(id(self.docs[doc][0]), []).append(doc)
        matches = {}
        for key, found in by_prof.items():
            best = sorted(found, key=lambda doc: -scores[doc])[:self.BEST_PAPERS]
            prof = self.docs[best[0]][0]
            own, near = [], Counter()
            for word, terms in meanings.items():
                seen = Counter(t for doc in best for t in hits[doc].get(word, ()))
                if singular(word) in seen:
                    own.append(word)
                for term, n in seen.items():
                    other, weight = terms[term]
                    if weight < 1 and term not in typed:
                        near[other] += weight * n * self._idf(len(self.index[term]))
            matches[key] = Match(
                prof["name"], prof.get("email") or "", prof.get("department") or "",
                prof.get("confidence") or "none", sum(scores[doc] for doc in best),
                own, [w for w, _ in near.most_common()],
                [self.docs[doc][1] for doc in best if self.docs[doc][1]], prof)
        return matches


def _last_name(prof: dict) -> str:
    parts = (prof.get("name") or "").split()
    return prof.get("last_name") or (parts[-1] if parts else "")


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
    return Matcher(load_professors(data), load_related())
