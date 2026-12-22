"""The self-review's "chats" step: counts of failures and corrections, no model.

Run: python3 test_review_chats.py
"""
import os
import sys
import tempfile
from pathlib import Path

import _where

_where.require_shipped("jarvis_review_runner.py", "jarvis_review_steps.py")
TMP = tempfile.mkdtemp(prefix="review_chats_")
os.environ["OPENJARVIS_CONFIG_DIR"] = TMP
import jarvis_review_runner as R  # noqa: E402
import jarvis_review_steps as S  # noqa: E402

R._config_dir = lambda: Path(TMP)
FAILS = []


RAN = []
def check(name, cond):
    RAN.append(name)
    print(("  ok   " if cond else "  FAIL ") + name)
    if not cond:
        FAILS.append(name)


NOW = 1_800_000_000.0


class Log:
    def __init__(self, chats):
        self.chats = chats

    def list(self, limit=0):
        return {"conversations": [{"id": cid, "title": c.get("title", "x"), "updated": c["at"]}
                                  for cid, c in self.chats.items()]}

    def get(self, cid):
        return {"turns": [{"role": r, "text": t} for r, t in self.chats[cid]["turns"]]}


def chat(turns, days_ago=1, title="x"):
    return {"turns": turns, "at": NOW - days_ago * 86400, "title": title}


log = Log({
    "a": chat([("user", "play it"), ("assistant", "I can't do that."), ("user", "no, I meant the song"),
               ("assistant", "I couldn't find it."), ("user", "what is 2+2"), ("assistant", "4")]),
    "b": chat([("user", "hi"), ("assistant", "Sorry, that is not set up on this PC."),
               ("user", "actually never mind"), ("assistant", "It isn't turned on.")]),
    "old": chat([("user", "x"), ("assistant", "I can't."), ("assistant", "I cannot.")], days_ago=30),
    "quiet": chat([("user", "x"), ("assistant", "I can't."), ("user", "no")], title="A difficult moment"),
})
found = S.scan(log, NOW)
check("only recent chats are read", found["chats"] == 2)
check("a chat kept apart is never read", found["failures"]["could_not"] == [2, 1])
check("corrections are replies that start no or actually", found["corrections"] == [2, 2])
check("not set up is counted", found["failures"]["not_set_up"] == [2, 1])

ctx = R.Context(lambda: "", {}, {})
rows = S.chats(ctx, log=log, now=NOW)
titles = [r["title"] for r in rows]
check("a kind seen twice becomes a suggestion", "Atlas said it could not do something 2 times this week" in titles)
check("corrections become a suggestion", "You corrected Atlas 2 times this week" in titles)
check("one occurrence is not worth a line", not any("did not know" in t for t in titles))
text = " ".join(r["title"] + r["detail"] + r["suggestion"] for r in rows)
check("no suggestion quotes or names a chat", "song" not in text and "play it" not in text)
check("a stopped scan keeps what it has", S.chats(R.Context(lambda: "stop", {}, {}), log=log, now=NOW) == [])
check("history off or locked gives no findings, not an error",
      S.chats(ctx, log=type("L", (), {"list": lambda s, limit=0: 1 / 0})(), now=NOW) == [])

R.STEPS.clear()
R.register_step("chats", "Chats", lambda c: S.chats(c, log=log, now=NOW))
out = R.run("asked", standby=lambda: True)
check("it needs no model, so standby does not skip it", out["ran"] == ["chats"] and not out["skipped"])
# The tidy step: the memory tidy as one step, never waking a model.
import jarvis_tidy as T  # noqa: E402
import jarvis_review_modes as RM  # noqa: E402

check("the tidy's idle gates are registered", RM.tidy_hold in T.HOLDS and RM.tidy_stop in T.STOPS)
saved = T.enabled
T.enabled = lambda: False
rows = S.tidy(R.Context(lambda: "", {}, {}))
check("a switched-off tidy is said once, as a suggestion", rows and rows[0]["key"] == "tidy-off")
T.enabled = lambda: True
seen = []
night = lambda asked=False: seen.append(asked) or {"ran": True, "until_cards": 1, "conflict_cards": 2}
rows = S.tidy(R.Context(lambda: "", {}, {}, "asked"), night=night)
check("Run now asks the tidy to look again", seen == [True])
check("the cards it raised are counted", rows and "3 questions" in rows[0]["title"])
night2 = lambda asked=False: {"ran": False, "why": "the PC is in use"}
check("a held night says nothing", S.tidy(R.Context(lambda: "", {}, {}, "auto"), night=night2) == [])
T.enabled = saved
R.STEPS.clear()
R.register_step("tidy", "Tidy", lambda c: S.tidy(c, night=night2), needs_model=True)
out = R.run("asked", standby=lambda: True)
check("on standby the tidy step is skipped, so no model is loaded", "tidy" in out["skipped"] and not out["ran"])
print()
print(f"{len(RAN) - len(FAILS)} passed, 0 skipped, {len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
