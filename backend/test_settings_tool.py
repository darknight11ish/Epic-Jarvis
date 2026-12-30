"""test_settings_tool.py - the model-facing settings tool (2026-10-13).

    python3 backend/test_settings_tool.py

WHY THIS SUITE EXISTS. "Atlas can change all settings if I ask" was false. A
settings request reached a setting only when the sentence fitted the fixed
phrase grammar in jarvis_quick.py, checked BEFORE the model ran, and
jarvis_agent.TOOLS had no settings tool at all - so a sentence that missed the
grammar was answered by the model, which could not change anything and was
never told so. The failure looked like success
(`.dsh-scratch/settings-reachability-audit.md`).

`change_setting` is the other half: a tool the model can call, so ANY wording
works. Its safety rests on ONE claim, and this suite tests that claim rather
than the code around it:

    the tool decides no tier, raises no card and applies no change of its own.
    It calls the SAME per-setting function a spoken sentence calls -
    `BoolSetting.set` in jarvis_settings_registry.py - and that function is
    what applies a cosmetic change at once and raises the setting's OWN card
    (its own risk text, its own Windows Hello rule, its own PC rule) for
    anything that loosens a rule, reads or reaches more, or touches privacy or
    how Atlas works.

That makes it a second ENTRANCE to the one guarded door, never a second door.
If the tests below pass and that sentence is true, the gate is not weakened.

WHAT IT CHECKS, IN PLAIN WORDS
  1. both entrances reach the SAME setter for the same setting - proven with a
     recording setter, so neither path can quietly grow its own copy;
  2. a change still waiting on its card is NOT reported as done, and `changed`
     is False - which is the failure that would make the tool look as though it
     had worked;
  3. a name it cannot resolve changes NOTHING and raises NO card; it answers in
     words. It never guesses, because changing a switch the owner did not name
     is worse than changing nothing;
  4. a turn shaped by outside text changes nothing at all, so a page or an
     email cannot talk the model into a setting change - STRICTER than the
     spoken path, never looser;
  5. it has no second path (the generic plan/execute route refuses) and its
     gate lookup name is an action jarvis_gate already knows, so no new gate
     action, no new tier and no new card wording is invented;
  6. every module function a setting's setter calls actually exists. The humour
     switch named `jarvis_manner.handle_post`, which has never existed - so
     "turn on humour", added by #360, raised AttributeError and could not work.
  7. THE HALF THE 2026-10-13 FIELD TEST TURNED ON: the tool is still OFFERED by
     the shipped settings file, the description that made the model actually
     call it is still an instruction rather than a note about the tool, and the
     tier rule behind it has not moved - the privacy actions still ask first,
     and the cosmetic setters still reach no gate at all.

No network, no model, no Windows, and nothing under the owner's real config
directory is read or written: every setter this suite reaches is a recording
stand-in. The two checks that must read a real file read the repository's own
copies (jarvis-backend/jarvis_gate.py, backend/rebuilt/jarvis-framework.toml).
"""
from __future__ import annotations

import ast
import importlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent

#: THIS SUITE MUST NOT LITTER THE TREE IT TESTS (measured 2026-10-13). One of
#: its own checks imports `jarvis_gate` from this repository's `jarvis-backend/`
#: copy (t_its_gate_action_already_exists, which appends that folder to
#: sys.path). Run WITHOUT `-B` - which is how tools/check_claims.py runs every
#: `test:` row, as a plain child process - that import wrote
#: `jarvis-backend/__pycache__/jarvis_gate.cpython-312.pyc`, and
#: `backend/test_base_matches_repo.py` fails on exactly that file ("no private,
#: generated or superseded file is in the base"). The damage is not visible in
#: the run that causes it: the pycache is written during ONE run and the base
#: check fails in the NEXT one, so `backend/test_claims.py` - which runs the
#: whole register, then runs it again to read its green line - went red the
#: moment a `test:` row named this suite (row F01 of docs/CLAIMS.tsv). A run
#: with `python -B`, which is how the briefs say to run a suite by hand, hides
#: it entirely. So bytecode writing is off for this whole process.
sys.dont_write_bytecode = True

#: Before ANY import of the backend: a temp config dir, so that nothing this
#: suite touches can reach the owner's own settings.
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-settings-tool-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
(_TMP / "config").mkdir(parents=True, exist_ok=True)
os.environ["JARVIS_FRAMEWORK_TOML"] = str(_TMP / "jarvis-framework.toml")
# THE RECEIPTS STORE NEEDS ITS OWN VARIABLE. Since R5 (2026-11-03)
# jarvis_receipts._config_dir() reads the two config-dir variables above FIRST,
# and only then the framework module's CONFIG_DIR - so this pin is no longer
# the only thing keeping a run at the owner's own desk out of his real
# receipts.db, but it is still the surest one: JARVIS_RECEIPTS_DB is read
# before all of them. The old reason for this line was the reverse order, and
# it cost 20 real change_setting rows in four minutes (measured 2026-11-03,
# before R5).
os.environ["JARVIS_RECEIPTS_DB"] = str(_TMP / "receipts.db")

sys.path.insert(0, str(HERE))
from _where import REPO, require_shipped  # noqa: E402

require_shipped("jarvis_agent.py", "jarvis_settings_registry.py", "jarvis_quick.py",
                "jarvis_reach.py")
if str(HERE / "rebuilt") not in sys.path:
    sys.path.append(str(HERE / "rebuilt"))

import jarvis_agent as AG  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_settings_registry as R  # noqa: E402
import test_rows_manifest as ROWS  # noqa: E402
import jarvis_settings_registry as _chat_card_R  # noqa: E402
# 2026-12-15: a setting change asked for in chat shows a card first (the
# owner's decision, decisions.d/2026-12-15-setting-change-cards.md). This suite
# checks what happens once that card is approved, so the card answers yes
# here; test_chat_change_card.py proves the card itself.
_chat_card_R.CHAT_CARD_GATE = lambda action, detail, prompt: None

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def skipped(name, why):
    """Printed, never counted. A check that could not run is not a pass
    (CLAUDE.md: BLOCKED is never counted as a pass)."""
    print(f"SKIP  {name}\n        {why}")


# --------------------------------------------------------------------------
#   Driving the tool with a recording setter
# --------------------------------------------------------------------------

class _Recording:
    """A stand-in BoolSetting that records what it was asked to do and returns
    a chosen Outcome. It is installed in R.BOOL_SETTINGS, which is the table
    BOTH entrances resolve through - so this proves the two paths share one
    setter rather than asserting it in a comment."""

    def __init__(self, on_result):
        self.calls = []
        self._on_result = on_result

    def setting(self, key="a test setting", names=("a test setting",)):
        rec = self

        def set_(on, *, peer=None, local=None):
            rec.calls.append(bool(on))
            return rec._on_result

        return R.BoolSetting(key, tuple(names), None, set_)

    def result(self, ok=True, said="Done.", waiting=False):
        return R.Outcome(ok, said, waiting=waiting)


def _watch(**kw):
    """A _TurnWatch that is explicitly NOT conversation-tainted, so a test can
    choose exactly one shaped-turn signal and know that is the one under test.
    (`tainted=False` is passed rather than left out: left out, the
    conversation's real taint would be looked up from the chat log.)"""
    w = AG._TurnWatch(None, None, tainted=kw.pop("tainted", False))
    for name, value in kw.items():
        setattr(w, name, value)
    return w


def run_tool(setting, value, watch=None, table=None):
    """One change_setting call through the REAL _settings_call. Returns
    (result dict, steps, events, watch)."""
    convo, steps, events = [], [], []
    w = watch if watch is not None else _watch()

    def say_step(*a, **k):
        events.append((a, k))

    call = {"id": "call-1", "function": {"name": AG.SETTINGS_TOOL,
                                         "arguments": {"setting": setting, "value": value}}}
    real = R.BOOL_SETTINGS
    if table is not None:
        R.BOOL_SETTINGS = table
    try:
        AG._settings_call({"setting": setting, "value": value}, call, convo, steps,
                          say_step, watch=w)
    finally:
        R.BOOL_SETTINGS = real
    assert convo, "the tool answered nothing"
    return json.loads(convo[-1]["content"]), steps, events, w


# --------------------------------------------------------------------------
#   1. the tool is there, and offered only when the owner enables it
# --------------------------------------------------------------------------

def t_the_tool_exists_and_is_offered_only_when_enabled():
    check("change_setting is a tool", AG.SETTINGS_TOOL in AG.TOOLS)
    # 2026-11-25: full GitHub mode put `github_mode` in RIDES_WITH_SETTINGS
    # beside `cloud_escalation`, so the offered list is three. The pin stays
    # exact on purpose: it still fails if either rider stops riding, and it
    # fails if a fourth name appears that nobody decided on.
    check("it is offered when [tools].enabled names it",
          AG.offered_tools({AG.SETTINGS_TOOL}) == [AG.SETTINGS_TOOL,
                                                   AG.ESCALATION_TOOL,
                                                   AG.GITHUB_MODE_TOOL],
          repr(AG.offered_tools({AG.SETTINGS_TOOL})))
    check("...and the cloud escalation switch rides with it, which is the one "
          "door in chat to a PRESETS row (2026-11-06)",
          AG.ESCALATION_TOOL in AG.offered_tools({AG.SETTINGS_TOOL})
          and AG.ESCALATION_TOOL not in AG.offered_tools({"calculator"}))
    check("it is NOT offered when nothing names it",
          AG.SETTINGS_TOOL not in AG.offered_tools({"calculator"}))
    fn = AG.TOOLS[AG.SETTINGS_TOOL].schema()["function"]
    check("it takes a setting and a value",
          fn["parameters"].get("required") == ["setting", "value"],
          repr(fn["parameters"].get("required")))
    # 2026-10-26: the value is a FREE string now. It used to be enum ["on",
    # "off"], which made the tool incapable of a setting whose value is a NAME
    # (the voice speed, the personality, which browser Atlas uses) even though
    # the phrase grammar changes all of them. The per-setting check moved into
    # _settings_call, which is where the setting's own list is known - and a
    # switch with anything but on/off is still refused there.
    check("the value is a free string, so a named choice can be expressed",
          fn["parameters"]["properties"]["value"].get("type") == "string"
          and "enum" not in fn["parameters"]["properties"]["value"],
          repr(fn["parameters"]["properties"]["value"]))
    check("its description says on/off for a switch and a name for a choice",
          "on or off" in fn["parameters"]["properties"]["value"].get("description", ""),
          repr(fn["parameters"]["properties"]["value"].get("description")))
    check("it has exactly one home (the core, or exactly one group)",
          (1 if AG.SETTINGS_TOOL in AG.CORE_TOOLS else 0)
          + sum(1 for _g, _w, m in AG.TOOL_GROUPS if AG.SETTINGS_TOOL in m) == 1)
    check("its description fits the per-tool budget of 300 tokens",
          AG.estimate_tokens(AG.TOOLS[AG.SETTINGS_TOOL].schema()) <= 300,
          str(AG.estimate_tokens(AG.TOOLS[AG.SETTINGS_TOOL].schema())))


# --------------------------------------------------------------------------
#   2. BOTH ENTRANCES REACH THE SAME SETTER - the claim the safety rests on
# --------------------------------------------------------------------------

def t_asking_and_speaking_run_the_same_function():
    """The claim the whole safety argument rests on: both entrances reach the
    SAME setter. Proven with a recording setter installed in `R.BOOL_SETTINGS` -
    the table BOTH resolve through - so neither path can quietly grow its own
    copy of one.

    WHAT THIS DOES NOT PROVE, said plainly because a second reader asked: it
    shows the tool calls the TABLE's setter function, not that the two entrances
    choose the same setting from the same words. They resolve differently on
    purpose - the spoken grammar matches an exact alias, while
    `find_bool_setting_words` is the tolerant matcher the model needs, and the
    tool is handed a setting name by the model rather than a sentence. The
    resolver is covered by `t_the_two_entrances_resolve_through_the_one_table`
    and `t_a_phrase_that_names_no_setting_is_refused`."""
    rec = _Recording(R.Outcome(True, "Done."))
    fake = rec.setting(key="quiet hours", names=("quiet hours",))
    # The table is patched across BOTH calls on purpose: run_tool() restores it
    # afterwards, so patching only around the tool would leave the spoken call
    # reading the real table and the comparison would prove nothing.
    real = R.BOOL_SETTINGS
    R.BOOL_SETTINGS = (fake,)
    try:
        got, steps, _events, _w = run_tool("quiet hours", "on")
        check("the tool changed the setting through the table's own setter",
              rec.calls == [True], repr(rec.calls))
        # The SPOKEN path - jarvis_quick._run_settings_bool, the one function
        # the phrase grammar calls - against that same table.
        spoken = Q._run_settings_bool({"key": "quiet hours", "on": False}, None, None)
    finally:
        R.BOOL_SETTINGS = real
    check("the spoken path runs that SAME setter",
          rec.calls == [True, False], repr(rec.calls))
    check("and it is the sentence the spoken path would say",
          getattr(spoken, "reply", None) == "Done.", repr(spoken))
    check("the tool reports it changed", got.get("changed") is True, repr(got))


def t_the_two_entrances_resolve_through_the_one_table():
    """The tool must not carry its own list of settings: what it can reach is
    exactly what the table holds, and each entry's setter is the table's own."""
    b = R.find_bool_setting_words("quiet hours")
    check("the resolver returns a member of BOOL_SETTINGS", b in R.BOOL_SETTINGS)
    check("and its setter is the one the table declares",
          b is not None and b.set is R.set_pc_quiet_hours,
          repr(getattr(b, "key", None)))
    # A name in NO table resolves to nothing, so the tool has nothing to call.
    for bad in ("the turbo setting", "app lock", "notifications", "sounds", ""):
        check(f"{bad!r} names no single switch",
              R.find_bool_setting_words(bad) is None)


# --------------------------------------------------------------------------
#   3. what the tool must NEVER do: claim a change it did not make
# --------------------------------------------------------------------------

