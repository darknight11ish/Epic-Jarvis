#!/usr/bin/env python3
"""test_live_hush.py - a spoken "stop" in Atlas Live quiets the voice only.

MEASURED IN THE 2026-12-13 LIVE RETEST ON THE OWNER'S PC: saying "Stop" in Live
ended Live and stopped the owner's other running work, because the bare word is
the chat grammar for Stop everything (`jarvis_quick._STOP_EVERYTHING`). Inside
Live a person says "stop" to a talking voice. This suite pins the fix:

* a Live turn whose words are a plain "stop"/"be quiet" answers `live_hush`,
  keeps Live open and never calls `jarvis_stop_all.stop_all`;
* "stop everything" / "stop all" said in Live still is Stop everything;
* a typed "stop" (not a Live turn) is untouched - still Stop everything;
* "Atlas, stop" is read like "Jarvis, stop".

Run: py -3 -B backend/test_live_hush.py   (with JARVIS_BACKEND cleared)
"""

from __future__ import annotations

import os
import sys
import tempfile
import traceback
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
_BASE = HERE.parent / "jarvis-backend"
if _BASE.is_dir() and str(_BASE) not in sys.path:
    sys.path.append(str(_BASE))

_CFG = tempfile.TemporaryDirectory(prefix="live-hush-cfg-")
os.environ["OPENJARVIS_CONFIG_DIR"] = _CFG.name

PASSED, FAILED = [], []


def check(name, condition, detail=""):
    if condition:
        PASSED.append(name)
        print(f"ok    {name}")
    else:
        FAILED.append(name)
        print(f"FAIL  {name}   {detail}")


import jarvis_quick as Q          # noqa: E402
import jarvis_stop_all as SA      # noqa: E402


def _turn(words, *, live):
    msg = {"role": "user", "content": words}
    if live:
        msg.update(provenance="voice", live=True)
    else:
        msg.update(provenance="typed")
    calls = []

    def fake_stop_all(by="", **_kw):
        calls.append(by)
        return {"said": "Stopped everything."}

    with mock.patch.object(SA, "stop_all", side_effect=fake_stop_all):
        res = Q.answer_turn({"messages": [msg]})
    return res, calls


def t_a_live_stop_quiets_the_voice_only():
    for words in ("stop", "Stop.", "stop talking", "be quiet", "that's enough",
                  "Atlas, stop", "hey atlas stop"):   # the old name left 2026-12-20
        res, calls = _turn(words, live=True)
        check(f"Live {words!r} answers live_hush",
              res is not None and res.intent == "live_hush",
              None if res is None else res.intent)
        check(f"...and never runs Stop everything ({words!r})", calls == [], calls)


def t_stop_everything_in_live_is_still_stop_everything():
    for words in ("stop everything", "stop all", "Stop all of it."):
        res, calls = _turn(words, live=True)
        check(f"Live {words!r} is still Stop everything",
              res is not None and res.intent == "stop_all" and calls == ["chat"],
              (None if res is None else res.intent, calls))


def t_a_typed_stop_is_unchanged():
    res, calls = _turn("stop", live=False)
    check("a typed 'stop' is still Stop everything",
          res is not None and res.intent == "stop_all" and calls == ["chat"],
          (None if res is None else res.intent, calls))
    res, calls = _turn("Atlas, stop", live=False)
    check("a typed 'Atlas, stop' reaches the same door as 'Jarvis, stop'",
          res is not None and res.intent == "stop_all", None if res is None else res.intent)


def t_the_hush_words_are_short_and_say_nothing_false():
    said = Q.LIVE_HUSH_SAID
    check("the Live stop answer is short", len(said.split()) <= 5, said)
    check("...and never claims Live ended or work stopped",
          "ended" not in said.lower() and "everything" not in said.lower(), said)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn) and fn.__module__ == "__main__":
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:
                FAILED.append(name)
                traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
