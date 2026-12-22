#!/usr/bin/env python3
"""Generate grounded research summaries with Claude Sonnet.

Input : data/professors_enriched.json  (roster + resolved OpenAlex notable paper)
Output: data/professors_summarized.json (adds a `summary` object per professor)

For each high-confidence professor we send Claude ONLY their name, department,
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

Why Sonnet and not Haiku: in a trial on 8 professors, Haiku 4.5 still turned
"suggests" into "because" with the rules below, and Sonnet 5.6 did not. A student
would repeat such a mistake to the professor who wrote the paper.

Cost: about $0.003 per professor. The requests go out as one Message Batch, which is
half price but not instant: usually minutes, at most 24 hours. Re-running skips
professors already summarized from the same abstract, so they are not billed twice.

    python3 backend/summarize/generate_summaries.py              # everyone missing
    python3 backend/summarize/generate_summaries.py 5            # at most 5
    python3 backend/summarize/generate_summaries.py --batch ID   # collect a batch
                                                                 # after an interruption

Needs ANTHROPIC_API_KEY in the environment or in .env, or an Anthropic sign-in:
    ANTHROPIC_AUTH_TOKEN="$(ant auth print-credentials --access-token)" python3 ...
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

import anthropic

MODEL = "claude-sonnet-5-6"
MAX_TOKENS = 4000  # includes the model's thinking
POLL_SECONDS = 15
ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
IN = DATA / "professors_enriched.json"
OUT = DATA / "professors_summarized.json"

SYSTEM = """\
You write concise, accurate research summaries for UCI undergraduates who want to
email a professor about research. You are given a professor's name, department, and
exactly ONE real paper (title + abstract, which may be cut off at the end). The
professor will read what the student writes, so one wrong detail is worse than a
vague one.

Rules:
- Use ONLY the title and abstract. Do not add methods, causes, applications, trends
  or background facts from elsewhere, including inside the question.
- Keep the abstract's strength of claim. 'Suggests' stays 'suggests'; 'lower
  accuracy' does not become 'fails'.
- Keep the order and conditions of events: which step, compound or group a result
  belongs to.
- Describe this one paper as recent work, not as everything the professor does.
- The question must not assume anything the abstract does not state, and must not
  ask what the abstract already answers.
- Set groundable to false when the abstract does not state a specific result, and
  keep the other fields brief.
- Write for a smart student who is not yet an expert."""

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
    which also accepts ANTHROPIC_AUTH_TOKEN."""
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


def request_params(prof: dict) -> dict:
    return {
        "model": MODEL,
        "max_tokens": MAX_TOKENS,
        "system": SYSTEM,
        "output_config": {"effort": "low",
                          "format": {"type": "json_schema", "schema": SCHEMA}},
        "messages": [{"role": "user", "content": build_prompt(prof)}],
    }


def custom_id(prof: dict) -> str:
    """A stable batch id. Batch ids allow only letters, digits, - and _."""
    return re.sub(r"[^A-Za-z0-9_-]", "_", prof["email"])[:64]


def can_summarize(prof: dict) -> bool:
    return prof.get("confidence") == "high" and bool((prof.get("notable") or {}).get("abstract"))


def source(prof: dict) -> tuple:
    """What a summary is based on. If any of it changes, the summary is redone."""
    notable = prof.get("notable") or {}
    return prof["email"], notable.get("title"), notable.get("abstract")


def previous_summaries() -> dict[tuple, dict]:
    if not OUT.exists():
        return {}
    return {source(r): r["summary"] for r in json.loads(OUT.read_text()) if r.get("summary")}


def collect(client: anthropic.Anthropic, batch_id: str, by_id: dict[str, dict]) -> None:
    """Wait for the batch, then attach each summary to its professor."""
    while client.messages.batches.retrieve(batch_id).processing_status != "ended":
        time.sleep(POLL_SECONDS)
    tokens_in = tokens_out = 0
    for item in client.messages.batches.results(batch_id):
        prof = by_id[item.custom_id]
        if item.result.type != "succeeded":
            print(f"  [{prof['name']}] {item.result.type}", file=sys.stderr)
            continue
        message = item.result.message
        tokens_in += message.usage.input_tokens
        tokens_out += message.usage.output_tokens
        if message.stop_reason != "end_turn":  # refused, cut off or off-schema
            print(f"  [{prof['name']}] stopped: {message.stop_reason}", file=sys.stderr)
            continue
        summary = json.loads(next(b.text for b in message.content if b.type == "text"))
        summary["_source_paper"] = prof["notable"]["title"]  # provenance
        summary["_source_doi"] = prof["notable"].get("doi")
        prof["summary"] = summary
    print(f"This batch used {tokens_in} input and {tokens_out} output tokens.", file=sys.stderr)


def main() -> None:
    parser = argparse.ArgumentParser(description="Summarize each professor's notable paper.")
    parser.add_argument("limit", nargs="?", type=int, help="summarize at most this many")
    parser.add_argument("--batch", metavar="ID", help="collect a batch sent earlier")
    args = parser.parse_args()

    client = anthropic.Anthropic(api_key=load_api_key())
    profs = json.loads(IN.read_text())
    done = previous_summaries()
    for prof in profs:
        prof["summary"] = done.get(source(prof))
    if OUT.exists():
        # Matching reads OUT before IN, so new paper data must reach OUT even when
        # nobody needs a new summary or the batch below fails.
        OUT.write_text(json.dumps(profs, indent=2))
    by_id = {custom_id(p): p for p in profs if can_summarize(p)}

    batch_id = args.batch
    if not batch_id:
        todo = [(i, p) for i, p in by_id.items() if not p["summary"]][:args.limit]
        if not todo:
            print("Everyone is already summarized.", file=sys.stderr)
            return
        batch_id = client.messages.batches.create(
            requests=[{"custom_id": i, "params": request_params(p)} for i, p in todo]).id
        print(f"Sent {len(todo)} professors as batch {batch_id}", file=sys.stderr)
    collect(client, batch_id, by_id)

    OUT.write_text(json.dumps(profs, indent=2))
    have = sum(1 for p in profs if p["summary"])
    flagged = sum(1 for p in profs if (p["summary"] or {}).get("groundable") is False)
    print(f"Wrote {OUT} - {have} summaries ({flagged} flagged not-groundable)", file=sys.stderr)


if __name__ == "__main__":
    main()
