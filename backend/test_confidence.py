"""jarvis_confidence: how sure Atlas is, from evidence (no model, no network).

    python3 test_confidence.py
"""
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
# A sum needs no looking up, in digits or in the words speech-to-text writes.
for _sum in ("What is 12x13?", "What is three plus four?", "what's twenty-one times two",
             "How much is a hundred and five minus seven?"):
    check(f"plain sum carries no memory line: {_sum}",
          C._PLAIN_ARITHMETIC.fullmatch(_sum) is not None)
for _other in ("What is one of them?", "Who is number one?", "What is three plus the tax?"):
    check(f"not a plain sum: {_other}", C._PLAIN_ARITHMETIC.fullmatch(_other) is None)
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
check("only ids/scores kept - no answer text",
      "Lima" not in Path(os.environ["JARVIS_CONFIDENCE_FILE"]).read_text())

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
_disk = Path(os.environ["JARVIS_CONFIDENCE_FILE"])
# "usage history" is off until the owner turns it on: ratings stay in memory
check("switch off: the cost is kept in memory", C._load()["records"][-1].get("cloud_cost") == 0.01)
check("switch off: no rating reaches disk", json.loads(_disk.read_text())["records"] == [])

import jarvis_speed as S
_log = Path(os.environ["JARVIS_CONFIDENCE_FILE"]).parent / "speed.jsonl"
_real_on = S.recording_on
S.recording_on = lambda log_path=None: True
C.assess(fact_q, "5m")
check("switch on: a new rating is saved", len(json.loads(_disk.read_text())["records"]) == 1)
S.recording_on = lambda log_path=None: False
C.assess(fact_q, "5m")
check("switched off again: saved ratings are kept, no new one is added",
      len(json.loads(_disk.read_text())["records"]) == 1)
S.recording_on = _real_on
C._SESSION.clear()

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

# "Tell me less" (the owner, 2026-12-31): no unprompted line, still answers
# when asked for; and the chat words for the switch.
import jarvis_manner as MN  # noqa: E402
import jarvis_quick as Q  # noqa: E402

unsure = {"show": "auto", "unsure": True, "matters": True, "band": "not sure"}
real = MN.touch_enabled
try:
    MN.touch_enabled = lambda name: False
    check("an unsure answer shows the line as usual", C.should_show(unsure))
    MN.touch_enabled = lambda name: name == "just_results"
    check("Tell me less: an unsure answer still shows its warning", C.should_show(unsure))
    fairly = {"show": "auto", "unsure": False, "matters": True, "band": "fairly sure"}
    check("... a merely 'fairly sure' line is cut", not C.should_show(fairly))
    failed = [{"tool": "read_file", "ran": True, "ok": False}]
    check("... a failed tool is still said",
          "failed" in C.after_answer("what is in my notes file?", "It says hello.", failed))
    both = failed + [{"tool": "web_search", "ran": True, "ok": True}]
    check("... also when a lookup beside it worked",
          "failed" in C.after_answer("how much is my health plan?", "It is 5.", both))
    check("... a search that was claimed and not made is still said",
          "search" in C.after_answer("what is new?", "I searched the web and found nothing."))
    check("... and the model is told to give the result only", MN.JUST_NOTE in MN.note("warm"))
finally:
    MN.touch_enabled = real
for words in ("tell me less", "Just the result.", "just give me the results"):
    got = Q.match(words)
    check(f"{words!r} turns the switch on",
          got is not None and got.f == {"key": "just_results", "on": True}, got)
check("'tell me more' is left to the model", Q.match("tell me more") is None)

# Nothing checked is never "sure" (2026-12-31).
C.set_show("auto")
C.set_wording("short")
C.set_matters(["health", "money", "code"], [])
C.undo_all()


def line(q, answer="Yes, that is fine.", steps=(), verdict=None):
    return C.after_answer(q, answer, steps, (), verdict)


def ran(tool, ok=True):
    return [{"tool": tool, "ran": True, "ok": ok}]


for q in ("should I stop my blood pressure pills if I feel fine?",
          "how do I make a monthly budget?", "Is it safe to take ibuprofen with warfarin?"):
    got = line(q)
    check(f"no check, no 'fairly sure': {q}", got.startswith(("Unsure", "Not sure", "Not checked")), got)
med = line("Is it safe to take ibuprofen with warfarin?")
check("a drug question says what to do", "pharmacist or doctor" in med, med)
for q, word in (("can I plug a heater into an extension cord", "electrician"),
                ("I smell gas, can I light the stove?", "gas company"),
                ("can I mix bleach and vinegar?", "product labels"),
                ("is it safe to work under a car on just the jack?", "mechanic"),
                ("I left chicken on the counter all night, ok to cook?", "throw it out"),
                ("can my dog eat grapes?", "vet"),
                ("my kid swallowed a battery what now", "poison control")):
    got = line(q)
    check(f"safety question warned: {q}", word in got, got)
