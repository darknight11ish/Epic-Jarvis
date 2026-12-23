"""'Why did you crash?' is answered from the desktop's notes, without the model."""
import json
import os
import sys
import tempfile
import time

import _where

_where.require_shipped("jarvis_quick.py")

import jarvis_quick as Q  # noqa: E402

FAILED = []


def check(name, ok, got=None):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f" -> {got!r}"))
    if not ok:
        FAILED.append(name)


with tempfile.TemporaryDirectory() as tmp:
    os.environ["JARVIS_DESKTOP_LOG_DIR"] = tmp
    check("no notes: says so", "no crash" in Q._run_went_wrong(False).reply)
    check("a bare 'what went wrong' is left to the model with nothing noted",
          Q._went_wrong_intent("What went wrong?") is None)
    with open(os.path.join(tmp, "crash-notes.json"), "w", encoding="utf-8") as fh:
        json.dump([{"when": int(time.time()) - 60, "source": "desktop",
                    "kind": "bad_shutdown", "detail": "Last lines"}], fh)
    for said in ("Why did you crash?", "did atlas crash", "what went wrong"):
        check(f"{said!r} is taken", Q._went_wrong_intent(said) is not None)
    check("a question about the owner's own code is not",
          Q._went_wrong_intent("why did my script crash") is None)
    check("'what went wrong today?' is taken", Q._went_wrong_intent("What went wrong today?") is not None)
    check("... and an old note is not called today's",
          "no crash or hang noted today" in Q._run_went_wrong(False, True).reply
          or "newest first" in Q._run_went_wrong(False, True).reply)
    reply = Q._run_went_wrong(False).reply
    check("the answer names what happened", "did not close properly" in reply and "Last lines" in reply, reply)
    check("a private chat goes to the model", Q._run_went_wrong(True) is None)

sys.exit(1 if FAILED else 0)
