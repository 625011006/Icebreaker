# IceBreaker - Team Guide

A working guide for anyone building on this project.
Read this first.
It covers what we are building, what exists today, how the data pipeline works, how to run everything, and what is next.

## What we are building

IceBreaker helps UCI students find professors to email for research, and drafts a good first outreach email.

The whole product hinges on one hard thing: giving a student enough accurate, specific detail about a professor's real research that they can ask a genuine, specific question.
A generic "I admire your work" email gets ignored.
A specific one that cites a real paper and asks a real question gets replies.

The flow (target): student onboards (major, year) then sees matched professors with a readable research summary and one notable paper, picks one, and gets a drafted email they edit and send from their own email.

For the full strategy and reasoning, see the planning reference in the shared Google Doc.
This file is the practical "how it works and how to run it" companion.

## Current status (honest)

Working today:
- Roster for the School of Physical Sciences: 182 current faculty, not counting emeritus (Math, Physics & Astronomy, Chemistry, Earth System Science) with verified names, emails, departments, titles.
- Roster for the School of Biological Sciences: 158 more current faculty across its five departments. Another 17 hold joint appointments and are listed under Physical Sciences.
- Roster for the other 13 UCI schools: 965 more research faculty, for 1,305 in total (built 2026-12-22). Papers are looked up for everyone, and 1,142 of the 1,305 have a usable one. Most of the others are in the arts and humanities, where OpenAlex has few abstracts. Four matches were someone else with the same name; they are listed in `WRONG_PERSON` in `openalex_enrich.py`, so a rerun leaves them out. Add to it if you find another.
  Computer Science, Informatics and Statistics are the thinnest: 40 of 98 people, because the ICS site is closed to bots and UCI's public profile site has emails for under half of them.
