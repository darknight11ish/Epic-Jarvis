"""test_first_use.py - the first time an important tool runs, Atlas asks one quiz
question about it, and EVERY tool has a first-use row.

    python3 -B test_first_use.py

Proves, with a throw-away settings folder and no model:
  * every tool in jarvis_agent.TOOLS has a row in TOOL_FIRST_USE, and every row
    names a tool that exists (the owner's rule of 2026-12-19: every new tool
    follows this approach) - a new tool with no row FAILS here;
  * an "ask" row names a single-choice question that already exists in the
    setup quiz, so no new setting, card or gate action is invented;
  * a question is asked once, only after its tool really ran, never when the
    quiz already has that answer, never while outside text may be steering
    the turn, and never with the switch off;
  * the owner's short answer goes through jarvis_setup.apply with confirm,
    the request's own address and no waiting on a card; "skip" changes
    nothing; anything else closes the question; a refusal while outside text
    is in play changes nothing and asks again later; a PC-only answer from the
    phone changes nothing;
  * both hooks are in place: the model turn ends with the question, and the
    fast path takes the answer and the switch.
"""
import os
import sys
import time
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_first_use.py", "jarvis_setup.py", "jarvis_quick.py",
                "jarvis_agent.py")
TMP = Path(tempfile.mkdtemp(prefix="jarvis-first-use-"))
for k in ("JARVIS_CONFIG_DIR", "OPENJARVIS_CONFIG_DIR"):
    os.environ[k] = str(TMP)
os.environ["JARVIS_RECEIPTS_DB"] = str(TMP / "receipts.db")

import jarvis_first_use as F  # noqa: E402
import jarvis_setup as S  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    print(("ok    " if cond else "      FAIL ") + name + ("" if cond else f"  <- {detail!r}"))
    (PASSED if cond else FAILED).append(name)


def reset():
    for f in TMP.glob("*.json"):
        f.unlink()


# Nothing in this suite reads the real latch or the real plan's settings.
TAINT = {"on": False}
F._tainted = lambda: TAINT["on"]
F._option_notes = lambda qid: {}
CARDS = {"n": 0}
F._cards = lambda qid, oid: CARDS["n"]

# --- 1. every tool has a first-use row, both ways --------------------------------
import jarvis_agent as A  # noqa: E402

tools = set(A.TOOLS)
rows = set(F.TOOL_FIRST_USE)
missing = sorted(tools - rows)
stale = sorted(rows - tools)
check("every tool in jarvis_agent.TOOLS has a first-use row (add one to "
      "jarvis_first_use.TOOL_FIRST_USE: CLAUDE.md 'Every new tool gets a first-use row')",
      not missing, missing)
check("every first-use row names a tool that exists", not stale, stale)
bad_kind = sorted(t for t, (k, _q) in F.TOOL_FIRST_USE.items() if k not in F.KINDS)
check("every row is one of the known kinds", not bad_kind, bad_kind)
for tool, (kind, qid) in sorted(F.TOOL_FIRST_USE.items()):
    if kind == "ask":
        q = S._QUESTIONS_BY_ID.get(qid)
        ok = q is not None and not q.get("multi") and 2 <= len(q["options"]) <= 3
        check(f"{tool}: asks the quiz's own single-choice question {qid!r}", ok, qid)
        check(f"{tool}: its question says what just ran", qid in F.WHAT_RAN, qid)
    else:
        check(f"{tool}: a default row names no question", qid == "", qid)
check("the important tools ask: web search, home control, the owner's own things, memory",
      all(F.question_for(t) for t in ("web_search", "home_control", "calendar_read",
                                       "email_check", "notes_search", "memory_search")))

# --- 2. when a question is asked --------------------------------------------------
reset()
check("nothing is asked before a tool runs", F.announce(1000.0) == "")
check("a reading tool asks nothing", F.after_turn(["calculator", "read_web_page"], 1000.0) == "")
words = F.after_turn(["web_search"], 1000.0)
check("the first web search ends the answer with the quiz's question",
      "for the first time" in words and "web search" in words.lower()
      and "1." in words and "2." in words and "skip" in words, words)
check("the question says Atlas, never Jarvis", "Jarvis" not in words, words)
check("it is open now", F.status()["open"] == "search_asking")
check("a second web search does not ask again", F.after_turn(["web_search"], 1001.0) == "")
spoken = F.question_words("search_asking", spoken=True)
check("the spoken question has no list marks", "\n" not in spoken and "1:" in spoken, spoken)

