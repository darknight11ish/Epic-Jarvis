"""test_tool_nudges.py - steadier tool picking, and the one line that says a
switched-off tool might have helped (the owner, 2026-12-27).

    python3 backend/test_tool_nudges.py

Runs anywhere; no model, no network.
"""
import os
import shutil
import sys
import tempfile
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
os.environ.setdefault("JARVIS_TEST_UNSEALED_FIXTURES", "1")
require_shipped("jarvis_limits.py", "jarvis_framework.py", "jarvis_agent.py",
                "jarvis_settings_registry.py", "jarvis_quick.py",
                "jarvis_feature_guide.py")
sys.path.append(str(HERE / "rebuilt"))

TMP = Path(tempfile.mkdtemp(prefix="jarvis-tool-nudges-"))
os.environ["JARVIS_FRAMEWORK_TOML"] = str(TMP / "jarvis-framework.toml")
os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP)
os.environ["JARVIS_CONFIG_DIR"] = str(TMP)

SHIPPED = REPO / "backend" / "rebuilt" / "jarvis-framework.toml"
shutil.copyfile(SHIPPED, TMP / "jarvis-framework.toml")

import jarvis_limits as L  # noqa: E402
import jarvis_agent as AG  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_feature_guide as G  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


shipped = tomllib.loads(SHIPPED.read_text(encoding="utf-8"))["tools"]
ON = ["web_search", "set_reminder", "todo_add", "calculator", "read_page_cache"]

# --- the two switches -------------------------------------------------------
for key, name in (("steady_tool_picking", "steady_picking"),
                  ("say_missed_tool", "say_missed_tool")):
    row = L.find(key)
    check(f"{key}: a row, on by default, on both apps",
          row is not None and row.default is True and row.app == "both"
          and (row.section, row.name) == ("tools", name) and row.loosening == "none")
    check(f"{key}: the shipped file has it on", shipped.get(name) is True)
    check(f"{key}: its state can be asked about", G.STATE_READERS.get(key) is not None)
for words, key, want in (("turn off steadier tool picking", "steady_tool_picking", False),
                         ("turn on missed tool hints", "say_missed_tool", True)):
    it = Q.match(words)
    got = (getattr(it, "name", None), (getattr(it, "f", None) or {}).get("key"),
           (getattr(it, "f", None) or {}).get("on"))
    check(f"'{words}' moves its switch", got == ("settings_bool", key, want), got)

# --- steadier tool picking ---------------------------------------------------
names = ["set_reminder", "web_search", "calculator"]


def body_temp(question, steps=(), temperature=0.7):
    body = {} if temperature is None else {"temperature": temperature}
    AG._steady_for_picking(body, question, names, list(steps))
    return body.get("temperature")


ask = "remind me to call mom at 5"
check("a request for a tool is picked at a low temperature", body_temp(ask) == AG.STEADY_TEMPERATURE)
check("a lower temperature the owner chose is kept", body_temp(ask, temperature=0.0) == 0.0)
check("no temperature set: the low one is used", body_temp(ask, temperature=None) == AG.STEADY_TEMPERATURE)
check("small talk keeps the owner's temperature", body_temp("good night") == 0.7)
check("creative writing keeps it too", body_temp("search for ideas and write me a poem") == 0.7)
check("once a tool has run it is the owner's again",
      body_temp(ask, steps=[{"tool": "set_reminder", "ran": True, "ok": True}]) == 0.7)
L.change({"key": "steady_tool_picking", "value": False})
check("switched off, nothing changes", body_temp(ask) == 0.7)
L.change({"key": "steady_tool_picking", "value": True})


# --- the switched-off tool line ----------------------------------------------
def line(words, **kw):
    AG._MISSED_SAID.clear()
    return AG._missed_tool_line(words, kw.pop("steps", []), kw.pop("enabled", ON), **kw)


for words, tool in (("read my latest emails", "email_check"),
                    ("turn off the bedroom lights", "home_control"),
                    ("check the status of my pull request", "github_list"),
                    ("is the garage door open?", "home_read"),
                    ("search my notes for the wifi password", "notes_search")):
    got = line(words)
    check(f"'{words}' names the switched-off tool",
          "switched off" in got and "I will not turn it on myself" in got, got)
for words in ("email is annoying", "my light is bright", "write me a poem about rain",
              "tell me a joke", "make a list of names for my cat", "help me plan my week",
              "open the door for me metaphorically", "why is the sky blue"):
    check(f"'{words}' says nothing", line(words) == "", line(words))
check("said once a day for one tool",
      (AG._MISSED_SAID.clear() or True)
      and AG._missed_tool_line("read my emails", [], ON, today="d1") != ""
      and AG._missed_tool_line("check my inbox", [], ON, today="d1") == ""
      and AG._missed_tool_line("check my inbox", [], ON, today="d2") != "")
check("nothing when the tool is on", line("read my emails", enabled=ON + ["email_check"]) == "")
check("nothing when a tool already ran",
      line("read my emails", steps=[{"tool": "web_search", "ran": True, "ok": True}]) == "")
check("nothing when a switch line was already said",
      line("read my emails", said=["(The email tool is switched off on this PC)"]) == "")
check("nothing when the caller cannot say what is on", line("read my emails", enabled=None) == "")
L.change({"key": "say_missed_tool", "value": False})
check("switched off, never said", line("read my emails") == "")
L.change({"key": "say_missed_tool", "value": True})

# --- every tool named is a real tool -----------------------------------------
bad = [t for _rx, tools, named in AG._MISSED_ASKS for t in (*tools, named) if t not in AG.TOOLS]
check("the line only names real tools", not bad, bad)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
