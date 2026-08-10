"""Portal reconnaissance — run this BEFORE writing an adapter.

The hard part of the roster stage is not parsing. It is finding out where a
given school actually keeps its faculty data, and specifically where it keeps
the email, which is the field most portals hide. This tool automates that
investigation and prints a verdict.

Usage:

    # Full investigation of a school portal
    python -m backend.pipeline.roster.probe https://bio.uci.edu

    # Dump one full record from a known endpoint, to find field names by eye
    python -m backend.pipeline.roster.probe --record https://bio.uci.edu/wp-json/wp/v2/person

    # Check a plain HTML directory page for harvestable emails
    python -m backend.pipeline.roster.probe --html https://www.ics.uci.edu/faculty/

The investigation ladder it walks, cheapest rung first:

  1. robots.txt          — are we even allowed here?
  2. /wp-json/wp/v2/types — does a JSON API exist, and what are the post types?
  3. sample record        — what shape is it, and is there an email in it?
  4. raw HTML             — server-rendered with emails, or a JS shell?
  5. embedded JSON        — __NEXT_DATA__ etc., often has everything anyway

A headless browser is the rung below all of these and is almost never needed.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any
from urllib.parse import urljoin, urlparse

from .fetch import FetchError, fetch_json, fetch_text
from .models import UCI_EMAIL_RE

# Post-type slugs that have turned out to hold people on UCI sites. The list is
# deliberately broad — a portal calling its faculty `fprofile` is exactly the
# kind of thing you would never guess, so we match loosely and let the human
# read the output.
PEOPLE_SLUG_HINTS = (
    "profile", "fprofile", "person", "people", "faculty", "directory",
    "staff", "member", "bio", "researcher", "employee",
)

# Field names that have held an email somewhere in a UCI WP payload.
EMAIL_KEY_HINTS = ("email", "mail", "cinfo", "contact", "address")


def _print_header(text: str) -> None:
    print(f"\n{'=' * 72}\n{text}\n{'=' * 72}")


def check_robots(base: str) -> None:
    _print_header("1. robots.txt")
    url = urljoin(base, "/robots.txt")
    try:
        body = fetch_text(url)
    except FetchError as exc:
        print(f"  could not read robots.txt ({exc})")
        return
    disallows = [ln.strip() for ln in body.splitlines()
                 if ln.strip().lower().startswith("disallow")]
    if not disallows:
        print("  no Disallow rules found")
    else:
        for line in disallows[:15]:
            print(f"  {line}")
        if len(disallows) > 15:
            print(f"  ... and {len(disallows) - 15} more")
    print("\n  Respect these. If a faculty path is disallowed, email the "
          "department for a roster instead of scraping it.")


def discover_post_types(base: str) -> list[str]:
    """List every WordPress custom post type, flagging people-ish ones.

    This is the single highest-value probe. A school labelled 'SPA/OTHER'
    from a crude homepage fetch is often plain WordPress with a custom post
    type nobody guessed — that is exactly what happened with ICS.
    """
    _print_header("2. WordPress post types")
    url = urljoin(base, "/wp-json/wp/v2/types")
    try:
        types = fetch_json(url)
    except FetchError as exc:
        print(f"  no WP types endpoint: {exc}")
        return []

    if not isinstance(types, dict):
        print(f"  unexpected response shape: {type(types).__name__}")
        return []

    candidates = []
    print(f"  {len(types)} post types exposed:\n")
    for slug, meta in sorted(types.items()):
        name = meta.get("name", "") if isinstance(meta, dict) else ""
        rest_base = meta.get("rest_base", slug) if isinstance(meta, dict) else slug
        looks_like_people = any(h in slug.lower() or h in str(name).lower()
                                for h in PEOPLE_SLUG_HINTS)
        marker = "  <-- PEOPLE?" if looks_like_people else ""
        print(f"    {slug:<28} {name:<28} rest_base={rest_base}{marker}")
        if looks_like_people:
            candidates.append(urljoin(base, f"/wp-json/wp/v2/{rest_base}"))

    if not candidates:
        print("\n  No obviously people-shaped post type. Check the full list "
              "above by eye anyway — the useful one may be named something "
              "opaque. Then fall back to the HTML probe.")
    return candidates


def _walk_for_emails(obj: Any, path: str = "") -> list[tuple[str, str]]:
    """Recursively find every UCI email in a JSON structure, with its key path.

    Returning the *path* is the point. Knowing an email exists is useless;
    knowing it lives at `acf.fprofile_cinfo.value` is what lets you write the
    adapter. Search decoded string values only, never a re-serialized dump —
    escaped newlines next to an address corrupt the match.
    """
    found: list[tuple[str, str]] = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            found.extend(_walk_for_emails(value, f"{path}.{key}" if path else key))
    elif isinstance(obj, list):
        for i, value in enumerate(obj[:5]):  # first few entries are representative
            found.extend(_walk_for_emails(value, f"{path}[{i}]"))
    elif isinstance(obj, str):
        for match in UCI_EMAIL_RE.findall(obj):
            found.append((path, match))
    return found


def _suggest_email_keys(obj: Any, path: str = "") -> list[str]:
    """Find fields whose *name* suggests contact info even if empty right now.

    A record for one professor may have a blank email while the field exists.
    Reporting the key means you can check a different record rather than
    concluding the portal has no emails at all.
    """
    hits: list[str] = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            here = f"{path}.{key}" if path else key
            if any(h in key.lower() for h in EMAIL_KEY_HINTS):
                preview = json.dumps(value)[:80] if value is not None else "null"
                hits.append(f"{here} = {preview}")
            hits.extend(_suggest_email_keys(value, here))
    elif isinstance(obj, list):
        for i, value in enumerate(obj[:3]):
            hits.extend(_suggest_email_keys(value, f"{path}[{i}]"))
    return hits


def inspect_endpoint(endpoint: str, *, full: bool = False) -> None:
    """Fetch one record from a collection and report where the email hides."""
    _print_header(f"3. Sample record from {endpoint}")
    joiner = "&" if "?" in endpoint else "?"
    try:
        rows = fetch_json(f"{endpoint}{joiner}per_page=3")
    except FetchError as exc:
        print(f"  unusable: {exc}")
        return

    if not isinstance(rows, list) or not rows:
        print("  endpoint returned no rows")
        return

    print(f"  endpoint works, returned {len(rows)} sample row(s)")
    record = rows[0]

    if full:
        print("\n--- FULL FIRST RECORD ---")
        print(json.dumps(record, indent=2)[:20000])
        print("--- END ---\n")
    else:
        print(f"  top-level keys: {', '.join(sorted(record.keys()))}")

    emails: list[tuple[str, str]] = []
    for row in rows:
        emails.extend(_walk_for_emails(row))

    if emails:
        print("\n  EMAILS FOUND — use these paths in your adapter:")
        seen = set()
        for key_path, addr in emails:
            if key_path in seen:
                continue
            seen.add(key_path)
            print(f"    {key_path}  ->  {addr}")
        print("\n  Read that specific field's value in the adapter. Do NOT "
              "regex over the whole record: escaped newlines beside an "
              "address corrupt the local part.")
    else:
        print("\n  NO EMAILS in the default payload. This is the common case.")
        hints = _suggest_email_keys(record)
        if hints:
            print("  Contact-ish fields that exist but were empty or non-email:")
            for hint in hints[:12]:
                print(f"    {hint}")
        print("\n  Options, in order of cost:")
        print("    a) Try ?_fields=acf or ?acf_format=standard — some sites")
        print("       omit ACF from the default response.")
        print("    b) Two-stage adapter: take `link` from each row and fetch")
        print("       the individual profile page, then regex the HTML.")
        print("       Costs one request per professor — cache aggressively.")
        print("    c) The email may genuinely not be public. Check the")
        print("       department's own directory page separately.")

    link = record.get("link")
    if link:
        print(f"\n  Sample profile URL (for a two-stage adapter): {link}")


def probe_html(url: str) -> None:
    """Decide whether a page is server-rendered, and whether it leaks emails."""
    _print_header(f"4. Raw HTML at {url}")
    try:
        body = fetch_text(url)
    except FetchError as exc:
        print(f"  could not fetch: {exc}")
        return

    print(f"  {len(body):,} bytes returned")

    emails = sorted(set(UCI_EMAIL_RE.findall(body)))
    if emails:
        print(f"\n  {len(emails)} UCI email(s) present in the raw HTML — this "
              f"page is server-rendered and parseable:")
        for addr in emails[:10]:
            print(f"    {addr}")
        if len(emails) > 10:
            print(f"    ... and {len(emails) - 10} more")
    else:
        print("\n  No emails in the raw HTML.")

    # Mailto links are often obfuscated but survive as data attributes.
    mailtos = set(re.findall(r'mailto:([^"\'>\s]+)', body))
    if mailtos:
        print(f"  mailto: links found: {list(mailtos)[:5]}")

    _detect_embedded_json(body)


def _detect_embedded_json(body: str) -> None:
    """Client-rendered pages usually ship their data as inline JSON anyway."""
    print("\n  Rendering check:")
    signals = {
        "__NEXT_DATA__": "Next.js — the full dataset is usually in this blob",
        "window.__NUXT__": "Nuxt — same idea",
        "__APOLLO_STATE__": "Apollo GraphQL cache — data is in here",
        "wp-json": "WordPress REST API is referenced on the page",
        "/graphql": "GraphQL endpoint — query it directly",
    }
    hit = False
    for needle, meaning in signals.items():
        if needle in body:
            print(f"    found {needle}: {meaning}")
            hit = True

    if re.search(r'<div id="(root|app|__next)"[^>]*>\s*</div>', body):
        print("    empty mount div: page is client-rendered")
        hit = True

    if not hit:
        print("    no SPA markers — looks like ordinary server-rendered HTML")

    print("\n  If this is client-rendered: open the page in Chrome, DevTools ->")
    print("  Network -> filter XHR, reload, and copy the URL the page itself")
    print("  calls for its data. That endpoint is public and returns clean JSON.")
    print("  Reach for a headless browser only if that turns up nothing.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Investigate a UCI school portal before writing its adapter.",
    )
    parser.add_argument("url", help="School base URL, or an endpoint with --record/--html")
    parser.add_argument("--record", action="store_true",
                        help="Treat URL as a REST collection and dump one full record")
    parser.add_argument("--html", action="store_true",
                        help="Treat URL as an HTML page and check for emails/SPA markers")
    parser.add_argument("--no-cache", action="store_true",
                        help="Bypass the disk cache (use when a portal has changed)")
    args = parser.parse_args()

    if args.no_cache:
        import backend.pipeline.roster.fetch as fetch_mod  # noqa: PLC0415
        original = fetch_mod.fetch_text

        def uncached(url: str, **kwargs):
            kwargs["use_cache"] = False
            return original(url, **kwargs)

        fetch_mod.fetch_text = uncached  # type: ignore[assignment]

    if args.record:
        inspect_endpoint(args.url, full=True)
        return
    if args.html:
        probe_html(args.url)
        return

    base = f"{urlparse(args.url).scheme}://{urlparse(args.url).netloc}"
    print(f"Investigating {base}")
    check_robots(base)
    candidates = discover_post_types(base)
    for endpoint in candidates[:4]:
        inspect_endpoint(endpoint)
    if not candidates:
        probe_html(args.url)

    _print_header("Next step")
    print("  Once you know the endpoint and the email's key path, write")
    print("  adapters/<school>.py with a collect() that yields Professor")
    print("  objects, then register it in adapters/__init__.py.")
    print("  Use adapters/physical_sciences.py as the reference.")


if __name__ == "__main__":
    main()
