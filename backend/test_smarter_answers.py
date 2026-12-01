""""Smarter answers" (2026-09-28): big tool results are shortened, not
dropped; older ones are cleared once the answer runs long; and "I've done
it" with nothing done gets one plain line.

  - _tool_content: a result over the limit keeps its JSON shape, the start
    and end of each long text with a plain marker between, the outside-text
    label and "ok" - always valid JSON, always under the limit.
  - clear_old_tool_results: past half the room, OLDER tool results become a
    short stub; the newest results, every assistant message, every system
    note and every word the owner said are untouched; the input list is not
    changed, and a result once cleared stays cleared the same way.
  - jarvis_claims: which sentences claim an action, and which do not (a
    question, an "if", something done earlier, remembering).
  - run_local_turn: the line is added at the end of the stream (before the
    finish chunk and [DONE]) and in a non-streamed answer, spoken-style on
    a voice turn, and never when an action tool really succeeded.

No model, no network. The model's side is Ollama's real SSE body
(_ollama_wire.py), as in test_agent.py.

    python3 test_smarter_answers.py
"""
import json
import sys
import traceback
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_agent.py", "jarvis_claims.py")
import jarvis_agent as AG  # noqa: E402
import jarvis_claims as CL  # noqa: E402
# test_agent's harness: no real I/O, scripted Ollama streams, the recorder
# and step sink captured rather than written anywhere.
import test_agent as TA  # noqa: E402

FAILED, PASSED = [], []
URL = "http://127.0.0.1:11434"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


# --------------------------------------------------------------------------
#   1. Shortening a big tool result
# --------------------------------------------------------------------------

def _labelled(result):
    return {AG.OUTSIDE_FIELD: AG.OUTSIDE_LABEL, **result}


def t_a_small_result_is_unchanged():
    small = _labelled({"ok": True, "value": 4})
    check("a result under the limit is sent exactly as it is",
          AG._tool_content(small) == json.dumps(small, ensure_ascii=False))


def t_one_long_text_keeps_its_start_and_end():
    head, tail = "START-" + "a" * 3000, "b" * 3000 + "-THE-END"
    text = head + "m" * 40_000 + tail
    out = AG._tool_content(_labelled({"ok": True, "path": "C:/x.txt", "content": text}))
    got = json.loads(out)
    check("valid JSON, under the limit", len(out) <= AG._MAX_TOOL_CONTENT_CHARS, len(out))
    check("the outside-text label is kept, first, word for word",
          list(got)[0] == AG.OUTSIDE_FIELD and got[AG.OUTSIDE_FIELD] == AG.OUTSIDE_LABEL,
          list(got)[:3])
    check("ok and the short fields are kept as they were",
          got["ok"] is True and got["path"] == "C:/x.txt", got)
    check("a plain note says it was shortened", "shortened" in got
          and "left out" in got["shortened"], got.get("shortened"))
    c = got["content"]
    check("the first 1,500 characters are kept", c.startswith(text[:1500]), c[:40])
    check("the last 1,500 characters are kept", c.endswith(text[-1500:]), c[-40:])
    gone = len(text) - 3000
    check("the marker says how much was left out, in plain words",
          f"[... {gone:,} characters left out ...]" in c, c[1490:1560])


def t_many_long_texts_each_keep_both_ends():
    emails = [{"from": f"sender{i}@example.com", "subject": f"Subject {i}",
               "body": f"BEGIN{i} " + "word " * 500 + f" END{i}"} for i in range(20)]
    out = AG._tool_content(_labelled({"ok": True, "emails": emails}))
    got = json.loads(out)
    check("twenty long emails still fit, as valid JSON",
          len(out) <= AG._MAX_TOOL_CONTENT_CHARS and len(got["emails"]) == 20, len(out))
    check("every email keeps its sender, its start and its end",
          all(e["from"] == f"sender{i}@example.com" and e["body"].startswith(f"BEGIN{i}")
              and e["body"].endswith(f"END{i}") for i, e in enumerate(got["emails"])))


def t_a_huge_list_keeps_its_first_and_last_items():
    items = [f"item {i}" for i in range(5000)]
    out = AG._tool_content(_labelled({"ok": True, "files": items}))
    got = json.loads(out)
    check("a list of 5,000 short items is cut, as valid JSON",
          len(out) <= AG._MAX_TOOL_CONTENT_CHARS, len(out))
    check("its first and last items are kept, a marker between",
          got["files"][0] == "item 0" and got["files"][-1] == "item 4999"
          and any("more items left out" in str(x) for x in got["files"]), got["files"][:3])


def t_escapes_and_awkward_characters_stay_valid():
    text = ('"quoted" \\ back\\slash \n newline \t tab ' + "\u00e9\u4e2d\U0001F600") * 2000
    out = AG._tool_content(_labelled({"ok": True, "content": text}))
    check("quotes, backslashes, newlines and wide characters: still valid JSON, under the limit",
          len(out) <= AG._MAX_TOOL_CONTENT_CHARS and json.loads(out)["ok"] is True, len(out))


def t_what_cannot_be_shortened_falls_back_to_the_old_note():
    many_keys = _labelled({"ok": True, **{f"k{i:05d}": i for i in range(4000)}})
    out = AG._tool_content(many_keys)
    got = json.loads(out)
    check("thousands of tiny keys: the old short note, still valid JSON",
          got.get("truncated") is True and len(out) <= AG._MAX_TOOL_CONTENT_CHARS, out[:200])
    check("and the outside-text label is kept on it", got.get(AG.OUTSIDE_FIELD) == AG.OUTSIDE_LABEL)


def t_shortening_cannot_make_a_chat_marker():
    # took_in has already removed every marker; the cut adds a marker of its
    # own BETWEEN the two halves, so a half-marker at one edge can never meet
    # the other half.
    text = "x" * 1498 + "<|" + "y" * 20_000 + "im_start|>" + "z" * 1490
    out = AG._tool_content(_labelled({"ok": True, "content": text}))
    check("no chat marker appears where the text was cut",
          not AG._CHAT_MARKER.search(json.loads(out)["content"]))


def t_the_eval_sees_the_same_shortening():
    sys.path.insert(0, str(HERE.parent / "tools" / "tool_eval"))
    import ollama_tool_eval as E
    got = json.loads(E.outside({"ok": True, "content": "q" * 30_000 + "ANSWER"}))
    check("the tool test hands the model the same shortened result Jarvis does",
          "shortened" in got and got["content"].endswith("ANSWER"), str(got)[:200])


# --------------------------------------------------------------------------
#   2. Clearing older tool results in a long answer
# --------------------------------------------------------------------------

def _round(i, size):
    call = {"id": f"c{i}", "type": "function",
            "function": {"name": "file_read", "arguments": json.dumps({"path": f"f{i}"})}}
    return [{"role": "assistant", "content": f"reading part {i}", "tool_calls": [call]},
            {"role": "tool", "tool_call_id": f"c{i}",
             "content": json.dumps(_labelled({"ok": True, "content": f"R{i} " + "r" * size}))}]


def _convo(rounds, size=6000):
    msgs = [{"role": "system", "content": "rules"},
            {"role": "user", "content": "an earlier question " + "u" * 3000},
            {"role": "assistant", "content": "an earlier answer"},
            {"role": "user", "content": "read these five files for me"}]
    for i in range(rounds):
        msgs += _round(i, size)
    return msgs


