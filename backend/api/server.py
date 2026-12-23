"""Read-only JSON API between the website and the matching and draft code.

    python3 -m backend.api.server        # http://127.0.0.1:8000

    POST /api/search      {"interest": "dark matter", "school": "", "department": "",
                           "limit": 50, "only": "taking",
                           "profiles": {"ada@uci.edu": {"hidden": false, "taking": "yes",
                                                        "opening": "Two students"}}}
    POST /api/professor   {"id": "ada-one", "interest": "dark matter"}
    POST /api/suggest     {"interest": "", "departments": ["Chemistry"], "seed": "any text",
                           "busy": ["ada-one"], "profiles": {}}
    POST /api/listing     {"emails": ["ada@uci.edu"]}
    POST /api/formats     {}

What students type is sent in the body, because web hosts keep addresses in their logs.
`profiles` is what professors who claimed their listing chose, which only the website can
look up. Only the website's own server calls this: on this computer it listens to nobody else,
and on Vercel it has no public address (see vercel.json). It sends no email. Standard
library only. When the files in data/ change, the next request reads them again, so new
professors show up without a restart.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import re
import threading
from collections.abc import Callable, Iterable
from pathlib import Path
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer
from wsgiref.simple_server import make_server as make_wsgi_server

from backend.draft.email_draft import Draft, all_drafts, clean
from backend.draft.examples import example_drafts
from backend.draft.formats import FORMATS
from backend.match.build_index import open_index
from backend.match.engine import DATA, Match, Matcher, Meanings, mentioned
from backend.match.index import DiskIndex
from backend.match.profile import TRUSTED, paper_text
from backend.match.related import load_related
from backend.match.text import CODE_NAME, count_terms, tokenize

HOST, PORT = "127.0.0.1", 8000
MAX_INTEREST = 300
MAX_BODY = 1_000_000  # bytes, enough for every professor to have a profile
PAGE = 50  # professors in a list until the student asks for more
SUGGESTED = 5  # professors a new student starts with
# How much more a match counts in a department of the student's major. Enough to settle
# close calls: a chemist who wants to study brains should still see neuroscientists first.
OWN_MAJOR = 1.25


def slug(name: str) -> str:
    return "-".join(re.findall(r"[^\W_]+", name.casefold())) or "professor"


def web_link(url: str | None) -> str:
    """Links come from outside data, so only web addresses reach the page."""
    return url if (url or "").startswith(("https://", "http://")) else ""


def highlight(text: str, asked: set[str]) -> list[dict]:
    """The text in pieces, with the words that matched marked for highlighting."""
    parts: list[dict] = []
    pieces = re.findall(CODE_NAME + r"|\w+|\W+", text, re.IGNORECASE)
    hits = [bool(asked & set(tokenize(p))) for p in pieces]
    for i, piece in enumerate(pieces):
        # A space between two marked words is marked too, so a phrase reads as one.
        hit = hits[i] or (piece == " " and 0 < i < len(pieces) - 1
                          and hits[i - 1] and hits[i + 1])
        if parts and parts[-1]["hit"] == hit:
            parts[-1]["text"] += piece
        else:
            parts.append({"text": piece, "hit": hit})
    return parts


def in_formats(drafts: list[Draft]) -> list[dict]:
    """The same email in each format."""
    return [{"name": d.format, "subject": d.subject, "body": d.body} for d in drafts]


def email_of(prof: dict) -> str:
    return (prof.get("email") or "").strip().lower()


class Site:
    """Everything the pages show, as plain dictionaries. Does no networking."""

    def __init__(self, professors: list[dict] | DiskIndex,
                 related: dict[str, str] | None = None):
        self.matcher = Matcher(professors, related)
        self.ids: dict[int, str] = {}  # id(professor) -> the name in its web address
        self.by_id: dict[str, dict] = {}
        for prof in self.matcher.professors:
            base = key = slug(prof["name"])
            n = 2
            while key in self.by_id:
                key, n = f"{base}-{n}", n + 1
            self.by_id[key] = prof
            self.ids[id(prof)] = key
        self.by_email = {email_of(p): p for p in self.by_id.values() if email_of(p)}
        self.with_papers = self.matcher.index.with_papers()
        self.schools = self._schools()

    def search(self, interest: str = "", school: str = "", department: str = "",
               limit: int = PAGE, profiles: dict[str, dict] | None = None,
               only: str = "") -> dict:
        """The first `limit` professors who match, or of everyone if nobody does.

        Those who hid their listing are left out. `only` keeps those who are "taking"
        students or have an "opening".
        """
        def chose(m: Match) -> dict:
            return (profiles or {}).get(email_of(m.professor)) or {}

        def passes(m: Match, what: str) -> bool:
            return chose(m).get("taking") == "yes" if what == "taking" else bool(
                chose(m).get("opening"))

        ranked = self.matcher.rank(interest, departments=[department] if department else None,
                                   schools=[school] if school else None)
        ranked = [m for m in ranked if not chose(m).get("hidden")]
        matches = [m for m in ranked if m.score > 0]
        counts = {what: sum(passes(m, what) for m in matches or ranked)
                  for what in ("taking", "opening")}
        if only in counts:
            # Decided before filtering: if nobody who matches passes, the list is empty
            # and doesn't fall back to people who don't match.
            found = [m for m in matches or ranked if passes(m, only)]
            matches, ranked = (found, []) if matches else ([], found)
        return {
            "total": len(self.by_id),
            "with_papers": self.with_papers,
            "schools": self.schools,
            "matching": len(matches),
            "listed": len(matches or ranked),
            "counts": counts,
            "people": [{**self._person(m.professor), **(self._why(m) if matches else {}),
                        "taking": chose(m).get("taking") or "",
                        "opening": chose(m).get("opening") or ""}
                       for m in (matches or ranked)[:limit]],
        }

    def suggest(self, interest: str = "", departments: Iterable[str] = (), seed: str = "",
                busy: Iterable[str] = (), profiles: dict[str, dict] | None = None) -> dict:
        """The professors a new student could start with, best first.

        Those who match the interest come first, and then others from the departments of
        the student's major. A major alone fits everyone there equally well, so each
        student (`seed`) gets their own few of them, and not all of them the same five.
        Those who hid their listing or take nobody right now are left out.
        """
        own, busy = set(departments), set(busy)

        def chose(m: Match) -> dict:
            return (profiles or {}).get(email_of(m.professor)) or {}

        def match_order(m: Match) -> tuple:
            in_major = m.professor.get("department") in own
            return self.ids[id(m.professor)] in busy, -m.score * (OWN_MAJOR if in_major else 1)

        def major_order(m: Match) -> tuple:
            prof, said = m.professor, chose(m)
            key = self.ids[id(prof)]
            known = prof.get("confidence") in TRUSTED and bool(
                prof.get("papers") or prof.get("notable"))
            return (key in busy, not known, not said.get("opening"), said.get("taking") != "yes",
                    hashlib.sha256(f"{seed} {key}".encode()).digest())

        ranked = [m for m in self.matcher.rank(interest)
                  if not chose(m).get("hidden") and chose(m).get("taking") != "no"]
        found = sorted((m for m in ranked if m.score > 0), key=match_order)[:SUGGESTED]
        if len(found) < SUGGESTED:
            rest = [m for m in ranked if m.score == 0
                    and (not own or m.professor.get("department") in own)]
            found += sorted(rest, key=major_order)[:SUGGESTED - len(found)]
        return {"people": [{**self._person(m.professor), **self._why(m),
                            **self._work(m.professor),
                            "taking": chose(m).get("taking") or "",
                            "opening": chose(m).get("opening") or ""} for m in found]}

    def professor(self, key: str, interest: str = "") -> dict | None:
        """One professor with a draft in every format, or None if there is no such professor.

        The formats come in a random order, so that students who starred none don't
        all send the same email. The website puts the starred ones first. It gets all
        of them because a student can switch to any, and they are about 15 KB zipped.
        """
        prof = self.by_id.get(key)
        if prof is None:
            return None
        match = self.matcher.match_for(prof, interest)
        drafts = all_drafts(match, interest)
        random.shuffle(drafts)
        draft = drafts[0]  # only the wording differs, so any of them has the facts
        summary = prof.get("summary") or {}
        return {
            **self._person(prof),
            **self._why(match),
            "summary": self._summary(prof),
            "summary_paper": clean(summary.get("_source_paper")),
            "draft": {
                "to": draft.to,
                "formats": in_formats(drafts),
                "warning": draft.warning,
                "paper": self._paper(draft.paper, match.meanings) | {
                    "abstract": clean(draft.paper.get("abstract"))} if draft.paper else None,
            },
        }

    def listing(self, emails: list[str]) -> dict:
        """The professor listed with one of these addresses, if there is one."""
        for email in emails:
            if prof := self.by_email.get(email):
                return {"person": self._person(prof), "email": email}
        return {"person": None, "email": ""}

    def _schools(self) -> list[dict]:
        found: dict[str, set[str]] = {}
        for prof in self.by_id.values():
            departments = found.setdefault(prof.get("school") or "", set())
            if prof.get("department"):
                departments.add(prof["department"])
        return [{"name": s, "departments": sorted(d)} for s, d in sorted(found.items()) if s]

    def _person(self, prof: dict) -> dict:
        return {"id": self.ids[id(prof)], "name": prof["name"],
                "title": clean(prof.get("title")),
                "department": prof.get("department") or "",
                "school": prof.get("school") or "",
                "profile_url": web_link(prof.get("profile_url"))}

    @staticmethod
    def _summary(prof: dict) -> str:
        summary = prof.get("summary") or {}
        return clean(summary.get("research_summary")) if summary.get("groundable") else ""

    def _work(self, prof: dict) -> dict:
        """What the professor works on: the AI's summary, or else the title of a paper."""
        summary, paper = self._summary(prof), None
        if not summary and prof.get("confidence") in TRUSTED:
            papers = prof.get("papers")
            paper = papers[0] if papers else prof.get("notable")
        return {"summary": summary, "paper": clean((paper or {}).get("title"))}

    def _why(self, match: Match) -> dict:
        """The words and papers behind a match.

        A paper can also be scored for the professor's name or department alone.
        Such a paper says nothing about the interest, so it is left out here.
        """
        papers = [self._paper(p, match.meanings) for p in match.matched_papers]
        return {"matched_terms": match.matched_terms,
                "papers": [p for p in papers if p["words"]]}

    @staticmethod
    def _paper(paper: dict, meanings: Meanings) -> dict:
        title = clean(paper.get("title"))
        # The words of a phrase, as "machine learning" for "ML", only count together.
        in_title = count_terms(tokenize(title))
        asked = {word for terms in meanings.values() for term in terms
                 if term in in_title for word in term.split()}
        return {"title": highlight(title, asked),
                "year": paper.get("year"),
                "url": web_link(paper.get("doi")),
                "words": mentioned(meanings, paper_text(paper))}


