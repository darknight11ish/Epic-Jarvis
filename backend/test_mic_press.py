"""test_mic_press.py - the three-way "mic button while Atlas is busy" choice.

Run:  python3 backend/test_mic_press.py
"""
import os
import sys
import tempfile

import _where

_where.require_shipped("jarvis_mic_press.py", "jarvis_settings_registry.py",
                       "jarvis_quick.py")
os.environ["OPENJARVIS_CONFIG_DIR"] = tempfile.mkdtemp()

import jarvis_mic_press as MP            # noqa: E402

FAILS = []


RAN = []
def check(name, ok):
    RAN.append(name)
    print(("PASS  " if ok else "FAIL  ") + name)
    if not ok:
        FAILS.append(name)


class V:
    def __init__(self, allowed, outcome, tier="ask"):
        self.allowed, self.outcome, self.tier = allowed, outcome, tier


check("the default is queue", MP.mode() == "queue" and MP.DEFAULT == "queue")
code, out = MP.handle_post(MP.STATE_PATH, {"mode": "stop"})
check("a Settings tap changes it at once", code == 200 and MP.mode() == "stop")
check("a bad value is refused", MP.handle_post(MP.STATE_PATH, {"mode": "x"})[0] == 400)
check("an extra key is refused",
      MP.handle_post(MP.STATE_PATH, {"mode": "stop", "x": 1})[0] == 400)
code, got = MP.handle_get(MP.STATE_PATH)
check("GET says the choice and the three labels",
      got["mode"] == "stop" and [c["id"] for c in got["choices"]] == list(MP.MODES))
MP.state_path().write_text("not json", encoding="utf-8")
check("a damaged file is the default", MP.mode() == "queue")

held, asked = [], []
MP._spawn = lambda fn: held.append(fn)
for target in ("wait", "queue"):                      # both directions
    MP.set_mode("stop")
    held.clear()
    ok, waiting, words = MP.request_from_chat(target)
    check(f"chat to {target} waits for a card and writes nothing",
          ok and waiting and MP.mode() == "stop" and words == MP.WAITING)
    check("a second request says one card is waiting",
          MP.request_from_chat(target)[2] == MP.ONE_CARD)
    MP._gate = lambda a, d, p: (asked.append((a, d)), V(False, "denied"))[1]
    held[0]()
    check(f"a no leaves it alone ({target})", MP.mode() == "stop")
    held.clear()
    MP.request_from_chat(target)
    MP._gate = lambda a, d, p: V(True, "approved")
    held[0]()
    check(f"a yes changes it to {target}", MP.mode() == target)
check("the card is the ask-tier change-settings action",
      asked and asked[0][0] == "change_own_config" and asked[0][1]["leaves_this_pc"] is False)
MP._gate = lambda a, d, p: V(True, "approved", tier="notify")
held.clear()
MP.set_mode("stop")
MP.request_from_chat("wait")
held[0]()
check("a tier that is not ask never counts as a yes", MP.mode() == "stop")
ok, waiting, words = MP.request_from_chat("stop")
check("asking for what it already is raises no card", ok and not waiting)

import jarvis_settings_registry as R     # noqa: E402
import jarvis_quick as Q                 # noqa: E402

row = next(c for c in R.CHOICE_SETTINGS if c.key == "mic_press")
check("the chat row reaches the card, not a direct write",
      row.set is R.set_mic_press and row.options()["queue my message"] == "queue")
# The grammar is checked without running the answer (that would load the
# memory embedder); the row's own setter is what jarvis_quick then calls.
for say, want in (("set the mic button while atlas is busy to do nothing", "wait"),
                  ("change what the mic button does to queue my message", "queue"),
                  ("set what the mic button does to stop speaking and listen", "stop")):
    intent = Q.match(say)
    check(f"chat understands: {say}",
          intent is not None and intent.name == "settings_choice"
          and intent.f == {"key": "mic_press", "value": want})
MP.set_mode("stop")
held.clear()
out = row.set("wait")
check("the chat setter only raises a card", out.waiting and MP.mode() == "stop" and len(held) == 1)
MP._gate = lambda a, d, p: V(True, "approved")
held[0]()
check("...which on yes sets it", MP.mode() == "wait")

print(f"\n{len(RAN) - len(FAILS)} passed, 0 skipped, {len(FAILS)} failed")
if FAILS:
    sys.exit(1)
