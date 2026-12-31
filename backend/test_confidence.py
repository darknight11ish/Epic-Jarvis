"""jarvis_confidence: how sure Atlas is, from evidence (no model, no network).

    python3 test_confidence.py
"""
import ast
import importlib
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_confidence.py")
tmp = tempfile.mkdtemp()
os.environ["JARVIS_CONFIDENCE_FILE"] = str(Path(tmp) / "c.json")
os.environ["JARVIS_FEEDBACK_DB"] = str(Path(tmp) / "f.db")
import jarvis_confidence as C  # noqa: E402

CONF = Path(os.environ["JARVIS_CONFIDENCE_FILE"])

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


ok_tool = [{"tool": "web_search", "ran": True, "ok": True}]
bad_tool = [{"tool": "send_email", "ran": True, "ok": False}]

# the evidence, not the feeling
fact_q = "What is the population of Norway?"
mem = C.after_answer(fact_q, "About five million.")
check("a fact answered from memory says so, with the reason", mem.startswith("Unsure") or mem.startswith("Not sure"), mem)
check("...and the reason is the plain one", "from memory, I didn't look it up" in mem, mem)
check("a looked-up answer to an ordinary question shows nothing",
      C.after_answer(fact_q, "About five million.", ok_tool) == "")
check("a chatty answer shows nothing", C.after_answer("hi", "Hello there!") == "")
check("a failed tool shows a line", "failed" in C.after_answer("send it", "Sent!", bad_tool))
check("a saved-fact conflict is the loudest reason",
      "conflicts" in C.after_answer("what time do I wake up", "7am",
          verdict={"contradicts_fact": True, "unbacked_action": False, "did_what_asked": "yes"}))
check("a health answer that is only fairly sure still shows (it matters)",
      C.after_answer("what dose of ibuprofen is safe", "400mg", [], ["a fact"]) != ""
      or C.assess("what dose of ibuprofen is safe", "400mg")["matters"])
check("model feeling is never an input", "feel" not in " ".join(r for _p, _c, r in C.evidence(fact_q, "x")))

# settings
check("bad show value refused", not C.set_show("loud")["ok"])
C.set_show("never")
check("never: nothing unprompted", C.after_answer(fact_q, "About five million.") == "")
check("never: asking says it is off", "switched off" in C.how_sure())
C.set_show("asked")
check("asked: nothing unprompted", C.after_answer(fact_q, "About five million.") == "")
check("asked: how sure answers", C.how_sure().lower().startswith(("unsure", "not sure")))
C.set_show("matters")
check("matters-only: unsure everyday answer stays quiet", C.after_answer(fact_q, "5m") == "")
C.set_matters(["health"], ["norway"])
check("an owner word makes it matter", C.after_answer(fact_q, "5m") != "")
C.set_show("auto")
C.set_wording("long")
check("long wording explains", "not from how confident I sound" in C.after_answer(fact_q, "5m"))
C.set_wording("short")

# the owner shapes it: visible, listed, undoable
before = C.unsure_below("other")
C.after_answer("what is the capital of Peru", "Lima")
r = C.handle("you did not need to say that")
check("less: the line moves down", C.unsure_below("other") == before - C.STEP, r)
check("the lesson is listed", "Lesson 1" in C.handle("what have you learned about saying how sure you are"))
C.handle("you should have been unsure about that")
C.handle("you should have been unsure about that")
check("more: it moves up", C.unsure_below("other") == before + C.STEP)
check("undo one", C.handle("forget confidence lesson 1").startswith("Forgot"))
check("undo shows in the line", C.unsure_below("other") == before + 2 * C.STEP)
check("forget all", C.handle("forget all confidence lessons").startswith("Forgot"))
check("back to the base", C.unsure_below("other") == C.BASE_UNSURE_BELOW)
for _ in range(30):
    C.learn("more")
check("the line has a ceiling", C.unsure_below("other") == C.LINE_MAX)
check("no answer yet, nothing to learn from" if False else "chat sentences recognised",
      C.handle_matches("how sure are you?") and not C.handle_matches("what is the time"))
check("settings by chat", "wording is short" in C.handle("show confidence settings"))
check("set by chat", "auto" in C.handle("set confidence to auto"))

# honest calibration
check("too little data is said plainly", "Too little data" in C.calibration_words())
check("no answer text is saved", "Lima" not in CONF.read_text())
check("the saved file holds no automatic records",
      "records" not in json.loads(CONF.read_text()))