class LiveSite:
    """The Site for the files in a data folder, read again when they change."""

    def __init__(self, data: Path = DATA):
        self.data = data
        self.lock = threading.Lock()
        self.seen = self._files()
        self.related = load_related()
        self.site = Site(open_index(data), self.related)

    def _files(self) -> list[tuple]:
        return sorted((f.name, f.stat().st_mtime_ns, f.stat().st_size)
                      for f in self.data.glob("professors*") if f.suffix in (".json", ".csv"))

    def get(self) -> Site:
        with self.lock:
            files = self._files()
            if files != self.seen:
                try:
                    self.site = Site(open_index(self.data), self.related)
                    self.seen = files
                except ValueError:
                    pass  # a script is still writing the file: try again next time
            return self.site


def make_app(data: Path = DATA) -> Callable:
    """The API as a WSGI app, the form that Python web hosts run."""
    live = LiveSite(data)

    def answer(path: str, asked: dict) -> dict | None:
        def text(name: str) -> str:
            value = asked.get(name)
            return value.strip() if isinstance(value, str) else ""

        interest, site = text("interest")[:MAX_INTEREST], live.get()
        if path == "/api/search":
            limit, profiles = asked.get("limit"), asked.get("profiles")
            return site.search(interest, text("school"), text("department"),
                               limit if isinstance(limit, int) and limit > 0 else PAGE,
                               profiles if isinstance(profiles, dict) else None, text("only"))
        if path == "/api/suggest":
            def texts(name: str) -> list[str]:
                value = asked.get(name)
                return [v for v in value if isinstance(v, str)] if isinstance(value, list) else []

            profiles = asked.get("profiles")
            return site.suggest(interest, texts("departments"), text("seed"), texts("busy"),
                                profiles if isinstance(profiles, dict) else None)
        if path == "/api/listing":
            emails = asked.get("emails")
            return site.listing(emails if isinstance(emails, list) else [])
        if path == "/api/professor":
            return site.professor(text("id"), interest)
        if path == "/api/formats":
            return {"formats": [{**example, "good_for": f.good_for}
                                for example, f in zip(in_formats(example_drafts()), FORMATS)]}
        return None

    def app(environ: dict, start_response: Callable) -> Iterable[bytes]:
        found = None
        if environ["REQUEST_METHOD"] == "POST":
            try:
                size = min(int(environ.get("CONTENT_LENGTH") or 0), MAX_BODY)
                asked = json.loads(environ["wsgi.input"].read(size))
            except ValueError:
                asked = None
            if isinstance(asked, dict):
                found = answer(environ.get("PATH_INFO", ""), asked)
        body = json.dumps({"error": "not found"} if found is None else found).encode()
        start_response("404 Not Found" if found is None else "200 OK",
                       [("Content-Type", "application/json"),
                        ("Content-Length", str(len(body)))])
        return [body]

    return app


class Server(ThreadingMixIn, WSGIServer):
    daemon_threads = True


class QuietHandler(WSGIRequestHandler):
    def log_message(self, *args) -> None:
        """No line for each request, because nobody reads them."""


def make_server(port: int = PORT, data: Path = DATA) -> WSGIServer:
    """A server ready to start. Port 0 picks any free one."""
    return make_wsgi_server(HOST, port, make_app(data), Server, QuietHandler)


if __name__ == "__main__":
    server = make_server(int(os.environ.get("PORT", PORT)))
    print(f"Matching engine ready at http://{HOST}:{server.server_port}. Ctrl+C stops it.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
