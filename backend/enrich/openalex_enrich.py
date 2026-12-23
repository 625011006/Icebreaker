#!/usr/bin/env python3
"""Enrich the roster with research content from OpenAlex.

Input : data/professors.csv          (name, email, department, ... from roster)
Output: data/professors_enriched.json (roster + resolved OpenAlex author + notable paper)
        data/professors_enriched.csv  (flat summary for quick scanning)

Needs OPENALEX_API_KEY (free, https://openalex.org/signup) in the environment or
in .env. Without a key OpenAlex allows about 100 searches a day, which is not
enough for the roster. Responses are cached, so an interrupted run resumes.

The hard part is disambiguation. A wrong-person match is worse than no match,
because a student would email a professor about someone else's paper. So an
author is accepted only when all of these hold:

  1. Name: their byline is compatible with the roster name (see names.py), and
     at least one byline spells the first name out.
  2. UCI: that same byline is affiliated with UCI on a paper, or their public
     ORCID record lists UCI as an employer (this covers recent hires).
  3. Field: their papers are in fields the department works in. A neighbouring
     field is enough only when nobody else at UCI fits the name.
  4. No rival: no second, distinct author passes the same tests.

OpenAlex profiles can still mix in papers by namesakes, so a paper is used only
if it can be tied to the UCI person: a UCI byline, their verified ORCID, or a
coauthor shared with such a paper. Those are ranked by how well they suit an
email: recent, cited, with a usable abstract, and led by the professor where
possible. All of them are kept in `papers`, best first, for the matching engine;
the best is also `notable`. `research_topics` lists their topics, most frequent
first.

confidence:
  high      - accepted author with a usable paper
  medium    - accepted author, no usable paper
  low       - candidates exist but none could be confirmed (see match_reason)
  none      - no candidate at all
  unchecked - not looked up, because OpenAlex failed or the daily limit ran out
"""

from __future__ import annotations

import csv
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter
from datetime import date
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[2]
if __package__ in (None, ""):  # run as a script
    sys.path.insert(0, str(ROOT))
from backend.enrich.names import (FULL_MATCH, NO_MATCH, match_byline,  # noqa: E402
                                  middle_initial, parse_person, search_phrase)
from backend.enrich.saved_answers import SavedAnswers  # noqa: E402

UCI = "I204250578"
DATA = ROOT / "data"
API = "https://api.openalex.org"
RECENT_SINCE = date.today().year - 7
MAX_AUTHORS = 25         # above this, one person's role in a paper is unclear
MIN_ABSTRACT_WORDS = 40
MIN_FIELD_SHARE = 0.5
MIN_WORKS_IF_NEIGHBOURING = 5
AMBIGUOUS = "two different people at UCI fit this name"

