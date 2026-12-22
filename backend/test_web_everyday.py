"""test_web_everyday.py - everyday questions must be offered web search.

THE MEASURED FAILURE (the owner's phone, 2026-12-22). "what time does costco
close on Christmas eve" got no web tool and a guess; "find me a good deal on a
1tb ssd" was shown only my_files; "whats new with android this week" only the
calendar. Web search was offered only when the question said "web", "online",
"latest" or "news".

This is the repeatable set of everyday questions. Add the owner's own misses to
it. It drives the real `_new_offer`/`_fill_offer` path, with no model, no
network and no live config. It proves what the model is OFFERED and told, not
what a model then chooses - that part is checked on the PC.

    python3 test_web_everyday.py
"""
import sys
import tomllib
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_agent.py", "jarvis_search.py")
sys.path.append(str(HERE / "rebuilt"))
import jarvis_agent as AG  # noqa: E402
import jarvis_search as S  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


#: Needs the live web: offered web_search AND told to use it.
FRESH = (
    "what time does costco close on Christmas eve",
    "find me a good deal on a 1tb ssd",
    "whats new with android this week",
    "search the web for what time costco closes on christmas eve 2026",
    "look online for the latest android news this week",
    "who won the lions game last night",
    "how much is a ps5 right now",
    "is the new pixel out yet",
    "best pizza near me",
    "whats the price of gas today",
    "when does the next dune movie come out",
    "did openai release anything new",
    "what's the weather tomorrow",
    "is costco open christmas day",
)
#: Offered web_search (the model decides) but not told to search: wording with
#: typos the detector does not catch, how-to questions, ordinary chat.
OFFERED_ONLY = (
    "wats the latset iphone",
    "how do i fix a leaking p trap",
    "hello",
)
#: The owner's own things: never told to search.
OWN = (
    "what's on my calendar this week",
    "what did i say about my garden",
    "find my tax pdf",
    "what's new in my inbox",
    "what time is my dentist appointment",
    "what's the latest on my project",
    "remind me to call mom tomorrow",
    "set a timer for 10 minutes",
    "what is 15% of 80",
    "turn off the lights",
)


def shipped_tools(extra=()):
    cfg = tomllib.loads((HERE / "rebuilt" / "jarvis-framework.toml")
                        .read_text(encoding="utf-8"))
    return AG.offered_tools(list(cfg["tools"]["enabled"]) + list(extra))


def shown(names, question):
    offer = AG._new_offer(names)
    offer["short"] = False
    AG._fill_offer(offer, names, question=question)
    return offer["shown"]


def t_every_question_is_offered_web_search():
    for label, names in (("fresh install", shipped_tools()),
                         ("more tools on", shipped_tools(("calendar_read", "read_web_page",
                                                           "read_web_pages")))):
        for q in FRESH + OFFERED_ONLY:
            check(f"{label}: offers web_search: {q}", "web_search" in shown(names, q),
                  shown(names, q))


def t_look_alikes_do_not_hide_it():
    names = shipped_tools(("calendar_read",))
    got = shown(names, "find me a good deal on a 1tb ssd")
    check("a shopping question is not shown my_files", "my_files" not in got, got)
    got = shown(names, "whats new with android this week")
    check("an android news question is not shown the calendar", "calendar_read" not in got, got)
    got = shown(names, "what's on my calendar this week")
    check("a calendar question still gets the calendar", "calendar_read" in got, got)
    got = shown(names, "find my tax pdf")
    check("a file question still gets my_files", "my_files" in got, got)


def t_which_questions_are_told_to_search():
    for q in FRESH:
        check(f"told to search: {q}", S.wants_fresh(q))
    for q in OFFERED_ONLY + OWN:
        check(f"not told to search: {q}", not S.wants_fresh(q))


def t_web_search_off_stays_off():
    names = [n for n in shipped_tools() if n != "web_search"]
    got = shown(names, "what time does costco close on Christmas eve")
    check("switched off: never offered", "web_search" not in got, got)


def t_the_note():
    msgs = [{"role": "system", "content": "x"},
            {"role": "user", "content": "who won last night"}]
    on = AG.with_web_note(msgs, True)
    check("the note sits just before the question",
          len(on) == 3 and on[1]["role"] == "system" and "web_search" in on[1]["content"]
          and on[2] == msgs[-1], on)
    check("off leaves the messages as they were", AG.with_web_note(msgs, False) == msgs)
    dressed = AG.dress_messages(msgs, manner="auto", web_note=True, crisis=True)
    check("never on a crisis turn",
          not any(m.get("content") == AG._WEB_NOTE for m in dressed))


if __name__ == "__main__":
    for fn in (t_every_question_is_offered_web_search, t_look_alikes_do_not_hide_it,
               t_which_questions_are_told_to_search, t_web_search_off_stays_off, t_the_note):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
