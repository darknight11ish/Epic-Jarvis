#!/usr/bin/env python3
"""test_about_card.py - the "About you" card and the style card
(jarvis_about_card.py).

What this suite has to prove, and why each row exists:

* it is OFF by default, and while off no message exists and no draft is made;
* a draft is built only from current, non-sensitive, non-shared, non-tentative
  facts, pinned first, within the size cap - a guess or a plan never becomes a
  fact-shaped line;
* nothing reaches the card without the owner's yes (`approve`), and `reject`
  leaves the card as it was;
* Forget/Erase take their line with them (`reconcile`), in the card and in a
  waiting draft, and the owner's own lines are never touched;
* a draft never overwrites a line the owner wrote;
* the style card can only hold what the owner typed, so no fact text can reach
  a cloud lane through it, and it is capped;
* a missing or damaged file is "no card", never a crash.

Run: py -3 -B backend/test_about_card.py   (with JARVIS_BACKEND cleared)
"""

import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

PASSED, FAILED = [], []


def check(name, condition, detail=""):
    if condition:
        PASSED.append(name)
        print(f"ok   {name}")
    else:
        FAILED.append(name)
        print(f"FAIL {name}  {detail}")


def _fresh():
    folder = tempfile.mkdtemp(prefix="about-card-")
    os.environ["JARVIS_CONFIG_DIR"] = folder
    return Path(folder)


def _facts():
    return [
        {"id": 1, "text": "Lives in York", "meta": "{}"},
        {"id": 2, "text": "Prefers plain words", "meta": "{}"},
        {"id": 3, "text": "Is thinking about moving to Leeds", "meta": "{}"},
        {"id": 4, "text": "Has a card ending 4417", "meta": '{"sensitive": "money"}'},
        {"id": 5, "text": "Calls the printer the beast", "meta": '{"kind": "shared"}'},
        {"id": 6, "text": "Old address", "valid_to": time.time() - 100, "meta": "{}"},
        {"id": 7, "text": "Works on Atlas", "meta": {}},
        {"id": 8, "text": "", "meta": "{}"},
        {"id": 9, "text": "Supports the local football club", "meta": '{"quiet": true}'},
    ]


def t_off_by_default():
    _fresh()
    check("off by default", AC.enabled() is False)
    check("no message while off", AC.message() is None)
    r = AC.make_draft(_facts())
    check("no draft while off", r["changed"] is False and r.get("why") == "off", repr(r))
    check("no file written while off", not AC.path().exists())


def t_draft_rules():
    _fresh()
    lines = AC.build_draft(_facts(), pinned_ids=[2])
    texts = [x["text"] for x in lines]
    check("pinned fact comes first", texts[0] == "Prefers plain words", repr(texts))
    check("tentative plan left out", "Is thinking about moving to Leeds" not in texts)
    check("sensitive fact left out", "Has a card ending 4417" not in texts)
    check("shared joke left out", "Calls the printer the beast" not in texts)
    check("expired fact left out", "Old address" not in texts)
    check("a fact marked \"Don't bring this up\" left out (it would ride every turn)",
          "Supports the local football club" not in texts)
    check("empty fact left out", all(t for t in texts))
    check("current facts kept", {"Lives in York", "Works on Atlas"} <= set(texts), repr(texts))
    check("every fact line names its fact", all(x["fact_id"] for x in lines))
    big = [{"id": i, "text": "x" * 200, "meta": "{}"} for i in range(1, 100)]
    used = sum(len(x["text"]) + 3 for x in AC.build_draft(big))
    check("size cap holds", used <= AC.ABOUT_CHAR_CAP, str(used))


def t_nothing_without_a_yes():
    _fresh()
    AC.set_enabled(True)
    r = AC.make_draft(_facts(), pinned_ids=[2])
    check("a draft is made", r["changed"] and r["added"], repr(r))
    check("card still empty before approval", AC.message() is None)
    check("view shows the waiting draft", AC.view()["draft"] is not None)
    check("approve turns it into the card", AC.approve() is True)
    msg = AC.message()
    check("message exists after approval", bool(msg) and msg["role"] == "system")
    check("message holds the lines", "Prefers plain words" in msg["content"])
    r2 = AC.make_draft(_facts(), pinned_ids=[2])
    check("same facts, no new draft", r2["changed"] is False, repr(r2))
    check("approve with nothing waiting is False", AC.approve() is False)


