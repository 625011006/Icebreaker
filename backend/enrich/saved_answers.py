"""Answers from OpenAlex and ORCID, kept on disk so that no lookup is paid for twice.

Each answer is compressed on its own in a small database file, and only the one
being read is in memory. The earlier format was a single JSON file that was loaded
whole and rewritten every 20 professors: 631 MB for the first 340.
"""

from __future__ import annotations

import json
import sqlite3
import sys
import zlib
from pathlib import Path


class SavedAnswers:
    """Used like a dict from URL to parsed JSON. Every answer is saved at once, so an
    interrupted run loses nothing."""

    def __init__(self, path: Path, old_json: Path | None = None) -> None:
        self._db = sqlite3.connect(path)
        try:
            self._set_up(path, old_json)
        except BaseException:
            self._db.close()  # undoes a half-finished copy, so the next run starts it again
            raise

    def _set_up(self, path: Path, old_json: Path | None) -> None:
        if self._db.execute(
                "SELECT 1 FROM sqlite_master WHERE name = 'answers'").fetchone():
            return
        self._db.execute("BEGIN")  # Python does not start one for CREATE by itself
        self._db.execute("CREATE TABLE answers (url TEXT PRIMARY KEY, body BLOB NOT NULL)")
        if old_json and old_json.exists():
            copied = 0
            for url, data in _entries(old_json.read_text()):
                self._put(url, data)
                copied += 1
            print(f"Copied {copied} saved answers from {old_json.name} to {path.name}. "
                  f"{old_json.name} was left as it is and is no longer used.",
                  file=sys.stderr)
        self._db.commit()

    def get(self, url: str) -> dict | None:
        row = self._db.execute("SELECT body FROM answers WHERE url = ?", (url,)).fetchone()
        return json.loads(zlib.decompress(row[0])) if row else None

    def __setitem__(self, url: str, data: dict) -> None:
        self._put(url, data)
        self._db.commit()

    def __len__(self) -> int:
        return self._db.execute("SELECT count(*) FROM answers").fetchone()[0]

    def close(self) -> None:
        self._db.close()

    def _put(self, url: str, data: dict) -> None:
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        self._db.execute("INSERT OR REPLACE INTO answers VALUES (?, ?)",
                         (url, zlib.compress(text.encode())))


def _entries(text: str):
    """The pairs of one large JSON object, one at a time. Parsing it whole would need
    several times its size in memory."""
    decoder = json.JSONDecoder()
    space = " \t\r\n"

    def skip(at: int) -> int:
        while at < len(text) and text[at] in space:
            at += 1
        return at

    at = skip(0)
    if text[at:at + 1] != "{":
        raise ValueError("the old file of saved answers is not a JSON object")
    at = skip(at + 1)
    while text[at:at + 1] != "}":
        key, at = decoder.raw_decode(text, at)
        at = skip(at)
        if text[at:at + 1] != ":":
            raise ValueError("the old file of saved answers is damaged")
        value, at = decoder.raw_decode(text, skip(at + 1))
        yield key, value
        at = skip(at)
        if text[at:at + 1] == ",":
            at = skip(at + 1)
        elif text[at:at + 1] != "}":
            raise ValueError("the old file of saved answers is damaged")
