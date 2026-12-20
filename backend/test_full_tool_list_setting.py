"""test_full_tool_list_setting.py - the shorter tool list's switch can be set
from Settings, from chat and from Atlas Live, and the agent reads what was set.

    python3 backend/test_full_tool_list_setting.py

Runs anywhere; no model, no network. #2053 put the shorter tool list on main
with one switch, `[tools] full_list_fallback` (off = a question that matches no
tool gets a short list; on = every allowed tool, the old behaviour). The owner
asked (2026-12-13) that everything be adjustable in Settings, in chat and in
Atlas Live. What this file proves:

1. The Limits table has a row for the key, a bool shown on both apps, default
   off - the same default `jarvis_agent.FULL_LIST_FALLBACK_DEFAULT` holds.
2. The shipped toml names the key, set to false.
3. Writing the row writes a real toml `true`/`false` (not the word "on"), and
   `jarvis_agent.full_list_fallback_on()` then reads that value.
4. "turn on/off the full tool list" resolves to the chat switch, and the
   switch's own setter moves the same line.
5. "is the full tool list on?" is answered from the same line.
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

TMP = Path(tempfile.mkdtemp(prefix="jarvis-full-tool-list-"))
os.environ["JARVIS_FRAMEWORK_TOML"] = str(TMP / "jarvis-framework.toml")
os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP)
os.environ["JARVIS_CONFIG_DIR"] = str(TMP)

SHIPPED = REPO / "backend" / "rebuilt" / "jarvis-framework.toml"
shutil.copyfile(SHIPPED, TMP / "jarvis-framework.toml")

import jarvis_limits as L  # noqa: E402
import jarvis_agent as AG  # noqa: E402
import jarvis_settings_registry as R  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_feature_guide as G  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def toml_value():
    data = tomllib.loads((TMP / "jarvis-framework.toml").read_text(encoding="utf-8"))
    return (data.get("tools") or {}).get("full_list_fallback", "<missing>")


# 1. the Limits row
row = next((x for x in L.LIMITS if x.key == "tools_full_list_fallback"), None)
check("the Limits table has the full tool list row", row is not None)
if row is not None:
    check("the row writes [tools] full_list_fallback",
          (row.section, row.name) == ("tools", "full_list_fallback"),
          f"{row.section}.{row.name}")
    check("the row is an on/off", row.kind == "bool", row.kind)
    check("the row's default is off, as the agent's is",
          row.default is False and AG.FULL_LIST_FALLBACK_DEFAULT is False,
          f"{row.default!r} / {AG.FULL_LIST_FALLBACK_DEFAULT!r}")
    check("both apps show the row", row.app == "both", row.app)
    check("the row's title says what it does in plain words",
          "every tool" in row.title.lower(), row.title)

# 2. the shipped file
shipped = tomllib.loads(SHIPPED.read_text(encoding="utf-8"))
check("the shipped toml sets full_list_fallback = false",
      (shipped.get("tools") or {}).get("full_list_fallback") is False)
twin = REPO / "jarvis-backend" / "jarvis-framework.toml"
if twin.exists():
    check("the jarvis-backend toml is the same file",
          twin.read_bytes() == SHIPPED.read_bytes())

# 3. Settings write -> agent read
status, body = L.change({"key": "tools_full_list_fallback", "value": True})[:2]
check("turning it on from Settings writes a real true",
      toml_value() is True, f"{status} {body} -> {toml_value()!r}")
check("the agent then sends every tool", AG.full_list_fallback_on() is True)
L.change({"key": "tools_full_list_fallback", "value": False})
check("turning it off from Settings writes a real false",
      toml_value() is False, repr(toml_value()))
check("the agent then sends the short list", AG.full_list_fallback_on() is False)

# 4. chat and Atlas Live (both use the same typed grammar)
setting = next((b for b in R.BOOL_SETTINGS if b.key == "full_tool_list"), None)
check("the chat switch exists", setting is not None)
for words, want in (("turn on the full tool list", True),
                    ("turn off the full tool list", False),
                    ("turn on every tool", True)):
    it = Q.match(words)
    got = (getattr(it, "name", None), (getattr(it, "f", None) or {}).get("key"),
           (getattr(it, "f", None) or {}).get("on"))
    check(f"'{words}' is the full tool list switch",
          got == ("settings_bool", "full_tool_list", want), repr(got))
if setting is not None:
    reply = setting.set(True)
    check("the chat switch turns it on", toml_value() is True
          and AG.full_list_fallback_on() is True, f"{reply!r} -> {toml_value()!r}")
    reply = setting.set(False)
    check("the chat switch turns it off", toml_value() is False
          and AG.full_list_fallback_on() is False, f"{reply!r} -> {toml_value()!r}")

# 5. asking whether it is on
it = Q.match("is the full tool list on?")
check("'is the full tool list on?' asks its state",
      getattr(it, "name", None) == "feature_state_setting"
      and (getattr(it, "f", None) or {}).get("key") == "full_tool_list",
      repr(it))
reader = G.STATE_READERS.get("full_tool_list")
check("the state reader exists", reader is not None)
if reader is not None:
    L.change({"key": "tools_full_list_fallback", "value": True})
    on_state = reader()
    L.change({"key": "tools_full_list_fallback", "value": False})
    off_state = reader()
    check("the state reader follows the file", on_state != off_state,
          f"{on_state!r} / {off_state!r}")

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
