"""test_upkeep.py - "tidy the project records" (jarvis_upkeep.py, tools/tidy_records.py).

    python3 backend/test_upkeep.py

Proves, with real git on a tiny made-up repository and no network: the chore
commits in order; nothing is pushed without a yes; a yes pushes one new branch
and opens one pull request and never touches main; with no GitHub token nothing
happens; the recount fixes the document count; the chat sentences.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_upkeep.py", "jarvis_quick.py", "jarvis_github.py")

TMP = Path(tempfile.mkdtemp(prefix="jarvis-upkeep-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP / "config")
os.environ["JARVIS_GITHUB_SCRATCH_ROOT"] = str(TMP / "scratch")
os.environ.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                  GIT_COMMITTER_EMAIL="t@t")

import jarvis_github as GH  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_upkeep as UP  # noqa: E402

TOOLS = next((p / "tools" for p in (HERE.parent, HERE.parent.parent)
              if (p / "tools" / "tidy_records.py").is_file()), None)

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


class V:
    def __init__(self, ok): self.allowed = ok


def sh(cwd, *args):
    return subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, check=True).stdout


def main():
    origin, seed = TMP / "origin.git", TMP / "seed"
    sh(TMP, "init", "-q", "--bare", "-b", "main", str(origin))
    sh(TMP, "init", "-q", "-b", "main", str(seed))
    (seed / "tools").mkdir()
    (seed / "docs").mkdir()
    shutil.copy(TOOLS / "tidy_records.py", seed / "tools")
    # Stand-ins for the repository's own tools: each writes one line.
    for name in ("roll_changelog", "roll_decisions", "gen_recent_changes",
                 "gen_self_code_map", "gen_docs_map", "gen_plugin_catalogue"):
        (seed / "tools" / (name + ".py")).write_text(
            "from pathlib import Path\n"
            "p = Path(__file__).resolve().parents[1] / 'docs' / '{0}.txt'\n"
            "p.write_text('done\\n')\n".format(name))
    (seed / "docs" / "README.md").write_text("There are **9 markdown documents** here.\n"
                                             ".Count   # 9 documents\n")
    sh(seed, "add", "-A")
    sh(seed, "commit", "-qm", "seed")
    sh(seed, "push", "-q", str(origin), "main")
    main_before = sh(origin, "rev-parse", "main")

    def git(args, *, cwd=None, env=None, timeout=60):
        args = [str(origin) if a.startswith("https://github.com/") else a for a in args]
        done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
        return done.returncode, done.stdout, done.stderr

    posts, cards = [], []

    def fetch(method, url, *, headers, body=None, timeout=10):
        posts.append((method, url, json.loads(body)))
        return 201, json.dumps({"number": 77})

    def gate(ok):
        def f(action, detail, prompt):
            cards.append((action, detail["text"]))
            return V(ok)
        return f

    said = UP.tidy(git=git, fetch=fetch, gate_check=gate(True), token="", now=0)
    check("no GitHub token, nothing happens", "not connected" in said and not cards, said)

    said = UP.tidy(git=git, fetch=fetch, gate_check=gate(False), token="secret-token", now=1000)
    branches = sh(origin, "branch", "--format=%(refname:short)").split()
    check("a refused card pushes nothing", "not approved" in said and branches == ["main"] and not posts, said)
    check("the card is the open-a-pull-request action and lists the commits",
          cards and cards[0][0] == GH.ACTION_OPEN_PR and "Records: roll" in cards[0][1]
          and "does not merge" in cards[0][1], str(cards))
    check("the scratch copy is removed", not list((TMP / "scratch").glob("records-*")))

    said = UP.tidy(git=git, fetch=fetch, gate_check=gate(True), token="secret-token", now=2000)
    branches = sh(origin, "branch", "--format=%(refname:short)").split()
    new = [b for b in branches if b.startswith(UP.BRANCH)]
    check("a yes pushes one new branch and opens one pull request",
          "#77" in said and len(new) == 1 and len(posts) == 1 and posts[0][2]["head"] == new[0]
          and posts[0][2]["base"] == "main", said)
    check("main is untouched", sh(origin, "rev-parse", "main") == main_before)
    log = sh(origin, "log", "--format=%s", "main.." + new[0]).splitlines()
    check("three commits in the chore's order",
          [c.split(": ")[1].split()[0] for c in reversed(log)] == ["roll", "refresh", "refresh"], str(log))
    check("the token is in no card, reply or pull request",
          "secret-token" not in said + json.dumps(posts) + json.dumps(cards))

    sys.path.insert(0, str(TOOLS))
    import tidy_records as TR
    (seed / "docs" / "two.md").write_text("x\n")
    sh(seed, "add", "-A")
    sh(seed, "commit", "-qm", "another document")
    changed = TR.recount(seed)
    text = (seed / "docs" / "README.md").read_text()
    check("the recount writes the real document count",
          "**2 markdown documents**" in text and "# 2 documents" in text
          and "docs/README.md" in changed, f"{changed} {text}")
    try:
        TR.records(seed)
        refused = False
    except TR.Stopped:
        refused = True
    check("the chore refuses a folder with uncommitted changes", refused)

    for s in ("tidy the project records", "tidy up the atlas records", "clean up the repo records"):
        i = Q._upkeep_prompt(s)
        check(f"door reads {s!r}", i is not None and i.name == "upkeep_records")
    check("door ignores near misses", all(Q._upkeep_prompt(s) is None for s in
                                          ("tidy my records", "tidy the project", "tidy my inbox")))
    check("status is read-only, starting is not",
          "upkeep_status" in Q.READ_ONLY_INTENTS and "upkeep_records" not in Q.READ_ONLY_INTENTS)
    check("status before any run", "not tidied" in UP.status())

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    code = main()
    shutil.rmtree(TMP, ignore_errors=True)
    sys.exit(code)
