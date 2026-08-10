# Backend

Everything precomputed or served to the frontend. v1 is batch-first: the pipeline runs offline, the API only reads.

## Folders

- `pipeline/` — batch data pipeline: scrape UCI faculty rosters, fetch publications (OpenAlex/Semantic Scholar), collect lab/faculty page text. Builds on `scripts/roster/build_roster.py` and `data/professors.csv`.
- `summarize/` — LLM batch jobs: grounded research summaries per professor, one cited real project each, interest tags. Every claim must trace to fetched source text — no invention.
- `db/` — schema + storage (SQLite/Postgres) for professors, papers, summaries, tags.
- `api/` — thin read API: match professors to a student's interests, serve summaries, generate the personalized email draft (the only runtime LLM call).
