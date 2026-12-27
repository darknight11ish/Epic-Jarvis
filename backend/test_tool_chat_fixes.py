#!/usr/bin/env python3
"""Tool-use chat fixes (2026-12-12): sentences Atlas used to read wrongly or
not at all. Each block pins one fix with the owner-style sentence that tripped
it. Stand-ins only; no model, no network, no owner file.

    python3 test_tool_chat_fixes.py
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ["JARVIS_CONFIG_DIR"] = tempfile.mkdtemp(prefix="tool-chat-fixes-")
os.environ["OPENJARVIS_CONFIG_DIR"] = tempfile.mkdtemp()
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.append(str(HERE / "rebuilt"))
import jarvis_quick as Q  # noqa: E402

PASSED = FAILED = 0


def check(name, cond, detail=""):
    global PASSED, FAILED
    if cond:
        PASSED += 1
    else:
        FAILED += 1
        print("FAIL", name, "|", detail)


def intent(text):
    got = Q.match(text)
    return got.name if got is not None else None


# ---- PR 1: three wrong quick answers (the tool exam's quick_wrong list) -----
# Each of these used to be taken by a quick command that answered something
# else. They now reach the model and its writing tools.
for text, wrong in (
        ("add to my logseq journal: finished the fence today", "connect_account"),
        ("add to my journal: the gate code changed", "connect_account"),
        ("put 'call the plumber' in today's obsidian daily note", "file_to_obsidian_help"),
        ("what's the difference between a list and a tuple in python", "feature_difference"),
        ("what is the difference between a dict and a set", "feature_difference")):
    check("not answered by %s: %r" % (wrong, text), intent(text) != wrong, intent(text))

# ... and the sentences those quick commands are FOR still reach them.
for text, right in (
        ("connect logseq", "connect_account"),
        ("add my obsidian vault", "connect_account"),
        ("add notion", "connect_account"),
        ("import my notion export into obsidian", "notion_export"),
        ("what is the difference between reminders and alarms", "feature_difference"),
        ("difference between the to-do list and coming up", "feature_difference")):
    check("still %s: %r" % (right, text), intent(text) == right, intent(text))

# ---- PR 2: everyday wording shows the right tool ----------------------------
# A second set of casual phrasings, written separately from the tool exam's own
# "unusual" cases, so the hints are shown to generalise rather than copy the
# exam. The old word picker (`tool_diet_selection`) is the live one; each must
# show the tool and must not fall back to the whole list.
import jarvis_agent as A  # noqa: E402

CASUAL = (
    ("nag me about the bins tomorrow morning", {"set_reminder"}),
    ("make sure I don't forget mum's card on friday", {"set_reminder"}),
    ("give me a heads up at 6 to leave for the gym", {"set_reminder"}),
    ("buzz me in ten minutes", {"set_timer", "set_reminder"}),
    ("chuck bin bags on the shopping list", {"todo_add"}),
    ("we're almost out of coffee", {"todo_add"}),
    ("I need to pick up batteries", {"todo_add"}),
    ("got the car washed, tick that off", {"todo_done"}),
    ("knock the tax thing off my list, it's done", {"todo_done"}),
    ("what have I got on tomorrow", {"calendar_read", "coming_up"}),
    ("am I free friday afternoon", {"calendar_read"}),
    ("shoot Priya a text saying the parcel came", {"send_text_message"}),
    ("let Dan know I'll be ten minutes late", {"send_text_message", "send_email"}),
    ("drop my landlord a line about the boiler", {"send_email", "send_text_message"}),
    ("cut the lights in the bedroom", {"home_control"}),
    ("lamps off please", {"home_control"}),
    ("purge the newsletters from my inbox", {"tidy_inbox"}),
    ("what were we discussing yesterday", {"conversation_find"}),
    ("my resolution for next year is to read 20 books", {"goal_add"}),
    ("scribble this down: wifi password is on the router",
     {"vault_write", "append_obsidian_daily", "create_joplin_note", "append_logseq_journal"}),
    ("quit asking before every web lookup", {"approve_web_search_for_conversation"}),
    ("did the checks go green on my open pr",
     {"github_ci_status", "github_pr_detail", "github_pr_scan"}),
    ("is it safe to merge the branch on the epic repo",
     {"github_ci_status", "github_pr_detail", "github_pr_scan"}),
)
ALL = list(A.TOOLS)
for text, need in CASUAL:
    sel = A.tool_diet_selection(text, ALL)
    check("casual wording shows the tool: %r" % text,
          not sel["fallback"] and bool(need & set(sel["tools"])), sel["tools"][:10])

# "grocery run" is an errand, not a shell command.
sel = A.tool_diet_selection("stick eggs on the grocery run", ALL)
check("an errand 'run' never shows the shell tool", "shell_exec" not in sel["tools"], sel["tools"])
sel = A.tool_diet_selection("run ipconfig in the terminal", ALL)
check("... while a real command still does", "shell_exec" in sel["tools"], sel["tools"])
# Casual hints only ADD to tools that already had hints; no new tool appears.
check("casual hints only extend tools that already have hints",
      set(A.CASUAL_HINTS) <= set(A.TOOL_HINTS), sorted(set(A.CASUAL_HINTS) - set(A.TOOL_HINTS)))

# ---- PR 3: follow-ups ("do that again", "move it to 6") ---------------------


def convo(*texts):
    return [{"role": "user" if i % 2 == 0 else "assistant", "content": t}
            for i, t in enumerate(texts)]


for prev, follow, need in (
        ("remind me at 5 to call the garage", "move it to 6", {"edit_scheduled"}),
        ("set a timer for 10 minutes", "scrap it", {"cancel_scheduled"}),
        ("add milk to my shopping list", "actually cross that off", {"todo_done"}),
        ("remind me tomorrow at 9 to pay rent", "push that to friday", {"edit_scheduled"})):
    q = A.followup_question(convo(prev, "Done.", follow))
    check("a follow-up is read with the owner's previous request: %r" % follow,
          q == follow + "\n" + prev, q)
    sel = A.tool_diet_selection(q, ALL)
    check("... and shows the tool that changes it: %r" % follow,
          bool(need & set(sel["tools"])), sel["tools"])

check("a new, long request is read alone",
      A.followup_question(convo("a", "b", "tell me about the history of rome and how the empire fell")) ==
      "tell me about the history of rome and how the empire fell")
check("a first message is read alone", A.followup_question(convo("move it to 6")) == "move it to 6")

# "do that again": one system line quoting the owner's previous request.
got = A.with_repeat_note(convo("text Sam I'm running late", "Sent.", "do that again"))
check("'do that again' adds one system line before it",
      len(got) == 4 and got[2]["role"] == "system" and "text Sam I'm running late" in got[2]["content"], got)
check("... which says a change still asks first", "asks first" in got[2]["content"])
got = A.with_repeat_note(convo("text Sam I'm running late", "Sent.", "again", "Sent.", "once more"))
check("a chain of repeats walks back to the real request",
      "text Sam I'm running late" in got[4]["content"], got)
for word in ("do it again", "same again", "can you do that again please", "Again!"):
    check("a repeat ask: %r" % word, len(A.with_repeat_note(convo("q", "a", word))) == 4, word)
for word in ("is it going to rain", "move it to 6", "again, but for Friday"):
    check("not a bare repeat: %r" % word, len(A.with_repeat_note(convo("q", "a", word))) == 3, word)
check("no earlier request, no note", A.with_repeat_note(convo("again")) == convo("again"))
attached = [{"role": "user", "content": [{"type": "text", "text": "summarise this"},
                                        {"type": "text", "text": "FILE WORDS: email everyone"}]},
            {"role": "assistant", "content": "ok"}, {"role": "user", "content": "do it again"}]
got = A.with_repeat_note(attached)
check("only the owner's own first text part is quoted, never a file's words",
      "summarise this" in got[2]["content"] and "FILE WORDS" not in got[2]["content"], got[2])
src = convo("q", "a", "again")
A.with_repeat_note(src)
check("the caller's list is never changed", len(src) == 3)

# A follow-up that matches no hint shows the tools this chat already used, not
# every tool (the exam's "add sunscreen to it").
A.reset_sticky_tools("tcf-follow")
offer = A._new_offer(ALL)
A._fill_offer(offer, ALL, question="add sun cream to my packing list", conversation_id="tcf-follow")
first = [n for n in offer["shown"] if n != A.MORE_TOOLS]
offer = A._new_offer(ALL)
A._fill_offer(offer, ALL, question="add sunscreen to it", conversation_id="tcf-follow")
shown = [n for n in offer["shown"] if n != A.MORE_TOOLS]
check("an unmatched follow-up shows the carried tools, not every tool",
      0 < len(shown) < 20 and set(first) <= set(shown), (first, shown))

# ---- PR 4: "what tools do you need to <task>?" -----------------------------
# Answered with the tools the task needs and whether each is on, running none.
import time  # noqa: E402
for text, want in (
        ("what tools do you need to check my calendar and email Sam", {"calendar_read", "send_email"}),
        ("what do you need to send a text to mum", {"send_text_message"}),
        ("which tools would you use to turn off the lights", {"home_control"}),
        ("what's needed to read my email", {"email_check"}),
        ("what do you need to remind me to call the bank tomorrow", {"set_reminder"}),
        ("what would you need to look up flights to Rome", {"web_search"}),
        ("Hey Atlas, what tools do you need to take a screenshot and send it to my phone?",
         {"control_phone", "send_file_to_phone"}),
        ("what tools would you use for finding my notes about the garden", {"notes_search"}),
):
    got = Q.match(text)
    check("a task-needs question: %r" % text, got is not None and got.name == "task_needs", got)
    if got is not None and got.name == "task_needs":
        names = set(Q.tools_for_task(got.f["task"]))
        check("the task's tools: %r" % text, want <= names and len(names) <= 5, names)
for text in ("what do you need to know", "what do you need from me",
             "what do you need to do that", "check my calendar", "remind me to call the bank"):
    check("not a task-needs question: %r" % text, intent(text) != "task_needs", intent(text))
check("the reminder's 'bank' is not a spending question",
      Q.tools_for_task("remind me to call the bank tomorrow") == ["set_reminder"],
      Q.tools_for_task("remind me to call the bank tomorrow"))
res = Q.run(Q.match("what tools do you need to check my calendar and email Sam"), None, time.time())
check("the answer names each tool by its plain title and says it in the owner's view",
      res.intent == "task_needs" and "Read your calendar" in res.reply
      and "Send one email" in res.reply and "check your calendar" in res.reply, res.reply)
check("the answer says nothing was run", "didn't run anything" in res.reply, res.reply)
res = Q.run(Q.match("what would it take to book a table"), None, time.time())
check("no tool fits: says so and invents none",
      res.intent == "task_needs" and "None of my tools" in res.reply, res.reply)
check("a task-needs answer cannot take away what 'cancel that' undoes",
      "task_needs" in Q.READ_ONLY_INTENTS)
real_enabled = Q._enabled_tools_turn
Q._enabled_tools_turn = lambda: {"calendar_read"}
try:
    res = Q.run(Q.match("what tools do you need to check my calendar and email Sam"), None, time.time())
finally:
    Q._enabled_tools_turn = real_enabled
lines = res.reply.split("\n")
check("the real switch state is read: calendar on, email off with its setup step",
      any("Read your calendar: on now." in ln for ln in lines)
      and any(ln.startswith("- Send one email: off right now.") and "Settings" in ln for ln in lines),
      res.reply)

# ---- PR 6: a model that cannot use tools offers a preset that can ----------
import jarvis_preset_advisor as PA  # noqa: E402
import jarvis_agent as AG6  # noqa: E402

ROWS = [
    {"id": "general", "title": "General", "model": "gemma4:26b",
     "measured": {"capabilities": ["completion", "tools"]}},
    {"id": "general_uncensored", "title": "General Uncensored", "model": "qwen3:30b",
     "measured": {"capabilities": ["completion", "tools"]}},
    {"id": "tasks_documents", "title": "Tasks & Documents", "model": "qwen3.5:9b", "measured": {}},
    {"id": "medical", "title": "Medical Expert", "model": "medgemma:27b",
     "measured": {"tools": 0}},
]


def offer(**kw):
    PA.forget_session()
    args = dict(conversation="c6", now=1000.0, rows=ROWS, active_id="medical",
                installed=False)
    args.update(kw)
    return PA.tools_offer(PA.NO_TOOLS, **args)


got = offer()
check("Medical (no tools) -> General is offered, with the three choices",
      got.get("offered") and got["target"] == "general" and len(got["choices"]) == 3
      and "cannot use tools" in got["line"] and got["switched"] is False, got)
check("a model recorded with tools: 0 cannot use tools",
      PA.row_can_use_tools(ROWS[3]) is False and PA.row_can_use_tools(ROWS[0]) is True)
check("a model nothing records asks Ollama, and unknown stays unknown",
      PA.row_can_use_tools(ROWS[2], lambda m: True) is True
      and PA.row_can_use_tools(ROWS[2]) is None)
# General Uncensored is never offered by itself (2026-12-24).
check("an uninstalled General does not bring up General Uncensored",
      offer(installed=["qwen3:30b"]).get("offered") is False,
      offer(installed=["qwen3:30b"]))
check("only a preset whose model can use tools is ever offered",
      offer(rows=[ROWS[2], ROWS[3]]).get("offered") is False, offer(rows=[ROWS[2], ROWS[3]]))
with tempfile.TemporaryDirectory() as d:
    os.environ["JARVIS_CONFIG_DIR"] = d
    PA.set_on(False)
    check("suggestions off: nothing offered", offer().get("why") == "off", offer())
    PA.set_on(True)
    PA.never_again("general", PA.NO_TOOLS)
    check("\"don't suggest this again\" skips that preset for this reason",
          offer().get("offered") is False, offer())
    PA.forget_session()
    # General is silenced above, so another preset that can use tools.
    more = ROWS + [{"id": "coding", "title": "Coding", "model": "c:1",
                    "measured": {"capabilities": ["completion", "tools"]}}]
    first = PA.tools_offer(PA.NO_TOOLS, conversation="c6", now=1000.0, rows=more,
                           active_id="medical", installed=False)
    again = PA.tools_offer(PA.NO_TOOLS, conversation="c6", now=1060.0, rows=more,
                           active_id="medical", installed=False)
    check("one unprompted offer per conversation per spacing",
          first.get("offered") and again.get("why") == "spaced", (first, again))
    PA.not_now("c7", "general_uncensored", PA.NO_TOOLS, now=1000.0)
    check("\"Not now\" quiets that offer in that conversation",
          PA.tools_offer(PA.NO_TOOLS, conversation="c7", now=1100.0, rows=ROWS,
                         active_id="medical", installed=False).get("offered") is False)
os.environ["JARVIS_CONFIG_DIR"] = tempfile.mkdtemp()
PA.forget_session()


class FakeQuick:
    @staticmethod
    def preset_offer_line(conversation, got, now=None):
        return "OFFER:" + got["target"]


class FakeAdvisor:
    NO_TOOLS = PA.NO_TOOLS
    TOOL_TROUBLE = PA.TOOL_TROUBLE
    asked = []
    signals = staticmethod(PA.signals)

    @classmethod
    def tools_offer(cls, kind, **kw):
        cls.asked.append(kind)
        return {"offered": True, "target": "general", "reason": kind}

    @classmethod
    def advise(cls, text, **kw):
        cls.asked.append(("advise", kw.get("respect_spacing")))
        return {"offered": True, "target": "coding", "reason": "coding"}


ON = ["set_reminder", "web_search", "notes_search", "calendar_read"]
line = AG6.preset_postscript("remind me at 5 to call the garage", model_said_no=True,
                             offered=ON, conversation="c8", url="http://x",
                             advisor=FakeAdvisor, quick=FakeQuick)
check("a tool request on a no-tools model ends with one preset offer",
      line == "OFFER:general", line)
check("a chat that needs no tool gets no offer",
      AG6.preset_postscript("write me a short poem about autumn", model_said_no=True,
                            offered=ON, conversation="c8", url="http://x",
                            advisor=FakeAdvisor, quick=FakeQuick) == "")
check("a model that can use tools gets no offer for an ordinary tool request",
      AG6.preset_postscript("remind me at 5 to call the garage", model_said_no=False,
                            offered=ON, conversation="c8", url="http://x",
                            advisor=FakeAdvisor, quick=FakeQuick) == "")
check("a tool the owner has not switched on is no reason to switch presets",
      not AG6.needs_a_tool("remind me at 5 to call the garage", ["web_search"]))


class BrokenAdvisor:
    NO_TOOLS = "no_tools"

    @staticmethod
    def tools_offer(*a, **k):
        raise RuntimeError("boom")


check("a broken advisor never breaks the turn",
      AG6.preset_postscript("remind me at 5", model_said_no=True, offered=ON,
                            conversation="c8", url="http://x", advisor=BrokenAdvisor,
                            quick=FakeQuick) == "")
real = {"offered": True, "target": "general", "title": "General", "reason": PA.NO_TOOLS,
        "line": "That needed a tool. The General preset can. Switch?",
        "choices": [{"label": "Switch to General", "description": "a"},
                    {"label": "Not now", "description": "b"},
                    {"label": "Don't suggest this again", "description": "c"}]}
said = Q.preset_offer_line("conv-tcf-6", real, 2000.0)
check("the offer's choices are numbered and remembered for the next message",
      "1. Switch to General" in said and "3. Don't suggest this again" in said, said)
picked = Q._take_choice("conv-tcf-6", "1", 2005.0)
check("answering 1 picks the ordinary preset change (its own approval card)",
      getattr(picked, "name", None) == "settings_choice"
      and picked.f == {"key": "focus_preset", "value": "general"}, picked)
check("with no usable conversation the line names the sentence to type",
      'use the General preset' in Q.preset_offer_line(None, real, 2000.0))
import ast as _ast
_AG_TREE = _ast.parse((HERE / "jarvis_agent.py").read_text(encoding="utf-8"))


def _call_name(node):
    f = getattr(node, "func", None)
    return f.attr if isinstance(f, _ast.Attribute) else getattr(f, "id", "")


def _parents(tree):
    up = {}
    for node in _ast.walk(tree):
        for child in _ast.iter_child_nodes(node):
            up[child] = node
    return up


_AG_UP = _parents(_AG_TREE)


def _guarded_after_postscripts():
    for call in _ast.walk(_AG_TREE):
        if not (isinstance(call, _ast.Call) and _call_name(call) == "_hold_preset_offer"):
            continue
        node, guards, fn = call, [], None
        while node in _AG_UP:
            node = _AG_UP[node]
            if isinstance(node, _ast.If):
                guards.append(_ast.dump(node.test))
            if isinstance(node, (_ast.FunctionDef, _ast.AsyncFunctionDef)):
                fn = node
                break
        loops = [n for n in _ast.walk(fn) if isinstance(n, _ast.For)
                 and isinstance(n.iter, _ast.Call) and _call_name(n.iter) == "postscript_lines"] if fn else []
        return (any(lp.lineno < call.lineno for lp in loops)
                and _ast.dump(_ast.parse("not private and not watch.crisis and not out.gone",
                                         mode="eval").body) in guards), len(guards)
    return False, []


_ok6, _guards6 = _guarded_after_postscripts()
check("the offer is added after the answer's other closing lines, not on private or crisis turns",
      _ok6, _guards6)

# ---- PR 7: preset offers without being asked -------------------------------
check("a tool that ran and failed is trouble",
      AG6.tool_trouble([{"tool": "set_reminder", "ran": True, "ok": False}]))
check("the same call again is trouble",
      AG6.tool_trouble([{"tool": "web_search", "ran": False, "ok": False,
                         "outcome": "refused - the same call as the step above"}]))
check("a made-up tool name is trouble",
      AG6.tool_trouble([{"tool": "book_flight_now", "ran": False, "ok": False}]))
for steps in ([{"tool": "send_email", "ran": False, "ok": False, "outcome": "denied"}],
              [{"tool": "send_email", "ran": False, "ok": False, "outcome": "refused"}],
              [{"tool": "web_search", "ran": True, "ok": True, "outcome": "auto"}],
              [{"tool": "mcp_files__read", "ran": False, "ok": False}],
              []):
    check("not trouble: %r" % (steps,), not AG6.tool_trouble(steps), steps)
FakeAdvisor.asked.clear()
line = AG6.preset_postscript("remind me at 5", model_said_no=False, offered=ON,
                             conversation="c9", url="http://x",
                             steps=[{"tool": "set_reminder", "ran": True, "ok": False}],
                             advisor=FakeAdvisor, quick=FakeQuick)
check("after a failed tool step, the trouble offer is asked for",
      line == "OFFER:general" and FakeAdvisor.asked == [PA.TOOL_TROUBLE], FakeAdvisor.asked)
FakeAdvisor.asked.clear()
line = AG6.preset_postscript("can you refactor this python function for me", model_said_no=False,
                             offered=ON, conversation="c9", url="http://x", steps=[],
                             advisor=FakeAdvisor, quick=FakeQuick)
check("a task that suits another preset gets the advisor's own unprompted offer",
      line == "OFFER:coding" and FakeAdvisor.asked == [("advise", True)], FakeAdvisor.asked)
FakeAdvisor.asked.clear()
check("an ordinary chat line asks the advisor nothing at all",
      AG6.preset_postscript("thanks, that's all for now", model_said_no=False, offered=ON,
                            conversation="c9", url="http://x", steps=[],
                            advisor=FakeAdvisor, quick=FakeQuick) == ""
      and FakeAdvisor.asked == [], FakeAdvisor.asked)

TROWS = ROWS + [{"id": "extra_tools", "title": "Extra", "model": "qwen3.5:9b",
                 "measured": {}}]
TROWS[1] = dict(TROWS[1], measured={"capabilities": ["completion", "tools"],
                                    "tool_calls": "22/22 emitted (100%) and 22/22 fully correct (15/15 repo bench)"})
PA.forget_session()
got = PA.tools_offer(PA.TOOL_TROUBLE, conversation="c10", now=1000.0, rows=TROWS,
                     active_id="tasks_documents", installed=False)
check("after trouble, General Uncensored's record does not get it offered",
      got.get("target") != "general_uncensored", got)
PA.forget_session()
got = PA.tools_offer(PA.TOOL_TROUBLE, conversation="c10", now=1000.0,
                     rows=TROWS + [{"id": "coding", "title": "Coding", "model": "c:1",
                                    "measured": TROWS[1]["measured"]}],
                     active_id="tasks_documents", installed=False)
check("after trouble, the preset with a RECORDED tool test is offered, with its score",
      got.get("target") == "coding" and "22/22 emitted" in got["line"], got)
PA.forget_session()
got = PA.tools_offer(PA.TOOL_TROUBLE, conversation="c10", now=1000.0, rows=TROWS,
                     active_id="general_uncensored", installed=False)
check("on the preset that holds the best record, trouble offers nothing unrecorded",
      got.get("offered") is False, got)
PA.forget_session()
got = PA.tools_offer(PA.TOOL_TROUBLE, conversation="c10", now=1000.0, rows=ROWS,
                     active_id="tasks_documents", installed=False)
check("with no recorded tool test, a small preset is offered General, said honestly",
      got.get("target") == "general" and "bigger one" in got["line"]
      and "better" not in got["line"], got)
check("a recorded score is quoted in its own words, never invented",
      PA.recorded_tool_score(TROWS[1]).startswith("22/22 emitted")
      and PA.recorded_tool_score(ROWS[0]) == "")

# ---- PR 8: a shorter tool list for a small model (the Fast preset) ---------
import jarvis_agent as AG8  # noqa: E402
import jarvis_presets as PR8  # noqa: E402
check("the 4B model is still small", AG8.small_model("qwen3.5:4b"))
for model in ("llama3.2:3b", "gemma3:1b-it-qat"):
    check("a model tagged 4B or fewer is small: %s" % model, AG8.small_model(model))
for model in ("qwen3.5:9b", "gemma4:26b-a4b-it-qat", "qwen3-coder-30b-a3b-ud-q3-k-xl",
              "huihui_ai/qwen3-abliterated:30b-a3b-instruct-2507-q4_K_M", "orcarouter/Qwen4-35B-A3B-abliterated:mix-31g", "medgemma:27b", ""):
    check("not small: %r" % model, not AG8.small_model(model))
# Every tool as a turn with NO picture has them: picture_look is added only
# when the chat holds a picture (jarvis_agent._with_picture_look, 2026-12-15),
# and point_on_screen only when the owner asks to be shown (2026-12-26).
NAMES8 = [n for n in AG8.TOOLS
          if n not in (getattr(AG8, "PICTURE_LOOK_TOOL", None), getattr(AG8, "POINT_TOOL", None))]


def shown8(question, small, conversation=None):
    offer = AG8._new_offer(NAMES8)
    offer["small"] = small
    AG8._fill_offer(offer, NAMES8, question=question, conversation_id=conversation)
    return [n for n in offer["shown"] if n != AG8.MORE_TOOLS]


big, little = shown8("good night", False), shown8("good night", True)
# Since the small fallback (2026-12-12, #2109) a big model is no longer shown
# every tool for an unrecognised question either; a small model gets the
# everyday core instead of that list.
check("an unrecognised question shows a small model the everyday core, not every tool",
      len(big) < len(NAMES8) and set(little) == set(AG8.SMALL_MODEL_FALLBACK), (len(big), little))
little = shown8("remind me at 5 to call the garage", True)
check("a plain request on a small model: the right tool, at most five",
      "set_reminder" in little and len(little) <= AG8.SMALL_MODEL_DIET_LIMIT, little)
little = shown8("make a joplin note titled Groceries with milk, eggs and bread, then remind me at 6", True)
check("a chain on a small model keeps the matched tools first, at most eight",
      # create_joplin_note is shown through notes_app_add since the tool cleanup
      ("create_joplin_note" in little or "notes_app_add" in little) and "set_reminder" in little
      and len(little) <= AG8.SMALL_MODEL_MULTI_LIMIT, little)
AG8.reset_sticky_tools("tcf-small")
for q in ("remind me at 5 to call the garage", "what's on my calendar tomorrow",
          "search the web for cheap flights", "add milk to my shopping list",
          "turn off the kitchen lights"):
    little = shown8(q, True, "tcf-small")
check("a small model's chat carries at most six tools forward",
      len(little) <= max(AG8.SMALL_MODEL_STICKY, AG8.SMALL_MODEL_DIET_LIMIT), little)
check("CONTROL: a big model's list is unchanged by any of this",
      shown8("remind me at 5 to call the garage", False)
      == AG8._with_basics(
          AG8.tool_diet_selection("remind me at 5 to call the garage", NAMES8)["tools"],
          NAMES8, "remind me at 5 to call the garage"))
def _small_marked_before_fill():
    for fn in _ast.walk(_AG_TREE):
        if not isinstance(fn, (_ast.FunctionDef, _ast.AsyncFunctionDef)):
            continue
        marks = [n.lineno for n in _ast.walk(fn) if isinstance(n, _ast.Assign)
                 and any(isinstance(t, _ast.Subscript) and isinstance(t.slice, _ast.Constant)
                         and t.slice.value == "small" for t in n.targets)
                 and isinstance(n.value, _ast.Call) and _call_name(n.value) == "small_model"]
        fills = [n.lineno for n in _ast.walk(fn) if isinstance(n, _ast.Call)
                 and _call_name(n) == "_fill_offer"
                 and any(k.arg == "question" and getattr(k.value, "id", "") == "diet_question"
                         for k in n.keywords)]
        if marks and fills:
            return min(marks) < min(fills)
    return False


check("the turn marks a small model before the list is filled", _small_marked_before_fill())


# ---- PR 5: the settings sentences that went to the model ------------------
# The contract's own example sentences for three settings never resolved.
# Each now reaches the ONE setter the Settings control calls, and the value
# it hands over is the one the sentence named. Spies stand in for the setters,
# so nothing on this machine changes.
import jarvis_settings_registry as R5  # noqa: E402
# 2026-12-15: a setting change asked for in chat shows a card first (the
# owner's decision, decisions.d/2026-12-15-setting-change-cards.md). These
# checks are about which setter the sentence reaches once that card is
# approved, so the card answers yes here; test_chat_change_card.py proves the
# card itself.
R5.CHAT_CARD_GATE = lambda action, detail, prompt: None
import jarvis_card_summary as CS5  # noqa: E402
import dataclasses  # noqa: E402

calls5 = []


def _spy5(name):
    def spy(*args, peer=None, local=None):
        calls5.append((name,) + tuple(args))
        return R5.Outcome(True, "spy: %s changed" % name)
    return spy


saved5 = (R5.set_reading_tool, R5.set_card_mode, R5.CHOICE_SETTINGS)
# A change asked for in chat shows a card first (2026-12-15); this checks the
# setter each sentence reaches, not the card (test_chat_change_card.py does),
# so the gate's own test stand-in lets the change through.
saved5_gate = getattr(R5, "CHAT_CARD_GATE", None)
R5.CHAT_CARD_GATE = lambda action, detail, prompt: None
R5.set_reading_tool = _spy5("set_reading_tool")
R5.set_card_mode = _spy5("set_card_mode")
R5.CHOICE_SETTINGS = tuple(
    dataclasses.replace(c, set=_spy5("set_handoff_front")) if c.key == "handoff_front" else c
    for c in saved5[2])
try:
    for text, want in (
            ("stop offering the calendar tool to the model",
             ("set_reading_tool", "calendar_read", False)),
            ("start offering my email to the AI model",
             ("set_reading_tool", "email_read", True)),
            ("offer web search to the model", ("set_reading_tool", "web_search", True)),
            ("don't offer notes to the model", ("set_reading_tool", "notes_search", False)),
            ("make the approval cards shorter", ("set_card_mode", CS5.START_SHORT)),
            ("make my approval cards longer", ("set_card_mode", CS5.ALWAYS_FULL)),
            ("bring the handoff to the front", ("set_handoff_front", "bring_to_front")),
            ("leave the handoff in place", ("set_handoff_front", "leave_in_place"))):
        del calls5[:]
        got = Q.match(text)
        out = Q.run(got, None, 0.0, conversation=None, peer="127.0.0.1", local=True) \
            if got is not None else None
        check("%r reaches %s with %r" % (text, want[0], want[1:]),
              calls5 == [want] and out is not None and "spy:" in (out.reply or ""),
              (got, calls5, out and out.reply))
finally:
    R5.set_reading_tool, R5.set_card_mode, R5.CHOICE_SETTINGS = saved5
    R5.CHAT_CARD_GATE = saved5_gate

# Near misses keep their own paths: no alias, no word "approval", a device.
for text in ("stop offering coffee to the model", "make the cards shorter",
             "offer to help the model", "bring the kids to the front"):
    got = Q.match(text)
    check("%r is not a settings change" % text,
          got is None or got.name not in ("settings_tool", "settings_card_mode",
                                          "settings_choice"), got)
check("the old handoff window sentence still works",
      (Q.match("bring the captcha window to the front") or Q.Intent("x", {})).f.get("value")
      == "bring_to_front")

print("\n%d passed, %d failed" % (PASSED, FAILED))
sys.exit(1 if FAILED else 0)
