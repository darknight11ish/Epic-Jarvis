#!/usr/bin/env python3
"""Writes jarvis-desktop/src/lab-market.json: Atlas Lab's "From GitHub" tab.

The list is taken from THIRD-PARTY-NOTICES.txt, so it cannot credit more or
less than the notices do. `--check` fails when the file is out of date.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NOTICES = ROOT / "THIRD-PARTY-NOTICES.txt"
OUT = ROOT / "jarvis-desktop" / "src" / "lab-market.json"
_URL = re.compile(r"https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)")


def entries(text: str) -> list:
    found = {}
    lines = text.splitlines()
    for n, line in enumerate(lines):
        for owner, repo in _URL.findall(line):
            repo = repo.rstrip(".").removesuffix(".git")
            key = f"{owner}/{repo}".lower()
            row = found.setdefault(key, {"name": f"{owner}/{repo}",
                                         "url": f"https://github.com/{owner}/{repo}",
                                         "license": ""})
            for later in lines[n:n + 6]:
                m = re.match(r"\s*Licen[sc]e:\s*([A-Za-z0-9 .+-]+?)(?:\.\s|\.$|$|\s*[,(;])", later)
                if m and not row["license"]:
                    row["license"] = m.group(1).strip()
    return sorted(found.values(), key=lambda r: r["name"].lower())


def built() -> str:
    return json.dumps(entries(NOTICES.read_text(encoding="utf-8")), indent=1) + "\n"


if __name__ == "__main__":
    if "--check" in sys.argv:
        have = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        if have != built():
            print("lab-market.json is out of date: run python tools/gen_lab_market.py")
            sys.exit(1)
    else:
        OUT.write_text(built(), encoding="utf-8", newline="\n")
        print(f"{OUT}: {len(json.loads(built()))} projects")