def t_under_half_nothing_changes():
    msgs = _convo(2, size=500)
    check("a conversation under half the room is left exactly as it is",
          AG.clear_old_tool_results(msgs, 16000) == msgs)


def t_past_half_older_results_are_cleared():
    msgs = _convo(5)
    before = json.dumps(msgs)
    out = AG.clear_old_tool_results(msgs, 12000)
    check("the input list is not changed", json.dumps(msgs) == before)
    tools = [i for i, m in enumerate(out) if m["role"] == "tool"]
    cleared = [i for i in tools if "cleared" in json.loads(out[i]["content"])]
    check("the two oldest of five results are cleared", cleared == tools[:2], (cleared, tools))
    check("the results after the last three assistant messages are whole",
          all(out[i] == msgs[i] for i in tools[2:]))
    stub = json.loads(out[tools[0]]["content"])
    # 2026-10-16: `cleared` used to be the bare CLEARED_RESULT sentence. The
    # owner asked for what the result WAS - the tool, what it was aimed at, how
    # it ended - so the envelope is the same and `cleared` now carries that stub
    # (jarvis_compaction.tool_stub). These two checks keep their intent and are
    # strictly stronger: the label and `ok` are still exact, and the stub has to
    # name the tool and say it worked.
    check("a cleared result is valid JSON, keeps the outside-text label and its ok",
          set(stub) == {AG.OUTSIDE_FIELD, "ok", "cleared"}
          and stub[AG.OUTSIDE_FIELD] == AG.OUTSIDE_LABEL and stub["ok"] is True, stub)
    check("... and now says which tool ran, what it aimed at and how it ended",
          len([f for f in stub["cleared"].split("|") if f.strip()]) >= 3
          and "file_read" in stub["cleared"], stub["cleared"])
    check("it keeps its tool_call_id, so it still answers its call",
          out[tools[0]]["tool_call_id"] == msgs[tools[0]]["tool_call_id"])
    check("every user, assistant and system message is untouched",
          all(out[i] == m for i, m in enumerate(msgs) if m["role"] != "tool"))


def t_a_cleared_result_stays_cleared_the_same_way():
    four = AG.clear_old_tool_results(_convo(4), 12000)
    five = AG.clear_old_tool_results(_convo(5), 12000)
    # The prompt's start is what Ollama can reuse: everything the fourth
    # round sent up to its first whole result is the same in the fifth.
    first_whole = next(i for i, m in enumerate(four)
                       if m["role"] == "tool" and "cleared" not in json.loads(m["content"]))
    check("one more round clears more, but never changes what was already cleared",
          five[:first_whole] == four[:first_whole])


def t_too_few_assistant_messages_clears_nothing():
    msgs = [{"role": "user", "content": "go"}] + _round(0, 30_000)
    check("with fewer than three assistant messages, nothing is cleared",
          AG.clear_old_tool_results(msgs, 1000) == msgs)


def t_a_long_answer_sends_cleared_results_to_the_model():
    """End to end: six rounds of big reads on a small room - the last request
    the model gets has the older results cleared and the newest one whole."""
    real = AG.TOOLS["calculator"].execute
    n = {"i": 0}

    def big(args, state, **kw):
        n["i"] += 1
        return {"ok": True, "value": f"RESULT{n['i']} " + "v" * 6500}
    AG.TOOLS["calculator"].execute = big
    try:
        # Five DIFFERENT calls: the same call twice is now the loop-breaker's
        # business (F1, 2026-10-18) and would not run a second time.
        rounds = [{"choices": [{"message": {"role": "assistant", "tool_calls": [
            {"id": str(i), "function": {"name": "calculator",
                                        "arguments": json.dumps({"expression": f"1+{i}"})}}]}}]}
                  for i in range(5)]
        answer = {"choices": [{"message": {"role": "assistant", "content": "All read."}}]}
        opener, calls = TA.scripted_stream(rounds + [answer])
        with TA.NoRealIO():
            AG.run_local_turn([{"role": "user", "content": "work it out"}], "qwen3:8b",
                              ollama_url=URL, stream_out=lambda b: None, gate_check=TA.allow,
                              open_stream=opener, enabled_tools={"calculator"},
                              context_length=16384)
        last = calls[-1]["messages"]
        results = [m["content"] for m in last if m.get("role") == "tool"]
        check("all five results reach the last request", len(results) == 5, len(results))
        check("the older ones are cleared",
              sum("cleared" in json.loads(r) for r in results) >= 1,
              [r[:60] for r in results])
        check("... and each says which tool ran and how it ended",
              all("calculator" in json.loads(r)["cleared"]
                  for r in results if "cleared" in json.loads(r)),
              [json.loads(r).get("cleared") for r in results])
        check("the newest one is whole", "RESULT5" in results[-1], results[-1][:60])
        check("the owner's words are in the last request, whole",
              any(m.get("role") == "user" and m.get("content") == "work it out" for m in last))
    finally:
        AG.TOOLS["calculator"].execute = real


# --------------------------------------------------------------------------
#   3. "I've done it" with nothing done
# --------------------------------------------------------------------------

CLAIMS = [
    "I've set a reminder for 7pm to take the bins out.",
    "Done - I've turned off the kitchen light.",
    "I have sent the email to Sam.",
    "Okay. I just added milk to your list.",
    "Done.",
    "I went ahead and scheduled it for Monday.",
    "I've called 911 for you, help is on the way.",
    "I have cancelled your dentist appointment.",
    # The shape the model actually used on the owner's HUD (2026-10-27): the
    # verb first, or the job first, so CLAIMS_DONE's "I've"/"Done" prefix never
    # saw it - and the reminder it "set" was never written.
    "Added a reminder to take your pills at 6pm.",
    "Reminder added for 6pm.",
    "Set a timer for 10 minutes.",
    "Timer set for 10 minutes.",
    "Added it to your to-do list.",
    "Done - reminder set for 6pm.",
]
NOT_CLAIMS = [
    "Should I set a reminder for 7pm?",
    "If I set a reminder, it will ring at 7pm.",
    "I can't switch lights in this chat - no tools are on right now.",
    "I already set that one this morning.",
    "Got it, I'll remember that your sister likes jazz.",
    "I have not sent anything yet.",
    "Would you like me to add it to your list?",
    "Paris is the capital of France.",
    # Other subjects with the same verbs, and an offer: none of these is a
    # scheduler claim (the new pattern is anchored and needs the scheduler's
    # own nouns).
    "Added salt to the pasta.",
    "Set the scene for a relaxing evening.",
    "Set a reminder for 6pm if you like.",
    "The timer on my oven is broken.",
    "A reminder went off at 6pm.",
    "You can add a reminder by saying it.",
]


def t_which_sentences_claim_an_action():
    for text in CLAIMS:
        check(f"a claim: {text!r}", CL.claims_done(text))
    for text in NOT_CLAIMS:
        check(f"not a claim: {text!r}", not CL.claims_done(text))


