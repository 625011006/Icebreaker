"""Every UCI school that has no adapter of its own.

Who someone is, their title and their departments come from one official page,
the UCI General Catalogue's faculty list. It has no emails, so those are looked
up by name, in this order:

  1. The faculty directory of the person's own school (DIRECTORIES below), or of
     a school where they hold a joint appointment. One page per school, or one
     per department for Humanities.
  2. UCI's Faculty Profile System (faculty.uci.edu), one search per person. It
     exists so that students and others can find and contact faculty.

What each site allows, checked on 2026-12-22 (see data/portal_catalogue.md):

- ics.uci.edu tells Claude's crawler to stay out and closes /people to every
  bot, so nothing here reads it. Those faculty come from the Catalogue, and
  their emails from the Profile System.
- directory.uci.edu (the campus directory) closes everything to bots. Not used.
- education.uci.edu closes its faculty pages. Not used; Profile System instead.
- Only name searches are used on the Profile System. Its department searches
  took over 50 seconds, which is unfair to the site.

An email is used only if exactly one person listed there fits the name, because
a wrong address is worse than a missing one.
"""

from __future__ import annotations

import html
import re
import sys
from dataclasses import dataclass
from functools import lru_cache
from typing import Callable, Iterable
from urllib.parse import quote_plus

from ....enrich.names import FULL_MATCH, match_byline, parse_person, tokens
from ..fetch import FetchError, PortalRefused, fetch_text
from ..models import Professor, find_uci_email, strip_tags

CATALOGUE = "https://catalogue.uci.edu/faculty/"
PROFILES = "https://faculty.uci.edu"
SOURCE = "catalogue.uci.edu/faculty"
MAX_FAILED_LOOKUPS = 5  # in a row, before giving up on a school

ICS = "Information & Computer Sciences"
ENGINEERING = "Engineering"
SOCIAL_SCIENCES = "Social Sciences"
BUSINESS = "Business"
SOCIAL_ECOLOGY = "Social Ecology"
EDUCATION = "Education"
HUMANITIES = "Humanities"
ARTS = "Arts"
LAW = "Law"
PUBLIC_HEALTH = "Public Health"
PHARMACY = "Pharmacy & Pharmaceutical Sciences"
NURSING = "Nursing"
MEDICINE = "Medicine"

# Schools with their own adapter. Their people are left to it.
COVERED = {"Mathematics", "Physics and Astronomy", "Chemistry", "Earth System Science",
           "Developmental and Cell Biology", "Ecology and Evolutionary Biology",
           "Molecular Biology and Biochemistry", "Neurobiology and Behavior",
           "Systems Biology", "Biological Sciences", "Physical Sciences"}

SCHOOL_DEPARTMENTS = {
    ICS: ["Computer Science", "Informatics", "Statistics"],
    ENGINEERING: [
        "Biomedical Engineering", "Chemical and Biomolecular Engineering",
        "Civil and Environmental Engineering", "Electrical Engineering and Computer Science",
        "Materials Science and Engineering", "Mechanical and Aerospace Engineering"],
    SOCIAL_SCIENCES: [
        "Anthropology", "Chicano/Latino Studies", "Cognitive Sciences", "Economics",
        "Global and International Studies", "Language Science",
        "Logic and Philosophy of Science", "Political Science", "Social Sciences",
        "Sociology"],
    BUSINESS: ["Business"],
    SOCIAL_ECOLOGY: ["Criminology, Law and Society", "Psychology", "Social Ecology",
                     "Urban Planning and Public Policy"],
    EDUCATION: ["Education"],
    HUMANITIES: [
        "African American Studies", "Art History", "Asian American Studies", "Classics",
        "Comparative Literature", "East Asian Studies", "English",
        "European Languages and Studies", "Film and Media Studies",
        "Gender and Sexuality Studies", "History", "Humanities", "Philosophy",
        "Religious Studies", "Spanish and Portuguese"],
    ARTS: ["Art", "Dance", "Drama", "Music"],
    LAW: ["Law"],
    PUBLIC_HEALTH: [
        "Environmental and Occupational Health", "Epidemiology and Biostatistics",
        "Health, Society, and Behavior", "Population Health and Disease Prevention",
        "Public Health"],
    PHARMACY: ["Clinical Pharmacy Practice", "Pharmaceutical Sciences"],
    NURSING: ["Nursing"],
    MEDICINE: [
        "Anatomy and Neurobiology", "Anesthesiology and Perioperative Care",
        "Biological Chemistry", "Dermatology", "Emergency Medicine", "Family Medicine",
        "Medicine", "Microbiology and Molecular Genetics", "Neurological Surgery",
        "Neurology", "Obstetrics and Gynecology", "Ophthalmology", "Orthopaedic Surgery",
        "Otolaryngology", "Pathology and Laboratory Medicine", "Pediatrics",
        "Physical Medicine and Rehabilitation", "Physiology and Biophysics",
        "Plastic Surgery", "Psychiatry and Human Behavior", "Radiation Oncology",
        "Radiological Sciences", "Surgery", "Urology"],
}
SCHOOL_OF = {dept: school for school, depts in SCHOOL_DEPARTMENTS.items() for dept in depts}

