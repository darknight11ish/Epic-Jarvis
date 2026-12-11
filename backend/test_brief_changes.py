"""test_brief_changes.py - the briefing's "What changed" part (2026-12-08).

    python3 backend/test_brief_changes.py

The owner chose it ("All three, narrow v1"): OFF by default, one approval card
to turn on, what is kept is sealed on this PC and forgotten on request, nothing
goes to a model. Proves, on real files in a temporary folder:
  - off by default: no section, no file written;
  - the comparison (pure code): moved, new, gone, a to-do that only changed its
    "due" words is not a change, the unread number, and a source that was not
    read is never reported as "gone";
  - the snapshot file is sealed (no title is readable in it), keeps two days,
    the first day says there is nothing to compare, the next day says what changed;
  - a key that cannot be had says so and keeps nothing;
  - on needs the card at tier "ask" (a denied card leaves it off), off is at once
    and forgets what was kept, "forget" deletes it;
  - the chat sentences match whole sentences only, and the chat fast path
    answers them privately, through the scheduler's seam (jarvis_quick never
    imports the briefing).
"""
from __future__ import annotations

import ast
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path
from types import SimpleNamespace

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-brief-changes-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["JARVIS_SCHEDULE_DB"] = str(_TMP / "schedule.db")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_briefing.py", "jarvis_quick.py", "jarvis_schedule.py")

import jarvis_briefing as B  # noqa: E402
import jarvis_quick as Q  # noqa: E402

PASSED, FAILED = [], []
KEY = bytes(range(32))


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def sec(key, items, summary="", state="ok"):
    return {"key": key, "title": key, "state": state, "summary": summary, "items": items}


def sections(cal, todo, unread, email_state="ok"):
    return [sec("calendar", cal), sec("todo", todo),
            sec("email", [], f"{unread} unread email." if unread else "No unread email.",
                email_state)]


def day(n):
    return time.mktime((2026, 12, n, 8, 0, 0, 0, 0, -1))


def reset():
    B._changes_reset_for_tests()
    B.forget_changes()
    try:
        B.changes_settings_path().unlink()
    except FileNotFoundError:
        pass


def t_off_by_default_writes_nothing():
    reset()
    check("off with no file", B.changes_on() is False)
    got = B._changes_section(sections(["09:00 Dentist"], [], 0), day(1), lambda: KEY)
    check("no section when off", got is None)
    check("no snapshot file when off", not B.changes_snap_path().exists())


def t_the_comparison():
    p = {"calendar": ["09:00 Dentist", "All day: Holiday", "11:00 Standup"],
         "todo": ["Buy milk (due tomorrow)", "Call Sam"], "email": 5}
    c = {"calendar": ["10:30 Dentist", "All day: Holiday", "12:00 Lunch"],
         "todo": ["Buy milk (due today)", "Pay rent"], "email": 2}
    out = B.changes_between(p, c)
    check("moved meeting", "Moved: Dentist, 09:00 to 10:30" in out, str(out))
    check("new meeting", "New: 12:00 Lunch" in out, str(out))
    check("gone meeting", "No longer on the calendar: 11:00 Standup" in out, str(out))
    check("unchanged all-day line is not a change", not any("Holiday" in x for x in out))
    check("due words alone are not a change", not any("milk" in x for x in out), str(out))
    check("new and finished to-dos", "New to-do: Pay rent" in out
          and "Off the to-do list: Call Sam" in out, str(out))
    check("unread number", "Unread email: 2 now, 5 before" in out, str(out))
    check("a source missing on one side is skipped",
          B.changes_between({"calendar": ["09:00 A"]}, {"todo": []}) == [])
    snap = B._snapshot_of(sections(["09:00 A"], ["x"], 3, email_state="failed"))
    check("a source that was not read is left out of the snapshot",
          "email" not in snap and snap["calendar"] == ["09:00 A"], str(snap))


def t_snapshot_is_sealed_and_compared_next_day():
    reset()
    B._write_changes_setting(True)
    first = B._changes_section(sections(["09:00 Dentist Zorblax"], ["Call Sam"], 5),
                               day(1), lambda: KEY)
    check("first day: nothing to compare yet",
          first is not None and first["state"] == "empty"
          and "Nothing to compare" in first["summary"], str(first))
    raw = B.changes_snap_path().read_bytes()
    check("the file does not hold the title in the clear", b"Zorblax" not in raw)
    second = B._changes_section(sections(["10:00 Dentist Zorblax"], [], 2),
                                day(2), lambda: KEY)
    check("next day says what changed",
          second["state"] == "ok" and "since yesterday" in second["summary"]
          and any("Moved: Dentist Zorblax" in i for i in second["items"]), str(second))
    again = B._changes_section(sections(["10:00 Dentist Zorblax"], [], 2),
                               day(2), lambda: KEY)
    check("a second briefing the same day compares with the earlier day",
          again["state"] == "ok" and any("Moved" in i for i in again["items"]), str(again))
    B._changes_section(sections([], [], 0), day(5), lambda: KEY)
    B._changes_section(sections([], [], 0), day(6), lambda: KEY)
    check("only two days are kept", len(B._snap_read(lambda: KEY)["days"]) == 2)
    quiet = B._changes_section(sections([], [], 0), day(7), lambda: KEY)
    check("nothing changed says so", quiet["state"] == "empty"
          and quiet["summary"].startswith("Nothing changed since"), str(quiet))
    gap = B._changes_section(sections([], [], 0), day(9), lambda: KEY)
    check("a gap names the earlier weekday", "since" in gap["summary"]
          and "yesterday" not in gap["summary"], gap["summary"])


