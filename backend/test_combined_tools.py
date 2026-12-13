"""One tool shown in place of several: `skills_and_plugins` (2026-12-12).

    python -B backend/test_combined_tools.py

THE OWNER'S CHOICE (the tool cleanup of 2026-12-12, "Both, with tests"): fewer,
clearer tools in front of the model, and the old tool names keep working.

The four skill-pack tools (pack_list, pack_inspect, pack_install, pack_remove)
and the two plugin tools (plugin_list, plugin_switch) are now shown to the
model as ONE tool, `skills_and_plugins`, whose `do` argument names the job.
A call to it is rewritten into the member tool's own call before anything is
judged or run, so every card, refusal and limit is still the member's own.

WHAT IS PROVED HERE, each a different way the change could lie:

  * THE MODEL IS SHOWN THE RIGHT TOOL. While the combined tool is allowed, its
    six members are left off the shown list - and the combined tool is allowed
    exactly when at least one member is.
  * THE OLD NAMES STILL WORK. A member called by name is still allowed and
    still runs (the shown list is not the allowed list).
  * EVERY `do` REACHES THE RIGHT MEMBER, with its arguments renamed and the
    fixed ones (plugin_on / plugin_off) added.
  * A SWITCHED-OFF PART IS REFUSED, never reached, and nothing runs. A bad
    `do`, bad JSON or a non-object is refused the same way.
  * THE COMBINED TOOL NEVER RUNS ITSELF: its prepare and execute raise, so a
    path that skipped the rewrite cannot act; and it is never a plan step.
  * END TO END: a call through the real `_one_call` lists the plugins and
    turns one off exactly as plugin_list / plugin_switch would.

No model runs, no network, no real approval card. The plugin folder is a
throwaway one for the whole run.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent

TMP = Path(tempfile.mkdtemp(prefix="jarvis-combined-tools-"))
CFG = TMP / "config"
CFG.mkdir(parents=True, exist_ok=True)
os.environ["OPENJARVIS_CONFIG_DIR"] = str(CFG)
os.environ["JARVIS_CONFIG_DIR"] = str(CFG)
os.environ["JARVIS_LOG_DIR"] = str(TMP / "logs")
os.environ.pop("JARVIS_FRAMEWORK_TOML", None)

sys.path.insert(0, str(HERE))
sys.path.append(str(HERE / "rebuilt"))
sys.path.append(str(HERE.parent / "jarvis-backend"))

import jarvis_agent as AG  # noqa: E402
import jarvis_plugins  # noqa: E402

FAILED, PASSED = [], []
COMBO = "skills_and_plugins"
MEMBERS = ("pack_list", "pack_inspect", "pack_install", "pack_remove",
           "plugin_list", "plugin_switch")


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok    " if cond else "FAIL  ") + name
          + (("\n      " + str(detail)) if (detail and not cond) else ""))


def call(name, args):
    return {"id": "1", "function": {"name": name, "arguments": json.dumps(args)}}


def expanded(args, names=None):
    names = list(names) if names is not None else list(MEMBERS) + [COMBO]
    got, problem = AG.expand_combined_call(call(COMBO, args), names)
    if got is None:
        return None, None, problem
    fn = got["function"]
    return fn["name"], json.loads(fn["arguments"]), problem


# --------------------------------------------------------------------------
#   1. what the model is shown
# --------------------------------------------------------------------------

def t_the_combined_tool_is_real_and_stands_for_exactly_six():
    check("skills_and_plugins is a real tool", COMBO in AG.TOOLS)
    check("its members are the four pack tools and the two plugin tools",
          tuple(AG.combined_members(COMBO)) == MEMBERS
          or set(AG.combined_members(COMBO)) == set(MEMBERS),
          AG.combined_members(COMBO))
    check("every member is still a real tool", all(m in AG.TOOLS for m in MEMBERS))
    schema = AG.TOOLS[COMBO].schema()["function"]
    enum = schema["parameters"]["properties"]["do"]["enum"]
    check("`do` lists every job and only those",
          enum == list(AG.COMBINED_TOOLS[COMBO]), enum)
    check("`do` is required", schema["parameters"]["required"] == ["do"])
    check("its text is shorter than the six it replaces, together",
          AG.estimate_tokens(AG.TOOLS[COMBO].schema())
          < sum(AG.estimate_tokens(AG.TOOLS[m].schema()) for m in MEMBERS))


def t_offered_exactly_when_a_member_is():
    on = AG.offered_tools({"calculator", "pack_list"})
    check("one member on: the combined tool is allowed", COMBO in on, on)
    check("... and the member itself is still allowed", "pack_list" in on, on)
    off = AG.offered_tools({"calculator"})
    check("no member on: the combined tool is not allowed", COMBO not in off, off)
    alone = AG.offered_tools({"calculator", COMBO})
    check("naming the combined tool alone in settings allows nothing",
          COMBO not in alone, alone)


def t_the_shown_list_hides_the_members_only_while_the_combined_tool_is_there():
    allowed = ["calculator", "pack_list", "plugin_switch", COMBO]
    shown = AG.shown_tool_names(allowed)
    check("members are left off the shown list", shown == ["calculator", COMBO], shown)
    check("tool_offer (short list off) shows the combined tool, not the members",
          AG.tool_offer(allowed, short=False) == ["calculator", COMBO],
          AG.tool_offer(allowed, short=False))
    without = AG.shown_tool_names(["calculator", "pack_list"])
    check("without the combined tool allowed, a member is shown as before",
          without == ["calculator", "pack_list"], without)
    check("the exam's reach puts the members back, for judging",
          set(AG.expand_shown(shown)) >= {"pack_list", "plugin_switch"},
          AG.expand_shown(shown))


def t_the_combined_tool_shares_its_members_group_and_hints():
    homes = [g for g, _w, members in AG.TOOL_GROUPS if COMBO in members]
    member_homes = {g for g, _w, members in AG.TOOL_GROUPS
                    for m in MEMBERS if m in members}
    check("it has exactly one short-list group", len(homes) == 1, homes)
    check("... the same group as its members", set(homes) == member_homes,
          (homes, member_homes))
    hints = set(AG.TOOL_HINTS.get(COMBO, ()))
    want = {rx for m in MEMBERS for rx in AG.TOOL_HINTS.get(m, ())}
    check("its hints are every member's hints", hints == want and hints,
          sorted(want - hints))


# --------------------------------------------------------------------------
#   2. the rewrite
# --------------------------------------------------------------------------

def t_every_do_reaches_the_right_member():
    cases = [
        ({"do": "list_packs"}, "pack_list", {}),
        ({"do": "inspect_pack", "source": "C:/packs/a.zip"}, "pack_inspect",
         {"source": "C:/packs/a.zip"}),
        ({"do": "install_pack", "source": "C:/packs/a.zip"}, "pack_install",
         {"source": "C:/packs/a.zip"}),
        ({"do": "remove_pack", "name": "tidy-notes"}, "pack_remove",
         {"name": "tidy-notes"}),
        ({"do": "list_plugins"}, "plugin_list", {}),
        ({"do": "plugin_on", "name": "news"}, "plugin_switch",
         {"plugin": "news", "action": "on"}),
        ({"do": "plugin_off", "name": "news"}, "plugin_switch",
         {"plugin": "news", "action": "off"}),
    ]
    for args, member, margs in cases:
        name, got, problem = expanded(args)
        check(f"{args['do']} -> {member} {margs}",
              problem is None and name == member and got == margs,
              (name, got, problem))
    name, got, _p = expanded({"do": "LIST_PLUGINS"})
    check("`do` is read case-blind", name == "plugin_list", name)
    name, got, _p = expanded({"do": "list_packs", "name": "x", "source": "y"})
    check("an argument the member does not take is dropped, not passed on",
          name == "pack_list" and got == {}, got)


def t_a_bad_call_is_refused_and_nothing_runs():
    for label, args in (("no do", {}), ("an unknown do", {"do": "delete_everything"})):
        name, _g, problem = expanded(args)
        check(f"{label}: refused with the list of jobs",
              name is None and problem and "list_packs" in problem
              and "Nothing ran" in problem, problem)
    got, problem = AG.expand_combined_call(
        {"id": "1", "function": {"name": COMBO, "arguments": "{not json"}},
        list(MEMBERS) + [COMBO])
    check("bad JSON: refused", got is None and "JSON" in (problem or ""), problem)
    got, problem = AG.expand_combined_call(
        {"id": "1", "function": {"name": COMBO, "arguments": "[1, 2]"}},
        list(MEMBERS) + [COMBO])
    check("not an object: refused", got is None and "object" in (problem or ""), problem)


def t_a_switched_off_part_is_refused_never_reached():
    names = ["pack_list", COMBO]                  # plugin_switch is off
    name, _g, problem = expanded({"do": "plugin_off", "name": "news"}, names)
    check("a job whose own tool is off is refused",
          name is None and "switched off" in (problem or "")
          and "Nothing ran" in problem, problem)
    name, got, problem = expanded({"do": "list_packs"}, names)
    check("... while a job whose tool is on still works",
          name == "pack_list" and problem is None, (name, problem))


def t_any_other_call_passes_through_untouched():
    plain = call("calculator", {"expression": "1+1"})
    got, problem = AG.expand_combined_call(plain, ["calculator"])
    check("a plain tool's call is returned as it was", got is plain and problem is None)
    combo = call(COMBO, {"do": "list_packs"})
    got, problem = AG.expand_combined_call(combo, ["calculator"])
    check("a combined call the turn does not allow is left for check_call to refuse",
          got is combo and problem is None)


def t_the_combined_tool_never_runs_itself():
    tool = AG.TOOLS[COMBO]
    for label, fn in (("prepare", lambda: tool.prepare({"do": "list_packs"})),
                      ("execute", lambda: tool.execute({"do": "list_packs"}, None))):
        try:
            fn()
            ran = True
        except ValueError:
            ran = False
        check(f"its {label} refuses rather than acts", not ran)
    check("it is never a plan step", AG._plan_step_excluded(COMBO))


# --------------------------------------------------------------------------
#   3. end to end, through the real _one_call
# --------------------------------------------------------------------------

class Out:
    gone = False

    def __init__(self):
        self.statuses = []

    def set_status(self, status):
        self.statuses.append(status)

    def card_answered(self, verdict):
        return None


class Verdict:
    def __init__(self, allowed=True):
        self.allowed, self.tier = allowed, "ask"
        self.outcome = "approved" if allowed else "denied"
        self.action, self.request_id = None, None
        self.reason = "tier is ask"


class Gate:
    def __init__(self):
        self.calls = []

    def __call__(self, action, detail, prompt):
        self.calls.append(action)
        return Verdict(True)


def drive(args, names):
    gate, convo, steps = Gate(), [], []
    AG._one_call(call(COMBO, args), list(names), convo, steps, gate, None, Out(),
                 lambda *a, **k: None, watch=AG._TurnWatch())
    return gate, convo, steps


def t_end_to_end_list_and_turn_off_a_plugin():
    folder = TMP / "box" / "jarvis_plugins"
    (folder / "news").mkdir(parents=True, exist_ok=True)
    (folder / "news" / "plugin.json").write_text(json.dumps(
        {"name": "news", "module": "_combo_news", "install": "handler",
         "stack_order": 1, "summary": "the news module"}), encoding="utf-8")
    (folder.parent / "_combo_news.py").write_text(
        "def install(handler_cls, *, origin_ok, token_ok, read_body):\n"
        "    return 'on'\n", encoding="utf-8")
    sys.path.insert(0, str(folder.parent))
    saved = os.environ.get("JARVIS_PLUGINS_DIR")
    os.environ["JARVIS_PLUGINS_DIR"] = str(folder)
    jarvis_plugins._reset_for_tests()
    try:
        class Handler:
            pass
        jarvis_plugins.install(Handler, origin_ok=lambda r: True,
                               token_ok=lambda r: True, read_body=lambda r: b"{}")
        names = list(MEMBERS) + [COMBO]
        gate, convo, _steps = drive({"do": "list_plugins"}, names)
        text = convo[-1]["content"] if convo else ""
        check("list_plugins answers with the plugin list", "news" in text, text[:300])
        check("... and raises no card", gate.calls == [], gate.calls)
        gate, convo, _steps = drive({"do": "plugin_off", "name": "news"}, names)
        check("plugin_off writes the one marker file",
              (folder / "news" / "disabled").is_file(), convo[-1:] if convo else convo)
        check("... with no card, as plugin_switch off always has", gate.calls == [],
              gate.calls)
        gate, convo, _steps = drive({"do": "plugin_off", "name": "news"},
                                    ["pack_list", COMBO])
        result = convo[-1]["content"] if convo else ""
        check("with plugin_switch off, the same call is refused and runs nothing",
              "switched off" in result and gate.calls == [], result[:300])
    finally:
        if saved is None:
            os.environ.pop("JARVIS_PLUGINS_DIR", None)
        else:
            os.environ["JARVIS_PLUGINS_DIR"] = saved
        jarvis_plugins._reset_for_tests()


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:
                FAILED.append(name)
                print(f"FAIL {name} raised")
                traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    shutil.rmtree(TMP, ignore_errors=True)
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