C.undo_all()
# cloud second opinion: evidence and wording only, off by default
check("off by default", C.second_opinion_mode() == "off")
shaky = C.assess(fact_q, "5m")
check("off: never wanted", not C.wants_second_opinion(shaky))
C.set_show("auto")
check("set by chat", "second_opinion" in C.handle("confidence cloud check ask"))
check("on: a shaky answer wants one", C.wants_second_opinion(C.assess(fact_q, "5m")))
check("on: a plain confident one does not", not C.wants_second_opinion(C.assess("hi", "Hello!")))
ag = C.compare(dict(band="not sure", reason="x"), "Oslo has 700000 people", "Oslo has 700000 people", cost=0.002)
check("agreement raises one step", ag["band"] == "unsure" and ag["agree"] and ag["cloud_cost"] == 0.002)
ag2 = C.compare(dict(band="fairly sure", reason="x"), "7", "7")
check("agreement never reaches 'sure'", ag2["band"] == "fairly sure")
ds = C.compare(dict(band="fairly sure", reason="x"), "It is 7", "It is 9", cost=0.01)
check("disagreement lowers one step and keeps the cloud answer", ds["band"] == "unsure" and "9" in ds["cloud_answer"])
ln = C.second_opinion_line(ds, "It is 7")
check("both answers are shown, and the label says cloud", "checked with a cloud model" in ln and "It is 7" in ln and "It is 9" in ln)
check("cost stays with the current answer in memory, never in the file",
      bool(C._RECORDS) and C._RECORDS[-1].get("cloud_cost") == 0.01
      and "cloud_cost" not in CONF.read_text())

# a broken file is fresh state, never a crash
Path(os.environ["JARVIS_CONFIDENCE_FILE"]).write_text("{nope")
check("a broken file reads as defaults", C.settings()["show"] == "auto")

# everyday wording for the five levels (field test, 2026-12-23)
for words, level in (
        ("only tell me how sure you are when you are unsure", "unsure"),
        ("Only say when you're unsure.", "unsure"),
        ("atlas, just tell me if you\u2019re not sure, please", "unsure"),
        ("stop telling me how sure you are", "never"),
        ("don't tell me how confident you are anymore", "never"),
        ("turn off the confidence line", "never"),
        ("only tell me how sure you are when it matters", "matters"),
        ("only say how sure you are on important things", "matters"),
        ("only tell me how sure you are when I ask", "asked"),
        ("don't tell me how sure you are unless I ask", "asked"),
        ("tell me how sure you are again", "auto"),
        ("turn the confidence line back on", "auto")):
    C.set_show("auto" if level != "auto" else "never")
    C.handle(words.lower())
    check(f"{words!r} sets {level}", C.settings()["show"] == level)
for words in ("how sure are you", "only tell me when it matters",
              "tell me when you are free", "are you sure?",
              "stop telling me jokes", "only call me when i ask"):
    check(f"{words!r} changes no setting", C._level(words) == "")

# ---- log trim (LOG-POLICY-2026-12-30, "Trim confidence records") -----------
# Automatic per-answer records are memory-only now. confidence.json keeps the
# owner's settings, matters, wording, second opinion, lessons and next_id.

# An old file: the owner's choices plus the old automatic records array.
C._RECORDS.clear()
CONF.unlink(missing_ok=True)
OLD = {
    "show": "matters", "matters": ["health", "money"], "words": ["norway"],
    "wording": "long", "second_opinion": "ask",
    "lessons": [{"id": 1, "kind": "other", "delta": 5, "why": "more",
                 "at": 1.0, "undone": False}],
    "records": [{"at": 123.0, "kind": "other", "score": 35, "band": "unsure",
                 "reason": "old automatic record", "matters": False,
                 "unsure": True, "cloud_cost": 0.01}],
    "next_id": 2,
}
CONF.write_text(json.dumps(OLD), encoding="utf-8")
C = importlib.reload(C)
check("old file: the owner's settings, matters, wording, second opinion and "
      "lessons still load",
      C.settings() == {"show": "matters", "matters": ["health", "money"],
                       "words": ["norway"], "wording": "long"}
      and C.second_opinion_mode() == "ask"
      and C.lessons() == [{"id": 1, "kind": "other", "delta": 5, "undone": False}],
      (C.settings(), C.lessons(), C.second_opinion_mode()))
first = json.loads(CONF.read_text())
check("old file: the first read drops the records, keeping the owner's data",
      "records" not in first and first.get("wording") == "long"
      and first.get("second_opinion") == "ask" and first.get("next_id") == 2
      and first.get("matters") == ["health", "money"], first)
check("old records are ignored for state",
      "records" not in C._load() and C._RECORDS == [])
check("old records do not feed how_sure",
      "not answered anything yet" in C.how_sure(), C.how_sure())
check("old records do not feed calibration",
      C.calibration()["marked"] == 0 and "Too little data" in C.calibration_words())
saved = C.set_show("matters")
doc = json.loads(CONF.read_text())
text = CONF.read_text()
check("the next save drops the old records list",
      saved["ok"] and "records" not in doc, doc)
check("...and keeps settings, matters, wording and second opinion",
      doc.get("show") == "matters" and doc.get("matters") == ["health", "money"]
      and doc.get("words") == ["norway"] and doc.get("wording") == "long"
      and doc.get("second_opinion") == "ask", doc)
