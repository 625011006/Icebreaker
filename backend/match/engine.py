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
from dataclasses import dataclass, field, replace
from os.path import commonprefix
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


# Papers spell these out, and use the letters for other things: "mL" is a volume and
# "ML" a single layer of atoms. So the letters stand for these phrases, and the
# phrase of a narrower or wider field counts for less.
ABBREVIATIONS = {
    "ai": {"artificial intelligence": 1.0, "machine learning": 0.7, "deep learning": 0.7},
    "ml": {"machine learning": 1.0},
    "llm": {"large language model": 1.0},
    "nlp": {"natural language processing": 1.0},
}
PHRASES = {phrase for phrases in ABBREVIATIONS.values() for phrase in phrases}

SEPARATOR = re.compile(r"[,;\n]")


def singular(word: str) -> str:
    """Rough plural folding, so "neutrinos" finds "neutrino"."""
    if len(word) <= 3 or not word.endswith("s") or word.endswith(("ss", "us", "is", "ics")):
        return word
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    return word[:-1]


# Language names that would lose what tells them from the letter.
CODE_NAME = r"\bc\+\+|\b[cf]#"
WORD = re.compile(CODE_NAME + r"|[a-z0-9]+")
# The end of "Alzheimer's" and "I'm", and all of "doesn't". Split at the apostrophe,
# they would leave an "s", "m" or "t" that matches hundreds of papers.
APOSTROPHE = re.compile(r"\b[a-z]+n['’]t\b|(?<=[a-z])['’](?:s|m|d|re|ve|ll)\b")


def words(text: str) -> list[str]:
    # Fold accents so "Niño" and "nino" are the same word.
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return [t for t in WORD.findall(APOSTROPHE.sub(" ", text)) if t not in STOP]


def tokenize(text: str) -> list[str]:
    return [singular(w) for w in words(text)]


def count_terms(tokens: list[str]) -> Counter:
    """How often a text has each word, and each phrase an abbreviation stands for."""
    counts = Counter(tokens)
    text = f" {' '.join(tokens)} "
    for phrase in PHRASES:
        if n := text.count(f" {phrase} "):
            counts[phrase] = n
    return counts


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
    matched_papers: list[dict] = field(repr=False)  # up to BEST_PAPERS, best first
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
    # What a second topic of a list adds. Enough to break ties, not to outrank the
    # best person for another topic.
    OTHER_TOPICS = 0.1

    def __init__(self, professors: list[dict], related: dict[str, str] | None = None):
        self.professors = professors
        self.related = related or {}
        self.docs = []  # (professor, paper or None, length)
        self.texts = []  # each document's words in order, to look for phrases
        self.index: dict[str, list[tuple[int, int]]] = {}  # term -> (doc number, count)
        for prof in professors:
            for text, paper in build_documents(prof):
                tokens = tokenize(text)
                for term, n in count_terms(tokens).items():
                    self.index.setdefault(term, []).append((len(self.docs), n))
                self.docs.append((prof, paper, len(tokens)))
                self.texts.append(f" {' '.join(tokens)} ")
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

        scored = self._score(interest) if interest.strip() else {}
        meanings = self.meanings(interest)
        matched, rest = [], []
        for prof in self.professors:
            if not (keep(prof, "department", departments) and keep(prof, "school", schools)):
                continue
            if id(prof) in scored:
                matched.append(scored[id(prof)])
            else:
                rest.append(Match(prof["name"], prof.get("email") or "",
                                  prof.get("department") or "",
                                  prof.get("confidence") or "none", 0.0, [], [], prof,
                                  meanings))
        matched.sort(key=lambda m: -m.score)
        rest.sort(key=lambda m: (_last_name(m.professor).casefold(), m.name.casefold()))
        return matched + rest

    def _is_phrase(self, topic: str) -> bool:
        """Whether some paper uses the topic as a phrase, as with "stock market"."""
        tokens = tokenize(topic)
        phrase = f" {' '.join(tokens)} "
        return len(tokens) > 1 and any(phrase in text for text in self.texts)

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
        scores: dict[int, float] = Counter()  # doc number -> score
        hits: dict[int, set[str]] = {}  # doc number -> terms
        meanings = self.meanings(interest)
        for word, terms in meanings.items():
            own = dict(self.index.get(singular(word), ()) if singular(word) in terms else ())
            counts: dict[int, float] = Counter()
            for term, (_, weight) in terms.items():
                for doc, n in self.index.get(term, ()):
                    counts[doc] += weight * n
                    hits.setdefault(doc, set()).add(term)
            # Related words may lift a paper but never lower one: their own words
            # are what students mean most, and an exact rare word is a strong sign.
            # A paper with only a related word counts as part of a paper here.
            own_idf = self._idf(len(own))
            any_idf = self._idf(sum(min(n, 1) for n in counts.values()))
            for doc, n in counts.items():
                scores[doc] += max(own_idf * self._weigh(own.get(doc, 0), doc),
                                   any_idf * self._weigh(n, doc))

        if self._is_phrase(interest):
            scores = {doc: score for doc, score in scores.items()
                      if all(hits[doc] & terms.keys() for terms in meanings.values())}
        by_prof: dict[int, list[int]] = {}
        for doc in scores:
            by_prof.setdefault(id(self.docs[doc][0]), []).append(doc)
        matches = {}
        for key, found in by_prof.items():
            best = sorted(found, key=lambda doc: -scores[doc])[:self.BEST_PAPERS]
            prof = self.docs[best[0]][0]
            matches[key] = Match(
                prof["name"], prof.get("email") or "", prof.get("department") or "",
                prof.get("confidence") or "none", sum(scores[doc] for doc in best),
                _found(meanings, set().union(*(hits[doc] for doc in best))),
                [self.docs[doc][1] for doc in best if self.docs[doc][1]], prof, meanings)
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
