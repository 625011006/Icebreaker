"""Decide whether a published byline could be a given roster professor.

OpenAlex bylines and UCI's roster rarely agree letter for letter (initials,
hyphens, accents, nicknames, double surnames), but a loose comparison accepts
the wrong person. The rules here are deliberately asymmetric: tolerate every
formatting difference we know of, and reject any real conflict.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

NO_MATCH, INITIAL_MATCH, FULL_MATCH = 0, 1, 2

# Explicit pairs only. A prefix rule would also equate Jin/Jing and Paul/Paula.
NICKNAMES = [
    {"agnes", "anyes"}, {"alex", "alexander", "aleksandr", "sasha"}, {"andrew", "andy"},
    {"bill", "william", "will"}, {"bob", "rob", "robert"},
    {"chris", "christopher"}, {"dan", "daniel"}, {"dave", "david"},
    {"don", "donald"}, {"doug", "douglas"}, {"greg", "gregory"},
    {"jeff", "jeffrey"}, {"jen", "jennifer", "jenny"}, {"jim", "james"},
    {"jon", "jonathan"}, {"kate", "katherine"}, {"kathy", "kathleen"},
    {"katya", "katsiaryna", "ekaterina"}, {"ken", "kenneth"},
    {"matt", "matthew"}, {"mike", "michael"}, {"phil", "philip"},
    {"ron", "ronald"}, {"steve", "steven", "stephen"}, {"tim", "timothy"},
    {"tom", "thomas"},
]

# Names the UCI site spells differently from the professor's own papers.
ROSTER_ALIASES = {
    "Chenyang Sunny Jiang": "Sunny C. Jiang",
    "Christine Suetterlin": "Christine Sütterlin",
    "Eman Azizi": "Emanuel Azizi",
    # As plain "Grace Lee" this found a different Grace Lee at UCI.
    "Grace Lee": "Yuh Chwen G. Lee",
    "Houlin Xin": "Huolin Xin",
    "James P. Dourish": "Paul Dourish",
    "Liz Chrastil": "Elizabeth R. Chrastil",
    "Nick Baker": "Nicholas E. Baker",
    "Paata Ivanisvilli": "Paata Ivanisvili",
    "Seu Sim": "Seunghyun Sim",
    "Sheryl Tsai": "Shiou-Chuan Tsai",
}

PARTICLES = {"van", "von", "de", "der", "den", "la", "le", "del", "di"}


def tokens(name: str) -> list[str]:
    """Lowercase, accent-free name parts; hyphens and periods split parts."""
    if name.count(",") == 1:  # "Last, First"
        last, first = name.split(",")
        name = f"{first} {last}"
    name = re.sub(r"['’`]", "", name)
    name = re.sub(r"[\u2010-\u2015]", "-", name)
    ascii_name = (unicodedata.normalize("NFKD", name)
                  .encode("ascii", "ignore").decode().lower())
    return re.findall(r"[a-z]+", ascii_name)


@dataclass(frozen=True)
class Person:
    given: tuple[str, ...]
    surname: tuple[str, ...]
    tail: tuple[str, ...] = ()  # second surname that is often left off bylines


def parse_person(name: str, email: str = "") -> Person:
    """Split a roster name, using the email to spot double surnames.

    "Luis A Jauregui Paredes" publishes as Jauregui, but "Mark Ross England"
    publishes as England. The name alone cannot tell them apart; the email
    (lajaure1@ vs mark.england@) can.
    """
    name = ROSTER_ALIASES.get(name, name)
    parts = tokens(name)
    if len(parts) < 2:
        return Person((), tuple(parts))
    # A hyphenated final part is one surname: "Sanchez-Yamagishi".
    start = len(parts) - max(1, len(tokens(name.split()[-1])))
    while start > 1 and parts[start - 1] in PARTICLES:
        start -= 1

    local = re.sub(r"[^a-z]", "", email.split("@")[0].lower())
    words = {w.strip(".").lower() for w in name.split()}  # not half of "Mu-chun"
    if local and parts[-1][:4] not in local:
        for i in range(start - 1, 0, -1):
            if len(parts[i]) >= 4 and parts[i] in words and parts[i][:5] in local:
                return Person(tuple(parts[:i]), tuple(parts[i:start]),
                              tuple(parts[start:]))
    return Person(tuple(parts[:start]), tuple(parts[start:]))


def _compare_given(a: str, b: str) -> int:
    if a == b:
        return INITIAL_MATCH if len(a) == 1 else FULL_MATCH
    if len(a) == 1 or len(b) == 1:
        return INITIAL_MATCH if a[0] == b[0] else NO_MATCH
    if any(a in group and b in group for group in NICKNAMES):
        return FULL_MATCH
    return NO_MATCH


def _compare_given_lists(a: tuple[str, ...], b: tuple[str, ...]) -> int:
    if not a or not b:
        return NO_MATCH
    if len("".join(a)) > 2 and "".join(a) == "".join(b):  # Li-Sheng / Lisheng
        return FULL_MATCH
    first = _compare_given(a[0], b[0])
    if first and len(a) > 1 and len(b) > 1 and not _compare_given(a[1], b[1]):
        return NO_MATCH  # conflicting middle names mean different people
    return first


def match_byline(byline: str, person: Person) -> int:
    """NO_MATCH, INITIAL_MATCH ("J. Smith") or FULL_MATCH ("James Smith")."""
    parts = tuple(tokens(byline))
    for surname in (person.surname + person.tail, person.surname):
        n = len(surname)
        if len(parts) <= n or parts[-n:] != surname:
            continue
        given = parts[:-n]
        strength = _compare_given_lists(given, person.given)
        # "A. Richard Chamberlin" also publishes as "Richard Chamberlin".
        if not strength and len(person.given) > 1 and len(person.given[0]) == 1:
            strength = _compare_given_lists(given, person.given[1:])
        return strength
    return NO_MATCH


def middle_initial(byline: str, person: Person) -> str:
    """The byline's middle initial, if it has one the roster name lacks."""
    given = tokens(byline)[:-len(person.surname)]
    if len(person.given) != 1 or len(given) < 2:
        return ""
    if "".join(given) == person.given[0]:
        return ""
    return given[1][0]


def search_phrase(person: Person) -> str:
    """OpenAlex byline search: quoted so all parts match the same author, with
    ~2 to allow middle names, OR-ed with the initials form."""
    last = " ".join(person.surname)
    if not person.given:
        return f'"{last}"'
    first = person.given[0]
    forms = [f'"{first} {last}"~2']
    if len(person.given) > 1:
        forms.append(f'"{" ".join(person.given)} {last}"')
        if len(first) == 1:
            forms.append(f'"{person.given[1]} {last}"~2')
    if len(first) > 1:
        forms.append(f'"{first[0]} {last}"~2')
    for group in NICKNAMES:
        if first in group:
            forms += [f'"{n} {last}"~2' for n in sorted(group - {first})]
    return " OR ".join(dict.fromkeys(forms))