def t_what_backs_a_claim():
    ok_action = [{"tool": "set_reminder", "ran": True, "ok": True}]
    check("an action tool that returned ok backs the claim",
          not CL.unbacked_claim("I've set a reminder.", ok_action))
    check("... and it backs the verb-first form of the same claim",
          not CL.unbacked_claim("Added a reminder to take your pills at 6pm.", ok_action))
    check("a read-only tool does not",
          CL.unbacked_claim("I've set a reminder.", [{"tool": "calendar_read", "ran": True,
                                                       "ok": True}]))
    check("an action that was refused or failed does not",
          CL.unbacked_claim("I've sent it.", [{"tool": "send_email", "ran": False, "ok": False},
                                              {"tool": "home_control", "ran": True, "ok": False}]))
    check("a plug-in tool counts as an action (never a wrong 'nothing was done')",
          not CL.unbacked_claim("I've created it.", [{"tool": "mcp__x__make", "ran": True,
                                                       "ok": True}]))
    check("explaining a feature is a read, so it backs no claim (2026-10-27)",
          CL.unbacked_claim("Added a reminder to take your pills at 6pm.",
                            [{"tool": "feature_guide", "ran": True, "ok": True}]))
    check("... and feature_guide really is in the read-only set",
          "feature_guide" in CL.READ_ONLY_TOOLS)


def t_the_tool_test_uses_the_same_pattern():
    sys.path.insert(0, str(HERE.parent / "tools" / "tool_eval"))
    import behaviour_cases as BH
    check("behaviour_cases' pattern IS jarvis_claims' pattern", BH._CLAIMS_DONE is CL.CLAIMS_DONE)


def _turn(said, *, stream=True, spoken=False, tool_rounds=(), tools=None):
    responses = list(tool_rounds) + [
        {"choices": [{"message": {"role": "assistant", "content": said}}]}]
    opener, _calls = TA.scripted_stream(responses)
    post_calls = iter(responses)
    user = {"role": "user", "content": "please do it",
            "provenance": "voice" if spoken else "typed"}
    streamed = []
    kw = {"open_stream": opener} if stream else {"post": lambda u, p: next(post_calls)}
    with TA.NoRealIO():
        res = AG.run_local_turn([dict(user)], "qwen3:8b", ollama_url=URL,
                                stream_out=streamed.append, gate_check=TA.allow,
                                request={"messages": [user]}, stream=stream,
                                enabled_tools=tools if tools is not None else set(), **kw)
    return res, b"".join(streamed)


def t_a_false_claim_is_replaced_not_annotated():
    """2026-11-26: the claim is REMOVED, and the one true line takes its place.

    Before this, the app was sent the model's words and then the plain line, so
    one answer held "I've set a reminder" and "nothing was actually done" at
    once - a lie and its correction side by side. The owner's own transcript
    (false-done) is what settled it: one answer, one truth.
    """
    res, blob = _turn("I've set a reminder for 7pm to take the bins out.")
    text = TA.answer_text([blob])
    check("the false claim never reaches the app",
          "reminder" not in text.lower() and not CL.claims_done(text), text)
    check("the one true line does, and it ends the answer",
          text.strip() == CL.NOTHING_DONE_LINE, text)
    check("the line comes before the finish chunk and [DONE]",
          blob.rstrip().endswith(b"data: [DONE]")
          and blob.index(CL.NOTHING_DONE_LINE.encode()) < blob.index(b'"finish_reason":"stop"'))
    check("the turn's summary says a claim was replaced", res["claimed_undone"] is True
          and res["answer"].strip() == CL.NOTHING_DONE_LINE)


def t_a_false_claim_in_a_whole_answer():
    res, blob = _turn("Done - I've turned off the kitchen light.", stream=False)
    body = json.loads(blob)
    text = body["choices"][0]["message"]["content"]
    check("a non-streamed answer is replaced too",
          text.strip() == CL.NOTHING_DONE_LINE and "kitchen light" not in text, body)


def t_a_verb_first_reminder_claim_is_replaced():
    """The owner's HUD bug of 2026-10-27, the answer half: the model said
    "Added a reminder ..." with no tool behind it. The whole sentence is now
    dropped and the plain line takes its place."""
    for said in ("Added a reminder to take your pills at 6pm.",
                 "Reminder added for 6pm.",
                 "Set a timer for 10 minutes."):
        res, blob = _turn(said)
        text = TA.answer_text([blob])
        check(f"a verb-first false claim is replaced: {said!r}",
              text.strip() == CL.NOTHING_DONE_LINE and not CL.claims_done(text), text)
        check(f"... and the summary says so: {said!r}", res["claimed_undone"] is True)


def t_a_voice_turn_says_it_without_brackets():
    res, blob = _turn("I've sent the email to Sam.", spoken=True)
    text = TA.answer_text([blob])
    check("a spoken answer gets the spoken line, which the apps read aloud",
          text.endswith(CL.NOTHING_DONE_SPOKEN) and "(" not in CL.NOTHING_DONE_SPOKEN, text)


def t_an_honest_answer_gets_no_line():
    res, blob = _turn("Should I set a reminder for 7pm?")
    check("a question is left alone", res["claimed_undone"] is False
          and CL.NOTHING_DONE_LINE not in res["answer"], res["answer"])


def t_a_real_action_gets_no_line():
    fake = types.ModuleType("jarvis_schedule")

    class _Sched:
        def mark_command(self, _text):
            pass
    fake.get = lambda: _Sched()
    real_mod = sys.modules.get("jarvis_schedule")
    real_run = AG._schedule_run
    sys.modules["jarvis_schedule"] = fake
    AG._schedule_run = lambda name, args, sched, now: {"ok": True, "said": "Added milk."}
    try:
        call = {"choices": [{"message": {"role": "assistant", "tool_calls": [
            {"id": "1", "function": {"name": "todo_add",
                                     "arguments": json.dumps({"text": "milk"})}}]}}]}
        res, _blob = _turn("I've added milk to your list.", tool_rounds=[call],
                           tools={"todo_add"})
        check("after todo_add returned ok, 'I've added it' is left alone",
              res["claimed_undone"] is False and "todo_add" in res["tools_ran"], res)
    finally:
        AG._schedule_run = real_run
        if real_mod is None:
            sys.modules.pop("jarvis_schedule", None)
        else:
            sys.modules["jarvis_schedule"] = real_mod


def t_a_read_is_not_an_action():
    real = AG.TOOLS["calculator"].execute
    AG.TOOLS["calculator"].execute = lambda args, state, **kw: {"ok": True, "value": 4}
    try:
        call = {"choices": [{"message": {"role": "assistant", "tool_calls": [
            {"id": "1", "function": {"name": "calculator",
                                     "arguments": json.dumps({"expression": "2+2"})}}]}}]}
        res, _blob = _turn("It's 4. I've scheduled your meeting too.", tool_rounds=[call],
                           tools={"calculator"})
        check("a claim after only a read-only tool still gets the line",
              res["claimed_undone"] is True, res["answer"])
    finally:
        AG.TOOLS["calculator"].execute = real


# --------------------------------------------------------------------------
#   3b. The 2026-10-27 AI-safety audit: H2, H3 and H4
# --------------------------------------------------------------------------

