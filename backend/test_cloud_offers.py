"""test_cloud_offers.py - when cloud help is offered, and what the owner is told
(2026-12-27, the owner's "All of the above": learn when to offer, and tell him
the limits and changes). It never sends anything by itself.

    python3 -B backend/test_cloud_offers.py

No network, no model: a temporary settings folder.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="jarvis-cloud-offers-"))
for _k in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
    os.environ[_k] = str(TMP)
os.environ["JARVIS_SUITE_RUNNING"] = "1"
os.environ["JARVIS_NTFY_TOPIC"] = ""
os.environ["JARVIS_NTFY_SERVER"] = ""
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "rebuilt"))

import jarvis_cloud_kinds as CK  # noqa: E402
import jarvis_cloud_offers as OF  # noqa: E402
import jarvis_presets as P  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_router as RT  # noqa: E402

PASSED, FAILED = [], []
HARD = ("Explain in detail how the three-body problem differs from the two-body "
        "problem, and why the difference matters for predicting orbits.")


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok   " if cond else "FAIL ") + name
          + (f"\n        {detail}" if detail and not cond else ""))


def clean(mode="each_time"):
    for child in TMP.iterdir():
        if child.is_file():
            child.unlink()
    (TMP / P.CLOUD_CHOICE_FILE).write_text(json.dumps({"provider": "deepseek_api"}),
                                           encoding="utf-8")
    (TMP / CK.HELP_FILE).write_text(json.dumps({"mode": mode}), encoding="utf-8")
    CK.end_all_sessions()


def choose(query=HARD, **kw):
    return RT.choose(query, local_model="qwen3.5:9b", lanes=[P.CLOUD_LANE],
                     budget=RT.Budget(path=None), conversation="c1", **kw)


def t_daily_cap():
    clean()
    check("a hard question is offered", choose().gate == "offer")
    for _ in range(3):
        OF.note("question", "shown")
    d = choose()
    check("after 3 offers shown today, no more",
          d.gate == "offers_paused" and d.offer == "" and "3 cloud help offers" in d.reason,
          d.as_dict())
    check("the quiet offer under a failed answer stops too",
          choose("why is the sky blue").offer_if_failed == "")
    d = choose("send this to the cloud: why is the sky blue", words_shown=False)
    check("asking for it is never limited", d.gate == "offer" and d.offer, d.as_dict())
    check("tomorrow starts again", OF.may_offer("question", time.time() + 86400)[0])
    CK.set_kind("offers_a_day", level="0")
    check("\"never\" offers nothing", choose().offer == "")


def t_passing_over():
    clean()
    OF.set_a_day(20)
    for _ in range(OF.STOP_AFTER):
        OF.note("question", "shown")
    d = choose()
    check("a kind passed over 5 times stops", d.gate == "offers_paused", d.as_dict())
    check("the settings say which", OF.state()["paused"] == [
        {"kind": "question", "words": "hard questions"}], OF.state()["paused"])
    CK.set_kind("offers_resume", level="question")
    check("\"offer again\" brings it back", choose().gate == "offer")
    for _ in range(4):
        OF.note("question", "shown")
    d = choose(owner_said_yes=True)
    check("a tap resets the count", d.gate == "escalate" and OF.may_offer("question")[0],
          d.as_dict())


def t_wrong_and_twice():
    clean("once_per_chat")
    choose(owner_said_yes=True)
    d = choose("that's wrong")
    check("\"that's wrong\" offers the cloud, never sends by itself",
          d.gate == "offer" and d.offer_why == "wrong" and d.offer, d.as_dict())
    check("ordinary thanks are not a complaint",
          not OF.is_complaint("that works, thanks") and not OF.is_complaint(
              "is it wrong to eat at night?"))


def t_telling_him():
    clean()
    got = CK.help_state()["offers"]
    check("limits and news reach the settings card",
          got["limits"] and len(got["news"]) == len(OF.NEWS), got)
    CK.set_kind("offers_news", level="seen")
    check("\"Got it\" clears the news", OF.state()["news"] == [])
    clean()
    lines = OF.brief_lines()
    check("the briefing says what changed, once", len(lines) == len(OF.NEWS)
          and OF.brief_lines() == [], lines)
    last = OF._last_month(time.time())
    (TMP / OF.OFFERS_FILE).write_text(json.dumps(
        {"briefed": OF.RULES_VERSION, "months": {last: {"offered": 6, "sent": 2}}}),
        encoding="utf-8")
    lines = OF.brief_lines()
    check("last month in the first briefing of a new month",
          len(lines) == 1 and "offered 6 times, you sent 2" in lines[0]
          and OF.brief_lines() == [], lines)


def t_chat():
    clean()
    i = Q.match("offer the cloud at most 5 times a day")
    check("how often can be said",
          i and i.name == "cloud_settings_change" and i.f.get("word") == "5", i)
    check("\"what can't cloud help do\" is answered without a model",
          Q.match("what can't cloud help do?").name == "cloud_settings")


def main():
    for t in (t_daily_cap, t_passing_over, t_wrong_and_twice, t_telling_him, t_chat):
        t()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("FAILED: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
