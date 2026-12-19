#!/usr/bin/env python3
"""Which work, and whose turn: the activity line's task label and source
conversation (2026-12-18).

The owner's phone can start a GitHub turn while the desktop HUD sits at
"standing by". Three things now make that visible and clickable:

  * jarvis_events keeps a turn's `task` (a short fixed label), its
    `conversation_id` and its `device` on the activity state ONLY while a
    busy state is showing - on the `activity` event and in the SSE hello
    snapshot - and clears all three on idle/paused;
  * jarvis_agent.run_local_turn carries the request's conversation_id and
    device into that state (`_with_work_source`), and each tool names its
    work just before its "Using ..." announce (`_note_work_task`);
  * jarvis_task_control.now_items puts the label, the validated conversation
    id and the device on the turn's `now` item, so the floating "Atlas is
    working" box can name the task and offer to open the conversation.

What must hold, and is checked here without a running server:

  - the task label is a FIXED phrase; the only argument that can reach it is
    a checked 1-8 digit PR/issue number - never a repo name, a URL, chat text
    or an arbitrary tool argument;
  - the conversation id is the shape jarvis_chat_log accepts, or dropped;
    the device is one of phone/desktop/hud (android and pc as aliases), or
    dropped - so nothing arbitrary rides a lock-screen-visible line;
  - the task label is scrubbed and bounded like `detail` (fail closed);
  - idle/paused clear the source, the label and the queued work, so nothing
    from a finished turn attaches to the next busy state;
  - the raw `detail` ("my private words") still never reaches /api/task's
    `now` list - only the fixed task label does;
  - as a stand-in for a third-party sender, a fresh busy frame published by
    begin_work carries the source (that is the one event the HUD receives
    while the phone turn is already "speaking");
  - the SSE hello snapshot carries the same five fields;

    python3 test_work_source.py
"""
import ast
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ["JARVIS_CONFIG_DIR"] = tempfile.mkdtemp(prefix="work-source-")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.append(str(HERE / "rebuilt"))
import os as _os, tempfile as _tf  # noqa: E402
_os.environ['OPENJARVIS_CONFIG_DIR'] = _tf.mkdtemp()
import jarvis_events as E  # noqa: E402
import jarvis_task_control as TC  # noqa: E402

PASSED = FAILED = 0


def check(name, cond, detail=""):
    global PASSED, FAILED
    if cond:
        PASSED += 1
    else:
        FAILED += 1
        print("FAIL", name, "|", detail)


def last_activity():
    got = [e for e in E.BUS._events if e.kind == "activity"]
    return got[-1] if got else None


def reset():
    E.set_activity("idle")
    E.BUS.forget()


# ---------------------------------------------------------------- tool_task --

check("a GitHub tool gets a short fixed label with its checked PR number",
      TC.tool_task("github_merge_pr", {"number": "2191"})
      == "GitHub: merging pull request #2191",
      TC.tool_task("github_merge_pr", {"number": "2191"}))
check("... and a CI read names the PR under its `pr` field",
      TC.tool_task("github_ci_status", {"pr": 42}) == "GitHub: checking CI #42",
      TC.tool_task("github_ci_status", {"pr": 42}))
check("... without a number there is no dangling separator or 'None'",
      TC.tool_task("github_merge_pr", {}) == "GitHub: merging pull request"
      and TC.tool_task("github_ci_status", {}) == "GitHub: checking CI",
      (TC.tool_task("github_merge_pr", {}), TC.tool_task("github_ci_status", {})))
check("the repository name an argument carries never appears in the label",
      "Epic-Jarvis" not in TC.tool_task(
          "github_pr_scan", {"repo": "darknight11ish/Epic-Jarvis"}),
      TC.tool_task("github_pr_scan", {"repo": "darknight11ish/Epic-Jarvis"}))