# OpenAlex topic fields per department. The first set is what the department is;
# the second is what its faculty also publish in. See field_fits() and choose().
DEPT_FIELDS = {
    "Mathematics": (
        {"Mathematics", "Computer Science", "Physics and Astronomy"},
        {"Engineering", "Decision Sciences", "Economics, Econometrics and Finance",
         "Biochemistry, Genetics and Molecular Biology", "Materials Science"}),
    "Physics & Astronomy": (
        {"Physics and Astronomy"},
        {"Materials Science", "Engineering", "Chemistry", "Energy",
         "Biochemistry, Genetics and Molecular Biology", "Computer Science"}),
    "Chemistry": (
        {"Chemistry", "Chemical Engineering", "Materials Science",
         "Biochemistry, Genetics and Molecular Biology",
         "Earth and Planetary Sciences", "Environmental Science"},
        {"Physics and Astronomy", "Engineering", "Energy",
         "Pharmacology, Toxicology and Pharmaceutics"}),
    "Earth System Science": (
        {"Earth and Planetary Sciences", "Environmental Science"},
        {"Agricultural and Biological Sciences", "Engineering"}),
    # Medicine is never a core field below. Many biologists publish in it, but so
    # does the medical school, which is where a UCI namesake is most likely.
    "Developmental and Cell Biology": (
        {"Biochemistry, Genetics and Molecular Biology",
         "Agricultural and Biological Sciences"},
        {"Medicine", "Neuroscience", "Immunology and Microbiology", "Chemistry",
         "Engineering", "Materials Science", "Physics and Astronomy",
         "Mathematics", "Computer Science",
         "Environmental Science"}),  # e.g. effects of pollutants on development
    "Ecology and Evolutionary Biology": (
        {"Agricultural and Biological Sciences", "Environmental Science",
         "Biochemistry, Genetics and Molecular Biology"},
        {"Earth and Planetary Sciences", "Immunology and Microbiology", "Medicine",
         "Neuroscience", "Mathematics", "Computer Science", "Engineering"}),
    "Molecular Biology and Biochemistry": (
        {"Biochemistry, Genetics and Molecular Biology",
         "Immunology and Microbiology", "Chemistry"},
        {"Medicine", "Agricultural and Biological Sciences", "Neuroscience",
         "Pharmacology, Toxicology and Pharmaceutics", "Chemical Engineering",
         "Materials Science", "Engineering", "Physics and Astronomy",
         "Computer Science"}),
    "Neurobiology and Behavior": (
        {"Neuroscience", "Psychology", "Biochemistry, Genetics and Molecular Biology"},
        {"Medicine", "Agricultural and Biological Sciences", "Computer Science",
         "Engineering", "Pharmacology, Toxicology and Pharmaceutics"}),
    # Mostly joint appointees from mathematics, computing, engineering and medicine.
    "Systems Biology": (
        {"Biochemistry, Genetics and Molecular Biology", "Mathematics",
         "Computer Science"},
        {"Medicine", "Engineering", "Physics and Astronomy", "Neuroscience",
         "Agricultural and Biological Sciences", "Immunology and Microbiology",
         "Chemistry", "Materials Science"}),
}

# Teaching faculty often publish on education rather than on their department's
# subject. This is an OpenAlex subfield, so work_field() reports it separately.
EDUCATION = "Education"

# The remaining schools, in families that publish in the same places. Written by
# hand from OpenAlex's 26 fields; see field_fits() for how the two sets are used.
_BIOCHEM = "Biochemistry, Genetics and Molecular Biology"
_PHARMA = "Pharmacology, Toxicology and Pharmaceutics"
_ECON = "Economics, Econometrics and Finance"
_BUSINESS = "Business, Management and Accounting"

_COMPUTING = (
    {"Computer Science", "Mathematics", "Engineering"},
    {"Decision Sciences", "Social Sciences", "Psychology", "Neuroscience", _BIOCHEM,
     "Medicine", "Physics and Astronomy", _ECON, EDUCATION, "Health Professions",
     "Arts and Humanities", _BUSINESS, "Environmental Science"})
_SOCIETY = (
    {"Social Sciences", "Arts and Humanities", _ECON},
    {"Psychology", _BUSINESS, "Decision Sciences", "Health Professions", "Medicine",
     "Environmental Science", EDUCATION, "Computer Science"})
_HUMANITIES = (
    {"Arts and Humanities", "Social Sciences"},
    {"Psychology", _ECON, _BUSINESS, "Computer Science", "Environmental Science",
     "Medicine", EDUCATION})
_BASIC_MEDICINE = (
    {_BIOCHEM, "Neuroscience", "Immunology and Microbiology", "Medicine"},
    {_PHARMA, "Agricultural and Biological Sciences", "Chemistry", "Engineering",
     "Computer Science", "Psychology", "Physics and Astronomy", "Materials Science",
     "Chemical Engineering"})
# A physician and a namesake elsewhere in the medical school cannot be told apart
# by field. The tests on name, UCI byline and rivals still apply.
_CLINICAL = (
    {"Medicine", _BIOCHEM, "Neuroscience"},
    {"Immunology and Microbiology", _PHARMA, "Psychology", "Health Professions",
     "Nursing", "Dentistry", "Engineering", "Computer Science",
     "Physics and Astronomy", "Social Sciences", EDUCATION})

