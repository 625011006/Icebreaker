"""Offline tests for the roster stage — no network required.

These use a fixture that mirrors the real ps.uci.edu payload shape, including
the two traps that actually bit us: the newline glued in front of the email,
and the title buried under `collection-fprofile_titles`. Run with:

    python -m backend.pipeline.roster.tests.test_roster
"""

from __future__ import annotations

import sys

from ..adapters import physical_sciences as ps
from ..build import dedupe
from ..models import CSV_COLUMNS, Professor, find_uci_email, strip_tags

FAILURES: list[str] = []


def check(label: str, got, want) -> None:
    if got == want:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}\n          got:  {got!r}\n          want: {want!r}")
        FAILURES.append(label)


# A record shaped like what ps.uci.edu/wp-json/wp/v2/fprofile actually returns.
FIXTURE = {
    "title": {"rendered": "Roman Vershynin"},
    "link": "https://ps.uci.edu/fprofile/roman-vershynin/",
    "acf": {
        # The newline before the address is the bug source: regexing over a
        # dump of this whole record yields "nr.vershynin@uci.edu".
        "fprofile_cinfo": {"value": "Rowland Hall 540E\nr.vershynin@uci.edu"},
        "fprofile_types": {"simple_value_formatted": "<p>Faculty</p>"},
        "fprofile_department": {"value": ["Mathematics"]},
        "collection-fprofile_titles": {
            "value_formatted": [
                {"fprofile_titles": {"simple_value_formatted": "<p>Professor of Mathematics</p>"}}
            ]
        },
    },
}

# Senior faculty who left the department dropdown empty.
FIXTURE_NO_DEPT = {
    "title": {"rendered": "Seth M Cohen"},
    "link": "https://ps.uci.edu/fprofile/seth-m-cohen/",
    "acf": {
        "fprofile_cinfo": {"value": "sethmc1@uci.edu"},
        "fprofile_types": {"simple_value_formatted": "Faculty"},
        "fprofile_department": {"value": []},
        "collection-fprofile_titles": {
            "value_formatted": [
                {"fprofile_titles": {"simple_value_formatted":
                                     "Dean of the School of Physical Sciences; "
                                     "Distinguished Professor of Chemistry"}}
            ]
        },
    },
}


def test_email_not_corrupted_by_newline() -> None:
    print("\nemail extraction")
    check("newline before address does not glue an 'n' on",
          ps._email(FIXTURE["acf"]), "r.vershynin@uci.edu")
    check("plain value", ps._email(FIXTURE_NO_DEPT["acf"]), "sethmc1@uci.edu")
    check("missing field yields empty string", ps._email({}), "")
    check("non-UCI address ignored",
          find_uci_email("someone@gmail.com"), "")
    check("subdomain address accepted",
          find_uci_email("x@ics.uci.edu"), "x@ics.uci.edu")


def test_title_and_department() -> None:
    print("\ntitle + department")
    check("title pulled from nested collection",
          ps._title(FIXTURE["acf"]), "Professor of Mathematics")
    check("explicit department preferred",
          ps._department(FIXTURE["acf"], ps._title(FIXTURE["acf"])), "Mathematics")
    title = ps._title(FIXTURE_NO_DEPT["acf"])
    check("department recovered from title when dropdown empty",
          ps._department(FIXTURE_NO_DEPT["acf"], title), "Chemistry")
    check("html stripped from title",
          strip_tags("<p>Professor of <em>Physics</em></p>"), "Professor of Physics")


def test_csv_schema_unchanged() -> None:
    """The downstream OpenAlex join reads this CSV. Column drift breaks it."""
    print("\nCSV schema")
    prof = Professor(
        name="Roman Vershynin", email="r.vershynin@uci.edu",
        department="Mathematics", school="Physical Sciences",
        title="Professor of Mathematics",
        profile_url="https://ps.uci.edu/fprofile/roman-vershynin/",
        source="ps.uci.edu/wp-json/fprofile",
    )
    check("columns match existing professors.csv header",
          CSV_COLUMNS,
          ["name", "last_name", "email", "department", "school", "title",
           "profile_url", "source"])
    check("last_name derived", prof.to_row()["last_name"], "Vershynin")
    check("extra field excluded from row", "extra" in prof.to_row(), False)


def test_validation() -> None:
    print("\nvalidation")
    good = Professor("A B", "ab@uci.edu", "Math", "PS")
    check("clean row has no errors", good.validation_errors(), [])
    check("missing email flagged",
          Professor("A B", "", "Math", "PS").validation_errors(), ["missing email"])
    check("gmail flagged",
          len(Professor("A B", "ab@gmail.com", "Math", "PS").validation_errors()), 1)
    check("blank department flagged",
          Professor("A B", "ab@uci.edu", "", "PS").validation_errors(),
          ["missing department"])
    check("lecturer excluded from research faculty",
          Professor("A B", "ab@uci.edu", "Math", "PS",
                    title="Lecturer").is_probably_research_faculty, False)
    check("professor included",
          Professor("A B", "ab@uci.edu", "Math", "PS",
                    title="Professor of Mathematics").is_probably_research_faculty, True)


def test_dedupe() -> None:
    print("\ndedupe")
    rows = [
        Professor("A B", "ab@uci.edu", "Math", "Physical Sciences"),
        Professor("A B", "AB@uci.edu", "Statistics", "ICS"),  # joint appointment
        Professor("C D", "cd@uci.edu", "Chemistry", "Physical Sciences"),
    ]
    out = dedupe(rows)
    check("case-insensitive email dedupe", len(out), 2)
    check("first occurrence kept", out[0].department, "Math")


if __name__ == "__main__":
    test_email_not_corrupted_by_newline()
    test_title_and_department()
    test_csv_schema_unchanged()
    test_validation()
    test_dedupe()

    print("\n" + "=" * 50)
    if FAILURES:
        print(f"{len(FAILURES)} FAILURE(S): {', '.join(FAILURES)}")
        sys.exit(1)
    print("All roster tests passed.")