for bad in ("2191; DROP TABLE", "123456789", "<b>2191</b>", "0x10", "２１９１",
            -3, True, 123456789, "  ", "2191\n" + "9" * 20):
    got = TC.tool_task("github_merge_pr", {"number": bad})
    check(f"a number that is not 1-8 ASCII digits is dropped: {bad!r}",
          got == "GitHub: merging pull request", got)
check("a GitHub tool the table has never heard of still says GitHub, not nothing",
      TC.tool_task("github_something_new") == "GitHub: working on GitHub")
check("a known non-GitHub tool gets its own plain words, without the card aside",
      TC.tool_task("shell_exec") == "Running commands on this PC"
      and TC.tool_task("send_file_to_phone")
      == "Sending one file from your PC to your phone",
      (TC.tool_task("shell_exec"), TC.tool_task("send_file_to_phone")))
check("a tool neither table knows gets no invented label",
      TC.tool_task("no_such_tool") == "" and TC.tool_task("") == "")
check("every label is bounded to fit the box and the activity cap",
      all(len(TC.tool_task(t)) <= 80 for t in TC.TOOL_TASKS)
      and TC.tool_task("send_file_to_phone") == "Sending one file from your PC to your phone")

# ---------------------------------------------------------- activity state --

reset()

# A resting PC carries no source and no label at all.
check("idle starts with all three fields empty",
      E.activity_values() == {"state": "idle", "detail": "", "task": "",
                              "conversation_id": "", "device": ""},
      E.activity_values())

# begin_work while idle: silent, and does not light up the resting line.
before = E.BUS.latest
E.begin_work("conv-phone-00000001", "phone")
check("begin_work while idle publishes nothing",
      E.BUS.latest == before and E.activity_values()["state"] == "idle",
      (E.BUS.latest - before, E.activity_values()))
check("... and the resting snapshot still says nothing about a conversation",
      E.activity_values()["conversation_id"] == ""
      and E.activity_values()["device"] == "")
E.end_work()          # a turn that never became busy: its queued source goes
E.set_activity("idle")

# The HUD reports "speaking" before it calls the agent; begin_work then
# publishes ONE fresh frame that carries the source.
E.set_activity("speaking")
check("the generic speaking state has no source yet",
      E.activity_values()["conversation_id"] == ""
      and E.activity_values()["device"] == "")
before = E.BUS.latest
E.begin_work("conv-phone-00000001", "phone")
ev = last_activity()
check("begin_work while busy publishes exactly one fresh activity frame",
      E.BUS.latest == before + 1 and ev is not None, E.BUS.latest - before)
check("... and the frame's value carries the conversation and the device",
      ev and ev.data["value"] == {"state": "speaking", "detail": "",
                                  "task": "", "conversation_id": "conv-phone-00000001",
                                  "device": "phone"},
      ev and ev.data["value"])
check("... and the live snapshot carries them too",
      E.activity_values()["conversation_id"] == "conv-phone-00000001"
      and E.activity_values()["device"] == "phone", E.activity_values())

# set_work_task is stored, not announced on its own; the announce carries it.
before = E.BUS.latest
E.set_work_task("GitHub: merging pull request #2191")
check("set_work_task alone emits nothing", E.BUS.latest == before)
check("... but the in-memory task is already there",
      E.activity_values()["task"] == "GitHub: merging pull request #2191")
E.set_activity("working", "Using github_merge_pr...")
ev = last_activity()
check("the announce's frame carries task, conversation and device in one go",
      ev and ev.data["value"] == {"state": "working", "detail": "Using github_merge_pr...",
                                  "task": "GitHub: merging pull request #2191",
                                  "conversation_id": "conv-phone-00000001",
                                  "device": "phone"},
      ev and ev.data["value"])

# The turn's `now` item: real label, source, and never the raw detail.
got = [i for i in TC.now_items() if i.get("kind") == "answer"]
check("the turn is listed with the real task label",
      len(got) == 1 and got[0]["title"] == "GitHub: merging pull request #2191", got)
