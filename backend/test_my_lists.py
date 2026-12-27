"""test_my_lists.py - the PC's "Subscriptions and posts" card (jarvis_my_lists.py).

    python3 backend/test_my_lists.py

A real scheduler on a temporary file; no network, no model.
"""
from __future__ import annotations

import datetime as _dt
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
TMP = Path(tempfile.mkdtemp(prefix="my-lists-"))
os.environ["JARVIS_CONFIG_DIR"] = os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP)
os.environ["JARVIS_SUBSCRIPTIONS_DB"] = str(TMP / "subs.db")
os.environ["JARVIS_POSTS_DB"] = str(TMP / "posts.db")
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_my_lists.py")
import jarvis_my_lists as M  # noqa: E402
import jarvis_post_drafts as PD  # noqa: E402
import jarvis_schedule as S  # noqa: E402
import jarvis_subscriptions as SUB  # noqa: E402

PASS = FAIL = 0
NOW = _dt.datetime(2026, 12, 26, 12, 0).timestamp()
CARDS: list = []
SCHED = S.Scheduler(TMP / "sched.db", clock=lambda: NOW, gate=lambda *a, **k: CARDS.append(a),
                    tier_of=lambda a: "ask", spawn=lambda fn: fn(), publish=lambda k, d: None)


def check(what: str, ok, got="") -> None:
    global PASS, FAIL
    PASS, FAIL = PASS + bool(ok), FAIL + (not ok)
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else f"  -> {str(got)[:400]}"))


def do(verb, id="", value=""):  # noqa: A002
    return M.handle_post({"do": verb, "id": id, "value": value}, sched=SCHED, now=NOW)


code, out = M.handle_get(NOW)
check("empty lists are shown as empty", code == 200 and not out["subscriptions"] and not out["posts"]
      and out["default_lead"] == 3, out)

sub = SUB.add({"name": "Netflix", "cents": 1099, "currency": "GBP", "every": "month", "n": 1,
               "anchor": "2027-01-20"}, sched=SCHED, now=NOW)
post = PD.add({"group": "Garden Club", "body": "Plant sale\nSunday", "due": NOW + 3600, "rule": ""},
              sched=SCHED, now=NOW)
_c, out = M.handle_get(NOW)
row = out["subscriptions"][0]
check("both lists are shown", row["name"] == "Netflix" and row["price"] == "£10.99"
      and out["posts"][0]["body"] == "Plant sale\nSunday" and out["posts"][0]["when"].startswith("today"), out)

code, out = do("sub_price", sub["id"], "12.50")
check("a price can be typed", code == 200 and out["subscriptions"][0]["price"] == "£12.50", out)
code, out = do("sub_date", sub["id"], "3 May")
check("a renewal date can be typed", code == 200 and out["subscriptions"][0]["renews"] == "2027-05-03", out)
code, out = do("sub_price", sub["id"], "cheap")
check("a price that is not one changes nothing", code == 400 and SUB.find("Netflix")["cents"] == 1250, out)
code, out = do("sub_lead", sub["id"], "-1")
check("its reminder can be turned off", code == 200 and SUB.find("Netflix")["job"] == "", out)
code, out = do("sub_lead", sub["id"], "7")
check("and on again, a week ahead", code == 200 and SUB.find("Netflix")["job"]
      and SUB.find("Netflix")["lead"] == 7, out)
code, out = do("default_lead", value="5")
check("one setting for how early", code == 200 and out["default_lead"] == 5
      and SUB.find("Netflix")["lead"] == 5, out)
code, out = do("sub_name", sub["id"], "Netflix Premium")
check("a rename", code == 200 and SUB.find("Netflix Premium") is not None, out)
code, out = do("sub_cancelled", sub["id"])
check("marked cancelled, and it says Atlas contacted nobody", code == 200
      and out["subscriptions"][0]["cancelled"] and "did not contact" in out["said"], out)
code, out = do("sub_remove", sub["id"])
check("removed", code == 200 and not out["subscriptions"], out)
check("a gone entry is said plainly", do("sub_price", sub["id"], "£1")[0] == 404)

code, out = do("post_words", post["id"], "New words\n\non three lines")
check("a post keeps its lines", code == 200 and out["posts"][0]["body"] == "New words\n\non three lines", out)
code, out = do("post_time", post["id"], "tomorrow at 9")
check("its time moves", code == 200 and out["posts"][0]["when"] == "tomorrow at 09:00", out)
code, out = do("post_time", post["id"], "yesterday")
check("a time that is not ahead changes nothing", code == 400, out)
code, out = do("post_group", post["id"], "Garden Society")
check("its group can change", code == 200 and out["posts"][0]["group"] == "Garden Society", out)
code, out = do("post_remove", post["id"])
check("deleted with its reminder", code == 200 and not out["posts"], out)
check("no approval card for any of it", not CARDS, CARDS)
check("an unknown change is refused", do("approve")[0] == 400
      and M.handle_post("x")[0] == 400)

real = M._not_hidden


def hidden():
    raise M.Refused("Your private lists are hidden. Press Show first.", 423)


M._not_hidden = hidden
check("hidden private lists: nothing shown or changed",
      M.handle_get(NOW)[0] == 423 and do("default_lead", value="1")[0] == 423 and SUB.default_lead() == 5)
M._not_hidden = real

print(f"\n{PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
