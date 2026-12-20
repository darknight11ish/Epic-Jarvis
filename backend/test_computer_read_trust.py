"""test_computer_read_trust.py - "Reading a window you named" on the PC (the
owner's trust levels, 2026-12-12).

    python3 backend/test_computer_read_trust.py

Runs anywhere; no window, no model and no network. What it proves:
1. The line `computer_read_named` ships "ask" and is a row of its own on the
   "What asks first" page, in the "Your PC" group.
2. Only a plan of READ steps, in one window the owner named in their own
   words, in a turn nothing outside shaped, qualifies. Clicks, typing, a
   window they did not name, and a money, password, mail or messages window
   never do.
3. The agent skips the card only with the line loosened and Lockdown off,
   and then it is a no-card verdict, never an approval.
4. Chat and Atlas Live reach the row by name.
"""
from __future__ import annotations

import re
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_asks_first.py", "jarvis_ui_control.py", "jarvis_agent.py")
sys.path.append(str(HERE / "rebuilt"))

import jarvis_asks_first as AF  # noqa: E402
import jarvis_ui_control as U  # noqa: E402
import jarvis_agent as AG  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def plan_of(window, *actions, heavy=False, unmatched=()):
    steps = [U.Step(window=window, control=f"c{i}", automation_id="", action=a, heavy=heavy)
             for i, a in enumerate(actions)]
    return U.Plan(goal="g", window=window, steps=steps, unmatched=list(unmatched))


class Watch:
    def __init__(self, words, shaped=""):
        self.newest_own_words, self._shaped = words, shaped

    def note_needs_a_person(self):
        return self._shaped


def t_it_ships_asking_and_has_its_own_row():
    for p in (HERE / "rebuilt" / "jarvis-framework.toml",
              HERE.parent / "jarvis-backend" / "jarvis-framework.toml"):
        text = p.read_text(encoding="utf-8")
        check(f"{p.parent.name}: the line ships asking",
              re.search(r'^computer_read_named\s*=\s*"ask"', text, re.M) is not None)
    check("it is a switchable row", "computer_read_named" in AF.SWITCHABLE)
    groups = dict(AF.GROUPS)
    check("it has its own group", groups.get("Your PC") == ["computer_read_named"], groups.get("Your PC"))
    check("its note says it never clicks or types",
          "never a click or typing" in AF.NOTE_ROW["computer_read_named"])


def t_only_reads_of_a_named_window_qualify():
    words = "read what notepad says"
    check("reading Notepad, which you named",
          U.read_named_problem(plan_of("Untitled - Notepad", "read"), words, shaped=False) == "")
    check("two reads of it",
          U.read_named_problem(plan_of("Untitled - Notepad", "read", "read"), words, shaped=False) == "")
    for why, p, w, shaped in (
            ("a click", plan_of("Untitled - Notepad", "read", "click"), words, False),
            ("typing", plan_of("Untitled - Notepad", "type"), words, False),
            ("a heavy step", plan_of("Untitled - Notepad", "read", heavy=True), words, False),
            ("an unmatched step", plan_of("Untitled - Notepad", "read", unmatched=[{"control": "x"}]), words, False),
            ("no steps", plan_of("Untitled - Notepad"), words, False),
            ("too many steps", plan_of("Untitled - Notepad", *(["read"] * (U.MAX_READ_NAMED_STEPS + 1))), words, False),
            ("a window you did not name", plan_of("Calculator", "read"), words, False),
            ("a turn something outside shaped", plan_of("Untitled - Notepad", "read"), words, True),
            ("no words of yours", plan_of("Untitled - Notepad", "read"), "", False),
            ("a mail window, even named", plan_of("Inbox - Outlook", "read"), "read my outlook inbox", False),
            ("a bank window, even named", plan_of("Chase Bank - Chrome", "read"), "read the chase bank page", False),
            ("a messages window, even named", plan_of("WhatsApp", "read"), "read whatsapp", False)):
        check(f"{why} keeps its card", U.read_named_problem(p, w, shaped=shaped) != "", why)
    check("a short word does not name a window",
          not U.window_named("Go - Editor", "go read it"))
    check("a word inside another word does not name a window",
          not U.window_named("Paint", "repainting"))


def t_the_agent_asks_both_questions():
    words = "read what notepad says"
    p = plan_of("Untitled - Notepad", "read")
    real_tier, real_lock = AG._tier_of, AF.lockdown_on
    try:
        AF.lockdown_on = lambda: False
        AG._tier_of = lambda a: "ask"
        check("shipped asking: a card", AG._computer_without_card(p, Watch(words)) is False)
        AG._tier_of = lambda a: "auto" if a == AG.COMPUTER_READ_ACTION else "ask"
        check("line loosened: no card", AG._computer_without_card(p, Watch(words)) is True)
        check("... but never for a click",
              AG._computer_without_card(plan_of("Untitled - Notepad", "click"), Watch(words)) is False)
        AF.lockdown_on = lambda: True
        check("Lockdown on: a card", AG._computer_without_card(p, Watch(words)) is False)
        AF.lockdown_on = lambda: 1 / 0
        check("any error: a card", AG._computer_without_card(p, Watch(words)) is False)
    finally:
        AG._tier_of, AF.lockdown_on = real_tier, real_lock
    src = (HERE / "jarvis_agent.py").read_text(encoding="utf-8")
    check("the agent reads it only for control_computer",
          'computer_ok = name == "control_computer" and _computer_without_card(state, watch)' in src)
    check("... and it is a no-card verdict, never an approval",
          "verdict = _ComputerNoCard()" in src and AG._ComputerNoCard.request_id is None)


def t_chat_reaches_it_by_name():
    import jarvis_settings_registry as R
    import jarvis_quick as Q
    check("the spoken name finds the row",
          R.find_asks_first_target("reading a window i name") == "computer_read_named")
    got = Q.match("stop asking before reading a window i name")
    check("stop asking is the asks-first setting",
          got is not None and got.name == "settings_asks_first"
          and got.f.get("action") == "computer_read_named" and got.f.get("ask") is False, got)


RUN = [v for k, v in list(globals().items()) if k.startswith("t_") and callable(v)]


def main() -> int:
    for t in RUN:
        try:
            t()
        except Exception:
            FAILED.append(t.__name__)
            print(f"FAIL  {t.__name__} raised\n{traceback.format_exc()}")
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
