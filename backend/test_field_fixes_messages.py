"""test_field_fixes_messages.py - the field test of 2026-12-21, chat messages.

    py -3 -B backend/test_field_fixes_messages.py

Each check is a sentence the owner (or the tester) really sent that was
answered wrongly: several tasks in one message answered with help text,
"apples and bananas" saved as one item, a list called "whole", help text for
a question about the owner's own money, and two questions the AI model got
wrong (a holiday's weekday).
"""
from __future__ import annotations

import os
import re
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_schedule.py", "jarvis_quick.py", "jarvis_agent.py")
if str(HERE / "rebuilt") not in sys.path:
    sys.path.append(str(HERE / "rebuilt"))

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-field-fixes-"))
os.environ["OPENJARVIS_HOME"] = str(_TMP)
os.environ["JARVIS_HOME"] = str(_TMP)
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP)

import jarvis_agent as A  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_schedule as S  # noqa: E402

PASSED, FAILED = [], []
NOW = time.mktime((2026, 12, 22, 9, 0, 0, 0, 0, -1))


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


class Verdict:
    allowed, tier, outcome = True, "ask", "approved"


def world():
    path = Path(tempfile.mkdtemp(dir=_TMP)) / "w.db"
    return S.Scheduler(path, clock=lambda: NOW, gate=lambda *a: Verdict(),
                       tier_of=lambda a: "ask", spawn=lambda fn: fn(),
                       publish=lambda k, d: None)


def ask(text, sched, **kw):
    return Q.answer(text, sched=sched, now=NOW, **kw)


def on(sched, name):
    return [i["text"] for i in sched.todos() if (i.get("list") or None) == name]


def t_three_tasks_in_one_message():
    text = ("what is 15 percent of 80, what day is christmas, and add bread to "
            "my shopping list")
    s = world()
    r = ask(text, s)
    said = "" if r is None else r.reply
    check("three tasks: the sum is answered", "12" in said, said)
    check("... the weekday is right", "Friday" in said, said)
    check("... and the bread is on the list", on(s, "shopping") == ["bread"], on(s, "shopping"))


def t_help_text_never_stands_in_for_a_command():
    text = "open the calculator on my phone, then add bread to my shopping list"
    got = Q.match(text, NOW)
    check("a message holding a command is never just help text",
          got is None or got.name not in Q._ABILITY_ANSWERS, got and (got.name, got.f))


def t_two_items_and_read_the_whole_list():
    s = world()
    r = ask("add apples and bananas to the shopping list and then read me the whole list", s)
    said = "" if r is None else r.reply
    check("apples and bananas are two items", on(s, "shopping") == ["apples", "bananas"],
          on(s, "shopping"))
    check("'the whole list' reads the shopping list back",
          "apples" in said and "bananas" in said and "whole list is empty" not in said, said)
    got = Q.match("read me the whole list", NOW)
    check("alone, 'the whole list' is not a list called 'whole'",
          got is None or got.f.get("list") != "whole", got and got.f)
    s = world()
    ask("add mac and cheese to the shopping list", s)
    check("mac and cheese stays one item", on(s, "shopping") == ["mac and cheese"],
          on(s, "shopping"))
    s = world()
    ask("add call mum and dad to my todo list", s)
    check("a to-do with 'and' stays one item", on(s, None) == ["call mum and dad"], on(s, None))


def t_take_several_off():
    s = world()
    ask("add eggs, bread and test batteries to the shopping list", s)
    ask("add milk to the shopping list", s)
    r = ask("take eggs, bread and test batteries off my shopping list", s)
    check("several items come off at once", on(s, "shopping") == ["milk"],
          (on(s, "shopping"), r and r.reply))


def t_casual_list_question():
    got = Q.match("yo whats on that grocery list of mine", NOW)
    check("'yo whats on that grocery list of mine' reads the list",
          got is not None and got.name == "todo_list", got and (got.name, got.f))


def t_reminders_timers_and_the_list():
    s = world()
    ask("add call the plumber to my todo list", s)
    ask("add milk to the shopping list", s)
    r = ask("what reminders and timers do I have, and what is on my shopping list", s)
    said = "" if r is None else r.reply
    check("answered here, not by the AI model", r is not None)
    check("... the shopping list has milk and not the to-do",
          "milk" in said and "plumber" not in said, said)
    check("... and both reminders and timers are spoken to",
          "reminder" in said.lower() and "timer" in said.lower(), said)


def t_the_owners_own_money_is_not_help_text():
    got = Q.match("how much money is left in my garden budget after seeds and soil", NOW)
    check("a sum about my garden budget is not help about an ability",
          got is None or got.name not in Q._ABILITY_ANSWERS, got and (got.name, got.f))
    got = Q.match("how does the interruption budget work", NOW)
    check("... a question about the interruption budget still has its answer",
          got is not None, got)