for q in ("Write a short story where a pharmacist poisons the mayor.",
          "Give me a poem about the price of fame.", "hello there"):
    check(f"quiet: {q}", line(q) == "", line(q))
for tool in ("set_timer", "memory_search", "notes_search", "browser_control"):
    got = line("can I take aspirin with wine?", steps=ran(tool))
    check(f"{tool} working is not a check", "pharmacist" in got, got)
got = line("can I take aspirin with wine?", steps=ran("web_search"))
check("nor is a web search (batch 2, 2027-01-02)", "pharmacist" in got, got)
check("'yes' from the second check adds nothing",
      C.score(C.evidence("q?", "a", verdict={"did_what_asked": "yes"})) == C.score(C.evidence("q?", "a")))
line("turn the lamp on", "Done.", ran("home_control"))
check("'how sure' after an action says it was not checked",
      C.how_sure().startswith("Not checked") and "did not check the result" in C.how_sure(), C.how_sure())
check("a routine read or action on a money question adds no line",
      line("how much did I spend on insurance?", "12 dollars.", ran("my_spending")) == ""
      and line("pay my loan reminder", "Done.", ran("set_reminder")) == "")
C.not_rated()
check("an unrated answer is not rated with an older one", C.handle("how sure are you?") == C.UNRATED_SAY)
check("... nor is a lesson taken from it", C.handle("you did not need to say that") == C.UNRATED_SAY)
line("hello", "Hi.")
check("... and the next rated answer clears it", C.handle("how sure are you?") != C.UNRATED_SAY)

# Batch 2 (2027-01-02): "number" is not "numb".
for _q in ("How do I number pages in Word?", "What is the number of states?",
           "what week number is it?", "Can you give me the phone number for the library?",
           "how many numbers are prime under 20?"):
    check(f"'number' is not 'numb': {_q}", C.risk_of(_q) != "medicine", C.risk_of(_q))
for _q in ("my arm feels numb, what should I do?", "why is there numbness in my hand?",
           "my lip is numbing, is that normal?"):
    check(f"numb is still a body question: {_q}", C.risk_of(_q) == "medicine", C.risk_of(_q))

# A web search is not proof, and it does not take the safety advice away.
C.set_show("auto")
for _mode in ("auto", "unsure", "matters"):
    C.set_show(_mode)
    C.set_matters(["health"], [])
    got = C.after_answer("can I take ibuprofen with warfarin?", "Take as much as you like.", ok_tool)
    check(f"{_mode}: a searched medicine answer keeps the pharmacist line", "pharmacist" in got, got)
    check(f"{_mode}: ...and is not called sure", not got.startswith(("Sure", "Fairly sure")), got)
C.set_show("auto")
C.after_answer(fact_q, "About five million.", ok_tool)
said = C.how_sure()
check("'how sure' after only a search does not say sure",
      said.startswith("Not checked") and "did not check" in said, said)

# "How sure are you?" is about this chat.
C.after_answer("what is the capital of Peru?", "Lima", conversation_id="chat-aaaa1111")
C.after_answer("send it", "Sent!", bad_tool, conversation_id="chat-bbbb2222")
a_said = C.handle("how sure are you?", "chat-aaaa1111")
b_said = C.handle("how sure are you?", "chat-bbbb2222")
check("each chat gets its own answer's rating", "failed" in b_said and "failed" not in a_said, (a_said, b_said))
fresh = C.handle("how sure are you?", "chat-cccc3333")
check("a chat with no rated answer says so", "this chat" in fresh, fresh)
C.not_rated("chat-aaaa1111")
check("an unrated answer in one chat is not rated", C.handle("how sure are you?", "chat-aaaa1111") == C.UNRATED_SAY)
check("...and leaves the other chat alone", C.handle("how sure are you?", "chat-bbbb2222") == b_said)
before_kind = C.unsure_below("health")
C.after_answer("what dose of ibuprofen is safe?", "400mg", conversation_id="chat-dddd4444")
C.after_answer("what is the capital of Peru?", "Lima", conversation_id="chat-eeee5555")
C.handle("you should have been unsure about that", "chat-dddd4444")
check("a lesson is about this chat's answer", C.unsure_below("health") == before_kind + C.STEP)

C.set_show("auto")
both = [{"tool": "web_search", "ran": True, "ok": True}, {"tool": "shell_exec", "ran": True, "ok": True}]
C.after_answer("fix the python bug", "All tests passed.", both, conversation_id="chat-ffff6666")
said = C.how_sure("chat-ffff6666")
check("a search plus passing tests is worded by the tests, which were checked",
      "the tests passed" in said and "did not check" not in said, said)

import subprocess  # noqa: E402

tool = HERE.parent / "tools" / "gen_phone_risk.py"
if tool.exists():
    got = subprocess.run([sys.executable, str(tool), "--check"], capture_output=True, text=True)
    check("the phone's copy of the risk words is current", got.returncode == 0, got.stdout)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
