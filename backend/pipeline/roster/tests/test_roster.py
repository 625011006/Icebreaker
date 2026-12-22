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
from ..adapters import catalogue as cat
from ..adapters import physical_sciences as ps
from ..build import OUTPUT, dedupe, run_adapters, same_name, shared_email
from ..fetch import FetchError, PortalRefused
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


def _cat_entry(name, title, *departments) -> str:
    """One person, as catalogue.uci.edu/faculty/ writes them."""
    first, rest = departments[0], departments[1:]
    more = f'<span class="department"><em>; {"; ".join(rest)}</em></span>' if rest else ""
    return (f'<div class="faculty"><span class="name">{name}</span>, '
            f'<span class="degree">Ph.D. Somewhere</span>,  '
            f'<span class="title"><em>{title}</em></span> '
            f'<span class="department"><em> of {first}</em></span>{more} '
            f'<span class="research"> (testing)</span></div>\n')


# People are made up; the shapes are ones the sites contain.
CATALOGUE_PAGE = "<h1>UCI Faculty Lists</h1>" + "".join([
    _cat_entry("Ada B. Example", "Professor", "Computer Science", "Education"),
    _cat_entry("Bo Hyphen-Name", "Department Chair and</em></span> <span class=\"title\">"
               "<em>Professor", "Informatics"),
    _cat_entry("Wen (Cleo) Sample", "Assistant Professor", "Computer Science"),
    _cat_entry("Dee Missing", "Professor", "Statistics"),
    _cat_entry("Eve Retired", "Professor", "Computer Science"),
    _cat_entry("Fay Moved", "Professor", "Computer Science"),
    _cat_entry("Gus Teacher", "Continuing Lecturer", "Computer Science"),
    _cat_entry("Hal Old", "Professor Emeritus", "Computer Science"),
    _cat_entry("Ivy Mu&ntilde;oz, Jr.", "Associate Professor", "Civil and Environmental Engineering"),
    _cat_entry("Jo Doctor", "Health Sciences Associate Clinical Professor", "Surgery"),
    _cat_entry("Kim Math", "Professor", "Mathematics", "Computer Science"),
    _cat_entry("Lee Lawyer", "Professor", "School of Law"),
])


def _profile_page(*people) -> str:
    return "<h1>Your Search Results:</h1>" + "".join(
        f'''<div id="result_top"><span><span style="font-weight: bold;">
        <a href="profile/?facultyId={i}" title="View Profile For: {name}">{name}</a></span><br>
        {post}&nbsp;&nbsp;--&nbsp;&nbsp;<a href="mailto:{email}">{email}</a></span></div>'''
        for i, (name, post, email) in enumerate(people, 1))


PROFILE_SEARCHES = {
    "Example": _profile_page(("Ada Example", "Professor, IR8061 - Computer Science", "ada@uci.edu"),
                             ("Ann Example", "Professor, IR6000 - Surgery", "ann@uci.edu")),
    "Name": _profile_page(("Bo Hyphen Name", "Professor", "bo@uci.edu")),
    "Sample": _profile_page(("Cleo Sample", "Assistant Professor", "cleo@uci.edu")),
    "Retired": _profile_page(("Eve Retired", "Professor Emeritus, IR8061 - Comput[...]", "eve@uci.edu")),
    "Moved": _profile_page(("Fay Moved", "Former Faculty, IR8063 - Statistics", "fay@uci.edu")),
}
ENGINEERING_PAGE = """<table><tbody><tr>\t<td headers="name"><a href="/directory/munoz_ivy.php">Mu\u00f1oz, Ivy</a></td>
<td headers="title">Associate Professor</td><td headers="email"><a href="mailto:ivy@uci.edu">ivy@uci.edu</a></td></tr></table>"""


def _fake_site(url, **_kwargs) -> str:
    if url == cat.CATALOGUE:
        return CATALOGUE_PAGE
    if "engineering.uci.edu" in url:
        return ENGINEERING_PAGE
    if url.startswith(cat.PROFILES):
        return PROFILE_SEARCHES.get(url.rsplit("=", 1)[1], "Sorry, no profiles match")
    raise FetchError(f"unexpected {url}")


def _cat_collect(name: str, site=_fake_site) -> list[Professor]:
    cat._catalogue.cache_clear()
    cat._directory.cache_clear()
    with mock.patch.object(cat, "fetch_text", side_effect=site), \
            contextlib.redirect_stderr(io.StringIO()):
        return list(ADAPTERS[name]())


