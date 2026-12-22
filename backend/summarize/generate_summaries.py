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

Cost: about $0.003 per professor. The requests go out as Message Batches, which are
half price but not instant: usually minutes, at most 24 hours. Re-running skips
professors already summarized from the same abstract, so they are not billed twice.

Spending limit: this script stops before it could spend more than $5 in a calendar
month, over all runs on this computer. Before each batch it works out the most that
batch could cost, and sends only as many professors as still fit. The real cost, which
is far lower, replaces that figure when the batch is done. Costs are noted in
data/ai_spending.json. This is the only file in the project that calls a paid AI.

    python3 backend/summarize/generate_summaries.py              # everyone missing
    python3 backend/summarize/generate_summaries.py 5            # at most 5
    python3 backend/summarize/generate_summaries.py --max-dollars 10   # raise the limit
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
from datetime import date
from pathlib import Path

import anthropic

MODEL = "claude-sonnet-5-6"
MAX_TOKENS = 4000  # includes the model's thinking
# Dollars per token in a batch, which is half of the normal $2 and $10 per million.
# Change these together with MODEL: https://claude.com/pricing#api
INPUT_PRICE, OUTPUT_PRICE = 1 / 1_000_000, 5 / 1_000_000
MAX_DOLLARS = 5.0  # per calendar month
POLL_SECONDS = 15
ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
IN = DATA / "professors_enriched.json"
OUT = DATA / "professors_summarized.json"
SPENDING = DATA / "ai_spending.json"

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


def most_it_can_cost(prof: dict) -> float:
    """An upper limit in dollars for one request. A token is at least one byte."""
    size = len(json.dumps(request_params(prof), ensure_ascii=False).encode())
    return size * INPUT_PRICE + MAX_TOKENS * OUTPUT_PRICE


def read_spending() -> dict[str, dict]:
    """What each batch cost: {batch id: {"month": "2026-12", "dollars": 0.12}}.

    A damaged file stops the script. Starting again from zero would lift the limit.
    """
    return json.loads(SPENDING.read_text()) if SPENDING.exists() else {}


def note_spending(batch_id: str, dollars: float | None) -> None:
    """Record what a batch cost, or forget it if `dollars` is None."""
    spending = read_spending()
    month = spending.pop(batch_id, {}).get("month", f"{date.today():%Y-%m}")
    if dollars is not None:
        spending[batch_id] = {"month": month, "dollars": round(dollars, 6)}
    SPENDING.write_text(json.dumps(spending, indent=2))


def spent_this_month() -> float:
    month = f"{date.today():%Y-%m}"
    return sum(b["dollars"] for b in read_spending().values() if b["month"] == month)


def affordable(todo: list[tuple[str, dict]], dollars: float) -> list[tuple[str, dict]]:
    """As many from the front of the list as `dollars` covers at their highest cost."""
    chosen = []
    for item in todo:
        dollars -= most_it_can_cost(item[1])
        if dollars < 0:
            break
        chosen.append(item)
    return chosen


def send(client: anthropic.Anthropic, todo: list[tuple[str, dict]]) -> str:
    """Send a batch. Its highest cost counts as spent until the real cost is known."""
    highest = sum(most_it_can_cost(p) for _, p in todo)
    # Noted before sending: if the connection drops, the batch may still have started.
    note_spending("sending", highest)
    try:
        # No automatic retry, which could start the same batch twice.
        batch_id = client.with_options(max_retries=0).messages.batches.create(
            requests=[{"custom_id": i, "params": request_params(p)} for i, p in todo]).id
    except anthropic.APIConnectionError:
        note_spending("sending", None)
        note_spending(f"unknown, sent at {time.time():.0f}", highest)
        raise
    except Exception:  # refused, so nothing was started
        note_spending("sending", None)
        raise
    note_spending(batch_id, highest)
    note_spending("sending", None)
    print(f"Sent {len(todo)} professors as batch {batch_id}", file=sys.stderr)
    return batch_id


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
    dollars = tokens_in * INPUT_PRICE + tokens_out * OUTPUT_PRICE
    note_spending(batch_id, dollars)
    print(f"This batch used {tokens_in} input and {tokens_out} output tokens: "
          f"${dollars:.2f}.", file=sys.stderr)


def main() -> None:
    parser = argparse.ArgumentParser(description="Summarize each professor's notable paper.")
    parser.add_argument("limit", nargs="?", type=int, help="summarize at most this many")
    parser.add_argument("--batch", metavar="ID", help="collect a batch sent earlier")
    parser.add_argument("--max-dollars", type=float, default=MAX_DOLLARS, metavar="N",
                        help="the most to spend in a calendar month (default: %(default)s)")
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

    def finish(batch_id: str) -> None:
        collect(client, batch_id, by_id)
        OUT.write_text(json.dumps(profs, indent=2))

    if args.batch:
        finish(args.batch)
    else:
        todo = [(i, p) for i, p in by_id.items() if not p["summary"]][:args.limit]
        if not todo:
            print("Everyone is already summarized.", file=sys.stderr)
            return
        # Several batches, because each one turns out cheaper than its highest cost and
        # that leaves room for more.
        while todo:
            now = affordable(todo, args.max_dollars - spent_this_month())
            if not now:
                print(f"Stopped at the spending limit: ${spent_this_month():.2f} of "
                      f"${args.max_dollars:.2f} is used this month, and {len(todo)} "
                      "professors are left. To raise it, add --max-dollars and a number.",
                      file=sys.stderr)
                break
            finish(send(client, now))
            todo = todo[len(now):]

    have = sum(1 for p in profs if p["summary"])
    flagged = sum(1 for p in profs if (p["summary"] or {}).get("groundable") is False)
    print(f"Wrote {OUT} - {have} summaries ({flagged} flagged not-groundable)", file=sys.stderr)


if __name__ == "__main__":
    main()
