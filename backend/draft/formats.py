"""The email formats in formats.txt, which explains how to write one.

    from backend.draft.formats import FORMATS
    FORMATS[0].fill(slots, about_paper=True)  # -> (subject, body)

They are written once and stored here, so picking one is free. No AI is called.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

SLOT = re.compile(r"\{(\w+)\}")


@dataclass(frozen=True)
class Format:
    name: str
    good_for: str       # when to use it, to follow "Good for"
    subject: str        # when a paper matches
    plain_subject: str  # when none does
    lines: tuple[str, ...]

    def template(self, about_paper: bool) -> tuple[str, str]:
        """(subject, body) before the {slots} are filled in."""
        use, skip = ("paper> ", "website> ") if about_paper else ("website> ", "paper> ")
        body = "\n".join(line.removeprefix(use) for line in self.lines
                         if not line.startswith(skip))
        # A line that was left out can leave two empty lines behind.
        body = re.sub(r"\n{3,}", "\n\n", body).strip()
        return self.subject if about_paper else self.plain_subject, body

    def fill(self, slots: dict[str, str], about_paper: bool) -> tuple[str, str]:
        # One pass, so that a "{topic}" inside a paper's title stays as it is.
        subject, body = (SLOT.sub(lambda slot: slots[slot[1]], text)
                         for text in self.template(about_paper))
        return subject, body


def read_formats(text: str) -> list[Format]:
    formats = []
    for block in re.split(r"^=== ", text, flags=re.MULTILINE)[1:]:
        name, good_for, subject, plain, *lines = block.strip().split("\n")
        formats.append(Format(name.strip(), good_for.removeprefix("good for: "),
                              subject.removeprefix("subject: "),
                              plain.removeprefix("subject2: "), tuple(lines)))
    return formats


FORMATS = read_formats(Path(__file__).with_name("formats.txt").read_text(encoding="utf-8"))
