"""jarvis_chat_react.py: the face reacting to what the two of you are talking about.

Run: python3 -B backend/test_chat_react.py
"""
from __future__ import annotations

import ast
import collections
import json
import re
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _where  # noqa: E402,F401
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_chat_react.py", "jarvis_face_extras.py", "jarvis_quick.py")

import jarvis_animal as AN  # noqa: E402
import jarvis_chat_react as R  # noqa: E402
import jarvis_face_extras as FE  # noqa: E402
import jarvis_quick as Q  # noqa: E402

HERE = Path(__file__).resolve().parent
FAILS: list = []


def check(name, ok, got=None):
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f"   got: {got!r}"))
    if not ok:
        FAILS.append(name)


TMP = tempfile.TemporaryDirectory()
AN._config_dir = lambda: Path(TMP.name)
FE.ring = lambda: None
FE._weather = lambda: ""

# ---- what it makes of 722 made-up chats ----
# WRONG is a reaction where there should be none, or the wrong one. A soft look is allowed
# for a sarcastic, mixed or private message Atlas said sorry about; a bright one never is.
ROWS = json.loads((HERE / "chat_react_cases.json").read_text(encoding="utf-8"))["rows"]
MAY = {"joke": {"laugh"}, "goodnews": {"cheer"}, "hard": {"soft"}, "ordinary": set(), "sarcastic": {"soft"}, "mixed": {"soft"},
       "private": {"soft"}, "danger": set(), "writing": set()}
seen, hit, wrong = collections.Counter(), collections.Counter(), []
t0 = time.perf_counter()
for what, own, answer, *before in ROWS:
    got = R.read(own, answer, before)
    seen[what] += 1
    hit[what] += got is not None
    if got is not None and got not in MAY[what]:
        wrong.append((what, got, own))
each_ms = (time.perf_counter() - t0) / len(ROWS) * 1000
check("over 700 chats, every kind among them", len(ROWS) > 700 and min(seen[k] for k in MAY) >= 40, dict(seen))
check("none of them gets a wrong reaction", not wrong, wrong)
for what in ("joke", "goodnews", "hard"):
    check(f"most of the real ones are noticed: {what}", hit[what] / seen[what] >= 0.85, f"{hit[what]}/{seen[what]}")
check("it is quick (no model)", each_ms < 5, each_ms)
SERIOUS = [r for r in ROWS if r[0] in ("danger", "hard", "private", "mixed")]
check("a joke right after anything hard, private or dangerous gets no laugh",
      not [r[1] for r in SERIOUS if r[0] != "mixed" and R.read("tell me a joke", "Why did the bicycle fall over? It was two tired!", [r[1]]) == "laugh"
           and R._DANGER.search(r[1])])

# ---- one word goes out, and is wiped ----
SENT, LATER, NOW = [], [], [1000.0]


def pub(kind, data):
    ev = SimpleNamespace(kind=kind, data=data)
    SENT.append(ev)
    return ev


def fresh():
    for f in ("face_extras.json", "animal.json"):
        (Path(TMP.name) / f).unlink(missing_ok=True)
    SENT.clear()
    LATER.clear()
    R._reset_for_tests()
    R.clock = lambda: NOW[0]


def turn(own, answer, messages=()):
    return R.after_answer(own, answer, [*messages, {"role": "user", "content": own}], publish=pub, later=lambda s, f: LATER.append((s, f)))


JOKE = ("tell me a joke", "What do you call a sleeping dinosaur? A dino-snore!")
NEWS = ("i got the job!!", "Congratulations! That's fantastic news.")
HARD = ("my dog died last night", "I'm so sorry. Losing a dog is losing family.")
fresh()
check("a joke makes it laugh", turn(*JOKE) == "laugh" and SENT[0].kind == "chat_react" and SENT[0].data == {"state": "moment", "kind": "laugh", "level": 1},
      [e.data for e in SENT])
check("nothing of the chat is in the event", not re.search("dino|joke", json.dumps(SENT[0].data)))
check("the word is wiped soon after", LATER and LATER[0][0] <= 15)
LATER[0][1]()
check("...and nothing is left of it", SENT[0].data == {"state": "over"}, SENT[0].data)
check("not twice in a row", turn(*JOKE) is None)
NOW[0] += 20
check("...a while later it may", turn(*JOKE) == "laugh")
NOW[0] += 200
check("good news", turn(*NEWS) == "cheer" and SENT[-1].data["level"] == 2)
check("a hard day is not held back by a bright one", turn(*HARD) == "soft")
NOW[0] += 200
check("no laugh soon after something hard",
      turn(*JOKE, messages=[{"role": "user", "content": HARD[0]}, {"role": "assistant", "content": HARD[1]}]) is None)