check("...and keeps the owner's lessons and next_id",
      doc.get("lessons") == OLD["lessons"] and doc.get("next_id") == 2, doc)
check("...and the old automatic record and cloud cost are gone",
      "old automatic record" not in text and "cloud_cost" not in text, text)

# Answers are remembered in this process only.
C.set_show("auto")
C.set_wording("short")
C._RECORDS.clear()
line = C.after_answer(fact_q, "About five million.")
check("in-process: the answer is remembered in memory and gets its line",
      bool(line) and len(C._RECORDS) == 1, (line, C._RECORDS))
check("in-process: how_sure reads the last answer",
      "from memory, I didn't look it up" in C.how_sure(), C.how_sure())

# A restart (a fresh module) restores no automatic records.
C = importlib.reload(C)
check("restart: no automatic records are restored", C._RECORDS == [])
check("restart: how_sure says there is nothing to rate yet",
      "not answered anything yet" in C.how_sure(), C.how_sure())
check("restart: calibration is honestly too little data",
      C.calibration()["marked"] == 0
      and "Too little data" in C.calibration_words(), C.calibration())
C.after_answer(fact_q, "About five million.")
check("a fresh answer after a restart is remembered again", len(C._RECORDS) == 1,
      C._RECORDS)

# Saving (an owner action) never writes the records, nor any answer words.
C.set_show("auto")
before = CONF.read_text()
C.after_answer(fact_q, "About five million.")
C.after_answer("What is the capital of Peru?", "Lima")
check("answering alone writes nothing to confidence.json",
      CONF.read_text() == before)
check("...and the saved file still holds no automatic records",
      "records" not in json.loads(CONF.read_text()))
C.set_wording("short")
text = CONF.read_text()
doc = json.loads(text)
check("the next owner save still holds no records, cost or answer words",
      "records" not in doc and "cloud_cost" not in doc
      and "Lima" not in text and "About five million" not in text, doc)

# Mark calibration pairs the process's answers with the owner's marks while
# Atlas runs, and starts again from too little data after a restart.
os.environ["JARVIS_FEEDBACK_DB"] = str(Path(tmp) / "f-calibration.db")
import jarvis_feedback as F  # noqa: E402
C = importlib.reload(C)
C.set_show("asked")
C.set_wording("short")
C._RECORDS.clear()
first_tid, first_mark = None, None
for i in range(12):
    tid = F.record_turn()
    C.after_answer(fact_q, "About five million.")
    want = "wrong" if i % 4 == 3 else "right"
    got = F.mark(tid, want)
    if i == 0:
        first_tid, first_mark = tid, want
    check(f"mark {i + 1}: the owner's mark is accepted", got.get("ok"), got)
cal = C.calibration()
check("calibration pairs the running answers with the owner's marks",
      cal["marked"] == 12 and cal["enough"] and cal["low"]["marked"] == 12
      and cal["low"]["right"] == 9, cal)
check("calibration reports those paired marks",
      "9 of 12" in C.calibration_words(), C.calibration_words())
check("the owner's feedback marks stay in feedback.db",
      F.mark_of(first_tid) == first_mark, (F.mark_of(first_tid), first_mark))
C = importlib.reload(C)
check("after a restart calibration is empty and says too little data",
      C.calibration()["marked"] == 0
      and "Too little data" in C.calibration_words(), C.calibration())

# The memory-only list is bounded and keeps the latest answers.
cap = C.MAX_RECORDS
C.MAX_RECORDS = 3
C._RECORDS.clear()
for _ in range(5):
    C.assess("hi", "Hello there!")
check("the in-memory list is capped, keeping the latest answers",
      len(C._RECORDS) == 3 and C._RECORDS[-1]["at"] >= C._RECORDS[0]["at"],
      C._RECORDS)
C.MAX_RECORDS = cap

# Private and crisis turns never reach the confidence record: the one call in
# jarvis_agent.py is inside the guard (this file does not edit the agent).
tree = ast.parse((HERE / "jarvis_agent.py").read_text(encoding="utf-8"))
guards = [n for n in ast.walk(tree) if isinstance(n, ast.If) and any(
    isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)
    and c.func.attr == "after_answer"
    and getattr(c.func.value, "id", "") == "_JC"
    for c in ast.walk(n))]
gate = (ast.unparse(min(guards, key=lambda n: n.end_lineno - n.lineno).test)
        if guards else "")
check("private and crisis turns never reach the confidence record",
      "not private" in gate and "not watch.crisis" in gate, gate)
calls = [c for c in ast.walk(tree) if isinstance(c, ast.Call)
         and isinstance(c.func, ast.Attribute)
         and c.func.attr == "after_answer"
         and getattr(c.func.value, "id", "") in ("_JC", "jarvis_confidence")]
check("that guarded call is the agent's only jarvis_confidence.after_answer",
      len(calls) == 1, len(calls))

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
