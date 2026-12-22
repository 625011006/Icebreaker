"""Read-only JSON API between the website and the matching and draft code.

    python3 -m backend.api.server        # http://127.0.0.1:8000

    GET /api/professors?interest=dark matter&school=...&department=...
    GET /api/professors/<id>?interest=dark matter     one professor and drafts

It listens on this computer only and sends no email. The website's own server is
the only thing that calls it, so nothing here is reachable from a browser page on
another site. Standard library only. When the files in data/ change, the next
request reads them again, so new professors show up without a restart.
"""

from __future__ import annotations

import json
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from backend.draft.email_draft import clean, random_drafts
from backend.match.engine import (CODE_NAME, DATA, Match, Matcher, Meanings, count_terms,
                                  load_professors, mentioned, tokenize)
from backend.match.profile import build_documents, paper_text
from backend.match.related import load_related

HOST, PORT = "127.0.0.1", 8000
MAX_INTEREST = 300
# Formats sent with a professor: the one shown first, and those behind the website's
# "Try another format" button.
DRAFTS = 10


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


class Site:
    """Everything the pages show, as plain dictionaries. Does no networking."""

    def __init__(self, professors: list[dict], related: dict[str, str] | None = None):
        self.matcher = Matcher(professors, related)
        self.ids: dict[int, str] = {}  # id(professor) -> the name in its web address
        self.by_id: dict[str, dict] = {}
        for prof in professors:
            base = key = slug(prof["name"])
            n = 2
            while key in self.by_id:
                key, n = f"{base}-{n}", n + 1
            self.by_id[key] = prof
            self.ids[id(prof)] = key
        self.with_papers = sum(
            any(paper for _, paper in build_documents(p)) for p in professors)

    def search(self, interest: str = "", school: str = "", department: str = "") -> dict:
        ranked = self.matcher.rank(interest, departments=[department] if department else None,
                                   schools=[school] if school else None)
        return {
            "total": len(self.by_id),
            "with_papers": self.with_papers,
            "schools": self._schools(),
            "matches": [{**self._person(m.professor), **self._why(m)}
                        for m in ranked if m.score > 0],
            "others": [self._person(m.professor) for m in ranked if m.score <= 0],
        }

    def professor(self, key: str, interest: str = "") -> dict | None:
        """One professor with drafts in random formats, or None if there is no such professor."""
        prof = self.by_id.get(key)
        if prof is None:
            return None
        match = next(m for m in self.matcher.rank(interest) if m.professor is prof)
        draft, *others = random_drafts(match, interest, DRAFTS)
        summary = prof.get("summary") or {}
        return {
            **self._person(prof),
            **self._why(match),
            "summary": clean(summary.get("research_summary"))
            if summary.get("groundable") else "",
            "summary_paper": clean(summary.get("_source_paper")),
            "draft": {
                "to": draft.to,
                "subject": draft.subject,
                "body": draft.body,
                "others": [{"subject": d.subject, "body": d.body} for d in others],
                "warning": draft.warning,
                "paper": self._paper(draft.paper, match.meanings) | {
                    "abstract": clean(draft.paper.get("abstract"))} if draft.paper else None,
            },
        }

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
        self.site = Site(load_professors(data), self.related)

    def _files(self) -> list[tuple]:
        return sorted((f.name, f.stat().st_mtime_ns, f.stat().st_size)
                      for f in self.data.glob("professors*") if f.suffix in (".json", ".csv"))

    def get(self) -> Site:
        with self.lock:
            files = self._files()
            if files != self.seen:
                try:
                    self.site = Site(load_professors(self.data), self.related)
                    self.seen = files
                except ValueError:
                    pass  # a script is still writing the file: try again next time
            return self.site


class Handler(BaseHTTPRequestHandler):
    live: LiveSite  # set by make_server

    def do_GET(self) -> None:
        url = urlsplit(self.path)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        interest = query.get("interest", "").strip()[:MAX_INTEREST]
        prefix = "/api/professors"
        site = self.live.get()
        if url.path == prefix:
            self._send(200, site.search(interest, query.get("school", ""),
                                        query.get("department", "")))
            return
        if url.path.startswith(prefix + "/"):
            found = site.professor(unquote(url.path[len(prefix) + 1:]), interest)
            if found:
                self._send(200, found)
                return
        self._send(404, {"error": "not found"})

    def _send(self, status: int, data: dict) -> None:
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args) -> None:
        """Stay quiet: request lines would print what students type."""


def make_server(port: int = PORT, data: Path = DATA) -> ThreadingHTTPServer:
    """A server ready to start. Port 0 picks any free one."""
    handler = type("SiteHandler", (Handler,), {"live": LiveSite(data)})
    return ThreadingHTTPServer((HOST, port), handler)


if __name__ == "__main__":
    server = make_server(int(os.environ.get("PORT", PORT)))
    print(f"Matching engine ready at http://{HOST}:{server.server_port}. Ctrl+C stops it.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
