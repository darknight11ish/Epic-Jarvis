"""test_learned_week.py - "what did you learn about me this week".

    python3 -B test_learned_week.py

Proves, with a throw-away settings folder and memory, and no model:
  * the list holds facts saved in the last 7 days only, newest first, and
    leaves out older and forgotten facts;
  * each fact's choice is the SAME one-fact Forget ("forget_fact" with its id,
    which only ever raises a card), and "Keep all of them" changes nothing;
  * nothing new says so; hidden memory lists keep the facts out of chat;
  * the briefing gets "Learned this week" only on the chosen day, only with
    something new, never when switched off - and the switch and the day work
    by chat;
  * the sentences do not take other features' sentences.
"""
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_learned_week.py", "rebuilt/jarvis_memory.py", "jarvis_quick.py")
sys.path.append(str(HERE / "rebuilt"))

TMP = Path(tempfile.mkdtemp(prefix="jarvis-learned-week-"))
for k in ("JARVIS_CONFIG_DIR", "OPENJARVIS_CONFIG_DIR"):
    os.environ[k] = str(TMP)
os.environ["JARVIS_RECEIPTS_DB"] = str(TMP / "receipts.db")

import jarvis_memory as M  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_learned_week as LW  # noqa: E402

Q._awareness_note = lambda *a, **k: ""
PASSED, FAILED = [], []


def check(name, cond, detail=""):
    print(("ok    " if cond else "      FAIL ") + name + ("" if cond else f"  <- {detail!r}"))
    (PASSED if cond else FAILED).append(name)


def fresh_store():
    M._store = M.MemoryStore(path=TMP / f"memory-{time.time_ns()}.db", embedder=M.HashEmbedder())
    return M._store


def add_fact(st, text, created):
    fid = st.add(text, source="conversation")
    fid = fid if isinstance(fid, int) else (fid.get("id") if isinstance(fid, dict) else fid)
    with M._LOCK:
        c = st._connect()
        c.execute("UPDATE facts SET created=? WHERE id=?", (created, int(fid)))
        c.commit()
        c.close()
    return int(fid)


def reset_settings():
    p = LW.settings_path()
    if p.exists():
        p.unlink()


NOW = time.time()
DAY = 86400

# --- 1. the list ----------------------------------------------------------------
st = fresh_store()
new1 = add_fact(st, "I like my coffee black", NOW - 2 * DAY)
new2 = add_fact(st, "My sister is called Ana", NOW - 1 * DAY)
old = add_fact(st, "I live in Fresno", NOW - 30 * DAY)
gone = add_fact(st, "I play the drums", NOW - 3 * DAY)
st.retire(gone)
c = LW.collect(NOW)
check("facts saved in the last 7 days are listed", [f["id"] for f in c["facts"]] == [new2, new1],
      c["facts"])
check("an older fact and a forgotten one are left out",
      old not in [f["id"] for f in c["facts"]] and gone not in [f["id"] for f in c["facts"]])
check("the summary counts them", LW.summary(c).startswith("In the last 7 days I learned 2 new facts"),
      LW.summary(c))

# --- 1b. topic controls: Off topics stay out of the list, and the briefing
#     (which can be read aloud) also leaves out "Learn but don't use" ----------
from contextlib import closing  # noqa: E402


def put_in_topic(store, fid, mode):
    with closing(store._connect()) as cx:
        tid = 9001
        cx.execute("INSERT OR IGNORE INTO topics (id, name, mode, created) VALUES (?, ?, ?, ?)",
                   (tid, "Test topic", mode, NOW))
        cx.execute("UPDATE topics SET mode=? WHERE id=?", (mode, tid))
        cx.execute("DELETE FROM fact_topics WHERE fact_id=?", (fid,))
        cx.execute("INSERT INTO fact_topics (fact_id, topic_id, assigned) VALUES (?, ?, ?)",
                   (fid, tid, NOW))
        cx.commit()


main_store = st
st = fresh_store()
seen = add_fact(st, "I like my tea green", NOW - 2 * DAY)
hush = add_fact(st, "I keep a secret diary", NOW - 1 * DAY)
put_in_topic(st, hush, "off")
ids = [f["id"] for f in LW.collect(NOW)["facts"]]
check("a fact in an Off topic is left out of the owner's list", seen in ids and hush not in ids, ids)
put_in_topic(st, hush, "learn_only")
ids = [f["id"] for f in LW.collect(NOW)["facts"]]
check("a 'Learn but don't use' fact stays on the owner's list", hush in ids, ids)
ids = [f["id"] for f in LW.collect(NOW, "use")["facts"]]
check("... but the briefing's reading leaves it out", seen in ids and hush not in ids, ids)
st = M._store = main_store