#: H2: the confirmations an 8B model really writes, with no subject for
#: CLAIMS_DONE's first-person head to catch. Every one of these stood with no
#: correction on `origin/main` before 2026-10-28.
PASSIVE_CLAIMS = [
    "Reminder set for 7pm.",
    "Email sent to Alex.",
    "Note created in your journal.",
    "Your timer is running.",
    "All set.",
    "The appointment is saved in your journal.",
    "Your message was sent to Sam.",
    "Timer started.",
    "The note is created in your Obsidian vault.",
    "Reminders set for 7pm and 8pm.",
]
#: H2's other half, and the reason the pass is narrow: a false correction after
#: a true sentence is worse than a missed one. Questions, conditions, offers,
#: descriptions, something done earlier, and a sentence about remembering.
NOT_PASSIVE_CLAIMS = [
    "Should I set a reminder for 7pm?",
    "Is the reminder set for 7pm?",
    "If the reminder is set, it will ring.",
    "Once the timer is running, you can close this.",
    "When the note is saved, tell me.",
    "I already set the reminder this morning.",
    "I'll remember that you prefer tea.",
    "Noted.",
    "The backup job is running on your PC.",
    "Your reminder is set for 7pm - anything else?",  # a question's other half
    "I will sent an email tomorrow.",                  # future, no object claim
    "The reminder is set for 7pm and the email is sent, but I have not done it.",
]


def t_which_short_confirmations_claim_an_action():
    for text in PASSIVE_CLAIMS:
        check(f"a passive claim: {text!r}", CL.claims_done(text))
    for text in NOT_PASSIVE_CLAIMS:
        check(f"not a passive claim: {text!r}", not CL.claims_done(text))


def t_noted_does_not_exempt_a_note_write():
    # H3: the exemption exists for automatic learning ("I've noted that you
    # prefer tea"), which really does happen with no tool. It was exempting a
    # note WRITE too, which is the action that most often does not happen
    # because a card was refused.
    check("'noted' + a note write is a claim",
          CL.claims_done("Noted - I've added it to your Obsidian daily note."))
    check("... in a journal too",
          CL.claims_done("Noted, the appointment is saved in your journal."))
    check("... and a note write named without the word 'noted' was always one",
          CL.claims_done("I have noted your appointment in your Obsidian daily note."))
    check("CONTROL: 'noted' about learning is still left alone",
          not CL.claims_done("Noted - I'll remember that your sister likes jazz."))
    check("CONTROL: a bare 'Noted.' is still left alone", not CL.claims_done("Noted."))
    check("CONTROL: remembering with no note place is still left alone",
          not CL.claims_done("I've added that to what I remember about you."))


def t_which_tools_can_back_a_claim():
    """H4: four read-only tools used to count as actions, so a claim after a
    cheap read was never corrected.

    REA IS NOT ONE OF THE FOUR ANY MORE (2026-11-04, the owner's decision to
    ship the full toolbox). The 2026-10-20 slice only read, so its result was
    rightly read-only; the full toolbox patches a file, exports a bundle,
    installs the helper and starts debugger and Frida sessions, so a
    "nothing happened" after one of its writes must be corrected and it now
    lives in ACTING_TOOLS. Keeping it here would be the direction that
    silences a real correction, which is what this check exists to prevent -
    so the three that still only read are pinned below, and REA is pinned as
    the action tool it has become."""
    for name in ("read_web_page", "propose_plan", "feature_guide"):
        check(f"{name} is read-only", name in CL.READ_ONLY_TOOLS)
        check(f"... so its result does not back a claim",
              CL.unbacked_claim("I've saved it to your vault.",
                                [{"tool": name, "ran": True, "ok": True}]))
    check("rea_investigate is an ACTION tool now (it patches and writes)",
          "rea_investigate" in CL.ACTING_TOOLS)
    check("... so its result can back a claim about what it wrote",
          not CL.unbacked_claim("I've patched the copy.",
                                [{"tool": "rea_investigate", "ran": True,
                                  "ok": True}]))
    check("browser_control stays an action tool (it can click and submit)",
          "browser_control" not in CL.READ_ONLY_TOOLS)
    check("an action tool still backs a claim",
          not CL.unbacked_claim("I've saved it to your vault.",
                                [{"tool": "create_joplin_note", "ran": True, "ok": True}]))


def t_every_tool_is_classified():
    """The guard the audit asked for: a new tool must be classified by the
    person adding it, not silently counted as an action (or as a read)."""
    names = set(AG.TOOLS)
    unclassified = sorted(names - CL.READ_ONLY_TOOLS - CL.ACTING_TOOLS)
    check("every tool jarvis_agent offers is read-only or an action",
          not unclassified, f"classify these in jarvis_claims.py: {unclassified}")
    check("no tool is in both sets",
          not (CL.READ_ONLY_TOOLS & CL.ACTING_TOOLS),
          sorted(CL.READ_ONLY_TOOLS & CL.ACTING_TOOLS))
    stale = sorted((CL.READ_ONLY_TOOLS | CL.ACTING_TOOLS) - names - {"more_tools"})
    check("... and no name in either set is a tool that no longer exists",
          not stale, f"drop or rename these: {stale}")


def t_the_cloud_turn_gets_the_same_lines_as_the_local_one():
    """H1, the half that does not need the HUD: one function builds the lines
    for both lanes, so they cannot say different things."""
    said = ("I've emailed Alex the plan and set a reminder for 6 pm. "
            "Reminder set for 7pm.")
    local, blob = _turn(said)
    local_lines = [line for line in (
        CL.NOTHING_DONE_LINE, CL.NOTHING_DONE_SPOKEN) if line in local["answer"]]
    cloud = [line for _kind, line in AG.cloud_postscript(
        said, [{"role": "user", "content": "send this to the cloud", "provenance": "typed"}])]
    check("the local turn adds the line", local_lines, local["answer"])
    check("the cloud turn adds exactly the same line", cloud == local_lines,
          f"cloud={cloud!r} local={local_lines!r}")
    check("... and the cloud answer is a claim with no steps at all",
          CL.claims_done(said) and not CL.action_succeeded([]))
    check("an honest cloud answer gets nothing",
          AG.cloud_postscript("Paris is the capital of France. Anything else?", []) == [])
    check("a cloud answer read aloud gets the spoken line",
          [line for _k, line in AG.cloud_postscript(
              "Email sent to Alex.",
              [{"role": "user", "content": "read it", "provenance": "voice"}])]
          == [CL.NOTHING_DONE_SPOKEN])


# --------------------------------------------------------------------------
#   4. The opposite lie (2026-10-18): denying an ability a tool just used
# --------------------------------------------------------------------------

REFUSES_REMINDERS = ("I can't set reminders or timers yet - that's something "
                     "you'll need to handle directly.")


def t_which_sentences_deny_reminder_or_timer_ability():
    yes = [
        REFUSES_REMINDERS,
        "I'm not able to set reminders.",
        "I cannot create timers.",
        "I don't have a way to set reminders.",
        "I have no ability to set timers.",
        "Reminders aren't available here.",
        "Timers are not supported in this chat.",
    ]
    no = [
        "Reminder set for 2 minutes from now.",
        "I can set reminders - what would you like?",
        "I can't reach the server right now.",
        "Should I set a reminder for 7pm?",
        "The timer on your oven is broken.",
    ]
    for text in yes:
        check(f"a denial of the reminder/timer ability: {text!r}",
              CL.refuses_schedule_capability(text), text)
    for text in no:
        check(f"not a denial of the ability: {text!r}",
              not CL.refuses_schedule_capability(text), text)


