# Backend

Everything precomputed or served to the frontend. v1 is batch-first: the pipeline runs offline, the API only reads.

## Folders

- `pipeline/` — batch data pipeline: scrape UCI faculty rosters, fetch publications (OpenAlex/Semantic Scholar), collect lab/faculty page text. Builds on `scripts/roster/build_roster.py` and `data/professors.csv`.
- `summarize/` — LLM batch jobs: grounded research summaries per professor, one cited real project each, interest tags. Every claim must trace to fetched source text — no invention.
- `match/` — ranks professors for a student's interest, offline (BM25 plus other forms of a word, stdlib only). Uses `data/professors_summarized.json`, else `professors_enriched.json`, else the roster alone, which can only match names and departments. Score it with `python3 -m backend.match.eval`; test it with `python3 -m unittest backend.match.tests.test_match`. The website searches in `data/search.db`, which it makes from those files by itself when they change, so that it needs little memory. See `docs/MATCHING_ENGINE.md`.
- `draft/` — writes the outreach email around the paper that matched, offline and without AI. Everything it says about a paper is copied from the abstract. Test it with `python3 -m unittest backend.draft.tests.test_draft`.
- `db/` — schema + storage (SQLite/Postgres) for professors, papers, summaries, tags.
- `api/` — read-only API for the website: search, one professor, and the email draft. Uses `match/` and `draft/`, makes no AI calls. Only the website's server can reach it. Test it with `python3 -m unittest backend.api.tests.test_server`.
