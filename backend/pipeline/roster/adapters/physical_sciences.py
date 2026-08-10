"""UCI School of Physical Sciences — Math, Physics & Astronomy, Chemistry, ESS.

Source: WordPress REST API, `fprofile` custom post type. This portal is the
easy case and the reference implementation: the official email is present in
`acf.fprofile_cinfo` even though the rendered profile page hides it.

Two non-obvious things this adapter has to handle, both found by dumping a
record and reading it rather than by guessing:

1. The readable title lives at
   `acf["collection-fprofile_titles"].value_formatted[].fprofile_titles`,
   not at the field's top level (which holds an unsupported-type placeholder).
2. Senior faculty often leave the department dropdown empty but write it into
   their title ("Distinguished Professor of Chemistry"), so department is
   recovered from the title as a fallback.
"""

from __future__ import annotations

from typing import Iterable

from ..fetch import paginate_wp
from ..models import Professor, find_uci_email, strip_tags

SCHOOL = "Physical Sciences"
ENDPOINT = "https://ps.uci.edu/wp-json/wp/v2/fprofile"
SOURCE = "ps.uci.edu/wp-json/fprofile"

# Longest / most specific names first so "Earth System Science" is matched
# before a bare "Science" substring ever could be.
DEPARTMENTS = [
    "Physics & Astronomy",
    "Earth System Science",
    "Mathematics",
    "Chemistry",
]


def _acf_text(acf: dict, key: str) -> str:
    """ACF fields here come as objects carrying a `simple_value_formatted`
    HTML string. Return the human-readable text with tags stripped."""
    value = acf.get(key)
    if isinstance(value, dict):
        return strip_tags(value.get("simple_value_formatted", ""))
    if isinstance(value, str):
        return strip_tags(value)
    return ""


def _title(acf: dict) -> str:
    collection = acf.get("collection-fprofile_titles")
    if not isinstance(collection, dict):
        return ""
    parts = []
    for item in collection.get("value_formatted") or []:
        inner = item.get("fprofile_titles") if isinstance(item, dict) else None
        if isinstance(inner, dict):
            parts.append(strip_tags(inner.get("simple_value_formatted", "")))
    return "; ".join(p for p in parts if p)


def _department(acf: dict, title: str) -> str:
    explicit = acf.get("fprofile_department")
    if isinstance(explicit, dict) and explicit.get("value"):
        return explicit["value"][0]
    for dept in DEPARTMENTS:
        if dept.lower() in title.lower():
            return dept
    return ""


def _email(acf: dict) -> str:
    """Read the contact-info field's plain-text `value` specifically.

    Do not regex over a dump of the whole record: an escaped newline sits
    immediately before the address and would glue a stray "n" onto the local
    part (r.vershynin@uci.edu -> nr.vershynin@uci.edu).
    """
    cinfo = acf.get("fprofile_cinfo") or {}
    text = cinfo.get("value") if isinstance(cinfo, dict) else str(cinfo)
    return find_uci_email(text)


def collect(use_cache: bool = True) -> Iterable[Professor]:
    for record in paginate_wp(ENDPOINT, use_cache=use_cache):
        acf = record.get("acf") or {}

        # The portal also lists staff, postdocs and grad students. `fprofile_types`
        # tags each one; scoping to Faculty both targets research faculty and
        # clears most of the blank-department noise, since staff rows rarely
        # fill that field in.
        types_text = (
            _acf_text(acf, "fprofile_types") + " " + _acf_text(acf, "fprofile_type")
        ).lower()
        if "faculty" not in types_text:
            continue

        name = strip_tags((record.get("title") or {}).get("rendered", ""))
        title = _title(acf)

        yield Professor(
            name=name,
            email=_email(acf),
            department=_department(acf, title),
            school=SCHOOL,
            title=title,
            profile_url=record.get("link", ""),
            source=SOURCE,
        )
