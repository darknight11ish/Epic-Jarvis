"""jarvis_test_with_me: Atlas walks the owner through one feature at a time.

Run: python3 test_test_with_me.py
"""
import os
import sys
import tempfile
from pathlib import Path

import _where

_where.require_shipped("jarvis_review_runner.py", "jarvis_test_with_me.py", "jarvis_quick.py")
TMP = tempfile.mkdtemp(prefix="test_with_me_")
os.environ["OPENJARVIS_CONFIG_DIR"] = TMP

import jarvis_review_runner as R  # noqa: E402
import jarvis_test_with_me as T  # noqa: E402

R._config_dir = lambda: Path(TMP)
ROWS = [{"id": "a", "title": "Old one", "what": "Does A.", "where": "Settings."},
        {"id": "b", "title": "New one", "what": "Does B.", "where": "Say hi.", "asks": "A card.",
         "limit": "Off by default."}]
T._rows = lambda: ROWS
FAILS = []


RAN = []
def check(name, cond):
    RAN.append(name)
    print(("  ok   " if cond else "  FAIL ") + name)
    if not cond:
        FAILS.append(name)


check("nothing to react to before a test starts", T.parse("it works") is None)
check("start is understood", T.parse("test a feature with me") == {"act": "start"})
got = T.start()
check("the newest feature comes first", got["feature"] == "b")
check("the step says where, what to expect and the limit",
      all(x in got["text"] for x in ("Say hi.", "A card.", "Off by default.")))
check("now verdicts are understood", T.parse("It doesn't work.") == {"act": "broken"})
check("a wanted change is understood", T.parse("I want it to be shorter")["want"] == "be shorter")
r = T.record("confusing", "say it plainly")
check("verdict recorded", r["ok"] and T.load()["done"]["b"]["wants"] == ["say it plainly"])
check("a later note is added", T.add_want("add a picture")["ok"] and len(T.load()["done"]["b"]["wants"]) == 2)
check("the next feature skips the tested one", T.start()["feature"] == "a")
T.record("works")
check("all tested says so", T.start()["feature"] is None)
check("test again starts over", T.start(again=True)["feature"] == "b")
T.finish()
check("stop leaves nothing in progress", not T.active())
check("results are listed", T.view()["tested"] == 0 and T.chat("show").startswith("We have not"))
check("route works", T.handle_post({"act": "start"})[0] == 200
      and T.handle_post({"act": "nonsense"})[0] == 400)
check("the runner route reaches it", R.handle_post({"do": "test", "act": "stop"})[0] == 200
      and "test" in R.view())
check("no apply function exists", not any(n in dir(T) for n in ("apply", "install_change")))
if FAILS:
    print("\nFAILED: %s" % FAILS)
print(f"\n{len(RAN) - len(FAILS)} passed, 0 skipped, {len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