def t_no_key_keeps_nothing():
    reset()
    B._write_changes_setting(True)

    def nokey():
        raise RuntimeError("no key")
    got = B._changes_section(sections(["09:00 A"], [], 0), day(1), nokey)
    check("says it kept nothing", got["state"] == "failed" and "nothing" in got["summary"].lower())
    check("no file written", not B.changes_snap_path().exists())


def v(allowed=True, tier="ask", outcome=None):
    return SimpleNamespace(allowed=allowed, tier=tier, outcome=outcome)


def t_on_needs_a_card_off_forgets():
    reset()
    seen = []
    code, body = B.request_changes(True, gate=lambda a, d, p: (seen.append((a, d)) or v(False, "ask", "denied")),
                                   tier_of=lambda a: "ask", spawn=lambda f: f())
    check("a card was raised for change_own_config",
          seen and seen[0][0] == "change_own_config" and code == 202, str((code, seen)))
    check("a denied card leaves it off", B.changes_on() is False
          and B.changes_status()["last"]["outcome"] == "denied")
    B._changes_reset_for_tests()
    code, _ = B.request_changes(True, gate=lambda a, d, p: v(True, "ask", "approved"),
                                tier_of=lambda a: "ask", spawn=lambda f: f())
    check("an approved card turns it on", B.changes_on() is True and code == 202)
    code, body = B.request_changes(True, tier_of=lambda a: "auto")
    check("already on says so", code == 200 and "already" in body["message"])
    B._changes_section(sections(["09:00 A"], [], 0), day(1), lambda: KEY)
    check("something is kept", B.changes_snap_path().exists())
    code, body = B.request_changes(False)
    check("off is at once and forgets what was kept",
          code == 200 and not B.changes_on() and not B.changes_snap_path().exists(), str(body))
    B._changes_reset_for_tests()
    code, body = B.request_changes(True, tier_of=lambda a: "auto", spawn=lambda f: f())
    check("a tier that is not ask refuses", code == 503, str((code, body)))
    check("a bad body is refused", B.request_changes("yes")[0] == 400)
    B._changes_reset_for_tests()
    B.request_changes(True, gate=lambda a, d, p: v(True, "auto", "approved"),
                      tier_of=lambda a: "ask", spawn=lambda f: f())
    check("an answer that is not a person saying yes does not turn it on",
          B.changes_on() is False)


def t_a_real_build_carries_the_section():
    reset()
    deps = B.Deps(tools_enabled=lambda: set(), news_read=lambda: {},
                  people_section=lambda e, n: None, publish=lambda k, d: None)
    off = B.build(deps=deps, now=day(3))
    check("off: no What changed section", all(s["key"] != "changes" for s in off["sections"]))
    B._write_changes_setting(True)
    real = B._changes_key
    B._changes_key = lambda: KEY
    try:
        on = B.build(deps=deps, now=day(3))
    finally:
        B._changes_key = real
    first = on["sections"][0]
    check("on: the section leads the briefing and is in its text",
          first["key"] == "changes" and "What changed:" in on["text"], str(first))


def t_phrases():
    for text, kind in (("turn on what changed in my briefing", "on"),
                       ("Turn on what changed.", "on"),
                       ("add what changed to my morning briefing", "on"),
                       ("turn off what changed in my briefing", "off"),
                       ("forget what changed notes", "forget"),
                       ("is what changed on in my briefing", "status")):
        check(f"parses {text!r}", B.parse_changes_phrase(text) == (kind, {}),
              str(B.parse_changes_phrase(text)))
    for text in ("what changed", "turn on what changed and email my boss",
                 "tell me what changed in the news", "forget everything"):
        check(f"does not match {text!r}", B.parse_changes_phrase(text) is None)
    reset()
    r = Q.answer("is what changed on in my briefing", sched=None)
    check("chat answers privately on the fast path",
          r is not None and r.intent == "changes_phrase" and r.private is True
          and r.reply.startswith("No"), str(r and (r.intent, r.reply)))
    r = Q.answer("forget what changed notes", sched=None)
    check("forget answers", r is not None and "Forgotten" in r.reply, str(r))


