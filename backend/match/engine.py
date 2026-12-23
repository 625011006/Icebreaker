"""BM25 matcher with related words, over precomputed professor data. No network, stdlib only.

    from backend.match.engine import load_matcher
    load_matcher().match("dark matter", k=5)
"""

from __future__ import annotations

import csv
import json
import math
import re
from array import array
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from functools import lru_cache
from os.path import commonprefix
from pathlib import Path

from .index import DiskIndex, MemoryIndex
from .related import load_related, related_words
from .text import (ABBREVIATIONS, CODE_NAME, EVERYDAY, STOP, count_terms, singular, tokenize,
                   words)

DATA = Path(__file__).resolve().parents[2] / "data"
# Richest first.
SOURCES = ("professors_summarized.json", "professors_enriched.json", "professors.csv")

SEPARATOR = re.compile(r"[,;\n]")


def split_topics(interest: str) -> list[str]:
    """The topics of a list like "AI, stock market and geopolitics", else [].

    Only commas, semicolons or new lines make a list, and only if nothing in it is
    a filler word: "how animals run, jump and swim" is one interest.
    """
    if not SEPARATOR.search(interest):
        return []
    parts = [p for piece in SEPARATOR.split(interest)
             for p in re.split(r"\band\b|&", piece, flags=re.IGNORECASE)]
    topics = list(dict.fromkeys(p.strip(" .!?") for p in parts if p.strip(" .!?")))
    if len(topics) < 2 or any(len(words(t)) != len(t.split()) for t in topics):
        return []
    return topics


def same_word(a: str, b: str) -> bool:
    """Whether two related words are forms of one: melt and melting, math and
    mathematics. Being related matters: "form" and "former" pass here too."""
    shared = len(commonprefix([a, b]))
    return shared >= 4 and shared >= min(len(a), len(b)) - 2


# For each word a student typed, the indexed terms that stand for it. Each term comes
# with the word it is folded from and how much it counts: 1 for the typed word.
Meanings = dict[str, dict[str, tuple[str, float]]]


def mentioned(meanings: Meanings, text: str) -> list[str]:
    """The word the text has for each one asked: the student's own if it can be."""
    return _found(meanings, set(count_terms(tokenize(text))))


def _found(meanings: Meanings, terms: set[str]) -> list[str]:
    found = []
    for options in meanings.values():
        there = [option for term, option in options.items() if term in terms]
        if there:
            found.append(max(there, key=lambda option: option[1])[0])
    return found


@dataclass
class Match:
    name: str
    email: str
    department: str
    confidence: str
    score: float
    matched_terms: list[str]  # the "why": the student's words, or a related one found
    matched_papers: Sequence[dict] = field(repr=False)  # up to BEST_PAPERS, best first
    professor: dict = field(repr=False)
    meanings: Meanings = field(repr=False)
    topic: str = ""  # the one of the student's listed topics that this match is about