- Research enrichment from OpenAlex: 177 of the 182 in Physical Sciences and 151 of the 158 in Biological Sciences matched at high confidence with a real notable paper and abstract (run of 2026-12-22).
- A command-line discovery demo: type a research interest, get matched professors and, for each, an email drafted around the paper that matched. It uses the matching engine and works offline.
- AI-written summaries and questions for 1,083 professors (101 are flagged as too thin to ask about), as of 2026-12-22. The AI declined the other 5 (Thomas Edward Lane, Rosa M. Andrade, Tallie Z. Baram, Anthony A. James, Joshua Mauney); their drafts work without one. Generated on your machine, not committed.
- A website that runs on your own computer: say what you want to research, see matching professors and their papers, edit a draft email in one of 112 formats, and star professors to save them for later. Students can star the formats they like, on the draft or in the Email formats list, and new drafts then start in one of those. Without stars, the format is random. It never sends anything.
- An outreach tracker: students mark an email as sent, then as replied or meeting booked, and the site reminds them to follow up after a week. You can see the totals ([how](SUPABASE_SETUP.md#see-who-uses-the-site)).
- Fewer, better emails: once 5 students mark an email to the same professor within a week, that professor leaves the top 5 matches for the others until it calms down. Copying an email that still has blanks or nothing personal in it shows a reminder.
- Sign-in with Google through Supabase, once you set it up ([steps](SUPABASE_SETUP.md)): saved professors, drafts and starred formats follow the student, and you can see sign-ups and daily use.
- Profiles that professors claim by signing in with their listed address: whether they take undergraduates, what they look for, how to contact them, and an opening that shows for 90 days to students whose search matches. They can also hide themselves. Students can filter the list by these ([how it works](SUPABASE_SETUP.md#professors-who-claim-their-profile)).
- A welcome step for new students: they give their major and year, and a topic if they like, and get five professors to start with. A topic counts most. With a major alone, each student gets a different few from the departments that fit it (`frontend/src/lib/majors.ts`), so they don't all email the same five. They can skip it.
- Student profiles: name, school (UCI only for now), major, year, interests, a few lines about them, and a resume only they can download. Drafts get their name, year and major filled in. Settings turn that off, change the follow-up reminder, and pick light or dark.

Not built yet:
- Summaries for the 55 professors in Arts, Law and Humanities whose papers were found on 2026-12-23.
- The last 5 Physical Sciences professors without a match, all lecturers or teaching faculty: Christopher J Davis, Susan King, Anne Kirkby, Jason R. Kronewetter, Kenneth Barton Huber.
  We found no author we could confirm is them.
- The last 7 in Biological Sciences: James Emerson, Matthew Evans, Audrey Chen Lew, Star Lee, Chenghan Li, Huixin Xu, Guiyun Yan.
  Each has a possible author, but nothing that confirms it is the same person.

The professor data has no database yet.
It is flat files (CSV and JSON) produced by scripts.
This is deliberate: we are proving the data before committing to a web stack.

## How the data pipeline works

There is no single API that gives us "all UCI faculty plus their research plus verified emails."
So we stitch together two free public sources and join them on the professor's name.

1. Who + email comes from UCI's own school websites.
   UCI school sites run their own software, and some (like Physical Sciences) expose a public data feed that includes the official email, even though the visible webpage hides it.
   This is the source of truth for who exists and what address to use.

2. What they research comes from OpenAlex.
   OpenAlex is a free open catalog of ~250 million research papers.
   For each professor we look up their papers, abstracts, and research topics, and pick one notable paper.

3. We join the two on name, then attach a confidence flag.
   We only trust a match when the name is compatible, that same byline is at UCI (or the person's ORCID record lists UCI), the field fits the department, and there is a real paper with an abstract to ground on.
   Those are the "high confidence" rows.

The hardest part is disambiguation: deciding which "John Smith" in OpenAlex is our professor.
Name search alone is unreliable (there are 82 different "Sameer Singh" authors, and a name search for our chemistry Cohen returns a medical Cohen).
OpenAlex also merges different people into one author profile, so finding the right profile is not enough.
We therefore check the paper too: it needs a UCI byline, the professor's verified ORCID (a permanent researcher ID), or a coauthor shared with such a paper.
When we cannot confirm someone, the row says why in `match_reason` and carries no paper.

## Repo map

- `data/professors.csv` - the roster: real faculty with verified emails. Generated. Safe to open in Excel.
- `data/portal_catalogue.md` - which source each of the 15 UCI schools' faculty come from, and which sites we may not read.
- `data/professors_enriched.json` / `.csv` - roster joined with OpenAlex research data. Generated, git-ignored, regenerate locally.
- `data/professors_summarized.json` - enriched data plus grounded AI summaries. Generated, git-ignored.
- `backend/pipeline/roster/` - builds the roster from UCI school sites. Physical and Biological Sciences have their own adapters; `adapters/catalogue.py` reads all the others.
- `backend/roster/build_roster.py` - the older roster script. Physical Sciences only.
- `backend/enrich/openalex_enrich.py` - looks each professor up in OpenAlex, disambiguates, and attaches a notable paper.
- `backend/summarize/generate_summaries.py` - turns each notable paper into a grounded summary + specific question via Claude Sonnet.
- `backend/match/` - the matching engine: ranks professors for a research interest.
- `backend/draft/email_draft.py` - writes the email around the paper that matched. No AI needed; it uses the AI-written question when there is one for that same paper.
- `backend/draft/formats.txt` - the 112 email formats. Plain text: add or change one by following the notes at the top. No AI needed, so drafts are free however many students use the site.
- `backend/demo/find_professors.py` - the discovery demo (interest in, matched professors and a draft email out).
- `backend/api/server.py` - answers the website's questions using the matching engine and the email drafts.
- `go_live.py` - puts the website online with Vercel, or updates it there. See `docs/GO_LIVE.md`.
- `frontend/` - the student-facing website.
- `supabase/migrations/` - the database tables for accounts, saved professors, drafts, starred formats, sent emails, professors' own profiles, student profiles and resumes, and usage counts.
- `start.py` - starts the website and the matching engine together.
- `docs/PROJECT_GUIDE.md` - this file.

Generated data files are git-ignored on purpose.
They are rebuilt by the backend scripts, so a committed copy just goes stale.
Commit the scripts, not their output.

## How to run everything

The backend scripts use Python 3. Everything is standard-library only except the
summary step, which needs the `anthropic` package and an API key.
Run them from the repo root.

Build the roster (fast, hits UCI sites):

    python3 -m backend.pipeline.roster.build
    # writes data/professors.csv
    # not backend/roster/build_roster.py: it only knows Physical Sciences and
    # would drop the other schools from the file

Enrich with OpenAlex research data (slow, paced to respect rate limits).
Get a free API key first (https://openalex.org/signup, then Settings > API key) and put it in a git-ignored `.env` file in the repo root as `OPENALEX_API_KEY=your-key`:

    python3 backend/enrich/openalex_enrich.py
    # writes data/professors_enriched.json and .csv
    # optional: pass a number to only process the first N, e.g. `python3 ... 15`

Before matching a new school, have at least 1 GB of free disk space. OpenAlex's free daily allowance ($1) covered 844 new professors in one run. If it runs out, rerun the script once the allowance resets; OpenAlex's own message gives the time (21:45 UTC on 2026-12-22). Summaries cost about $0.003 per professor: 758 of them cost $2.54.

How well matching is likely to work differs by field. Engineering, computing, medicine, public health, economics and psychology publish mostly papers with abstracts, which OpenAlex covers well. Law, history, literature and the other humanities publish mostly books, often without an abstract, so expect many people there without a usable paper. In the arts most work is performances and exhibitions, so expect few matches.

Generate grounded summaries (needs an Anthropic API key):

    pip install anthropic
    # put ANTHROPIC_API_KEY=sk-ant-... in the .env file in the repo root
    python3 backend/summarize/generate_summaries.py 3   # test on 3 first
    python3 backend/summarize/generate_summaries.py     # then the full set
    # writes data/professors_summarized.json; about $0.60 for the roster (Sonnet, half-price batch), cached, resume-friendly

Try the discovery demo (any research interest):

    python3 backend/demo/find_professors.py "black holes and galaxies"
    # needs data/professors_enriched.json; it only drafts, it never sends

Run the website (needs Node.js from https://nodejs.org):

    python3 start.py
    # then open http://localhost:3000; Ctrl+C stops it
    # new data files show up when you reload the page; new code needs a restart

## Known issues and gotchas

- OpenAlex rate limits.
  Without a key, OpenAlex allows about 100 searches a day per network, which is not enough for the roster. A free key allows about 1,000.
  The script saves every answer, compressed, in `data/.cache_openalex.db`, so re-runs are cheap. That takes about 0.16 MB per professor.
  If you have the older `data/.cache_openalex.json`, the next run copies it over and leaves it in place; you can delete it after that run finishes. If the daily limit runs out it stops and marks the rest `unchecked`; rerun once OpenAlex's allowance resets.

- New / junior faculty are the weak case.
  A professor who just started may have few papers in OpenAlex, so they land in low confidence with a thin summary until they publish.
  We still have their name and email from UCI, so the app can show them, just with less to say.

- Website redesigns are the real maintenance cost.
  If a UCI school rebuilds its site, that school's roster adapter breaks and needs a fix.
  This is why we use one adapter per school - one breaking does not take down the rest.

- UCI's site misspells some names.
  If a professor is unmatched, check how they spell their name on their papers and add it to `ROSTER_ALIASES` in `backend/enrich/names.py`.

- Source emails are occasionally wrong.
  UCI's own data sometimes lists the wrong email for a professor.
  A verification step is a future to-do.

## Costs

Using the website costs $0 in AI, however many students use it. Matching and email drafts are ordinary code, and a test (`backend/summarize/tests/test_summaries.py`) fails if any other file starts to use a paid AI.

The only thing that spends money is `backend/summarize/generate_summaries.py`, which you run yourself.
It is small: under about $1 to summarize all 182 Physical Sciences faculty, and roughly $15-20 one time for all of UCI, because we run it once and cache.
It stops before it could spend more than $5 in a calendar month. Add `--max-dollars 10` to raise that for one run.
The limit only covers this script on one computer. As a second safety net, keep auto-reload off under Billing in the Claude Console, so that you can never spend more than the credits you bought.
OpenAlex has a free daily allowance and only charges if you buy extra usage.
Hosting (free tier) and email (students send via `mailto:` from their own account) stay free.

## Roadmap (what turns this into the product)

1. Backfill the remaining Physical Sciences matches. Done, except for the 5 people listed under Current status.

2. Add more school adapters.
   Done: all 15 schools are in the roster. The main gap is emails for ICS faculty; see `data/portal_catalogue.md`.

3. Wire the AI summaries. Done for both schools with Claude Sonnet, grounded only on the real abstract. Rerun the script when a school is added.

4. Build the app. The first version is done: matching, the professor page and the draft editor.
   Onboarding and student profiles are done too, and the site can go online with `go_live.py`.

## Keeping data fresh (when we get there)

The data is regenerated, not hand-maintained.
A new professor joins, UCI adds them to their site feed, and the next pipeline run picks them up automatically.
The plan is to run the pipeline on a schedule (for example weekly, or at the start of each quarter) as a background job, and to make it incremental so it only fetches professors who are new or changed since the last run.
That keeps refreshes fast and the summary cost near zero.