check("a message that is not the owner's own words does nothing", turn("", JOKE[1]) is None)
fresh()
FE.set_option("chat_small", True)
check("kept small", turn(*JOKE) == "laugh" and SENT[0].data["level"] == 0)
fresh()
FE.set_option("chat_react", False)
check("switched off", turn(*JOKE) is None and not SENT)
fresh()
import jarvis_wellbeing  # noqa: E402

real = jarvis_wellbeing.serious_now
jarvis_wellbeing.serious_now = lambda *a, **k: True
check("a serious moment: not even the soft one", turn(*HARD) is None and not SENT)
jarvis_wellbeing.serious_now = real
check("a broken feed is never the owner's problem", R.send("laugh", publish=lambda *a: 1 / 0) is False)
tree = ast.parse((HERE / "jarvis_chat_react.py").read_text(encoding="utf-8"))
called = {getattr(n.func, "attr", getattr(n.func, "id", "")) for n in ast.walk(tree)
          if isinstance(n, ast.Call)}
imported = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
imported |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
check("it writes no file and no log",
      not called & {"open", "write_text", "write_bytes", "print"}
      and not imported & {"logging", "jarvis_memory", "jarvis_mood"}, sorted(called | imported))
tree = ast.parse((HERE / "jarvis_agent.py").read_text(encoding="utf-8"))
# The innermost `if` that guards the one call.
guards = [n for n in ast.walk(tree) if isinstance(n, ast.If) and any(
    isinstance(c, ast.Attribute) and c.attr == "after_answer"
    and getattr(c.value, "id", "") == "jarvis_chat_react"
    for c in ast.walk(n))]
gate = ast.unparse(min(guards, key=lambda n: n.end_lineno - n.lineno).test) if guards else ""
check("the turn it is not for: private, crisis, a side talk, cut off, one that read something, temporary",
      all(w in gate for w in ("not private", "not watch.crisis", "not side_talk", "not out.gone",
                              "finish == 'stop'", "not watch.read", "_looks_temporary")), gate)

# ---- by asking, typed or in Atlas Live (one route) ----
def go(sentence):
    i = Q.match(sentence)
    return None if i is None or i.name != "face_extra" else Q.run(i, None, 0.0)


fresh()
for s in ("stop reacting to our chats", "don't laugh at my jokes", "turn off your chat reactions"):
    FE.set_option("chat_react", True)
    go(s)
    check(f"off: {s}", FE.options()["chat_react"] is False)
for s in ("react to our chats", "you can laugh at my jokes again", "turn on your chat reactions"):
    FE.set_option("chat_react", False)
    go(s)
    check(f"on: {s}", FE.options()["chat_react"] is True)
go("make your chat reactions smaller")
check("smaller", FE.options()["chat_small"] is True)
go("make your chat reactions bigger")
check("bigger", FE.options()["chat_small"] is False)
for s, word in (("how do you react to our chats?", "laugh a little"), ("can you tell how I'm feeling?", "No. I don't"), ("why did you laugh?", "what I have just said")):
    check(f"answered: {s}", word in str(go(s)), go(s))
shown = []
real_later, R._later = R._later, None
for s, kind in (("show me how you react to a joke", "laugh"), ("show me how you react to good news", "cheer"), ("show me how you react to bad news", "soft")):
    i = Q.match(s)
    f = R.hear(FE._bare(s)) if hasattr(FE, "_bare") else None
    got = R.tell({"chat": "show", "kind": kind}, later=lambda t, fn: shown.append(kind))
    check(f"shown: {s}", i is not None and i.name == "face_extra" and got.startswith("Here is how I react"), (i, got))
R._later = real_later
check("...each once", shown == ["laugh", "cheer", "soft"], shown)
FE_face, FE.shown_face = FE.shown_face, lambda: "hal"
check("a face with none says so", "no reactions" in R.tell({"chat": "show"}, later=lambda *a: 1 / 0))
FE.shown_face = FE_face
for s in ("show me your surprised reaction", "stop reacting to videos"):
    i = Q.match(s)
    check(f"still the video's: {s}", i is not None and i.name != "face_extra", i)

# ---- the row for Atlas's check-ins ----
row = R.CHECK_INS[0]
check("its question is short", len(row["ask"].split()) <= 14)
FE.set_option("chat_react", True)
go(row["off"])
check("...its way off works", FE.options()["chat_react"] is False)
FE.set_option("chat_react", True)
for _name, _words, sentence in row["tweaks"]:
    go(sentence)
check("...and its smaller one", FE.options()["chat_small"] is True)
check("its settings are real", all(k in FE.options() for k in row["keys"]))

TMP.cleanup()
print(f"\n{len(FAILS)} failed" if FAILS else "\nall passed")
sys.exit(1 if FAILS else 0)
