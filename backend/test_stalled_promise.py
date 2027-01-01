"""A promise nothing kept is named: "I'll add it." and then nothing.

THE OWNER'S LIVE FIELD TEST (2026-12-06, checks 52, 55, 56, 57 and the reminder
edits before them). Five times the model ANNOUNCED an action and the turn
ended: no tool ran, no approval card was raised, and nothing told the owner that
nothing had happened. For example:

    YOU:    add a work item called Zebra check to the Field Test App project
    ATLAS:  I'll add 'Zebra check' to the Field Test App project.
            (and that is all)

`jarvis_claims` already caught a claim in the PAST tense ("Done", "I've
added"). A promise in the FUTURE tense was invisible to it. This suite proves
the new check, `jarvis_claims.promised_but_not_done`, and the one true line it
adds, in three places:

  1. THE SHAPES. The five sentences from the field test are caught; questions,
     offers, conditions, promises about later, introductions to content that
     follows, and ordinary remarks ("I'll keep that in mind") are left alone.
  2. THE TURN'S OWN EVIDENCE. A turn that attempted any tool, or raised a card,
     is never corrected - a denied card has its own honest story. A promise that
     is not at the END of the answer is not corrected either.
  3. THE REAL TURN. The exact field-test sentence, driven through the real
     `run_local_turn` with a scripted model, comes back with the model's words
     UNCHANGED and one true line after them - and the same sentence on a turn
     that asked a question, or that ran a tool, comes back with no line at all.

The line itself must not be a claim and must not be a promise, or it would be
corrected in its turn.

No model, no network. A skip is never a pass here; nothing in this file skips.

    py -3 -B backend/test_stalled_promise.py
"""
import json
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_agent.py", "jarvis_claims.py")
import jarvis_agent as AG  # noqa: E402
import jarvis_claims as CL  # noqa: E402
import test_agent as TA  # noqa: E402

FAILED, PASSED = [], []
URL = "http://127.0.0.1:11434"

#: Every one of these is a sentence the owner's field test actually printed, or
#: the same shape with another verb.
STALLS = [
    "I'll add 'Zebra check' to the Field Test App project.",
    "I'll check the work list for the Field Test App project.",
    "I'll change the title of pull request #1 to 'Zebra Title'.",
    "I'll need to find that note first. I'll search your notes to find it.",
    "Sure, let me look up the latest release.",
    "Okay, I will close issue 2 on that repository.",
]
#: Each of these must be left alone, and why.
FINE = [
    ("a question", "Want me to add it?"),
    ("an offer that ends on a question", "I'll add it. Which project do you want?"),
    ("a condition", "I'll add it once you tell me which project."),
    ("a promise about later", "I'll remind you tomorrow."),
    ("a promise about how I will talk", "Next time I'll write shorter answers."),
    ("an introduction to content that follows", "I'll draft it:\n- one\n- two"),
    ("a remark about remembering", "I'll keep that in mind."),
    ("make sure", "I'll make sure to keep that in mind."),
    ("an ordinary answer", "Here is the answer. It is 395."),
    ("a promise in the middle of a long answer",
     "I'll add the steps below. First, open Settings. Second, pick Voice. "
     "Third, switch the listening toggle on. That is all there is to it."),
    ("an answer that is empty", ""),
]


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def _turn(said, *, user="add a work item", tool_rounds=(), tools=None, spoken=False):
    """One real local turn with a scripted model. Returns (result, stream bytes)."""
    responses = list(tool_rounds) + [
        {"choices": [{"message": {"role": "assistant", "content": said}}]}]
    opener, _calls = TA.scripted_stream(responses)
    message = {"role": "user", "content": user,
               "provenance": "voice" if spoken else "typed"}
    streamed = []
    with TA.NoRealIO():
        res = AG.run_local_turn(
            [dict(message)], "qwen3:8b", ollama_url=URL,
            stream_out=streamed.append, gate_check=TA.allow,
            request={"messages": [message]}, stream=True,
            open_stream=opener,
            enabled_tools=tools if tools is not None else set())
    return res, b"".join(streamed)


def _tool_call(name, args):
    return {"choices": [{"message": {"role": "assistant", "tool_calls": [
        {"id": "1", "function": {"name": name, "arguments": json.dumps(args)}}]}}]}


# --------------------------------------------------------------------------
#   1. The shapes
# --------------------------------------------------------------------------

def t_the_field_test_sentences_are_caught():
    for sentence in STALLS:
        check(f"caught: {sentence[:60]}", CL.promised_but_not_done(sentence, []),
              sentence)


def t_a_timer_nobody_set_is_not_promised():
    """Field test 2026-12-31: Atlas Live answered a lost-first-word "give me
    20 more minutes" with a promise no timer could keep."""
    said = "Twenty minutes. I'll let you know when the time is up."
    check("the promise with nothing run is named",
          CL.promised_but_not_done(said, [], 0) is True)
    check("also with the minutes named",
          CL.promised_but_not_done("I will tell you when 20 minutes are up.", [], 0) is True)
    check("after a timer was really set it is left alone",
          CL.promised_but_not_done(said, [{"tool": "set_timer", "ok": True}], 0) is False)
    check("a condition is not a promise",
          CL.promised_but_not_done("If you set a timer, I'll let you know when the time is up.",
                                  [], 0) is False)