DEPT_FIELDS.update({
    **dict.fromkeys(["Computer Science", "Informatics"], _COMPUTING),
    "Statistics": (
        {"Mathematics", "Computer Science", "Decision Sciences"},
        {"Medicine", _BIOCHEM, "Engineering", "Neuroscience", "Psychology",
         "Social Sciences", "Environmental Science", _ECON, "Physics and Astronomy",
         "Earth and Planetary Sciences", "Health Professions"}),
    "Electrical Engineering and Computer Science": (
        {"Engineering", "Computer Science"},
        {"Physics and Astronomy", "Materials Science", "Mathematics", "Energy",
         "Medicine", "Neuroscience", "Decision Sciences", _BIOCHEM}),
    "Mechanical and Aerospace Engineering": (
        {"Engineering", "Computer Science", "Energy", "Chemical Engineering"},
        {"Physics and Astronomy", "Materials Science", "Mathematics",
         "Environmental Science", "Earth and Planetary Sciences", "Medicine",
         "Chemistry", _BIOCHEM, "Neuroscience"}),
    "Civil and Environmental Engineering": (
        {"Engineering", "Environmental Science", "Earth and Planetary Sciences"},
        {"Social Sciences", "Computer Science", "Materials Science", "Energy",
         "Decision Sciences", "Physics and Astronomy", "Chemistry", "Mathematics",
         "Agricultural and Biological Sciences", _BIOCHEM, _ECON,
         "Chemical Engineering"}),
    "Biomedical Engineering": (
        {"Engineering", _BIOCHEM, "Neuroscience", "Physics and Astronomy"},
        {"Medicine", "Materials Science", "Computer Science", "Chemistry",
         "Immunology and Microbiology", "Chemical Engineering", "Mathematics",
         "Psychology"}),
    **dict.fromkeys(
        ["Chemical and Biomolecular Engineering", "Materials Science and Engineering"],
        ({"Materials Science", "Engineering", "Chemical Engineering", "Chemistry",
          "Energy"},
         {_BIOCHEM, "Physics and Astronomy", "Environmental Science", "Medicine",
          "Computer Science", "Immunology and Microbiology"})),

    **dict.fromkeys(["Anthropology", "Chicano/Latino Studies", "Political Science",
                     "Global and International Studies", "Social Sciences", "Sociology",
                     "Law", "Criminology, Law and Society", "Social Ecology",
                     "Urban Planning and Public Policy"], _SOCIETY),
    "Economics": (
        {_ECON, "Decision Sciences", "Social Sciences"},
        {_BUSINESS, "Mathematics", "Psychology", "Medicine", "Environmental Science",
         "Computer Science", "Engineering", "Health Professions", EDUCATION}),
    "Business": (
        {_BUSINESS, _ECON, "Decision Sciences"},
        {"Social Sciences", "Psychology", "Computer Science", "Engineering",
         "Mathematics", "Medicine", "Health Professions", EDUCATION}),
    **dict.fromkeys(["Cognitive Sciences", "Psychology"], (
        {"Psychology", "Neuroscience", "Social Sciences"},
        {"Computer Science", "Medicine", "Decision Sciences", "Mathematics",
         "Arts and Humanities", "Health Professions", EDUCATION, _ECON,
         "Engineering", _BUSINESS})),
    "Language Science": (
        {"Computer Science", "Psychology", "Arts and Humanities", "Neuroscience"},
        {"Social Sciences", EDUCATION, "Medicine"}),
    "Logic and Philosophy of Science": (
        {"Arts and Humanities", "Mathematics", "Computer Science"},
        {"Social Sciences", "Physics and Astronomy", "Psychology", "Decision Sciences",
         _ECON}),
    "Education": (
        {EDUCATION, "Psychology", "Social Sciences"},
        {"Computer Science", "Neuroscience", "Arts and Humanities", _ECON, "Medicine",
         "Decision Sciences", "Health Professions"}),

    **dict.fromkeys(["African American Studies", "Art History", "Asian American Studies",
                     "Classics", "Comparative Literature", "East Asian Studies", "English",
                     "European Languages and Studies", "Film and Media Studies",
                     "Gender and Sexuality Studies", "History", "Humanities",
                     "Philosophy", "Religious Studies", "Spanish and Portuguese",
                     "Art", "Dance", "Drama", "Music"], _HUMANITIES),

    **dict.fromkeys(["Environmental and Occupational Health",
                     "Epidemiology and Biostatistics", "Health, Society, and Behavior",
                     "Population Health and Disease Prevention", "Public Health"], (
        {"Medicine", "Environmental Science", "Health Professions", "Social Sciences"},
        {"Psychology", _BIOCHEM, "Immunology and Microbiology", _PHARMA, "Nursing",
         "Agricultural and Biological Sciences", _ECON, "Mathematics", "Engineering",
         "Computer Science", "Neuroscience"})),
    "Nursing": (
        {"Medicine", "Nursing", "Health Professions", "Psychology"},
        {"Social Sciences", "Computer Science", "Engineering", _BIOCHEM, "Neuroscience",
         EDUCATION}),
    **dict.fromkeys(["Pharmaceutical Sciences", "Clinical Pharmacy Practice"], (
        {_PHARMA, _BIOCHEM, "Medicine", "Chemistry", "Neuroscience"},
        {"Immunology and Microbiology", "Materials Science", "Chemical Engineering",
         "Engineering", "Computer Science", "Agricultural and Biological Sciences",
         "Health Professions", EDUCATION})),

    **dict.fromkeys(["Anatomy and Neurobiology", "Biological Chemistry",
                     "Microbiology and Molecular Genetics",
                     "Physiology and Biophysics"], _BASIC_MEDICINE),
    **dict.fromkeys(["Anesthesiology and Perioperative Care", "Dermatology",
                     "Emergency Medicine", "Family Medicine", "Medicine",
                     "Neurological Surgery", "Neurology", "Obstetrics and Gynecology",
                     "Ophthalmology", "Orthopaedic Surgery", "Otolaryngology",
                     "Pathology and Laboratory Medicine", "Pediatrics",
                     "Physical Medicine and Rehabilitation", "Plastic Surgery",
                     "Psychiatry and Human Behavior", "Radiation Oncology",
                     "Radiological Sciences", "Surgery", "Urology"], _CLINICAL),
})