check("... with the conversation id and the phone as its device",
      got and got[0].get("conversation_id") == "conv-phone-00000001"
      and got[0].get("device") == "phone", got)
check("... and the raw detail ('Using github_merge_pr...') is NOT on the list",
      "Using github_merge_pr" not in str(got), got)

# Idle clears the snapshot AND the queued work.
E.set_activity("idle")
check("idle clears the source, the label and the list item",
      E.activity_values() == {"state": "idle", "detail": "", "task": "",
                              "conversation_id": "", "device": ""}
      and [i for i in TC.now_items() if i.get("kind") == "answer"] == [],
      (E.activity_values(), TC.now_items()))
E.set_activity("working", "a later turn's work")
check("nothing from the finished turn attaches to the next busy state",
      E.activity_values()["task"] == "" and E.activity_values()["conversation_id"] == ""
      and E.activity_values()["device"] == "", E.activity_values())
E.set_activity("idle")

# end_work clears the queued source/task too (the HUD's idle follows it).
E.set_activity("speaking")
E.begin_work("conv-phone-00000001", "phone")
E.set_work_task("GitHub: reading a pull request")
E.end_work()
check("end_work removes the source and label from the live snapshot",
      E.activity_values()["task"] == "" and E.activity_values()["conversation_id"] == ""
      and E.activity_values()["device"] == "", E.activity_values())
E.set_activity("idle")

# Non-busy states other than idle (paused) drop the fields as well.
E.set_activity("working", "x")
E.begin_work("conv-phone-00000001", "phone")
E.set_activity("paused", "Paused with 2 steps not run.")
check("paused is not busy: no source or task is shown",
      E.activity_values()["conversation_id"] == ""
      and E.activity_values()["task"] == ""
      and [i for i in TC.now_items() if i.get("kind") == "answer"] == [],
      E.activity_values())
E.set_activity("idle")

# ------------------------------------------------------------- validation --

E.set_activity("speaking")
for bad in ("short", "has space 12345", "conv/../../etc/passwd", "x" * 65,
            "<script>", None, 12345, ""):
    E.begin_work(bad, "phone")
    E.set_activity("working", "")
    check(f"a conversation id that is not chat-log shaped is dropped: {bad!r}",
          E.activity_values()["conversation_id"] == "", E.activity_values())
    E.set_activity("idle")
for raw, want in (("phone", "phone"), ("PHONE", "phone"), (" android ", "phone"),
                  ("desktop", "desktop"), ("hud", "hud"), ("pc", "desktop"),
                  ("something", ""), ("", ""), (None, ""), (123, "")):
    E.begin_work("conv-phone-00000001", raw)
    E.set_activity("working", "")
    check(f"device {raw!r} is stored as {want!r} or nothing",
          E.activity_values()["device"] == want, E.activity_values())
    E.set_activity("idle")

# The task is scrubbed and bounded exactly like the detail (fail closed).
E.begin_work("conv-phone-00000001", "phone")
E.set_work_task("password=hunter2 " + "A" * 300)
E.set_activity("working", "")
task = E.activity_values()["task"]
check("a secret-shaped task label is scrubbed", "hunter2" not in task, task)
check("... and bounded to ACTIVITY_TASK_MAX",
      0 < len(task) <= E.ACTIVITY_TASK_MAX, len(task))
check("... and the event does not carry the secret either",
      "hunter2" not in str(last_activity().data))
E.set_activity("idle")

keep = sys.modules.get("jarvis_scrub")
sys.modules["jarvis_scrub"] = None
try:
    E.begin_work("conv-phone-00000001", "phone")
    E.set_work_task("GitHub: merging pull request #2191")
    E.set_activity("working", "Using github_merge_pr...")
    check("no scrubber means no task label either, never raw text",
          E.activity_values()["task"] == ""
          and E.activity_values()["state"] == "working", E.activity_values())
    check("... and the conversation source still travels (it is validated, not scrubbed)",
          E.activity_values()["conversation_id"] == "conv-phone-00000001")
