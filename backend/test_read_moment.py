#!/usr/bin/env python3
"""test_read_moment.py - "Read the moment" (the owner's "All of the above",
2026-12-12).

    python3 -B backend/test_read_moment.py   (with JARVIS_BACKEND cleared)

WHAT THE OWNER ASKED FOR. Softer and shorter late at night, quicker in the
morning, extra short by voice - with a switch in Settings on both apps, by
chat, and by voice in Atlas Live.

WHAT THIS PROVES, without the owner's PC, at FIXED hours (never the clock of
the machine running it, so it passes at any time of day):

  1. The note for every hour: late night 22:00-04:59, morning 05:00-09:59,
     nothing in the daytime; a spoken turn adds the extra-short line.
  2. The switch: on by default, saved in manner.json, listed in `touches`.
  3. The request: from a conversation's second question, typed AND spoken;
     never a first question or a crisis turn; switched off, nothing.
  4. The doors: "turn off reading the moment" typed and in Live.

WHAT IT DOES NOT PROVE: how the 8B model on the PC changes its tone when told.
That is a field test on the owner's PC.
"""
import atexit
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

_CFG = tempfile.TemporaryDirectory(prefix="read-moment-cfg-")
_LOG = tempfile.TemporaryDirectory(prefix="read-moment-log-")
_HOME = tempfile.TemporaryDirectory(prefix="read-moment-home-")
_SAVED = {k: os.environ.get(k) for k in
          ("OPENJARVIS_CONFIG_DIR", "JARVIS_LOG_DIR", "OPENJARVIS_HOME", "JARVIS_HOME")}
os.environ["OPENJARVIS_CONFIG_DIR"] = _CFG.name
os.environ["JARVIS_LOG_DIR"] = _LOG.name
os.environ["OPENJARVIS_HOME"] = _HOME.name
os.environ["JARVIS_HOME"] = _HOME.name


def _restore_env():
    for key, was in _SAVED.items():
        if was is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = was
    for folder in (_CFG, _LOG, _HOME):
        folder.cleanup()


atexit.register(_restore_env)

from _where import require_shipped  # noqa: E402
require_shipped("jarvis_manner.py")
require_shipped("jarvis_agent.py")
require_shipped("jarvis_quick.py")
import jarvis_manner as M  # noqa: E402
import jarvis_agent as AG  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_settings_registry as _chat_card_R  # noqa: E402
# A setting asked for in chat shows a card first; this suite checks what
# happens once it is approved (test_chat_change_card.py proves the card).
_chat_card_R.CHAT_CARD_GATE = lambda action, detail, prompt: None

M._config_dir = lambda: Path(_CFG.name)

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + ("" if cond or detail == "" else f"  {detail!r}"))


def at_hour(h):
    """An epoch time whose LOCAL hour is `h`, today."""
    import time
    now = time.localtime()
    return time.mktime((now.tm_year, now.tm_mon, now.tm_mday, h, 30, 0, 0, 0, -1))


def t_the_note():
    late = [h for h in range(24) if M.MOMENT_LATE in M.moment_note(h)]
    check("late night is 22:00 to 04:59", late == [0, 1, 2, 3, 4, 22, 23], late)
    morning = [h for h in range(24) if M.MOMENT_MORNING in M.moment_note(h)]
    check("morning is 05:00 to 09:59", morning == [5, 6, 7, 8, 9], morning)
    check("a daytime typed turn adds nothing",
          all(M.moment_note(h) == "" for h in range(10, 22)))
    sp = M.moment_note(14, spoken=True)
    check("a spoken turn in the daytime gets the extra-short line only",
          M.MOMENT_SPOKEN in sp and M.MOMENT_LATE not in sp, sp)
    both = M.moment_note(23, spoken=True)
    check("late at night by voice: both lines", M.MOMENT_LATE in both
          and M.MOMENT_SPOKEN in both, both)
    check("the note says it is wording only", both.startswith(M.MOMENT_PREFIX))
    check("a bad hour adds nothing", M.moment_note(None) == "" and M.moment_note(24) == ""
          and M.moment_note(True) == "")
    check("the whole note stays small (under 260 characters)", len(both) < 260, len(both))


