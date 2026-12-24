"""test_chat_new_features.py - chat explains and changes newer features (2026-12-24).

    python -B backend/test_chat_new_features.py

The field test of 2026-12-23: Atlas did not know what Atlas Live is or how to end
it, "open faces" opened nothing, a Quick Settings tile was "set" that was not,
and one unowned part of a several-request message lost the settings in it.
RUNS ANYWHERE: no model, no network, fixed clock.
"""
from __future__ import annotations
import os, sys, tempfile, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_quick.py", "jarvis_agent.py", "jarvis_settings_registry.py")
_T = tempfile.mkdtemp()
os.environ["OPENJARVIS_HOME"] = _T
os.environ["OPENJARVIS_CONFIG_DIR"] = _T
os.environ.pop("JARVIS_BACKEND", None)
import jarvis_agent as A  # noqa: E402
import jarvis_live as L  # noqa: E402
import jarvis_quick as q  # noqa: E402

NOW = time.mktime(time.strptime("2026-12-24 10:00:00", "%Y-%m-%d %H:%M:%S"))
FAILS = []
RAN = []


def check(name, ok, why=""):
    RAN.append(name)
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else " :: " + str(why)))
    if not ok:
        FAILS.append(name)


def ask(text, **kw):
    return q.answer(text, now=NOW, conversation="t%d" % (abs(hash(text)) % 100000), **kw)


for text, must in (
        ("what is Atlas Live?", "End Live"),
        ("How do I start Atlas Live?", "press Live"),
        ("how do I end Atlas Live?", "Okay Atlas, that's all for now"),
        ("Hey Atlas, how do I stop Live?", "End Live"),
        ("are we in Atlas Live right now?", "off right now"),
        ("what's new in Live?", "Live"),
        ("start Atlas Live", "not started"),
        ("What are helpers?", "use helpers:"),
        ("do you have mini agents?", "use helpers:"),
        ("change my quick settings tiles", "nothing has been changed"),
        ("where is the update button?", "Settings, Updates"),
        ("can you show the steps you took?", "Steps under answers"),
        ("can you start a video by voice for me?", "watch this with me"),
        ("can your face hang out on my screen?", "hang out on my screen")):
    r = ask(text)
    check("explained: " + text, r is not None and r.intent == "howto" and must in r.reply,
          r and r.reply)

for text in ("open face models", "open faces", "open the faces window"):
    r = ask(text)
    check("opens Settings, not a program: " + text,
          r is not None and r.intent == "settings_open" and r.open_settings == "appearance-card",
          r and (r.intent, r.reply))

r = ask("set quick tile 1 to 10 minute timer", client_surface="phone")
check("phone tile is changed by asking",
      r is not None and r.app_setting == {"key": "quick_tile_1", "value": "timer"},
      r and (r.reply, r.app_setting))
r = ask("set quick tile 2 to nothing", client_surface="phone")
check("phone tile can be emptied",
      r is not None and r.app_setting == {"key": "quick_tile_2", "value": "none"}, r and r.app_setting)
r = ask("set quick tile 1 to 10 minute timer", client_surface="desktop")
check("the PC claims nothing about a phone tile",
      r is not None and r.app_setting is None and "phone app" in r.reply, r and r.reply)

r = ask("turn on steps under answers, turn on tokens and speed, and tell me what version you are")
check("app settings are done even when another part is not",
      r is not None and r.intent == "multi_request" and "steps under answers" in r.reply
      and "Not done:" in r.reply and "what version" in r.reply, r and r.reply)

# typed goodbye: only while Live is on, and only says ended when it ended
r = ask("Okay Atlas, that's all for now")
check("a goodbye with Live off is left to the model", r is None, r and r.reply)
stopped = []
L.ENGINE.status = lambda: {"on": True, "device": "phone", "minutes_left": 12}
L.ENGINE.stop = lambda why="owner", device=None: stopped.append(why) or {"stopped": True}
r = ask("Okay Atlas, that's all for now")
check("typed goodbye ends Live", r is not None and r.intent == "live_end_typed"
      and stopped == ["owner"] and "has ended" in r.reply, r and r.reply)
check("a bare bye is not taken", ask("bye") is None)
r = ask("are we in Atlas Live right now?")
check("says Live is on, and where", r is not None and "your phone" in r.reply, r and r.reply)
L.ENGINE.stop = lambda why="owner", device=None: {"stopped": False}
r = ask("stop live")
check("no claim when nothing stopped", r is not None and "has ended" not in r.reply, r and r.reply)

# "I checked my memory" with nothing searched is replaced, not left standing
got = A._retract_search_claim("I checked my memory just now. You have not said.", [])
check("bare unbacked memory claim replaced",
      got == "I have not searched my saved memory for this. You have not said.", got)
ran = [{"tool": "memory_search", "ran": True, "ok": True}]
check("a real search is left alone",
      A._retract_search_claim("I checked my memory.", ran) == "I checked my memory.")
check("a sentence saying more is left to the correction line",
      A._retract_search_claim("I checked my memory and found tea.", [])
      == "I checked my memory and found tea.")
check("the replacement is not itself read as a claim", A._search_claim_line(got, []) == "")

# which model: the lane the chosen preset chats on, not the configured one
import jarvis_presets as P  # noqa: E402
real = P.active_chat_url
P.active_chat_url = lambda default="": "http://127.0.0.1:11450"
try:
    check("the chat lane follows the preset",
          q._chat_ollama_read()["url"] == "http://127.0.0.1:11450", q._chat_ollama_read())
finally:
    P.active_chat_url = real

print("%d passed, 0 skipped, %d failed" % (len(RAN) - len(FAILS), len(FAILS)))
raise SystemExit(1 if FAILS else 0)
