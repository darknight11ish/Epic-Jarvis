#!/usr/bin/env python3
"""Chat clarity (2026-12-12): a bare "yes" carries on Atlas's own offer (field
test E14), a near-miss command gets "did you mean" taps, and every tool failure
is said in one plain sentence. Stand-ins only; nothing is loaded or sent.

    python3 test_chat_clarity.py
"""
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["JARVIS_CONFIG_DIR"] = tempfile.mkdtemp(prefix="chat-clarity-")
os.environ["OPENJARVIS_CONFIG_DIR"] = tempfile.mkdtemp()
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.append(str(HERE / "rebuilt"))
import jarvis_agent as A  # noqa: E402
import jarvis_quick as Q  # noqa: E402

PASSED = FAILED = 0


def check(name, cond, detail=""):
    global PASSED, FAILED
    if cond:
        PASSED += 1
    else:
        FAILED += 1
        print("FAIL", name, "|", detail)


def convo(*pairs):
    out = []
    for i, text in enumerate(pairs):
        out.append({"role": "user" if i % 2 == 0 else "assistant", "content": text})
    return out


OFFER = "I can: 1. list your notes 2. tidy them. Would you like me to tidy them?"

# ---- E14: yes after an offer ------------------------------------------------
got = A.with_offer_yes_note(convo("what can you do with my notes", OFFER, "yes"))
check("a yes after an offer gets one system line before it", len(got) == 4 and got[2]["role"] == "system", got)
check("... quoting Atlas's own question", "Would you like me to tidy them?" in got[2]["content"], got)
check("... and the yes itself is untouched", got[3] == {"role": "user", "content": "yes"}, got)
for word in ("Yes please!", "sure", "go ahead", "ok", "Yeah"):
    check("a bare '%s' counts" % word,
          bool(A.offer_yes_words(convo("q", OFFER, word))), word)
for word in ("yes the milk one", "no", "what do you mean", "yes, and also email Sam"):
    check("not a bare yes: '%s'" % word, A.offer_yes_words(convo("q", OFFER, word)) == "", word)
check("no offer, no note", A.offer_yes_words(convo("q", "It is sunny today.", "yes")) == "")
check("a yes with no earlier answer adds nothing", A.with_offer_yes_note(convo("yes")) == convo("yes"))
src = convo("q", OFFER, "yes")
A.with_offer_yes_note(src)
check("the caller's list is never changed", len(src) == 3)
check("a list or odd content never raises",
      A.offer_yes_words([{"role": "assistant", "content": [{"type": "text", "text": OFFER}]},
                         {"role": "user", "content": None}, 5, None]) == "")

# ---- did you mean -----------------------------------------------------------
now = time.time()
for typo, want in (("whats the wether", "What is the weather"), ("list my nots", "List my notes"),
                   ("what tim is it", "What time is it")):
    r = Q._answer_one(typo, conversation="c-" + typo, now=now)
    check("near miss asks: " + typo, r is not None and r.intent == "did_you_mean"
          and want in r.reply, r and r.reply)
    check("... with tap choices", r is not None and r.choices and r.choices[0]["id"] == "1", r)
r = Q._answer_one("what time is it", conversation="c-x", now=now)
check("an exact command is not asked about", r is None or r.intent != "did_you_mean")
for text in ("hello there", "what is my sandwich", "tell me a story about a dragon"):
    r = Q._answer_one(text, conversation="c-" + text, now=now)
    check("a normal sentence is left to the model: " + text,
          r is None or r.intent != "did_you_mean", r and r.reply)
# A "not" is not a typo: "what can't you do" asks the opposite of "what can you do".
for text in ("what can't you do", "what can you not do", "what cannot you do",
             "what is not on my calendar"):
    r = Q._answer_one(text, conversation="c-not", now=now)
    check("a negated question is never guessed: " + text,
          r is None or r.intent != "did_you_mean", r and r.reply)
check("no conversation id, no question", Q._did_you_mean("whats the wether", None, now) is None)
r = Q._answer_one("whats the wether", conversation="c-priv", now=now, private=True)
check("a private chat never gets the question", r is None or r.intent != "did_you_mean")
r = Q._answer_one("whats the wether", conversation="c-pick", now=now)
picked = Q._answer_one("1", conversation="c-pick", now=now)
check("tapping the choice runs the real read", picked is not None and picked.intent == "weather_now",
      picked and picked.intent)
for phrase in Q._DID_YOU_MEAN_PHRASES:
    got = Q.match(phrase)
    check("every offered phrase is a real read-only command: " + phrase,
          got is not None and got.name in Q.READ_ONLY_INTENTS, got)

# ---- one shared tool-failure sentence ---------------------------------------
line = A.tool_failure_line("calendar_read", {"ok": False, "error": "RuntimeError: refused: no calendar is set up"})
check("the failure says what could not be done and the reason", "no calendar is set up" in line, line)
check("... without the error class", "RuntimeError" not in line, line)
check("... and says nothing was made up", "not made up an answer" in line, line)
check("same wording for an unknown tool", A.tool_failure_line("zzz", {"ok": False}).startswith("I could not finish that step."))
check("a long reason is cut", len(A.tool_failure_line("zzz", {"error": "x" * 900})) < 400)
check("a non-dict result never raises", A.tool_failure_line("zzz", None).startswith("I could not finish"))
check("github and spending keep their own lines",
      "github_comment" in A._OWN_FAILURE_LINE and "my_spending" in A._OWN_FAILURE_LINE)

print(f"{PASSED} passed, {FAILED} failed")
sys.exit(1 if FAILED else 0)
