"""Words with a close meaning, so "melt" can find a paper about "melting".

The file is made by build_related_words.py. Reading it needs no packages, no
network and no model.
"""

from __future__ import annotations

import gzip
from pathlib import Path

PATH = Path(__file__).with_name("related_words.txt.gz")


def load_related(path: Path = PATH) -> dict[str, str]:
    """Each word's line of related words, still as text to keep start-up quick."""
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return dict(line.rstrip("\n").split(" ", 1) for line in fh)


def related_words(table: dict[str, str], word: str) -> list[tuple[str, float]]:
    """(related word, similarity from 0 to 1), closest first."""
    pairs = (entry.rsplit(":", 1) for entry in table.get(word, "").split())
    return [(other, int(percent) / 100) for other, percent in pairs]