finally:
    if keep is None:
        sys.modules.pop("jarvis_scrub", None)
    else:
        sys.modules["jarvis_scrub"] = keep
    E.set_activity("idle")

# The generic state word remains the fallback when no task is known.
E.set_activity("thinking", "my private words")
got = [i for i in TC.now_items() if i.get("kind") == "answer"]
check("with no task the generic state word is the fallback",
      got and got[0]["title"] == "Thinking about your message", got)
check("... and private words in detail still never appear in /api/task",
      "private" not in str(got), got)
E.set_activity("idle")

# ----------------------------------------------------------- hello snapshot --

E.set_activity("idle")
gen = E.stream(0)
next(gen)                                  # retry: line
hello = json.loads(next(gen).decode().split("data: ", 1)[1])
gen.close()
check("hello carries an idle activity snapshot with all five fields and no source",
      hello.get("activity") == {"state": "idle", "detail": "", "task": "",
                                "conversation_id": "", "device": ""},
      hello.get("activity"))

E.set_activity("speaking")
E.begin_work("conv-phone-00000001", "phone")
E.set_work_task("GitHub: merging pull request #2191")
E.set_activity("working", "Using github_merge_pr...")
gen = E.stream(0)
next(gen)
hello = json.loads(next(gen).decode().split("data: ", 1)[1])
gen.close()
check("hello's busy snapshot names the task, the conversation and the phone",
      hello.get("activity") == {"state": "working", "detail": "Using github_merge_pr...",
                                "task": "GitHub: merging pull request #2191",
                                "conversation_id": "conv-phone-00000001",
                                "device": "phone"},
      hello.get("activity"))
E.set_activity("idle")

# --------------------------------------------------------------- the agent --

import jarvis_agent as AG  # noqa: E402


def _agent_ast():
    """The agent's syntax tree - structure, not source text (no source pins;
    tools/check_no_source_pins.py). Comments, docstrings and reformatting
    cannot turn these checks red."""
    return ast.parse((HERE / "jarvis_agent.py").read_text(encoding="utf-8"))


def _function(tree, name):
    return next((n for n in ast.walk(tree)
                 if isinstance(n, ast.FunctionDef) and n.name == name), None)


def _calls(tree, name):
    return [n for n in ast.walk(tree)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
            and n.func.id == name]


def _calls_within(tree, function, call):
    node = _function(tree, function)
    return node is not None and any(
        isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
        and n.func.id == call for n in ast.walk(node))


AG_TREE = _agent_ast()
_RUN = _function(AG_TREE, "run_local_turn")
_DECORATORS = [d.id for d in (_RUN.decorator_list if _RUN else [])
               if isinstance(d, ast.Name)]
check("run_local_turn is wrapped with the work-source decorator",
      "_with_work_source" in _DECORATORS, _DECORATORS)
check("the tool loop calls _note_work_task before each 'Using ...' announce",
      len(_calls(AG_TREE, "_note_work_task")) >= 2,
      len(_calls(AG_TREE, "_note_work_task")))
check("... in both the main dispatch and the web-search path",
      _calls_within(AG_TREE, "_one_call", "_note_work_task")
      and _calls_within(AG_TREE, "_web_search_call", "_note_work_task"))


@AG._with_work_source
def fake_turn(**_kw):
    return E.activity_values()


E.set_activity("idle")
E.set_activity("speaking")                 # as the HUD reports before the agent
inside = fake_turn(request={"conversation_id": "conv-phone-00000001", "device": "phone"})
check("the decorator puts the request's conversation and device on the live line",
      inside.get("conversation_id") == "conv-phone-00000001"
      and inside.get("device") == "phone", inside)
check("... and clears the queued source when the turn ends",
      E._work_snapshot() == {"task": "", "conversation_id": "", "device": ""},
      E._work_snapshot())
check("... with no source left on the live snapshot after the turn either",
      E.activity_values()["conversation_id"] == ""
      and E.activity_values()["device"] == "", E.activity_values())
