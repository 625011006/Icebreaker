# IceBreaker

Helps UCI students find professors to email for research, and drafts a specific,
paper-grounded outreach email they edit and send.

Read [docs/PROJECT_GUIDE.md](docs/PROJECT_GUIDE.md) first - it explains how the
whole thing works, current status, and the roadmap.

## Repo layout

```
backend/     Python data pipeline (no web framework)
  roster/       build the faculty list + emails from UCI school sites
  enrich/       join each professor to their research (OpenAlex)
  summarize/    generate grounded summaries + questions (Claude Sonnet)
  match/        rank professors for a student's interest
  draft/        write the email around the paper that matched
  demo/         CLI: interest -> matched professors + drafted email
data/         source + generated data (professors.csv, portal_catalogue.md, ...)
  api/          answers the website's questions
frontend/     student-facing website (Next.js)
supabase/     the database tables for accounts (sign-in is optional to set up)
start.py      starts the website and the matching engine together
go_live.py    puts both online with Vercel, or updates them there
docs/         project guide
```

Generated data files (enriched/summarized JSON, API cache) are git-ignored -
regenerate them with the backend scripts rather than committing them.

## Quickstart (backend pipeline)

Python 3, standard library only except the summary step (which needs `anthropic`).
Run from the repo root.

```
python3 -m backend.pipeline.roster.build               # -> data/professors.csv
python3 backend/enrich/openalex_enrich.py              # -> data/professors_enriched.json (needs a free OPENALEX_API_KEY)
python3 backend/summarize/generate_summaries.py         # -> data/professors_summarized.json (needs ANTHROPIC_API_KEY)
python3 backend/demo/find_professors.py "black holes and galaxies"   # try the core loop
```

## Run the website

Needs [Node.js](https://nodejs.org) (the LTS version) and the data files from the
steps above. From the repo root:

```
python3 start.py
```

Then open http://localhost:3000. Press Ctrl+C in Terminal to stop it. Only your own
computer can open it, and it never sends email.

To put it online for free, follow [docs/GO_LIVE.md](docs/GO_LIVE.md).

To make students sign in and see who uses the site, follow
[docs/SUPABASE_SETUP.md](docs/SUPABASE_SETUP.md).

## Status

Physical Sciences (Math, Physics, Chemistry, Earth System Science) and Biological
Sciences are covered end to end, and a first version of the website runs on your own
computer. The other 13 UCI schools are in the professor list, but still need the
research and summary steps. See the project guide for details and the
current roadmap.