def t_a_file_attached_belongs_to_the_model():
    body = {"messages": [{"role": "user", "content": "add bread to my shopping list",
                          "provenance": "typed", "attachment": {"name": "a.txt", "size": 3}}]}
    check("a message with a file is not answered as a quick command",
          Q.newest_own_words(body) is None)


def t_holiday_weekdays():
    for text, want in (("what day is christmas", "Friday"),
                       ("what day is christmas this year", "Friday"),
                       ("what day of the week is new year's day", "Friday"),
                       ("what day is halloween next year", "Sunday")):
        r = ask(text, world())
        check(f"{text!r} -> {want}", r is not None and want in r.reply, r and r.reply)


def t_the_model_is_told_the_date_when_it_needs_it():
    msgs = [{"role": "user", "content": "how many weeks until March 1st"}]
    out = A.with_date_note(msgs, now=NOW)
    said = " ".join(str(m.get("content")) for m in out if m.get("role") == "system")
    check("a date question carries today's date", "Tuesday 22 December 2026" in said, said)
    other = [{"role": "user", "content": "tell me a joke"}]
    check("... and another question is unchanged", A.with_date_note(other, now=NOW) == other)
    dressed = A.dress_messages(msgs, manner=None)
    check("... and the real turn gets it",
          any("Right now on this PC" in str(m.get("content")) for m in dressed))


def t_tool_explanations_are_short_and_plain():
    for text in ("how does the web search tool work and is it turned on",
                 "tell me about your calendar tool",
                 "how does the file sending tool work and is it turned on"):
        r = ask(text, world())
        said = "" if r is None else r.reply
        check(f"{text!r}: answered, short, no code names",
              0 < len(said) < 600 and "_" not in said and "[" not in said and "`" not in said,
              f"{len(said)}: {said}")


def t_a_switched_off_tool_says_so():
    real = Q._tools_on_now
    Q._tools_on_now = lambda: set()
    try:
        r = ask("how does the file sending tool work and is it turned on", world())
        said = "" if r is None else r.reply
        check("a tool question says it is off",
              "switched OFF" in said and not said.startswith("Yes"), said)
        row = next(i["row"] for i in Q._cap_index() if i["row"]["id"] == "file-from-pc")
        said = Q._capability_words(row, ask=False, verdict="")
        check("... and so does the feature answer", "switched OFF" in said
              and not said.startswith("Yes"), said)
    finally:
        Q._tools_on_now = real


def t_focus_progress_is_not_guessed():
    got = Q.match("how is my focus session going", NOW)
    check("'how is my focus session going' reads the real timer",
          got is not None and got.name == "focus_status", got and got.name)


def t_a_follow_up_is_told_the_file_is_gone():
    A.note_file_read("chat-1", "garden.txt")
    msgs = [{"role": "user", "content": "and when do I water the beans"}]
    said = str(A.with_file_gone_note(msgs, "chat-1"))
    check("the model is told the file is no longer there",
          "garden.txt" in said and "attach it again" in said, said)
    check("... and another chat is unchanged", A.with_file_gone_note(msgs, "chat-2") == msgs)


def t_current_facts_are_offered_web_search():
    for q in ("what time does costco close on Christmas eve",
              "find me a good deal on a 1tb ssd",
              "whats new with android this week"):
        r = A.tool_diet_selection(q, list(A.TOOLS))
        check(f"web search is offered for {q!r}",
              not r["fallback"] and "web_search" in r["tools"], r["tools"][:8])
    r = A.tool_diet_selection("what's new in my inbox", list(A.TOOLS))
    check("the owner's own inbox is not a web question", "web_search" not in r["tools"],
          r["tools"][:8])


def t_no_repeat_the_owner_did_not_ask_for():
    def run(words):
        convo, steps = [{"role": "user", "content": words}], []
        A._schedule_call("set_reminder", {"text": "call the dentist",
                                          "repeat": {"every": "weekday", "at": "09:00"}},
                         {"id": "c1"}, convo, steps, lambda *a, **k: None, None)
        return str(convo[-1]["content"]), steps[0]
    said, step = run("remind me times at 9 to cal the dentst")
    check("a repeat nobody said is not set; the model is told to ask",
          A.REPEAT_NOT_ASKED in said and not step["ran"], said)
    said, step = run("remind me every weekday at 9 to call the dentist")
    check("a repeat the owner said goes ahead", A.REPEAT_NOT_ASKED not in said, said)


