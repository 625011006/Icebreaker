"""Turn text into the terms that are matched on."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter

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
    get gets getting got something anything everything someone thing things stuff
    really lot lots like
""".split())

# Everyday words that sentences are full of and papers seldom use. Being rare there made
# them look telling: "how companies decide what to charge" found electric charge. They
# count for less than other words, see Matcher.EVERYDAY.
EVERYDAY = set("""
    about actually affect affecting affects always area areas around ask asks away
    back become becomes becoming begin begins behind believe better big bring
    bringing brings build call called cause causes come comes coming create creates
    creating curious deal dealing deals decide decides deciding different done
    easier easy effect effects end enjoy enough even ever every explore exploring
    fast faster feel feels field figure find finding finds first fix follow give
    gives giving go goes going gone good great happen happened happening happens
    hard harder help helping helps hurt hurting hurts idea ideas impact impacts
    improve improving influence influences instead interesting involve involved
    involves keep keeping keeps kind kinds know knowing known knows last leave less
    let lets little long look looking looks love made make makes making many matter
    matters mean means move moving much need needs new next often old one ones other
    others part parts passionate people person place places possible prevent push
    pushes pushing put question questions raise raising reason reasons relate
    related relationship right role say says see seeing seen sees set show showing
    shows small someone sort start starting starts stay still stop stopping struggle
    struggling study studying survive take takes taking tell telling tells thing
    think thinking today together topic topics try trying turn turned turning two
    understand understanding understands use used useful uses using usually way ways
    well whole within work working works world wrong year years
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
