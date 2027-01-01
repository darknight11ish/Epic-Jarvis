#!/usr/bin/env python3
"""Choosing a preset's context size by chat, and a slow load said honestly
(2026-12-04). Nothing is loaded: the apply is a stand-in.

    python3 test_preset_size_chat.py
"""
import sys
import tempfile
import threading
import os
from pathlib import Path

os.environ["JARVIS_CONFIG_DIR"] = tempfile.mkdtemp(prefix="preset-size-")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import jarvis_presets as P  # noqa: E402
import jarvis_quick as Q  # noqa: E402

PASSED = FAILED = 0


def check(name, cond, detail=""):
    global PASSED, FAILED
    if cond:
        PASSED += 1
    else:
        FAILED += 1
        print("FAIL", name, "|", detail)


def intent(text):
    return Q.match(text)


got = intent("load the general preset at 64k")
check("a size is taken with a load", got and got.name == "preset_switch"
      and got.f == {"name": "general", "context": 65536}, got)
got = intent("switch to the coding preset with 48k context")
check("... and with 'switch to'", got and got.f.get("context") == 49152, got)
got = intent("load the general preset")
check("a load with no size is as before", got and got.f == {"name": "general"}, got)
got = intent("load my layout preset at 5000")
check("a name that is no preset is left alone",
      got is None or got.name != "preset_switch", got)
for text in ("what context sizes can i load the general preset at?",
             "which sizes can i use for the coding preset",
             "what context sizes does the general preset have",
             "what sizes does the coding preset have and how fast is each",
             "what context sizes are available"):
    got = intent(text)
    check("sizes asked: " + text, got and got.name == "preset_sizes", got)
got = intent("is the preset loaded yet")
check("the status question", got and got.name == "preset_status", got)

said = Q._run_preset_sizes("general").reply
check("sizes and speeds are said", "32K" in said and "128K" in said
      and "tokens a second" in said, said)

calls = []
real = P.apply_from_body


def refuse(body):
    calls.append(body)
    P.set_window(body["preset"], body["context"])
    return 409, {"ok": False, "changed": False, "error": "denied"}


P.apply_from_body = refuse
before = P.chosen_window("general")
said = Q._run_preset_switch("general", 65536).reply
check("the size reaches the apply", calls == [{"preset": "general", "context": 65536}], calls)
check("a refused load keeps the old size",
      P.chosen_window("general") == before, P.chosen_window("general"))
check("... and says nothing changed", "nothing was changed" in said, said)
P.apply_from_body = real
said = Q._run_preset_switch("general", 12345).reply
check("an unmeasured size says which sizes exist", "not measured" in said, said)

hold = threading.Event()


def slow(body):
    hold.wait(10)
    return 200, {"ok": True}


P.apply_from_body = slow
Q.PRESET_CHAT_WAIT = 0.05
said = Q._run_preset_switch("general", 65536).reply
check("a slow load says it is still going", "Still applying" in said, said)
check("... the status says not yet", "Not yet" in Q._run_preset_status().reply)
check("... a second load waits its turn",
      "still applying" in Q._run_preset_switch("coding").reply)
hold.set()
for t in threading.enumerate():
    if t.name == "preset-from-chat":
        t.join(5)
check("... and then it says done", "done" in Q._run_preset_status().reply,
      Q._run_preset_status().reply)
P.apply_from_body = real

# 2026-12-31: a start-up load that failed said "ask to hear why", and asking
# answered that no preset had been asked for from chat.
Q._PRESET_JOB.clear()
P._LAST_LOAD.clear()
check("nothing loaded yet is said so", "No preset has been loaded" in Q._run_preset_status().reply)
P.apply_startup_preset = lambda: {"changed": True, "preset": "general",
                                  "startup_error": "the lane did not answer",
                                  "why": "the start-up preset (general) could not be loaded: the lane did not answer."}
P._startup_check_in_background()
said = Q._run_preset_status().reply
check("a failed start-up load is reported with its reason",
      "did not load" in said and "the lane did not answer" in said, said)
with P._Loading("general", timed=True) as mark:
    check("a load in progress is said", "Not yet" in Q._run_preset_status().reply)
    mark.result((200, {"changed": True}))
said = Q._run_preset_status().reply
check("a later good load replaces the failure", said.startswith("Yes"), said)

print(f"{PASSED} passed, {FAILED} failed")
sys.exit(1 if FAILED else 0)
