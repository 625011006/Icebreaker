"""Make data/search.db, the file the website searches in.

    python3 -m backend.match.build_index

The website runs this by itself when the professor data has changed. It needs far more
memory than searching does, so it always runs as a program of its own.
"""

from __future__ import annotations

import hashlib
import sqlite3
import subprocess
import sys
from pathlib import Path

from .engine import DATA, SOURCES, load_professors, source_file
from .index import DiskIndex, MemoryIndex

NAME = "search.db"


def _code() -> str:
    """Changes when the code that decides what goes into the file does."""
    parts = (Path(__file__).with_name(name).read_bytes()
             for name in ("text.py", "profile.py", "index.py"))
    return hashlib.sha256(b"".join(parts)).hexdigest()


def wanted(data: Path = DATA) -> dict:
    """What an up-to-date file is made from."""
    path = source_file(data)
    if not path.exists():
        return {}
    stat = path.stat()
    return {"file": path.name, "size": stat.st_size, "time": stat.st_mtime_ns,
            "code": _code()}


def build(data: Path = DATA) -> None:
    made_from = wanted(data)  # first, so a change while reading is noticed next time
    unfinished = data / f"{NAME}.new"
    unfinished.unlink(missing_ok=True)
    MemoryIndex(load_professors(data)).save(unfinished, made_from)
    unfinished.replace(data / NAME)


def open_index(data: Path = DATA) -> DiskIndex:
    """The index for a data folder, made again first if the data has changed.

    A server may have the file without the large JSON files behind it. It is then used
    as it is, and not replaced by one made from the bare roster. Raises ValueError if
    the data can't be read, for example because a script is still writing it.
    """
    want, index = wanted(data), None
    try:
        index = DiskIndex(data / NAME)
        have = index.made_from
        if have == want or not want or (
                SOURCES.index(have["file"]) < SOURCES.index(want["file"])):
            return index
    except (sqlite3.Error, KeyError, ValueError):
        pass  # missing, damaged, or from an older version
    done = subprocess.run([sys.executable, "-m", "backend.match.build_index", str(data)],
                          cwd=Path(__file__).resolve().parents[2],
                          capture_output=True, text=True)
    if done.returncode:
        raise ValueError(f"Couldn't make {NAME}: {done.stderr.strip()[-500:]}")
    return DiskIndex(data / NAME)


if __name__ == "__main__":
    build(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else DATA)