NOT_PAPERS = {"erratum", "retraction", "paratext", "dataset", "peer-review", "editorial"}
WORK_FIELDS = ("id,title,publication_year,doi,cited_by_count,type,is_retracted,"
               "primary_topic,topics,authorships")


class LookupFailed(Exception):
    """OpenAlex did not answer. Never the same thing as "no match"."""


class DailyLimitReached(LookupFailed):
    pass


_MIN_INTERVAL = 0.2  # seconds between requests
_last_call = [0.0]


@lru_cache(maxsize=None)
def saved_answers() -> SavedAnswers:
    """Opened at the first lookup, so that importing this file touches no data."""
    return SavedAnswers(DATA / ".cache_openalex.db", DATA / ".cache_openalex.json")


def load_api_key() -> str:
    if os.environ.get("OPENALEX_API_KEY"):
        return os.environ["OPENALEX_API_KEY"].strip()
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "OPENALEX_API_KEY":
                return value.strip().strip("\"'")
    return ""


def curl_json(url: str) -> dict:
    """GET JSON with an on-disk cache and backoff.

    Only successful responses are cached. A failure raises instead of returning
    something that looks like an empty result: that is what used to turn rate
    limiting into false "no match" rows.
    """
    saved = saved_answers().get(url)
    if saved is not None:
        return saved
    # The key goes through stdin so it stays out of the process list and cache.
    config = 'header = "Accept: application/json"\n'
    if url.startswith(API) and load_api_key():
        config += f'header = "Authorization: Bearer {load_api_key()}"\n'
    delay = 1.0
    for _ in range(6):
        gap = _MIN_INTERVAL - (time.time() - _last_call[0])
        if gap > 0:
            time.sleep(gap)
        out = subprocess.run(["curl", "-s", "--max-time", "30", "--config", "-", url],
                             input=config, capture_output=True, text=True).stdout
        _last_call[0] = time.time()
        try:
            data = json.loads(out)
        except json.JSONDecodeError:
            data = None
        if isinstance(data, dict) and data and not data.get("error"):
            saved_answers()[url] = data
            return data
        if isinstance(data, dict):
            detail = f"{data.get('reason', '')} {data.get('error')} {data.get('message', '')}"
            if "daily_budget" in detail or "nsufficient" in detail:
                raise DailyLimitReached(detail.strip())
            if "nvalid" in detail:  # a malformed query will not improve on retry
                raise LookupFailed(detail.strip())
        time.sleep(delay)
        delay = min(delay * 2, 30)
    raise LookupFailed(f"no usable response from {url.split('?')[0]}")


