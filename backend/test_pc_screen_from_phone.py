"""A PC-screen action asked from the phone says it is the PC's, FIRST.

The owner's ruling of 2026-12-12 ("Both your picks"): when the owner asks from
the phone for something that acts on the PC's screen - clicking in a Windows
program (`control_computer`) or driving a browser on the PC
(`browser_control`) - Atlas still does it on the PC, but says so first. This
suite proves the two places that is said, through ONE real `_one_call` with
only the tool's prepare() and the gate replaced:

1. the answer itself gets ONE plain line BEFORE the card is raised, once per
   turn however many such calls the turn makes;
2. the approval card's own words (its prompt and its detail text) start by
   naming the PC.

And what does not change: asked from the desktop, or with no surface at all,
or for any other tool, the card and the answer are exactly as before.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.pop("JARVIS_BACKEND", None)
_W = Path(tempfile.mkdtemp(prefix="jarvis-pc-screen-"))
os.environ.setdefault("OPENJARVIS_HOME", str(_W))
os.environ.setdefault("OPENJARVIS_CONFIG_DIR", str(_W))
os.environ.setdefault("JARVIS_SCHEDULE_DB", str(_W / "schedule.db"))

import jarvis_agent as AG          # noqa: E402
import jarvis_surface as S         # noqa: E402

P, F = [], []


def check(name, cond, detail=""):
    (P if cond else F).append(name)
    print(("ok    " if cond else "FAIL  ") + name
          + (("\n        " + repr(detail)) if detail and not cond else ""))


class _Denied:
    allowed, tier = False, "ask"
    outcome, reason, request_id = "denied", "", "req-1"

    def __init__(self, action):
        self.action = action


def one_call(name, surface, args, *, watch=None, events=None):
    """One real _one_call for `name`, its prepare() replaced, the gate denying."""
    events = events if events is not None else []
    tool = AG.TOOLS[name]
    real_prepare = tool.prepare
    tool.prepare = lambda a, *rest: (object(), "Click Save in Notepad")
    S.reset()
    if surface:
        S.set_current(surface)

    def gate(action, detail, prompt):
        events.append(("card", action, detail, prompt))
        return _Denied(action)

    try:
        AG._one_call({"id": "call-1",
                      "function": {"name": name, "arguments": json.dumps(args)}},
                     [name], [], [], gate, lambda text: None,
                     AG._Out(lambda data: None, sse=False),
                     lambda event, n, **kw: None,
                     watch=watch if watch is not None else AG._TurnWatch(),
                     tell_owner=lambda line: events.append(("line", line)))
    finally:
        tool.prepare = real_prepare
        S.reset()
    return events


COMPUTER = {"goal": "save the note", "window": "Untitled - Notepad",
            "requests": [{"control": "Save", "action": "click", "why": "save it"}]}


def t_the_phone_hears_it_is_the_pc_before_the_card():
    events = one_call("control_computer", S.PHONE, COMPUTER)
    kinds = [e[0] for e in events]
    check("asked from the phone, one line is said and then one card is raised",
          kinds == ["line", "card"], events)
    check("... and the line names the PC and the phone",
          events and events[0] == ("line", AG.ON_PC_FROM_PHONE_LINE), events)
    card = [e for e in events if e[0] == "card"]
    prompt = card[0][3] if card else ""
    check("the card's prompt starts by naming the PC",
          isinstance(prompt, str) and prompt.startswith(AG.ON_PC_CARD_PREFIX), prompt)
    detail = card[0][2] if card else {}
    text = json.dumps(detail, ensure_ascii=False)
    check("... and so do the card's own words", AG.ON_PC_CARD_PREFIX in text, text)


def t_once_per_turn():
    watch = AG._TurnWatch()
    events = []
    one_call("control_computer", S.PHONE, COMPUTER, watch=watch, events=events)
    one_call("control_computer", S.PHONE, COMPUTER, watch=watch, events=events)
    lines = [e for e in events if e[0] == "line"]
    check("two PC-screen calls in one turn say the line once",
          len(lines) == 1, events)


def t_the_desktop_and_no_surface_are_unchanged():
    for surface in (S.DESKTOP, None):
        events = one_call("control_computer", surface, COMPUTER)
        card = [e for e in events if e[0] == "card"]
        check("asked from %s: no line" % (surface or "nowhere known"),
              not [e for e in events if e[0] == "line"], events)
        check("... and the card's prompt does not name the phone",
              card and not str(card[0][3]).startswith(AG.ON_PC_CARD_PREFIX), events)


def t_only_the_pc_screen_tools():
    check("the PC-screen tools are the two that act on the PC's screen",
          AG.PC_SCREEN_TOOLS == frozenset({"control_computer", "browser_control"}),
          AG.PC_SCREEN_TOOLS)
    for name in ("control_phone", "shell_exec", "calculator"):
        S.reset()
        S.set_current(S.PHONE)
        try:
            check("%s from the phone is not a PC-screen tool" % name,
                  AG._on_pc_from_phone(name) is False)
        finally:
            S.reset()
    S.set_current(S.PHONE)
    try:
        check("browser_control from the phone is one",
              AG._on_pc_from_phone("browser_control") is True)
    finally:
        S.reset()
    check("the card prefix is added once, never twice",
          AG._on_pc_card(AG._on_pc_card("x")) == AG.ON_PC_CARD_PREFIX + "x")


def main() -> int:
    for t in (t_the_phone_hears_it_is_the_pc_before_the_card, t_once_per_turn,
              t_the_desktop_and_no_surface_are_unchanged, t_only_the_pc_screen_tools):
        print("\n--- %s ---" % t.__name__)
        try:
            t()
        except Exception as exc:                  # noqa: BLE001
            import traceback
            traceback.print_exc()
            check(t.__name__ + " raised", False, exc)
    print("\n%d passed, %d failed" % (len(P), len(F)))
    return 1 if F else 0


if __name__ == "__main__":
    sys.exit(main())
