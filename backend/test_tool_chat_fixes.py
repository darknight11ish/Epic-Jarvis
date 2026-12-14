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

print("\n%d passed, %d failed" % (PASSED, FAILED))
sys.exit(1 if FAILED else 0)
