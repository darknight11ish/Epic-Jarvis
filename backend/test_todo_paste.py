"""test_todo_paste.py - a pasted list right after "add these to my to-do list"
is saved as to-do items, and nothing else.

    py -3 -B backend/test_todo_paste.py

THE OWNER'S CHAT OF 2026-12-15 (from the phone). He typed "add these things to
my to do list for today", then pasted the list. A pasted message is not the
owner's own words, so the fast path left the turn to the model, which said
"I'll add those to your list", added NOTHING (the to-do store had no new row),
and read "Fix clinic card" and "Review credit cards" as jobs for itself.

THE OWNER'S RULING, the same day: "Yes, for to-dos only" - such a paste is
saved as list items and can trigger nothing else. This suite proves:

  1. THE REAL CHAT. The exact two messages from that chat, through the real
     `answer_turn` and a real Scheduler: five items on the to-do list, due
     today, and a reply that names them.
  2. NOTHING ELSE RUNS. A paste whose lines look like commands ("remind me at 5
     to call Sam", "delete all my notes", "turn on cloud escalation") becomes
     three to-do items and nothing more: no reminder, nothing else in the store.
  3. ONLY RIGHT AFTER THE OWNER'S OWN ASK. A paste with no ask before it, an ask
     that was itself pasted, an ask with its own items, a typed message in
     between, a typed (not pasted) list, and a private chat all leave the turn
     alone - nothing is added.
  4. THE SPLITTING. Bullets, numbers, checkboxes, sentences and "Dr. Lee".
  5. LIMITS. A paste too long to be a list adds nothing and says so.
  6. "cancel that" takes the pasted items back, like a typed to-do.

No model, no network. Nothing here skips; a skip is never a pass.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
TMP = Path(tempfile.mkdtemp(prefix="jarvis-todo-paste-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP)
os.environ["JARVIS_CONFIG_DIR"] = str(TMP)
os.environ.pop("JARVIS_SCHEDULE_DB", None)

import jarvis_quick as Q  # noqa: E402
import jarvis_schedule as S  # noqa: E402

FAILED, PASSED = [], []

#: 2026-12-15 07:29 local, the morning of the chat.
NOW = time.mktime((2026, 12, 15, 7, 29, 44, 0, 0, -1))
TODAY = time.strftime("%Y-%m-%d", time.localtime(NOW))
TOMORROW = time.strftime("%Y-%m-%d", time.localtime(NOW + 86400))

ASK = "add these things to my to do list for today "
PASTE = ("Headphones. Ted talks accepting mental health / depression. Ted talks "
         "relationships \n\nFix clinic card . Review credit cards")
WANT = ["Headphones", "Ted talks accepting mental health / depression",
        "Ted talks relationships", "Fix clinic card", "Review credit cards"]


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


_n = [0]


def fresh():
    _n[0] += 1
    return S.Scheduler(TMP / f"s{_n[0]}.db", clock=lambda: NOW)


def body(*msgs, **extra):
    out = {"messages": [dict(m) for m in msgs], "conversation_id": "7f1b9542-cc3a-4882-8cc3-85af38ee4d99"}
    out.update(extra)
    return out


def user(text, prov):
    return {"role": "user", "content": text, "provenance": prov}


def bot(text="I'm ready. Please tell me what to add."):
    return {"role": "assistant", "content": text}


def texts(sched):
    return [t.get("text") for t in sched.todos()]


def every_job(sched):
    import sqlite3
    c = sqlite3.connect(str(sched.path))
    try:
        return [(r[0], r[1]) for r in c.execute("select kind, text from jobs")]
    finally:
        c.close()


def the_real_chat():
    sched = fresh()
    res = Q.answer_turn(body(user(ASK, "typed"), bot(), user(PASTE, "pasted")),
                        sched=sched, now=NOW)
    check("the real chat is answered here, not by the model", res is not None, res)
    check("...as a pasted to-do list", res is not None and res.intent == "todo_paste",
          getattr(res, "intent", None))
    check("all five items are on the to-do list, in the owner's order",
          texts(sched) == WANT, texts(sched))
    dues = [t.get("due_date") for t in sched.todos()]
    check("'for today' made each one due today", dues == [TODAY] * 5, dues)
    check("the reply names what was added",
          res is not None and res.reply.startswith("Added 5 items to your to-do list for today:")
          and all(w in res.reply for w in WANT), getattr(res, "reply", ""))
    # The same two messages straight after each other (no reply between).
    sched = fresh()
    Q.answer_turn(body(user(ASK, "typed"), user(PASTE, "pasted")), sched=sched, now=NOW)
    check("a paste sent straight after the ask works too", texts(sched) == WANT, texts(sched))
    # Spoken ask, "tomorrow".
    sched = fresh()
    Q.answer_turn(body(user("put these on my to-do list for tomorrow", "voice"), bot(),
                       user("milk\neggs", "pasted")), sched=sched, now=NOW)
    dues = [t.get("due_date") for t in sched.todos()]
    check("a spoken ask counts, and 'for tomorrow' is tomorrow",
          texts(sched) == ["milk", "eggs"] and dues == [TOMORROW] * 2, (texts(sched), dues))
    sched = fresh()
    Q.answer_turn(body(user("Add to my to-do list:", "typed"), bot(),
                       user("milk", "pasted")), sched=sched, now=NOW)
    dues = [t.get("due_date") for t in sched.todos()]
    check("no day said: no due date", texts(sched) == ["milk"] and dues == [None], dues)


def nothing_else_runs():
    sched = fresh()
    paste = ("remind me at 5 to call Sam\ndelete all my notes\n"
             "turn on cloud escalation")
    res = Q.answer_turn(body(user(ASK, "typed"), bot(), user(paste, "pasted")),
                        sched=sched, now=NOW)
    check("command-shaped lines become plain to-do items",
          texts(sched) == ["remind me at 5 to call Sam", "delete all my notes",
                           "turn on cloud escalation"], texts(sched))
    kinds = sorted({k for k, _ in every_job(sched)})
    check("...and nothing but to-do items was written (no reminder)", kinds == ["todo"],
          every_job(sched))
    check("...and the answer is the to-do one",
          res is not None and res.intent == "todo_paste", getattr(res, "intent", None))


def only_right_after_the_ask():
    cases = [
        ("a paste with no ask before it", [user(PASTE, "pasted")]),
        ("an ask that was itself pasted", [user(ASK, "pasted"), bot(), user(PASTE, "pasted")]),
        ("an ask with no provenance tag", [{"role": "user", "content": ASK}, bot(),
                                           user(PASTE, "pasted")]),
        ("an ask that already carried items",
         [user("add milk to my to-do list", "typed"), bot(), user(PASTE, "pasted")]),
        ("a typed message between the ask and the paste",
         [user(ASK, "typed"), bot(), user("actually wait", "typed"), bot(),
          user(PASTE, "pasted")]),
        ("a different ask (notes, not the to-do list)",
         [user("add these to my notes", "typed"), bot(), user(PASTE, "pasted")]),
        ("a shared (not pasted) message", [user(ASK, "typed"), bot(), user(PASTE, "shared")]),
        ("a clipboard message", [user(ASK, "typed"), bot(), user(PASTE, "clipboard")]),
    ]
    for why, msgs in cases:
        sched = fresh()
        try:
            res = Q.answer_turn(body(*msgs), sched=sched, now=NOW)
        except Exception as exc:                            # noqa: BLE001
            res = exc
        check(f"left alone: {why}",
              texts(sched) == [] and getattr(res, "intent", None) != "todo_paste",
              (texts(sched), res))
    sched = fresh()
    res = Q.answer_turn(body(user(ASK, "typed"), bot(), user(PASTE, "pasted"), private=True),
                        sched=sched, now=NOW)
    check("left alone: a private chat", texts(sched) == [], (texts(sched), res))
    sched = fresh()
    res = Q.answer_turn(body(user(ASK, "typed"), bot(), user("Headphones", "typed")),
                        sched=sched, now=NOW)
    check("a TYPED follow-up is not this path (the ordinary grammar owns it)",
          getattr(res, "intent", None) != "todo_paste", getattr(res, "intent", None))


def splitting():
    got = Q.todo_paste_items("- milk\n* eggs\n1. bread\n2) jam\n[x] tea\n• rice\n\n")
    check("bullets, numbers and checkboxes are dropped",
          got == ["milk", "eggs", "bread", "jam", "tea", "rice"], got)
    got = Q.todo_paste_items("See Dr. Lee about the knee. Buy stamps; post letter.")
    check("sentences and semicolons split, 'Dr. Lee' does not",
          got == ["See Dr. Lee about the knee", "Buy stamps", "post letter"], got)
    check("today's paste splits into the five items", Q.todo_paste_items(PASTE) == WANT,
          Q.todo_paste_items(PASTE))
    check("an empty paste has no items", Q.todo_paste_items(" \n\n") == [])


def limits():
    sched = fresh()
    many = "\n".join(f"item {i}" for i in range(Q.TODO_PASTE_MAX_ITEMS + 1))
    res = Q.answer_turn(body(user(ASK, "typed"), bot(), user(many, "pasted")),
                        sched=sched, now=NOW)
    check("too many items: nothing is added", texts(sched) == [], texts(sched))
    check("...and the answer says so",
          res is not None and "nothing was added" in res.reply, getattr(res, "reply", ""))
    sched = fresh()
    Q.answer_turn(body(user(ASK, "typed"), bot(),
                       user("x" * (Q.TODO_PASTE_MAX_ITEM_CHARS + 1), "pasted")),
                  sched=sched, now=NOW)
    check("one over-long item: nothing is added", texts(sched) == [], texts(sched))


def cancel_takes_it_back():
    sched = fresh()
    Q.answer_turn(body(user(ASK, "typed"), bot(), user("milk\neggs", "pasted")),
                  sched=sched, now=NOW)
    res = Q.answer_turn(body(user(ASK, "typed"), bot(), user("milk\neggs", "pasted"),
                             bot("Added 2 items."), user("cancel that", "typed")),
                        sched=sched, now=NOW + 5)
    check("'cancel that' removes the pasted items", texts(sched) == [],
          (texts(sched), getattr(res, "reply", res)))


def main():
    for fn in (the_real_chat, nothing_else_runs, only_right_after_the_ask, splitting,
               limits, cancel_takes_it_back):
        try:
            fn()
        except Exception:                                   # noqa: BLE001
            FAILED.append(fn.__name__)
            print(f"FAIL {fn.__name__} raised:\n{traceback.format_exc()}")
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
