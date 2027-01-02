"""Atlas knows which tools are off, and says so truthfully, 2027-01-02.

    python3 test_off_tools_known.py

The model was told a tool was off only when a message matched one of about 30
patterns, and "is web search on?" read the tool list alone, so it said "on"
while the Web search switch was off.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_agent.py", "jarvis_quick.py")
import jarvis_agent as AG  # noqa: E402
import jarvis_asks_first as AF  # noqa: E402
import jarvis_quick as Q  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"   got: {detail}" if detail and not cond else ""))


def listed(names, why=""):
    AF.tools_enabled_read = lambda *a, **k: {"names": set(names), "why": why, "path": None}


def said(text):
    i = Q.match(text)
    return Q.run(i, None, 1_800_000_000.0).reply if i else None


listed({"calculator", "web_search"})
hint = getattr(AG, "_off_list_hint", lambda *a, **k: "")
got = hint("can you rename that file for me?", {"calculator"})
check("a \"can you\" question is told what is off",
      "switched off" in got and "file" in got.lower(), got)
check("...and a tool that is on is not in the list", "calculator" not in got.lower(), got)
check("an ordinary question adds nothing", hint("what is the capital of France?", {"calculator"}) == "")
listed({"calculator", "web_search", "send_text_message"})
got = hint("can you look something up?", {"calculator"}, raw={"calculator", "web_search", "send_text_message"})
check("a tool held by its own switch is not sent to What asks first",
      "web search" not in got.lower() and "send text" not in got.lower(), got)
AG._web_search_switched_off = lambda: True
got = said("is web search on?")
check("a held-back tool is not answered with \"turn on\"",
      got is not None and "Say \"turn on" not in got and "Web search" in got, got)
AG._web_search_switched_off = lambda: False
listed(set(), why="could not be read")
check("an unreadable list adds nothing", hint("can you rename that file?", {"calculator"}) == "")
check("...and is not reported as every tool off",
      "can't tell" in (said("which tools are off?") or ""), said("which tools are off?"))

listed({"calculator", "web_search"})
AG._web_search_switched_off = lambda: True
got = said("is web search on?")
check("web search switched off by its own switch reads as off",
      got is not None and "switched on right now" not in got and "off" in got.lower(), got)
got = said("which tools are off?")
check("...and is in the off list", got is not None and "web search" in got.lower(), got)
AG._web_search_switched_off = lambda: False
got = said("is web search on?")
check("switched on, it still says on", got is not None and "on right now" in got, got)

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
if FAILED:
    print("failed: " + ", ".join(FAILED))
sys.exit(1 if FAILED else 0)