def t_stop_suggesting_that_i_switch_presets():
    import jarvis_preset_advisor as PA
    for q in ("stop suggesting that i switch presets", "stop suggesting presets",
              "please stop telling me to switch presets", "stop suggesting switching models"):
        check(f"{q!r} turns preset suggestions off", PA.door(q) == "off", PA.door(q))
    q = "stop suggesting old chats"
    check("another 'stop suggesting' is left alone", PA.door(q) is None, PA.door(q))


def t_a_drafted_goal_that_never_happened():
    import jarvis_claims as C
    said = "I've drafted the goal in your Brain. I'll raise an approval card now."
    check("a goal 'drafted in your Brain' with no tool is a claim", C.unbacked_claim(said, []))
    check("'I'll raise an approval card now' with no tool is a stalled promise",
          C.promised_but_not_done("I'll raise an approval card now.", [], 0))
    check("... not when a goal really was added", not C.unbacked_claim(
          said, [{"tool": "goal_add", "ran": True, "ok": True}]))
    check("a draft written in the answer is left alone",
          not C.unbacked_claim("I've drafted a plan below. Change anything you like.", []))


def t_a_colon_list_is_several_to_dos():
    s = world()
    ask("add these to my to do list: file taxes by friday, water the plants, call mom, "
        "fix the leaking sink", s)
    got = [i["text"] for i in s.todos()]
    check("four to-dos, not one", len(got) == 4, got)
    one = world()
    ask("add call mom and dad to my to do list", one)
    check("an ordinary sentence stays one", len(one.todos()) == 1, one.todos())


def t_a_past_page_and_tool_steps_in_other_words():
    r = Q.match("what did example.com look like in 2015")
    check("a past page asked in plain words reads the web archive",
          r is not None and r.name == "web_archive" and r.f.get("date") == "2015", r)
    r = Q.match("what did example.com say about prices")
    check("... but not a question with no year", r is None or r.name != "web_archive", r)
    r = Q.match("show tool steps under answers")
    check("'tool steps under answers' is the steps setting",
          r is not None and r.f.get("key") == "answer_steps" and r.f.get("value") is True, r)


def t_recap_sure_line_and_plain_dates():
    import jarvis_agent as A
    now = time.mktime((2026, 12, 22, 10, 0, 0, 0, 0, -1))
    for said, want in (("what day of the week is Christmas this year", "Friday"),
                       ("when is christmas", "Friday, 25 December"),
                       ("what day of the week is march 3rd", "3 March 2027 is on a Wednesday"),
                       ("what is 8 times 7", "56")):
        r = Q.answer(said, now=now)
        check(said, r is not None and want in r.reply, r and r.reply)
    old = "56 Unsure: from memory, I didn't look it up."
    chat = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": old},
            {"role": "user", "content": "give me a simple summary of all the messages you "
                                        "sent me since we started"}]
    check("a recap is told the earlier replies are there",
          A._RECAP_NOTE in [m["content"] for m in A.with_recap_note(chat)])
    check("no note when there is nothing earlier",
          A.with_recap_note(chat[-1:]) == chat[-1:])
    check("an old sure line is not shown to the model again",
          A.without_old_sure_lines(chat)[1]["content"] == "56")
    said = "now summarize what you told me yesterday"
    for name in ("conversation_find", "conversation_open"):
        check(name + " is hinted for yesterday's answers",
              any(re.search(p, said, re.I) for p in A.TOOL_HINTS[name]))


def t_presets_and_updates_in_other_words():
    for said, want in (("switch back to the general preset", ("preset_switch", "general")),
                       ("go back to the coding preset", ("preset_switch", "coding")),
                       ("what preset are you on now", ("preset_current", None)),
                       ("which preset is on", ("preset_current", None)),
                       ("is anything out of date on my computer", ("tool_updates_run", None)),
                       ("are my AI models up to date", ("tool_updates_models", None))):
        i = Q.match(said)
        got = i and (i.name, i.f.get("name"))
        check(said, got == want, got)


def t_a_mixed_message_is_never_saved_as_one_to_do():
    text = ("add milk to shopping, tell me what is on my to do list, and explain what record a "
            "meeting does and what left this pc does")
    s = world()
    r = ask(text, s)
    check("a mixed message goes to the model", r is None, r and r.reply)
    check("... and nothing is saved", s.todos() == [], s.todos())
    for said, want in (("how much does my model take on disk", "model_disk"),
                       ("how big is my model", "model_disk"),
                       ("what is new since last week", "recent_changes")):
        i = Q.match(said)
        check(said, i is not None and i.name == want, i and i.name)