def openalex(entity: str, **params) -> list[dict]:
    return curl_json(f"{API}/{entity}?{urlencode(params)}").get("results", [])


def reconstruct_abstract(inv: dict | None) -> str:
    if not inv:
        return ""
    pos = {}
    for word, places in inv.items():
        for p in places:
            pos[p] = word
    return " ".join(pos[i] for i in sorted(pos))


def _short_id(url: str) -> str:
    return url.rsplit("/", 1)[-1]


def topic_field(topic: dict | None) -> str:
    topic = topic or {}
    if (topic.get("subfield") or {}).get("display_name") == EDUCATION:
        return EDUCATION
    return (topic.get("field") or {}).get("display_name", "")


# Found by reading the matched papers: OpenAlex authors who are someone else, or who
# are mixed with someone else, with the same name as the professor with this email.
WRONG_PERSON = {
    ("hunkim@uci.edu", "Hun Kim"),  # Urban Planning; lymphoma papers from 1973 to 1983
    ("dennik2@uci.edu", "Dennis S. Kim"),  # Music; the papers are on surgery
    ("rbsnyder@uci.edu", "Richard Carlton Snyder"),  # Classics; political science, 1966
    ("john.crawford@uci.edu", "John Crawford"),  # Dance; mostly cancer genetics
}


def expected_fields(prof: dict) -> tuple[set, set] | None:
    """(core, related) fields for this professor, or None if we cannot say."""
    fields = DEPT_FIELDS.get(prof.get("department", ""))
    if fields and re.search(r"teaching|lecturer|instructor", prof.get("title", ""), re.I):
        return fields[0] | {EDUCATION}, fields[1] - {EDUCATION}
    return fields


def field_fits(fields: Counter, expected: tuple[set, set] | None,
               need_core: bool = True) -> bool:
    """Are most papers in the department's fields, with some in its core ones?"""
    if not expected:
        return True
    core, related = expected
    total = sum(n for f, n in fields.items() if f)
    in_core = sum(fields[f] for f in core)
    in_any = in_core + sum(fields[f] for f in related)
    return total > 0 and in_any / total >= MIN_FIELD_SHARE and (in_core > 0 or not need_core)


def at_uci(authorship: dict) -> bool:
    return any(_short_id(i.get("id") or "") == UCI
               for i in authorship.get("institutions") or [])


def coauthors(work: dict, author_id: str) -> set[str]:
    """Other authors, or nothing for huge collaborations, where sharing a
    coauthor says little."""
    authorships = work.get("authorships") or []
    if len(authorships) > MAX_AUTHORS:
        return set()
    return {(a.get("author") or {}).get("id") for a in authorships} - {author_id, None}