def t_a_change_waiting_on_its_card_is_not_reported_as_done():
    rec = _Recording(R.Outcome(True, "Waiting for your approval. It turns on only if "
                                     "you approve the card, on your PC or phone.",
                               waiting=True))
    table = (rec.setting(key="background learning", names=("background learning",)),)
    got, steps, events, w = run_tool("background learning", "on", table=table)
    check("the setter was called exactly once", rec.calls == [True], repr(rec.calls))
    check("the answer says it is waiting", got.get("waiting") is True, repr(got))
    check("and it does NOT claim the setting changed",
          got.get("changed") is False, repr(got))
    check("the setter's own sentence is passed on unchanged",
          "Waiting for your approval" in str(got.get("said", "")), repr(got))
    check("the step is not recorded as having run",
          steps and steps[0].get("ran") is False, repr(steps))
    # BOTH apps render a "tool_finished" step as "<tool> done"
    # (jarvis-desktop/src/step-words.js, .../net/Steps.kt), so emitting one here
    # would show the owner "change_setting done" while the card is still up and
    # nothing has changed - the looks-like-success failure this tool exists to
    # end. Found by a second reader; this pins the fix.
    finished = [e for e in events if e[0] and e[0][0] == "tool_finished"]
    check("no step event tells the apps it finished",
          finished == [], repr(events))
    check("a card this turn raised is counted against CARDS_PER_TURN",
          w.cards == 1, repr(w.cards))


def t_a_cosmetic_change_applies_and_says_so():
    rec = _Recording(R.Outcome(True, "Done - no jokes."))
    table = (rec.setting(key="humour", names=("humour",)),)
    got, steps, _events, w = run_tool("humour", "off", table=table)
    check("the setter was called with the value asked for", rec.calls == [False],
          repr(rec.calls))
    check("it is reported as changed", got.get("changed") is True, repr(got))
    check("nothing is reported as waiting", got.get("waiting") is False, repr(got))
    check("the step is recorded as run, under the gate's own word for no card",
          steps and steps[0].get("ran") is True and steps[0].get("outcome") == "auto",
          repr(steps))
    check("no card was counted", w.cards == 0, repr(w.cards))


def t_a_setter_that_refuses_changes_nothing_and_claims_nothing():
    rec = _Recording(R.Outcome(False, "Your settings file switches this off."))
    table = (rec.setting(key="web search", names=("web search",)),)
    got, steps, _events, _w = run_tool("web search", "on", table=table)
    check("it is not reported as changed", got.get("changed") is False, repr(got))
    check("it is not reported as ok", got.get("ok") is False, repr(got))
    check("the setter's own refusal is passed on",
          "switches this off" in str(got.get("error", "")), repr(got))
    check("the step reads as refused",
          steps and steps[0].get("outcome") == "refused", repr(steps))


def t_a_setter_that_raises_is_contained():
    class Boom:
        key = "an exploding setting"
        names = ("an exploding setting",)

        def set(self, on, *, peer=None, local=None):
            raise AttributeError("handle_post")

    table = (Boom(),)
    got, steps, _events, _w = run_tool("an exploding setting", "on", table=table)
    check("the raise does not escape the tool", isinstance(got, dict))
    check("it is reported as not changed", got.get("changed") is False, repr(got))
    check("the error names the failure",
          "AttributeError" in str(got.get("error", "")), repr(got))
    check("the step is unknown rather than a pass",
          steps and steps[0].get("outcome") == "unknown", repr(steps))


# --------------------------------------------------------------------------
#   4. a name it cannot resolve: nothing changed, no card, answered in words
# --------------------------------------------------------------------------

def t_an_unknown_name_changes_nothing_and_raises_no_card():
    rec = _Recording(R.Outcome(True, "Done."))
    table = (rec.setting(key="quiet hours", names=("quiet hours",)),)
    # The table is patched ACROSS the read as well as the call, so the sentence
    # the tool embeds and the sentence this test expects come from the SAME
    # table. Doing it the obvious way - call run_tool(), then read
    # changeable_words() - compares two different lists, because run_tool()
    # restores the real table before it returns: the tool's answer listed the one
    # patched switch and the expectation listed all 21.
    #
    # WHY NOT A LITERAL, which is what was here first. It read "You can change
    # these by asking", and that went stale the moment this branch met main -
    # main's own 2026-10-13 change rewrote the sentence to "You can change 51
    # settings by asking. Here is what they cover: ...". Running this suite on a
    # REAL merge of origin/main is the only place either side's CI could have
    # seen that, and it is why the check now reads the registry instead of
    # quoting it.
    real = R.BOOL_SETTINGS
    R.BOOL_SETTINGS = table
    try:
        got, steps, _events, w = run_tool("turn off the turbo setting", "off")
        expected = R.changeable_words()
    finally:
        R.BOOL_SETTINGS = real
    check("NO setter was reached", rec.calls == [], repr(rec.calls))
    check("no card was raised", w.cards == 0, repr(w.cards))
    check("it is reported as not changed", got.get("changed") is False, repr(got))
    check("it says it cannot change it",
          "cannot change" in str(got.get("error", "")), repr(got))
    check("and it lists what CAN be changed, from the registry itself",
          expected in str(got.get("error", "")), repr(got))
    check("the step reads as refused with nothing run",
          steps and steps[0].get("ran") is False and steps[0].get("outcome") == "refused",
          repr(steps))


def t_a_setting_that_lives_on_the_page_names_the_page():
    got, _steps, _events, _w = run_tool("app lock", "on")
    err = str(got.get("error", ""))
    check("it says the setting cannot be changed by asking",
          "cannot change" in err, err)
    check("it names the Settings screen and the row to use instead",
          "Settings" in err and "App lock" in err, err)
    check("it does not pretend it was done", got.get("changed") is False, repr(got))


def t_a_page_only_setting_is_not_reached_by_a_filler_form():
    """REVIEW FINDING 1 (2026-10-26): one filler word defeated the page-only
    guard on the TOOL path, and the tool changed a real privacy setting.

    `find_bool_setting_words` strips filler ("setting", "please"), so
    "the windows hello for memory lists and chat history setting" - a switch
    this backend has no route for, already named in `NOT_BY_ASKING` - resolved
    to `chat_history` and the tool called `chat_history.set(False)` AT ONCE,
    with no card. The page-only lookup now uses the same filler rules and is
    checked BEFORE any switch is resolved: nothing changes, no card is raised,
    and the refusal names the Settings page and the row. The exact name is
    unchanged (it was already refused)."""
    import dataclasses
    calls = []

    def spy(on, *, peer=None, local=None):
        calls.append(bool(on))
        return R.Outcome(True, "Done.")

    real = R.BOOL_SETTINGS
    table = tuple(dataclasses.replace(b, set=spy) if b.key == "chat_history" else b
                  for b in real)
    try:
        for phrase in ("windows hello for memory lists and chat history",
                       "the windows hello for memory lists and chat history setting",
                       "the windows hello for memory lists and chat history please",
                       "windows hello for memory lists and chat history now"):
            got, steps, _events, w = run_tool(phrase, "off", table=table)
            err = str(got.get("error", ""))
            check(f"{phrase!r}: no setter is reached", calls == [], repr(calls))
            check(f"{phrase!r}: nothing is reported as changed",
                  got.get("changed") is False, repr(got))
            check(f"{phrase!r}: no card is raised", w.cards == 0, repr(w.cards))
            check(f"{phrase!r}: it names the Settings page and the row",
                  "Settings" in err
                  and "Windows Hello for memory lists and chat history" in err,
                  err)
            check(f"{phrase!r}: it is refused, not run",
                  steps and steps[0].get("ran") is False
                  and steps[0].get("outcome") == "refused", repr(steps))
        # The recorder was really installed where the tolerant matcher reads,
        # so "no setter was reached" is not an empty table talking.
        check("the recording setter is the table's chat_history row",
              calls == [] and any(b.key == "chat_history" and b.set is spy
                                  for b in table))
    finally:
        R.BOOL_SETTINGS = real
    check("the same sentence names the row in the registry's own refusal",
          "Windows Hello for memory lists and chat history"
          in R.cannot_change_setting_words(
              "windows hello for memory lists and chat history setting"))


def t_a_bad_value_changes_nothing():
    rec = _Recording(R.Outcome(True, "Done."))
    table = (rec.setting(key="quiet hours", names=("quiet hours",)),)
    got, _steps, _events, _w = run_tool("quiet hours", "maybe", table=table)
    check("no setter was reached", rec.calls == [], repr(rec.calls))
    check("the answer asks for on or off", "on" in str(got.get("error", "")),
          repr(got))


# --------------------------------------------------------------------------
#   5. a turn shaped by outside text changes nothing (stricter than speaking)
# --------------------------------------------------------------------------

def t_outside_text_stops_a_setting_change():
    for field, value, why in (("read", {"web_search": 1}, "a reading tool ran this turn"),
                              ("provenance", "pasted", "the newest message was not typed"),
                              ("app_context", True, "the app sent text of its own"),
                              ("flags", {"code": "why"}, "planted instructions were seen")):
        rec = _Recording(R.Outcome(True, "Done."))
        table = (rec.setting(key="quiet hours", names=("quiet hours",)),)
        got, _steps, _events, w = run_tool("quiet hours", "off", watch=_watch(**{field: value}),
                                          table=table)
        check(f"{why}: no setter is reached", rec.calls == [], repr(rec.calls))
        check(f"{why}: nothing is reported as changed",
              got.get("changed") is False, repr(got))
        check(f"{why}: no card is raised", w.cards == 0, repr(w.cards))
        check(f"{why}: the owner is told to say it themselves",
              "own words" in str(got.get("error", "")), repr(got))


def t_conversation_taint_alone_does_not_stop_it():
    """A DELIBERATE, DOCUMENTED LIMIT, pinned so it is a choice and not an
    accident. `tainted` is conversation-wide and sticky: once any earlier turn
    of a chat read outside text, every later turn of it is tainted. Refusing on
    that alone would mean the owner could not change a setting by asking for the
    rest of any chat in which Atlas had once read an email or a page - and the
    SPOKEN path changes a setting in exactly that chat with no check at all, so
    it would be stricter than the app, only than the tool. What IS caught is
    above: everything that shaped THIS turn."""
    rec = _Recording(R.Outcome(True, "Done."))
    table = (rec.setting(key="quiet hours", names=("quiet hours",)),)
    got, _steps, _events, _w = run_tool("quiet hours", "off", watch=_watch(tainted=True),
                                       table=table)
    check("a tainted conversation on its own still changes the setting",
          rec.calls == [False], repr(rec.calls))
    check("and it is reported as changed", got.get("changed") is True, repr(got))


# --------------------------------------------------------------------------
#   6. no second path, and no new gate action invented
# --------------------------------------------------------------------------

def t_it_has_no_second_path():
    check("a plan cannot name it",
          AG.SETTINGS_TOOL in AG._PLAN_EXCLUDED_STEPS)
    check("the generic execute path refuses rather than changes anything",
          AG._execute_change_setting({}, None).get("ok") is False)
    check("a change is not recorded as reading anything",
          AG.SETTINGS_TOOL in AG._NOT_READING)
    state, text = AG._prepare_change_setting({})
    check("its prepare() carries no state, so reaching execute() could not write "
          "anything", state is None and isinstance(text, str) and bool(text),
          repr((state, text)))


def t_its_gate_action_already_exists():
    """The project's OWN check for this is in test_agent.py: it asserts that
    every tool's lookup name is a KEY of `jarvis_gate._TOOL_ACTIONS` - and it
    SKIPS wherever jarvis_gate is not importable, which is every CI job here.

    This suite has the repository's own `jarvis-backend/` on hand, so it runs
    the real thing instead of a substring search. That distinction matters: an
    earlier version of this check looked for `"change_own_config":` anywhere in
    the file, which jarvis_gate's `_RISK` table also satisfies, so it printed ok
    while `action_for_tool` really returned `unclassified_tool`. A second reader
    caught it (2026-10-13); `backend/gate-entries.patch` and the base now carry
    `"change_setting": "change_own_config"`."""
    if str(REPO / "jarvis-backend") not in sys.path:
        sys.path.append(str(REPO / "jarvis-backend"))
    gate = importlib.import_module("jarvis_gate")
    tool = AG.TOOLS[AG.SETTINGS_TOOL]
    lookup = tool.gate_lookup_name({}) if tool.gate_lookup_name else AG.SETTINGS_TOOL
    check("its lookup name is a KEY of jarvis_gate._TOOL_ACTIONS "
          "(exactly what test_agent.py checks)", lookup in gate._TOOL_ACTIONS,
          repr(lookup))
    check("and it resolves to the action the Reach page shows",
          gate.action_for_tool(lookup, {})[0] == AG.SETTINGS_GATE_ACTION,
          repr(gate.action_for_tool(lookup, {})))
    check("that action is not the tool's own name, so no new gate action, tier or "
          "card wording is invented",
          gate.action_for_tool(lookup, {})[0] != AG.SETTINGS_TOOL)
    toml = (REPO / "backend" / "rebuilt" / "jarvis-framework.toml").read_text(encoding="utf-8")
    check(f"[autonomy.tiers] already gives {AG.SETTINGS_GATE_ACTION!r} the tier the "
          f"Reach page shows",
          re.search(rf"^{re.escape(AG.SETTINGS_GATE_ACTION)}\s*=\s*\"ask\"", toml, re.M)
          is not None)


def t_a_phrase_that_names_no_setting_is_refused():
    """REGRESSION CASES for four REAL false positives that a second reader found
    in the first version of the tolerant matcher (2026-10-13).

    It accepted a request whose every word fitted INSIDE a longer alias name, so
    a bare category noun resolved to a switch that has nothing to do with it - and
    those switches apply with NO card, so the owner's words would have flipped a
    switch they never named. The exact spoken matcher returns None for all of
    them, and so must this. Each row records what it wrongly resolved to."""
    for phrase, was in (("graphics card", "better_voice"),
                        ("the graphics card", "better_voice"),
                        ("second graphics card", "better_voice"),
                        ("the second card", "better_voice"),
                        ("second card", "better_voice"),
                        ("pc sounds", "pc_alarm_sounds"),
                        ("the pc sounds", "pc_alarm_sounds"),
                        ("my pc sounds", "pc_alarm_sounds"),
                        ("screen mode", "screen_picture"),
                        ("the screen mode", "screen_picture")):
        got = R.find_bool_setting_words(phrase)
        check(f"{phrase!r} names no single switch (it used to reach {was})",
              got is None, repr(got and got.key))
        check(f"{phrase!r} is refused by the spoken matcher too",
              R.find_bool_setting(phrase) is None)
    # "the big model" is no longer an ambiguous phrase: the universal-control
    # pass (2026-10-22) gave the big model its own switch, so both matchers
    # must reach THAT switch - never the 30B coder's one.
    for phrase in ("the big model", "the big model on this pc"):
        got = R.find_bool_setting_words(phrase)
        check(f"{phrase!r} reaches the big-model switch",
              got is not None and got.key == "big_model", repr(got and got.key))
        got = R.find_bool_setting(phrase)
        check(f"{phrase!r} is the big-model switch to the spoken matcher too",
              got is not None and got.key == "big_model", repr(got and got.key))
    # The restatements this matcher exists for must still work.
    for phrase, want in (("stop showing me notifications on my watch",
                          "smartwatch_notifications"),
                         ("search the web", "web_search"),
                         ("the watch notifications thing", "smartwatch_notifications"),
                         ("quiet hours", "pc_quiet_hours")):
        got = R.find_bool_setting_words(phrase)
        check(f"{phrase!r} still reaches {want}",
              got is not None and got.key == want, repr(got and got.key))


