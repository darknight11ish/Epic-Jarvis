#!/usr/bin/env python3
"""test_match_style.py - "Match my style" (the owner's "All of the above",
2026-12-12).

    python3 -B backend/test_match_style.py   (with JARVIS_BACKEND cleared)

WHAT THE OWNER ASKED FOR. Short messages get short answers and casual ones get
casual replies, with ONE switch that turns it off - in Settings on both apps,
by chat, and by voice in Atlas Live.

WHAT THIS PROVES, without the owner's PC:

  1. The note: a short message, a casual one, both, and a long formal one
     (which adds NOTHING - matching never makes an answer longer).
  2. The switch: on by default, saved in manner.json through POST /api/manner,
     shown in GET /api/manner's `touches` list (the list both apps draw), and
     a bad value refused.
  3. The request: from a conversation's SECOND typed question the note is just
     above the question; the FIRST question's pinned request is unchanged; a
     spoken turn and a crisis turn never get it; switched off, nothing at all.
  4. The doors: "turn off matching my style" typed and the same words in a
     Live turn both write manner.json and say the same sentence.

WHAT IT DOES NOT PROVE: whether the 8B model on the PC really shortens or
relaxes its reply when told. That is a field test on the owner's PC.
"""
import atexit
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

_CFG = tempfile.TemporaryDirectory(prefix="match-style-cfg-")
_LOG = tempfile.TemporaryDirectory(prefix="match-style-log-")
_HOME = tempfile.TemporaryDirectory(prefix="match-style-home-")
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


def saved():
    try:
        return json.loads(M.settings_path().read_text(encoding="utf-8"))
    except Exception:
        return {}


def t_the_note():
    short = M.style_match_note("what time is it?")
    check("a short message asks for a short reply", M.STYLE_SHORT in short, short)
    check("...and is not called casual when it is not", M.STYLE_CASUAL not in short, short)
    casual = M.style_match_note("hey can u look up the weather for tomorrow in portland for me")
    check("chat shorthand reads as casual", M.STYLE_CASUAL in casual, casual)
    check("...and a long-ish message is not called short", M.STYLE_SHORT not in casual, casual)
    both = M.style_match_note("lol ok thx")
    check("short and casual together give both halves",
          M.STYLE_SHORT in both and M.STYLE_CASUAL in both, both)
    lower = M.style_match_note("whats the best way to clean a cast iron pan after cooking")
    check("all lower case with no full stop reads as casual", M.STYLE_CASUAL in lower, lower)
    formal = M.style_match_note(
        "Could you explain how the backup schedule decides which folders it copies first?")
    check("a longer, formal message adds nothing at all", formal == "", formal)
    check("the note says it is wording only", short.startswith(M.STYLE_PREFIX), short)
    check("the note keeps detail when the question needs it",
          "unless the question needs steps or detail" in short)
    check("nothing to match for empty, non-text or very long input",
          M.style_match_note("") == "" and M.style_match_note(None) == ""
          and M.style_match_note(["hi"]) == "" and M.style_match_note("hi " * 300) == "")
    check("the whole note stays small (under 220 characters)",
          len(both) < 220, len(both))


def t_the_switch():
    check("on by default (no manner.json yet)", M.touch_enabled("match_style") is True)
    view = M.view()
    rows = [t for t in view.get("touches", []) if t.get("id") == "match_style"]
    check("GET /api/manner lists the touch for both apps to draw",
          len(rows) == 1 and rows[0]["on"] is True and rows[0]["title"] == "Match my style",
          view.get("touches"))
    check("...with no old name in what the owner reads",
          "Jarvis" not in json.dumps(rows))
    code, out = M.handle_set({"match_style": False})
    check("POST /api/manner turns it off at once",
          code == 200 and M.touch_enabled("match_style") is False, (code, out))
    check("...saved in manner.json", saved().get("match_style") is False, saved())
    check("...and says so in plain words", "stop matching your style" in json.dumps(out), out)
    code, out = M.handle_set({"match_style": "no"})
    check("a value that is not true/false is refused", code == 400, (code, out))
    M.handle_set({"humor": True})
    check("changing humour does not reset the touch", M.touch_enabled("match_style") is False)
    M.handle_set({"match_style": True})
    check("...and back on", M.touch_enabled("match_style") is True)
    check("an unknown touch name is off and refused",
          M.touch_enabled("auto_approve") is False
          and M.handle_set({"auto_approve": True})[0] == 400)


def convo(*texts):
    msgs = []
    for i, t in enumerate(texts):
        msgs.append({"role": "user", "content": t})
        if i < len(texts) - 1:
            msgs.append({"role": "assistant", "content": "answer"})
    return msgs


def notes(out):
    return [m["content"] for m in out if m.get("role") == "system"
            and m.get("content", "").startswith(M.STYLE_PREFIX)]


def t_the_request():
    M.handle_set({"match_style": True})
    second = AG.dress_messages(convo("Tell me about my week please.", "lol ok thx"), manner=None)
    got = notes(second)
    check("a second typed question gets the note", len(got) == 1, got)
    users = [i for i, m in enumerate(second) if m.get("role") == "user"]
    note_at = next((i for i, m in enumerate(second)
                    if m.get("content", "").startswith(M.STYLE_PREFIX)), -1)
    check("...placed above the newest question, never first",
          0 < note_at < users[-1], (note_at, users))
    check("...and never stored: the caller's messages are untouched",
          all(not m["content"].startswith(M.STYLE_PREFIX)
              for m in convo("Tell me about my week please.", "lol ok thx")))
    first = AG.dress_messages(convo("lol ok thx"), manner=None)
    check("a FIRST question keeps its pinned request (no note)", notes(first) == [], notes(first))
    spoken = AG.dress_messages(convo("Tell me about my week please.", "lol ok thx"),
                               manner=None, spoken=True)
    check("a spoken turn never gets it (a transcript is not a style)",
          notes(spoken) == [], notes(spoken))
    crisis = AG.dress_messages(convo("Tell me about my week please.", "lol ok thx"),
                               manner=None, crisis=True)
    check("a crisis turn never gets it", notes(crisis) == [], notes(crisis))
    formal = AG.dress_messages(convo("hi", "Could you explain how the backup schedule decides "
                                           "which folders it copies first?"), manner=None)
    check("a long formal question adds nothing (0 tokens)", notes(formal) == [], notes(formal))
    M.handle_set({"match_style": False})
    off = AG.dress_messages(convo("Tell me about my week please.", "lol ok thx"), manner=None)
    check("switched off, nothing is added", notes(off) == [], notes(off))
    M.handle_set({"match_style": True})


def turn(text, live):
    msg = {"role": "user", "content": text, "provenance": "voice"}
    if live:
        msg["live"] = True
    return Q.answer_turn({"messages": [msg], "model": "m", "stream": False})


def t_chat_and_live():
    M.handle_set({"match_style": True})
    typed = turn("turn off matching my style", False)
    check("typed: 'turn off matching my style' is understood",
          typed is not None and M.touch_enabled("match_style") is False,
          None if typed is None else typed.reply)
    typed_reply = None if typed is None else typed.reply
    M.handle_set({"match_style": True})
    live = turn("turn off matching my style", True)
    check("Live: the same words turn it off too",
          live is not None and M.touch_enabled("match_style") is False,
          None if live is None else live.reply)
    check("...and both doors say the same sentence",
          live is not None and typed_reply == live.reply, (typed_reply,
                                                          None if live is None else live.reply))
    on = turn("turn on match my style", False)
    check("'turn on match my style' turns it back on",
          on is not None and M.touch_enabled("match_style") is True,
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