reset()
_real_saved = S._read_saved
S._read_saved = lambda: {**_real_saved(), "answers": {"lights_without_card": "off"}}
try:
    check("a question the quiz already answered is never asked",
          F.after_turn(["home_control"], 1000.0) == "" and not F.status()["due"])
finally:
    S._read_saved = _real_saved
reset()
TAINT["on"] = True
check("while outside text may be steering, it waits", F.after_turn(["web_search"], 1000.0) == "")
check("... and stays due", F.status()["due"] == ["search_asking"])
TAINT["on"] = False
check("... and is asked on a later reply", "web search" in F.announce(1100.0).lower())
reset()
check("turn off first-use questions (fast-path words)",
      "off" in (F.answer("turn off first-use questions") or ""))
check("with the switch off nothing is asked", F.after_turn(["web_search"], 1000.0) == "")
check("turn it back on", "on" in (F.answer("Turn on first use questions.") or ""))

# --- 3. the owner's answer --------------------------------------------------------
CALLS = []


def fake_apply(result):
    def run(answers, confirm=False, *, peer=None, local=None, wait=None, **kw):
        CALLS.append({"answers": answers, "confirm": confirm, "peer": peer,
                      "local": local, "wait": wait})
        return result
    return run


reset()
F.after_turn(["web_search"], 1000.0, conversation="c1")
CALLS.clear()
said = F.answer("2", conversation="c1", peer="100.64.0.2", local="100.64.0.1", now=1010.0,
                apply=fake_apply({"ok": True, "confirmed": True,
                                  "outcomes": [{"state": "changed", "message": "changed."}]}))
c = CALLS[0] if CALLS else {}
check("'2' applies option 2 of that question through jarvis_setup.apply",
      c.get("answers") == {"search_asking": "ask_private"}, c)
check("... with confirm, the request's own address, and no waiting on a card",
      c.get("confirm") is True and c.get("peer") == "100.64.0.2"
      and c.get("local") == "100.64.0.1" and c.get("wait") is F._no_wait, c)
check("... and says it was saved and where to change it",
      said and said.startswith("Saved:") and "Personalize" in said, said)
check("... and is closed and answered", F.status()["open"] is None
      and F.status()["answered"] == ["search_asking"])
check("a later '2' is someone else's sentence", F.answer("2", now=1020.0) is None)

reset()
F.after_turn(["home_control"], 1000.0)
CALLS.clear()
said = F.answer("skip", now=1001.0, apply=fake_apply({"ok": True}))
check("'skip' changes nothing", not CALLS and "left it as it is" in (said or ""), said)
check("... and is never asked again", F.after_turn(["home_control"], 1002.0) == "")

reset()
F.after_turn(["home_control"], 1000.0)
check("an unrelated sentence goes on as usual", F.answer("what time is it", now=1001.0) is None)
check("... and closes the question for good",
      F.status()["open"] is None and F.after_turn(["home_control"], 1002.0) == "")

reset()
F.after_turn(["home_control"], 1000.0)
check("the answer by its own words works",
      F.answer("Yes, switch them without a card each time", now=1001.0,
               apply=fake_apply({"ok": True, "outcomes": [
                   {"state": "asked-no-answer", "message": "x"}]})) is not None
      and CALLS[-1]["answers"] == {"lights_without_card": "on"})

reset()
F.after_turn(["home_control"], 1000.0)
said = F.answer("1", now=1001.0, apply=fake_apply({"ok": False, "tainted": True}))
check("refused while outside text is in play: nothing changed, said plainly",
      "nothing changed" in (said or ""), said)
check("... and it is asked again later", F.status()["due"] == ["lights_without_card"])

reset()
F.after_turn(["calendar_read"], 1000.0)
said = F.answer("3", now=1001.0, apply=fake_apply({"ok": False, "pc_only": True}))
check("a PC-only answer from the phone changes nothing and says where",
      "only be changed at the PC" in (said or ""), said)

reset()
F.after_turn(["calendar_read"], 1000.0)
CARDS["n"] = 7
CALLS.clear()
said = F.answer("3", now=1001.0, apply=fake_apply({"ok": True}))
CARDS["n"] = 0
check("an answer that needs several cards is never started from chat (never two cards "
      "at once)", not CALLS and "nothing changed" in (said or ""), said)