def test_catalogue() -> None:
    print("\ncatalogue")
    ics = {p.name: p for p in _cat_collect("ics")}
    check("only this school's research faculty; lecturers, retired, moved and other schools out",
          sorted(ics), ["Ada B. Example", "Bo Hyphen-Name", "Dee Missing", "Eve Retired", "Wen Sample"])
    check("email found by first and last name, not a namesake's",
          ics["Ada B. Example"].email, "ada@uci.edu")
    check("main department first, all kept in extra",
          (ics["Ada B. Example"].department, ics["Ada B. Example"].extra["departments"]),
          ("Computer Science", ["Computer Science", "Education"]))
    check("hyphenated name written without the hyphen", ics["Bo Hyphen-Name"].email, "bo@uci.edu")
    check("title in two pieces is joined", ics["Bo Hyphen-Name"].title, "Department Chair and Professor")
    check("nickname in brackets is tried too", ics["Wen Sample"].email, "cleo@uci.edu")
    check("no listing leaves the email blank", ics["Dee Missing"].email, "")
    check("someone who retired since is marked", ics["Eve Retired"].is_emeritus, True)
    check("clean row has no errors", ics["Ada B. Example"].validation_errors(), [])

    check("numeral after the name is dropped", cat._names("Frank B. Sample III"), ("Frank B. Sample",))
    asked = []
    with mock.patch.object(cat, "fetch_text", side_effect=lambda url, **k: asked.append(url) or ""):
        cat._profiles("Al B. Yu", True)
    check("a short surname is searched with the first name", [u.rsplit("=", 1)[1] for u in asked], ["Al+Yu"])

    no_email = _profile_page(("Ann Quiet", "Professor", "x")).replace(
        '&nbsp;&nbsp;--&nbsp;&nbsp;<a href="mailto:x">x</a>', "")
    check("the site's support address is not taken for a person's",
          cat._parse_profiles(no_email + '<div id="result_bottom"></div>'
                              '<a href="mailto:or-web-support@uci.edu">Support</a>'), [])
    check("two surnames on one address are reported",
          [len(g) for g in shared_email([Professor("Al Cee", "a@uci.edu", "Art", "Arts"),
                                         Professor("Bo Dee", "A@uci.edu", "Art", "Arts"),
                                         Professor("Cy Eff", "c@uci.edu", "Art", "Arts"),
                                         Professor("Cy B. Eff", "c@uci.edu", "Law", "Law")])], [2])

    eng = _cat_collect("engineering")
    check("school directory used, accents and Jr. handled",
          [(p.name, p.email) for p in eng], [("Ivy Mu\u00f1oz", "ivy@uci.edu")])
    check("clinical posts left out", _cat_collect("medicine"), [])
    check("department names merged", [p.department for p in _cat_collect("law")], ["Law"])
    check("two people with the name means no email",
          cat._pick([cat.Listing("A Bee", "a@uci.edu"), cat.Listing("A Bee", "b@uci.edu")],
                    ("A Bee",)), None)

    def refusing(url, **kwargs):
        if url.startswith(cat.PROFILES):
            raise PortalRefused("403")
        return _fake_site(url, **kwargs)
    try:
        _cat_collect("ics", refusing)
        stopped = False
    except PortalRefused:
        stopped = True
    check("stops when a site refuses", stopped, True)

    used = [u for d in cat.DIRECTORIES.values() for u in d.urls] + [cat.CATALOGUE, cat.PROFILES]
    check("sites that close themselves to bots are never read",
          [u for u in used if "ics.uci.edu" in u or "directory.uci.edu" in u
           or "education.uci.edu" in u], [])
    check("every department has one school",
          len(cat.SCHOOL_OF), sum(len(d) for d in cat.SCHOOL_DEPARTMENTS.values()))
    check("same name with two emails is reported",
          [len(g) for g in same_name([Professor("Al B. Cee", "a@uci.edu", "Art", "Arts"),
                                      Professor("Al Cee", "b@uci.edu", "Law", "Law"),
                                      Professor("Di Cee", "c@uci.edu", "Law", "Law")])], [2])


if __name__ == "__main__":
    test_email_not_corrupted_by_newline()
    test_title_and_department()
    test_csv_schema_unchanged()
    test_validation()
    test_dedupe()
    test_emeritus_left_out()
    test_biological_sciences()
    test_catalogue()

    print("\n" + "=" * 50)
    if FAILURES:
        print(f"{len(FAILURES)} FAILURE(S): {', '.join(FAILURES)}")
        sys.exit(1)
    print("All roster tests passed.")