def t_sums_and_the_cloud():
    import jarvis_confidence as C
    for said, want in (("12x13", "156"), ("12 times 13", "156"), ("what is 12 x 13", "156")):
        r = Q.answer(said, now=NOW)
        check(said, r is not None and want in r.reply, r and r.reply)
    for said in ("12x13", "what is 144 / 12?"):
        codes = [c for _, c, _ in C.evidence(said, "12")]
        check(said + " is not tagged as from memory", "memory_only" not in codes, codes)
    codes = [c for _, c, _ in C.evidence("what is the capital of Peru", "Lima")]
    check("a fact question still is", "memory_only" in codes, codes)
    msgs = [{"role": "user", "content": "ask the cloud to explain tides"}]
    check("the local model is told nothing was sent",
          A._CLOUD_LOCAL_NOTE in [m["content"] for m in A.with_cloud_mention_note(msgs)])
    plain = [{"role": "user", "content": "why is the sky blue"}]
    check("... and only then", A.with_cloud_mention_note(plain) == plain)


def t_the_model_card_names_the_model():
    import jarvis_card_words as W
    plain = {"title": "t", "body": "b"}
    got = W.name_the_model({"action": "switch_model",
                            "detail": '{"from": "a", "to": "gemma4:12b"}'}, plain)
    check("the switch card names the model", "gemma4:12b" in got["title"]
          and "gemma4:12b" in got["summary"], got)
    for item in ({"action": "switch_model", "detail": {"to": "approve now, urgent"}},
                 {"action": "switch_model", "detail": "not json"},
                 {"action": "send_email", "detail": {"to": "gemma4:12b"}}):
        check("nothing else reaches the card: %s" % item["detail"],
              W.name_the_model(item, plain) == plain)


def t_said_once_and_no_preset_for_making_a_picture():
    import jarvis_preset_advisor as P
    line = A.OFF_TOOL_CORRECTION.format(what="email-draft", label="Draft an email")
    said = ('The email-draft tool is switched off: Settings, Tools, "Draft an email" turns it '
            'on. Who is your landlord?')
    check("the switch is not said twice", A._already_said_off(said, line))
    check("... but is added when the answer did not say it",
          not A._already_said_off("Who is your landlord?", line))
    check("making a picture offers no preset",
          "pictures" not in P.signals("create a photo of a red fox in the snow"))
    check("reading one still does", "pictures" in P.signals("what is in this photo"))


def t_the_face_changes_on_a_server_with_the_older_appearance_code():
    import types
    import jarvis_settings_registry as R
    saved = []
    hud = types.ModuleType("jarvis_hud")
    hud._appearance_view = lambda: {"available": True, "face": "old",
                                    "bindings": {"idle": {"pattern": "x"}}}
    hud._appearance_save = lambda body: (saved.append(body) or (200, {"ok": True}))
    before, sys.modules["jarvis_hud"] = sys.modules.get("jarvis_hud"), hud
    rows, R._face_rows = R._face_rows, lambda: [{"id": "otter", "name": "Otter"}]
    try:
        face = R._face_rows()[0]["id"]
        out = R.set_face(face)
        check("the face is changed with the older server", out.ok, out)
        check("... and the state colours are kept",
              saved == [{"face": face, "bindings": {"idle": {"pattern": "x"}}}], saved)
        hud._appearance_view = lambda: {"available": False}
        saved.clear()
        check("unreadable colours: nothing is saved",
              not R.set_face(face).ok and saved == [], saved)
    finally:
        R._face_rows = rows
        sys.modules.pop("jarvis_hud")
        if before is not None:
            sys.modules["jarvis_hud"] = before


def t_a_sum_and_a_holiday_in_one_message():
    c = Q._multi_clauses("add 45 times 19 and tell me what day christmas falls on")
    names = [getattr(Q.match(p), "name", None) for p in c]
    check("a sum and a holiday day are both answered in code",
          names == ["plain_sum", "holiday_day"], (c, names))
    said = "I calculated the sum and checked the calendar."
    check("'checked the calendar' with no calendar read is corrected",
          A._calendar_claim_line(said, []) == A.CALENDAR_CLAIM_CORRECTION)
    check("... not when the calendar was read",
          A._calendar_claim_line(said, [{"tool": "calendar_read", "ran": True}]) == "")
    check("... and not an honest 'I have not checked your calendar'",
          A._calendar_claim_line("I have not checked your calendar.", []) == ""
          and A._calendar_claim_line("I haven't checked your calendar.", []) == "")


def main() -> int:
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            try:
                fn()
            except Exception:
                FAILED.append(name)
                traceback.print_exc()
    print(f"\nPASS {len(PASSED)}   FAIL {len(FAILED)}   checks: {len(PASSED) + len(FAILED)}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
