"""Settings-by-chat faults seen on the owner's phone (2026-12-31)."""
import os
import sys
import tempfile

HOME = tempfile.mkdtemp()
for _k in ("JARVIS_CONFIG_DIR", "LOCALAPPDATA", "APPDATA", "USERPROFILE", "HOME"):
    os.environ[_k] = HOME
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import jarvis_atlas_facts as AF          # noqa: E402
import jarvis_card_words as CW           # noqa: E402
import jarvis_manner as MN               # noqa: E402
import jarvis_quick as Q                 # noqa: E402
import jarvis_receipts as RC             # noqa: E402

PASSED = FAILED = 0


def check(name, ok):
    global PASSED, FAILED
    if ok:
        PASSED += 1
        print("ok   ", name)
    else:
        FAILED += 1
        print("FAIL ", name)


def intent(text):
    got = Q.match(text)
    return (got.name, got.f) if got else (None, {})


for said, key in (("turn off the heard sound", "heard_sound"),
                  ("turn off the thumbs up and down buttons", "answer_thumbs"),
                  ("turn off the thumb buttons", "answer_thumbs")):
    check(said, intent(said) == ("app_setting", {"key": key, "value": False}))

for said, way in (("talk at normal speed", "normal"), ("talk at a normal speed", "normal"),
                  ("A bit slower.", "slower"), ("talk a bit slower", "slower"),
                  ("voice speed faster", "faster"), ("speaking speed slower", "slower")):
    check(said, intent(said) == ("voice_speed", {"speed": way}))

for said, on in (("turn off haptics", False), ("turn on haptics", True)):
    reply = Q.answer(said, client_surface="phone").reply
    check(said + ": offers the way back, not a list of levels",
          "To undo it, say" in reply and "one of:" not in reply)

for said in ("be more funny", "be funnier", "be funny", "be a bit funnier"):
    check(said + " turns the dial, not the personality",
          intent(said) == ("personality_dial", {"name": "humor", "value": "more"}))

MN.set_dial("humor", 1)
preset = MN.current_personality()
Q.answer("be more funny", conversation="c1")
check("the dial went up one step", MN.dials().get("humor") == 2)
check("the personality is the same", MN.current_personality() == preset)

MN.set_dial("brevity", "balanced")
Q.answer("set brevity to concise", conversation="c1")
rows = [RC.get(r["receipt_id"]) for r in RC.recent(5)]
row = next((r for r in rows if r and r["summary"].startswith("Set brevity")), None)
check("the receipt is a short line", bool(row) and row["summary"] == "Set brevity to concise")
before, after = (row or {}).get("before"), (row or {}).get("after")
check("its before is not its after",
      "balanced" in str(before) and "concise" in str(after) and str(before) != str(after))

item = {"action": "undo_action", "detail": {"tool_name": "change_setting"},
        "prompt": RC.card_text({"summary": "Set voice speed to faster"})}
got = CW.name_the_model(item, {"title": "x", "summary": "y"})
check("the undo card names the change", "Set voice speed to faster" in got["title"])
item["detail"] = {"tool_name": "write_note"}
check("a note's undo stays unnamed on the lock screen",
      CW.name_the_model(item, {"title": "x"}) == {"title": "x"})

for said in ("what is new in the last 3 days", "what's new in the last several days",
             "what is new in the last two weeks"):
    check(said, intent(said)[0] == "recent_changes")
check("3 days is 3 days", AF._days_asked("new in the last 3 days") == 3)
check("two weeks is 14", AF._days_asked("new in the last two weeks") == 14)

print(f"\n{PASSED} passed, {FAILED} failed")
sys.exit(1 if FAILED else 0)