E.set_activity("idle")

E.set_activity("speaking")
AG._note_work_task("github_merge_pr", {"number": "2191"})
check("_note_work_task stores the tool's label before the announce",
      E.activity_values()["task"] == "GitHub: merging pull request #2191",
      E.activity_values())
E.set_activity("working", "Using github_merge_pr...")
check("... which the announce's own frame then carries",
      E.activity_values()["task"] == "GitHub: merging pull request #2191")
E.set_activity("idle")

# A request without the fields (an older app, or a server-started turn) is calm.
E.set_activity("speaking")
inside = fake_turn(request={})
check("a request naming no conversation leaves the activity empty of source",
      inside.get("conversation_id") == "" and inside.get("device") == "", inside)
E.set_activity("idle")

# ------------------------------------- while an approval card waits (2026-12-18) --

# A GitHub write raises a card before it runs. While it waits, the list keeps
# its old shape: the card's own safe title, and no separate generic line. The
# task label is only set when the tool is actually about to run (before its
# "Using ..." announce), so nothing is written or imported at the card stage.
# The HUD's own "Working now" strip still carries the source from begin_work
# and the server's scrubbed detail ("Waiting for your OK: ...").
import types  # noqa: E402

gate = types.ModuleType("jarvis_gate")
gate.pending = lambda: [{"id": "card-1", "notice": {"title": "Atlas wants to merge PR #2191"}}]
old_gate = sys.modules.get("jarvis_gate")
sys.modules["jarvis_gate"] = gate
try:
    E.set_activity("idle")
    E.set_activity("working", "Waiting for your OK: Atlas wants to merge PR #2191")
    got = [i for i in TC.now_items() if i.get("kind") in ("answer", "approval")]
    check("a card with no task or source stays one item (the generic line stays off)",
          len(got) == 1 and got[0]["kind"] == "approval", got)

    E.set_activity("idle")
    E.begin_work("conv-phone-00000001", "phone")
    E.set_work_task("GitHub: merging pull request #2191")
    E.set_activity("working", "Waiting for your OK: Atlas wants to merge PR #2191")
    got = [i for i in TC.now_items() if i.get("kind") in ("answer", "approval")]
    approval = [i for i in got if i["kind"] == "approval"]
    check("while a card waits it is the one item - no generic line beside it",
          len(got) == 1 and approval, got)
    check("... and its title is the gate's safe title",
          approval and "Atlas wants to merge PR #2191" in approval[0]["title"], approval)
    check("... and the waiting card carries no conversation source of its own",
          approval and "conversation_id" not in approval[0]
          and "device" not in approval[0], approval)

    # A tool that has run 3 s or more belongs to the turn too: its "Running:
    # ..." item can lead back to the conversation. A download beside it does
    # not belong to the turn and gets no source.
    with TC.busy("tool", "Running: GitHub research", after=0.0), \
            TC.busy("download", "Downloading a model", after=0.0):
        got = TC.now_items()
    tool = [i for i in got if i.get("kind") == "tool"]
    download = [i for i in got if i.get("kind") == "download"]
    check("a turn's running tool carries the turn's conversation and phone",
          tool and tool[0].get("conversation_id") == "conv-phone-00000001"
          and tool[0].get("device") == "phone", tool)
    check("a download running beside it does NOT claim the turn's conversation",
          download and "conversation_id" not in download[0]
          and "device" not in download[0], download)
    E.set_activity("idle")
    got = TC.now_items()
    check("... and none of that source survives the idle that follows",
          all("conversation_id" not in i and "device" not in i for i in got), got)
finally:
    if old_gate is None:
        sys.modules.pop("jarvis_gate", None)
    else:
        sys.modules["jarvis_gate"] = old_gate
    E.set_activity("idle")

print(f"{PASSED} passed, {FAILED} failed")
sys.exit(1 if FAILED else 0)
