#!/usr/bin/env python3
"""test_pick_up.py - "Offer to pick up where we left off" (the owner's
"All of the above", 2026-12-12).

    python3 -B backend/test_pick_up.py   (with JARVIS_BACKEND cleared)

WHAT THE OWNER ASKED FOR. The last chat only, offered in one line when a new
chat starts - with a switch in Settings on both apps, by chat, and by voice in
Atlas Live.

WHAT THIS PROVES, without the owner's PC:

  1. The switch: on by default, saved in manner.json, listed in `touches`,
     and changing it never touches another personal touch.
  2. The doors: "turn off picking up where we left off" typed and in Live
     both turn it off with the same sentence; "turn on pick up where we left
     off" turns it back on.
  3. It adds nothing to the model's request: the offer is drawn by the apps,
     so no per-turn note mentions it.

WHAT IT DOES NOT PROVE: the line on each app's empty chat (the desktop's
hud-history.mjs and the phone's PickUpTest pin those), or a real tap on the
owner's PC and phone. That is a field test.
"""
import atexit
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

_CFG = tempfile.TemporaryDirectory(prefix="pick-up-cfg-")
_LOG = tempfile.TemporaryDirectory(prefix="pick-up-log-")
_HOME = tempfile.TemporaryDirectory(prefix="pick-up-home-")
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


def t_the_switch():
    check("on by default", M.touch_enabled("pick_up") is True)
    rows = [t for t in M.view().get("touches", []) if t.get("id") == "pick_up"]
    check("GET /api/manner lists it",
          len(rows) == 1 and rows[0]["title"] == "Offer to pick up where we left off", rows)
    check("...with a detail line that says it is one line only",
          rows and "one line" in rows[0].get("detail", ""), rows)
    code, out = M.handle_set({"pick_up": False})
    check("POST /api/manner turns it off", code == 200 and M.touch_enabled("pick_up") is False,
          (code, out))
    check("...without touching the other touches",
          M.touch_enabled("match_style") is True and M.touch_enabled("read_moment") is True)
    check("a value that is not true/false is refused", M.handle_set({"pick_up": "yes"})[0] == 400)
    M.handle_set({"pick_up": True})


def turn(text, live):
    msg = {"role": "user", "content": text, "provenance": "voice"}
    if live:
        msg["live"] = True
    return Q.answer_turn({"messages": [msg], "model": "m", "stream": False})


def t_chat_and_live():
    M.handle_set({"pick_up": True})
    typed = turn("turn off picking up where we left off", False)
    check("typed: 'turn off picking up where we left off' is understood",
          typed is not None and M.touch_enabled("pick_up") is False,
          None if typed is None else typed.reply)
    M.handle_set({"pick_up": True})
    live = turn("turn off picking up where we left off", True)
    check("Live: the same words turn it off too",
          live is not None and M.touch_enabled("pick_up") is False,
          None if live is None else live.reply)
    check("...and both doors say the same sentence",
          typed is not None and live is not None and typed.reply == live.reply)
    on = turn("turn on pick up where we left off", False)
    check("'turn on pick up where we left off' turns it back on",
          on is not None and M.touch_enabled("pick_up") is True,
          None if on is None else on.reply)


def t_nothing_sent_to_the_model():
    M.handle_set({"pick_up": True})
    msgs = [{"role": "user", "content": "Plan my week."},
            {"role": "assistant", "content": "answer"},
            {"role": "user", "content": "Add the dentist on Friday."}]
    out = AG.dress_messages(msgs, manner=None)
    said = " ".join(m.get("content", "") for m in out if m.get("role") == "system").lower()
    check("no note about picking up reaches the model", "left off" not in said
          and "pick up" not in said, said[:200])


def main() -> int:
    for fn in (t_the_switch, t_chat_and_live, t_nothing_sent_to_the_model):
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
