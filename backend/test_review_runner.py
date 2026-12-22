"""jarvis_review_runner and its gap step: the self-review only suggests.

Run: python3 test_review_runner.py
"""
import os
import sys
import tempfile

import _where

_where.require_shipped("jarvis_review_runner.py", "jarvis_review_steps.py")
TMP = tempfile.mkdtemp(prefix="review_")
os.environ["OPENJARVIS_CONFIG_DIR"] = TMP
sys.modules.pop("jarvis_framework", None)

import jarvis_review_runner as R  # noqa: E402
import jarvis_review_steps as S  # noqa: E402

R._config_dir = lambda: __import__("pathlib").Path(TMP)
FAILS = []


RAN = []
def check(name, cond):
    RAN.append(name)
    print(("  ok   " if cond else "  FAIL ") + name)
    if not cond:
        FAILS.append(name)


def fresh():
    R.STEPS.clear()
    R.STEP_MODULES = ()
    try:
        os.remove(R.path())
    except FileNotFoundError:
        pass


def rows(*keys):
    return [{"key": k, "title": "T " + k, "detail": "d", "suggestion": "s " + k} for k in keys]


fresh()
order = []
R.register_step("b", "B", lambda c: order.append("b") or rows("2"), order=20)
R.register_step("a", "A", lambda c: order.append("a") or rows("1"), order=10)
out = R.run("asked", standby=lambda: False)
check("steps run one after another, in order", order == ["a", "b"] and out["ran"] == ["a", "b"])
check("findings are kept", out["new"] == 2 and len(R.view()["findings"]) == 2)
out = R.run("asked", standby=lambda: False)
check("the same finding is not new twice", out["new"] == 0)

fid = R.finding_id("a", "1")
R.mark(fid, "no")
R.run("asked", standby=lambda: False)
check("a turned-down suggestion stays gone", all(r["id"] != fid for r in R.open_findings()))
try:
    R.mark(fid, "approve")
    check("there is no other mark", False)
except ValueError:
    check("there is no other mark", True)
check("marking a missing id says so", R.handle_post({"do": "mark", "id": "x", "mark": "no"})[0] == 404)

fresh()
R.register_step("a", "A", lambda c: rows("1"))
R.register_step("m", "M", lambda c: rows("2"), needs_model=True, order=200)
out = R.run("asked", standby=lambda: True)
check("on standby a model step is skipped, not run",
      out["ran"] == ["a"] and "standby" in out["skipped"]["m"])

fresh()
ran = []
stop = []
R.register_step("a", "A", lambda c: ran.append("a") or stop.append("typing") or [], order=1)
R.register_step("b", "B", lambda c: ran.append("b") or [], order=2)
out = R.run("auto", gate=lambda: stop[0] if stop else "", standby=lambda: False)
check("a closed gate stops the run", out["stopped"] == "typing" and ran == ["a"])
check("the cut-short step and the rest are kept", R.load()["queue"] == ["a", "b"])
ran.clear()
stop.clear()
R.register_step("a", "A", lambda c: ran.append("a") or [], order=1)
out = R.run("auto", gate=lambda: "", standby=lambda: False)
check("the next automatic run carries on", ran == ["a", "b"] and R.load()["queue"] == [])

fresh()
R.register_step("bad", "Bad", lambda c: 1 / 0, order=1)
R.register_step("ok", "Ok", lambda c: rows("1"), order=2)
out = R.run("asked", standby=lambda: False)
check("a failing step does not stop the others", out["ran"] == ["ok"] and "bad" in out["skipped"])

# The gap step, with fake data: no model, and it reads only what it is given.
fresh()
seen = {"features": [{"id": "x", "title": "X"}], "phrases": {"x": "do x"}, "tools": ["old_tool"],
        "match": lambda p: None, "hinted": lambda p: [], "hints": {"old_tool"}}
R.register_step("gap", "Gap", lambda c: S.gap(c, **seen))
R.run("asked", standby=lambda: False)
titles = [r["title"] for r in R.open_findings()]
check("an advertised phrase nothing understands is found", titles == ['Chat may not understand "do x"'])
seen["tools"] = ["new_tool", "old_tool"]
R.run("asked", standby=lambda: False)
titles = [r["title"] for r in R.open_findings()]
check("a new tool is noticed", "New tool: new tool" in titles)
check("a tool with no words is noticed", "No words pick the tool new tool" in titles)
R.run("asked", standby=lambda: False)
check("a new tool stays on the list until marked",
      "New tool: new tool" in [r["title"] for r in R.open_findings()])

# Chat.
import jarvis_quick as Q  # noqa: E402

for words, act in (("run a self-review", "run"), ("what did the self-review find?", "show"),
                   ("stop the self review", "stop"), ("dismiss suggestion 2", "no"),
                   ("I want suggestion 1", "want")):
    got = Q.match(words)
    check(f"chat: {words}", got is not None and got.name == "atlas_review" and got.f["act"] == act)
check("the pre-push review keeps its own words", Q.match("review my branch").name == "review_packet")
check("a number that is not there is said plainly", "that number" in R.chat("no", 99))

print()
print(f"{len(RAN) - len(FAILS)} passed, 0 skipped, {len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