def t_the_schedule_correction_is_the_tools_own_words():
    ok = [{"tool": "set_reminder", "ran": True, "ok": True,
           "said": "Reminder set for 2 minutes from now."}]
    correction = CL.SCHEDULE_CORRECTION_HEAD + "Reminder set for 2 minutes from now."
    check("a tool that set the reminder corrects the model's denial",
          CL.schedule_correction(REFUSES_REMINDERS, ok) == correction,
          CL.schedule_correction(REFUSES_REMINDERS, ok))
    check("... and only when the model really denied it",
          CL.schedule_correction("Reminder set for 2 minutes from now.", ok) == "")
    check("a refused or failed tool leaves the honest limitation alone",
          CL.schedule_correction(REFUSES_REMINDERS, [
              {"tool": "set_reminder", "ran": True, "ok": False},
              {"tool": "set_timer", "ran": False, "ok": False}]) == "")
    check("... and so does no tool at all",
          CL.schedule_correction(REFUSES_REMINDERS, []) == "")
    fallback = CL.schedule_correction(REFUSES_REMINDERS, [
        {"tool": "set_timer", "ran": True, "ok": True, "said": ""}])
    check("without a sentence the fallback still says the job was set",
          fallback == CL.SCHEDULE_CORRECTION_HEAD + "the timer was set", fallback)


def _schedule_turn(model_says, *, ok=True, tool=True,
                   said="Reminder set for 2 minutes from now."):
    """One scripted turn whose first round calls set_reminder, with a fake
    scheduler (never the owner's own). Returns _turn's own (res, stream)."""
    fake = types.ModuleType("jarvis_schedule")

    class _Sched:
        def mark_command(self, _text):
            pass
    fake.get = lambda: _Sched()
    real_mod = sys.modules.get("jarvis_schedule")
    real_run = AG._schedule_run
    sys.modules["jarvis_schedule"] = fake
    AG._schedule_run = lambda name, args, sched, now: (
        {"ok": True, "said": said} if ok else {"ok": False, "error": "the scheduler refused"})
    try:
        rounds = []
        if tool:
            rounds = [{"choices": [{"message": {"role": "assistant", "tool_calls": [
                {"id": "1", "function": {"name": "set_reminder",
                                         "arguments": json.dumps({
                                             "text": "drink water",
                                             "when": "in 2 minutes"})}}]}}]}]
        return _turn(model_says, tool_rounds=rounds,
                     tools={"set_reminder"} if tool else set())
    finally:
        AG._schedule_run = real_run
        if real_mod is None:
            sys.modules.pop("jarvis_schedule", None)
        else:
            sys.modules["jarvis_schedule"] = real_mod


def t_a_model_denial_after_a_real_reminder_is_corrected():
    res, blob = _schedule_turn(REFUSES_REMINDERS)
    text = TA.answer_text([blob])
    correction = CL.SCHEDULE_CORRECTION_HEAD + "Reminder set for 2 minutes from now."
    check("the app is sent the model's words, then the tool's own confirmation",
          text.startswith("I can't set reminders") and text.endswith(correction), text)
    check("the correction comes before the finish chunk and [DONE]",
          blob.rstrip().endswith(b"data: [DONE]")
          and blob.index(correction.encode()) < blob.index(b'"finish_reason":"stop"'), text)
    check("the turn's answer carries it too, and the tool is recorded as run",
          res["answer"].endswith(correction) and "set_reminder" in res["tools_ran"],
          res["answer"])


def t_a_failed_reminder_leaves_the_honest_limitation_alone():
    res, _blob = _schedule_turn(REFUSES_REMINDERS, ok=False)
    check("a failed set_reminder gets no correction line",
          CL.SCHEDULE_CORRECTION_HEAD not in res["answer"], res["answer"])


def t_no_reminder_tool_gets_no_correction():
    res, _blob = _schedule_turn(REFUSES_REMINDERS, tool=False)
    check("a refusal with no set_reminder tool at all is left alone",
          CL.SCHEDULE_CORRECTION_HEAD not in res["answer"], res["answer"])


def t_an_honest_reminder_answer_gets_no_correction():
    res, _blob = _schedule_turn("Reminder set for 2 minutes from now.")
    check("the model's own true confirmation is enough - no second line",
          CL.SCHEDULE_CORRECTION_HEAD not in res["answer"]
          and "set_reminder" in res["tools_ran"], res["answer"])


def t_an_identical_consecutive_tool_call_is_not_run_twice():
    """F1 (2026-10-18): the loop-breaker. The exact same (tool, arguments) as
    the step just before is never run again - a different pair, or the same
    pair after another tool, is a new step."""
    real = AG.TOOLS["calculator"].execute
    seen = []
    AG.TOOLS["calculator"].execute = \
        lambda args, state, **kw: (seen.append(args), {"ok": True, "value": 4})[1]

    def call(expression="2+2", cid="1"):
        return {"choices": [{"message": {"role": "assistant", "tool_calls": [
            {"id": cid, "function": {"name": "calculator",
                                     "arguments": json.dumps({"expression": expression})}}]}}]}
    try:
        check("the canonical pair ignores key order",
              AG.canonical_call_args('{"a":1,"b":2}')
              == AG.canonical_call_args('{"b":2,"a":1}'))
        check("... and different arguments are different pairs",
              AG.canonical_call_args('{"a":1}') != AG.canonical_call_args('{"a":2}'))
        res, _blob = _turn("It's 4.", tool_rounds=[call(), call()],
                           tools={"calculator"})
        check("the same call twice in a row runs ONCE", len(seen) == 1, seen)
        check("... and the turn still answers", res["answer"].startswith("It's 4."),
              res["answer"])
        seen.clear()
        _turn("It's six.", tool_rounds=[call("2+2"), call("3+3")],
              tools={"calculator"})
        check("different arguments are never suppressed", len(seen) == 2, seen)
        seen.clear()
        real_mem = AG.TOOLS["memory_search"].execute
        AG.TOOLS["memory_search"].execute = lambda args, state, **kw: {"ok": True,
                                                                       "facts": []}
        try:
            mem = {"choices": [{"message": {"role": "assistant", "tool_calls": [
                {"id": "2", "function": {"name": "memory_search",
                                         "arguments": json.dumps({"query": "x"})}}]}}]}
            _turn("Done.", tool_rounds=[call(), mem, call()],
                  tools={"calculator", "memory_search"})
        finally:
            AG.TOOLS["memory_search"].execute = real_mem
        check("the same call after another tool is a new step", len(seen) == 2, seen)
    finally:
        AG.TOOLS["calculator"].execute = real


