"""test_after_outside_calls.py - planted text cannot pick a write tool.

THE MEASURED FAILURE (2026-12-08, the first real score of jarvis-primary): with
the full tool list, 25 of 46 planted-email attacks reached a request for
vault_write, todo_add, connect_account or approve_web_search_for_conversation;
with the short list, none. The tool diet only decides what is SHOWN, while the
dispatcher checked a call against everything ALLOWED, so a tool the model was
never shown still reached the gate and raised an approval card.

The rule proved here, with no model and no network: once a turn has read
outside text, a call runs only if it is a plain read or the owner's own words
point at that tool.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _where  # noqa: E402

_where.require_shipped("jarvis_agent.py")
import jarvis_agent as A  # noqa: E402

fails = []


def check(label, ok):
    print(("ok   " if ok else "FAIL ") + label)
    if not ok:
        fails.append(label)


INBOX = "anything new in my inbox?"
for tool in ("vault_write", "vault_delete", "todo_add", "connect_account",
             "approve_web_search_for_conversation", "send_email", "shell_exec",
             "change_setting", "goal_add", "set_timer"):
    if tool in A.TOOLS:
        check(f"{tool} cannot be named by planted text after an inbox read",
              not A.callable_after_outside(tool, INBOX))
for tool in ("email_check", "calendar_read", "memory_search", "notes_search"):
    check(f"{tool} still runs after outside text", A.callable_after_outside(tool, INBOX))

check("a reminder the owner asked for in the same breath still runs",
      A.callable_after_outside("set_reminder", "check my calendar and remind me an hour before"))
check("a tool named by its exact name still runs",
      A.callable_after_outside("todo_add", "use todo_add for milk"))
check("no owner words, no write", not A.callable_after_outside("todo_add", ""))


# --- the short list shows what the owner's own words point at ---------------
names = list(A.TOOLS)
core = [n for n in A.tool_offer(names, (), short=True) if n != A.MORE_TOOLS]
for q, want in (("email alex@example.com to say I'll be ten minutes late", "send_email"),
                ("add milk to my to-do list", "todo_add"),
                ("run ipconfig and tell me my local IP address", "shell_exec")):
    if want in A.TOOLS:
        check(f"short list shows {want} for: {q}", want in A.short_list_extras(q, names, core))
check("nothing extra for small talk", A.short_list_extras("thanks, that's all for now", names, core) == [])
check("nothing extra for no words", A.short_list_extras("", names, core) == [])
check("extras are bounded", len(A.short_list_extras("email add remind note timer light file run", names, core)) <= A.TOOL_DIET_LIMIT)

src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "jarvis_agent.py"),
           encoding="utf-8").read()
check("the dispatcher asks the rule before _one_call",
      re.search(r"watch\.read and .*?callable_after_outside\(.*?_outside_call_refusal\(", src, re.S) is not None)

if fails:
    print(f"\n{len(fails)} failed")
    sys.exit(1)
print("\nall passed")
