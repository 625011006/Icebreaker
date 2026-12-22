"""Adapter registry — one entry per UCI school portal.

Adding a school is a two-step process, and the order matters:

  1. Run the recon tool against the portal first:
         python -m backend.pipeline.roster.probe https://bio.uci.edu
     It prints the available post types, a sample record, and where (if
     anywhere) email addresses appear. Do not skip this. Every WordPress
     site names its ACF fields differently, and an adapter written from a
     guess returns zero rows while looking perfectly correct.

  2. Write `adapters/<school>.py` exposing `collect(use_cache=True)` that
     yields `Professor` objects, then register it below.

Adapters report what the portal says. They do not filter for quality or
validate emails — the runner does that, so the rules live in one place and
can change without re-scraping.

See data/portal_catalogue.md for the status of every school.
"""

from __future__ import annotations

from typing import Callable, Iterable

from ..models import Professor
from . import biological_sciences, catalogue, physical_sciences

# name -> zero-arg-ish collector. Keep the key stable; it is written into the
# per-adapter coverage report and is how you tell which portal regressed.
ADAPTERS: dict[str, Callable[..., Iterable[Professor]]] = {
    "physical_sciences": physical_sciences.collect,
    "bio_sci": biological_sciences.collect,
    # Read from UCI-wide sources, not from a site of their own: see catalogue.py.
    "ics": catalogue.collector(catalogue.ICS),
    "engineering": catalogue.collector(catalogue.ENGINEERING),
    "social_sciences": catalogue.collector(catalogue.SOCIAL_SCIENCES),
    "business": catalogue.collector(catalogue.BUSINESS),
    "social_ecology": catalogue.collector(catalogue.SOCIAL_ECOLOGY),
    "education": catalogue.collector(catalogue.EDUCATION),
    "public_health": catalogue.collector(catalogue.PUBLIC_HEALTH),
    "pharmacy": catalogue.collector(catalogue.PHARMACY),
    "nursing": catalogue.collector(catalogue.NURSING),
    "medicine": catalogue.collector(catalogue.MEDICINE),
    "humanities": catalogue.collector(catalogue.HUMANITIES),
    "arts": catalogue.collector(catalogue.ARTS),
    "law": catalogue.collector(catalogue.LAW),
}

__all__ = ["ADAPTERS"]