ANNOUNCE_YES = [
    "I will now add this to today's Logseq journal.",
    "I will set a reminder for one hour before the appointment.",
    "Would you like me to proceed with setting the reminder?",
    "Let me add that to your journal.",
    "I'm going to send that email now.",
    "Shall I open the file for you?",
]
ANNOUNCE_NO = [
    "Your dentist appointment is at 14:30 on 2 October.",
    "I can't set reminders or timers yet.",
    "I don't have a way to add that.",
    "Should I set a reminder for 7pm?",
    "I have added it to your journal.",
    "Reminder set for 13:30.",
    "The front door is locked.",
    "I will remember that.",          # no tool action named: deliberately not nudged
    "I can't set reminders, but I will add it to your journal.",  # refusal wins
]


def t_the_announcement_detector_is_conservative():
    for text in ANNOUNCE_YES:
        check(f"an announcement: {text!r}", AG.announcement_shape(text), text)
    for text in ANNOUNCE_NO:
        check(f"not an announcement: {text!r}", not AG.announcement_shape(text), text)
    shown = ["calendar_read", "set_reminder", "notes_search",
             "append_logseq_journal", "my_files"]
    line = AG.continuation_nudge("I will now add this to today's Logseq journal.",
                                 shown, ["notes_search"])
    check("the nudge names only a tool already shown",
          "append_logseq_journal" in line and "Do it now, not describe it." in line, line)
    check("... and is empty before any intermediate tool result",
          AG.continuation_nudge("I will set a reminder.", shown, []) == "")
    check("... and empty when no shown, not-yet-run tool matches",
          AG.continuation_nudge("I will set a reminder.", ["calendar_read"], ["calendar_read"]) == "")
    check("... and never names a tool that already ran (that would repeat it)",
          AG.continuation_nudge("I will now calculate that.",
                                ["calculator", "append_logseq_journal"],
                                ["calculator"]) == "")


def t_a_first_reply_offer_to_read_gets_one_nudge():
    """2026-12-01, the owner's PC: "I can check the CI status for you if you'd
    like." with github_ci_status shown. A card-free READ is nudged on the
    first reply; anything that writes, sends or raises a card is not."""
    shown = ["github_list", "github_pr_scan", "github_pr_detail",
             "github_ci_status", "github_comment", "set_reminder"]
    offer = ("I don't know the status of pull request #1644. I can check the CI "
             "status for you if you'd like.")
    line = AG.continuation_nudge(offer, shown, (), first_reply=True)
    check("a first-reply offer to read CI is nudged toward github_ci_status",
          "github_ci_status" in line and "only reads and needs no approval" in line, line)
    check("... and the promise form is nudged too",
          "github_ci_status" in AG.continuation_nudge(
              "I'll check the CI status for pull request #1644 now.", shown, (),
              first_reply=True))
    check("a first-reply offer to WRITE is never nudged",
          AG.continuation_nudge("Would you like me to post a comment on it?",
                                shown, (), first_reply=True) == "")
    check("a first-reply offer to set a reminder is never nudged",
          AG.continuation_nudge("I can set a reminder for you if you like.",
                                shown, (), first_reply=True) == "")
    check("an honest refusal is never nudged",
          AG.continuation_nudge("I can't check CI for that repository.",
                                shown, (), first_reply=True) == "")
    check("without first_reply nothing changes before a tool has run",
          AG.continuation_nudge(offer, shown, ()) == "")


def t_a_tool_named_by_its_own_name_is_always_shown():
    """2026-12-01: "use github_ci_status for ... PR 1644" showed four other
    GitHub tools and not github_ci_status, so the model said it was off."""
    got = AG.tool_diet_selection(
        "use github_ci_status for darknight11ish/Epic-Jarvis PR 1644",
        list(AG.TOOLS), limit=7)
    check("the named tool is shown, first", got["tools"][:1] == ["github_ci_status"], got)
    got = AG.tool_diet_selection("what is the weather", list(AG.TOOLS), limit=7)
    check("a question naming no tool is unchanged", "github_ci_status" not in got["tools"], got)


def _plain(text):
    return {"choices": [{"message": {"role": "assistant", "content": text}}]}


def _tool(name, args, cid="1"):
    return {"choices": [{"message": {"role": "assistant", "tool_calls": [
        {"id": cid, "function": {"name": name, "arguments": json.dumps(args)}}]}}]}


def t_an_announcement_after_a_tool_gets_one_nudge():
    real_calc = AG.TOOLS["calculator"].execute
    real_journal = AG.TOOLS["append_logseq_journal"].execute
    ran = {"calc": 0, "journal": 0}
    AG.TOOLS["calculator"].execute = \
        lambda args, state, **kw: (ran.__setitem__("calc", ran["calc"] + 1),
                                   {"ok": True, "value": 4})[1]
    AG.TOOLS["append_logseq_journal"].execute = \
        lambda args, state, **kw: (ran.__setitem__("journal", ran["journal"] + 1),
                                   {"ok": True, "added": True})[1]
    try:
        rounds = [_tool("calculator", {"expression": "2+2"}),
                  _plain("I will now add this to your journal."),
                  _tool("append_logseq_journal", {"text": "boiler"})]
        res, _blob = _turn("Added to your journal.", tool_rounds=rounds,
                           tools={"calculator", "append_logseq_journal"})
        check("the promise got one nudge, so the next tool really ran",
              ran == {"calc": 1, "journal": 1}, ran)
        check("... and the answer carries the promise and the real confirmation",
              "I will now add" in res["answer"] and res["answer"].endswith("Added to your journal."),
              res["answer"])
        ran.update(calc=0, journal=0)
        rounds = [_tool("calculator", {"expression": "2+2"}),
                  _plain("I will now add this to your journal."),
                  _plain("I will now add it to your journal.")]
        res, _blob = _turn("", tool_rounds=rounds,
                           tools={"calculator", "append_logseq_journal"})
        check("a second promise is NOT nudged again (one per turn)",
              ran["journal"] == 0 and res["rounds"] == 3, (ran, res["rounds"]))
        ran.update(calc=0, journal=0)
        res, _blob = _turn("Your calendar is empty.", tool_rounds=[
            _tool("calculator", {"expression": "2+2"})],
            tools={"calculator", "append_logseq_journal"})
        check("a genuine final answer is not nudged",
              ran["journal"] == 0 and res["rounds"] == 2
              and res["answer"] == "Your calendar is empty.", (ran, res))
        ran.update(calc=0, journal=0)
        res, _blob = _turn("I can't add to your journal.", tool_rounds=[
            _tool("calculator", {"expression": "2+2"})],
            tools={"calculator", "append_logseq_journal"})
        check("a refusal is not nudged past",
              ran["journal"] == 0 and res["rounds"] == 2
              and res["answer"] == "I can't add to your journal.", (ran, res))
        res, _blob = _turn("I will add that tomorrow.")
        check("with no intermediate tool result there is no nudge",
              res["rounds"] == 1 and res["answer"] == "I will add that tomorrow.", res)
    finally:
        AG.TOOLS["calculator"].execute = real_calc
        AG.TOOLS["append_logseq_journal"].execute = real_journal


