"""test_learn_mistakes.py - learning from mistakes without the paperwork
(jarvis_learn_mistakes.py, 2026-12-14).

    python3 backend/test_learn_mistakes.py

Proves, against a real corrections.db in a temporary folder:
  * "no, I meant X" is read only as a whole message that starts with the no,
    keeps the owner's casing, and look-alikes count as nothing;
  * a chat turn (typed or Live, through jarvis_quick.answer_turn) keeps ONE
    "retry" row: the earlier question, the missed answer, what he meant -
    never in a private or temporary chat, never from shared text, never
    when the notebook is off, and the reply is unchanged;
  * the playbook turns a retry row into a note that says "the owner meant";
  * "turn on the playbook" wins over the framework file; off works; the
    overnight check has its own switch;
  * the overnight check runs only when lessons are kept, unchecked, the card
    is not busy, and not twice for the same set; it runs the tool test and
    then the gate, reads the verdict back, stops when the owner comes back,
    and is stopped when it takes too long;
  * the tidy calls it, and the morning brief says what waits and what the
    check found, with counts only.

No pytest, no network, no model, no subprocess.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_learn_mistakes.py", "jarvis_playbook.py", "jarvis_corrections.py",
                "jarvis_quick.py", "jarvis_tidy.py", "jarvis_briefing.py")
TMP = Path(tempfile.mkdtemp(prefix="jarvis-learn-mistakes-"))
os.environ["JARVIS_CORRECTIONS_DB"] = str(TMP / "corrections.db")
os.environ.setdefault("OPENJARVIS_CONFIG_DIR", str(TMP / "config"))

import jarvis_corrections as C  # noqa: E402
import jarvis_playbook as PB  # noqa: E402
import jarvis_learn_mistakes as LM  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


KEEP = {"learning": {"keep_corrections": "on"}}
ON = {"learning": {"playbook": "on"}}
NOW = 1797000000.0


_N = [0]


def reset():
    """A fresh notebook and state each time (the schema check is kept per path,
    so a deleted file is never reused)."""
    _N[0] += 1
    d = TMP / f"case{_N[0]}"
    d.mkdir()
    os.environ["JARVIS_CORRECTIONS_DB"] = str(d / "corrections.db")
    os.environ["JARVIS_LEARN_MISTAKES_STATE"] = str(d / "learn_mistakes.json")
    LM._RUNNING["thread"] = None


# ------------------------------------------------------------ "no, I meant"

for text, want in (("no, I meant the Tuesday meeting", "the Tuesday meeting"),
                   ("No I meant Paris, Texas", "Paris, Texas"),
                   ("nope, I said bin day, not pay day", "bin day, not pay day"),
                   ("that's not what I meant, I meant the blue one", "the blue one"),
                   ("Not that. I was asking about my sister's flight",
                    "my sister's flight"),
                   ("no no, what I meant was the weather tomorrow", "the weather tomorrow"),
                   ("No, Atlas, I meant London", "London"),
                   ("no I asked about the train", "the train")):
    check(f"meant: {text!r}", LM.meant_words(text) == want, repr(LM.meant_words(text)))

for text in ("I meant to ask you yesterday", "what I meant was fine", "no", "no thanks",
             "no, I meant", "i meant the tuesday meeting",
             "no way, I said that already and you laughed " + "x " * 70):
    got = LM.meant_words(text)
    check(f"not a correction: {text[:40]!r}", got is None, repr(got))

check("'no, I mean it' is short but still his words", LM.meant_words("no, I mean it") == "it")


def body(*turns, private=False, temporary=False, prov="typed", earlier_prov=None):
    msgs = []
    for i, (role, text) in enumerate(turns):
        m = {"role": role, "content": text}
        if role == "user" and i < len(turns) - 1 and earlier_prov:
            m["provenance"] = earlier_prov
        msgs.append(m)
    msgs[-1]["provenance"] = prov
    b = {"messages": msgs}
    if private:
        b["private"] = True
    if temporary:
        b["temporary"] = True
    return b


reset()
saved = []


def fake_record(q, a, g, *, source, private=False):
    saved.append((q, a, g, source))
    return {"saved": True, "reason": ""}


b = body(("user", "when is my meeting?"), ("assistant", "Your dentist is at 3."),
         ("user", "no, I meant the Tuesday meeting"))
got = LM.note_turn(b, "no, I meant the Tuesday meeting", record=fake_record)
check("a correction after an answer is kept", got["saved"] and saved[-1] ==
      ("when is my meeting?", "Your dentist is at 3.", "the Tuesday meeting", "retry"), str(saved))
saved.clear()
LM.note_turn(b, "no, I meant the Tuesday meeting", private=True, record=fake_record)
LM.note_turn(b, "no, I meant the Tuesday meeting", temporary=True, record=fake_record)
check("never in a private or temporary chat", saved == [])
LM.note_turn(body(("user", "no, I meant the Tuesday meeting")),
             "no, I meant the Tuesday meeting", record=fake_record)
check("no earlier answer, nothing kept", saved == [])
LM.note_turn(body(("user", "pasted text"), ("assistant", "ok"), ("user", "no, I meant x y"),
                  earlier_prov="shared"), "no, I meant x y", record=fake_record)
check("an earlier shared message is not his question", saved == [])
LM.note_turn(b, "thanks", record=fake_record)
check("an ordinary message keeps nothing", saved == [])

# The real notebook: off means nothing; on keeps one retry row.
import jarvis_framework as FW  # noqa: E402
_real_load = FW.load_framework
FW.load_framework = lambda *a, **k: {}
reset()
got = LM.note_turn(b, "no, I meant the Tuesday meeting")
check("the notebook off: nothing kept", not got["saved"] and C.count() == 0, str(got))
FW.load_framework = lambda *a, **k: dict(KEEP)
got = LM.note_turn(b, "no, I meant the Tuesday meeting")
rows = C.examples()
check("the notebook on: one retry row", got["saved"] and len(rows) == 1
      and rows[0]["source"] == "retry" and rows[0]["good"] == "the Tuesday meeting", str(rows))

# Through the chat entry, as typed chat and as Live (Live posts provenance
# "voice" with "live": True and the session's earlier turns).
import jarvis_quick as Q  # noqa: E402
reset()
b2 = body(("user", "what's the weather in Paris?"), ("assistant", "Paris, France: 12C."),
          ("user", "no, I meant Paris, Texas"), prov="voice")
b2["messages"][-1]["live"] = True
before = json.dumps(b2, sort_keys=True)
try:
    res = Q.answer_turn(b2, now=NOW)
except Exception as exc:                            # noqa: BLE001
    res = exc
rows = C.examples()
check("Live 'no, I meant' through the chat entry keeps a retry row",
      len(rows) == 1 and rows[0]["question"] == "what's the weather in Paris?"
      and rows[0]["good"] == "Paris, Texas", str(rows))
check("the request is not changed", json.dumps(b2, sort_keys=True) == before)
check("the chat entry does not fail", not isinstance(res, Exception), repr(res))
reset()
b3 = dict(b2)
b3["private"] = True
Q.answer_turn(b3, now=NOW)
check("a private chat through the chat entry keeps nothing", C.count() == 0)

# ------------------------------------------------------------- the playbook

note = PB.distill("what's the weather in Paris?", "Paris, France: 12C.", "Paris, Texas",
                  "retry")
check("a retry note says what the owner meant",
      note and note["instruction"].startswith('The owner meant: "Paris, Texas"')
      and "texas" in note["instruction"].lower() and "not what they meant" in note["pitfall"],
      str(note))
plain = PB.distill("when is bin day?", "Tuesday.", "Thursday.")
check("a typed correction note is unchanged",
      plain and plain["instruction"].startswith("The owner wanted an answer like"), str(plain))

reset()
FW.load_framework = lambda *a, **k: {"learning": {"keep_corrections": "on", "playbook": "on"}}
LM.note_turn(b, "no, I meant the Tuesday meeting")
got = PB.night(NOW, route_fn=lambda q: None)
ns = PB.notes("proposed")
check("the night turns a retry row into a proposed note",
      got["proposed"] == 1 and ns and ns[0]["instruction"].startswith("The owner meant"), str(ns))

# ------------------------------------------------------------- the switches

reset()
FW.load_framework = lambda *a, **k: {"learning": {"playbook": "off"}}
check("framework off, no chat choice: off", PB.mode() == "off")
check("'turn on the playbook' parses", LM.parse("Turn on the playbook") == "on")
check("'turn on learning from my mistakes' parses",
      LM.parse("turn on learning from my mistakes") == "on")
check("'switch the playbook off' parses", LM.parse("switch the playbook off") == "off")
check("'turn off the overnight playbook check' parses",
      LM.parse("turn off the overnight playbook check") == "check_off")
check("'turn on the nightly check' parses", LM.parse("turn on the nightly check") == "check_on")
check("'how is learning from my mistakes going' parses",
      LM.parse("how is learning from my mistakes going?") == "status")
check("'did last night's playbook check pass' parses",
      LM.parse("did last night's playbook check pass") == "status")
for t in ("show my playbook", "keep playbook note 3", "turn on the lights", "playbook"):
    check(f"not a switch: {t!r}", LM.parse(t) is None)

words = LM.handle("on", NOW)
check("on by chat wins over the framework file", PB.mode() == "on" and "on" in words.lower())
check("a passed framework dict is still read alone (tests)",
      PB.mode({"learning": {"playbook": "off"}}) == "off")
LM.handle("off", NOW)
check("off by chat", PB.mode() == "off")
LM.handle("check_off", NOW)
check("the overnight check switch off", LM.auto_on() is False)
LM.handle("check_on", NOW)
check("the overnight check switch on", LM.auto_on() is True)
check("status words", "Learning from your corrections is off" in LM.handle("status", NOW))

intent = Q.match("turn on the playbook")
check("the chat path claims the switch", intent is not None and intent.name == "learn_mistakes",
      repr(intent))
intent = Q.match("show my playbook")
check("the playbook list still goes to the playbook", intent is not None
      and intent.name == "playbook", repr(intent))
res = Q.run(Q.match("turn on the playbook"), None, NOW)
check("the chat path switches it on", res is not None and PB.mode() == "on", repr(res))

# ------------------------------------------------------- the overnight check

reset()
PB.set_chat_choice(True)
FW.load_framework = lambda *a, **k: {"learning": {"keep_corrections": "on"}}


def kept_set():
    C.record("when is bin day?", "Tuesday.", "Thursday.", source="owner_words")
    PB.night(NOW, route_fn=lambda q: None)
    for n in PB.notes("proposed"):
        PB.keep(n["id"])


class FakeProc:
    def __init__(self, polls=1, rc=0, after=None):
        self.left, self.returncode, self.after, self.killed = polls, rc, after, False

    def poll(self):
        if self.killed:
            return -9
        if self.left > 0:
            self.left -= 1
            return None
        if self.after:
            self.after()
            self.after = None
        return self.returncode

    def kill(self):
        self.killed = True


calls = []


def make_spawn(passed=True, rc=0, write=True, eval_polls=1):
    def spawn(args, cwd):
        calls.append([Path(a).name for a in args[:2]] + list(args[2:3]))
        if Path(args[1]).name == "ollama_tool_eval.py":
            out = Path(args[args.index("--out") + 1])
            return FakeProc(eval_polls, rc, (lambda: out.write_text("{}")) if write else None)
        fp = PB.fingerprint()
        return FakeProc(0, 0 if passed else 1, lambda: PB.record_check(fp, passed, []))
    return spawn


FOLDER = TMP / "tool_eval"
FOLDER.mkdir()
(FOLDER / "ollama_tool_eval.py").write_text("")
(FOLDER / "playbook_gate.py").write_text("")
LM.find_tool_eval = lambda: str(FOLDER)
idle = lambda: False  # noqa: E731

check("nothing kept: no check", LM.why_not(NOW, busy=idle) == "no lessons are kept")
kept_set()
check("kept and unchecked: the check may run", LM.why_not(NOW, busy=idle) == "",
      LM.why_not(NOW, busy=idle))
check("a busy graphics card: no check", LM.why_not(NOW, busy=lambda: True)
      == "the graphics card was busy")
LM.set_auto(False)
check("the switch off: no check", LM.why_not(NOW, busy=idle) == "the overnight check is off")
LM.set_auto(True)
PB.set_chat_choice(False)
check("the playbook off: no check", LM.why_not(NOW, busy=idle) == "the playbook is off")
PB.set_chat_choice(True)

calls.clear()
got = LM.night_check(NOW, busy=idle, background=False, spawn=make_spawn(True),
                     sleep=lambda s: None)
check("the check runs the tool test, then the gate, and reads the pass back",
      got.get("result") == "passed" and PB.status()["live"]
      and [c[1] for c in calls] == ["ollama_tool_eval.py", "playbook_gate.py"]
      and calls[0][2] == "--playbook", f"{got} {calls}")
check("a passed set is not checked again", LM.why_not(NOW + 86400, busy=idle)
      == "the kept lessons already passed")
check("the brief says it passed", any("passed" in i for i in
      (LM.briefing_section(NOW + 3600) or {}).get("items", [])),
      str(LM.briefing_section(NOW + 3600)))

# A failed set is not retried until the kept notes change.
reset()
PB.set_chat_choice(True)
kept_set()
got = LM.night_check(NOW, busy=idle, background=False, spawn=make_spawn(False),
                     sleep=lambda s: None)
check("a score drop is a fail, the notes stay off",
      got.get("result") == "failed" and not PB.status()["live"], str(got))
check("the same failed set is not tried again",
      LM.why_not(NOW + 2 * 86400, busy=idle) == "this set was already checked")
C.record("how many cups in a litre?", "Two.", "About four.", source="owner_words")
PB.night(NOW, route_fn=lambda q: None)
for n in PB.notes("proposed"):
    PB.keep(n["id"])
check("a changed set may be checked the next night",
      LM.why_not(NOW + 2 * 86400, busy=idle) == "", LM.why_not(NOW + 2 * 86400, busy=idle))
check("but not twice in one night", LM.why_not(NOW + 3600, busy=idle) == "checked recently")

# The owner comes back: the test is stopped, and tried again tonight.
reset()
PB.set_chat_choice(True)
kept_set()
got = LM.night_check(NOW, busy=idle, background=False, stop=lambda: True,
                     spawn=make_spawn(True, eval_polls=5), sleep=lambda s: None)
check("the owner comes back: stopped", got.get("result") == "stopped", str(got))
check("a stopped check is tried again the next night",
      LM.why_not(NOW + 86400, busy=idle) == "")
got = LM.run_check(NOW + 86400, spawn=make_spawn(True, eval_polls=10 ** 6), limit=-1,
                   sleep=lambda s: None)
check("too long: stopped", got.get("result") == "too long", str(got))
got = LM.run_check(NOW + 2 * 86400, spawn=make_spawn(True, rc=2, write=False),
                   sleep=lambda s: None)
check("a test that could not run is an error, not a pass",
      got.get("result") == "error" and not PB.status()["live"], str(got))
LM.find_tool_eval = lambda: None
check("no test files: no check", LM.why_not(NOW + 3 * 86400, busy=idle)
      == "the test files were not found")
LM.find_tool_eval = lambda: str(FOLDER)

# Background start (the tidy's way) returns at once.
reset()
PB.set_chat_choice(True)
kept_set()
got = LM.night_check(NOW, busy=idle, spawn=make_spawn(True), sleep=lambda s: None)
LM._RUNNING["thread"].join(5)
check("in the background: started, then passed", got["started"]
      and (LM.last_check() or {}).get("result") == "passed", str(LM.last_check()))

# ------------------------------------------------------- the tidy and the brief

import jarvis_tidy as T  # noqa: E402
seen = {}
_real_nc = LM.night_check
LM.night_check = lambda now, stop=None: seen.update(now=now) or {"started": False, "why": "x"}
check("the tidy's half calls the check", T.playbook_check_half(NOW) == "x" and seen.get("now") == NOW)
LM.night_check = lambda now, stop=None: 1 / 0
check("a failing check never stops the tidy", T.playbook_check_half(NOW) == "")
LM.night_check = _real_nc

reset()
PB.set_chat_choice(True)
C.record("when is bin day?", "Tuesday.", "Thursday.", source="owner_words")
C.record("how many cups in a litre?", "Two.", "About four.", source="owner_words")
PB.night(NOW, route_fn=lambda q: None)
sec = LM.briefing_section(NOW)
check("the brief says 2 new lessons", sec and sec["summary"].startswith("2 new lessons")
      and "show my playbook" in sec["summary"], str(sec))
check("the brief carries no correction's words",
      "Thursday" not in json.dumps(sec) and "bin day" not in json.dumps(sec))
import jarvis_briefing as BR  # noqa: E402
s2 = BR._lessons_section(NOW)
check("the briefing builds the section", s2 and s2["key"] == "lessons"
      and s2["title"] == "Lessons from your corrections", str(s2))
reset()
check("nothing waiting: no section", LM.briefing_section(NOW) is None)
LM._finish(NOW - 40 * 3600, "passed", "", 2)
check("an old result is not news", LM.briefing_section(NOW) is None)

FW.load_framework = _real_load

print()
print(f"{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
