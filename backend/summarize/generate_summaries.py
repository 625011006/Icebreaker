#!/usr/bin/env python3
"""Generate grounded research summaries with Claude Haiku.

Input : data/professors_enriched.json  (roster + resolved OpenAlex notable paper)
Output: data/professors_summarized.json (adds a `summary` object per professor)

For each high-confidence professor we send Claude Haiku ONLY their name, department,
and the one real notable paper (title + abstract) and ask for:
  - a short readable research summary,
  - the one notable finding from that paper,
  - a specific question a student could actually ask.

Anti-hallucination is the whole point of this step, so it is enforced three ways:
  1. The model is told to use ONLY the provided abstract and to invent nothing.
  2. Structured output (output_config.format) guarantees a parseable shape and a
     `groundable` flag the model sets false when the abstract is too thin.
  3. We only feed professors who already have a real, abstract-backed notable
     paper (confidence == "high") - never a name alone.

Cost: one short Haiku call per professor, run once and cached to the output file.
Re-running skips professors already summarized (resume-friendly, avoids re-billing).
Pass a number to summarize only that many, e.g. `generate_summaries.py 5`.

Needs ANTHROPIC_API_KEY in the environment or in .env.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import anthropic

MODEL = "claude-haiku-4-5"
ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
IN = DATA / "professors_enriched.json"
OUT = DATA / "professors_summarized.json"

SYSTEM = (
    "You write concise, accurate research summaries for UCI undergraduates who want "
    "to email a professor about research. You are given a professor's name, department, "
    "and exactly ONE real paper (title + abstract). Use ONLY that information. Do not "
    "invent methods, findings, applications, or claims that are not in the abstract. "
    "If the abstract is too short or vague to support a specific summary, set "
    "groundable to false and keep the other fields brief and hedged. Write for a "
    "smart student who is not yet an expert."
)

# Structured output: guarantees a parseable JSON object with exactly these fields.
SCHEMA = {
    "type": "object",
    "properties": {
        "research_summary": {
            "type": "string",
            "description": "2-3 sentences on what this professor researches, grounded in the paper and department.",
        },
        "notable_finding": {
            "type": "string",
            "description": "One sentence: the specific interesting claim or result from this paper.",
        },
        "suggested_question": {
            "type": "string",
            "description": "One specific, substantive question a student could ask, derivable from the abstract.",
        },
        "groundable": {
            "type": "boolean",
            "description": "False if the abstract is too thin to support a specific, accurate summary.",
        },
    },
    "required": ["research_summary", "notable_finding", "suggested_question", "groundable"],
    "additionalProperties": False,
}


def load_api_key(env: Path = ROOT / ".env") -> str | None:
    """The key from the environment, else from .env. None leaves it to the SDK,
    which can also use an `ant auth login` sign-in."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return os.environ["ANTHROPIC_API_KEY"].strip()
    if env.exists():
        for line in env.read_text().splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "ANTHROPIC_API_KEY":
                return value.strip().strip("\"'") or None
    return None


def build_prompt(prof: dict) -> str:
    n = prof["notable"]
    return (
        f"Professor: {prof['name']}\n"
        f"Department: {prof.get('department', 'unknown')}\n\n"
        f"Paper title: {n['title']}\n"
        f"Year: {n.get('year', '')}\n"
        f"Abstract: {n.get('abstract', '')}\n\n"
        "Produce the research summary, notable finding, and one specific question a "
        "student could ask about this paper."
    )


def main() -> None:
    client = anthropic.Anthropic(api_key=load_api_key())
    profs = json.loads(IN.read_text())

    # Resume: keep any summaries already written so re-runs don't re-bill.
    done = {}
    if OUT.exists():
        for r in json.loads(OUT.read_text()):
            if r.get("summary"):
                done[r["name"]] = r["summary"]

    limit = int(sys.argv[1]) if len(sys.argv) > 1 else len(profs)
    processed = 0
    tokens_in = tokens_out = 0
    for prof in profs:
        # Only summarize high-confidence professors that have a groundable paper.
        if prof.get("confidence") != "high" or not (prof.get("notable") or {}).get("abstract"):
            prof["summary"] = None
            continue
        if prof["name"] in done:
            prof["summary"] = done[prof["name"]]
            continue
        if processed >= limit:
            prof["summary"] = None
            continue

        try:
            resp = client.messages.create(
                model=MODEL,
                max_tokens=500,
                system=SYSTEM,
                output_config={"format": {"type": "json_schema", "schema": SCHEMA}},
                messages=[{"role": "user", "content": build_prompt(prof)}],
            )
            tokens_in += resp.usage.input_tokens
            tokens_out += resp.usage.output_tokens
            text = next(b.text for b in resp.content if b.type == "text")
            summary = json.loads(text)
            summary["_source_paper"] = prof["notable"]["title"]  # provenance
            summary["_source_doi"] = prof["notable"].get("doi")
            prof["summary"] = summary
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
            # Every other call would fail the same way, so stop before writing.
            sys.exit(f"Anthropic rejected the API key. Check ANTHROPIC_API_KEY in .env. ({exc})")
        except Exception as exc:
            print(f"  [{prof['name']}] failed: {exc}", file=sys.stderr)
            prof["summary"] = None
            continue

        processed += 1
        if processed % 10 == 0:
            print(f"  ...{processed} summarized", file=sys.stderr)
            OUT.write_text(json.dumps(profs, indent=2))  # checkpoint
        time.sleep(0.1)

    OUT.write_text(json.dumps(profs, indent=2))
    have = sum(1 for p in profs if p.get("summary"))
    flagged = sum(1 for p in profs if (p.get("summary") or {}).get("groundable") is False)
    print(f"\nWrote {OUT} - {have} summaries ({flagged} flagged not-groundable)", file=sys.stderr)
    print(f"This run used {tokens_in} input and {tokens_out} output tokens.", file=sys.stderr)


if __name__ == "__main__":
    main()