def uci_candidates(person) -> dict[str, dict]:
    """Authors with a compatible byline that is itself affiliated with UCI."""
    found: dict[str, dict] = {}
    works = openalex(
        "works", per_page=100, sort="cited_by_count:desc", select=WORK_FIELDS,
        filter=f"authorships.institutions.id:{UCI},"
               f"raw_author_name.search:{search_phrase(person)}")
    for w in works:
        for a in w.get("authorships") or []:
            author = a.get("author") or {}
            byline = a.get("raw_author_name") or author.get("display_name") or ""
            strength = match_byline(byline, person)
            if not author.get("id") or strength == NO_MATCH or not at_uci(a):
                continue
            c = found.setdefault(author["id"], {
                "id": author["id"], "name": author.get("display_name"),
                "orcid": author.get("orcid"), "works": 0, "fields": Counter(),
                "full_name": False, "middles": Counter(), "evidence": "UCI byline",
                "coauthors": set(), "verified_orcids": set()})
            c["works"] += 1
            c["fields"][topic_field(w.get("primary_topic"))] += 1
            c["full_name"] |= strength == FULL_MATCH
            c["middles"][middle_initial(byline, person)] += 1
            c["coauthors"] |= coauthors(w, author["id"])
            if a.get("raw_orcid"):
                c["verified_orcids"].add(_short_id(a["raw_orcid"]))
    for c in found.values():
        # A profile can hold full names that this page of results does not show.
        c["full_name"] |= match_byline(c["name"] or "", person) == FULL_MATCH
    return found


def orcid_lists_uci(orcid: str) -> bool:
    data = curl_json(f"https://pub.orcid.org/v3.0/{_short_id(orcid)}/employments")
    for group in data.get("affiliation-group") or []:
        for s in group.get("summaries") or []:
            org = (s.get("employment-summary") or {}).get("organization") or {}
            name = (org.get("name") or "").lower()
            if ("irvine" in name and "california" in name) or name == "uc irvine":
                return True
    return False


def orcid_candidates(person, expected) -> dict[str, dict]:
    """People who have not published from UCI yet but list it on their ORCID."""
    found = {}
    # Plain words: quoted "..."~2 phrases return nothing on the authors endpoint.
    name = " ".join(person.given[:1] + person.surname)
    for a in openalex("authors", per_page=50, search=name,
                      select="id,display_name,orcid,works_count,topics"):
        if match_byline(a.get("display_name") or "", person) != FULL_MATCH:
            continue
        fields = Counter()
        for t in a.get("topics") or []:
            fields[topic_field(t)] += t.get("count") or 1
        listed = bool(a.get("orcid")) and field_fits(fields, expected) and orcid_lists_uci(a["orcid"])
        found[a["id"]] = {
            "id": a["id"], "name": a["display_name"], "orcid": a.get("orcid"),
            "works": a.get("works_count") or 0, "fields": fields, "full_name": True,
            "middles": Counter([middle_initial(a["display_name"], person)]),
            "evidence": "ORCID employment" if listed else "", "coauthors": set(),
            "verified_orcids": {_short_id(a["orcid"])} if listed else set()}
    return found


def distinct_people(a: dict, b: dict) -> bool:
    """Two profiles that cannot just be one person split in two by OpenAlex."""
    if a["orcid"] and b["orcid"] and a["orcid"] != b["orcid"]:
        return True
    ma = {m for m in a["middles"] if m}
    mb = {m for m in b["middles"] if m}
    return bool(ma and mb and not ma & mb)


def choose(candidates: dict[str, dict], expected) -> tuple[dict | None, str]:
    """The one acceptable candidate, or None with the reason."""
    if not candidates:
        return None, "no author with this name"
    confirmed = [c for c in candidates.values() if c["evidence"]]
    if not confirmed:
        return None, "name found, but no link to UCI"
    named = [c for c in confirmed if c["full_name"]]
    if not named:
        return None, "only initials found, so the person is uncertain"
    fitting = [c for c in named if field_fits(c["fields"], expected)]
    if not fitting and len(named) == 1 and named[0]["works"] >= MIN_WORKS_IF_NEIGHBOURING:
        # E.g. a physicist whose papers OpenAlex files under Engineering.
        fitting = [c for c in named if field_fits(c["fields"], expected, need_core=False)]
    if not fitting:
        return None, "same name at UCI, but in another field"
    best = max(fitting, key=lambda c: c["works"])
    for c in fitting:
        if c is not best and distinct_people(best, c) and c["works"] >= 0.2 * best["works"]:
            return None, AMBIGUOUS
    return best, best["evidence"]