# --------------------------------------------------------------------------
#   7. every function a setting's setter calls must exist (the humour bug)
# --------------------------------------------------------------------------

def missing_module_calls(source: str) -> tuple:
    """((function, alias.attribute) pairs whose attribute does NOT exist,
    (function, module) pairs that could not be imported here).

    THE SHAPE OF THE BUG THIS EXISTS FOR: `set_humor` called
    `MN.handle_post({"humor": ...})`, and jarvis_manner.py has only
    `handle_get` and `handle_set`. The phrase "turn on humour" therefore raised
    AttributeError and could not work, while the Settings page's own route went
    through handle_set and did. The module is imported FOR REAL here, so this
    proves the attribute exists rather than that it is spelled the same
    somewhere else.

    THE SECOND LIST IS THE POINT OF RETURNING TWO (a second reader asked): a
    module this environment cannot import is NOT evidence that its attributes are
    right. The caller reports each one as a SKIP, never folds it into a pass - a
    check that could not run is not a pass (CLAUDE.md)."""
    tree = ast.parse(source)
    bad, skipped = [], []
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        aliases = {}
        for node in ast.walk(fn):
            if isinstance(node, ast.Import):
                for a in node.names:
                    aliases[a.asname or a.name.split(".")[0]] = a.name
        if not aliases:
            continue
        for node in ast.walk(fn):
            if not (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                    and node.value.id in aliases):
                continue
            module = aliases[node.value.id]
            try:
                mod = importlib.import_module(module)
            except Exception:
                if (fn.name, module) not in skipped:
                    skipped.append((fn.name, module))
                continue
            if not hasattr(mod, node.attr):
                bad.append((fn.name, f"{node.value.id}.{node.attr}"))
    return bad, skipped


def t_every_setter_calls_a_function_that_exists():
    src = (HERE / "jarvis_settings_registry.py").read_text(encoding="utf-8")
    wanted = {b.set.__name__ for b in R.BOOL_SETTINGS}
    bad, skipped = missing_module_calls(src)
    bad = [row for row in bad if row[0] in wanted]
    mine_skipped = sorted({m for f, m in skipped if f in wanted})
    for module in mine_skipped:
        skipped(f"a switch's setter imports {module}", "not importable in this environment")
    check(f"all {len(wanted)} switches' setters call functions that exist "
          f"({len(mine_skipped)} module(s) reported as SKIP above, never as a pass)",
          not bad, repr(bad))
    # The instrument proves itself on the bug it was written from: the same
    # checker, run over the shape the registry really used - the import INSIDE
    # the setter, which is how every one of these functions imports its module.
    control = ("def set_humor_before_the_fix(on):\n"
               "    import jarvis_manner as MN\n"
               "    return MN.handle_post({'humor': on})\n")
    control_bad, control_skipped = missing_module_calls(control)
    check("the checker finds that same bug if it comes back",
          control_bad == [("set_humor_before_the_fix", "MN.handle_post")],
          repr(control_bad))
    check("and the fixed call is real", hasattr(importlib.import_module("jarvis_manner"),
                                                "handle_set"))


def t_a_pending_change_cannot_back_an_i_did_it_claim():
    """The honesty machinery already in the tree, tied in (jarvis_claims.py).

    A change still waiting on its card must NOT let the model's answer stand as
    "I have done it" - that is the exact shape of the failure this tool exists
    to end: an answer that sounds like it did something. It falls out of
    recording a pending change as NOT run, so this pins that choice."""
    import jarvis_claims as CL
    waiting = _Recording(R.Outcome(True, "Waiting for your approval.", waiting=True))
    _got, steps, _e, _w = run_tool(
        "background learning", "on",
        table=(waiting.setting(key="background learning", names=("background learning",)),))
    check("a change waiting on a card does not back a done claim",
          CL.action_succeeded(steps) is False, repr(steps))
    done = _Recording(R.Outcome(True, "Done - no jokes."))
    _got2, steps2, _e2, _w2 = run_tool(
        "humour", "off", table=(done.setting(key="humour", names=("humour",)),))
    check("a cosmetic change that really happened does back it",
          CL.action_succeeded(steps2) is True, repr(steps2))


def t_an_answer_that_has_asked_too_often_changes_nothing():
    """CARDS_PER_TURN is checked BEFORE the setting is named, because this tool
    cannot know in advance whether the setting's own rule will ask - and by the
    time it has decided, its card is already up. So the turn's card limit holds
    for this tool too, including for a change that would have needed no card."""
    rec = _Recording(R.Outcome(True, "Done."))
    table = (rec.setting(key="humour", names=("humour",)),)
    w = _watch()
    w.cards = AG.CARDS_PER_TURN
    got, steps, _events, _w = run_tool("humour", "off", watch=w, table=table)
    check("no setter is reached once the answer has asked its fill",
          rec.calls == [], repr(rec.calls))
    check("nothing is reported as changed", got.get("changed") is False, repr(got))
    check("the owner is told to ask again in a new message",
          "new message" in str(got.get("error", "")), repr(got))
    check("the step reads as refused", steps and steps[0].get("outcome") == "refused",
          repr(steps))
    one_under = _watch()
    one_under.cards = AG.CARDS_PER_TURN - 1
    rec2 = _Recording(R.Outcome(True, "Done - no jokes."))
    table2 = (rec2.setting(key="humour", names=("humour",)),)
    got2, _s2, _e2, _w2 = run_tool("humour", "off", watch=one_under, table=table2)
    check("one under the limit still works", got2.get("changed") is True, repr(got2))


def t_one_call_routes_it_without_the_generic_gate():
    """The WIRING, which the rest of this suite does not touch: every other
    check here calls _settings_call directly, so the `if name == SETTINGS_TOOL:`
    branch in _one_call could be deleted and they would all still pass.

    `checker` is the generic approval gate. It records every call, and the
    assertion is that it is NEVER called - which is the whole safety argument:
    the setting's own setter is the gate, so one change cannot raise two cards
    (a generic card first, then the setting's own)."""
    rec = _Recording(R.Outcome(True, "Done - no jokes."))
    table = (rec.setting(key="humour", names=("humour",)),)
    convo, steps, events, gate_calls = [], [], [], []

    def checker(*a, **k):
        gate_calls.append(a)
        return None

    call = {"id": "c1", "function": {"name": AG.SETTINGS_TOOL,
            "arguments": json.dumps({"setting": "humour", "value": "off"})}}
    real = R.BOOL_SETTINGS
    R.BOOL_SETTINGS = table
    try:
        AG._one_call(call, [AG.SETTINGS_TOOL], convo, steps, checker, None, None,
                     lambda *a, **k: events.append((a, k)), watch=_watch())
    finally:
        R.BOOL_SETTINGS = real
    check("_one_call routes change_setting to the setting's own path",
          rec.calls == [False], repr(rec.calls))
    check("the generic approval gate is NEVER consulted, so one change cannot "
          "raise two cards", gate_calls == [], repr(gate_calls))
    check("the model is handed a tool result",
          bool(convo) and convo[-1].get("role") == "tool", repr(convo))
    check("the step is recorded against the tool",
          bool(steps) and steps[0].get("tool") == AG.SETTINGS_TOOL, repr(steps))

    # A call to a tool this turn was not offered changes nothing at all.
    rec.calls.clear()
    convo2, steps2 = [], []
    R.BOOL_SETTINGS = table
    try:
        AG._one_call(call, ["calculator"], convo2, steps2, checker, None, None,
                     lambda *a, **k: None, watch=_watch())
    finally:
        R.BOOL_SETTINGS = real
    check("a call the turn was not offered changes nothing", rec.calls == [],
          repr(rec.calls))
    # _one_call refuses a call whose arguments or name do not fit BEFORE any
    # step is recorded (it only tells the model), so the honest assertion is
    # that nothing at all was recorded as running.
    check("and nothing is recorded as having run", steps2 == [], repr(steps2))
    told = json.loads(convo2[-1]["content"]) if convo2 else {}
    check("the model is told the tool is not one it has here",
          told.get("ok") is False and "no such tool" in str(told.get("error", "")),
          repr(convo2))


def t_every_one_of_the_22_switches_resolves_from_its_own_names():
    """The tool's resolver must reach every switch the spoken grammar reaches -
    a name that resolves for the phrase path but not for the tool would leave
    exactly the gap this tool exists to close."""
    missing = []
    for b in R.BOOL_SETTINGS:
        for name in b.names:
            got = R.find_bool_setting_words(name)
            if got is None or got.key != b.key:
                missing.append((b.key, name, None if got is None else got.key))
    check(f"all {len(R.BOOL_SETTINGS)} switches answer to every one of their names",
          not missing, repr(missing))
    # 23 since 2026-10-19 (F5 S2): `media_index` joined the spoken table. Its
    # setter calls the module's own request_enabled(), the same function the
    # Settings card route calls, so the tool can reach it exactly as the phrase
    # can - which is what this test is about.
    # 32 since 2026-10-28: `antislop` (the Anti-Slop filter) joined. Its setter
    # calls jarvis_antislop's own set_enabled() - the same function its route
    # and the spoken phrase call. The count is pinned so a switch that arrives
    # without a phrase, or a phrase without a switch, is noticed.
    # 33 since 2026-10-29: `jarvis_calendar` (the Atlas Calendar) joined. Its
    # setter calls jarvis_local_calendar's own handle_settings(), the same
    # function its route and its typed switch call.
    # 34 since 2026-11-01: `one_moment` ("Say \"One moment\" if I'm kept
    # waiting") joined, on the owner's own ask. Its setter calls
    # jarvis_voice_flow's own request_one_moment(), whose value both apps read
    # as `flow.moment.enabled` - so the tool reaches exactly the switch they
    # obey. It LEFT NOT_BY_ASKING at the same time; t_the_one_moment_switch_is_
    # reachable_and_cardless below drives it for real.
    # 35 since 2026-11-03: `voice_check_locked` ("Check my voice when my phone
    # is locked") joined, on the owner's own ask. Its setter calls
    # jarvis_live.request_voice_check() - the SAME function the phone's switch
    # and the Live route call - so the tool reaches exactly the rule the PC
    # acts on, and its card / at-once-off are that function's own.
    # 38 since 2026-11-04: `handsfree` joined with hands-free mode (JARVIS-API
    # section 191). Its setter calls jarvis_handsfree's own switch function, so
    # "turn on hands-free mode" reaches the same rule the Settings card does.
    # 39 since 2026-11-08: `wifi_auto_reconnect` joined with the auto Wi-Fi
    # reconnect (ruling Q4). Its setter calls jarvis_wifi.request_enabled, the
    # ONE function its Settings switch, its chat phrases and its Live path all
    # reach: OFF is instant, ON is exactly one change_own_config card.
    ok, why = ROWS.compare({"bool": [b.key for b in R.BOOL_SETTINGS]})
    check("the spoken bool settings are the manifest's", ok, why)


def gate_signs_in(source: str, fn_name: str) -> list:
    """Names in ONE function of `source` that would mean it puts a change to a
    gate (or asks a person) rather than applying it. Read with `ast`, so a
    comment saying "no card" cannot make this pass.

    THE LIMIT, said plainly: this reads ONE function's own body. A setter that
    is a thin wrapper (set_background_learning, set_learn_sensitive) calls
    another module which does the asking, so an empty answer here means "this
    function raises no card itself", never "this change needs no card" - the
    second claim is the tier rows' job, above."""
    signs = []
    for node in ast.walk(ast.parse(source)):
        if not (isinstance(node, ast.FunctionDef) and node.name == fn_name):
            continue
        for sub in ast.walk(node):
            if isinstance(sub, ast.Name) and "gate" in sub.id.lower():
                signs.append(sub.id)
            if isinstance(sub, ast.Attribute) and "gate" in sub.attr.lower():
                signs.append(sub.attr)
            if (isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute)
                    and sub.func.attr in ("check", "raise_card")):
                signs.append(f"{ast.unparse(sub.func)}()")
    return sorted(set(signs))


