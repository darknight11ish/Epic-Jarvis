"""test_make_your_own.py - "Make your own" (the owner's ask, 2026-12-27).

    python3 backend/test_make_your_own.py

What it proves:
  - the three examples really work today: the widget and routine ones are
    answered by the chat's own grammar, the personality one by the
    personality maker's;
  - every way of building that fills the chat box fills it with a sentence
    Atlas reads the same way again, and an idea that matches nothing says so;
  - what cannot be done is said plainly (Apple devices, no card, paying);
  - the chat answers "what can I build?" and "can I make my own ...?" with no
    model, and leaves general "how do I make ..." questions alone;
  - both apps carry the PC's words, byte for byte (gen_make_your_own --check).
No network, no model.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import REPO, require_shipped  # noqa: E402

require_shipped("jarvis_make_your_own.py", "jarvis_quick.py", "jarvis_personality_creator.py")

import jarvis_make_your_own as M  # noqa: E402
import jarvis_personality_creator as PC  # noqa: E402
import jarvis_quick as Q  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def intent(text):
    got = Q.match(text)
    return got.name if got else None


def makes_personality(text) -> bool:
    return any(p.match(text.rstrip(".")) for p in PC._CREATE)


widget, routine, person = M.EXAMPLES
check("the widget example is answered by the widget maker", intent(widget) == "widget_make",
      str(intent(widget)))
check("the routine example saves a routine", intent(routine) == "routine_save", str(intent(routine)))
check("the personality example reaches the personality maker", makes_personality(person))
for example in M.EXAMPLES:
    p = M.plan(example)
    check(f"the example keeps its own words in the box: {p['way']}", p["box"] == example, p["box"])

for way in M.WAYS:
    if not way["example"]:
        continue
    check(f"{way['id']}: its 'Try saying' sentence is that way",
          M.way_for(way["example"])["id"] == way["id"], M.way_for(way["example"])["id"])
for eg, want in (("Tell me when an email from Alex arrives.", "tellme_email"),
                 ("Remind me every day at 9pm to stretch.", "reminder_set"),
                 ("Keep track of how much I spend on gas.", "tracker_phrase")):
    check(f"'Try saying' really works: {want}", intent(eg) == want, str(intent(eg)))

check("a widget about reminders is a widget, not a reminder",
      M.way_for("a widget showing my reminders and a timer")["id"] == "widget")
box = M.plan("I want a widget with my to-do list")["box"]
check("an idea is slotted into the builder's sentence", box == "make me a widget showing my to-do list", box)
check("...which the widget maker reads", intent(box) == "widget_make", str(intent(box)))
box = M.plan("talk like a pirate")["box"]
check("a way of talking becomes a personality", makes_personality(box), box)
check("nothing matching says so", M.plan("read my mind")["way"] == "other")
check("an empty idea fills nothing", M.plan("   ")["box"] == "" and M.plan(None)["box"] == "")
check("a long idea is cut", len(M.clean("x " * 500)) <= M.MAX_IDEA)

check("an iPhone is named as in the way", any("Apple" in w for w in M.plan("an iPhone app")["blocked"]))
check("skipping the card is named as in the way",
      any("approve-all" in w for w in M.plan("an app that posts without asking")["blocked"]))
check("paying is named as in the way",
      any("does not pay" in w for w in M.plan("buy concert tickets for me")["blocked"]))
check("'in order to' is not a purchase", M.plan("in order to focus, a routine")["blocked"] == [])
check("an ordinary idea is not blocked", M.plan("a widget with my to-do list")["blocked"] == [])

for s in ("What can I build?", "how do I make Atlas my own?", "make your own",
          "Can I build my own app?", "how do I make my own widget", "how do I set up a routine"):
    check(f"chat answers it with no model: {s}", intent(s) == "make_own", str(intent(s)))
for s in ("how do i make a sandwich", "how do i make my own pizza", "can i make a reservation"):
    check(f"a general question is left alone: {s}", intent(s) != "make_own", str(intent(s)))
answered = M.answer("my own widget")
check("the answer says how and what is needed", "A widget:" in answered and "Needs Atlas on your PC" in answered)
overview = M.overview()
check("the overview carries the owner's line and three examples",
      M.LINE in overview and all(e in overview for e in M.EXAMPLES))

words = [M.LINE, M.INTRO, M.HONEST] + [w[k] for w in M.WAYS + (M.OTHER,) for k in ("how", "needs")]
words += [b["why"] for b in M.BLOCKED]
check("no line says Jarvis", not any("Jarvis" in w for w in words))

run = subprocess.run([sys.executable, str(Path(REPO) / "tools" / "gen_make_your_own.py"), "--check"],
                     capture_output=True, text=True)
check("both apps hold the PC's words", run.returncode == 0, run.stdout + run.stderr)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
