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

print("\n%d passed, %d failed" % (PASSED, FAILED))
sys.exit(1 if FAILED else 0)