def function_source(source: str, fn_name: str) -> str:
    """One function's own body, as text (`ast.unparse`), for a check that has
    to see WHICH module a setter hands the change to."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.FunctionDef) and node.name == fn_name:
            return ast.unparse(node)
    return ""


# --------------------------------------------------------------------------
#   8. the two things the 2026-10-13 field test turned on: is it OFFERED still,
#      and does the wording that made the model call it stay in place
# --------------------------------------------------------------------------

def t_it_ships_on_so_a_turn_really_offers_it():
    """FAILS IF THE TOOL STOPS BEING OFFERED. The field test found this half
    intact - `enabled_tools_for_turn` returned 28 names including this tool and
    `offered_tools` returned it - and it is the half that would take the
    feature away without a word: `offered_tools` silently drops a name in
    `[tools].enabled` that is not a tool here.

    The owner's decision of 2026-10-13 ("yes turn it on for my pc. it should
    also be enabled by default") is what the shipped file has to keep saying;
    the owner's own PC reads `~/.openjarvis/config.toml`'s list, which no test
    on another machine can check, so what is pinned here is the SHIPPED
    file - `backend/rebuilt/jarvis-framework.toml`, the copy this repository
    puts beside `jarvis_hud.py` on a fresh install."""
    toml = (REPO / "backend" / "rebuilt" / "jarvis-framework.toml").read_text(encoding="utf-8")
    m = re.search(r"^enabled\s*=\s*\[(.*?)\]", toml, re.M | re.S)
    enabled = [n.strip().strip('"') for n in m.group(1).split(",")] if m else []
    check("the shipped settings file names it in [tools].enabled",
          AG.SETTINGS_TOOL in enabled, repr(enabled))
    check("so a fresh install's turn OFFERS it",
          AG.SETTINGS_TOOL in AG.offered_tools(set(enabled)),
          repr(AG.offered_tools(set(enabled))))
    check("and it is a real tool, so the turn could actually run a call to it",
          AG.SETTINGS_TOOL in AG.TOOLS)
    check("a turn that names NO tools still does not offer it - the switch is "
          "the only thing that turns it on",
          AG.SETTINGS_TOOL not in AG.offered_tools(set()), repr(AG.offered_tools(set())))


def t_it_reaches_how_the_face_looks():
    """2026-12-24, the owner: "make sure you update atlas's tool understanding
    of all these different face studio features". A freer sentence than the
    phrase grammar takes still reaches the same options, at once and with no
    card, and only when he asked."""
    import tempfile
    from pathlib import Path
    import jarvis_animal as AN
    import jarvis_face_extras as FE
    old = AN._config_dir, FE.shown_face
    with tempfile.TemporaryDirectory() as tmp:
        AN._config_dir, FE.shown_face = lambda: Path(tmp), lambda: "steward"
        try:
            got, steps, _e, w = run_tool("orb", "on")
            check("the orb: done, no card, said to the owner", got["changed"] and FE.options()["orb"] is True
                  and w.cards == 0 and steps[-1]["ran"] and w.changed, (got, steps))
            got, _s, _e, _w = run_tool("skin tone", "a bit darker")
            check("a small step of a skin tone", got["changed"] and FE.options()["skin_steward"] == "5n", got)
            got, _s, _e, w = run_tool("the oracle's skin tone", "darker")
            check("what a face does not have is said, and nothing changes",
                  not got["changed"] and "no skin" in got["said"] and not w.changed, got)
            ask = "give yourself something warm round the neck, a scarf maybe"
            got, _s, _e, _w = run_tool("outfit", "scarf", watch=_watch(ask_words=ask, ask_before=""))
            check("his own words name the scarf: changed", got["changed"] and FE.options()["item"] == "scarf", got)
            got, _s, _e, _w = run_tool("outfit", "beanie", watch=_watch(ask_words="what is the weather today?", ask_before=""))
            check("not asked for: refused", not got["changed"] and FE.options()["item"] == "scarf", got)
        finally:
            AN._config_dir, FE.shown_face = old


def t_its_description_tells_the_model_to_call_it():
    """THE WORDING IS THE FIX, so it is pinned like the rest of the tool text
    (backend/test_tool_text.py pins the shape of every description).

    Measured on the owner's own PC and model (qwen3.5:9b) through the real turn
    on 2026-10-13, HEAD's whole module against this branch's: the same seven
    owner-worded requests three times each, the owner's own `[tools].enabled`
    list, every question tagged `provenance: "typed"` as both apps tag it, a
    recording setter so a call is visible and harmless, and the calculator
    request as a control. The old text - a note ABOUT the tool, third person,
    bare setting names as examples, and "say so plainly" offering an answer in
    words as a fine outcome - called it 0 times in 21 at temperature 0 and 3 in
    21 at the model's own 1.0, while the control called its own tool 3/3 and
    2/3. The text below calls it 18 in 21 at temperature 0 and 13 in 21 at 1.0,
    control 3/3 and 3/3. `_settings_tool_text`'s own docstring in
    jarvis_agent.py carries the full record, including what this is NOT (one
    request in twenty still finds no call at the model's own temperature, and
    "turn on background learning" was never called in any run).

    Each check below is one of the levers that measurement found, so this fails
    if the text drifts back into a note rather than an instruction."""
    text = AG.TOOLS[AG.SETTINGS_TOOL].schema()["function"]["description"]
    check("it opens by telling the model to call the tool",
          text.startswith("Call this tool when the owner asks you to change "), text[:60])
    check("it says not to ask first - the old text's replies kept asking",
          "do not ask first, just call it" in text)
    for phrase in ("turn on humour", "switch the prompt coach off",
                   "enable web search", "turn on quiet hours"):
        check(f"its examples are whole sentences the owner says ({phrase!r})",
              phrase in text)
    check('it says the value is "on" or "off", as the parameter demands',
          '"value" is on or off' in text)
    check("it says the tool's OWN RESULT reports the change, which keeps the "
          "honesty half of the old last line",
          "Its own result says what happened" in text
          and "never say a setting changed when it did not" in text)
    check("the old escape hatch is gone - 'say so plainly' was the line that "
          "let a text answer stand in for a call",
          "say so plainly" not in text)
    check("the full list of switches is still deliberately NOT in it (the "
          "registry answers with it when a name cannot be changed)",
          "background learning" not in text and "quiet hours" in text)


def t_the_tier_rule_is_untouched_by_the_wording():
    """THE DOOR, WHICH THE WORDING MUST NOT MOVE.

    Driven END TO END on 2026-10-13 with the real setters, the real gate and a
    temp config dir (nothing of the owner's touched): `change_setting("humour",
    "on")` applied at once, reported changed true, raised no card, and wrote
    `{"humor": true}`; `change_setting("sensitive topics automatically", "on")`
    raised ONE card (`cards == 1`), reported `changed` false and `waiting`
    true, and changed nothing. That drive is NOT in this suite: the
    sensitive-topics path imports the memory embedder, which downloads a 66 MB
    model, and a suite must not need the network. What a suite can hold is
    pinned here instead - the shipped tier for the actions those setters use,
    and that the cosmetic setters' own bodies raise no card (the limit of that
    reading is in gate_signs_in's own docstring)."""
    toml = (REPO / "backend" / "rebuilt" / "jarvis-framework.toml").read_text(encoding="utf-8")
    for action in ("learning_sensitive_enable", "learning_auto_enable"):
        check(f"{action} still asks first in the shipped file",
              re.search(rf"^{action}\s*=\s*\"ask\"", toml, re.M) is not None)
    src = (HERE / "jarvis_settings_registry.py").read_text(encoding="utf-8")
    for fn in ("set_humor", "set_pc_quiet_hours"):
        signs = gate_signs_in(src, fn)
        check(f"{fn} raises no card of its own (nothing gate-shaped in it, and "
              f"the module it calls - the manner wording, this PC's notification "
              f"choices - asks nobody)", signs == [], repr(signs))
    # The two that DO ask: as thin wrappers, so the card is raised one level
    # down, in the module whose own tier rows are pinned above. Named here so
    # the difference between these and the two above is a check and not a
    # reader's assumption.
    for fn in ("set_background_learning", "set_learn_sensitive"):
        body = function_source(src, fn)
        check(f"{fn} hands the change to jarvis_auto_learn's own request(), "
              f"where the card is raised", "handle_post" in body, body[:200])
    check("the same function is what change_setting calls for the cosmetic one",
          R.find_bool_setting_words("humour") is not None
          and R.find_bool_setting_words("humour").set is R.set_humor)
    check("and the privacy one resolves to its own setter, not a cosmetic one",
          (R.find_bool_setting_words("sensitive topics automatically") or None)
          is not None
          and R.find_bool_setting_words("sensitive topics automatically").set
          is R.set_learn_sensitive)
    check("the tool itself still carries no gate action of its own",
          AG.SETTINGS_GATE_ACTION != AG.SETTINGS_TOOL)


def t_a_setting_with_named_choices_can_be_changed_too():
    """2026-10-26: the tool used to resolve switches only.

    A real setting whose value is a NAME - how fast Atlas speaks, the
    personality, which browser it uses - was refused here even though the
    phrase grammar changes all of them. The tool now resolves the setting
    first and checks the value against that setting's OWN list, so a name it
    does not have is answered with the real ones and changes nothing."""
    import dataclasses
    calls = []

    def spy(chosen, *, peer=None, local=None):
        calls.append(chosen)
        return R.Outcome(True, "spy said it changed")

    real = R.CHOICE_SETTINGS
    base = next(c for c in real if c.key == "voice_speed")
    R.CHOICE_SETTINGS = tuple(dataclasses.replace(c, set=spy)
                              if c.key == "voice_speed" else c for c in real)
    try:
        got, _steps, _events, _w = run_tool("how fast Atlas speaks", "faster")
        check("a named choice resolves from the model's own wording",
              calls == ["faster"], repr(calls))
        check("it reports the change, with the setter's own sentence",
              got.get("changed") is True and got.get("said") == "spy said it changed",
              repr(got))
        got, steps, _events, _w = run_tool("how fast Atlas speaks", "zzz")
        check("a value the setting does not have changes nothing",
              calls == ["faster"], repr(calls))
        check("...and the refusal lists the setting's real choices",
              "not one of the choices" in str(got.get("error", "")), repr(got))
        check("...and it is recorded as a refusal, not a run",
              steps and steps[0].get("ran") is False, repr(steps))
        got, _steps, _events, _w = run_tool("how fast Atlas speaks", "on")
        check("'on' is not a value of a named choice, and is refused the same way",
              calls == ["faster"] and "not one of the choices" in str(got.get("error", "")),
              repr(got))
    finally:
        R.CHOICE_SETTINGS = real


def t_the_natural_words_name_the_builtin_voice_to_the_tool():
    """2026-10-28: the owner's "change your voice to Ashby".

    The phrase grammar answers that sentence without the model. This is the
    other half: when the model DOES understand it and restates it as a
    `change_setting` call, the tool must not refuse "your voice" as an unknown
    setting while the same change works by typing. The value is checked
    against the built-in voice's OWN list, so an unknown name changes nothing
    and the answer names the real voices."""
    import dataclasses
    calls = []

    def spy(chosen, *, peer=None, local=None):
        calls.append(chosen)
        return R.Outcome(True, "the built-in voice is now Ashby.")

    real = R.CHOICE_SETTINGS
    R.CHOICE_SETTINGS = tuple(
        dataclasses.replace(c, choices={"ashby": "mix_ashby"}, set=spy)
        if c.key == "voice_speaker" else c for c in real)
    try:
        for wording in ("your voice", "his voice", "atlas's voice"):
            calls.clear()
            got, _steps, _events, _w = run_tool(wording, "Ashby")
            check(f"the tool reaches the built-in voice from {wording!r}",
                  calls == ["mix_ashby"] and got.get("changed") is True,
                  repr((calls, got)))
        calls.clear()
        got, steps, _events, _w = run_tool("your voice", "nobody")
        check("an unknown voice changes nothing through the tool either",
              calls == [] and "not one of the choices" in str(got.get("error", "")),
              repr((calls, got)))
        check("...and the refusal names the real voices",
              "ashby" in str(got.get("error", "")).lower(), repr(got))
        check("...and it is recorded as a refusal, not a run",
              steps and steps[0].get("ran") is False, repr(steps))
    finally:
        R.CHOICE_SETTINGS = real


def t_the_wake_word_and_the_browser_mode_are_reachable_by_the_tool():
    """The two settings that are NOT table rows (2026-10-26).

    They are real switches with an existing route, kept out of
    BOOL_SETTINGS/CHOICE_SETTINGS because the contract pins those keys. The
    tool reaches them all the same - otherwise a model restatement of one
    would be told "I cannot change that by asking" while the phrase grammar
    changes it, which is the looks-like-failure this tool exists to end."""
    real_w, real_b = R.set_wake_word, R.set_browser_mode
    wcalls, bcalls = [], []

    def wake(on, *, peer=None, local=None):
        wcalls.append(bool(on))
        return R.Outcome(True, "the wake word is " + ("on" if on else "off"))

    def browser(mode, *, peer=None, local=None):
        bcalls.append(mode)
        return R.Outcome(True, "the browser is " + str(mode))

    R.set_wake_word, R.set_browser_mode = wake, browser
    try:
        got, _s, _e, _w = run_tool("the wake word", "off")
        check("the wake word is reachable, and OFF is applied",
              wcalls == [False] and got.get("changed") is True, repr((wcalls, got)))
        got, _s, _e, _w = run_tool("hey Atlas", "on")
        check("the model's own words reach it too",
              wcalls == [False, True] and got.get("changed") is True, repr((wcalls, got)))
        got, _s, _e, _w = run_tool("the Hey Atlas switch", "off")
        check("and the product's own phrase, Hey Atlas (2026-12-12)",
              wcalls == [False, True, False] and got.get("changed") is True, repr((wcalls, got)))
        wcalls.pop()
        got, _s, _e, _w = run_tool("the wake word", "maybe")
        check("a value that is not on/off is refused and nothing runs",
              wcalls == [False, True] and "on" in str(got.get("error", "")),
              repr((wcalls, got)))
        got, _s, _e, _w = run_tool("which browser Atlas uses", "headless")
        check("which browser Atlas uses is reachable, by name",
              bcalls == ["headless"] and got.get("changed") is True, repr((bcalls, got)))
        got, _s, _e, _w = run_tool("the browser mode", "the windowless one")
        check("and by the apps' own word for the mode",
              bcalls == ["headless", "headless"], repr(bcalls))
        got, _s, _e, _w = run_tool("the browser mode", "zzz")
        check("an unknown browser is refused with the real ones, changing nothing",
              bcalls == ["headless", "headless"]
              and "not one of the browsers" in str(got.get("error", "")), repr(got))
    finally:
        R.set_wake_word, R.set_browser_mode = real_w, real_b


def t_the_one_moment_switch_is_reachable_and_cardless():
    """2026-11-01, the owner's own ask: "id like the ability to tell jarvis in
    jarvis live to adjust any settings, includimg no longer saying one moment
    while it comprehends or calculates something".

    Driven here through the REAL tool (`_settings_call`), the REAL setter and
    jarvis_voice_flow's REAL state, in this suite's temporary config folder -
    no recording stand-in, so what is measured is the switch the apps read, not
    a promise about it. Before this change the row was in NOT_BY_ASKING: the
    same call was answered "I cannot change that by asking", which is the
    refusal this test replaces.

    The temporary folder is checked first, because this suite's whole safety is
    that it can never reach the owner's own settings (see its module docstring).
    If the voice module's path were anywhere else, this SKIPs rather than
    writing there - a check that could not run is never a pass."""
    import jarvis_voice_flow as VF
    here = str(VF.settings_path()).lower()
    if not here.startswith(str(_TMP).lower()):
        skipped("the one_moment switch is driven for real",
                f"jarvis_voice_flow would write {VF.settings_path()}, which is not this "
                f"suite's temporary folder - nothing was touched")
        return
    check("before: the PC has \"One moment.\" on", VF.one_moment_enabled() is True,
          repr(VF.settings()))
    got, _steps, _events, w = run_tool("saying one moment", "off")
    check("the model's own words reach the switch (not the page-only refusal)",
          got.get("ok") is True and got.get("changed") is True
          and got.get("setting") == "one_moment", repr(got))
    check("and the PC's own answer really changed", VF.one_moment_enabled() is False,
          repr(VF.settings()))
    check("no card was raised, in either direction", w.cards == 0, repr(w.cards))
    check("the answer is the setter's own sentence, never invented here",
          "One moment" in str(got.get("said") or ""), repr(got.get("said")))
    check("the clip route now refuses it, with the reason",
          VF.moment().get("ok") is False and "asked Atlas" in VF.moment().get("why", ""),
          repr(VF.moment()))
    got2, _s2, _e2, w2 = run_tool("the one moment message", "on")
    check("...and the other direction puts it back",
          got2.get("changed") is True and VF.one_moment_enabled() is True
          and w2.cards == 0, (repr(got2), repr(VF.settings())))
    check("the switch is a real BoolSetting with its own setter, not a special case",
          R.find_bool_setting_words("saying one moment") is not None
          and R.find_bool_setting_words("saying one moment").set is R.set_one_moment)
    signs = gate_signs_in((HERE / "jarvis_settings_registry.py").read_text(encoding="utf-8"),
                          "set_one_moment")
    check("set_one_moment raises no card of its own", signs == [], repr(signs))


# --------------------------------------------------------------------------
#   8. The undo receipt the registry already promised (2026-11-03, M8)
# --------------------------------------------------------------------------

class _Switch:
    """A stand-in switch whose answer depends on the direction, so a reversal
    can be told from the change it reverses."""

    def __init__(self, waiting: bool = False, ok: bool = True):
        self.calls = []
        self.waiting = waiting
        self.ok = ok

    def set_(self, on, *, peer=None, local=None):
        self.calls.append(bool(on))
        return R.Outcome(self.ok, "It is on now." if on else "It is off now.",
                         waiting=self.waiting)

    def setting(self, key="a test setting"):
        return R.BoolSetting(key, (key,), None, self.set_)


class _SchedStub:
    """`answer()`'s three scheduler calls: nothing is written anywhere."""

    def __init__(self):
        self.commands, self.forgotten = [], []

    def mark_command(self, text):
        self.commands.append(text)

    def forget_set(self, cid):
        self.forgotten.append(cid)

    def last_set(self, cid, now):
        return None


def t_a_cardless_change_leaves_one_receipt_and_undo_takes_it_back_once():
    """`changeable_words()` has told the owner 'say "undo" in the same chat if
    you change your mind' since the registry was written. Until 2026-11-03 no
    settings change wrote a receipt at all, so that promise was false for
    almost every setting.

    Now: a CARDLESS change writes exactly one receipt, in the receipts database
    the apps already read; "undo" in that chat puts the previous value back
    through the SETTING'S OWN setter and says the setter's own sentence; a
    second "undo" refuses and changes nothing; another chat cannot take it.
    """
    import time

    import jarvis_receipts as RC

    switch = _Switch()
    other = _Switch()
    table = (switch.setting(key="a test setting"),
             other.setting(key="another test setting"))
    real = R.BOOL_SETTINGS
    R.BOOL_SETTINGS = tuple(real) + table
    conv, elsewhere = "settings-undo-0001", "settings-undo-0002"
    try:
        rows = len(RC.recent(200))
        first = Q._run_settings_bool({"key": "a test setting", "on": True}, None, None,
                                     conversation=conv)
        check("a cardless change still answers with the setter's own sentence",
              first is not None and first.reply == "It is on now.",
              None if first is None else first.reply)
        check("...the change really happened", switch.calls == [True], switch.calls)
        now_rows = RC.recent(200)
        check("...and it left exactly ONE receipt",
              len(now_rows) == rows + 1, (rows, len(now_rows)))
        newest = now_rows[0] if now_rows else {}
        check("...under the settings tool's own name",
              newest.get("tool_name") == Q.SETTINGS_RECEIPT_TOOL == AG.SETTINGS_TOOL,
              newest.get("tool_name"))
        check("...with a before that can be put back",
              newest.get("has_before") is True
              and (newest.get("before") or {}).get("value") is False,
              newest.get("before"))
        check("...and it is offered as undoable right now",
              RC.is_undoable(newest) is True, newest)

        wrong = Q._run_undo({"noun": None, "soft": False}, _SchedStub(), time.time(),
                            elsewhere)
        check("another chat cannot take it back",
              wrong is not None and wrong.reply == Q.UNDO_NOTHING_SAID
              and switch.calls == [True],
              (None if wrong is None else wrong.reply, switch.calls))

        undo = Q._run_undo({"noun": None, "soft": False}, _SchedStub(), time.time(), conv)
        check("'undo' puts the previous value back through the setting's OWN setter",
              switch.calls == [True, False], switch.calls)
        check("...and answers with the setter's own sentence for the reversal",
              undo is not None and undo.reply == "It is off now.",
              None if undo is None else undo.reply)
        again = Q._run_undo({"noun": None, "soft": False}, _SchedStub(), time.time(),
                            conv)
        check("a SECOND undo refuses and applies nothing",
              switch.calls == [True, False]
              and again is not None and again.reply != "It is off now."
              and "already" in again.reply.lower(),
              (None if again is None else again.reply, switch.calls))
        check("...and the receipt is marked undone, so no app offers it again",
              RC.get(newest.get("receipt_id", "")).get("undone") is True,
              RC.get(newest.get("receipt_id", "")))
        check("a refused reversal never says the setting changed",
              again is not None and "back" in again.reply.lower()
              and "changed nothing" not in again.reply,
              None if again is None else again.reply)
    finally:
        R.BOOL_SETTINGS = real


def t_a_carded_change_leaves_no_receipt_because_nothing_happened():
    """A carded change has not happened, so there is nothing to take back.

    Writing a receipt for it would be a receipt for a change that may never
    happen - and "undo" would then claim to put back something that never moved.
    """
    import jarvis_receipts as RC

    switch = _Switch(waiting=True)
    table = (switch.setting(key="a carded test setting"),)
    real = R.BOOL_SETTINGS
    R.BOOL_SETTINGS = tuple(real) + table
    conv = "settings-undo-0003"
    try:
        rows = len(RC.recent(200))
        res = Q._run_settings_bool({"key": "a carded test setting", "on": True},
                                   None, None, conversation=conv)
        check("the carded change reports waiting, in the setter's own words",
              switch.calls == [True] and res is not None
              and res.reply == "It is on now.",
              (switch.calls, None if res is None else res.reply))
        check("...and it wrote NO receipt", len(RC.recent(200)) == rows,
              (rows, len(RC.recent(200))))
        undo = Q._run_undo({"noun": None, "soft": False}, _SchedStub(),
                           __import__("time").time(), conv)
        check("...so 'undo' has nothing of its own to take back, and does not guess",
              undo is not None and undo.reply == Q.UNDO_NOTHING_SAID
              and switch.calls == [True],
              (None if undo is None else undo.reply, switch.calls))
    finally:
        R.BOOL_SETTINGS = real


def t_a_setter_that_writes_its_own_receipt_does_not_get_a_second():
    """ONE change, ONE receipt - even when the setting's own module records it.

    The Anti-Slop mode is the real case: `jarvis_antislop._change` writes a
    receipt after every write, so a spoken "set the anti-slop mode to after"
    already had one before this slice. The added receipt must therefore not
    pile a second row on top - and it must not promise a second undo either.
    """
    import time

    import jarvis_receipts as RC

    calls = []

    def set_(on, *, peer=None, local=None):
        calls.append(bool(on))
        RC.record("antislop", "the module's own receipt",
                  before={"mode": "before"}, after={"mode": "after"})
        return R.Outcome(True, "Done.")

    fake = R.BoolSetting("a self-receipted setting",
                         ("a self-receipted setting",), None, set_)
    real = R.BOOL_SETTINGS
    R.BOOL_SETTINGS = tuple(real) + (fake,)
    conv = "settings-undo-0004"
    try:
        rows = len(RC.recent(200))
        res = Q._run_settings_bool({"key": "a self-receipted setting", "on": True},
                                   None, None, conversation=conv)
        check("the change happened and answered with the setter's words",
              calls == [True] and res is not None and res.reply == "Done.",
              (calls, None if res is None else res.reply))
        newest = RC.recent(200)
        check("...it left exactly ONE receipt, not two", len(newest) == rows + 1,
              (rows, len(newest)))
        check("...and it is the module's own, under the module's own name",
              (newest[0] or {}).get("tool_name") == "antislop",
              (newest[0] or {}).get("tool_name"))
        undo = Q._run_undo({"noun": None, "soft": False}, _SchedStub(),
                           time.time(), conv)
        check("...so 'undo' claims nothing of its own here (the module's own "
              "restorer and its card do that)",
              undo is not None and undo.reply == Q.UNDO_NOTHING_SAID,
              None if undo is None else undo.reply)
    finally:
        R.BOOL_SETTINGS = real


def t_undo_carries_the_device_that_asked_so_a_phone_cannot_use_it():
    """The undo re-applies a value through the setting's OWN setter, so it must
    carry the address of the device that asked - otherwise "undo" would be a
    way for the phone to make a change the PC only may make (the small-approvals
    fingerprint is the real one)."""
    import time

    calls = []

    def set_(on, *, peer=None, local=None):
        calls.append((bool(on), peer))
        if peer != "127.0.0.1":
            return R.Outcome(False, "That can only be changed on your PC. Nothing "
                                    "was changed.", refused_pc_only=True)
        return R.Outcome(True, "It is on now." if on else "It is off now.")

    fake = R.BoolSetting("a PC-only test setting", ("a PC-only test setting",),
                         None, set_)
    real = R.BOOL_SETTINGS
    R.BOOL_SETTINGS = tuple(real) + (fake,)
    conv = "settings-undo-0005"
    try:
        Q._run_settings_bool({"key": "a PC-only test setting", "on": True}, "127.0.0.1",
                             "127.0.0.1", conversation=conv)
        check("the change itself was made from the PC",
              calls == [(True, "127.0.0.1")], calls)
        phone = Q._run_undo({"noun": None, "soft": False}, _SchedStub(), time.time(),
                            conv, peer="10.0.0.5", local="127.0.0.1")
        check("...and the phone's undo reaches the setter WITH the phone's address",
              calls == [(True, "127.0.0.1"), (False, "10.0.0.5")], calls)
        check("...is refused in the setter's own words",
              phone is not None and "only be changed on your PC" in phone.reply,
              None if phone is None else phone.reply)
        check("...and nothing was put back for it", len(calls) == 2, calls)
    finally:
        R.BOOL_SETTINGS = real


def t_the_receipt_is_persisted_and_a_restart_can_still_put_it_back():
    """The receipt is a ROW, not a promise: after a restart the in-memory
    callable is gone, so the reversal must come from the before snapshot
    through the restorer registered under the tool's own name."""
    import jarvis_receipts as RC

    switch = _Switch()
    real = R.BOOL_SETTINGS
    R.BOOL_SETTINGS = tuple(real) + (switch.setting(key="a test setting"),)
    conv = "settings-undo-0006"
    try:
        Q._run_settings_bool({"key": "a test setting", "on": True}, None, None,
                             conversation=conv)
        rows = RC.recent(1)
        rid = str((rows[0] or {}).get("receipt_id") or "") if rows else ""
        check("the change wrote a receipt row with an id", bool(rid), rid)
        check("...naming an importable restorer, so a new process can find it",
              str((rows[0] or {}).get("undo_callable") or "")
              == "jarvis_quick._restore_settings_change",
              (rows[0] or {}).get("undo_callable"))
        saved = dict(RC._CALLABLES)
        RC._CALLABLES.clear()          # a new process: the closure is gone
        try:
            out = RC.undo(rid)
        finally:
            RC._CALLABLES.update(saved)
        check("...so a restart still puts the value back, from the snapshot",
              out.get("ok") is True and out.get("path") == "snapshot", out)
        check("...through the setting's own setter",
              switch.calls == [True, False], switch.calls)
    finally:
        R.BOOL_SETTINGS = real


def t_undo_nothing_says_nothing_is_mine_to_take_back():
    """The sentence itself, because its OLD wording became untrue.

    "Nothing of mine to cancel." reads as "you changed nothing", which is
    exactly wrong after a carded setting was approved: that change is real, and
    has no receipt on purpose. The new sentence claims only what is true.
    """
    check("the refusal no longer says nothing was changed",
          Q.UNDO_NOTHING_SAID != "Nothing of mine to cancel."
          and "take back" in Q.UNDO_NOTHING_SAID, Q.UNDO_NOTHING_SAID)
    real = R.BOOL_SETTINGS
    try:
        R.BOOL_SETTINGS = tuple(real)
        got = Q._run_undo({"noun": None, "soft": False}, _SchedStub(), 0.0, None)
        check("...and with nothing recorded it is still ONE plain sentence",
              got is not None and got.reply == Q.UNDO_NOTHING_SAID
              and got.reply.count(".") == 1,
              None if got is None else got.reply)
    finally:
        R.BOOL_SETTINGS = real


# --------------------------------------------------------------------------
#   9. The 2026-11-03 audit's BUG 1: an undo must hand the setter its VALUE
#      (the suites above missed it: they drive a bool with a stub setter)
# --------------------------------------------------------------------------

class _Owners:
    """The ten modules the eleven named-choice rows own, kept in memory.

    WHY A STAND-IN AND NOT THE REAL MODULES. Two of the eleven cannot run at a
    test desk at all: `focus_preset` really applies a preset and raises a
    model-switch card, and the face needs the running server's appearance
    patch. The rest would need a voices pack, a Manner contract and a schedule
    file - state this suite must not read or write.

    So each module is replaced by a stand-in that keeps ONE value and is read
    by exactly the functions `ChoiceSetting.now()` calls and written by exactly
    the function that row's setter calls. Both sides therefore see the same
    value, and every stand-in ACCEPTS ITS MODULE'S REAL VALUES AND REFUSES
    ANYTHING ELSE (a mode id, a voice id, a preset id, a face id, the two
    approval modes). That is what makes the old word-for-value bug fail here
    instead of passing quietly: the receipt used to store the display word
    ("stop early", "Arc", "skip"), and these setters refuse it exactly as the
    real ones did.
    """

    _ABSENT = object()

    MODES = {"handoff_mode": ("stop_early", "keep_offering"),
             "handoff_front": ("leave_in_place", "bring_to_front")}
    VOICES = {"am_heart": "American (female) - Heart",
              "am_sky": "American (female) - Sky"}
    PERSONALITIES = {"warm_peer": ("Warm Collaborator", ("warm",)),
                     "tactical_ops": ("Plain Tactician", ("plain",))}
    PRESETS = (("coding", "Coding Focus"), ("writing", "Long-Form Writing"))
    FACES = (("arc", "Arc"), ("redpanda", "Red Panda"))
    TODO_WORDS = ({"value": "rollover", "label": "Daily rollover"},
                  {"value": "day", "label": "Day by day"})

    def __init__(self):
        #: key -> the VALUE the row's setter takes, which is what each module
        #: really stores (the mode id, the voice id, ...). `small_approvals` is
        #: the BOOL its signature asks for, mapped to a mode by the stand-in.
        self.state = {
            "mic_press": "queue",
            "handoff_mode": "keep_offering",
            "handoff_front": "bring_to_front",
            "voice_speed": "normal",
            "voice_speaker": "am_heart",
            # 2026-12-21: the voice that reads the owner's own messages.
            "voice_mine": "same",
            "personality": "warm_peer",
            "focus_preset": "coding",
            "face": "arc",
            "antislop_mode": "during",
            "small_approvals": False,      # jarvis_owner_check.MODE_SMALL
            "todo_carryover": "day",
            # 2026-11-25: the typed answer's layout joined the named-choice
            # rows; its stand-in keeps the module's own three values.
            "answer_style": "auto",
            "update_check_failure": "warn",
            # 2026-12-26: how much GitHub cards explain; the stand-in keeps the
            # module's own two levels.
            "github_explain": "beginner",
            # 2026-12-12: the coaching push dial; the stand-in keeps the
            # module's own three positions.
            "coaching_push": "gentle",
            # 2026-12-30: the skepticism level.
            "skepticism": "off",
            # 2026-12-02: the ten voice-check rows. Keyed by the REGISTRY key;
            # the stand-in stores them under jarvis_voice's own mode names.
            "voice_strictness": "very_strict",
            "voice_private_answers": "private_on_screen",
            "voice_memory_answers": "memory_on_screen",
            "voice_sensitive_memory_answers": "sensitive_on_screen",
            "hands_free_voice_trust": "button_only",
            "hands_free_screen_answers": "screen_on_screen",
            "hands_free_live_start": "live_like_hey_jarvis",
            "live_end_rule": "live_end_app_lock",
            "voice_id_model_choice": "titanet",
            # 2026-12-15: the eight answer-button choices. Keyed by the
            # REGISTRY key; the stand-in keeps the module's own defaults.
            "answer_buttons_show": "on",
            "answer_buttons_count": "auto",
            "answer_buttons_detail": "auto",
            "answer_buttons_pick": "auto",
            "answer_buttons_often": "auto",
            "answer_buttons_other": "on",
            "answer_buttons_kinds": "all",
            "answer_buttons_layout": "auto",
            # 2026-12-26: the four quiet chat tools.
            "answer_buttons_again": "on",
            "answer_buttons_follow": "off",
            "answer_buttons_reply": "on",
            "answer_buttons_side": "on",
            # 2026-12-12: how many suggestions Atlas makes on its own - the
            # `nudges_per_day` limits row, 0, 1 or 3. Stored as the row's int.
            "nudges_per_day": 3,
            # 2026-12-13: how many earlier questions Atlas re-reads, a
            # `jarvis_limits` row; the stand-in keeps the row's own number.
            "chat_history_exchanges": 30,
            # ... and the one total cap on remembered text, another row.
            "memory_total_chars": 6000,
            # 2026-12-13: where "open Spotify" opens from Live on the phone
            # (the owner's pick 5A). Stored by jarvis_live's own one writer.
            "live_phone_open_apps": "phone",
            # 2026-12-12: how easily "Hey Atlas" wakes. Read from the wake
            # module, not jarvis_voice, but staged through the same route.
            "wake_sensitivity": "normal",

            # 2026-12-13: model auto-pick's pin and return time, two
            # jarvis_limits rows. The stand-in keeps the row's own VALUE.
            "model_pick_mode": 2,
            "model_pick_pin": 0,
            "model_pick_idle": 10,
            "model_pick_move_up": 2,

            # 2026-12-14: two rows of the limits table with named choices
            # (Live speed, and Quick/Balanced/Patient). Their stand-in is a
            # jarvis_limits that keeps the number each one stores.
            "live_speed": 2,
            "live_finish_wait": 1500,

            # 2026-12-19: what happens after the owner takes over a job Atlas
            # is doing in another program (jarvis_hands_off's own two words).
            "hands_off_after": "ask",
            # 2026-12-12: how often the check-in list is looked at. The row's
            # VALUE is the hour count as a string; the module stores an int.
            "checkin_every": "6",
            # 2026-12-19: Atlas Live's cloud and speak-up options, written
            # through jarvis_live_cloud.set_option and read through setting().
            "live_cloud_brain": "local",
            "live_cloud_voice": "local",
            "live_cloud_approval": "each_time",
            "live_speak_up": "never",
            "live_cloud_tools": "on_pc",
            "live_cloud_results": "private_safe",
            # 2026-12-26: what Atlas does when a Live answer is slow.
            "live_slow_answers": "ask",
        }
        self.calls = []
        self._saved = {}

    # ---- the stand-in modules' functions -------------------------------
    def _mic_press(self, mode):
        self.state["mic_press"] = str(mode)
        return True, False, "Changed."

    def _handoff(self, which, mode):
        self.calls.append((which, mode))
        if mode not in self.MODES[which]:
            said = ('Choose "Stop early" or "Keep offering it".' if which == "handoff_mode"
                    else 'Choose "Leave it where it is" or "Bring it to the front".')
            return 400, {"ok": False, "error": said}
        self.state[which] = mode
        return 200, {"ok": True, "said": f"{mode} now."}

    def _voice(self, body, field, allowed, key):
        value = str((body or {}).get(field) or "")
        self.calls.append((key, value))
        if value not in allowed:
            return 400, {"ok": False, "message": f"{value!r} is not a {field}."}
        self.state[key] = value
        return 200, {"ok": True, "said": f"{field}: {value}."}

    def _personality(self, pid, *, keep_dials=False):
        self.calls.append(("personality", pid))
        if pid not in self.PERSONALITIES:
            return False, "I do not have a personality called that."
        self.state["personality"] = pid
        return True, f"Personality: {self.PERSONALITIES[pid][0]}."

    def _preset(self, body):
        pid = str((body or {}).get("preset") or "")
        self.calls.append(("focus_preset", pid))
        if pid not in dict(self.PRESETS):
            return 400, {"ok": False, "message": "I do not have a preset called that."}
        self.state["focus_preset"] = pid
        return 200, {"ok": True, "said": f"Preset: {dict(self.PRESETS)[pid]}."}

    #: The jarvis_limits rows a named choice writes, with each row's choices.
    _LIMIT_ROWS = {"chat_history_exchanges": (10, 20, 30, 40, 60),
                   "memory_total_chars": (2000, 4000, 6000, 8000, 12000)}

    def _history_limit(self, body, *, peer=None, local=None):
        key = (body or {}).get("key")
        value = (body or {}).get("value")
        self.calls.append((key, value))
        if key not in self._LIMIT_ROWS or value not in self._LIMIT_ROWS[key]:
            return 400, {"ok": False, "error": "Choose one of the row's own numbers."}
        self.state[key] = value
        if key == "chat_history_exchanges":
            return 200, {"ok": True, "said": f"Earlier questions Atlas re-reads is now {value} questions."}
        return 200, {"ok": True, "said": f"{key} is now {value}."}

    def _antislop_mode(self, mode):
        self.calls.append(("antislop_mode", mode))
        if mode not in ("during", "after"):
            raise ValueError('The Anti-Slop mode is "during" or "after".')
        self.state["antislop_mode"] = mode
        return {"ok": True, "said": f"Anti-Slop mode: {mode}."}

    def _answer_buttons(self, body):
        """`jarvis_answer_buttons.handle_set`'s own contract: (ok, said)."""
        import jarvis_answer_buttons as _real_jab
        (key, value), = body.items()
        self.calls.append(("answer_buttons_" + key, value))
        if value not in _real_jab.CHOICES.get(key, ()):
            return False, "That isn't one of the choices."
        self.state["answer_buttons_" + key] = value
        return True, "Done."
    def _limits_change(self, body, *, peer=None, local=None):
        key = str((body or {}).get("key") or "")
        value = (body or {}).get("value")
        self.calls.append((key, value))
        if key != "nudges_per_day" or value not in (0, 1, 3):
            return 400, {"ok": False, "error": "That has to be 0, 1 or 3."}
        self.state["nudges_per_day"] = value
        return 200, {"ok": True, "said": f"Suggestions: {value} a day."}

    def _github_explain(self, value):
        """`jarvis_github.set_explain_level`'s contract: (status, body)."""
        self.calls.append(("github_explain", value))
        if value not in ("beginner", "experienced"):
            return 400, {"ok": False, "error": "Say beginner or experienced."}
        self.state["github_explain"] = value
        return 200, {"ok": True, "said": f"GitHub cards: {value}."}

    def _skepticism(self, body):
        value = str((body or {}).get("skepticism") or "")
        self.calls.append(("skepticism", value))
        if value not in ("off", "gentle", "firm"):
            return 400, {"ok": False, "error": "no such level"}
        self.state["skepticism"] = value
        return 200, {"ok": True, "said": f"Skepticism: {value}."}

    def _answer_style(self, body):
        """`jarvis_answer_style.handle_set`'s own contract: (ok, now, said).

        The real module refuses a made-up style with a ValueError; this
        stand-in refuses by returning ok=False, which is the shape
        `set_answer_style` turns into a refusal, so the display word can never
        pass for the VALUE here either.
        """
        value = str((body or {}).get("style") or "")
        self.calls.append(("answer_style", value))
        if value not in ("auto", "bullets", "prose"):
            return False, self.state["answer_style"], (
                "Choose bullet points when it helps, always bullet points, or "
                "plain paragraphs.")
        self.state["answer_style"] = value
        return True, value, f"Answer layout: {value}."

    def _update_choice(self, body):
        value = str((body or {}).get("on_failed_check") or "")
        self.calls.append(("update_check_failure", value))
        if value not in ("warn", "undo"):
            return 400, {"ok": False, "error": "warn or undo"}
        self.state["update_check_failure"] = value
        return 200, {"ok": True, "on_failed_check": value}

    def _coaching(self, value):
        """`jarvis_coaching.handle_set`'s own contract: (ok, now, said). A
        made-up position is refused, so a display word cannot pass for the
        value here either."""
        value = str(value or "")
        self.calls.append(("coaching_push", value))
        if value not in ("off", "gentle", "firm"):
            return False, self.state["coaching_push"], (
                "Coaching can be off, gentle or firm.")
        self.state["coaching_push"] = value
        return True, value, f"Coaching is {value} now."

    VOICE_MODES = {
        "strictness": ("voice_strictness", ("very_strict", "balanced")),
        "privacy": ("voice_private_answers", ("private_on_screen", "voice_is_enough")),
        "memory": ("voice_memory_answers", ("memory_on_screen", "memory_aloud")),
        "sensitive_memory": ("voice_sensitive_memory_answers",
                             ("sensitive_on_screen", "sensitive_aloud")),
        "hands_free": ("hands_free_voice_trust", ("button_only", "same_as_button")),
        "hands_free_screen": ("hands_free_screen_answers",
                              ("screen_on_screen", "screen_aloud")),
        "hands_free_live": ("hands_free_live_start",
                            ("live_like_hey_jarvis", "live_button_start_only",
                             "live_trust_fully")),
        "live_end": ("live_end_rule", ("live_end_app_lock", "live_end_windows_lock")),
        "voice_id_model": ("voice_id_model_choice", ("titanet", "resnet221")),
    }

    #: Staged through the same route, but stored by the wake module.
    WAKE_MODES = {"wake_sensitivity": ("wake_sensitivity",
                                       ("more_sensitive", "normal", "fewer_false_wakes"))}

    def _voice_settings(self):
        return {mode: self.state[key] for mode, (key, _v) in self.VOICE_MODES.items()}

    def _voice_stage(self, body):
        """`jarvis_voice_enroll.stage`'s own contract for a setting body."""
        import json as _json
        doc = _json.loads(body.decode("utf-8"))
        mode, value = doc.get("mode"), doc.get("value")
        modes = {**self.VOICE_MODES, **self.WAKE_MODES}
        if mode not in modes or value not in modes[mode][1]:
            return 400, {"error": "send one of the real values"}
        key = modes[mode][0]
        self.calls.append((key, value))
        self.state[key] = value
        return 200, {"ok": True, "changed": True, "pending": False,
                     "message": "Done - that applies now."}

    def _face(self, face_id):
        self.calls.append(("face", face_id))
        ids = [fid for fid, _name in self.FACES]
        if str(face_id) not in ids:
            return 400, {"error": "unknown face",
                         "faces": [name for _fid, name in self.FACES]}
        self.state["face"] = str(face_id)
        return 200, {"ok": True, "said": "Face set."}

    def _approvals_mode(self):
        return "risky" if self.state["small_approvals"] else "small"

    def _set_approvals_mode(self, mode):
        self.calls.append(("small_approvals", mode))
        self.state["small_approvals"] = (str(mode) != "small")
        return str(mode)

    def _set_todo_mode(self, mode):
        self.calls.append(("todo_carryover", mode))
        if str(mode) not in ("rollover", "day"):
            raise ValueError("The to-do list mode is rollover or day.")
        self.state["todo_carryover"] = str(mode)
        return str(mode)

    def _checkin_set_every(self, hours):
        self.calls.append(("checkin_every", hours))
        try:
            n = int(hours)
        except (TypeError, ValueError):
            n = -1
        if isinstance(hours, bool) or n not in (1, 2, 3, 4, 6, 8, 12, 24):
            return 400, {"ok": False, "error": "pick one of the real choices"}
        self.state["checkin_every"] = str(n)
        return 200, {"ok": True, "message": f"Every {n} hours now."}
    LIVE_CLOUD = {"brain": ("live_cloud_brain", ("local", "free", "free_plus_paid")),
                  "voice": ("live_cloud_voice", ("local", "gemini_free")),
                  "approval": ("live_cloud_approval", ("each_time", "once_per_session", "standing")),
                  "speak_up": ("live_speak_up", ("never", "pauses", "urgent")),
                  "tools": ("live_cloud_tools", ("on_pc", "cloud_asks")),
                  "results": ("live_cloud_results", ("private_safe", "any_with_card")),
                  "slow": ("live_slow_answers", ("said", "ask", "hand_off"))}

    def _live_cloud_set(self, name, choice, *, gate_check=None):
        key, allowed = self.LIVE_CLOUD.get(name, ("", ()))
        self.calls.append((key, choice))
        if choice not in allowed:
            return 400, {"ok": False, "error": "unknown choice"}
        self.state[key] = choice
        return 200, {"ok": True, "changed": True, "said": f"{key}: {choice}."}

    def _set_open_apps(self, value):
        self.calls.append(("live_phone_open_apps", value))
        value = str(value or "").strip().lower()
        if value not in ("phone", "pc"):
            return {"ok": False, "error": "say phone or PC"}
        changed = value != self.state["live_phone_open_apps"]
        self.state["live_phone_open_apps"] = value
        return {"ok": True, "changed": changed, "on": value, "message": "Done."}

    def _hands_off_after(self, choice):
        self.calls.append(("hands_off_after", choice))
        if choice not in ("ask", "resume"):
            raise ValueError('Say "ask me first" or "carry on by itself".')
        self.state["hands_off_after"] = choice
        return {"ok": True, "enabled": False, "after": choice, "said": f"After: {choice}."}

    def _todo_get(self):
        owner = self

        class _Stored:
            def todo_mode(self_inner):
                return owner.state["todo_carryover"]

        return _Stored()

    # ---- the modules themselves ----------------------------------------
    def modules(self):
        import types
        import dataclasses as _dc
        out = {}

        mp = types.ModuleType("jarvis_mic_press")
        mp.mode = lambda: self.state["mic_press"]
        mp.request_from_chat = self._mic_press
        out["jarvis_mic_press"] = mp

        hm = types.ModuleType("jarvis_handoff_mode")
        hm.view = lambda: {"mode": self.state["handoff_mode"]}
        hm.request = lambda mode: self._handoff("handoff_mode", str(mode))
        out["jarvis_handoff_mode"] = hm

        hf = types.ModuleType("jarvis_handoff_front")
        hf.view = lambda: {"mode": self.state["handoff_front"]}
        hf.request = lambda mode: self._handoff("handoff_front", str(mode))
        out["jarvis_handoff_front"] = hf

        jv = types.ModuleType("jarvis_voices")
        jv.speed_view = lambda: {"choice": self.state["voice_speed"]}
        jv.set_speed = lambda body: self._voice(
            body, "speed", ("slower", "normal", "faster"), "voice_speed")
        jv.speaker_view = lambda: {
            "choice": self.state["voice_speaker"],
            "choices": [{"id": pid, "label": label} for pid, label in self.VOICES.items()]}
        jv.set_speaker = lambda body: self._voice(
            body, "speaker", tuple(self.VOICES), "voice_speaker")
        jv.mine_rows = lambda: [{"id": "same", "label": "Same as Atlas"}] + [
            {"id": pid, "label": label} for pid, label in self.VOICES.items()]
        jv.set_mine = lambda body: self._voice(
            body, "voice", tuple(r["id"] for r in jv.mine_rows()), "voice_mine")
        jv.mine_view = lambda: {"choice": self.state["voice_mine"], "choices": jv.mine_rows()}
        out["jarvis_voices"] = jv

        mn = types.ModuleType("jarvis_manner")
        mn.all_personalities = lambda: [
            {"id": pid, "title": title, "aliases": list(aliases)}
            for pid, (title, aliases) in self.PERSONALITIES.items()]
        mn.current_personality = lambda conversation_id=None: self.state["personality"]
        mn.preset = lambda pid: ({"id": pid,
                                  "title": self.PERSONALITIES[pid][0]}
                                 if pid in self.PERSONALITIES else None)
        mn.set_personality = self._personality
        mn.SKEPTIC_SAID = {k: f"Skepticism: {k}." for k in ("off", "gentle", "firm")}
        mn.skepticism_level = lambda: self.state["skepticism"]
        mn.handle_set = self._skepticism
        out["jarvis_manner"] = mn

        jp = types.ModuleType("jarvis_presets")
        jp.PRESETS = [_dc.make_dataclass("P", ["id", "title"])(pid, title)
                      for pid, title in self.PRESETS]
        jp.choice = lambda: self.state["focus_preset"]
        jp.by_id = lambda pid: next((p for p in jp.PRESETS if p.id == pid), None)
        jp.apply_from_body = self._preset
        out["jarvis_presets"] = jp

        av = types.ModuleType("jarvis_antislop")
        av.get_state = lambda: {"mode": self.state["antislop_mode"]}
        av.set_mode = self._antislop_mode
        out["jarvis_antislop"] = av

        # The typed answer's layout (2026-11-25): read through the module's own
        # `current()` and written through its own `handle_set`, exactly the two
        # functions the registry's row and its setter call.
        asty = types.ModuleType("jarvis_answer_style")
        # The module's own constants, because the row's `choices` callable is
        # `_answer_style_choices()` and maps these labels to the ids. Without
        # them the callable raises and `options()` comes back empty.
        asty.AUTO, asty.BULLETS, asty.PROSE = "auto", "bullets", "prose"
        asty.STYLES = ("auto", "bullets", "prose")
        asty.LABEL = {"auto": "Bullet points when it helps (default)",
                      "bullets": "Always bullet points for a list",
                      "prose": "Plain paragraphs, never bullets"}
        asty.current = lambda: self.state["answer_style"]
        asty.handle_set = self._answer_style
        out["jarvis_answer_style"] = asty

        gh = types.ModuleType("jarvis_github")
        gh.explain_level = lambda: self.state["github_explain"]
        gh.set_explain_level = self._github_explain
        out["jarvis_github"] = gh

        # The update's one choice (2026-12-24): read and written through the
        # two functions the registry's row and its setter call.
        up = types.ModuleType("jarvis_update")
        up.update_preferences = lambda: {
            "on_failed_check": self.state["update_check_failure"], "problem": None}
        up.change_setting = self._update_choice
        out["jarvis_update"] = up

        # The answer buttons' eight choices (2026-12-15): the module's own
        # value lists and labels, stored here so the round trip is measured.
        import jarvis_answer_buttons as _real_jab
        jab = types.ModuleType("jarvis_answer_buttons")
        jab.CHOICES = _real_jab.CHOICES
        jab.LABELS = _real_jab.LABELS
        jab._ALIASES = _real_jab._ALIASES
        jab.current = lambda: {k: self.state["answer_buttons_" + k]
                               for k in _real_jab.CHOICES}
        jab.handle_set = self._answer_buttons
        out["jarvis_answer_buttons"] = jab
        # The coaching push dial (2026-12-12): read through the module's own
        # `push()` and written through its own `handle_set`, the two functions
        # the registry's row and its setter call.
        co = types.ModuleType("jarvis_coaching")
        co.OFF, co.GENTLE, co.FIRM = "off", "gentle", "firm"
        co.PUSHES = ("off", "gentle", "firm")
        co.LABEL = {"off": "Off - no coaching nudges", "gentle": "Gentle (default)", "firm": "Firm"}
        co.push = lambda: self.state["coaching_push"]
        co.handle_set = self._coaching
        out["jarvis_coaching"] = co

        oc = types.ModuleType("jarvis_owner_check")
        oc.MODE_SMALL, oc.MODE_RISKY, oc.MODE_EVERY = "small", "risky", "every"
        oc.approvals_mode = self._approvals_mode
        oc.set_approvals_mode = self._set_approvals_mode
        oc.from_this_pc = lambda peer, local=None, own=None: True
        out["jarvis_owner_check"] = oc

        js = types.ModuleType("jarvis_schedule")
        js.UNDO_WINDOW = 600.0
        js.TODO_MODE_WORDS = tuple(self.TODO_WORDS)
        js.get = self._todo_get
        js.set_todo_mode_here = self._set_todo_mode
        out["jarvis_schedule"] = js

        vc = types.ModuleType("jarvis_voice")
        vc.settings = self._voice_settings
        out["jarvis_voice"] = vc

        # Live's "where apps open" row (2026-12-13): the REAL jarvis_live with
        # only its one reader and one writer stood in, so nothing else the
        # turn reads from Live changes.
        import jarvis_live as _real_live
        lv = types.ModuleType("jarvis_live")
        lv.__dict__.update({k: v for k, v in vars(_real_live).items()
                            if not k.startswith("__")})
        lv.open_apps_on = lambda: self.state["live_phone_open_apps"]
        lv.set_open_apps_on = self._set_open_apps
        out["jarvis_live"] = lv
        ww = types.ModuleType("jarvis_wakeword")
        ww.sensitivity = lambda: self.state["wake_sensitivity"]
        out["jarvis_wakeword"] = ww

        # Hands off (2026-12-19): read through `after()` and written through
        # `set_after()`, the two functions the registry's row and setter call.
        ho = types.ModuleType("jarvis_hands_off")
        ho.after = lambda: self.state["hands_off_after"]
        ho.set_after = self._hands_off_after
        out["jarvis_hands_off"] = ho

        lc = types.ModuleType("jarvis_live_cloud")
        lc.set_option = self._live_cloud_set
        lc.setting = lambda name: self.state[self.LIVE_CLOUD[name][0]]
        out["jarvis_live_cloud"] = lc

        ve = types.ModuleType("jarvis_voice_enroll")
        ve.stage = self._voice_stage
        out["jarvis_voice_enroll"] = ve

        # The limits rows (2026-12-13/14): chat history and the memory cap
        # (`_LIMIT_ROWS`), and Live speed with how quickly Live answers - read
        # through `find` + `value_of` and written through `change`, the three
        # functions the registry's rows and setters call. Only one
        # `jarvis_limits` stand-in can be installed, so it answers all four.
        lim = types.ModuleType("jarvis_limits")
        lim_rows = {
            "live_speed": types.SimpleNamespace(key="live_speed", choices=(1, 2, 3),
                                                labels=("Fastest", "Balanced", "Best answers")),
            "live_finish_wait": types.SimpleNamespace(key="live_finish_wait",
                                                      choices=(900, 1500, 2500),
                                                      labels=("Quick", "Balanced", "Patient")),
        }
        lim.find = lambda key: (lim_rows.get(key) or
                                (types.SimpleNamespace(key=key)
                                 if key in self._LIMIT_ROWS or key == "nudges_per_day" else None))
        lim.value_of = lambda row: self.state.get(row.key)

        def _change(body, *, peer=None, local=None):
            if (body or {}).get("key") in self._LIMIT_ROWS:
                return self._history_limit(body, peer=peer, local=local)
            if (body or {}).get("key") == "nudges_per_day":
                return self._limits_change(body, peer=peer, local=local)
            return self._limit_change(body, peer=peer, local=local)
        lim.change = _change
        out["jarvis_limits"] = lim

        cl = types.ModuleType("jarvis_checkin_list")
        cl.load = lambda: {"every_hours": int(self.state["checkin_every"])}
        cl.set_every = self._checkin_set_every
        out["jarvis_checkin_list"] = cl

        bo = types.ModuleType("jarvis_backoff")
        bo.daily_cap = lambda: self.state["nudges_per_day"]
        out["jarvis_backoff"] = bo

        hud = types.ModuleType("jarvis_hud")
        hud._appearance_faces = lambda: [{"id": fid, "name": name}
                                         for fid, name in self.FACES]
        hud._appearance_view = lambda: {"readable": True, "face": self.state["face"]}
        hud._appearance_set_face = self._face
        out["jarvis_hud"] = hud

        # Model auto-pick's two named-choice rows (2026-12-13) live in
        # jarvis_limits. The stand-in answers for THOSE two rows only, through
        # the real rows (words, choices), and hands every other key to the
        # real module, so no other row of this suite changes.
        import jarvis_limits as real_lim
        lim = types.ModuleType("jarvis_limits")
        # 2026-12-19: the one model-pick setting joined them, and main's
        # chat-history and memory-cap stand-in (`_LIMIT_ROWS`) is folded in
        # here, because only one `jarvis_limits` stand-in can be installed.
        mine = {"model_pick_mode": "model_pick_mode",
                "model_pick_pin": "model_pick_pin",
                "model_pick_idle_minutes": "model_pick_idle",
                "model_pick_move_up": "model_pick_move_up"}

        # 2026-12-14: Live speed and how quickly Live answers are folded in
        # too (their stand-in keeps the number each one stores), for the same
        # one-stand-in reason (the merge of 2026-12-20).
        live_rows = ("live_speed", "live_finish_wait")

        def _value_of(row):
            if getattr(row, "key", None) in self._LIMIT_ROWS:
                return self.state[row.key]
            if getattr(row, "key", None) in live_rows:
                return self.state[row.key]
            if getattr(row, "key", None) == "nudges_per_day":
                return self.state["nudges_per_day"]
            if getattr(row, "key", None) in mine:
                return self.state[mine[row.key]]
            return real_lim.value_of(row)

        def _change(body, *, peer=None, local=None):
            key = (body or {}).get("key")
            if key in self._LIMIT_ROWS:
                return self._history_limit(body, peer=peer, local=local)
            if key in live_rows:
                return self._limit_change(body, peer=peer, local=local)
            if key == "nudges_per_day":
                return self._limits_change(body, peer=peer, local=local)
            if key not in mine:
                return real_lim.change(body, peer=peer, local=local)
            row = real_lim.find(key)
            value = (body or {}).get("value")
            self.calls.append((key, value))
            if not isinstance(value, int) or value not in row.choices:
                return 400, {"ok": False, "error": "That is not one of the choices."}
            self.state[mine[key]] = value
            return 200, {"ok": True, "said": f"{row.title} is now {row.words(value)}."}

        lim.find = real_lim.find
        lim.value_of = _value_of
        lim.change = _change
        lim.LIMITS = real_lim.LIMITS
        out["jarvis_limits"] = lim

        # Reading new things (2026-12-26): its three choices, kept here.
        reading = types.ModuleType("jarvis_reading_log")

        class _LogError(Exception):
            pass

        def _set_new_reading(key, value):
            self.calls.append(("reading_" + key, value))
            self.state["reading_" + key] = value
            return f"{key}: {value}."

        for key, value in (("how_often", "nightly"), ("on_find", "briefing"), ("redo", "ask")):
            self.state.setdefault("reading_" + key, value)
        reading.LogError = _LogError
        reading.set_setting = _set_new_reading
        reading.load = lambda: {k: self.state["reading_" + k] for k in ("how_often", "on_find", "redo")}
        out["jarvis_reading_log"] = reading
        return out

    def _limit_change(self, body, *, peer=None, local=None):
        key, value = body.get("key"), body.get("value")
        if key not in ("live_speed", "live_finish_wait") or not isinstance(value, int):
            return 400, {"ok": False, "error": "not a value this row takes"}
        self.state[key] = value
        self.calls.append((key, value))
        return 200, {"ok": True, "said": f"{key} is now {value}."}

    def install(self):
        mods = self.modules()
        self._saved = {name: sys.modules.get(name, self._ABSENT) for name in mods}
        sys.modules.update(mods)
        return self

    def restore(self):
        for name, old in self._saved.items():
            if old is self._ABSENT:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old
        self._saved = {}


def t_every_named_choice_undoes_to_its_own_value_read_back_by_its_own_reader():
    """EVERY one of the ten CHOICE_SETTINGS rows: change it, undo it, read it.

    THE TEST THE 2026-11-03 AUDIT ASKED FOR. The audit's BUG 1 was invisible
    because the only undo test drove a BOOL with a stub setter: the receipt
    stored the row's DISPLAY WORD and the reversal handed that word to a setter
    that takes the VALUE. `small_approvals` came back with the fingerprint
    still required while the answer claimed success, and the face, both
    hand-off rows, the voice, the personality and the preset were refused.

    So this drives each row's REAL setter through the REAL receipt and the REAL
    "undo", then reads the value back through the ROW'S OWN READER
    (`current_value` -> `ChoiceSetting.now` -> the owning module) and requires
    it to equal what it was before. On the code before this fix, SEVEN of the
    ten fail: both hand-off rows, the voice, the personality, the focus preset,
    the face and `small_approvals`.

    THE STAND-INS ARE CARDLESS, ON PURPOSE, so the round trip can be measured.
    On a real PC three of these reversals raise the setting's own approval card
    and the value only goes back after that card is answered: `handoff_mode`
    back to "keep offering", `handoff_front` back to "bring it to the front",
    and `focus_preset` back to a preset (its switch_model card). Their cards are
    pinned by test_handoff_mode.py, test_handoff_front.py and
    test_presets_apply.py, and JARVIS-API §183 states the rule. What THIS test
    pins is the half that was broken and that no suite covered: the value the
    setter is handed is the row's own VALUE, never its display word.
    """
    import time

    import jarvis_receipts as RC

    owners = _Owners().install()
    try:
        check("the fixture covers every CHOICE_SETTINGS row",
              {c.key for c in R.CHOICE_SETTINGS} <= set(owners.state),
              sorted(set(owners.state)))
        for setting in R.CHOICE_SETTINGS:
            key = setting.key
            conv = f"settings-undo-choice-{key}"
            before_word = R.current_value(setting)
            before_value = owners.state.get(key)
            check(f"{key}: the row's own reader answers before the change",
                  before_word is not None, before_word)
            values = list(dict.fromkeys(setting.options().values()))
            change = next((v for v in values if v != before_value), None)
            check(f"{key}: the row offers a second value to change to",
                  change is not None, values)
            if change is None or before_word is None:
                continue
            res = Q._run_settings_choice({"key": key, "value": change}, None, None,
                                         conversation=conv)
            check(f"{key}: the change really happened",
                  owners.state.get(key) == change,
                  (change, owners.state.get(key), None if res is None else res.reply))
            rows = len(RC.recent(200))
            undo = Q._run_undo({"noun": None, "soft": False}, _SchedStub(),
                               time.time(), conv)
            check(f"{key}: the change left its one receipt",
                  rows >= 1 and undo is not None,
                  (rows, None if undo is None else undo.reply))
            check(f"{key}: 'undo' puts the setter's VALUE back",
                  owners.state.get(key) == before_value,
                  (before_value, owners.state.get(key),
                   None if undo is None else undo.reply))
            check(f"{key}: ...and the row's own reader says so",
                  R.current_value(setting) == before_word,
                  (before_word, R.current_value(setting),
                   None if undo is None else undo.reply))
    finally:
        owners.restore()


def t_small_approvals_undo_puts_the_fingerprint_rule_back():
    """The one row that LIED about it, checked on its own, in the owner's terms.

    "Ask for my fingerprint on the small cards too", then "undo": before this
    fix the answer said it worked and `jarvis_owner_check.approvals_mode()` was
    still MODE_RISKY, so the fingerprint stayed on every small card. The value
    the setter takes is a BOOL, and that is what the receipt must hold.
    """
    import time

    import jarvis_receipts as RC

    owners = _Owners().install()
    setting = next(c for c in R.CHOICE_SETTINGS if c.key == "small_approvals")
    conv = "settings-undo-small-approvals"
    try:
        check("the small-approvals row starts at the shipped default (no fingerprint)",
              owners._approvals_mode() == "small", owners._approvals_mode())
        Q._run_settings_choice({"key": "small_approvals", "value": True}, None, None,
                               conversation=conv)
        check("asking for the fingerprint really turns it on",
              owners._approvals_mode() == "risky", owners._approvals_mode())
        undo = Q._run_undo({"noun": None, "soft": False}, _SchedStub(),
                           time.time(), conv)
        check("'undo' reads the mode back to MODE_SMALL - the fingerprint is NOT required "
              "for small cards again",
              owners._approvals_mode() == "small",
              (owners._approvals_mode(), None if undo is None else undo.reply))
        check("...and the row's own reader says 'skip', the word the owner may say back",
              R.current_value(setting) == "skip", R.current_value(setting))
        check("...and the receipt is marked undone, so no app offers it again",
              bool(undo) and RC.get(str((RC.recent(1) or [{}])[0].get("receipt_id")
                                        or "")).get("undone") is True,
              (None if undo is None else undo.reply, RC.recent(1)))
    finally:
        owners.restore()


def t_the_tool_never_passes_itself_off_as_this_pc():
    """DEF-034, measured 2026-12-12: the tool passed no peer, and
    `from_this_pc(None)` answers True, so a phone chat could loosen the
    fingerprint on small cards through the model - a change the spoken path
    refuses from the phone. Now every setter is handed SETTINGS_TOOL_PEER,
    which the REAL `from_this_pc` reads as "not this PC", and the answer says
    plainly why nothing changed."""
    import jarvis_owner_check as real_oc
    real_from_this_pc = real_oc.from_this_pc
    check("the peer the tool passes is one the real check reads as NOT this PC",
          real_from_this_pc(AG.SETTINGS_TOOL_PEER) is False,
          repr(AG.SETTINGS_TOOL_PEER))
    seen = []

    def set_(on, *, peer="unset", local="unset"):
        seen.append((peer, local))
        return R.Outcome(True, "Done.")

    run_tool("a test setting", "on",
             table=(R.BoolSetting("a test setting", ("a test setting",), None, set_),))
    check("a switch's setter is handed that peer, never None",
          seen == [(AG.SETTINGS_TOOL_PEER, None)], repr(seen))
    owners = _Owners().install()
    try:
        sys.modules["jarvis_owner_check"].from_this_pc = real_from_this_pc
        owners._set_approvals_mode("risky")
        out, _steps, _events, _w = run_tool("the fingerprint for small approvals", "skip")
        check("loosening the fingerprint through the tool changes nothing",
              owners._approvals_mode() == "risky", owners._approvals_mode())
        check("...and is not reported as changed",
              out.get("changed") is False and out.get("ok") is False, repr(out))
        # Since 2026-12-13 a device that is not this PC may ASK for this
        # loosening through ONE always-checked card (the owner's ruling), so
        # the answer is the setter's own: here no phone check is armed, so no
        # card can be raised and it says so. Either way nothing changed above.
        check("...and says why nothing was changed",
              out.get("said") == R._SMALL_APPROVALS_NO_CHECK, repr(out.get("said")))
    finally:
        owners.restore()


def t_the_tool_leaves_the_same_undo_receipt_as_the_spoken_path():
    """DEF-034: a cardless change made through the model's tool wrote no
    receipt, so "undo" in that chat had nothing to take back. It now writes
    the spoken path's own receipt, and "undo" puts the switch back."""
    import time

    import jarvis_receipts as RC

    switch = _Switch()
    real = R.BOOL_SETTINGS
    R.BOOL_SETTINGS = tuple(real) + (switch.setting(key="a tool receipt setting"),)
    conv = "settings-tool-receipt-0001"
    try:
        rows = len(RC.recent(200))
        convo, steps = [], []
        AG._settings_call({"setting": "a tool receipt setting", "value": "on"},
                          {"id": "c1"}, convo, steps, lambda *a, **k: None,
                          watch=_watch(conversation_id=conv))
        check("the change happened", switch.calls == [True], switch.calls)
        now_rows = RC.recent(200)
        check("...and left exactly ONE receipt", len(now_rows) == rows + 1,
              (rows, len(now_rows)))
        newest = now_rows[0] if now_rows else {}
        check("...under the settings receipt's name, undoable",
              newest.get("tool_name") == Q.SETTINGS_RECEIPT_TOOL
              and RC.is_undoable(newest) is True, newest)
        undo = Q._run_undo({"noun": None, "soft": False}, _SchedStub(), time.time(), conv)
        check("'undo' in the same chat turns it back off",
              undo is not None and switch.calls == [True, False],
              (switch.calls, None if undo is None else undo.reply))
        waiting = _Switch(waiting=True)
        R.BOOL_SETTINGS = tuple(real) + (waiting.setting(key="a carded tool setting"),)
        rows = len(RC.recent(200))
        AG._settings_call({"setting": "a carded tool setting", "value": "on"},
                          {"id": "c2"}, [], [], lambda *a, **k: None,
                          watch=_watch(conversation_id=conv))
        check("a change still waiting on its card writes no receipt",
              len(RC.recent(200)) == rows, (rows, len(RC.recent(200))))
    finally:
        R.BOOL_SETTINGS = real


def t_a_refused_undo_quotes_the_setter_and_keeps_the_chat_pointer():
    """A plain setter refusal is NOT a card, and a failed undo is not the end.

    BUG 2 (2026-11-03 audit): every failure said "Undo raised its own card and
    it was not answered", including a setter that refused outright and raised
    no card at all. BUG 4: the chat's pointer was popped BEFORE the reversal,
    so the next "undo" answered "nothing here for me to take back" while the
    receipt was still undoable in the store.
    """
    import time

    class _Refuses:
        def __init__(self):
            self.calls = []

        def set_(self, on, *, peer=None, local=None):
            self.calls.append(bool(on))
            if on:
                return R.Outcome(True, "It is on now.")
            return R.Outcome(False, "That cannot be put back from here. Nothing was "
                                    "changed.")

        def setting(self):
            return R.BoolSetting("a refusing test setting",
                                 ("a refusing test setting",), None, self.set_)

    sw = _Refuses()
    real = R.BOOL_SETTINGS
    R.BOOL_SETTINGS = tuple(real) + (sw.setting(),)
    conv = "settings-undo-0007"
    try:
        Q._run_settings_bool({"key": "a refusing test setting", "on": True}, None, None,
                             conversation=conv)
        undo = Q._run_undo({"noun": None, "soft": False}, _SchedStub(),
                           time.time(), conv)
        check("a refused reversal quotes the setter's own words",
              undo is not None and "cannot be put back from here" in undo.reply,
              None if undo is None else undo.reply)
        check("...and does NOT invent an approval card",
              undo is not None and "raised its own card" not in undo.reply,
              None if undo is None else undo.reply)
        check("...and says plainly that nothing was changed",
              undo is not None and "nothing was changed" in undo.reply.lower(),
              None if undo is None else undo.reply)
        again = Q._run_undo({"noun": None, "soft": False}, _SchedStub(),
                            time.time(), conv)
        check("a failed undo keeps the chat's pointer, so 'undo' really tries again",
              sw.calls == [True, False, False],
              (sw.calls, None if again is None else again.reply))
        check("...and the retry repeats the refusal, never 'nothing to take back'",
              again is not None and again.reply != Q.UNDO_NOTHING_SAID
              and "cannot be put back from here" in again.reply,
              None if again is None else again.reply)
    finally:
        R.BOOL_SETTINGS = real


def t_only_a_real_unanswered_card_says_the_card_thing():
    """The other half of BUG 2: when a card IS what stopped it, say so - once."""
    import time

    class _Cards:
        def __init__(self):
            self.calls = []

        def set_(self, on, *, peer=None, local=None):
            self.calls.append(bool(on))
            if on:
                return R.Outcome(True, "It is on now.")
            return R.Outcome(True, "Waiting for your approval.", waiting=True)

        def setting(self):
            return R.BoolSetting("a carded test setting",
                                 ("a carded test setting",), None, self.set_)

    sw = _Cards()
    real = R.BOOL_SETTINGS
    R.BOOL_SETTINGS = tuple(real) + (sw.setting(),)
    conv = "settings-undo-0008"
    try:
        Q._run_settings_bool({"key": "a carded test setting", "on": True}, None, None,
                             conversation=conv)
        undo = Q._run_undo({"noun": None, "soft": False}, _SchedStub(),
                           time.time(), conv)
        check("a reversal that raised its own card says the card thing",
              undo is not None and "raised its own card" in undo.reply
              and "not answered" in undo.reply,
              None if undo is None else undo.reply)
        check("...and still never claims the setting changed",
              undo is not None and "nothing was changed" in undo.reply.lower(),
              None if undo is None else undo.reply)
    finally:
        R.BOOL_SETTINGS = real


if __name__ == "__main__":
    for fn in (t_the_tool_exists_and_is_offered_only_when_enabled,
               t_asking_and_speaking_run_the_same_function,
               t_the_two_entrances_resolve_through_the_one_table,
               t_a_change_waiting_on_its_card_is_not_reported_as_done,
               t_a_cosmetic_change_applies_and_says_so,
               t_a_setter_that_refuses_changes_nothing_and_claims_nothing,
               t_a_setter_that_raises_is_contained,
               t_an_unknown_name_changes_nothing_and_raises_no_card,
               t_a_setting_that_lives_on_the_page_names_the_page,
               t_a_page_only_setting_is_not_reached_by_a_filler_form,
               t_a_bad_value_changes_nothing,
               t_a_setting_with_named_choices_can_be_changed_too,
               t_the_natural_words_name_the_builtin_voice_to_the_tool,
               t_the_wake_word_and_the_browser_mode_are_reachable_by_the_tool,
               t_an_answer_that_has_asked_too_often_changes_nothing,
               t_outside_text_stops_a_setting_change,
               t_conversation_taint_alone_does_not_stop_it,
               t_it_has_no_second_path,
               t_one_call_routes_it_without_the_generic_gate,
               t_its_gate_action_already_exists,
               t_a_phrase_that_names_no_setting_is_refused,
               t_every_setter_calls_a_function_that_exists,
               t_a_pending_change_cannot_back_an_i_did_it_claim,
               t_every_one_of_the_22_switches_resolves_from_its_own_names,
               t_the_one_moment_switch_is_reachable_and_cardless,
               t_a_cardless_change_leaves_one_receipt_and_undo_takes_it_back_once,
               t_a_carded_change_leaves_no_receipt_because_nothing_happened,
               t_a_setter_that_writes_its_own_receipt_does_not_get_a_second,
               t_undo_carries_the_device_that_asked_so_a_phone_cannot_use_it,
               t_the_receipt_is_persisted_and_a_restart_can_still_put_it_back,
               t_undo_nothing_says_nothing_is_mine_to_take_back,
               t_every_named_choice_undoes_to_its_own_value_read_back_by_its_own_reader,
               t_small_approvals_undo_puts_the_fingerprint_rule_back,
               t_a_refused_undo_quotes_the_setter_and_keeps_the_chat_pointer,
               t_the_tool_never_passes_itself_off_as_this_pc,
               t_the_tool_leaves_the_same_undo_receipt_as_the_spoken_path,
               t_only_a_real_unanswered_card_says_the_card_thing,
               t_it_ships_on_so_a_turn_really_offers_it,
               t_it_reaches_how_the_face_looks,
               t_its_description_tells_the_model_to_call_it,
               t_the_tier_rule_is_untouched_by_the_wording):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            import traceback
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
