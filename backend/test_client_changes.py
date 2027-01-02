"""The phone's "What's new" file (tools/gen_client_changes.py), on a made-up history."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import gen_client_changes as gen  # noqa: E402

FAILED = []


def check(name, ok):
    print(("ok   " if ok else "FAIL ") + name)
    if not ok:
        FAILED.append(name)


def git(root, *args, at=None):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")
    if at:
        env["GIT_COMMITTER_DATE"] = env["GIT_AUTHOR_DATE"] = f"{at} +0000"
    subprocess.run(["git", "-C", str(root), "-c", "commit.gpgsign=false", *args],
                   check=True, capture_output=True, env=env)


def add(root, name, text, at):
    (root / "changelog.d").mkdir(exist_ok=True)
    (root / "changelog.d" / name).write_text(text, encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "developer words", at=at)


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    git(root, "init", "-q", "-b", "main")
    add(root, "README.md", "how to write one\n", 1_000_000_000)
    add(root, "2026-01-01-a.md", "- **First thing (2026-01-01):** it does `a`.\n", 1_000_000_100)
    git(root, "checkout", "-q", "-b", "side")
    add(root, "2026-01-02-b.md", "- **Second.** More\n  about it.\n", 1_000_000_200)
    git(root, "checkout", "-q", "main")
    git(root, "merge", "-q", "--no-ff", "side", "-m", "merge", at=1_000_000_500)
    (root / "changelog.d" / "2026-01-01-a.md").unlink()
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "roll", at=1_000_000_600)

    got = gen.collect(root)
    check("newest first, developer words left out", [e["title"] for e in got] == ["Second", "First thing"])
    check("a merged note is dated when it reached main", got[0]["at"] == 1_000_000_500)
    check("a note rolled into CHANGELOG.md is still listed", got[1]["detail"] == "It does a.")
    check("a note's lines are joined", got[0]["detail"] == "More about it.")

big = [{"at": i, "title": "t", "detail": "x" * 1500} for i in range(400)]
text = gen.as_json(big, True)
check("an oversized list drops the oldest and says so",
      len(text.encode()) <= gen.MAX_BYTES and json.loads(text)["complete"] is False
      and json.loads(text)["changes"][0]["at"] == 0)

grouped = gen.group([{"title": t} for t in (
    "Settings no longer freezes", "Close apps on your phone",
    "New: stays on top if you like", "A backend test no longer crashes after passing")])
check("fixes and new things are told apart, and plumbing is left out",
      grouped == {"new": ["Close apps on your phone", "Stays on top if you like"],
                  "fixed": ["Settings no longer freezes"]})
check("lists are bold words, never headings",
      gen.markdown([{"title": "Close apps on your phone"}])
      == "**New**\n\n- Close apps on your phone")
check("long text is cut at a sentence", gen.cut("One. Two words here.", 10) == "One.")
check("or at a whole word, marked", gen.cut("alpha beta gamma", 12) == "alpha beta\u2026")

sys.exit(1 if FAILED else 0)
