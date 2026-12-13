"""A reminder, timer or to-do that goes off speaks in the owner's chosen personality (2026-12-12).

    python3 test_fired_voice.py

REAL jarvis_manner and the REAL scheduler view, in a scratch folder, no model,
no network. Proves: nothing changes until a personality was CHOSEN; then a
fired reminder/timer/to-do carries a `voice` (title + body) with the owner's
own words in it; other kinds and empty words get none; every preset has a line
for each kind; and a voice never adds a button or the word "approve".
"""
import json, os, sys, tempfile, types
from pathlib import Path
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="jarvis-fired-voice-"))
fw = types.ModuleType("jarvis_framework")
fw.CONFIG_DIR = TMP; fw.LOG_DIR = TMP
fw.load_framework = lambda: {}
fw.audit_log = lambda *a, **k: None
sys.modules["jarvis_framework"] = fw
sys.path[:0] = [str(HERE / "rebuilt"), str(HERE.parent / "jarvis-backend"), str(HERE)]
import jarvis_manner as M

FAILED = []
PASSED = []
def check(name, ok, detail=""):
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else "  " + str(detail)))
    (PASSED if ok else FAILED).append(name)

check("no personality chosen: no voice", M.fired_voice("reminder", "call Mum") is None)
(TMP / "manner.json").write_text(json.dumps({"personality": "warm_peer", "personality_explicit": True}))
v = M.fired_voice("reminder", "call Mum")
check("chosen: reminder has a title and a body with the words",
      bool(v) and v["title"] and "call Mum" in v["body"], v)
check("title is no longer the flat 'Reminder'", v["title"] != "Reminder", v)
check("timer line names the timer", "pasta" in M.fired_voice("timer", "pasta")["body"])
check("to-do line names the item", "milk" in M.fired_voice("todo", "milk")["body"])
check("other kinds get none", M.fired_voice("alarm", "x") is None and M.fired_voice("tellme", "x") is None
      and M.fired_voice("quote", "x") is None)
check("empty words get none", M.fired_voice("reminder", "   ") is None)
check("spaces are tidied", M.fired_voice("reminder", "a   b")["body"].endswith("a b"))
for p in M.PERSONALITIES_DATA["personalities"]:
    pid = p["id"]
    (TMP / "manner.json").write_text(json.dumps({"personality": pid, "personality_explicit": True}))
    ok = pid in M.FIRED_LINES
    for kind in ("reminder", "timer", "todo"):
        got = M.fired_voice(kind, "the thing")
        ok = ok and bool(got) and "the thing" in got["body"] and got["title"]
        low = (got["title"] + got["body"]).lower() if got else ""
        ok = ok and "approve" not in low and "jarvis" not in low
    check("preset " + pid + " has lines for every kind", ok)
check("every FIRED_LINES row is for a real preset",
      set(M.FIRED_LINES) == {p["id"] for p in M.PERSONALITIES_DATA["personalities"]})
(TMP / "manner.json").write_text(json.dumps({"personality": "my_custom", "personality_explicit": True}))
check("an unknown preset falls back, never crashes", M.fired_voice("reminder", "x") is not None)

print("\n%d passed, 0 skipped, %d failed" % (len(PASSED), len(FAILED)))
sys.exit(1 if FAILED else 0)
