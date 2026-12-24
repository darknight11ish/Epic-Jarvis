"""test_chat_fixes_dec23.py - six chat failures from live testing on 2026-12-23.

    python3 backend/test_chat_fixes_dec23.py

No network, no model, temp files only.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_agent.py", "jarvis_quick.py")

tmp = tempfile.mkdtemp()
for name in ("OPENJARVIS_HOME", "JARVIS_HOME", "OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
    os.environ[name] = tmp
os.environ["JARVIS_RECEIPTS_DB"] = str(Path(tmp) / "r.db")
import jarvis_agent as A  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_receipts as R  # noqa: E402

passed = failed = 0


def check(name, cond, detail=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"ok    {name}")
    else:
        failed += 1
        print(f"FAIL  {name}\n        {detail}")


def watch(words):
    return A._TurnWatch([{"role": "user", "content": words}], None, tainted=False)


# A removal never turns into an add.
check("'take coffee off' is a removal", A._removal_only(watch("take coffee off my shopping list")))
check("'add coffee' is not", not A._removal_only(watch("add coffee to my shopping list")))
check("'replace tea with coffee' may add",
      not A._removal_only(watch("remove tea and add coffee")))
convo, steps = [], []
A._schedule_call("todo_add", {"text": "coffee"}, {"id": "c"}, convo, steps,
                 lambda *a, **k: None, watch("take coffee off my shopping list"))
check("the model's add is refused", steps[0]["ran"] is False
      and "nothing was added" in convo[-1]["content"], convo)

i = Q.match("start a shopping list for this week with eggs, coffee and rice")
check("starting a list adds its items, not opens an app", i is not None and i.name == "todo_add"
      and i.f.get("items") == ["eggs", "coffee", "rice"], i and (i.name, i.f))

i = Q.match("how much is a 17.5 percent tip on 64.80 split three ways?")
said = Q._run_tip(i.f).reply if i is not None and i.name == "tip" else ""
check("the tip answer opens with what each pays", said.startswith("25.38 each")
      and "11.34" in said and "3.78" in said, said)
check("a tip with no split", Q._run_tip(Q.match("what is 20% tip on $50").f).reply.startswith(
    "A 20% tip on 50.00 is 10.00, so 60.00"))

i = Q.match("What did you change on this PC today?")
check("asks for the changes, not release notes", i is not None and i.name == "changes_made", i)
check("'what's new' is left alone", getattr(Q.match("what's new"), "name", "") != "changes_made")
R.record("change_setting", "Turned web search off", before={"on": True}, after={"on": False})
got = Q._run_changes_made({}, time.time(), None)
check("the answer lists today's change", "Turned web search off" in got.reply and got.private,
      got.reply)
i = Q.match("undo the last change you made")
got = Q._run_changes_made(i.f, time.time(), "new-chat") if i else None
check("a new chat still knows the last change", got is not None
      and "Turned web search off" in got.reply, got and got.reply)

shown = ["web_search", "my_files"]
check("a current fact answered from memory is sent back to search",
      "web_search" in A.no_call_nudge("what is the latest version of Android, and when did it "
                                      "come out?", "Android 15.", shown))
check("something to buy too", "web_search" in A.no_call_nudge(
    "find me a well reviewed charger on amazon", "Send me a link.", shown))
check("rewording is not a lookup", A.no_call_nudge(
    "rewrite this politely: where is my invoice?", "Here is a version.", shown) == "")

print(f"{passed} passed, {failed} failed")
raise SystemExit(1 if failed else 0)