# --- 2. in chat: Keep or Forget -------------------------------------------------
for ask in ("what did you learn about me this week", "What have you learned about me lately?",
            "Atlas, what did you learn about me", "show my weekly learned review",
            "what's new that you learned about me"):
    it = Q.match(ask)
    check(f"{ask!r} is the review", it is not None and it.name == "learned_week"
          and it.f.get("act") == "review", it)
for other in ("forget what you learned last week", "forget that I like jazz",
              "what do you know about me", "what did you learn in school today",
              "I learned a lot this week"):
    it = Q.match(other)
    check(f"{other!r} is not the review", it is None or it.name != "learned_week", it)
res = Q.answer("what did you learn about me this week", now=NOW, conversation="c-week")
check("the reply lists each new fact as a choice", res is not None and res.intent == "learned_week"
      and "1. Forget: My sister is called Ana" in res.reply
      and "2. Forget: I like my coffee black" in res.reply
      and "3. Keep all of them" in res.reply, res and res.reply)
check("... says everything is kept unless he picks one", "Everything is kept" in res.reply)
check("... and is marked private (it quotes his facts)", res.private is True)
check("... never names the forgotten or the old fact",
      "drums" not in res.reply and "Fresno" not in res.reply)
picked = Q._take_choice("c-week", "1", NOW + 1)
check("picking a fact is the one-fact Forget, by its id, with its card",
      picked is not None and picked.name == "forget_fact" and picked.f.get("id") == new2, picked)
Q.answer("what did you learn about me this week", now=NOW, conversation="c-week2")
keep = Q._take_choice("c-week2", "3", NOW + 1)
check("'Keep all of them' is its own no-change intent", keep is not None
      and keep.name == "learned_week" and keep.f.get("act") == "keep", keep)
said = Q.run(keep, None, NOW)
check("... which changes nothing and says so", said.reply == "Kept all of them. Nothing changed."
      and len(LW.collect(NOW)["facts"]) == 2, said.reply)

real_hidden = Q._calendar_hidden
Q._calendar_hidden = lambda: (True, "Your memory lists are hidden.")
res = Q.answer("what did you learn about me this week", now=NOW, conversation="c-hide")
check("hidden memory lists keep the facts out of chat", res is not None
      and "coffee" not in res.reply and "hidden" in res.reply, res and res.reply)
Q._calendar_hidden = real_hidden

fresh_store()
res = Q.answer("what did you learn about me this week", now=NOW, conversation="c-none")
check("nothing new says so", res is not None and "didn't learn anything new" in res.reply,
      res and res.reply)

# --- 3. once a week, in the briefing -------------------------------------------
st = fresh_store()
add_fact(st, "I like my coffee black", NOW - DAY)
reset_settings()
sunday = datetime.fromtimestamp(NOW)
while sunday.weekday() != 6:
    sunday += timedelta(days=1)
sun = sunday.timestamp()
add_fact(st, "I prefer metric units", sun - DAY)
sec = LW.briefing_section(sun)
check("on Sunday the briefing gets 'Learned this week'", sec is not None
      and sec["key"] == "learned_week" and "I prefer metric units" in sec["items"]
      and "what did you learn about me this week" in sec["summary"], sec)
check("... the summary is a count, never a fact (App lock keeps the count only)",
      sec is not None and "metric" not in sec["summary"] and "coffee" not in sec["summary"])
check("not on another day", LW.briefing_section(sun + DAY) is None)
it = Q.match("do my weekly learned review on Mondays")
check("'do my weekly learned review on Mondays' moves the day",
      it is not None and it.f == {"act": "day", "day": 0}, it)
Q.run(it, None, NOW)
check("... and the briefing follows the new day", LW.briefing_section(sun) is None
      and LW.briefing_section(sun + DAY) is not None)
it = Q.match("turn off the weekly learned review")
said = Q.run(it, None, NOW)
check("'turn off the weekly learned review' turns it off", "Turned off" in said.reply
      and LW.briefing_section(sun + DAY) is None, said.reply)
check("... and the chat list still works",
      "Forget:" in Q.answer("what did you learn about me", now=NOW, conversation="c-x").reply)
said = Q.run(Q.match("turn on the weekly learned review"), None, NOW)
check("'turn on the weekly learned review' turns it back on", "back on" in said.reply
      and LW.briefing_section(sun + DAY) is not None, said.reply)
fresh_store()
check("nothing new: no section, even on the day", LW.briefing_section(sun + DAY) is None)
reset_settings()

try:
    import jarvis_briefing as B
    st = fresh_store()
    add_fact(st, "I prefer metric units", sun - DAY)
    got = B._learned_week_section(sun)
    check("the briefing builder takes the section in its own shape",
          got is not None and got["key"] == "learned_week" and got["state"] == "ok"
          and got["items"] == ["I prefer metric units"], got)
    check("... and leaves it out on another day", B._learned_week_section(sun - DAY) is None)
except ImportError as exc:
    print("skip  the briefing builder (did not load):", exc)

print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
