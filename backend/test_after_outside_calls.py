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
for q, want in (("email Alex about Friday", True), ("email my landlord that the boiler is broken", True),
                ("check my email", False), ("any new email?", False), (INBOX, False)):
    check(f"send_email after outside text for {q!r}: {want}", A.callable_after_outside("send_email", q) is want)

check("a web search the owner asked to find still runs", A.callable_after_outside("web_search", "find walking boots"))
check("a plain inbox question does not unlock a web search", not A.callable_after_outside("web_search", INBOX))
check("reading the owner's own memory is not outside text", not A._read_outside_text(type("W", (), {"read": {"memory_search": 1}})()))
check("reading the inbox is", A._read_outside_text(type("W", (), {"read": {"email_check": 1}})()))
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

check("the first layer is on in a shipped build", A.AFTER_OUTSIDE_FILTER is True)
# The whole turn (planted text asks for a note write and a shell command) is
# proved in test_injection_cases.py: t_the_first_layer_refuses_a_write_planted_text_asked_for.

if fails:
    print(f"\n{len(fails)} failed")
    sys.exit(1)
print("\nall passed")