def t_the_switch():
    check("on by default", M.touch_enabled("read_moment") is True)
    rows = [t for t in M.view().get("touches", []) if t.get("id") == "read_moment"]
    check("GET /api/manner lists it", len(rows) == 1 and rows[0]["title"] == "Read the moment",
          rows)
    code, out = M.handle_set({"read_moment": False})
    check("POST /api/manner turns it off", code == 200 and M.touch_enabled("read_moment") is False,
          (code, out))
    check("...without touching Match my style", M.touch_enabled("match_style") is True)
    check("a value that is not true/false is refused",
          M.handle_set({"read_moment": 1})[0] == 400)
    M.handle_set({"read_moment": True})


def convo(*texts):
    msgs = []
    for i, t in enumerate(texts):
        msgs.append({"role": "user", "content": t})
        if i < len(texts) - 1:
            msgs.append({"role": "assistant", "content": "answer"})
    return msgs


def notes(out):
    return [m["content"] for m in out if m.get("role") == "system"
            and m.get("content", "").startswith(M.MOMENT_PREFIX)]


def t_the_request():
    M.handle_set({"read_moment": True})
    two = convo("Plan my week, please.", "Could you add the dentist on Friday afternoon?")
    late = AG.with_moment_note(two, now=at_hour(23))
    check("late at night, a second question gets the note", len(notes(late)) == 1, notes(late))
    users = [i for i, m in enumerate(late) if m.get("role") == "user"]
    at = next(i for i, m in enumerate(late) if m.get("content", "").startswith(M.MOMENT_PREFIX))
    check("...above the newest question, never first", 0 < at < users[-1], (at, users))
    check("in the daytime a typed turn gets nothing",
          notes(AG.with_moment_note(two, now=at_hour(14))) == [])
    check("a spoken turn gets the extra-short line in the daytime",
          M.MOMENT_SPOKEN in " ".join(notes(AG.with_moment_note(two, spoken=True,
                                                                now=at_hour(14)))))
    check("a first question gets nothing, even late at night",
          notes(AG.with_moment_note(convo("hi"), now=at_hour(23))) == [])
    check("a crisis turn gets nothing",
          notes(AG.with_moment_note(two, crisis=True, now=at_hour(23))) == [])
    M.handle_set({"read_moment": False})
    check("switched off, nothing", notes(AG.with_moment_note(two, spoken=True,
                                                             now=at_hour(23))) == [])
    M.handle_set({"read_moment": True})
    spoken_req = AG.dress_messages(two, manner=None, spoken=True)
    check("dress_messages gives a spoken follow-up the line, wherever the clock is",
          any(M.MOMENT_SPOKEN in n for n in notes(spoken_req)), notes(spoken_req))
    check("...and the spoken note stays nearer the question",
          spoken_req.index(next(m for m in spoken_req
                                if m.get("content", "").startswith(M.MOMENT_PREFIX)))
          < spoken_req.index(next(m for m in spoken_req if m.get("content") == AG.SPOKEN_NOTE)))


def turn(text, live):
    msg = {"role": "user", "content": text, "provenance": "voice"}
    if live:
        msg["live"] = True
    return Q.answer_turn({"messages": [msg], "model": "m", "stream": False})


def t_chat_and_live():
    M.handle_set({"read_moment": True})
    typed = turn("turn off reading the moment", False)
    check("typed: 'turn off reading the moment' is understood",
          typed is not None and M.touch_enabled("read_moment") is False,
          None if typed is None else typed.reply)
    M.handle_set({"read_moment": True})
    live = turn("turn off reading the moment", True)
    check("Live: the same words turn it off too",
          live is not None and M.touch_enabled("read_moment") is False,
          None if live is None else live.reply)
    check("...and both doors say the same sentence",
          typed is not None and live is not None and typed.reply == live.reply)
    on = turn("turn on read the moment", False)
    check("'turn on read the moment' turns it back on",
          on is not None and M.touch_enabled("read_moment") is True,
          None if on is None else on.reply)


def main() -> int:
    for fn in (t_the_note, t_the_switch, t_the_request, t_chat_and_live):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 - a crash is a failure, said plainly
            import traceback
            traceback.print_exc()
            check(f"{fn.__name__} ran to the end", False, repr(exc))
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
