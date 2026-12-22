"""Polite, cached HTTP layer shared by every adapter.

Three things this exists to guarantee:

1. **Caching.** The roster changes on the order of months. Re-running the
   pipeline while you debug a parser must not re-hit the university. Every
   response is cached to disk by URL hash; a cached re-run makes zero
   network requests. This is also what makes it safe to iterate on ICS,
   which returns "Access Restricted" when hit repeatedly.

2. **Rate limiting.** A fixed minimum delay between requests to the same
   host. Two-stage adapters (list endpoint, then one fetch per profile)
   generate hundreds of requests; without this they look like an attack.

3. **curl instead of urllib.** The macOS system Python fails TLS
   verification against some campus certs. curl works, is everywhere, and
   this keeps the team from debugging SSL when they should be debugging
   parsers.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

# How we introduce ourselves to a site. Generic on purpose: no person's name or
# address goes to the sites we read.
USER_AGENT = "student-project-faculty-reader/0.1 (low request rate)"

CACHE_DIR = Path(__file__).resolve().parents[3] / ".cache" / "roster"
DEFAULT_TIMEOUT = 30
MIN_SECONDS_BETWEEN_REQUESTS = 1.5

_last_request_at: dict[str, float] = {}


class FetchError(RuntimeError):
    """Raised when a URL could not be retrieved. Adapters let this propagate;
    the runner catches per-adapter so one dead portal doesn't kill the run."""


class PortalRefused(FetchError):
    """The site said no (403, 429 or a block page), so stop asking it."""


def _cache_path(url: str) -> Path:
    digest = hashlib.sha256(url.encode()).hexdigest()[:20]
    host = urlparse(url).netloc.replace(":", "_") or "unknown"
    return CACHE_DIR / host / f"{digest}.txt"


def _throttle(url: str) -> None:
    host = urlparse(url).netloc
    last = _last_request_at.get(host)
    if last is not None:
        wait = MIN_SECONDS_BETWEEN_REQUESTS - (time.monotonic() - last)
        if wait > 0:
            time.sleep(wait)
    _last_request_at[host] = time.monotonic()


def fetch_text(
    url: str,
    *,
    accept: str = "text/html",
    use_cache: bool = True,
    timeout: int = DEFAULT_TIMEOUT,
) -> str:
    """GET a URL as text, going through the disk cache when possible."""
    path = _cache_path(url)
    if use_cache and path.exists():
        return path.read_text()

    _throttle(url)
    proc = subprocess.run(
        [
            "curl", "-sS", "--location",
            "--max-time", str(timeout),
            "-A", USER_AGENT,
            "-H", f"Accept: {accept}",
            "-w", "\n__HTTP_STATUS__:%{http_code}",
            url,
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise FetchError(f"curl failed for {url}: {proc.stderr.strip()}")

    body, _, status_line = proc.stdout.rpartition("\n__HTTP_STATUS__:")
    status = status_line.strip()

    # A portal that is rate-limiting or blocking us is a signal to respect,
    # not an error to retry through. Surface it loudly.
    if status in {"403", "429"}:
        raise PortalRefused(
            f"{url} returned HTTP {status} — the portal is refusing automated "
            f"requests. Slow down, or contact the department for a roster."
        )
    if status.startswith("5"):
        raise FetchError(f"{url} returned HTTP {status} (server error)")
    if status == "404":
        raise FetchError(f"{url} returned HTTP 404 (endpoint does not exist)")

    # Some portals return a 200 page whose body is an interstitial block page.
    if "access restricted" in body[:2000].lower():
        raise PortalRefused(
            f"{url} returned an 'Access Restricted' interstitial despite HTTP "
            f"{status}. Treat this portal as bot-restricted."
        )

    if use_cache:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
    return body


def fetch_json(url: str, *, use_cache: bool = True, timeout: int = DEFAULT_TIMEOUT) -> Any:
    """GET a URL and parse it as JSON, with a readable error on HTML responses."""
    body = fetch_text(url, accept="application/json", use_cache=use_cache, timeout=timeout)
    try:
        return json.loads(body)
    except json.JSONDecodeError as exc:
        preview = body.strip()[:160].replace("\n", " ")
        raise FetchError(
            f"{url} did not return JSON (got {preview!r}...). "
            f"This usually means the endpoint doesn't exist and the site served "
            f"its HTML 404 page with a 200 status."
        ) from exc


def paginate_wp(
    base_url: str,
    *,
    per_page: int = 100,
    max_pages: int = 25,
    use_cache: bool = True,
) -> list[dict]:
    """Walk a WordPress REST collection until it stops returning rows.

    WP returns a plain JSON array and an empty array past the end, so we stop
    on the first empty page. `max_pages` is a safety stop: a misbehaving
    endpoint that ignores `page` would otherwise loop forever.
    """
    joiner = "&" if "?" in base_url else "?"
    out: list[dict] = []
    for page in range(1, max_pages + 1):
        url = f"{base_url}{joiner}per_page={per_page}&page={page}"
        try:
            rows = fetch_json(url, use_cache=use_cache)
        except FetchError as exc:
            # WP returns 400 past the last page on some configurations.
            if page > 1 and ("400" in str(exc) or "rest_post_invalid_page_number" in str(exc)):
                break
            raise
        if not isinstance(rows, list) or not rows:
            break
        out.extend(r for r in rows if isinstance(r, dict))
        if len(rows) < per_page:
            break  # short page means we've reached the end
    else:
        print(
            f"warning: hit max_pages={max_pages} on {base_url}; "
            f"there may be more records.",
            file=sys.stderr,
        )
    return out


def clear_cache() -> int:
    """Delete every cached response. Returns how many files were removed."""
    if not CACHE_DIR.exists():
        return 0
    files = list(CACHE_DIR.rglob("*.txt"))
    for f in files:
        f.unlink()
    return len(files)
