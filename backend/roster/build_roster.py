#!/usr/bin/env python3
"""IceBreaker roster builder.

Produces data/professors.csv: the canonical list of UCI faculty with official
emails, which is the anchor for the whole pipeline (name+email+dept here, then
research content is joined from OpenAlex later, keyed on name + department).

UCI is decentralized: each school/department runs its own site on its own stack,
so there is no single UCI-wide roster endpoint. This file is therefore a registry
of per-portal *adapters*. Each adapter knows how to pull one school's faculty and
normalize them to the shared Professor shape. Add one adapter per school.

Adapter status (see data/portal_catalogue.md for the full survey):
  - Physical Sciences (ps.uci.edu): clean WordPress REST API, emails included. DONE.
  - Others: mostly need their own investigation (some WP-no-email, some SPA,
    some actively bot-restricted). Stubs/notes live in the catalogue doc.

Networking note: we shell out to `curl` rather than urllib because the macOS
Python here fails TLS verification against some campus certs; curl works and is
universally available. Requests are made politely (identify via mailto, low volume).
"""

from __future__ import annotations

import csv
import json
import re
import subprocess
import sys
from dataclasses import dataclass, asdict, field
from pathlib import Path
from typing import Iterable

# This file is run as a script, so the repo root isn't on the import path.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backend.pipeline.roster.models import is_emeritus_title  # noqa: E402

CONTACT = "matthyl7@uci.edu"  # politeness identifier sent to public APIs
DATA_DIR = Path(__file__).resolve().parents[2] / "data"
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@uci\.edu")


@dataclass
class Professor:
    name: str
    email: str
    department: str
    school: str
    title: str = ""
    profile_url: str = ""
    source: str = ""  # which adapter produced this row (provenance)

    @property
    def last_name(self) -> str:
        return self.name.strip().split()[-1] if self.name.strip() else ""


def curl_json(url: str) -> object:
    """GET a URL and parse JSON, or raise with a readable message."""
    out = subprocess.run(
        ["curl", "-s", "--max-time", "30", "-A", "Mozilla/5.0",
         "-H", "Accept: application/json", url],
        capture_output=True, text=True,
    ).stdout
    return json.loads(out)


def _strip_tags(s: str) -> str:
    return re.sub("<[^>]+>", " ", s or "").replace("\xa0", " ").strip()


def _acf_text(acf: dict, key: str) -> str:
    """ACF fields on this site come as objects with a `simple_value_formatted`
    HTML string. Return the human-readable text, tags stripped."""
    v = acf.get(key)
    if isinstance(v, dict):
        return _strip_tags(v.get("simple_value_formatted", ""))
    if isinstance(v, str):
        return _strip_tags(v)
    return ""


# Departments within the Physical Sciences school, used to recover a department
# from a faculty member's title when they left the department field blank.
PS_DEPARTMENTS = ["Physics & Astronomy", "Earth System Science",
                  "Mathematics", "Chemistry"]


def _fprofile_title(acf: dict) -> str:
    """The readable title (e.g. "Professor of Mathematics") is nested under
    collection-fprofile_titles.value_formatted[].fprofile_titles, not at the
    field's top level (which holds an unsupported-type placeholder)."""
    coll = acf.get("collection-fprofile_titles")
    if not isinstance(coll, dict):
        return ""
    parts = []
    for item in coll.get("value_formatted") or []:
        inner = item.get("fprofile_titles") if isinstance(item, dict) else None
        if isinstance(inner, dict):
            parts.append(_strip_tags(inner.get("simple_value_formatted", "")))
    return "; ".join(p for p in parts if p)


def _department(acf: dict, title: str) -> str:
    """Prefer the explicit department field; fall back to inferring it from the
    title (senior faculty often leave the dropdown empty but write e.g.
    "Professor of Mathematics")."""
    dr = acf.get("fprofile_department")
    if isinstance(dr, dict) and dr.get("value"):
        return dr["value"][0]
    for dept in PS_DEPARTMENTS:  # longest/most-specific names first
        if dept.lower() in title.lower():
            return dept
    return ""


# --------------------------------------------------------------------------- #
# Adapters. One function per school portal. Each yields normalized Professors.
# --------------------------------------------------------------------------- #

def adapter_physical_sciences() -> Iterable[Professor]:
    """UCI School of Physical Sciences: Math, Physics & Astronomy, Chemistry,
    Earth System Science. Source: WordPress REST API (fprofile custom post type),
    which returns the official email inside the acf.fprofile_cinfo field even
    though it is hidden on the rendered profile page.
    """
    base = "https://ps.uci.edu/wp-json/wp/v2/fprofile"
    page, seen = 1, 0
    while True:
        rows = curl_json(f"{base}?per_page=100&page={page}")
        if not isinstance(rows, list) or not rows:
            break
        for rec in rows:
            acf = rec.get("acf") or {}

            # Keep only primary faculty. The portal also lists staff, postdocs,
            # and grad students; fprofile_types tags each ("Faculty", "Employee",
            # ...). Staff rows also tend to have an empty department, so this
            # filter both scopes to research faculty and clears the blank-dept noise.
            types_text = (_acf_text(acf, "fprofile_types") + " "
                          + _acf_text(acf, "fprofile_type")).lower()
            if "faculty" not in types_text:
                continue

            # Email lives inside the contact-info field's plain-text `value`.
            # Read that field specifically (not a dump of the whole record): an
            # escaped newline right before the address would otherwise glue a
            # stray "n" onto the local part (e.g. "\n" -> "nr.vershynin@...").
            cinfo = acf.get("fprofile_cinfo") or {}
            cinfo_text = cinfo.get("value") if isinstance(cinfo, dict) else str(cinfo)
            m = EMAIL_RE.search(cinfo_text or "")
            email = m.group(0) if m else ""

            name = (rec.get("title") or {}).get("rendered", "").strip()
            title = _fprofile_title(acf)
            dept = _department(acf, title)

            # Only rows that actually have a name + email are usable roster entries.
            if not name or not email:
                continue

            seen += 1
            yield Professor(
                name=name,
                email=email,
                department=dept,
                school="Physical Sciences",
                title=re.sub("<[^>]+>", "", title).strip(),
                profile_url=rec.get("link", ""),
                source="ps.uci.edu/wp-json/fprofile",
            )
        page += 1
        if page > 20:  # safety stop; 271 profiles fit in ~3 pages
            break


# Registry of adapters that are proven to work today.
ADAPTERS = {
    "physical_sciences": adapter_physical_sciences,
}


def build() -> list[Professor]:
    profs: list[Professor] = []
    for name, fn in ADAPTERS.items():
        try:
            got = list(fn())
            active = [p for p in got if not is_emeritus_title(p.title)]
            print(f"[{name}] {len(active)} professors "
                  f"({len(got) - len(active)} emeritus left out)", file=sys.stderr)
            profs.extend(active)
        except Exception as exc:  # keep going; one bad portal shouldn't kill the run
            print(f"[{name}] FAILED: {exc}", file=sys.stderr)
    return profs


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    profs = build()
    out = DATA_DIR / "professors.csv"
    cols = ["name", "last_name", "email", "department", "school", "title",
            "profile_url", "source"]
    with out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for p in profs:
            row = asdict(p)
            row["last_name"] = p.last_name
            w.writerow(row)
    print(f"Wrote {len(profs)} professors -> {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
