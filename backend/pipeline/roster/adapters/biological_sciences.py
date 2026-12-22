"""UCI Charlie Dunlop School of Biological Sciences — all five departments.

Source: the JSON endpoint behind the school's own faculty directory page,
`/wp-json/ucibiosci/v1/faculty`. Each response carries a page of rendered HTML
cards in its `html` key, so this adapter parses HTML that arrives inside JSON.

Things found by reading real responses rather than by guessing:

1. The obvious endpoint is a dead end. `/wp/v2/ucibiosci_faculty` lists the same
   people but returns `acf: []`, with no email or title, and the individual
   profile pages don't show them either. Only the directory cards have both.
2. The email is read from the card's `data-email` attribute. The mailto link
   next to it is obfuscated with a random mix of HTML entities.
3. Some retired faculty are titled just "Professor", and only the card's type
   line says "Emeritus Faculty". That line is added to their title, because
   the title is the only field downstream code can recognise them by.
4. Department and research area use the same CSS class. Research lines are told
   apart by the `ucibiosci-faculty-research` block that contains them.
"""

from __future__ import annotations

import re
import sys
from html.parser import HTMLParser
from typing import Iterable

from ..fetch import FetchError, fetch_json
from ..models import Professor, find_uci_email, strip_tags

SCHOOL = "Biological Sciences"
ENDPOINT = "https://www.bio.uci.edu/wp-json/ucibiosci/v1/faculty"
SOURCE = "bio.uci.edu/wp-json/ucibiosci/faculty"

PER_PAGE = 100
MAX_PAGES = 25  # safety stop, same as paginate_wp

# "Joseph Arditti, PhD" / "George L. Hunt,Jr": left in place, the suffix would
# become the last name and a student's draft would open "Dear Professor PhD".
NAME_SUFFIX_RE = re.compile(r"\s*,\s*(?:Ph\.?\s?D|M\.?D|Jr|Sr|I{2,3})\.?$", re.IGNORECASE)

# Tags that never get a closing tag, so they must not affect nesting depth.
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
             "meta", "source", "track", "wbr"}


class _CardParser(HTMLParser):
    """Turn directory HTML into one dict of raw text fields per faculty card."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.cards: list[dict[str, str]] = []
        # One entry per open tag: the field its text belongs to, or None.
        self._stack: list[str | None] = []

    @staticmethod
    def _field_for(classes: list[str]) -> str | None:
        if "ucibiosci-faculty-research" in classes:
            return "research"
        if "ucibiosci-faculty-name" in classes:
            return "name"
        if "ucibiosci-faculty-type" in classes:
            return "type"
        if "ucibiosci-faculty-title" in classes:
            return "title"
        if "ucibiosci-faculty-line" in classes:
            return "department"
        return None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {k: v or "" for k, v in attrs}
        classes = attr.get("class", "").split()
        if tag == "article" and "ucibiosci-faculty-card" in classes:
            self.cards.append({})
            self._stack.clear()  # one card's broken markup can't skew the next
        if self.cards:
            card = self.cards[-1]
            if "ucibiosci-faculty-email" in classes:
                card.setdefault("email", attr.get("data-email", ""))
            if tag == "a" and self._current() == "name":
                card.setdefault("url", attr.get("href", ""))
        if tag not in VOID_TAGS:
            # The outermost field wins, so lines nested in the research block
            # are not mistaken for a department.
            self._stack.append(self._current() or self._field_for(classes))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        pass  # self-closing tags (img, svg path) hold nothing we read

    def handle_endtag(self, tag: str) -> None:
        if tag not in VOID_TAGS and self._stack:
            self._stack.pop()

    def handle_data(self, data: str) -> None:
        field = self._current()
        if self.cards and field:
            card = self.cards[-1]
            card[field] = card.get(field, "") + data

    def _current(self) -> str | None:
        return self._stack[-1] if self._stack else None


def _parse_cards(html: str) -> list[dict[str, str]]:
    parser = _CardParser()
    parser.feed(html)
    parser.close()
    return [{k: re.sub(r"\s+", " ", v).strip() for k, v in card.items()}
            for card in parser.cards]


def _name(raw: str) -> str:
    return NAME_SUFFIX_RE.sub("", strip_tags(raw).replace("\u2019", "'"))


def _title(card: dict[str, str]) -> str:
    title = card.get("title", "")
    if "emerit" in card.get("type", "").lower() and "emerit" not in title.lower():
        return "; ".join(p for p in (title, "Emeritus Faculty") if p)
    return title


def _departments(card: dict[str, str]) -> list[str]:
    """Cross-listed faculty come as "Developmental and Cell Biology / Systems
    Biology". The portal lists them alphabetically, so the order carries no
    meaning, but the roster holds one department per person."""
    return [d.strip() for d in card.get("department", "").split(" / ") if d.strip()]


def _professor(card: dict[str, str]) -> Professor | None:
    # "Previous Faculty" have left UCI and have no email. They are out of scope
    # in the same way staff are on the Physical Sciences portal.
    if "previous faculty" in card.get("type", "").lower():
        return None
    departments = _departments(card)
    return Professor(
        name=_name(card.get("name", "")),
        email=find_uci_email(card.get("email")),
        department=departments[0] if departments else "",
        school=SCHOOL,
        title=_title(card),
        profile_url=card.get("url", ""),
        source=SOURCE,
        extra={"departments": departments},
    )


def collect(use_cache: bool = True) -> Iterable[Professor]:
    found = seen = 0
    for page in range(1, MAX_PAGES + 1):
        url = (f"{ENDPOINT}?source=main&show_department=1"
               f"&per_page={PER_PAGE}&page={page}")
        data = fetch_json(url, use_cache=use_cache)
        cards = _parse_cards(data.get("html") or "") if isinstance(data, dict) else []
        if not cards:
            # Without this, a redesign would look like a school with no faculty.
            raise FetchError(f"{url} returned no faculty cards; the directory's "
                             f"format has probably changed.")
        found = data.get("found") or 0
        seen += len(cards)
        for card in cards:
            prof = _professor(card)
            if prof:
                yield prof
        if page >= (data.get("max_pages") or 1):
            break

    if seen != found:
        print(f"warning: {SCHOOL} directory reports {found} people but "
              f"{seen} were read.", file=sys.stderr)
