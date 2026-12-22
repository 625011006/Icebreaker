#!/usr/bin/env python3
"""Put the IceBreaker website online with Vercel, or update it there.

    python3 go_live.py            # put it online, or send the newest code and professors
    python3 go_live.py --open     # let students in
    python3 go_live.py --close    # back to only you

The site starts closed: until you run --open, only your own Vercel account can see it.
docs/GO_LIVE.md has every step. The professors go straight from this computer to Vercel,
in data/search.db, and never to GitHub.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from backend.match.build_index import NAME, open_index
from backend.match.engine import DATA
from start import node_problem

ROOT = Path(__file__).resolve().parent
VERCEL = ["npx", "--yes", "vercel@69"]
SETTINGS = ("NEXT_PUBLIC_SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY")
LARGEST = 90_000_000  # bytes. Vercel's free plan takes 100 MB for the whole site


def vercel(*args: str) -> None:
    subprocess.run([*VERCEL, *args], cwd=ROOT, check=True)


def settings(path: Path = ROOT / "frontend" / ".env.local") -> list[str]:
    """Both Supabase settings as NAME=value. They are public, unlike the secret key."""
    found = {}
    if path.exists():
        for line in path.read_text().splitlines():
            name, _, value = line.partition("=")
            found[name.strip()] = value.strip().strip("\"'")
    if not all(found.get(name) for name in SETTINGS):
        sys.exit("Sign-in isn't set up yet, and online the site needs it.\n"
                 "Follow docs/SUPABASE_SETUP.md first, then run this again.")
    if "supabase.co" not in found[SETTINGS[0]]:
        sys.exit(f"{SETTINGS[0]} in frontend/.env.local isn't an online project.")
    return [f"{name}={found[name]}" for name in SETTINGS]


def check_professors() -> None:
    print("Preparing the professors...")
    index = open_index()
    if not index.with_papers():
        sys.exit("There are no papers in data/ yet. Run the enrich step in README.md first.")
    size = (DATA / NAME).stat().st_size
    if size > LARGEST:
        sys.exit(f"data/{NAME} is {size // 1_000_000} MB, too much for Vercel's free plan.")
    print(f"{len(index.professors)} professors, {size // 1_000_000} MB.")


def exists(name: str) -> bool:
    return not subprocess.run([*VERCEL, "project", "inspect", name], cwd=ROOT,
                              capture_output=True).returncode


def set_up() -> None:
    """Sign in, and set up the project the first time. It is closed before anything is sent."""
    if subprocess.run([*VERCEL, "whoami"], cwd=ROOT, capture_output=True).returncode:
        vercel("login")
    if not (ROOT / ".vercel" / "project.json").exists():
        name = "icebreaker"  # the name Vercel gives it when it is imported from GitHub
        if exists(name):
            print(f"Using the project called {name} that is already in your Vercel account.")
        else:
            name = input("Pick a name for the site's address, such as icebreaker-uci: ").strip()
            if not exists(name):
                vercel("project", "create", name)
        # Closed first. If that fails, the folder isn't linked and nothing can be sent.
        vercel("project", "protection", "enable", name, "--vercel-authentication",
               "--deployment-type", "all")
        # An imported project may point at frontend/ alone, which leaves out the search engine.
        vercel("project", "update", name, "--auto-detect", "root-directory",
               "--framework", "other")
        vercel("link", "--yes", "--project", name)


def main() -> None:
    args = sys.argv[1:]
    if args not in ([], ["--open"], ["--close"]):
        sys.exit(__doc__)
    if problem := node_problem():
        sys.exit(problem)
    if args:
        if not (ROOT / ".vercel" / "project.json").exists():
            sys.exit("The site isn't online yet. Run this first: python3 go_live.py")
        # "standard" leaves only the site's own address open, not older versions.
        vercel("project", "protection", "enable", "--vercel-authentication",
               "--deployment-type", "standard" if args == ["--open"] else "all")
        print("Anyone with the address can open the site now." if args == ["--open"]
              else "Only you can open the site now.")
        return
    values = settings()
    check_professors()
    set_up()
    # sfo1 is San Francisco, close to the students and to Supabase.
    vercel("deploy", "--prod", "--yes", "--regions", "sfo1",
           *(part for value in values for part in ("--build-env", value, "--env", value)))
    print("\nDone. The site's address is on its page at https://vercel.com/dashboard, "
          "under Domains.")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError:
        sys.exit("\nThat didn't work. The message above says why.")
    except KeyboardInterrupt:
        sys.exit("\nStopped.")
