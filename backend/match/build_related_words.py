"""Rebuild related_words.txt.gz, the word list behind matching by meaning.

    pip install spacy wordfreq
    python3 -m spacy download en_core_web_lg
    python3 -m backend.match.build_related_words

Only needed to change the list. The website reads the finished file and needs
none of these packages. It takes about a minute, and the model is a 400 MB download.

Word vectors place words that turn up in the same contexts close together. For
each common English word, and each word in the downloaded papers, the file keeps
the closest others. The vectors are Explosion's, released under CC0.
"""

from __future__ import annotations

import gzip
from collections import Counter

import numpy as np
import spacy
import wordfreq
from spacy.lang.en.stop_words import STOP_WORDS

from .engine import load_professors, words
from .profile import build_documents
from .related import PATH

COMMON = 50_000  # most common English words to cover, whatever the papers say
CLOSE = 0.75  # cosine similarity. Looser lists lost more searches than they won
KEEP = 25  # neighbours per word


def vocabulary() -> list[str]:
    """Words worth covering.

    Leaves out ones that appear once in the papers, mostly typos, and everyday ones
    like "make" and "much", whose neighbours say nothing about a topic.
    """
    counts = Counter(w for prof in load_professors()
                     for text, _ in build_documents(prof) for w in words(text))
    common = {w for entry in wordfreq.top_n_list("en", COMMON) for w in words(entry)}
    found = common | {w for w, n in counts.items() if n > 1}
    return sorted(w for w in found - STOP_WORDS if len(w) > 2 and not w.isdigit())


def main() -> None:
    vocab = spacy.load("en_core_web_lg").vocab
    known = [w for w in vocabulary() if vocab.has_vector(w) and vocab[w].vector_norm]
    vectors = np.array([vocab[w].vector / vocab[w].vector_norm for w in known])
    lines = []
    for start in range(0, len(known), 1000):
        for row, sims in enumerate(vectors[start:start + 1000] @ vectors.T, start):
            sims[row] = 0
            near = [i for i in np.argsort(-sims)[:KEEP] if sims[i] >= CLOSE]
            if near:
                lines.append(known[row] + "".join(
                    f" {known[i]}:{sims[i] * 100:.0f}" for i in near))
    # No timestamp inside, so the same input always gives the same file.
    with PATH.open("wb") as raw, gzip.GzipFile("", "wb", fileobj=raw, mtime=0) as fh:
        fh.write(("\n".join(lines) + "\n").encode())
    print(f"{len(lines)} words, {PATH.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