reset()
F.after_turn(["home_control"], 1000.0)
check("a stale question closes", F.answer("1", now=1000.0 + F.OPEN_SECONDS + 1) is None
      and F.status()["open"] is None)

reset()
F.after_turn(["home_control"], 1000.0, conversation="c1")
check("an answer in another chat is not taken", F.answer("1", conversation="c2", now=1001.0) is None
      and F.status()["open"] == "lights_without_card")

# --- 4. the two hooks --------------------------------------------------------------
import ast  # noqa: E402

agent_tree = ast.parse((HERE / "jarvis_agent.py").read_text(encoding="utf-8"))
turn = next((n for n in ast.walk(agent_tree)
             if isinstance(n, ast.FunctionDef) and n.name == "run_local_turn"), None)
calls = [n for n in ast.walk(turn)] if turn is not None else []
asks = [n for n in calls if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
        and n.func.id == "_after_turn_offers"]
check("the model turn hands its offers over once it is finished (run_local_turn)", len(asks) == 1, len(asks))

import types  # noqa: E402

import jarvis_agent as AG  # noqa: E402
import jarvis_offers as OF  # noqa: E402

reset()
NOW = time.mktime((2026, 12, 24, 15, 0, 0, 0, 0, -1))
OF._in_the_middle = lambda: ""


def after_model_turn(conv, words="please look this up", quiet=False, crisis=False, live=False):
    OF.new_turn(conv, words, now=time.time())
    AG._after_turn_offers(conv, types.SimpleNamespace(crisis=crisis, live=live, spoken=live, newest_own_words=words),
                          [{"tool": "home_control", "ran": True, "ok": True}], "Done.", quiet=quiet)
    return OF.pause({"conversation_id": conv, "live": live})["offer"]


BO_quiet = __import__("jarvis_backoff").get()
BO_quiet.quiet = lambda now: False          # this PC's clock may be inside quiet hours
got = after_model_turn("c-first-use-model")
check("the pause after a model answer asks the first-use question", got is not None and got["kind"] == "first_use_question"
      and "for the first time" in got["text"] and len(got["buttons"]) >= 2, got)
reset()
check("never in a private or temporary chat", after_model_turn("c-first-use-quiet", quiet=True) is None)
check("never on a crisis turn", after_model_turn("c-first-use-crisis", crisis=True) is None)

import jarvis_quick as Q  # noqa: E402

Q._awareness_note = lambda *a, **k: ""
reset()


def body(words):
    return {"messages": [{"role": "user", "content": words, "provenance": "typed"}],
            "conversation_id": "c-first-use"}


res = Q.answer_turn(body("turn off first-use questions"), peer="127.0.0.1", local="127.0.0.1")
check("the fast path answers the switch", res is not None and res.intent == "first_use"
      and not F.status()["on"], getattr(res, "reply", None))
Q.answer_turn(body("turn on first-use questions"), peer="127.0.0.1", local="127.0.0.1")
F.after_turn(["home_control"], None, conversation="c-first-use")
CALLS.clear()
S_apply = S.apply
S.apply = fake_apply({"ok": True, "outcomes": [{"state": "changed", "message": "changed."}]})
try:
    res = Q.answer_turn(body("2"), peer="100.64.0.2", local="100.64.0.1")
finally:
    S.apply = S_apply
check("the fast path applies the owner's '2' with the request's own address",
      res is not None and res.intent == "first_use" and CALLS
      and CALLS[-1]["peer"] == "100.64.0.2"
      and CALLS[-1]["answers"] == {"lights_without_card": "off"},
      (getattr(res, "reply", None), CALLS))
F.after_turn(["home_control"], None)
reset()
F.note_used(["home_control"], None)
res = Q.answer_turn(body("what time is it"), peer="127.0.0.1", local="127.0.0.1")
check("a waiting question is no longer glued to a fast-path reply",
      res is not None and "for the first time" not in res.reply, getattr(res, "reply", None))
OF._read, _was = (lambda: dict(OF._blank())), OF._read          # past the crisis turn above
BO_quiet._day.update(date="", n=0)
got = OF.pause({"conversation_id": "c-first-use"})["offer"]
OF._read = _was
check("... it is asked at the pause after it", got is not None and "for the first time" in got["text"], got)
F.after_turn(["home_control"], None)
priv = {"messages": [{"role": "user", "content": "1", "provenance": "typed"}],
        "private": True}
res = Q.answer_turn(priv)
check("a private chat never answers a first-use question",
      res is None or res.intent != "first_use")

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