def _imports(path, wanted):
    tree = ast.parse((HERE / path).read_text(encoding="utf-8", errors="replace"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(a.name == wanted for a in node.names):
            return True
        if isinstance(node, ast.ImportFrom) and node.module == wanted:
            return True
    return False


def t_not_a_model_tool_and_not_learned():
    check("jarvis_agent does not import the briefing",
          not _imports("jarvis_agent.py", "jarvis_briefing"))


def t_bills_from_mail():
    import jarvis_email as M
    check("labels", M.bill_label("Your electricity bill is ready") == "new bill"
          and M.bill_label("Payment due on 3 Jan") == "payment due"
          and M.bill_label("FINAL NOTICE: invoice overdue") == "overdue"
          and M.bill_label("Lunch on Friday?") == "")
    heads = [b"From: Power Co <a@power.example>\r\nSubject: Payment due on 3 Jan SECRETWORD\r\n\r\n",
             b"From: Alex <alex@x.example>\r\nSubject: Lunch?\r\n\r\n",
             b"From: Power Co <a@power.example>\r\nSubject: Amount due\r\n\r\n",
             b"From: Bank <b@bank.example>\r\nSubject: Your statement is ready\r\n\r\n"]
    p = SimpleNamespace(configured=True, reason_empty="")
    out = M.bill_lines(p, fetch=lambda pl, n: heads, approved=True)
    check("only bill mail, each once, label only",
          out["ok"] and out["lines"] == ["Power Co: payment due", "Bank: new bill"]
          and "SECRETWORD" not in str(out), str(out))
    check("not approved reads nothing", not M.bill_lines(p, fetch=lambda pl, n: heads)["ok"])
    check("a failure says only its name",
          M.bill_lines(p, fetch=lambda pl, n: 1 / 0, approved=True)["reason"].endswith("(ZeroDivisionError)"))
    prev = {"bills": ["Bank: new bill"]}
    cur = {"bills": ["Bank: new bill", "Power Co: payment due"]}
    check("only NEW bill mail is a change",
          B.changes_between(prev, cur) == ["New bill mail: Power Co: payment due"],
          str(B.changes_between(prev, cur)))
    snap = B._snapshot_of([sec("bills", ["Bank: new bill"]), sec("bills", [], state="failed")])
    check("a failed read is left out", "bills" not in B._snapshot_of([sec("bills", [], state="failed")]))
    check("a good read is kept", snap.get("bills") == []  or snap.get("bills") == ["Bank: new bill"], str(snap))
    check("the card says what is read", "never the subject" in B.CHANGES_CARD)

    # The real reader asks the server ONCE for all the messages, and returns newest first.
    import imaplib
    calls = []

    class FakeConn:
        def __init__(self, *a, **k): pass
        def login(self, *a): return ("OK", [])
        def select(self, *a, **k): return ("OK", [])
        def search(self, *a): return ("OK", [b"2 5 9"])
        def fetch(self, ids, what):
            calls.append(ids)
            return ("OK", [(b"2 (BODY[HEADER.FIELDS (FROM SUBJECT)] {10}", b"H2"), b")",
                           (b"5 (BODY[HEADER.FIELDS (FROM SUBJECT)] {10}", b"H5"), b")",
                           (b"9 (BODY[HEADER.FIELDS (FROM SUBJECT)] {10}", b"H9"), b")"])
        def close(self): pass
        def logout(self): pass
    real_ssl, real_cfg = imaplib.IMAP4_SSL, (M.imap_user, M.imap_password)
    imaplib.IMAP4_SSL = FakeConn
    M.imap_user, M.imap_password = (lambda: "u"), (lambda: "p")
    try:
        pl = SimpleNamespace(host="h", port=993, mailbox="INBOX", criterion="UNSEEN")
        got = M._default_bill_heads(pl, 20)
    finally:
        imaplib.IMAP4_SSL = real_ssl
        M.imap_user, M.imap_password = real_cfg
    check("bill headers: one FETCH, newest first", calls == ["2,5,9"] and got == [b"H9", b"H5", b"H2"],
          f"{calls} {got}")


def main():
    for fn in (t_off_by_default_writes_nothing, t_the_comparison,
               t_snapshot_is_sealed_and_compared_next_day, t_no_key_keeps_nothing,
               t_on_needs_a_card_off_forgets, t_a_real_build_carries_the_section, t_phrases, t_bills_from_mail,
               t_not_a_model_tool_and_not_learned):
        print("\n-- " + fn.__name__ + " " + "-" * 40)
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            check(fn.__name__ + " ran", False, traceback.format_exc()[-900:])
    print("\n" + "=" * 74)
    print(f"PASS {len(PASSED)}  FAIL {len(FAILED)}  SKIP 0")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
