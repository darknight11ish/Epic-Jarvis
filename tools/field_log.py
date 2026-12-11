#!/usr/bin/env python3
"""field_log.py - tick off the field-test checklist without editing a table by hand.

    py -3 tools\\field_log.py next                    show the next check you have not done
    py -3 tools\\field_log.py show A3                 show one check in full
    py -3 tools\\field_log.py mark A3 PASS "saw the strip"
    py -3 tools\\field_log.py mark A3 FAIL "strip never came"
    py -3 tools\\field_log.py list --todo             every check still to do (TODO, RETEST, FAIL, PARTIAL)
    py -3 tools\\field_log.py list --tier A           only the A checks
    py -3 tools\\field_log.py summary                 counts, and what is not a pass
    py -3 tools\\field_log.py refresh                 rewrite the "status at a glance" block

It reads and writes ONE file, the results page (default
docs/field-tests/field-test-0.2.682-results.md; use --file to point at a copy,
for example one in your Downloads folder). Standard library only; it calls no
network and no model, and it never touches anything but that one file.

THE RULE IT KEEPS (the owner's, 2026-10-11): BLOCKED, NOT-TESTABLE, SKIP, PARTIAL and
RETEST are never counted as a pass. Only a check you really did on the real PC or phone is
PASS. The summary prints those three on their own lines so they cannot hide.
"""
import argparse
import datetime
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_FILE = os.path.join(os.path.dirname(HERE), "docs", "field-tests",
                            "field-test-0.2.682-results.md")

VERDICTS = ("PASS", "FAIL", "PARTIAL", "RETEST", "BLOCKED", "NOT-TESTABLE", "SKIP")
#: Results that still leave work to do. RETEST means "failed or unclear on an
#: older build, a fix has shipped since, run it again". Nothing here is a pass.
OPEN = ("TODO", "RETEST", "FAIL", "PARTIAL")
NEEDS_NOTE = ("FAIL", "PARTIAL", "RETEST", "BLOCKED", "NOT-TESTABLE")
STATUS_START = "<!-- status:start -->"
STATUS_END = "<!-- status:end -->"
TODO = "TODO"
ID_RE = re.compile(r"^[A-Z]\d{1,2}$")
DATE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})")
# Row: | ID | Where | Do this | You should see | Result | Notes |
COLS = ("id", "where", "do", "see", "result", "notes")


def split_row(line):
    """Cells of a markdown table row, or None if it is not a checklist row."""
    s = line.rstrip("\n")
    if not s.startswith("|"):
        return None
    cells = [c.strip() for c in s.strip().strip("|").split("|")]
    if len(cells) != len(COLS) or not ID_RE.match(cells[0]):
        return None
    return cells


def load(path):
    with open(path, encoding="utf-8") as f:
        lines = f.readlines()
    rows = {}
    for i, line in enumerate(lines):
        cells = split_row(line)
        if cells:
            rows[cells[0]] = (i, dict(zip(COLS, cells)))
    return lines, rows


def clean(text):
    """A table cell cannot hold a pipe or a line break."""
    return " ".join(str(text).replace("|", "/").split())


def fmt_row(r):
    return "| " + " | ".join(r[c] for c in COLS) + " |\n"


def cmd_mark(args):
    lines, rows = load(args.file)
    rid = args.id.upper()
    if rid not in rows:
        print(f"No check called {rid}. Run `list` to see them.", file=sys.stderr)
        return 2
    verdict = args.verdict.upper().replace("_", "-")
    if verdict not in VERDICTS and verdict != TODO:
        print(f"Result must be one of: {', '.join(VERDICTS)} (or {TODO} to undo).",
              file=sys.stderr)
        return 2
    i, r = rows[rid]
    note = clean(" ".join(args.note))
    if verdict in NEEDS_NOTE and not note:
        print(f"Please add a short note after {verdict}: what you saw, or what stopped you.",
              file=sys.stderr)
        return 2
    stamp = datetime.date.today().isoformat()
    r["result"] = f"**{verdict}**" if verdict != TODO else TODO
    r["notes"] = f"{stamp}: {note}" if note and verdict != TODO else (r["notes"] if verdict == TODO else stamp)
    lines[i] = fmt_row(r)
    write_lines(args.file, lines)
    refresh_status(args.file)
    print(f"{rid} -> {verdict}")
    return 0


def write_lines(path, lines):
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.writelines(lines)