class Matcher:
    """Ranks professors against a free-text interest. Does no file I/O.

    Every paper is scored on its own with BM25, and a professor's score is the sum
    of their best few papers. One document per professor would let a long
    publication list water down the papers that fit.

    With a table of related words, "melt" also finds "melting", for a bit less.
    Words that only have a close meaning, as "veggies" and "vegetables", stand in when
    no paper has the student's word. Used for every word, they buried the exact
    matches as often as they helped. See docs/MATCHING_ENGINE.md.

    Topics in a list are scored on their own, so that the best people for each come
    first. Added up, a topic with common words or many papers hid the others.
    """

    K1, B = 1.5, 0.75
    BEST_PAPERS = 5
    # A related word counts for its similarity to this power, so 0.8 counts for
    # about two thirds of the real word.
    CLOSENESS = 2
    # What an everyday word such as "helping" counts for, next to 1 for other words.
    EVERYDAY = 0.3
    # A professor whose best papers have only some of the words counts for less: the
    # score is multiplied by the share they have, by weight, to this power.
    ALL_WORDS = 0.5
    # What a second topic of a list adds. Enough to break ties, not to outrank the
    # best person for another topic.
    OTHER_TOPICS = 0.1

    def __init__(self, professors: list[dict] | DiskIndex,
                 related: dict[str, str] | None = None):
        self.index = (professors if isinstance(professors, DiskIndex)
                      else MemoryIndex(professors))
        self.professors = self.index.professors
        self.related = related or {}
        lengths = self.index.lengths
        average = sum(lengths) / max(len(lengths), 1)
        # BM25's share for a document's length: repeats add less in long texts.
        self.norms = array("d", (self.K1 * (1 - self.B + self.B * n / average)
                                 for n in lengths))
        # Someone's name has no related words: "James" must not find every John,
        # nor "trees" Professor Wood.
        self.names = {t for p in self.professors for t in tokenize(p.get("name") or "")}
        self.by_name = sorted(self.professors, key=lambda p: (
            _last_name(p).casefold(), p["name"].casefold()))
        # Opening a professor repeats the search that found them, and so does showing
        # more of the list.
        self._score = lru_cache(maxsize=8)(self._score)

    def _idf(self, n: float) -> float:
        """How telling a term is that n papers have."""
        return math.log((len(self.norms) - n + 0.5) / (n + 0.5) + 1)

    def meanings(self, interest: str) -> Meanings:
        found = {}
        for term, word in {singular(w): w for w in words(interest)}.items():
            found[word] = {term: (word, 1.0)}
            if term in ABBREVIATIONS:
                found[word] = {phrase: (phrase, weight)
                               for phrase, weight in ABBREVIATIONS[term].items()}
                continue
            if term in self.names:
                continue
            for other, similarity in related_words(self.related, word):
                near = singular(other)
                if term in self.index and not same_word(term, near):
                    continue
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

        def kept(profs: list[dict]) -> list[dict]:
            return [p for p in profs if keep(p, "department", departments)
                    and keep(p, "school", schools)]

        scored = self._score(interest) if interest.strip() else {}
        meanings = self.meanings(interest)
        matched = [scored[id(p)] for p in kept(self.professors) if id(p) in scored]
        matched.sort(key=lambda m: -m.score)
        return matched + [self._no_match(p, meanings) for p in kept(self.by_name)
                          if id(p) not in scored]

    def match_for(self, prof: dict, interest: str = "") -> Match:
        """One of `professors`, with score 0 if they don't fit the interest."""
        scored = self._score(interest) if interest.strip() else {}
        return scored.get(id(prof)) or self._no_match(prof, self.meanings(interest))

    @staticmethod
    def _no_match(prof: dict, meanings: Meanings) -> Match:
        return Match(prof["name"], prof.get("email") or "", prof.get("department") or "",
                     prof.get("confidence") or "none", 0.0, [], [], prof, meanings)

    def _score(self, interest: str) -> dict[int, Match]:
        """A Match for each professor who fits the interest, or one topic of a list."""
        results = []
        for topic in split_topics(interest):
            # Half of "agentic coding" would find DNA coding, so a topic needs all
            # of its words known.
            known = all(any(t in self.index for t in terms)
                        for terms in self.meanings(topic).values())
            matches = self._score_topic(topic) if known else {}
            if matches:
                results.append((topic, matches))
        if not results:
            return self._score_topic(interest)

        # Scores of different topics aren't comparable, so each is taken as a share
        # of the topic's best.
        shares: dict[int, list[tuple[float, str, Match]]] = {}
        for topic, matches in results:
            top = max(m.score for m in matches.values())
            for key, match in matches.items():
                shares.setdefault(key, []).append((match.score / top, topic, match))
        combined = {}
        for key, found in shares.items():
            best, topic, match = max(found, key=lambda f: f[0])
            others = sum(share for share, _, _ in found) - best
            combined[key] = replace(match, score=best + self.OTHER_TOPICS * others,
                                    topic=topic)
        return combined

    def _score_topic(self, interest: str) -> dict[int, Match]:
        """A Match for each professor with a word of the interest, or a related one.

        If papers use the whole interest as a phrase, one with only some of its
        words is about something else: carbon stocks aren't the stock market.
        """
        scores: dict[int, float] = {}  # doc number -> score
        meanings = self.meanings(interest)
        norms, more = self.norms, self.K1 + 1
        found: dict[str, dict[int, int]] = {}  # term -> doc number -> count
        having = []  # for each word, the docs with it or something that stands for it
        weights = []  # for each word, how telling it is
        for word, terms in meanings.items():
            for term in terms:
                if term not in found:
                    found[term] = self.index.postings(term)
            own = found[singular(word)] if singular(word) in terms else {}
            if len(terms) == 1 and own:
                counts: dict[int, float] = own
            else:
                counts = {}
                for term, (_, weight) in terms.items():
                    for doc, n in found[term].items():
                        counts[doc] = counts.get(doc, 0) + weight * n
            having.append(counts)
            # Related words may lift a paper but never lower one: their own words
            # are what students mean most, and an exact rare word is a strong sign.
            # A paper with only a related word counts as part of a paper here.
            own_idf = self._idf(len(own))
            any_idf = self._idf(sum(min(n, 1) for n in counts.values()))
            if word in EVERYDAY:
                own_idf, any_idf = own_idf * self.EVERYDAY, any_idf * self.EVERYDAY
            weights.append(any_idf if counts else 0)
            for doc, n in counts.items():
                norm, mine = norms[doc], own.get(doc, 0)
                scores[doc] = scores.get(doc, 0) + max(
                    own_idf * (mine * more / (mine + norm)),
                    any_idf * (n * more / (n + norm)))

        if self.index.has_phrase(tokenize(interest)):
            scores = {doc: score for doc, score in scores.items()
                      if all(doc in docs for docs in having)}
        by_prof: dict[int, list[int]] = {}
        for doc in scores:
            by_prof.setdefault(self.index.owners[doc], []).append(doc)
        matches = {}
        for owner, docs in by_prof.items():
            best = sorted(docs, key=lambda doc: -scores[doc])[:self.BEST_PAPERS]
            prof = self.professors[owner]
            has = sum(weight for weight, docs_with in zip(weights, having)
                      if any(doc in docs_with for doc in best))
            matches[id(prof)] = Match(
                prof["name"], prof.get("email") or "", prof.get("department") or "",
                prof.get("confidence") or "none", sum(scores[doc] for doc in best) * (has / sum(weights)) ** self.ALL_WORDS,
                _found(meanings, {term for term, docs in found.items()
                                  if any(doc in docs for doc in best)}),
                self.index.papers(best), prof, meanings)
        return matches


def _last_name(prof: dict) -> str:
    parts = (prof.get("name") or "").split()
    return prof.get("last_name") or (parts[-1] if parts else "")


def source_file(data: Path = DATA) -> Path:
    """Richest professor data available: summarized, else enriched, else roster."""
    return next((data / name for name in SOURCES[:-1] if (data / name).exists()),
                data / SOURCES[-1])


def load_professors(data: Path = DATA) -> list[dict]:
    """Every professor in the richest file.

    The first two are generated and git-ignored, so a fresh clone only has the
    roster. Roster rows have no paper data and get confidence "none", which makes
    them findable by name and department only.
    """
    path = source_file(data)
    if path.suffix == ".json":
        return json.loads(path.read_text(encoding="utf-8"))
    with path.open(newline="", encoding="utf-8") as fh:
        return [{**row, "confidence": "none"} for row in csv.DictReader(fh)]


def load_matcher(data: Path = DATA) -> Matcher:
    return Matcher(load_professors(data), load_related())