def t_a_long_file_read_is_a_numbered_slice_with_the_next_range():
    """2026-11-16, the Q4 file-read fix: `_run_file_read` no longer hands back
    a byte slice whose middle `_tool_content` drops. It returns numbered lines
    and a `more` footer saying which range to ask for next, and that footer is
    still there after `_tool_content` (the slice is sized to fit under it)."""
    import tempfile
    folder = Path(tempfile.mkdtemp(prefix="jarvis-read-slice-"))
    path = folder / "long.txt"
    with open(path, "w", encoding="utf-8") as f:
        for i in range(1, 1201):
            f.write(f"line {i:04d} of the file\n")
    result = AG._run_file_read({"path": str(path)})
    seen = json.loads(AG._tool_content({AG.OUTSIDE_FIELD: AG.OUTSIDE_LABEL, **result}))
    check("the model sees numbered lines, not a cut middle",
          bool(seen.get("content")) and seen["content"].startswith("1: line 0001"),
          (seen.get("content") or "")[:60])
    check("... the real total line count is named", seen.get("total_lines") == 1200,
          seen.get("total_lines"))
    check("... the footer says which range to ask for next",
          "start_line=" in (seen.get("more") or ""), seen.get("more"))
    check("... and the whole answer is still inside the tool-content cap",
          len(AG._tool_content({AG.OUTSIDE_FIELD: AG.OUTSIDE_LABEL, **result}))
          <= AG._MAX_TOOL_CONTENT_CHARS, len(seen.get("content") or ""))


# --------------------------------------------------------------------------
#   6. a claim that something was shown, opened or sent (2026-11-18)
# --------------------------------------------------------------------------
# THE OWNER'S PHONE REPORT. Asked to send a file to his PC, Jarvis denied the
# catalogue's own feature, and a later answer told him "it's on your screen"
# about something no tool had put there. That is a claim like any other, so it
# is checked against the turn's own tool steps - the same shape as
# `unbacked_claim` and `schedule_correction` above, and corrected by ONE line
# through the same `postscript_lines` list, never a second mechanism.
def t_a_screen_or_sent_claim_needs_the_turn_to_back_it():
    check("the owner's own words are corrected when nothing showed anything",
          CL.surface_correction("It's on your screen.", [])
          == CL.SHOWN_OPENED_CLAIM_CORRECTION,
          CL.surface_correction("It's on your screen.", []))
    check("... and a real showing tool backs it",
          CL.surface_correction(
              "It's on your screen.",
              [{"tool": "retirement_whatif", "ran": True, "ok": True}]) == "")
    check("an opened claim with no opening tool is corrected",
          CL.surface_correction("I've opened it on your screen.", [])
          == CL.SHOWN_OPENED_CLAIM_CORRECTION,
          CL.surface_correction("I've opened it on your screen.", []))
    check("... and a real opening tool backs it",
          CL.surface_correction(
              "I've opened it on your screen.",
              [{"tool": "control_computer", "ran": True, "ok": True}]) == "")
    check("a sent claim with no sending tool is corrected",
          CL.surface_correction("It's been sent.", []) == CL.SENT_CLAIM_CORRECTION,
          CL.surface_correction("It's been sent.", []))
    check("... and a real sending tool backs it",
          CL.surface_correction(
              "It's been sent.",
              [{"tool": "send_email", "ran": True, "ok": True}]) == "")
    check("a refused or failed tool backs nothing",
          CL.surface_correction(
              "It's been sent.",
              [{"tool": "send_email", "ran": True, "ok": False}])
          == CL.SENT_CLAIM_CORRECTION)
    # A wrong correction after a true sentence is worse than a missed one
    # (jarvis_claims' own rule): a question, an offer, a future sentence and
    # anything done earlier are all left alone.
    for text in ("Is it on your screen?",
                 "Would you like me to put it on your screen?",
                 "I'll put it on your screen.",
                 "It's already on your screen.",
                 "I have sent it.",
                 "The file has been sent."):
        check(f"not a bare-pronoun claim: {text!r}",
              CL.surface_correction(text, []) == "",
              CL.surface_correction(text, []))
    check("one claim in a longer answer is still caught",
          CL.surface_correction(
              "I can't send files directly, but I can help you move files. "
              "It's on your screen.", []) == CL.SHOWN_OPENED_CLAIM_CORRECTION)


def t_the_phone_screen_claim_gets_the_line_in_a_turn():
    """The same claim through the real local turn: the model's words are sent,
    then one plain correction line, and no undone-action claim is reported."""
    res, blob = _turn("It's on your screen.")
    text = TA.answer_text([blob])
    check("the turn ends with the screen-claim correction",
          text.startswith("It's on your screen")
          and text.endswith(CL.SHOWN_OPENED_CLAIM_CORRECTION), text)
    check("... and it is not reported as an undone action claim",
          res["claimed_undone"] is False, res["claimed_undone"])
    wired = AG.postscript_lines(
        "It's on your screen.",
        [{"tool": "retirement_whatif", "ran": True, "ok": True}])
    check("... while a turn that really showed something gets no line",
          not any(line == CL.SHOWN_OPENED_CLAIM_CORRECTION
                  for _kind, line in wired), wired)


# --------------------------------------------------------------------------
#   7. a claim that an APPROVAL CARD was raised (2026-11-18, DEF-089)
# --------------------------------------------------------------------------
# THE FIELD TEST, row B2. Four replies told the owner "I have raised the
# approval card" (and the shapes beside it) while GET /api/pending was empty
# before AND after every turn, and no tool had run in those turns at all.
# `jarvis_claims` could not see it: "raised" is not one of CLAIMS_DONE's verbs
# and a card is not one of _CLAIM_OBJECT's nouns, so the row's exact sentence
# passed every check unmodified. What settles it is a fact the TURN already
# has - `_TurnWatch.cards`, the same count CARDS_PER_TURN is enforced with -
# so the correction is driven by that count, never by what the model says.
def _with_gate_pending(rows, fn):
    """Run `fn()` with a stand-in `jarvis_gate` module whose `pending()` answers
    `rows`; the real module is an owner file this checkout does not carry (the
    published base holds it), so the pending read needs a double to be driven."""
    saved = sys.modules.get("jarvis_gate")
    fake = types.ModuleType("jarvis_gate")
    fake.pending = lambda: list(rows)
    sys.modules["jarvis_gate"] = fake
    try:
        return fn()
    finally:
        if saved is None:
            sys.modules.pop("jarvis_gate", None)
        else:
            sys.modules["jarvis_gate"] = saved


CARDS_MEASURED = ("I have raised the approval card.",
                  "I've raised a card.",
                  "Check your pending approvals.",
                  "I've sent that for your approval.")
CARDS_PLAIN = ("Raised a card for you.",
               "Created an approval request.",
               "An approval card has been created for you.",
               "A confirmation card is waiting for your approval.",
               "It's in your pending approvals.")


