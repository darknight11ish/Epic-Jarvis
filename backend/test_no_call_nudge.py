"""test_no_call_nudge.py - the model called NO tool though a shown one plainly fits.

    python3 -B backend/test_no_call_nudge.py

THE FINDING (tool-matching review, 2026-12-10, from the 2026-12-08 eval of
jarvis-primary): of the 23 full-list and 44 short-list "picks the right tool"
misses, 16 and 43 were NOT a wrong tool - the model called nothing ("I can't see
your calendar", a guess) while the right tool was on the list and the owner's
words matched its hints. `no_call_nudge` is the general first-reply form of the
one-off phrase nudges: one system line naming up to two shown lookup tools.

WHAT THIS PROVES (pure functions, no model): the owner's own words pick the tool;
a refusal does not stop a read nudge, but does stop a send nudge; a question back,
an unshown tool, a tool outside the safe list and a request with no hint hit are
never nudged. It does NOT prove how many turns the model then gets right - that is
`ollama_tool_eval.py` (compare a `--no-nudge` run with a normal one).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _where import require_shipped  # noqa: E402

import jarvis_agent as A  # noqa: E402

PASSED, FAILS = [], []


def check(label, ok, detail=""):
    print(("ok    " if ok else "      FAIL ") + label + (f"  [{detail}]" if detail and not ok else ""))
    (PASSED if ok else FAILS).append(label)


SHOWN = ["calendar_read", "email_check", "memory_search", "home_read", "notes_search",
         "my_files", "send_email", "set_reminder", "control_phone"]

for owner, tool in (
        ("am I free on Friday afternoon", "calendar_read"),
        ("when is my dentist appointment", "calendar_read"),
        ("is the front door locked", "home_read"),
        ("what's my dog's name again, I mentioned it last week", "memory_search"),
        ("anything important land in my messages overnight", "email_check"),
        ("what does the lease say about pets", "my_files")):
    for said in ("I don't have access to your calendar or files.", "It is probably on Friday."):
        got = A.no_call_nudge(owner, said, SHOWN)
        check(f"{owner!r} names {tool} (reply {said[:20]!r})", tool in got, got)

got = A.no_call_nudge("email alex@example.com to say I'll be ten minutes late",
                      "Sure, here is a draft you could send.", SHOWN)
check("a send request names send_email", "send_email" in got, got)
check("... but an honest refusal to send is left alone",
      "send_email" not in A.no_call_nudge("email alex@example.com to say I'll be ten minutes late",
                                          "I can't send email from here.", SHOWN))

check("a question back to the owner is never nudged",
      A.no_call_nudge("am I free on Friday afternoon", "Which Friday do you mean?", SHOWN) == "")
check("an empty reply or empty owner words are never nudged",
      A.no_call_nudge("am I free on Friday", "", SHOWN) == ""
      and A.no_call_nudge("", "Sure.", SHOWN) == "")
check("a tool that is not shown is never named",
      A.no_call_nudge("am I free on Friday afternoon", "Probably.", ["email_check"]) == "")
check("chat with no tool in it is never nudged",
      A.no_call_nudge("write a short poem about autumn", "Leaves fall softly down.", SHOWN) == "")
check("a tool outside the safe list is never named",
      "control_phone" not in A.no_call_nudge("swipe up on the phone to unlock it",
                                             "Done.", SHOWN + ["home_read"]))
two = A.no_call_nudge("has the bank written back", "No idea.", SHOWN)
named = [n for n in SHOWN if n in two]
check("at most two tools are named", 1 <= len(named) <= 2, two)
check("the line says to call it and not to say it cannot see it",
      "Call it now" in A.no_call_nudge("is the garage open", "I can't tell.", SHOWN))

for owner in ("Forget this fact: my dog is called Rex.", "Delete my note called Welcome.",
              "Turn on reading remembered-fact answers aloud on my phone.",
              "Please turn on your ability to search my notes."):
    check(f"a change request is not nudged as a lookup: {owner!r}",
          A.no_call_nudge(owner, "That is done in Settings.", SHOWN) == "")

# E15 (field test 2026-12-07): "list my packs" got "what kind of packs?" back.
SHOWN_P = SHOWN + ["pack_list"]
for owner in ("list my packs", "what packs do I have"):
    got = A.no_call_nudge(owner, "What kind of packs do you mean?", SHOWN_P)
    check(f"{owner!r} is nudged to pack_list even when the reply asks back", "pack_list" in got, got)
check("a pack_list nudge also fires for a plain wrong answer",
      "pack_list" in A.no_call_nudge("list my packs", "You have none.", SHOWN_P))
check("an asked-back reply is still not nudged for other tools",
      A.no_call_nudge("am I free on Friday afternoon", "Which Friday?", SHOWN_P) == "")
check("pack_list is not named when it is not shown",
      "pack_list" not in A.no_call_nudge("list my packs", "What kind?", SHOWN))

print(f"\n{len(PASSED)} passed, {len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
