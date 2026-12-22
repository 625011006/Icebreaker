# Roster stage

Builds `data/professors.csv` — the canonical list of UCI faculty with official emails. Everything downstream joins onto this.

## Adding a school (the only workflow that matters)

**1. Investigate the portal first.** Never write an adapter from a guess.

```bash
python -m backend.pipeline.roster.probe https://bio.uci.edu
```

This checks robots.txt, lists every WordPress post type, fetches a sample record, and tells you the exact key path where emails live (e.g. `acf.fprofile_cinfo.value`). If there's no JSON API it falls back to checking whether the HTML is server-rendered and looks for embedded `__NEXT_DATA__`.

Useful variants:

```bash
# Dump one full record to read field names by eye
python -m backend.pipeline.roster.probe --record https://pharmsci.uci.edu/wp-json/wp/v2/cpsc_directory

# Check a plain directory page for harvestable emails
python -m backend.pipeline.roster.probe --html https://www.ics.uci.edu/faculty/
```

**2. Write `adapters/<school>.py`** exposing `collect(use_cache=True)` that yields `Professor` objects. Copy `adapters/physical_sciences.py` — it's the reference implementation and documents the two traps that already bit us.

**3. Register it** in `adapters/__init__.py`.

**4. Check coverage before committing:**

```bash
python -m backend.pipeline.roster.build --only bio_sci --dry-run
```

## Running

```bash
python -m backend.pipeline.roster.build              # all adapters, cached
python -m backend.pipeline.roster.build --no-cache   # actually re-fetch
python -m backend.pipeline.roster.build --clear-cache
python -m backend.pipeline.roster.tests.test_roster  # offline tests, no network
```

## Rules the code enforces

- **Every response is cached to disk.** Re-running while you debug a parser costs zero requests. This is what makes it safe to iterate against ICS, which blocks repeated hits.
- **1.5s minimum between requests to the same host**, honest User-Agent with a contact address.
- **A 403/429 or "Access Restricted" body raises**, it doesn't retry. If a portal refuses, slow down or email the department — don't route around it.
- **An empty roster is never written.** If every adapter fails, the existing CSV survives.
- **Emeritus faculty are left out.** Both builders drop any row whose title says emeritus or emerita (`is_emeritus_title` in `models.py`), and the build output says how many.
- **Adapters report, the runner validates.** Adapters yield whatever the portal says; `build.py` decides what's usable, so the rules live in one place and can change without re-scraping.

## Reading the coverage report

Per-adapter it prints `usable / returned` and flags anything under 80%. A portal yielding 200 professors with 40% missing emails is worse than one yielding 80 complete rows — catch that here, not when a student gets a blank draft.

Missing department matters more than it looks: the OpenAlex join is keyed on name + department, and a blank one is ambiguous for common surnames.
