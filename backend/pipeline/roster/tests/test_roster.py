"""Offline tests for the roster stage — no network required.

These use a fixture that mirrors the real ps.uci.edu payload shape, including
the two traps that actually bit us: the newline glued in front of the email,
and the title buried under `collection-fprofile_titles`. Run with:

    python -m backend.pipeline.roster.tests.test_roster
"""

from __future__ import annotations

import contextlib
import csv
import io
import sys
from unittest import mock

from ..adapters import ADAPTERS
from ..adapters import biological_sciences as bio
from ..adapters import physical_sciences as ps
from ..build import OUTPUT, dedupe, run_adapters
from ..fetch import FetchError
from ..models import CSV_COLUMNS, Professor, find_uci_email, strip_tags
from ....roster import build_roster as script_builder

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

    two_addresses = [
        Professor("Elizabeth Bess", "elizabeth.bess@uci.edu", "Chemistry", "Physical Sciences"),
        Professor("Elizabeth Bess", "enbess@uci.edu", "Molecular Biology and Biochemistry",
                  "Biological Sciences"),
    ]
    check("known second address is the same person",
          [p.email for p in dedupe(two_addresses)], ["elizabeth.bess@uci.edu"])
    check("second address still used if it is the only one",
          len(dedupe(two_addresses[1:])), 1)
    nowick = [
        Professor("James Nowick", "rdnewman@uci.edu", "Chemistry", "Physical Sciences"),
        Professor("James S. Nowick", "jsnowick@uci.edu", "Molecular Biology and Biochemistry",
                  "Biological Sciences"),
    ]
    check("first row kept, with the chosen address",
          [(p.department, p.email) for p in dedupe(nowick)], [("Chemistry", "jsnowick@uci.edu")])


# Two active professors and two retired. The second active one has an adjunct
# post elsewhere, which must not get them dropped.
MIXED_TITLES = [
    ("Active Prof", "Professor of Mathematics"),
    ("Retired One", "Distinguished Professor Emeritus of Chemistry; Co-Director"),
    ("Retired Two", "Distinguished Professor EMERITA of Mathematics"),
    ("Joint Prof", "Professor of Chemistry; Adjunct Professor of Elsewhere"),
]


def _mixed(cls) -> list:
    return [cls(name, f"person{i}@uci.edu", "Math", "Physical Sciences", title=title)
            for i, (name, title) in enumerate(MIXED_TITLES)]


def test_emeritus_left_out() -> None:
    print("\nemeritus")
    want = ["Active Prof", "Joint Prof"]

    with mock.patch.dict(ADAPTERS, {"fake": lambda use_cache: _mixed(Professor)}):
        kept, stats = run_adapters(["fake"], use_cache=True)
    check("pipeline builder keeps only active faculty", [p.name for p in kept], want)
    check("pipeline builder counts who it left out", stats["fake"]["emeritus"], 2)
    check("emeritus rows still count as usable coverage", stats["fake"]["usable"], 4)

    fake = {"fake": lambda: _mixed(script_builder.Professor)}
    with mock.patch.object(script_builder, "ADAPTERS", fake):
        kept = script_builder.build()
    check("script builder keeps only active faculty", [p.name for p in kept], want)

    with OUTPUT.open(newline="") as fh:
        titles = [row["title"] for row in csv.DictReader(fh)]
    check("committed professors.csv is not empty", bool(titles), True)
    check("committed professors.csv has no emeritus titles",
          [t for t in titles if "emerit" in t.lower()], [])


def _bio_card(name, kind, title, dept, email="", research="") -> str:
    """One directory card, trimmed from a real www.bio.uci.edu response. Kept:
    the entity-obfuscated mailto, the void <img>, the self-closing svg <path/>,
    and the research block that reuses the department's CSS class."""
    slug = name.lower().replace(" ", "-")
    url = f"https://www.bio.uci.edu/academics/faculty/faculty-directory/{slug}/"
    email_html = f"""
          <div class="ucibiosci-faculty-email" data-email="{email}">
            <a class="ucibiosci-email-link" href="mailto:&#107;&#46;&#120;ue&#64;&#117;c&#105;.edu">{email}</a>
            <button type="button" aria-label="Copy email address {email}">
              <svg viewBox="0 0 16 16"><path fill="currentColor" d="M4 2z"/></svg>
            </button>
          </div>""" if email else ""
    research_html = f"""
      <div class="ucibiosci-faculty-research">
        <div class="ucibiosci-faculty-line">
          <div class="txt-upper ucibiosci-faculty-research-line">Research Area:</div>
          {research}        </div>
      </div>""" if research else ""
    return f"""
    <article class="ucibiosci-faculty-card is-horizontal">
      <a class="ucibiosci-faculty-media" href="{url}">
          <img width="210" height="240" src="x.jpg" class="ucibiosci-faculty-thumb">
      </a>
      <div class="ucibiosci-faculty-body">
          <div class="ucibiosci-faculty-line ucibiosci-faculty-type">
            {kind}          </div>
        <h2 class="ucibiosci-faculty-name">
          <a href="{url}" target="_blank">
            {name}          </a>
        </h2>
          <div class="ucibiosci-faculty-line ucibiosci-faculty-title">
            {title}          </div>
          <div class="ucibiosci-faculty-line">
            {dept}          </div>{email_html}
      </div>{research_html}
    </article>"""


