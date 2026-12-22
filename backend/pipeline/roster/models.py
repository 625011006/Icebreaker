"""Shared data shape for the roster stage.

Every portal adapter, regardless of how weird its source site is, must yield
`Professor` objects. That is the whole point of the adapter pattern: the mess
is contained inside each adapter, and everything downstream (OpenAlex join,
summarizer, matching) sees one uniform row.

Do not add portal-specific fields here. If one school exposes something the
others don't, it either belongs in `extra` or it doesn't belong in the roster.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict
from typing import Any

# Official UCI addresses only. Some portals list personal Gmail addresses or
# lab-generic inboxes; those are not what a student should cold-email, and
# accepting them would quietly pollute the roster.
UCI_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@(?:[A-Za-z0-9-]+\.)*uci\.edu")

# Titles that indicate someone is not research faculty a student should be
# emailing about joining a lab. Checked case-insensitively as substrings.
NON_FACULTY_TITLE_MARKERS = (
    "lecturer",
    "adjunct",
    "emeritus",
    "emerita",
    "visiting",
    "staff",
    "postdoc",
    "graduate student",
)

# The subset of the above meaning "retired". The builders drop these rows. They
# do not apply the full marker list, because it matches anywhere in the title
# and would also drop active professors who hold an adjunct post elsewhere
# ("Professor of Earth System Science; Adjunct Professor of ...").
EMERITUS_TITLE_MARKERS = ("emeritus", "emerita")

CSV_COLUMNS = [
    "name",
    "last_name",
    "email",
    "department",
    "school",
    "title",
    "profile_url",
    "source",
]


@dataclass
class Professor:
    """One roster row: who they are and how to reach them.

    Research content (papers, summaries) is joined on later keyed by
    name + department, so those two fields carry more weight than they look
    like they do. A blank department makes the OpenAlex join ambiguous for
    common surnames, which is why adapters try hard to recover it.
    """

    name: str
    email: str
    department: str
    school: str
    title: str = ""
    profile_url: str = ""
    source: str = ""  # which adapter produced this row (provenance)
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def last_name(self) -> str:
        return self.name.strip().split()[-1] if self.name.strip() else ""

    @property
    def is_probably_research_faculty(self) -> bool:
        """Heuristic filter, deliberately not applied automatically.

        Adapters report what a portal says; the runner decides what to keep.
        Keeping this as a property rather than a hard filter means a bad
        heuristic can be changed in one place without re-scraping anything.
        """
        low = self.title.lower()
        return not any(marker in low for marker in NON_FACULTY_TITLE_MARKERS)

    @property
    def is_emeritus(self) -> bool:
        """True if any part of the title says emeritus/emerita."""
        return is_emeritus_title(self.title)

    def to_row(self) -> dict[str, str]:
        row = asdict(self)
        row.pop("extra", None)
        row["last_name"] = self.last_name
        return {col: str(row.get(col, "")) for col in CSV_COLUMNS}

    def validation_errors(self) -> list[str]:
        """Why this row is unusable, if it is. Empty list means it's good.

        Used by the runner for coverage reporting, so problems surface at
        ingest rather than as a blank email draft weeks later.
        """
        problems = []
        if not self.name.strip():
            problems.append("missing name")
        if not self.email.strip():
            problems.append("missing email")
        elif not UCI_EMAIL_RE.fullmatch(self.email.strip()):
            problems.append(f"non-UCI or malformed email: {self.email!r}")
        if not self.department.strip():
            problems.append("missing department")
        return problems


def is_emeritus_title(title: str) -> bool:
    """Shared by both roster builders so they agree on who is retired."""
    low = title.lower()
    return any(marker in low for marker in EMERITUS_TITLE_MARKERS)


def find_uci_email(text: str | None) -> str:
    """Pull the first official UCI address out of a blob of text.

    Read the *specific* field you expect the email in, not a dump of a whole
    record. The Physical Sciences portal has an escaped newline immediately
    before the address, so regexing over the raw JSON string glues a stray
    "n" onto the local part (r.vershynin@ -> nr.vershynin@). Scoping the
    search to one field's decoded value avoids that class of bug entirely.
    """
    if not text:
        return ""
    match = UCI_EMAIL_RE.search(text)
    return match.group(0) if match else ""


def strip_tags(s: str | None) -> str:
    """Portals return HTML fragments in JSON fields constantly."""
    if not s:
        return ""
    text = re.sub(r"<[^>]+>", " ", s)
    text = text.replace("\xa0", " ").replace("&amp;", "&")
    text = text.replace("&#8217;", "'").replace("&#039;", "'")
    return re.sub(r"\s+", " ", text).strip()