# The Catalogue's other names for the same unit, mostly language programmes.
SAME_DEPARTMENT = {
    "School of Law": "Law",
    "Paul Merage School of Business": "Business",
    "Environmental Health Sciences": "Environmental and Occupational Health",
    "Epidemiology": "Epidemiology and Biostatistics",
    **dict.fromkeys(["Chinese", "Japanese", "Korean", "Korean Culture", "Vietnamese"],
                    "East Asian Studies"),
    **dict.fromkeys(["French", "German", "Italian", "Russian"],
                    "European Languages and Studies"),
}

# Posts that do not come with a research group a student could join: teaching
# only, seeing patients only, or based elsewhere. Matched against the whole title,
# which in the Catalogue names one post.
NOT_RESEARCH_RE = re.compile(
    r"lecturer|instructor|adjunct|visiting|project scientist"
    r"|clinical (?:assistant |associate )?professor", re.IGNORECASE)
RETIRED_RE = re.compile(r"emerit", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Where each school lists its emails
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Directory:
    """How to read one school's directory page: text that starts each person's
    entry, and a pattern whose first group is their name."""
    urls: tuple[str, ...]
    entry: str
    name: str
    last_name_first: bool = False  # "Squire, Kurt"; otherwise a comma starts "PhD"


def _humanities(*slugs: str) -> tuple[str, ...]:
    return tuple(f"https://www.humanities.uci.edu/{s}/core-faculty" for s in slugs)


# The plugin that Pharmacy and Public Health share.
_CARD = {"entry": 'class="cp-dir-content-entry ',
         "name": r'cp-dir-field-post_title[^>]*>([^<]+)<'}

DIRECTORIES: dict[str, Directory] = {
    ENGINEERING: Directory(
        ("https://engineering.uci.edu/directory/index.php",),
        "<tr>", r'headers="name">(?:<a[^>]*>)?([^<]+)<', last_name_first=True),
    SOCIAL_SCIENCES: Directory(
        ("https://www.socsci.uci.edu/faculty-directory.php",),
        "<tr>", r"<td>([^<]+)</td>", last_name_first=True),
    BUSINESS: Directory(
        ("https://merage.uci.edu/research-faculty/faculty-directory/index.html",),
        "<tr", r"<strong><a[^>]*>([^<]+)</a>"),
    SOCIAL_ECOLOGY: Directory(
        ("https://socialecology.uci.edu/faculty",),
        'class="views-view-responsive-grid__item"',
        r'fs-4 fw-bold[^>]*>\s*(?:<a[^>]*>)?([^<]+)<'),
    HUMANITIES: Directory(
        # The other departments' pages are typed by hand, each in its own layout.
        _humanities("arthistory", "classics", "filmandmediastudies",
                    "genderandsexualitystudies", "history", "philosophy"),
        'class="faculty-listing-title"', r'class="field__item">([^<]+)<'),
    ARTS: Directory(
        ("https://www.arts.uci.edu/people",),
        "<tr", r'<a href="/faculty/[^>]*>([^<]+)</a>'),
    LAW: Directory(
        ("https://www.law.uci.edu/faculty/",), "<li>", r"<h3>\s*<a[^>]*>([^<]+)</a>"),
    PUBLIC_HEALTH: Directory(("https://publichealth.uci.edu/about/our-faculty/",), **_CARD),
    PHARMACY: Directory(("https://pharmsci.uci.edu/about/our-faculty/",), **_CARD),
}


@dataclass(frozen=True)
class Listing:
    """One person as an email source shows them."""
    name: str
    email: str
    status: str = ""  # "retired", "left" or ""
    url: str = ""


def _parse_directory(page: str, directory: Directory, url: str) -> list[Listing]:
    found = []
    for entry in page.split(directory.entry)[1:]:
        entry = re.split(r"</tr>|</li>", entry)[0]  # not the rest of the page
        match = re.search(directory.name, entry)
        # Some addresses are written with HTML entities.
        email = find_uci_email(html.unescape(entry))
        if not match or not email:
            continue
        name = _clean(match.group(1))
        if not directory.last_name_first:
            name = name.split(",")[0]
        found.append(Listing(name, email, "retired" if RETIRED_RE.search(entry) else "", url))
    return found


@lru_cache(maxsize=None)
def _directory(school: str, use_cache: bool) -> tuple[Listing, ...]:
    """Everyone with an email in a school's directory. A page that cannot be read
    is reported and skipped: the Profile System still has many of those people."""
    directory = DIRECTORIES.get(school)
    listings: list[Listing] = []
    for url in directory.urls if directory else ():
        try:
            found = _parse_directory(fetch_text(url, use_cache=use_cache), directory, url)
        except FetchError as exc:
            print(f"warning: {school} directory: {exc}", file=sys.stderr)
            continue
        if not found:
            print(f"warning: no emails read from {url}; its format may have changed.",
                  file=sys.stderr)
        listings += found
    return tuple(listings)


PROFILE_RE = re.compile(
    r'<a href="(profile/\?facultyId=\d+)"[^>]*>([^<]+)</a>(.*?)mailto:([^"\'>]+)', re.DOTALL)


def _parse_profiles(page: str) -> list[Listing]:
    found = []
    for entry in page.split('id="result_top"')[1:]:
        # Without this, someone who lists no email would get the site's own
        # support address, from the foot of the page.
        match = PROFILE_RE.search(entry.split('id="result_bottom"')[0])
        if not match:
            continue
        path, name, post, email = match.groups()
        post = strip_tags(html.unescape(post))
        status = ("retired" if RETIRED_RE.search(post)
                  else "left" if "former faculty" in post.lower() else "")
        found.append(Listing(_clean(name), find_uci_email(email), status,
                             f"{PROFILES}/{path}"))
    return found


def _profiles(name: str, use_cache: bool) -> list[Listing]:
    """Search the Profile System. It looks for the exact text typed anywhere in a
    name, so a surname finds more than a full name with a middle initial would."""
    parts = name.split()
    surname = parts[-1].split("-")[-1]
    both = f"{parts[0]} {parts[-1]}"
    if len(surname) <= 3:  # the site times out on "Yu" or "Lee" alone
        return _parse_profiles(_search(both, use_cache))
    page = _search(surname, use_cache)
    if "50 or more results" in page:  # it shows only 50; a common surname needs more
        page = _search(both, use_cache)
    return _parse_profiles(page)


def _search(text: str, use_cache: bool) -> str:
    return fetch_text(f"{PROFILES}/search?search_type=nameorucinetid"
                      f"&search_term={quote_plus(text)}", use_cache=use_cache)


# ---------------------------------------------------------------------------
# The Catalogue
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Entry:
    names: tuple[str, ...]  # the roster name first, then other forms of it
    title: str
    departments: tuple[str, ...]


def _clean(text: str) -> str:
    text = strip_tags(html.unescape(text)).replace("\u2019", "'")
    return re.sub(r"[\u200b-\u200d\ufeff]", "", text).strip()


def _names(raw: str) -> tuple[str, ...]:
    """"Shiou-Chuan (Sheryl) Tsai" -> also "Sheryl Tsai". "(he/him)", ", Jr."
    and "III" are dropped, or they would become part of the last name."""
    raw = re.sub(r"\s+(?:I{2,3}|IV)$", "", _clean(raw).split(",")[0])
    nickname = re.search(r"\(([^()/]+)\)", raw)
    name = re.sub(r"\s+", " ", re.sub(r"\([^()]*\)", " ", raw)).strip()
    if nickname and name:
        return name, f"{nickname.group(1).strip()} {name.split()[-1]}"
    return (name,)


def _field(block: str, name: str) -> str:
    parts = re.findall(rf'<span class="{name}">(.*?)</span>', block, re.DOTALL)
    return re.sub(r"\s+", " ", " ".join(_clean(p) for p in parts)).strip()


def _parse_catalogue(page: str) -> list[Entry]:
    entries = []
    for block in page.split('<div class="faculty">')[1:]:
        block = block.split("</div>")[0]
        names = _names(_field(block, "name"))
        listed = re.sub(r"^of\s+", "", _field(block, "department"))
        departments = [SAME_DEPARTMENT.get(d.strip(), d.strip())
                       for d in listed.split(";") if d.strip()]
        # dict.fromkeys drops a repeat that merging names caused, keeping order.
        entries.append(Entry(names, _field(block, "title"), tuple(dict.fromkeys(departments))))
    return entries


@lru_cache(maxsize=None)
def _catalogue(use_cache: bool) -> tuple[Entry, ...]:
    entries = _parse_catalogue(fetch_text(CATALOGUE, use_cache=use_cache, timeout=90))
    if not entries:
        raise FetchError(f"{CATALOGUE} listed nobody; its format has probably changed.")
    unknown = {e.departments[0] for e in entries if e.departments
               and not NOT_RESEARCH_RE.search(e.title) and not RETIRED_RE.search(e.title)
               } - COVERED - set(SCHOOL_OF)
    if unknown:
        print("warning: the Catalogue has departments that no school here includes: "
              + "; ".join(sorted(unknown)), file=sys.stderr)
    return tuple(entries)


def _same_person(names: tuple[str, ...], other: str) -> bool:
    if len(tokens(other)) < 2:
        return False
    return any(match_byline(other, parse_person(n)) == FULL_MATCH
               or match_byline(n, parse_person(other)) == FULL_MATCH for n in names)


def _pick(listings: Iterable[Listing], names: tuple[str, ...]) -> Listing | None:
    """The one listing with this name, or None if there is none or a choice."""
    by_email: dict[str, Listing] = {}
    for listing in listings:
        if listing.email and _same_person(names, listing.name):
            kept = by_email.setdefault(listing.email.lower(), listing)
            if listing.status and not kept.status:
                by_email[listing.email.lower()] = listing
    return next(iter(by_email.values())) if len(by_email) == 1 else None


def _find_listing(entry: Entry, use_cache: bool) -> Listing | None:
    schools = dict.fromkeys(SCHOOL_OF[d] for d in entry.departments if d in SCHOOL_OF)
    for school in schools:
        found = _pick(_directory(school, use_cache), entry.names)
        if found:
            return found
    for name in entry.names:
        found = _pick(_profiles(name, use_cache), entry.names)
        if found:
            return found
    return None


def _collect(school: str, use_cache: bool = True) -> Iterable[Professor]:
    failed = 0
    for entry in _catalogue(use_cache):
        if not entry.departments or SCHOOL_OF.get(entry.departments[0]) != school:
            continue
        if NOT_RESEARCH_RE.search(entry.title) or RETIRED_RE.search(entry.title):
            continue
        try:
            listing = _find_listing(entry, use_cache)
            failed = 0
        except PortalRefused:
            raise  # asked to stop, so stop
        except FetchError as exc:
            failed += 1
            print(f"warning: {entry.names[0]}: {exc}", file=sys.stderr)
            if failed >= MAX_FAILED_LOOKUPS:
                raise
            listing = None
        if listing and listing.status == "left":
            continue
        title = entry.title
        if listing and listing.status == "retired":
            # The Catalogue is yearly, so someone may have retired since. The title
            # is what the builder reads to leave them out.
            title = f"{title}; Professor Emeritus"
        yield Professor(
            name=entry.names[0],
            email=listing.email if listing else "",
            department=entry.departments[0],
            school=school,
            title=title,
            profile_url=listing.url if listing else CATALOGUE,
            source=SOURCE,
            extra={"departments": list(entry.departments)},
        )


def collector(school: str) -> Callable[..., Iterable[Professor]]:
    """A `collect` function for one school, for the adapter registry."""
    def collect(use_cache: bool = True) -> Iterable[Professor]:
        return _collect(school, use_cache)
    return collect
