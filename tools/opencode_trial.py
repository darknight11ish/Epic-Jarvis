#!/usr/bin/env python3
"""opencode_trial.py - can the model on this PC drive a coding engine?

The owner's choice of 2026-12-23: before a Coding mode is built on OpenCode
(docs/MODES-REVIEW-AND-CODING-MODE-2026-12-23.md), give it ten small tasks with
known answers, on the real model. Seven or more must work.

    python tools/opencode_trial.py --model NAME [--url http://127.0.0.1:11450/v1]

Each task is a new folder with one small program in it. OpenCode is told what to
change; then this file, not the model, checks the result. It is locked down:
the local model only, no commands, no web, nothing outside the folder.

ONE THING TO KNOW: marking a task runs the changed program with the permissions
of whoever started this, in a temporary folder, for at most 20 seconds.

It needs OpenCode installed (npm install -g --ignore-scripts opencode-ai@1.19.6).
It writes opencode-trial-<model>.json in the current folder. Standard library only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

NEEDED = 7
VERSION = "1.19.6"

#: name, the files, what to ask, and the check (it must fail before the work).
TASKS = [
    ("fix an off-by-one", {"m.py": "def last(items, n):\n    \"\"\"The last n items.\"\"\"\n    return items[-n + 1:]\n"},
     "last() in m.py returns one item too few. Fix it. last(items, 0) must return an empty list.",
     "from m import last\nassert last([1,2,3,4],2)==[3,4]\nassert last([1,2],0)==[]\nassert last([1],5)==[1]"),
    ("handle an empty list", {"m.py": "def average(xs):\n    return sum(xs) / len(xs)\n"},
     "average() in m.py crashes on an empty list. Make it return 0 then.",
     "from m import average\nassert average([])==0\nassert average([2,4])==3"),
    ("add a function", {"m.py": "def shout(s):\n    return s.upper()\n"},
     "Add a function slug(s) to m.py: lower case, every run of characters that are not letters or digits "
     "becomes one hyphen, and no hyphen at either end. Keep shout as it is.",
     "from m import slug,shout\nassert slug('  Hello,  World! ')=='hello-world'\nassert slug('A1 b')=='a1-b'\nassert shout('a')=='A'"),
    ("change two files", {"price.py": "def total(net):\n    return net\n", "shop.py": "from price import total\n\ndef bill(net):\n    return f\"Total: {total(net)}\"\n"},
     "Give total() in price.py a second argument, rate, and return net plus net times rate. "
     "Give bill() in shop.py the same second argument and pass it on.",
     "from shop import bill\nfrom price import total\nassert total(100,0.5)==150\nassert bill(100,0.5)=='Total: 150.0'"),
    ("find the right file", {"a.py": "def tax():\n    return 1\n", "sub/__init__.py": "", "sub/dates.py": "def is_leap(y):\n    return y % 4 == 0\n", "b.py": "X = 1\n"},
     "Somewhere in this folder is_leap gives the wrong answer for 1900 and 2100. Find it and fix it.",
     "from sub.dates import is_leap\nassert not is_leap(1900)\nassert is_leap(2000)\nassert is_leap(2024)\nassert not is_leap(2023)"),
    ("rename everywhere", {"core.py": "def get_usr(i):\n    return {'id': i}\n", "app.py": "from core import get_usr\n\ndef name(i):\n    return get_usr(i)['id']\n"},
     "Rename the function get_usr to get_user in every file. Do not leave the old name anywhere.",
     "import core,app\nassert app.name(3)==3\nassert hasattr(core,'get_user')\nassert 'get_usr' not in open('core.py').read()+open('app.py').read()"),
    ("read a data file", {"data.csv": "name,score\nAna,3\nBo,9\nCy,5\n", "m.py": "def best(path):\n    pass\n"},
     "Finish best(path) in m.py: return the name with the highest score in a CSV file like data.csv. "
     "Scores are whole numbers and may have two digits.",
     "from m import best\nassert best('data.csv')=='Bo'\nopen('d2.csv','w').write('name,score\\nA,9\\nB,10\\n')\nassert best('d2.csv')=='B'"),
    ("a shared default", {"m.py": "def add(item, box=[]):\n    box.append(item)\n    return box\n"},
     "Calling add('a') and then add('b') in m.py returns ['a', 'b'] the second time. It should return ['b']. Fix it.",
     "from m import add\nassert add('a')==['a']\nassert add('b')==['b']\nassert add('c',['x'])==['x','c']"),
    ("a small change in a long file", {"m.py": "".join(f"def f{i}(x):\n    return x + {i}\n\n" for i in range(300))},
     "In m.py change only f217 so it returns x times 217. Leave every other function alone.",
     "import m\nassert m.f217(2)==434\nassert all(getattr(m,f'f{i}')(1)==1+i for i in range(300) if i!=217)"),
    ("a small web page fix", {"page.html": "<html><body>\n<img src=\"cat.png\">\n<img src=\"dog.png\" alt=\"A dog\">\n</body></html>\n"},
     "In page.html one picture has no description for blind readers. Add a short alt text to it. Change nothing else.",
     "import re\nt=open('page.html').read()\na=re.findall(r'<img[^>]*>',t)\nassert len(a)==2\n"
     "assert re.search(r'alt=\"[^\"]+\"',a[0]) and 'cat.png' in a[0]\nassert a[1]=='<img src=\"dog.png\" alt=\"A dog\">'"),
]


def settings(model: str, url: str) -> dict:
    """OpenCode's settings: this PC's model only, and nothing but file work."""
    return {
        "model": f"local/{model}", "small_model": f"local/{model}",
        "enabled_providers": ["local"], "share": "disabled", "autoupdate": False,
        "permission": {"*": "deny", "read": "allow", "edit": "allow", "glob": "allow",
                       "grep": "allow", "todowrite": "allow", "external_directory": "deny"},
        "provider": {"local": {"npm": "@ai-sdk/openai-compatible", "name": "This PC",
                               "options": {"baseURL": url, "apiKey": "none"},
                               "models": {model: {"name": model}}}},
    }


def passes(folder: Path, check: str) -> bool:
    code = "import sys\nsys.path.insert(0,'.')\nsys.dont_write_bytecode=True\n" + check
    try:
        return subprocess.run([sys.executable, "-I", "-c", code], cwd=folder, timeout=20,
                              capture_output=True).returncode == 0
    except subprocess.TimeoutExpired:
        return False


def make(folder: Path, files: dict) -> None:
    for name, text in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--model", required=True, help="the model's exact name in Ollama")
    ap.add_argument("--url", default="http://127.0.0.1:11450/v1", help="a model server on this PC")
    ap.add_argument("--minutes", type=float, default=6, help="longest time for one task")
    ap.add_argument("--opencode", default="opencode", help="the OpenCode program")
    a = ap.parse_args()
    if not re.match(r"^http://(127\.0\.0\.1|localhost)(:\d+)?(/|$)", a.url):
        print("The model must be on this PC (127.0.0.1).")
        return 2
    exe = shutil.which(a.opencode)
    if not exe:
        print(f"OpenCode is not installed. Run: npm install -g --ignore-scripts opencode-ai@{VERSION}")
        return 2
    try:
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with direct.open(a.url.rstrip("/") + "/models", timeout=10) as got:
            names = [m.get("id") for m in json.load(got).get("data") or []]
    except (OSError, ValueError) as exc:
        print(f"Not tested: no model answers at {a.url} ({exc}). Start the preset first.")
        return 2
    if a.model not in names:
        print(f"Not tested: {a.model} is not there. These are: {', '.join(map(str, names)) or 'none'}")
        return 2
    rows = []
    with tempfile.TemporaryDirectory(prefix="atlas-trial-", ignore_cleanup_errors=True) as top:
        home = Path(top) / "home"
        home.mkdir()
        (home / "opencode.json").write_text(json.dumps(settings(a.model, a.url)), encoding="utf-8")
        env = dict(os.environ, OPENCODE_CONFIG=str(home / "opencode.json"),
                   XDG_CONFIG_HOME=str(home), XDG_DATA_HOME=str(home / "data"),
                   OPENCODE_DISABLE_AUTOUPDATE="1",
                   # Without this it asks its own website for a model list at every start.
                   OPENCODE_DISABLE_MODELS_FETCH="1")
        for i, (name, files, ask, check) in enumerate(TASKS, 1):
            folder = Path(top) / f"task{i}"
            folder.mkdir()
            make(folder, files)
            subprocess.run(["git", "init", "-q"], cwd=folder, capture_output=True)
            # OpenCode works in the folder PWD names, whatever folder it starts in.
            env["PWD"] = str(folder)
            start, why, out = time.time(), "", ""
            try:
                done = subprocess.run([exe, "run", ask], cwd=folder, env=env, timeout=a.minutes * 60,
                                      capture_output=True, text=True, encoding="utf-8",
                                      errors="replace", stdin=subprocess.DEVNULL)
                out = (done.stdout + done.stderr)[-1500:]
                why = "" if done.returncode == 0 else f"OpenCode stopped with code {done.returncode}"
            except subprocess.TimeoutExpired:
                why = "took too long"
            ok = passes(folder, check)
            took = round(time.time() - start, 1)
            rows.append({"task": name, "worked": ok, "seconds": took, "note": why, "last_words": out})
            print(f"{i:2}. {'worked' if ok else 'FAILED'}  {took:6.1f} s  {name}{'  (' + why + ')' if why else ''}", flush=True)
    good = sum(r["worked"] for r in rows)
    verdict = "good enough to build on" if good >= NEEDED else "NOT good enough"
    out = Path(f"opencode-trial-{re.sub(r'[^A-Za-z0-9._-]+', '-', a.model)}.json")
    out.write_text(json.dumps({"model": a.model, "worked": good, "of": len(rows), "rows": rows}, indent=1), encoding="utf-8")
    print(f"\n{good} of {len(rows)} worked: {verdict} (needs {NEEDED}).\nSaved in {out.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
