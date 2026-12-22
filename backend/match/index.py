"""Where each term appears in the papers.

The website uses a DiskIndex: one file, data/search.db, made from the professor data by
build_index.py. It is ready at once, and papers stay on disk until a page needs them, so
memory stays small however many professors there are. MemoryIndex does the same without
a file. It makes that file, and serves the tests and the command line tools.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import weakref
import zlib
from array import array
from collections.abc import Sequence
from pathlib import Path

from .profile import build_documents, document_text
from .text import count_terms, tokenize


# What every paper has, so that it takes up no space in each.
COMMON = (b'{"title": "", "year": 2025, "doi": "https://doi.org/10.10", "cited_by": 1, "topics": '
          b'["Research", "Studies and Applications"], "abstract": " we show that the results of '
          b'this study suggest ", "byline": "", "uci_byline": true, "author_count": 10, '
          b'"led_by_professor": false}')


def pack(data: bytes) -> bytes:
    press = zlib.compressobj(9, zdict=COMMON, wbits=-15)
    return press.compress(data) + press.flush()


def unpack(data: bytes) -> bytes:
    return zlib.decompressobj(wbits=-15, zdict=COMMON).decompress(data)


class MemoryIndex:
    def __init__(self, professors: list[dict]):
        self.professors = professors
        self.owners = array("I")  # each document's place in `professors`
        self.lengths = array("I")  # in words
        self.docs: list[dict | None] = []  # each document's paper
        self.texts: list[str] = []  # each document's words in order, to find phrases
        self.terms: dict[str, dict[int, int]] = {}  # term -> doc number -> count
        for place, prof in enumerate(professors):
            for text, paper in build_documents(prof):
                tokens = tokenize(text)
                for term, n in count_terms(tokens).items():
                    self.terms.setdefault(term, {})[len(self.docs)] = n
                self.owners.append(place)
                self.lengths.append(len(tokens))
                self.docs.append(paper)
                self.texts.append(f" {' '.join(tokens)} ")

    def __contains__(self, term: str) -> bool:
        return term in self.terms

    def postings(self, term: str) -> dict[int, int]:
        """How often each document has the term. Leaves out those without it."""
        return self.terms.get(term, {})

    def has_phrase(self, tokens: list[str]) -> bool:
        """Whether a paper uses these words as a phrase, as with "stock market"."""
        phrase = f" {' '.join(tokens)} "
        return len(tokens) > 1 and any(phrase in text for text in self.texts)

    def papers(self, docs: list[int]) -> Sequence[dict]:
        return [self.docs[doc] for doc in docs if self.docs[doc]]

    def with_papers(self) -> int:
        """How many professors have a paper that can be matched."""
        return len({owner for owner, paper in zip(self.owners, self.docs) if paper})

    def save(self, path: Path, made_from: dict) -> None:
        """Write it for DiskIndex. `made_from` is kept as is."""
        db = sqlite3.connect(path)
        db.executescript("""
            pragma journal_mode = off;
            pragma synchronous = off;
            create table info (name text primary key, value) without rowid;
            create table professors (place integer primary key, data text);
            create table papers (doc integer primary key, data blob);
            create table terms (term text primary key, docs blob, counts blob);
        """)
        db.executemany("insert into info values (?, ?)", [
            ("made_from", json.dumps(made_from)),
            ("owners", self.owners.tobytes()),
            ("lengths", self.lengths.tobytes()),
            ("has_paper", bytes(paper is not None for paper in self.docs))])
        db.executemany("insert into professors values (?, ?)", (
            # The papers have their own table, and the notable one is among them.
            (place, json.dumps({k: v for k, v in prof.items()
                                if k not in ("papers", "notable")}))
            for place, prof in enumerate(self.professors)))
        db.executemany("insert into papers values (?, ?)", (
            (doc, pack(json.dumps(paper).encode()))
            for doc, paper in enumerate(self.docs) if paper))
        db.executemany("insert into terms values (?, ?, ?)", (
            (term, pack(array("I", docs).tobytes()), pack(array("H", docs.values()).tobytes()))
            for term, docs in sorted(self.terms.items())))
        db.commit()
        db.close()


class DiskIndex:
    """The same answers as the MemoryIndex that saved the file."""

    def __init__(self, path: Path):
        # Many requests share the connection, one at a time. The file never changes: a
        # newer one takes its place. Saying so lets it be read where nothing can be written.
        self.lock = threading.Lock()
        self.db = sqlite3.connect(f"{path.resolve().as_uri()}?immutable=1", uri=True,
                                  check_same_thread=False)
        weakref.finalize(self, self.db.close)
        info = dict(self._rows("select name, value from info"))
        self.made_from = json.loads(info["made_from"])
        self.owners = array("I", info["owners"])
        self.lengths = array("I", info["lengths"])
        self.has_paper = info["has_paper"]
        docs: dict[int, list[int]] = {}
        for doc, owner in enumerate(self.owners):
            docs.setdefault(owner, []).append(doc)
        self.professors = [
            {**json.loads(data), "papers": self.papers(docs[place])}
            for place, data in self._rows("select place, data from professors order by place")]

    def _rows(self, query: str, *values) -> list[tuple]:
        with self.lock:
            return self.db.execute(query, values).fetchall()

    def __contains__(self, term: str) -> bool:
        return bool(self._rows("select 1 from terms where term = ?", term))

    def postings(self, term: str) -> dict[int, int]:
        for docs, counts in self._rows("select docs, counts from terms where term = ?", term):
            return dict(zip(array("I", unpack(docs)), array("H", unpack(counts))))
        return {}

    def has_phrase(self, tokens: list[str]) -> bool:
        if len(tokens) < 2:
            return False
        first, *others = sorted((self.postings(t) for t in set(tokens)), key=len)
        phrase = f" {' '.join(tokens)} "
        return any(phrase in f" {' '.join(tokenize(self.text(doc)))} "
                   for doc in first if all(doc in docs for docs in others))

    def text(self, doc: int) -> str:
        paper = self.paper(doc) if self.has_paper[doc] else None
        return document_text(self.professors[self.owners[doc]], paper)

    def papers(self, docs: list[int]) -> Sequence[dict]:
        return PapersOnDisk(self, array("I", (doc for doc in docs if self.has_paper[doc])))

    def paper(self, doc: int) -> dict:
        [[data]] = self._rows("select data from papers where doc = ?", doc)
        return json.loads(unpack(data))

    def with_papers(self) -> int:
        return sum(len(prof["papers"]) > 0 for prof in self.professors)


class PapersOnDisk(Sequence):
    """A list of papers, each read when it is asked for."""

    def __init__(self, index: DiskIndex, docs: array):
        self.index, self.docs = index, docs

    def __len__(self) -> int:
        return len(self.docs)

    def __getitem__(self, i: int) -> dict:
        return self.index.paper(self.docs[i])