def usable_paper(work: dict, author_id: str, person, expected) -> dict | None:
    """The professor's authorship on this paper, if the paper can carry an email."""
    if work.get("is_retracted") or not work.get("title") or work.get("type") in NOT_PAPERS:
        return None
    if expected and topic_field(work.get("primary_topic")) not in expected[0] | expected[1]:
        return None
    abstract = reconstruct_abstract(work.get("abstract_inverted_index"))
    if len(abstract.split()) < MIN_ABSTRACT_WORDS:
        return None
    for a in work.get("authorships") or []:
        # Re-check the byline: OpenAlex profiles can contain a namesake's papers.
        if (a.get("author") or {}).get("id") == author_id:
            return a if match_byline(a.get("raw_author_name") or "", person) else None
    return None


def led(work: dict, authorship: dict) -> bool:
    return (len(work["authorships"]) <= 3 or bool(authorship.get("is_corresponding"))
            or authorship.get("author_position") in ("first", "last"))


def tied_to_uci_person(papers: list[tuple[dict, dict]], author: dict) -> list[tuple[dict, dict]]:
    """Drop papers that may belong to a namesake merged into the same profile."""
    sure = [wa for wa in papers if at_uci(wa[1])
            or _short_id(wa[1].get("raw_orcid") or "") in author["verified_orcids"]]
    known = author["coauthors"].union(*(coauthors(w, author["id"]) for w, _ in sure))
    return [wa for wa in papers if wa in sure or coauthors(wa[0], author["id"]) & known]


def paper_record(work: dict, authorship: dict) -> dict:
    return {
        "title": work["title"],
        "year": work.get("publication_year"),
        "doi": work.get("doi"),
        "cited_by": work.get("cited_by_count"),
        "topics": [t.get("display_name") for t in (work.get("topics") or [])[:3]],
        "abstract": reconstruct_abstract(work["abstract_inverted_index"]),
        "byline": authorship.get("raw_author_name"),
        "uci_byline": at_uci(authorship),
        "author_count": len(work["authorships"]),
        "led_by_professor": led(work, authorship),
    }


def pick_papers(author: dict, person, expected) -> tuple[list[dict], list[str]]:
    """(usable papers, their topics), best and most frequent first.

    OpenAlex is asked for the 100 most cited, so that is the most returned. Papers led by the professor come first, then the most cited. Recent papers
    are preferred: older ones are used only if there is no recent one."""
    author_id = author["id"]
    base = f"author.id:{_short_id(author_id)},has_abstract:true"
    small = f"authors_count:<{MAX_AUTHORS + 1}"
    recent = f"publication_year:>{RECENT_SINCE - 1}"
    for extra in (f",{small},{recent}", f",{small}", ""):
        works = openalex("works", per_page=100, sort="cited_by_count:desc",
                         select=WORK_FIELDS + ",abstract_inverted_index",
                         filter=base + extra)
        usable = tied_to_uci_person(
            [(w, a) for w in works if (a := usable_paper(w, author_id, person, expected))],
            author)
        if usable:
            usable.sort(key=lambda wa: (led(*wa), wa[0].get("cited_by_count") or 0),
                        reverse=True)
            # A preprint and its published version share a title: keep the first.
            unique = {w["title"].lower(): (w, a) for w, a in reversed(usable)}
            best = [wa for wa in usable if unique[wa[0]["title"].lower()] == wa]
            topics = Counter(t["display_name"] for w, _ in best
                             for t in w.get("topics") or [] if t.get("display_name"))
            return ([paper_record(*wa) for wa in best],
                    [t for t, _ in topics.most_common()])
    return [], []