def t_everything_else_is_left_alone():
    for why, sentence in FINE:
        check(f"left alone ({why})",
              CL.promised_but_not_done(sentence, []) is False, sentence)


# --------------------------------------------------------------------------
#   2. The turn's own evidence
# --------------------------------------------------------------------------

def t_a_turn_that_tried_any_tool_is_never_corrected():
    said = STALLS[0]
    for step in ({"tool": "todo_add", "ran": False, "ok": False, "outcome": "refused"},
                 {"tool": "todo_add", "ran": True, "ok": True}):
        check(f"a turn with a step ({step['outcome'] if 'outcome' in step else 'ran'}) "
              "is left to its own story",
              CL.promised_but_not_done(said, [step]) is False, step)
    check("a turn that raised a card is left alone",
          CL.promised_but_not_done(said, [], cards=1) is False)
    check("a turn that raised no card is corrected",
          CL.promised_but_not_done(said, [], cards=0) is True)


def t_the_line_is_neither_a_claim_nor_a_promise():
    for line in (CL.STALLED_PROMISE_LINE, CL.STALLED_PROMISE_SPOKEN):
        check("the true line is not itself a claim",
              CL.sentence_claims_action(line) is False
              and CL.claims_done(line) is False, line)
        check("... and is not itself a promise (it would be corrected in its turn)",
              CL.promised_but_not_done(line, []) is False, line)
    check("the spoken version has no brackets",
          "(" not in CL.STALLED_PROMISE_SPOKEN and ")" not in CL.STALLED_PROMISE_SPOKEN)
    check("... and both say nothing was done",
          "nothing was done" in CL.STALLED_PROMISE_LINE
          and "nothing was done" in CL.STALLED_PROMISE_SPOKEN)


def t_a_broken_checker_never_costs_the_answer():
    check("a missing text is no promise", CL.promised_but_not_done(None, []) is False)
    check("odd steps are no promise",
          CL.stalled_promise_line("I'll add it.", object()) in
          ("", CL.STALLED_PROMISE_LINE))


# --------------------------------------------------------------------------
#   3. Where the line is said
# --------------------------------------------------------------------------

def t_postscript_lines_says_it_once_after_the_answer():
    lines = AG.postscript_lines(STALLS[0], ())
    check("one correction, of kind claim", [k for k, _ in lines] == ["claim"], lines)
    check("... and it is the stalled-promise line",
          lines and lines[0][1] == CL.STALLED_PROMISE_LINE, lines)
    spoken = AG.postscript_lines(STALLS[0], (), spoken=True)
    check("a spoken answer gets the version with no brackets",
          spoken and spoken[0][1] == CL.STALLED_PROMISE_SPOKEN, spoken)
    check("an honest answer gets no line", AG.postscript_lines("It is 395.", ()) == [])
    check("a past-tense claim keeps ITS line only (never two lines)",
          [k for k, _ in AG.postscript_lines("Done. I've added it.", ())]
          == ["claimed_undone"])


def t_the_real_turn_keeps_the_words_and_adds_the_truth():
    said = STALLS[0]
    res, blob = _turn(said)
    after = TA.answer_text([blob])
    check("the model's own words are kept exactly", after.startswith(said), after)
    check("... followed by the one true line",
          after.endswith(CL.STALLED_PROMISE_LINE), after)
    check("... said once", after.count("nothing ran") == 1, after)
    check("... and the kept answer matches what was streamed",
          res["answer"].strip() == after.strip(), (res["answer"], after))


def t_the_real_turn_leaves_a_question_alone():
    said = "I'll add it. Is that a coding project or a life project?"
    res, blob = _turn(said)
    after = TA.answer_text([blob])
    check("a turn that asks the owner a question gets no line",
          after == said and CL.STALLED_PROMISE_LINE not in after, after)


def t_the_real_turn_after_a_tool_ran_gets_no_line():
    first = _tool_call("calculator", {"expression": "17*23+4"})
    res, blob = _turn("I'll add that up for you. The answer is 395.",
                      tool_rounds=[first], tools={"calculator"})
    after = TA.answer_text([blob])
    check("a turn where a tool ran is not corrected",
          CL.STALLED_PROMISE_LINE not in after, after)


if __name__ == "__main__":
    for fn in (t_the_field_test_sentences_are_caught,
               t_everything_else_is_left_alone,
               t_a_turn_that_tried_any_tool_is_never_corrected,
               t_the_line_is_neither_a_claim_nor_a_promise,
               t_a_broken_checker_never_costs_the_answer,
               t_postscript_lines_says_it_once_after_the_answer,
               t_the_real_turn_keeps_the_words_and_adds_the_truth,
               t_the_real_turn_leaves_a_question_alone,
               t_a_timer_nobody_set_is_not_promised,
               t_the_real_turn_after_a_tool_ran_gets_no_line):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