def status_block(rows):
    """The top-of-page summary: what is done (with its date) and what is left."""
    by = {v: [] for v in VERDICTS + (TODO,)}
    for rid, (_, r) in rows.items():
        by[verdict_of(r)].append((rid, r))

    def date(r):
        m = DATE_RE.match(r["notes"])
        return m.group(1) if m else "no date"

    def short(r):
        return r["do"].split(". ")[0][:90].replace("`", "")

    out = [STATUS_START, "## Status at a glance (rewritten by `field_log.py` every time you mark a result)", ""]
    open_n = sum(len(by[v]) for v in OPEN)
    out.append(f"**{len(by['PASS'])} checks passed, {open_n} still to do** "
               f"(of {len(rows)}). Only PASS counts as passed.")
    out.append("")
    out.append("| Result | Count | Meaning |")
    out.append("|---|---|---|")
    meaning = {
        "PASS": "done on the real PC or phone, with its date below",
        "TODO": "never tried on real hardware",
        "RETEST": "failed or unclear on an older build; a fix has shipped; run again",
        "FAIL": "failed and no fix is known to have shipped",
        "PARTIAL": "part worked, part did not or was not tried",
        "BLOCKED": "could not be reached (missing key, app version, account)",
        "NOT-TESTABLE": "nothing a person can press yet",
        "SKIP": "you chose not to",
    }
    for v in ("PASS", "TODO", "RETEST", "FAIL", "PARTIAL", "BLOCKED", "NOT-TESTABLE", "SKIP"):
        out.append(f"| {v} | {len(by[v])} | {meaning[v]} |")
    out.append("")
    out.append(f"### Already tested and passed ({len(by['PASS'])})")
    out.append("")
    if by["PASS"]:
        for rid, r in by["PASS"]:
            out.append(f"- {rid} ({date(r)}, {r['where']}): {short(r)}")
    else:
        out.append("- nothing yet")
    out.append("")
    out.append(f"### To do ({open_n}): do these, in this order")
    out.append("")
    todo = [(rid, r, v) for v in OPEN for rid, r in by[v]]
    todo.sort(key=lambda t: t[0])
    for rid, r, v in todo:
        out.append(f"- {rid} **{v}** ({r['where']}): {short(r)}")
    other = [(rid, r, v) for v in ("BLOCKED", "NOT-TESTABLE", "SKIP") for rid, r in by[v]]
    if other:
        out.append("")
        out.append(f"### Parked ({len(other)}): blocked, not testable or skipped; none of these is a pass")
        out.append("")
        for rid, r, v in sorted(other, key=lambda t: t[0]):
            out.append(f"- {rid} **{v}**: {short(r)}")
    out.append(STATUS_END)
    return [x + "\n" for x in out]


def refresh_status(path):
    """Rewrite the block between the status markers, if the page has one."""
    lines, rows = load(path)
    text = "".join(lines)
    if STATUS_START not in text or STATUS_END not in text:
        return False
    a = next(i for i, l in enumerate(lines) if l.strip() == STATUS_START)
    b = next(i for i, l in enumerate(lines) if l.strip() == STATUS_END)
    write_lines(path, lines[:a] + status_block(rows) + lines[b + 1:])
    return True


def cmd_refresh(args):
    if not refresh_status(args.file):
        print("This page has no status block (the two marker lines are missing).", file=sys.stderr)
        return 2
    print("Status block rewritten.")
    return 0


def verdict_of(r):
    v = r["result"].strip("* ").upper()
    return v if v in VERDICTS else TODO


def cmd_list(args):
    _, rows = load(args.file)
    shown = 0
    for rid, (_, r) in rows.items():
        v = verdict_of(r)
        if args.todo and v not in OPEN:
            continue
        if args.tier and not rid.startswith(args.tier.upper()):
            continue
        print(f"{rid:<4} {v:<13} {r['where']:<6} {r['do'][:80]}")
        shown += 1
    if not shown:
        print("Nothing to show.")
    return 0


def print_row(rid, r):
    print(f"{rid}   where: {r['where']}   result: {verdict_of(r)}")
    print(f"  DO THIS : {r['do']}")
    print(f"  YOU SHOULD SEE : {r['see']}")
    if r["notes"] and r["notes"] != "-":
        print(f"  NOTES   : {r['notes']}")
    print(f"  Then run: py -3 tools\\field_log.py mark {rid} PASS \"what you saw\"")


def cmd_show(args):
    _, rows = load(args.file)
    rid = args.id.upper()
    if rid not in rows:
        print(f"No check called {rid}.", file=sys.stderr)
        return 2
    print_row(rid, rows[rid][1])
    return 0


def cmd_next(args):
    _, rows = load(args.file)
    for rid, (_, r) in rows.items():
        if verdict_of(r) in OPEN:
            print_row(rid, r)
            return 0
    print("Nothing left to do. Run `summary`.")
    return 0


def cmd_summary(args):
    _, rows = load(args.file)
    counts = {v: [] for v in VERDICTS + (TODO,)}
    for rid, (_, r) in rows.items():
        counts[verdict_of(r)].append(rid)
    total = len(rows)
    print(f"{total} checks in {os.path.basename(args.file)}")
    for v in ("PASS", "TODO", "RETEST", "FAIL", "PARTIAL", "BLOCKED", "NOT-TESTABLE", "SKIP"):
        ids = counts[v]
        print(f"  {v:<13} {len(ids):>3}  {' '.join(ids)}")
    print()
    print("Only PASS counts as passed. Everything else, RETEST and PARTIAL included, is not a pass.")
    if counts["FAIL"]:
        print("FAILS to report back: " + ", ".join(counts["FAIL"]))
    return 0


def parser():
    p = argparse.ArgumentParser(description="Log field-test results into the results page.")
    p.add_argument("--file", default=DEFAULT_FILE, help="the results page to read and write")
    sub = p.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("mark", help="record a result")
    m.add_argument("id")
    m.add_argument("verdict", help="PASS, FAIL, PARTIAL, RETEST, BLOCKED, NOT-TESTABLE, SKIP (or TODO to undo)")
    m.add_argument("note", nargs="*")
    m.set_defaults(fn=cmd_mark)
    s = sub.add_parser("show", help="show one check")
    s.add_argument("id")
    s.set_defaults(fn=cmd_show)
    n = sub.add_parser("next", help="show the next check with no result")
    n.set_defaults(fn=cmd_next)
    ls = sub.add_parser("list", help="list checks")
    ls.add_argument("--todo", action="store_true")
    ls.add_argument("--tier", help="one letter, e.g. A")
    ls.set_defaults(fn=cmd_list)
    sm = sub.add_parser("summary", help="counts per result")
    sm.set_defaults(fn=cmd_summary)
    rf = sub.add_parser("refresh", help="rewrite the status block at the top of the page")
    rf.set_defaults(fn=cmd_refresh)
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    if not os.path.isfile(args.file):
        print(f"Cannot find the results page: {args.file}", file=sys.stderr)
        return 2
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