def resolve(prof: dict) -> dict:
    """Resolve one professor to an OpenAlex author + notable paper."""
    expected = expected_fields(prof)
    person = parse_person(prof["name"], prof.get("email", ""))
    result = {
        **prof,
        "openalex_id": None, "openalex_name": None, "orcid": None,
        "matched_works": 0, "uci_affiliated": False,
        "notable": None, "papers": [], "research_topics": [],
        "confidence": "none", "match_reason": "",
    }

    candidates = uci_candidates(person)
    best, reason = choose(candidates, expected)
    if not best and reason != AMBIGUOUS:
        others = orcid_candidates(person, expected)
        best, other_reason = choose(others, expected)
        if best or not candidates:
            reason = other_reason
        candidates = {**others, **candidates}

    if best and (prof.get("email"), best["name"]) in WRONG_PERSON:
        best, reason = None, "checked by hand: someone else with this name"
    result["match_reason"] = reason
    if not best:
        result["confidence"] = "low" if candidates else "none"
        return result
    if best["orcid"] and orcid_lists_uci(best["orcid"]):
        best["verified_orcids"].add(_short_id(best["orcid"]))
    papers, topics = pick_papers(best, person, expected)
    result.update(openalex_id=best["id"], openalex_name=best["name"],
                  orcid=best["orcid"], matched_works=best["works"],
                  uci_affiliated=True,
                  notable=papers[0] if papers else None,
                  papers=papers, research_topics=topics)
    result["confidence"] = "high" if result["notable"] else "medium"
    return result


def reject_shared_authors(rows: list[dict]) -> None:
    """Two professors cannot be the same author. Keep the one whose name is
    exactly the author's, if there is just one; otherwise trust neither."""
    by_author: dict[str, list[dict]] = {}
    for r in rows:
        if r.get("openalex_id"):
            by_author.setdefault(r["openalex_id"], []).append(r)
    for shared in by_author.values():
        if len(shared) < 2:
            continue
        exact = [r for r in shared if parse_person(r["name"]) == parse_person(r["openalex_name"])]
        for r in shared:
            if exact != [r]:
                r.update(openalex_id=None, openalex_name=None, orcid=None,
                         matched_works=0, uci_affiliated=False, notable=None,
                         papers=[], research_topics=[],
                         confidence="low",
                         match_reason="author also matches another professor")


def write_outputs(rows: list[dict]) -> None:
    (DATA / "professors_enriched.json").write_text(json.dumps(rows, indent=2))
    cols = ["name", "department", "email", "openalex_id", "openalex_name", "orcid",
            "uci_affiliated", "matched_works", "confidence", "match_reason",
            "notable_title", "notable_year"]
    with (DATA / "professors_enriched.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            n = r.get("notable") or {}
            w.writerow({**r, "notable_title": n.get("title", ""),
                        "notable_year": n.get("year", "")})


def main() -> int:
    rows = list(csv.DictReader((DATA / "professors.csv").open()))
    rows = rows[:int(sys.argv[1])] if len(sys.argv) > 1 else rows
    if not load_api_key():
        print("No OPENALEX_API_KEY found. OpenAlex allows about 100 searches a day "
              "without one, so this run will probably stop early.", file=sys.stderr)

    out: list[dict] = []
    stopped = ""
    for i, prof in enumerate(rows, 1):
        try:
            if stopped:
                raise DailyLimitReached(stopped)
            out.append(resolve(prof))
        except LookupFailed as exc:
            if isinstance(exc, DailyLimitReached):
                stopped = str(exc)
            else:
                print(f"  [{prof['name']}] lookup failed: {exc}", file=sys.stderr)
            out.append({**prof, "confidence": "unchecked", "match_reason": str(exc)})
        if i % 20 == 0 and not stopped:
            print(f"  ...{i}/{len(rows)}", file=sys.stderr)
    reject_shared_authors(out)
    write_outputs(out)

    counts = Counter(r["confidence"] for r in out)
    print(f"\n{counts['high']}/{len(out)} professors have a confirmed paper. "
          f"Confidence: {dict(counts)}", file=sys.stderr)
    if stopped:
        print("Stopped early: OpenAlex's daily limit ran out. Rerun once it "
              "resets, within a day, and finished lookups will be reused.", file=sys.stderr)
    return 1 if counts["unchecked"] else 0


if __name__ == "__main__":
    sys.exit(main())