# People are made up; the combinations of fields are ones the portal contains.
BIO_PAGES = [
    {"found": 5, "max_pages": 2, "html": '<div class="ucibiosci-faculty-grid">' + "".join([
        _bio_card("Core Person", "Core Faculty / Joint Appointees", "Associate Professor",
                  "Developmental and Cell Biology / Systems Biology", "core@uci.edu",
                  "AI and Biology; Development, Genetics, and Genome Regulation"),
        _bio_card("Una O’Example, PhD", "Core Faculty", "Chair &amp; Professor",
                  "Neurobiology and Behavior", "una@uci.edu"),
        _bio_card("Retired Person", "Emeritus Faculty", "Distinguished Professor",
                  "Ecology and Evolutionary Biology", "retired@gmail.com"),
    ]) + "</div>"},
    {"found": 5, "max_pages": 2, "html": '<div class="ucibiosci-faculty-grid">' + "".join([
        _bio_card("Former Person", "Previous Faculty", "Previous Faculty, 2004 – 2012",
                  "Molecular Biology and Biochemistry"),
        _bio_card("Last Person", "Emeritus Faculty", "Professor Emerita",
                  "Molecular Biology and Biochemistry", "last@uci.edu"),
    ]) + "</div>"},
]


def _bio_collect(pages: list) -> list[Professor]:
    with mock.patch.object(bio, "fetch_json", side_effect=pages):
        return list(bio.collect())


def test_biological_sciences() -> None:
    print("\nbiological sciences")
    check("adapter registered", ADAPTERS.get("bio_sci"), bio.collect)

    profs = _bio_collect(BIO_PAGES)
    check("reads every page, skipping previous faculty", [p.name for p in profs],
          ["Core Person", "Una O'Example", "Retired Person", "Last Person"])
    core, una, retired, last = profs
    check("email comes from data-email", core.email, "core@uci.edu")
    check("first department used, research area ignored",
          core.department, "Developmental and Cell Biology")
    check("all departments kept in extra", core.extra["departments"],
          ["Developmental and Cell Biology", "Systems Biology"])
    check("profile link", core.profile_url,
          "https://www.bio.uci.edu/academics/faculty/faculty-directory/core-person/")
    check("degree does not become the last name", una.last_name, "O'Example")
    check("entities decoded in title", una.title, "Chair & Professor")
    check("clean row has no errors", una.validation_errors(), [])
    check("emeritus status added when the title omits it",
          retired.title, "Distinguished Professor; Emeritus Faculty")
    check("title that already says emerita is unchanged", last.title, "Professor Emerita")
    check("non-UCI address left blank", retired.email, "")

    broken = BIO_PAGES[1]["html"].replace("</h2>", "<div>", 1)
    check("broken markup in one card does not affect the next",
          bio._parse_cards(broken)[1]["department"], "Molecular Biology and Biochemistry")

    try:
        _bio_collect([{"found": 0, "max_pages": 0, "html": "<div></div>"}])
        raised = False
    except FetchError:
        raised = True
    check("a page without cards is an error, not an empty school", raised, True)

    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        _bio_collect([{**BIO_PAGES[0], "max_pages": 1}])
    check("warns when fewer people are read than reported",
          "reports 5 people but 3" in err.getvalue(), True)


if __name__ == "__main__":
    test_email_not_corrupted_by_newline()
    test_title_and_department()
    test_csv_schema_unchanged()
    test_validation()
    test_dedupe()
    test_emeritus_left_out()
    test_biological_sciences()

    print("\n" + "=" * 50)
    if FAILURES:
        print(f"{len(FAILURES)} FAILURE(S): {', '.join(FAILURES)}")
        sys.exit(1)
    print("All roster tests passed.")