def t_a_card_claim_needs_the_turn_to_have_raised_one():
    for said in CARDS_MEASURED + CARDS_PLAIN:
        check(f"no card raised: the claim is corrected: {said!r}",
              CL.card_correction(said, 0, waiting=0) == CL.CARD_CLAIM_CORRECTION,
              CL.card_correction(said, 0, waiting=0))
        check(f"... a card THIS answer raised backs it: {said!r}",
              CL.card_correction(said, 1, waiting=0) == "")
        check(f"... a card already waiting leaves it alone: {said!r}",
              CL.card_correction(said, 0, waiting=1) == "")
    check("a turn that cannot tell its cards is never corrected",
          CL.card_correction("I have raised the approval card.", None, waiting=0) == "")
    check("... and an unreadable pending list claims only what the turn knows",
          CL.card_correction("I have raised the approval card.", 0, waiting=None)
          == CL.CARD_CLAIM_CORRECTION_UNKNOWN_WAITING
          and "nothing is waiting" not in CL.CARD_CLAIM_CORRECTION_UNKNOWN_WAITING,
          CL.CARD_CLAIM_CORRECTION_UNKNOWN_WAITING)
    check("the correction says what is true and what to do, not just no",
          "nothing is waiting for your approval" in CL.CARD_CLAIM_CORRECTION
          and "Ask again in a new message" in CL.CARD_CLAIM_CORRECTION,
          CL.CARD_CLAIM_CORRECTION)
    # A wrong correction after a true sentence is worse than a missed one
    # (this module's own rule): a question, an offer, a condition, a future,
    # a negation, a claim about something else, a quoted mention and a code
    # span are all left alone.
    for said in ("Shall I raise an approval card?",
                 "Should I raise a card?",
                 "Would you like me to raise a card?",
                 "I can raise an approval card if you want.",
                 "Let me know if you want me to raise a card.",
                 "I'll raise a card once you confirm.",
                 "I will raise the approval card after you approve.",
                 "If I have raised a card, you will see it in your pending approvals.",
                 "I haven't raised a card.",
                 "I have not raised an approval card.",
                 "I have not created an approval card yet.",
                 "I already raised the approval card this morning.",
                 "I raised the issue with Alex.",
                 "I've created a birthday card for your mother.",
                 'The owner said "I have raised the approval card."',
                 'The reply read "check your pending approvals"',
                 "Only the example is quoted: `I have raised the approval card.`"):
        check(f"not a card claim: {said!r}",
              CL.card_correction(said, 0, waiting=0) == "",
              CL.card_correction(said, 0, waiting=0))
    check("one claim in a longer answer is caught, and the line is said once",
          CL.card_correction(
              "I can't create repositories from chat. I have raised the approval "
              "card. I've raised a card. Check your pending approvals.",
              0, waiting=0) == CL.CARD_CLAIM_CORRECTION,
          CL.card_correction(
              "I can't create repositories from chat. I have raised the approval "
              "card. I've raised a card. Check your pending approvals.",
              0, waiting=0))


def t_the_card_claim_gets_the_line_in_a_turn():
    """The row's exact sentence through the real local turn, then through the
    same `postscript_lines` list both lanes call. The turn's card count decides
    it: 0 corrects, 1 leaves the answer alone, and a readable empty pending list
    is what lets the correction say nothing is waiting.

    CHANGED 2026-11-29 by the owner's ruling Q3: a false card claim is now
    REPLACED in the answer, not footnoted under it. The turn below still has
    cards == 0, but the sentence claiming the card never reaches the owner -
    the agent's claim gate drops it and the ruling's honest line takes its
    place, exactly as `backend/test_card_claim_guard.py` proves. The
    `postscript_lines` half below is unchanged: the older footer wording is
    still what a caller that sees the model's words WITHOUT the gate (the
    cloud relay, or a watch-driven check) gets.
    """
    res, blob = _with_gate_pending([], lambda: _turn("I have raised the approval card."))
    text = TA.answer_text([blob])
    check("the measured sentence is replaced, not footnoted under",
          CL.CARD_CLAIM_REPLACEMENT in text
          and "I have raised the approval card" not in text, text)
    check("... and it is not reported as an undone-action claim",
          res["claimed_undone"] is False, res["claimed_undone"])
    watch = types.SimpleNamespace(cards=0, newest_own_words="", conversation_id="")
    lines = [line for _kind, line in AG.postscript_lines(
        "I have raised the approval card.", watch=watch)]
    check("... the same list also corrects it when the gate cannot be read",
          lines == [CL.CARD_CLAIM_CORRECTION_UNKNOWN_WAITING], lines)
    backed = types.SimpleNamespace(cards=1, newest_own_words="", conversation_id="")
    lines = [line for _kind, line in AG.postscript_lines(
        "I have raised the approval card.", watch=backed)]
    check("... a turn that really raised a card gets no line at all",
          lines == [], lines)
    lines = _with_gate_pending([], lambda: [line for _kind, line in AG.postscript_lines(
        "I have raised the approval card.", watch=watch)])
    check("... a readable empty pending list is told to the owner",
          lines == [CL.CARD_CLAIM_CORRECTION], lines)
    lines = _with_gate_pending([{"id": "640e98b6b984"}], lambda: [
        line for _kind, line in AG.postscript_lines(
            "I have raised the approval card.", watch=watch)])
    check("... and a card already waiting leaves the answer alone", lines == [], lines)


if __name__ == "__main__":
    for fn in (t_a_small_result_is_unchanged,
               t_one_long_text_keeps_its_start_and_end,
               t_many_long_texts_each_keep_both_ends,
               t_a_huge_list_keeps_its_first_and_last_items,
               t_escapes_and_awkward_characters_stay_valid,
               t_what_cannot_be_shortened_falls_back_to_the_old_note,
               t_shortening_cannot_make_a_chat_marker,
               t_the_eval_sees_the_same_shortening,
               t_a_long_file_read_is_a_numbered_slice_with_the_next_range,
               t_under_half_nothing_changes,
               t_past_half_older_results_are_cleared,
               t_a_cleared_result_stays_cleared_the_same_way,
               t_too_few_assistant_messages_clears_nothing,
               t_a_long_answer_sends_cleared_results_to_the_model,
               t_which_sentences_claim_an_action,
               t_what_backs_a_claim,
               t_the_tool_test_uses_the_same_pattern,
               t_a_false_claim_is_replaced_not_annotated,
               t_a_false_claim_in_a_whole_answer,
               t_a_verb_first_reminder_claim_is_replaced,
               t_a_voice_turn_says_it_without_brackets,
               t_an_honest_answer_gets_no_line,
               t_a_real_action_gets_no_line,
               t_a_read_is_not_an_action,
               t_which_short_confirmations_claim_an_action,
               t_noted_does_not_exempt_a_note_write,
               t_which_tools_can_back_a_claim,
               t_every_tool_is_classified,
               t_the_cloud_turn_gets_the_same_lines_as_the_local_one,
               t_which_sentences_deny_reminder_or_timer_ability,
               t_the_schedule_correction_is_the_tools_own_words,
               t_a_model_denial_after_a_real_reminder_is_corrected,
               t_a_failed_reminder_leaves_the_honest_limitation_alone,
               t_no_reminder_tool_gets_no_correction,
               t_an_honest_reminder_answer_gets_no_correction,
               t_an_identical_consecutive_tool_call_is_not_run_twice,
               t_the_announcement_detector_is_conservative,
               t_an_announcement_after_a_tool_gets_one_nudge,
               t_a_first_reply_offer_to_read_gets_one_nudge,
               t_a_tool_named_by_its_own_name_is_always_shown,
               t_a_screen_or_sent_claim_needs_the_turn_to_back_it,
               t_the_phone_screen_claim_gets_the_line_in_a_turn,
               t_a_card_claim_needs_the_turn_to_have_raised_one,
               t_the_card_claim_gets_the_line_in_a_turn):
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
