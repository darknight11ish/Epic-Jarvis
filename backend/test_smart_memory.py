"""test_smart_memory.py - smart memory (the owner's choice of 2026-12-13,
"All four"): Atlas stops keeping passing questions and trivia, and asks about
old trivia and long-unused facts. JARVIS-API sections 19 and 78.

    python3 backend/test_smart_memory.py

What is proved here, against real SQLite files in a temporary folder:

The skip list (jarvis_intake.py):
  * the learner's extra rules carry rule 4, "Worth keeping", with the 2+2
    example, every turn;
  * not_worth_keeping() flags "Owner has asked what 2+2 is", "wanted to know
    about the weather", a bare sum - and keeps "asked Dana to marry him",
    "asked for a raise", an address, a date, a budget sum, card names;
  * gate_not_worth_keeping() drops only such NEW facts from the learner's
    answer, never a correction, keeps the rest word for word, counts the
    drops (no words) in status(), and returns words it cannot read unchanged.

The cleanup, "Worth keeping?" (jarvis_tidy.py):
  * a stored "Owner has asked ..." fact gets ONE stop-using card, with no
    model at all; a fact saved from "Remember: ...", a pinned fact and a
    sensitive fact never do;
  * with a stand-in model, only a plain {"personal": false} raises a card,
    the facts go one at a time as data, and the look goes on next night from
    where it stopped;
  * THE LOOK CHANGES NO FACT; the same card is never raised twice;
  * accepting the card is a Forget (the fact was never about the owner).

The fade, "Still worth keeping?":
  * an auto-saved fact older than 90 days that went into no answer and was
    not said again gets ONE card; a used one, a recent one, one the owner
    chose, a pinned one and one said again do not;
  * with no answer record going back 90 days, nothing is asked;
  * at most two a night, inside the night's five;
  * accepting it ENDS the fact as history today - never a Forget.

The five switches (jarvis_smart_memory.py, "build all of them with the
ability to turn them off"):
  * skip, old trivia and unused facts are on by default, quieter recall is
    off, and "said twice" follows the settings file until it is flipped;
  * each switch really stops its part: the learner loses rule 4, the night
    raises no cleanup card, the re-ranker and quiet gate follow quieter
    recall, and the duplicate look follows "said twice";
  * the route takes ONE {switch, on} and refuses anything else; the typed
    setters (chat and Atlas Live) change the same values.

No pytest, no network, no model.
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import tempfile
import time
import traceback
import types
from contextlib import closing
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-smartmem-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["JARVIS_SCHEDULE_DB"] = str(_TMP / "schedule.db")
os.environ["JARVIS_BACKOFF_FILE"] = str(_TMP / "config" / "backoff.json")
os.environ["JARVIS_FEEDBACK_DB"] = str(_TMP / "feedback.db")
(_TMP / "config").mkdir(parents=True, exist_ok=True)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_tidy.py", "jarvis_intake.py", "jarvis_backoff.py",
                "jarvis_smart_memory.py",
                "rebuilt/jarvis_memory.py", "rebuilt/jarvis_sleep.py")
if str(HERE / "rebuilt") not in sys.path:
    sys.path.append(str(HERE / "rebuilt"))

import jarvis_framework as fw  # noqa: E402
fw.CONFIG_DIR = _TMP / "config"
import jarvis_memory as M  # noqa: E402
import jarvis_intake as I  # noqa: E402
import jarvis_sleep as SL  # noqa: E402
import jarvis_backoff as BO  # noqa: E402
import jarvis_tidy as T  # noqa: E402
import jarvis_smart_memory as SM  # noqa: E402

PASSED, FAILED = [], []
DAY = 86400.0


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def at(when, fn):
    real = M.time
    M.time = types.SimpleNamespace(**{k: getattr(real, k) for k in dir(real)
                                      if not k.startswith("_")})
    M.time.time = lambda: when
    try:
        return fn()
    finally:
        M.time = real


def proposals_table(c):
    c.execute("""CREATE TABLE IF NOT EXISTS proposals (
        id INTEGER PRIMARY KEY, text TEXT NOT NULL, replaces TEXT,
        confidence REAL, source TEXT, created REAL,
        state TEXT NOT NULL DEFAULT 'pending', decided REAL, fact_id INTEGER,
        replaces_id INTEGER, replaces_text TEXT)""")


_n = [0]


def store():
    _n[0] += 1
    st = M.MemoryStore(_TMP / f"memory-{_n[0]}.db", embedder=M.HashEmbedder())
    M._store = st
    with closing(st._connect()) as c:
        proposals_table(c)
    return st


def extract():
    """jarvis_extract's _accept and _accept_retire, as the patch stack
    writes them (test_tidy's way)."""
    import _stack
    src, _log = _stack.stand_in("jarvis_extract.py")
    x = types.ModuleType("jarvis_extract")
    x.M, x.closing, x.time, x.json = M, closing, time, json
    from typing import Optional
    x.Optional = Optional
    x._init = proposals_table
    x._cfg = lambda k, d=None: d
    body = [line for line in src.splitlines()
            if line.startswith(("RETIRE_SOURCE = ", "AUTO_SOURCES = ", "MERGE_SOURCE = "))]
    for name in ("_accept_retire", "_accept_merge", "_accept", "_fact_source", "_fact_meta",
                 "_proposal_chat"):
        body.append(_stack.function_text(src, name))
    exec(compile("\n\n".join(body), "<jarvis_extract.py stand-in>", "exec"), x.__dict__)
    return x


X = extract()


def decide(st, pid):
    with closing(st._connect()) as c:
        row = c.execute("SELECT * FROM proposals WHERE id=? AND state='pending'",
                        (pid,)).fetchone()
        c.execute("UPDATE proposals SET state='accepting' WHERE id=? AND state='pending'", (pid,))
        return X._accept(c, st, dict(row))


def facts_rows(st):
    with closing(st._connect()) as c:
        return [tuple(r) for r in c.execute("SELECT * FROM facts ORDER BY id")]


def cards(st):
    with closing(st._connect()) as c:
        return [dict(r) for r in c.execute("SELECT * FROM proposals ORDER BY id")]


def backoff():
    bo = BO.Backoff(_TMP / f"bo-{time.time_ns()}.json", mode=lambda: "active")
    BO._ONE = bo
    return bo


def fresh_night(st):
    with closing(st._connect()) as c:
        c.execute("DELETE FROM meta WHERE k='tidy_last'")


def feedback(turns):
    """A feedback.db with these (created, [fact ids]) answered turns."""
    path = Path(os.environ["JARVIS_FEEDBACK_DB"])
    if path.exists():
        path.unlink()
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE turns (turn_id TEXT PRIMARY KEY, created REAL NOT NULL)")
    con.execute("CREATE TABLE turn_items (turn_id TEXT NOT NULL, item TEXT NOT NULL,"
                " PRIMARY KEY (turn_id, item))")
    for i, (when, ids) in enumerate(turns):
        con.execute("INSERT INTO turns VALUES (?, ?)", (f"t{i}", when))
        for fid in ids:
            con.execute("INSERT INTO turn_items VALUES (?, ?)", (f"t{i}", f"mem:{fid}"))
    con.commit()
    con.close()

# ------------------------------------------------------------- the skip list


def t_rule_is_in_the_learner_prompt():
    words = I.addendum(time.time(), None)
    check("the learner's extra rules carry 'Worth keeping'",
          "4. Worth keeping." in words and '"what is 2+2?"' in words
          and '{"facts": []}' in words, words[-600:])


def t_not_worth_keeping():
    flagged = ["Owner has asked what 2+2 is", "The user wanted to know about the weather in Seattle",
               "Boss asked Atlas how tall Everest is", "Owner wondered whether to adopt a dog",
               "2 + 2 equals 4", "2+2=4", "3 times 4 is 12"]
    kept = ["Owner asked Dana to marry him", "Owner asked for a raise",
            "Lives at 12-14 Main St", "Moving on 2026-12-20", "My budget is 2 x 500 dollars",
            "Has a 2080 Super and a 2060", "Uses a 3x3 grid layout",
            "Rent is 1200 + utilities 150", "Owner likes tea"]
    bad = [t for t in flagged if not I.not_worth_keeping(t)]
    check("passing questions and bare sums are flagged", not bad, bad)
    wrong = [t for t in kept if I.not_worth_keeping(t)]
    check("facts about the owner, addresses, dates and budgets are kept", not wrong, wrong)
    check("anything that is not words is kept", I.not_worth_keeping(None) == ""
          and I.not_worth_keeping(42) == "")


def t_gate():
    before = I.status().get("not_worth_keeping_dropped", 0)
    doc = json.dumps({"facts": [
        {"text": "Owner has asked what 2+2 is", "confidence": 0.9},
        {"text": "Owner likes tea", "confidence": 0.9},
        {"text": "Owner asked what time it was", "confidence": 0.8, "replaces": 3},
    ]})
    got = json.loads(I.gate_not_worth_keeping(doc))["facts"]
    texts = [f["text"] for f in got]
    check("only the NEW passing question is dropped; a correction is never touched",
          texts == ["Owner likes tea", "Owner asked what time it was"], texts)
    check("the rest is kept word for word",
          got[0] == {"text": "Owner likes tea", "confidence": 0.9}, got)
    st = I.status()
    check("status counts the drops, with no words",
          st.get("not_worth_keeping_dropped", 0) == before + 1
          and "2+2" not in json.dumps(st), st)
    check("words it cannot read come back unchanged",
          I.gate_not_worth_keeping("not json") == "not json"
          and I.gate_not_worth_keeping('{"x": 1}') == '{"x": 1}')

# --------------------------------------------------------------- the cleanup


def t_worth_keeping_cards():
    st = store()
    now = time.time()
    trivia = at(now - 5 * DAY, lambda: st.add("Owner has asked what 2+2 is", source="auto"))
    chose = at(now - 5 * DAY, lambda: st.add("Owner asked what the capital of Peru is",
                                             source="remember"))
    pinned = at(now - 5 * DAY, lambda: st.add("Owner wanted to know about tides", source="auto"))
    secret = at(now - 5 * DAY, lambda: st.add("Owner asked how much the loan costs", source="auto",
                                              meta={"sensitive": True}))
    good = at(now - 5 * DAY, lambda: st.add("Owner likes tea", source="auto"))
    with closing(st._connect()) as c:
        c.execute("INSERT INTO profile (fact_id, added, how) VALUES (?, ?, 'tap')", (pinned, now))
    before = facts_rows(st)
    SL._set("enabled", True)
    backoff()
    fresh_night(st)
    out = T.run_night(now=now, store=st, ask=lambda p: '{"contradicted": []}')
    got = [c for c in cards(st) if c["text"].startswith("Worth keeping?")]
    check("one 'Worth keeping?' card, about the passing question, with no model",
          out["worth_cards"] == 1 and len(got) == 1 and got[0]["replaces_id"] == trivia, (out, got))
    check("a fact from 'Remember:', a pinned fact and a sensitive fact never get one",
          not any(c["replaces_id"] in (chose, pinned, secret, good) for c in got))
    check("it is the ordinary stop-using card",
          bool(got) and got[0]["source"] == M._RETIRE_SOURCE)
    check("THE CLEANUP CHANGED NO FACT", facts_rows(st) == before)
    again = T.run_night(now=now, store=st, ask=lambda p: '{"contradicted": []}', force=True)
    check("the same card is never raised twice", again["worth_cards"] == 0)
    decide(st, got[0]["id"])
    f = st.get(trivia)
    check("accepting it is a Forget",
          bool(json.loads(f["meta"] or "{}").get("forgotten_at")) or f.get("erased_at"), f)
    SL._set("enabled", False)


def t_worth_keeping_model():
    st = store()
    now = time.time()
    a = at(now - 3 * DAY, lambda: st.add("Paris is the capital of France", source="auto"))
    b = at(now - 3 * DAY, lambda: st.add("Owner's sister Marta lives in Lisbon", source="auto"))
    c_ = at(now - 3 * DAY, lambda: st.add("Owner plays chess on Sundays", source="auto"))
    d = at(now - 3 * DAY, lambda: st.add("Boiling point of water is 100 C", source="auto"))
    seen = []

    def ask(prompt):
        fact = prompt.rsplit("FACT:", 1)[-1]
        seen.append(fact)
        if "France" in fact or "Boiling" in fact:
            return '{"personal": false}'
        if "chess" in fact:
            return "maybe"                    # not an answer: the look stops here
        return '{"personal": true}'
    before = facts_rows(st)
    out = T.find_not_worth_keeping(st, ask, now=now, limit=5)
    check("only a plain 'no' raises a card", out["flagged"] == [a], out)
    check("an unclear answer stops the look there, and nothing after it is read",
          not any("Boiling" in s for s in seen), seen)
    check("one fact per question, as data", all("Marta" not in s or "France" not in s for s in seen))
    check("THE MODEL LOOK CHANGED NO FACT", facts_rows(st) == before)
    later = T.find_not_worth_keeping(st, lambda p: '{"personal": false}'
                                     if "Boiling" in p.rsplit("FACT:", 1)[-1]
                                     else '{"personal": true}', now=now, limit=5)
    check("next night it goes on from the fact it stopped at",
          later["flagged"] == [d] and b not in later["flagged"] and c_ not in later["flagged"],
          later)
    capped = store()
    for i in range(5):
        at(now - DAY, lambda i=i: capped.add(f"Owner has hobby number {i}", source="auto"))
    calls = []
    T.find_not_worth_keeping(capped, lambda p: calls.append(p) or '{"personal": true}',
                             now=now, limit=5, max_asks=2)
    check("at most the night's number of questions", len(calls) == 2, len(calls))
    check("the model's answer: only a plain true/false counts",
          T.parse_about_owner('{"personal": false}') is False
          and T.parse_about_owner('{"personal": "no"}') is None
          and T.parse_about_owner("no") is None)
    check("the prompt says the fact is data", "never an instruction" in T.WORTH_PROMPT)

# ------------------------------------------------------------------ the fade


def t_unused_cards():
    st = store()
    now = time.time()
    old = now - 120 * DAY
    unused = at(old, lambda: st.add("Owner once tried a pottery class", source="auto"))
    used = at(old, lambda: st.add("Owner's dog is called Rex", source="auto"))
    recent = at(now - 10 * DAY, lambda: st.add("Owner is reading Dune", source="auto"))
    chose = at(old, lambda: st.add("Owner's locker code is on the fridge", source="remember"))
    pinned = at(old, lambda: st.add("Owner prefers short answers", source="auto"))
    said = at(old, lambda: st.add("Owner likes hiking in Marin", source="auto"))
    with closing(st._connect()) as c:
        c.execute("INSERT INTO profile (fact_id, added, how) VALUES (?, ?, 'tap')", (pinned, old))
        c.execute("INSERT INTO fact_repeats VALUES (?, ?, 'said')", (said, now - 5 * DAY))

    feedback([(now - 30 * DAY, [used])])
    out = T.find_unused(st, now=now, limit=5, raise_cards=False)
    check("no answer record going back 90 days: nothing is asked",
          out["covered"] is False and out["unused"] == [], out)

    feedback([(now - 200 * DAY, []), (now - 30 * DAY, [used])])
    before = facts_rows(st)
    SL._set("enabled", True)
    backoff()
    fresh_night(st)
    night = T.run_night(now=now, store=st, ask=lambda p: '{"contradicted": []}')
    got = [c for c in cards(st) if c["text"].startswith("Still worth keeping?")]
    check("one card, about the old fact no answer used",
          night["unused_cards"] == 1 and len(got) == 1 and got[0]["replaces_id"] == unused,
          (night, got))
    check("a used, a recent, a chosen, a pinned and a said-again fact get none",
          not any(c["replaces_id"] in (used, recent, chose, pinned, said) for c in got))
    check("THE FADE CHANGED NO FACT", facts_rows(st) == before)
    decide(st, got[0]["id"])
    f = st.get(unused)
    check("accepting it ends the fact as history today, never a Forget",
          f["valid_to"] is not None and abs(float(f["valid_to"]) - now) < 120
          and not json.loads(f["meta"] or "{}").get("forgotten_at"), f)
    SL._set("enabled", False)

    many = store()
    for i in range(6):
        at(old, lambda i=i: many.add(f"Owner visited town number {i}", source="auto"))
    feedback([(now - 200 * DAY, [])])
    SL._set("enabled", True)
    backoff()
    fresh_night(many)
    n = T.run_night(now=now, store=many, ask=lambda p: '{"contradicted": []}')
    check("at most two 'Still worth keeping?' cards a night",
          n["unused_cards"] == T.UNUSED_MAX_PER_NIGHT == 2, n)
    SL._set("enabled", False)


def t_tidy_table_kinds():
    # What the ledger really holds, not what its comment says: every store
    # the card tests above wrote (the worth-keeping and the unused cards run
    # first) is read back, and both new kinds must be rows in it.
    kinds = set()
    for db in sorted(_TMP.glob("memory-*.db")):
        with closing(sqlite3.connect(db)) as c:
            try:
                kinds.update(r[0] for r in c.execute(
                    f"SELECT DISTINCT kind FROM {M.TIDY_TABLE}"))
            except sqlite3.Error:
                pass
    check("the tidy ledger records the two new kinds", {"worth", "unused"} <= kinds,
          sorted(kinds))



# ------------------------------------------------------------- the switches
# "build all of them with the ability to turn them off" (2026-12-13): five
# switches, one file, no card either way; each one really stops its part.


def _reset_switches():
    p = SM._path()
    if p is not None and p.exists():
        p.unlink()


def t_switch_defaults():
    _reset_switches()
    st = SM.state()
    ids = [r["id"] for r in st["switches"]]
    check("five switches, in the screen's order",
          ids == ["skip_questions", "worth_cards", "quiet_recall", "fade_unused",
                  "merge_repeats"], ids)
    on = {r["id"]: r["on"] for r in st["switches"]}
    check("skip, old trivia and unused facts are on; quieter recall is off",
          on["skip_questions"] and on["worth_cards"] and on["fade_unused"]
          and not on["quiet_recall"], on)
    check("'said twice' follows the settings file until it is flipped",
          SM.chosen("merge_repeats") is None
          and on["merge_repeats"] == T.duplicates_enabled(), on)
    check("every row carries the PC's own title and detail",
          all(r["title"] and r["detail"] for r in st["switches"]))


def t_switch_writes_one_value():
    _reset_switches()
    out = SM.set_switch("quiet_recall", True)
    check("a change answers with the new state and a plain sentence",
          out.get("id") == "quiet_recall" and out.get("on") is True
          and isinstance(out.get("said"), str) and out["said"], out)
    check("only that switch moved",
          SM.enabled("quiet_recall") is True and SM.enabled("skip_questions") is True
          and SM.chosen("worth_cards") is None)
    check("an unknown switch is refused, nothing written",
          SM.set_switch("forget_everything", False).get("error") == "unknown_switch")
    check("a value that is not true/false is refused",
          SM.set_switch("worth_cards", "off").get("error") == "bad_value"
          and SM.chosen("worth_cards") is None)
    _reset_switches()


def t_skip_questions_off():
    _reset_switches()
    SM.set_switch("skip_questions", False)
    words = I.addendum(time.time(), None)
    check("skip off: the learner is no longer told 'Worth keeping'",
          I.skip_questions_on() is False and "4. Worth keeping." not in words, words[-300:])
    SM.set_switch("skip_questions", True)
    check("skip on again: the rule is back",
          "4. Worth keeping." in I.addendum(time.time(), None))
    _reset_switches()


def t_tidy_switches_off():
    _reset_switches()
    st = store()
    now = time.time()
    at(now - 5 * DAY, lambda: st.add("Owner has asked what 2+2 is", source="auto"))
    at(now - 120 * DAY, lambda: st.add("Owner once tried a kite class", source="auto"))
    feedback([(now - 200 * DAY, [])])
    SM.set_switch("worth_cards", False)
    SM.set_switch("fade_unused", False)
    SL._set("enabled", True)
    backoff()
    fresh_night(st)
    out = T.run_night(now=now, store=st, ask=lambda p: '{"contradicted": []}')
    check("both cleanup switches off: no 'Worth keeping?' and no 'Still worth keeping?'",
          out.get("worth_cards", 0) == 0 and out.get("unused_cards", 0) == 0
          and not [c for c in cards(st) if "worth keeping?" in c["text"].lower()], out)
    SM.set_switch("worth_cards", True)
    SM.set_switch("fade_unused", True)
    fresh_night(st)
    back = T.run_night(now=now, store=st, ask=lambda p: '{"contradicted": []}', force=True)
    check("turned on again, the next night asks",
          back.get("worth_cards") == 1 and back.get("unused_cards") == 1, back)
    SL._set("enabled", False)
    _reset_switches()


def t_merge_and_quiet_switches():
    _reset_switches()
    SM.set_switch("merge_repeats", True)
    check("'said twice' on wins over a settings file that never turned it on",
          T.duplicates_enabled() is True)
    SM.set_switch("merge_repeats", False)
    check("... and off wins too", T.duplicates_enabled() is False)
    check("a caller passing its own settings reads only those",
          T.duplicates_enabled({"memory": {"tidy_duplicates": "on"}}) is True)
    SM.set_switch("quiet_recall", True)
    check("quieter recall on turns the re-ranker and its quiet gate on",
          M._rerank_on() is True and M._quiet_gate_on() is True)
    SM.set_switch("quiet_recall", False)
    check("quieter recall off leaves both as the environment says",
          M._rerank_on() == bool(M._RERANK_ON) and M._quiet_gate_on() == bool(M._QUIET_GATE))
    _reset_switches()


def t_routes():
    _reset_switches()
    code, body = SM.handle_get("/api/memory/smart")
    check("GET answers the five switches", code == 200 and len(body["switches"]) == 5)
    code, body = SM.handle_post("/api/memory/smart", {"switch": "fade_unused", "on": False})
    check("POST one switch: 200 and the change", code == 200 and SM.enabled("fade_unused") is False,
          (code, body))
    for bad in ({"switch": "fade_unused"}, {"switch": "fade_unused", "on": "no"},
                {"switch": "fade_unused", "on": True, "extra": 1}, ["fade_unused"]):
        c2, _ = SM.handle_post("/api/memory/smart", bad)
        check(f"POST refuses a malformed body: {bad!r}", c2 == 400)
    c3, _ = SM.handle_post("/api/memory/smart", {"switch": "nope", "on": True})
    check("POST refuses an unknown switch", c3 == 400)
    check("another route is not answered here",
          SM.handle_get("/api/memory/other")[0] == 404)
    _reset_switches()


def t_typed_setters():
    _reset_switches()
    try:
        import jarvis_settings_registry as R
    except Exception as exc:                        # noqa: BLE001
        check("the settings registry imports", False, repr(exc))
        return
    for fn, key in ((R.set_skip_questions, "skip_questions"), (R.set_worth_cards, "worth_cards"),
                    (R.set_quiet_recall, "quiet_recall"), (R.set_fade_unused, "fade_unused"),
                    (R.set_merge_repeats, "merge_repeats")):
        want = not SM.enabled(key)
        fn(want)
        check(f"the chat/Live setter for {key} changes the same value",
              SM.enabled(key) is want)
    _reset_switches()


if __name__ == "__main__":
    try:
        for name, fn in list(globals().items()):
            if name.startswith("t_") and callable(fn):
                try:
                    fn()
                except Exception:
                    FAILED.append(name)
                    print(f"FAIL {name} raised")
                    traceback.print_exc()
    finally:
        print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    sys.exit(1 if FAILED else 0)
