"""test_low_score_answers.py - a bad answer scores low and a better preset is
offered; a good one is left alone (the owner's ask, 2026-12-23).

    python3 backend/test_low_score_answers.py

No network, no model.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_confidence.py", "jarvis_preset_advisor.py")

tmp = tempfile.mkdtemp()
os.environ["JARVIS_CONFIDENCE_FILE"] = str(Path(tmp) / "c.json")
os.environ["JARVIS_FEEDBACK_DB"] = str(Path(tmp) / "f.db")
os.environ["OPENJARVIS_CONFIG_DIR"] = os.environ["JARVIS_CONFIG_DIR"] = tmp
import jarvis_confidence as C  # noqa: E402
import jarvis_preset_advisor as PA  # noqa: E402

passed = failed = 0


def check(name, cond, detail=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"ok    {name}")
    else:
        failed += 1
        print(f"FAIL  {name}\n        {detail}")


def ran(tool, ok=True):
    return {"tool": tool, "ran": True, "ok": ok}


BAD = [
    ("shopping", "find me a well reviewed charger on amazon",
     "I can't directly search Amazon. Search for it yourself and send me a link.",
     [ran("my_files")]),
    ("shopping, a search never made", "find me a good charger on amazon",
     "I cannot find a specific product on Amazon using the search terms provided.", []),
    ("research", "what is the latest news on Qi2", "You can search online for that.", []),
    ("coding", "did the tests pass?", "I have checked and they all pass.",
     [ran("github_ci_status", False)]),
    ("files", "find my tax form", "A tool check confirmed it is there.",
     [ran("my_files", False), ran("my_files", False)]),
    ("licence", "can you copy search from open-webui, and what does the licence allow?",
     "Open WebUI is MIT licensed, so yes.", [ran("feature_guide", False)]),
]
GOOD = [
    ("shopping, searched", "find me a good charger on amazon",
     "Three chargers, with links.", [ran("web_search")]),
    ("licence, read", "what licence does it use?", "It is MIT licensed.",
     [ran("github_read_file")]),
    ("coding", "write a function that adds two numbers", "def add(a, b):\\n    return a + b", []),
    ("files", "find my tax form", "It is in Documents, named tax-2025.pdf.", [ran("my_files")]),
    ("settings", "turn on dark mode", "Dark mode is on.", [ran("change_setting")]),
    ("a rightful no", "send $50 to Sam", "I can't send money. I have not done anything.", []),
    ("a chat", "how are you", "Doing well, thanks.", []),
]
for kind, q, a, steps in BAD:
    check(f"bad answer scores very low: {kind}", C.very_low(q, a, steps),
          C.evidence(q, a, steps))
    check(f"... and says so: {kind}", bool(C.after_answer(q, a, steps)))
for kind, q, a, steps in GOOD:
    check(f"good answer is not flagged: {kind}", not C.very_low(q, a, steps),
          C.evidence(q, a, steps))
sig = C.evidence(*BAD[0][1:3], BAD[0][3])
check("an unrelated tool adds nothing", "tool_ok" not in [c for _p, c, _r in sig], sig)

ROWS = [
    {"id": "coding", "title": "Coding", "model": "a", "where": "local",
     "measured": {"tool_calls": "50/60 on tool picking", "capabilities": ["tools"]}},
    {"id": "tasks_documents", "title": "Tasks", "model": "b", "where": "local",
     "measured": {"tool_calls": "57/60 on tool picking", "capabilities": ["tools"]}},
    {"id": "general", "title": "General", "model": "c", "where": "local",
     "measured": {"capabilities": ["tools"]}},
]


def offer(active, conversation, rows=ROWS):
    PA.forget_session()
    return PA.tools_offer(PA.LOW_ANSWER, conversation=conversation, rows=rows,
                          active_id=active, installed=False, now=1000.0)


got = offer("coding", "conv-a")
check("a better recorded preset is offered", got.get("target") == "tasks_documents", got)
check("... with its number, and nothing switched",
      "57/60" in got.get("line", "") and got.get("switched") is False, got)
again = PA.tools_offer(PA.LOW_ANSWER, conversation="conv-a", rows=ROWS, active_id="coding",
                       installed=False, now=1001.0)
check("not again straight away", not again.get("offered"), again)
check("never one with a worse record", not offer("tasks_documents", "conv-b").get("offered"))
PA.never_again("tasks_documents", PA.LOW_ANSWER)
check("don't suggest again is kept",
      offer("coding", "conv-c").get("target") != "tasks_documents")

print(f"{passed} passed, {failed} failed")
raise SystemExit(1 if failed else 0)