def t_reject_keeps_the_card():
    _fresh()
    AC.set_enabled(True)
    AC.make_draft(_facts())
    AC.approve()
    before = AC.view()["about"]
    AC.make_draft(_facts() + [{"id": 9, "text": "Owns a bike", "meta": "{}"}])
    check("a change waits as a draft", AC.view()["draft"] is not None)
    check("reject returns True", AC.reject() is True)
    check("card unchanged after reject", AC.view()["about"] == before)
    check("draft gone after reject", AC.view()["draft"] is None)


def t_forget_takes_the_line():
    _fresh()
    AC.set_enabled(True)
    AC.make_draft(_facts())
    AC.approve()
    AC.add_own_line("Hates jargon")
    gone = AC.reconcile([2, 7])           # facts 1 was forgotten
    check("a forgotten fact's line goes", gone == 1, str(gone))
    texts = AC.view()["about"]
    check("forgotten line is gone", "Lives in York" not in texts, repr(texts))
    check("the owner's own line stays", "Hates jargon" in texts)
    AC.make_draft(_facts())
    AC.reconcile([7])
    d = AC.view()["draft"] or []
    check("a waiting draft is cleaned too", "Prefers plain words" not in d, repr(d))


def t_owner_lines_win():
    _fresh()
    AC.set_enabled(True)
    AC.add_own_line("Likes multiple choice")
    AC.make_draft(_facts())
    AC.approve()
    texts = AC.view()["about"]
    check("owner line kept beside the facts", "Likes multiple choice" in texts, repr(texts))
    AC.make_draft([])
    AC.approve()
    check("owner line survives an empty draft",
          "Likes multiple choice" in AC.view()["about"])
    check("owner can remove any line", AC.remove_line("Likes multiple choice") is True)
    check("removing a missing line is False", AC.remove_line("nope") is False)


def t_style_card_holds_no_facts():
    _fresh()
    AC.set_enabled(True)
    AC.make_draft(_facts())
    AC.approve()
    check("style card empty by default", AC.style_message() is None)
    check("style lines set", AC.set_style_lines(["Use plain words", "Offer multiple choice"]))
    msg = AC.style_message()
    check("style message exists", bool(msg))
    body = msg["content"]
    check("style card has the owner's words", "plain words" in body)
    check("no fact text in the style card",
          not any(t in body for t in ("Lives in York", "Works on Atlas", "Prefers plain words")))
    check("over-size style card refused", AC.set_style_lines(["y" * 240, "z" * 240, "w" * 240]) is False)
    check("style kept after a refused write", "plain words" in AC.style_message()["content"])


def t_damaged_file_is_no_card():
    folder = _fresh()
    (folder / AC.FILE_NAME).write_text("{not json", encoding="utf-8")
    check("damaged file: no message", AC.message() is None)
    check("damaged file: off", AC.enabled() is False)
    (folder / AC.FILE_NAME).write_text('{"enabled": true, "about": [{"text": "x", "by": "fact"}]}',
                                       encoding="utf-8")
    check("fact line without a fact is refused", AC.view()["about"] == [])


def t_turning_off_keeps_the_card():
    _fresh()
    AC.set_enabled(True)
    AC.make_draft(_facts())
    AC.approve()
    AC.set_enabled(False)
    check("off: no message", AC.message() is None)
    AC.set_enabled(True)
    check("back on: the old card returns", AC.message() is not None)


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("t_") and callable(fn):
            fn()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


try:
    import jarvis_about_card as AC
except Exception as exc:  # noqa: BLE001
    print(f"FAIL the module could not be imported: {type(exc).__name__}: {exc}")
    sys.exit(1)

if __name__ == "__main__":
    sys.exit(main())
