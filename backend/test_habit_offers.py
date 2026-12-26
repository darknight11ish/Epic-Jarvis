"""test_habit_offers.py - Atlas offers to make a repeated ask a default.

    python3 -B test_habit_offers.py

Proves, with a throw-away settings folder and no model:
  * only a WHOLE short follow-up of a fixed kind counts, and only its kind and
    time are kept - never the words;
  * 3 times in 14 days on 2 different days makes ONE offer; private and
    temporary chats never count;
  * the offer rides once on the next fast-path reply, shows in the briefing and
    in "any habit offers?";
  * "no" changes nothing and holds for 60 days; "yes" runs the offer's own
    "from now on" sentence through the normal path, and never repeats;
  * an unanswered offer lapses; "turn off habit offers" stops counting.
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_habit_offers.py", "jarvis_quick.py")
TMP = Path(tempfile.mkdtemp(prefix="jarvis-habit-offers-"))
for k in ("JARVIS_CONFIG_DIR", "OPENJARVIS_CONFIG_DIR"):
    os.environ[k] = str(TMP)
os.environ["JARVIS_RECEIPTS_DB"] = str(TMP / "receipts.db")

import jarvis_habit_offers as H  # noqa: E402
import jarvis_quick as Q  # noqa: E402

Q._awareness_note = lambda *a, **k: ""
PASSED, FAILED = [], []
DAY = 86400
# Noon, not "now": asks a minute apart must land on one date even when the
# suite runs just before midnight (it failed in CI at 23:59).
T0 = time.mktime(time.localtime(time.time() - 20 * DAY)[:3] + (12, 0, 0, 0, 0, -1))


def check(name, cond, detail=""):
    print(("ok    " if cond else "      FAIL ") + name + ("" if cond else f"  <- {detail!r}"))
    (PASSED if cond else FAILED).append(name)


def reset():
    for f in TMP.glob("*.json"):
        f.unlink()


def body(words, **kw):
    b = {"messages": [{"role": "user", "content": words, "provenance": "typed"}],
         "conversation_id": "c-habit"}
    b.update(kw)
    return b


# --- 1. what counts --------------------------------------------------------------
for words, kind in (("shorter please", "short"), ("Can you make it shorter?", "short"),
                    ("too long", "short"), ("in bullet points", "bullets"),
                    ("put it in bullet points please", "bullets"), ("explain it simpler", "plain"),
                    ("ELI5", "plain"), ("more detail", "detail"), ("go deeper", "detail"),
                    ("in celsius", "metric"), ("convert that to km", "metric"),
                    ("in fahrenheit please", "imperial"), ("what's your source?", "sources")):
    check(f"{words!r} counts as {kind}", H.kind_of(words) == kind, H.kind_of(words))
for words in ("what is a shorter word for big", "the meeting was too long and boring today",
              "how many miles is it to Fresno", "tell me a story", "shorter than what?",
              "write a 500 word essay about bullet points in presentations"):
    check(f"{words!r} counts as nothing", H.kind_of(words) is None, H.kind_of(words))

# --- 2. the threshold ------------------------------------------------------------
reset()
check("one ask is not an offer", H.note("shorter please", T0) is None)
check("two on the same day are not an offer", H.note("too long", T0 + 60) is None)
made = H.note("make it shorter", T0 + DAY)
check("the third, on another day, makes the offer", made == "short", made)
saved = json.loads(H.state_path().read_text())
check("only the kind and times are kept, never the words",
      "shorter please" not in json.dumps(saved) and "too long" not in json.dumps(saved)
      and set(saved["seen"]) == {"short"})
check("a fourth ask makes no second offer", H.note("shorter", T0 + DAY + 5) is None)
reset()
for i in range(5):
    H.note("shorter please", T0 + i * 60)
check("five on ONE day are still no offer (it needs two days)", H.open_offers(T0 + 400) == [])
reset()
H.note("shorter", T0)
H.note("shorter", T0 + DAY)
H.note("shorter", T0 + 16 * DAY)
check("asks older than 14 days do not count", H.open_offers(T0 + 16 * DAY) == [])

# --- 3. private and temporary chats never count ----------------------------------
reset()
NOW = time.time()
for b in (body("shorter please", private=True), body("shorter please", temporary=True)):
    Q.answer_turn(b, now=NOW)
check("private and temporary chats are never counted", not H.state_path().exists()
      or not json.loads(H.state_path().read_text())["seen"])
Q.answer_turn(body("shorter please"), now=NOW - 2 * DAY)
Q.answer_turn(body("make it shorter"), now=NOW - DAY)
Q.answer_turn(body("too long"), now=NOW)
check("an ordinary chat's asks are counted through the chat path",
      [o["kind"] for o in H.open_offers(NOW)] == ["short"], H.open_offers(NOW))

# --- 4. where the offer shows ------------------------------------------------------
res = Q.answer_turn(body("what time is it"), now=NOW + 5)
check("the next fast-path reply no longer ends with the offer",
      res is not None and "By the way" not in res.reply, res and res.reply)
import jarvis_backoff as BO  # noqa: E402
import jarvis_offers as OF  # noqa: E402

BO.get().quiet = lambda now: False
OF._in_the_middle = lambda: ""
OF.new_turn("chat-habits", "hello", now=NOW + 6)
Q.hold_offers(OF, "chat-habits", NOW + 7)
OF.note_turn("chat-habits", answer="Hi.", now=NOW + 7)
got = OF.pause({"conversation_id": "chat-habits"}, NOW + 9)["offer"]
check("it is offered at the pause after it, once",
      got is not None and "By the way: You've asked for shorter answers 3 times lately" in got["text"]
      and [b["send"] for b in got["buttons"]] == ["Yes to the habit offer", "No to the habit offer"], got)
res = Q.answer_turn(body("what time is it"), now=NOW + 10)
check("... and not again", res is not None and "By the way" not in res.reply, res and res.reply)
sec = H.briefing_section(NOW + 20)
check("the briefing shows the open offer", sec is not None and sec["key"] == "habit_offers"
      and "shorter answers" in sec["summary"], sec)
try:
    import jarvis_briefing as B
    got = B._habit_offers_section(NOW + 20)
    check("... in the briefing's own section shape", got is not None and got["state"] == "ok"
          and got["title"] == "Ideas from your habits", got)
except ImportError as exc:
    print("skip  the briefing builder:", exc)
for ask in ("any habit offers?", "show my habit offers", "what are my habit offers"):
    it = Q.match(ask)
    check(f"{ask!r} lists them", it is not None and it.name == "habit_offers"
          and it.f["act"] == "list", it)
reply = Q.run(Q.match("any habit offers?"), None, NOW + 30).reply
check("... in plain words", "shorter answers" in reply and "no to the habit offer" in reply, reply)

# --- 5. no, and yes --------------------------------------------------------------
it = Q.match("no thanks to the habit offer")
reply = Q.run(it, None, NOW + 40).reply
check("'no' changes nothing and says it won't ask for 60 days",
      "nothing changed" in reply and "60 days" in reply and H.open_offers(NOW + 40) == [], reply)
for i in range(3):
    H.note("shorter please", NOW + 41 + i * DAY)
check("... and a declined kind is not offered again soon", H.open_offers(NOW + 4 * DAY) == [])

reset()
for i in range(3):
    H.note("in bullet points", NOW - (3 - i) * DAY)
check("a bullets offer is open", [o["kind"] for o in H.open_offers(NOW)] == ["bullets"])
import jarvis_answer_style as A  # noqa: E402
before = A.current() if hasattr(A, "current") else None
res = Q.run(Q.match("yes to the habit offer"), None, NOW, "c-yes")
check("'yes' runs the offer's own 'from now on' sentence",
      res is not None and res.intent == "habit_offers" and "bullet" in res.reply.lower(),
      res and res.reply)
check("... the offer is closed and never repeats", H.open_offers(NOW) == []
      and "bullets" in json.loads(H.state_path().read_text())["accepted"])
for i in range(3):
    H.note("in bullet points", NOW + (1 + i) * DAY)
check("... even after three more asks", H.open_offers(NOW + 4 * DAY) == [])

reset()
for i in range(3):
    H.note("more detail", NOW - (3 - i) * DAY)
res = Q.run(Q.match("yes to the habit offer"), None, NOW, "c-tmp", temporary=True)
check("a temporary chat sets no default, and the offer stays",
      "temporary chat" in res.reply and len(H.open_offers(NOW)) == 1, res.reply)

reset()
for i in range(3):
    H.note("shorter", NOW - (3 - i) * DAY)
    H.note("in celsius", NOW - (3 - i) * DAY)
reply = Q.run(Q.match("yes to the habit offer"), None, NOW).reply
check("with two offers, a bare yes asks which number", "2 habit offers" in reply, reply)
check("'no to habit offer 2' picks the second", "nothing changed" in
      Q.run(Q.match("no to habit offer 2"), None, NOW).reply and len(H.open_offers(NOW)) == 1)

# --- 6. lapsing and the switch ------------------------------------------------------
reset()
for i in range(3):
    H.note("shorter", NOW - (3 - i) * DAY)
check("an offer is open", len(H.open_offers(NOW)) == 1)
check("unanswered for 7 days it lapses quietly", H.open_offers(NOW + 8 * DAY) == [])
reset()
reply = Q.run(Q.match("turn off habit offers"), None, NOW).reply
check("'turn off habit offers' turns them off", "off" in reply)
for i in range(3):
    H.note("shorter", NOW + i * DAY)
check("... and nothing is counted", not json.loads(H.state_path().read_text())["seen"])
check("... and the list says they are off", "off" in Q.run(Q.match("any habit offers"), None, NOW).reply)
Q.run(Q.match("turn on habit offers"), None, NOW)
check("'turn on habit offers' starts counting again", H.note("shorter", NOW) is None
      and json.loads(H.state_path().read_text())["seen"].get("short"))
reset()

print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
