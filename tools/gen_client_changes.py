#!/usr/bin/env python3
"""The phone's "What's new": every change note, with when it reached main.

Run by the publish step in .github/workflows/jarvis-client.yml. It reads the
plain-words notes under changelog.d/ out of git history (so a note that has
since been rolled into CHANGELOG.md is still found), and writes either

  * JSON (the default): uploaded beside the APK as client-changes.json. The
    phone keeps the entries newer than the build it is on, however many
    builds it skipped.
  * --markdown: the "- Title" lines for the release page, for the range given.

Only notes are read. Commit messages are for developers and are not used.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTE = re.compile(r"^changelog\.d/\d{4}-\d{2}-\d{2}-[^/]+\.md$")
BOLD = re.compile(r"^\*\*(.+?)\*\*\s*(.*)$")
MAX_ENTRIES = 400
# The phone shows at most 200 characters of a line (UpdateCheck.MAX_CHANGE_CHARS).
MAX_TITLE = 200
MAX_DETAIL = 1500
# Lines per group on a release page; the rest is counted, not cut.
MAX_PER_GROUP = 12
# Notes about the project's own plumbing, which mean nothing to someone using Atlas.
INTERNAL = re.compile(r"\b(backend test|tests?\b.*\bcrash|roadmap|self-code|changelog|"
                      r"CI\b|workflow|release page)", re.I)
# A note is a fix when its title says something was wrong. A title that starts
# "Fixed:" or "New:" decides for itself (changelog.d/README.md).
FIXED = re.compile(
    r"\b(fix(es|ed)?|faults?|no longer|not lost|nothing is lost|no second|stays?|"
    r"never|again|straight answers|promises|damaged|locks? you out|survives?|"
    r"crash(es|ed)?|broken|freez\w+|jams?|waiting|tighter|kept, not)\b", re.I)
# The phone refuses anything larger (ReleaseNotes.MAX_BYTES).
MAX_BYTES = 480 * 1024


def git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True,
        text=True, encoding="utf-8", errors="replace").stdout


def plain(text):
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = text.replace("`", "").replace("**", "")
    return " ".join(text.split())


def cut(text, limit):
    """At most ``limit`` characters, ending at the end of a sentence where there
    is one, and at the end of a word (marked) where there is not."""
    if len(text) <= limit:
        return text
    head = text[:limit]
    ends = [m.end() for m in re.finditer(r"[.!?](?=\s|$)", head)]
    if ends:
        return head[:ends[-1]]
    return head[:limit - 1].rsplit(" ", 1)[0].rstrip(",;:- ") + "\u2026"


def group(entries):
    """{"new": [titles], "fixed": [titles]}, internal notes left out."""
    out = {"new": [], "fixed": []}
    for entry in entries:
        title = entry["title"]
        said = re.match(r"(new|fixed)\s*:\s*", title, re.I)
        if said:
            kind, title = said.group(1).lower(), title[said.end():]
        elif INTERNAL.search(title):
            continue
        else:
            kind = "fixed" if FIXED.search(title) else "new"
        out[kind].append(title[:1].upper() + title[1:])
    return out


def markdown(entries):
    """The "New" and "Fixed" lists for a release page. Bold words, never
    headings: the phone reads every "- " line under one "What's changed"
    heading, and another heading would end the list (UpdateCheck.changesIn)."""
    blocks = []
    grouped = group(entries)
    for kind, name in (("new", "New"), ("fixed", "Fixed")):
        titles = grouped[kind]
        if not titles:
            continue
        lines = [f"- {t}" for t in titles[:MAX_PER_GROUP]]
        more = len(titles) - MAX_PER_GROUP
        if more > 0:
            lines.append(f"- And {more} more.")
        blocks.append("\n".join([f"**{name}**", "", *lines]))
    return "\n\n".join(blocks) or "Small behind-the-scenes improvements only."


def parse(note):
    """(title, detail) from a one-bullet note, or None when there is nothing."""
    body = " ".join(line.strip() for line in note.strip().splitlines())
    if body.startswith(("- ", "* ")):
        body = body[2:]
    match = BOLD.match(body)
    if match:
        title, detail = match.group(1), match.group(2)
    else:
        first = re.split(r"(?<=[.!?])\s", body, maxsplit=1)
        title, detail = first[0], first[1] if len(first) > 1 else ""
    title = re.sub(r"\s*\(20\d\d-\d\d-\d\d[^)]*\)", "", plain(title)).rstrip(":. ")
    detail = plain(detail)
    if not title:
        return None
    return cut(title, MAX_TITLE), cut(detail[:1].upper() + detail[1:], MAX_DETAIL)


def collect(root=ROOT, rev="HEAD"):
    """Newest first. "at" is when the note arrived on rev's own line (for main,
    the merge time), which is what a build's commit time is compared with."""
    log = git(root, "log", "--first-parent", "-m", "-M", "--diff-filter=A",
              "--name-only", "--format=%x00%H %ct", rev, "--", "changelog.d")
    out, seen = [], set()
    for block in log.split("\x00"):
        lines = [line for line in block.splitlines() if line]
        if not lines:
            continue
        commit, at = lines[0].split()
        for path in lines[1:]:
            if not NOTE.match(path) or path in seen:
                continue
            seen.add(path)
            parsed = parse(git(root, "show", f"{commit}:{path}"))
            if parsed:
                out.append({"at": int(at), "title": parsed[0], "detail": parsed[1]})
        if len(out) >= MAX_ENTRIES:
            break
    return out[:MAX_ENTRIES]


def as_json(entries, complete):
    """Drops the oldest entries until the file fits. "complete" says whether
    every note ever written is in it."""
    while True:
        text = json.dumps({"complete": complete, "changes": entries},
                          ensure_ascii=False, separators=(",", ":"))
        if len(text.encode("utf-8")) <= MAX_BYTES:
            return text
        entries = entries[:max(0, len(entries) * 9 // 10)]
        complete = False


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--rev", default="HEAD", help="a revision, or old..new")
    ap.add_argument("--root", default=str(ROOT), help="the repository to read")
    ap.add_argument("--markdown", action="store_true")
    ap.add_argument("--groups", action="store_true",
                    help='JSON {"new": [...], "fixed": [...]} for the desktop notes')
    ap.add_argument("--out", help="write here instead of printing")
    args = ap.parse_args(argv)
    entries = collect(Path(args.root), args.rev)
    if args.markdown:
        text = markdown(entries)
    elif args.groups:
        text = json.dumps(group(entries), ensure_ascii=False)
    else:
        text = as_json(entries, complete=len(entries) < MAX_ENTRIES)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.reconfigure(encoding="utf-8")
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
