#!/usr/bin/env python3
"""Start the IceBreaker website on this computer.

    python3 start.py

Starts the matching engine and the website together. Only this computer can open
it. Press Ctrl+C to stop both.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

from backend.api.server import make_server

FRONTEND = Path(__file__).resolve().parent / "frontend"
NODE = (20, 9)  # the oldest Node.js that Next.js 16 runs on


def node_problem() -> str:
    """What to tell the user if Node.js is missing or too old, else ""."""
    if shutil.which("node") and shutil.which("npm"):
        version = subprocess.run(["node", "--version"], capture_output=True, text=True).stdout
        if tuple(int(n) for n in version.strip().lstrip("v").split(".")[:2]) >= NODE:
            return ""
        found = f"Your Node.js is too old ({version.strip()})."
    else:
        found = "The website needs Node.js, which isn't installed yet."
    return (f"{found}\nDownload the LTS version from https://nodejs.org, install it, "
            "open a new Terminal window and run this again.")


def already_running() -> str:
    """What to tell the user if the site is already on, else "".

    Next.js notes its address and process in a lock file, and refuses to start twice.
    The file can outlive the site, so ask the address too.
    """
    try:
        lock = json.loads((FRONTEND / ".next" / "dev" / "lock").read_text())
        url, pid = lock["appUrl"], int(lock["pid"])
        urllib.request.urlopen(url, timeout=10).close()
    except urllib.error.HTTPError:
        pass  # it answered, even if with an error page
    except (OSError, ValueError, KeyError, TypeError):
        return ""
    return (f"The website is already running. Open {url} in your browser.\n"
            "To restart it, press Ctrl+C in the Terminal window where it runs, then run "
            f"this again.\nIf you can't find that window, run this first: kill {pid}")


def install_packages() -> None:
    """Install the website's packages the first time, and when their list changes."""
    installed = FRONTEND / "node_modules" / ".package-lock.json"
    wanted = FRONTEND / "package-lock.json"
    if not installed.exists() or installed.stat().st_mtime < wanted.stat().st_mtime:
        print("Installing the website's packages. This can take a minute...")
        subprocess.run(["npm", "ci"], cwd=FRONTEND, check=True)


def main() -> None:
    problem = node_problem() or already_running()
    if problem:
        sys.exit(problem)
    try:
        install_packages()
    except subprocess.CalledProcessError:
        sys.exit("The packages didn't install. Check your internet connection and try again.")

    server = make_server(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print("\nStarting. Open the address next to \"Local\" below in your browser."
          "\nPress Ctrl+C here to stop.\n")
    site = subprocess.Popen(
        ["npm", "run", "dev"], cwd=FRONTEND,
        env={**os.environ, "ICEBREAKER_API": f"http://127.0.0.1:{server.server_port}"})
    try:
        code = site.wait()
    except KeyboardInterrupt:  # npm got the same Ctrl+C and is stopping
        site.wait()
        code = 0
    sys.exit(code)


if __name__ == "__main__":
    main()
