# Backend

Everything precomputed or served to the frontend. v1 is batch-first: the pipeline runs offline, the API only reads.

## Folders

- `pipeline/` — batch data pipeline: scrape UCI faculty rosters, fetch publications (OpenAlex/Semantic Scholar), collect lab/faculty page text. Builds on `scripts/roster/build_roster.py` and `data/professors.csv`.
- `summarize/` — LLM batch jobs: grounded research summaries per professor, one cited real project each, interest tags. Every claim must trace to fetched source text — no invention.
- `match/` — ranks professors for a student's interest, offline (BM25, stdlib only). Uses `data/professors_summarized.json`, else `professors_enriched.json`, else the roster alone, which can only match names and departments. Score it with `python3 -m backend.match.eval`; test it with `python3 -m unittest backend.match.tests.test_match`. See `docs/MATCHING_ENGINE.md`.
- `db/` — schema + storage (SQLite/Postgres) for professors, papers, summaries, tags.
- `api/` — thin read API: match professors to a student's interests, serve summaries, generate the personalized email draft (the only runtime LLM call).
