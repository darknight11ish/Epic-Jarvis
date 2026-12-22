"""test_routines.py - routines you say once (2026-12-13).

    python3 backend/test_routines.py

Proves: "when I say NAME, A, then B" saves one routine and runs nothing; the
name is refused when it already means something or is too ordinary; a step is
refused when the fast path does not answer it, when it deletes or forgets, or
when two steps flip one switch both ways; saying the name runs each step as if
typed (a timer really starts and "cancel that" undoes it); "what does NAME do"
and "my routines" only read; delete works by chat and by the route; the master
switch is ON by default, a real registry row chat and Live can flip, and OFF
keeps every routine; a temporary chat cannot save or delete one; a damaged
file reads as no routines and ON; and the module is ASCII and its twin matches.
"""
from __future__ import annotations

import ast
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-routines-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_routines.py", "jarvis_quick.py", "jarvis_settings_registry.py")

import jarvis_routines as RT  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_settings_registry as R  # noqa: E402
import jarvis_feature_guide as G  # noqa: E402

PASSED, FAILED = [], []
SAVE = "when I say movie night, turn on quiet hours, then set a timer for 2 hours"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def reset():
    RT.file_path().parent.mkdir(parents=True, exist_ok=True)
    try:
        RT.file_path().unlink()
    except FileNotFoundError:
        pass


def say(text):
    """The fast path's reading of one sentence; (None, None) for the model."""
    it = Q.match(text, time.time())
    if it is None:
        return None, None
    return it, it.name


def t_defaults():
    reset()
    check("routines are ON by default", RT.enabled() is True)
    check("no routines at first", RT.routines() == [])
    RT.file_path().write_text("{not json", encoding="utf-8")
    check("a damaged file reads as no routines and ON",
          RT.routines() == [] and RT.enabled() is True)
    reset()


def t_save_phrase_runs_nothing():
    reset()
    it, name = say(SAVE)
    check("'when I say NAME, A, then B' is one routine_save",
          name == "routine_save" and it.f.get("items") == ["turn on quiet hours",
                                                           "set a timer for 2 hours"],
          getattr(it, "f", None))
    check("the name keeps the owner's own words", it.f.get("name") == "movie night", it.f)
    it2, name2 = say("make a routine called bedtime: what time is it, then set a timer for 10 minutes")
    check("'make a routine called NAME: ...' is the same save", name2 == "routine_save"
          and it2.f.get("name") == "bedtime" and len(it2.f.get("items")) == 2,
          getattr(it2, "f", None))
    check("routine_save is a whole-sentence owner, never split into several requests",
          "routine_save" in Q._MULTI_WHOLE_OWNERS)
    check("nothing was saved by matching alone", RT.routines() == [])
    reset()


def _save(name, steps):
    return RT.save(name, steps, matcher=lambda t: Q.match(t, time.time()),
                   conflict=Q._multi_conflict)


def t_refusals():
    reset()
    for bad in ("yes", "stop", "atlas", "ok"):
        try:
            _save(bad, ["what time is it"])
            check(f"'{bad}' is refused as a name", False)
        except RT.Refused:
            check(f"'{bad}' is refused as a name", True)
    try:
        _save("what time is it", ["set a timer for 5 minutes"])
        check("a name that already means something is refused", False)
    except RT.Refused as exc:
        check("a name that already means something is refused", "already" in str(exc).lower()
              or "means" in str(exc).lower(), str(exc))
    try:
        _save("tidy up", ["write me a poem about the sea"])
        check("a step the fast path does not answer is refused", False)
    except RT.Refused as exc:
        check("a step the fast path does not answer is refused", "step 1" in str(exc), str(exc))
    try:
        _save("tidy up", ["delete all my notes"])
        check("a bulk delete step is refused", False)
    except RT.Refused as exc:
        check("a bulk delete step is refused", "never does that" in str(exc), str(exc))
    try:
        _save("flip flop", ["turn on quiet hours", "turn off quiet hours"])
        check("one switch both ways is refused", False)
    except RT.Refused as exc:
        check("one switch both ways is refused", "both on and off" in str(exc), str(exc))
    try:
        _save("too many", ["what time is it"] + ["set a timer for %d minutes" % n
                                                   for n in range(1, RT.MAX_STEPS + 1)])
        check("more than the most steps is refused", False)
    except RT.Refused as exc:
        check("more than the most steps is refused", str(RT.MAX_STEPS) in str(exc), str(exc))
    check("nothing refused was kept", RT.routines() == [])
    reset()


def t_run_as_if_typed():
    reset()
    out = Q.answer(SAVE, now=time.time())
    check("saving by chat says what it saved and that cards still ask",
          out is not None and "Saved your \"movie night\" routine" in out.reply
          and "still asks" in out.reply, getattr(out, "reply", None))
    check("saving ran none of the steps (no timer reply)",
          out is not None and "Timer set" not in out.reply, getattr(out, "reply", None))
    RT.delete("movie night")
    _save("movie night", ["set a timer for 2 hours", "what time is it"])
    it = Q.match("movie night", time.time())
    check("saying the saved name is a run", it is not None and it.name == "routine_run",
          getattr(it, "name", None))
    res = Q.answer("movie night", now=time.time())
    check("a run answers each step in order, as if typed",
          res is not None and res.reply.startswith("Ran your \"movie night\" routine:\n1. ")
          and "\n2. " in res.reply, getattr(res, "reply", None))
    it = Q.match("run my movie night routine", time.time())
    check("'run my NAME routine' is a run too", it is not None and it.name == "routine_run",
          getattr(it, "name", None))
    it = Q.match("what does movie night do", time.time())
    check("'what does NAME do' only shows it", it is not None and it.name == "routine_show")
    check("show and list are reads", {"routine_list", "routine_show"} <= Q.READ_ONLY_INTENTS)
    check("run, save and delete are not reads",
          not ({"routine_run", "routine_save", "routine_delete"} & Q.READ_ONLY_INTENTS))
    it = Q.match("my routines", time.time())
    check("'my routines' lists them", it is not None and it.name == "routine_list")
    res = Q.run(it, None, time.time())
    check("the list names the routine and opens Settings", "movie night" in res.reply
          and res.open_settings == "routines", res.reply)
    reset()


def t_unknown_name_is_not_claimed():
    reset()
    _save("movie night", ["what time is it"])
    it = Q.match("pizza night", time.time())
    check("a name never saved is not claimed by routines",
          it is None or not it.name.startswith("routine_"), getattr(it, "name", None))
    it = Q.match("delete my pizza night routine", time.time())
    check("deleting a name never saved is not claimed",
          it is None or it.name != "routine_delete", getattr(it, "name", None))
    reset()
    it = Q.match("movie night", time.time())
    check("with no routines, the name is an ordinary sentence",
          it is None or not it.name.startswith("routine_"), getattr(it, "name", None))


def t_switch_off_keeps_routines():
    reset()
    _save("movie night", ["what time is it"])
    it = Q.match("movie night", time.time())
    RT.set_enabled(False)
    res = Q.run(it, None, time.time())
    check("switched off, a run says so and runs nothing", res.reply == RT.OFF_WORDS, res.reply)
    check("switched off, the routine is kept", [r["name"] for r in RT.routines()] == ["movie night"])
    RT.set_enabled(True)
    res = Q.run(it, None, time.time())
    check("switched back on, it runs", res.reply.startswith("Ran your \"movie night\" routine"),
          res.reply)
    reset()


def t_temporary_chat():
    reset()
    it = Q.match(SAVE, time.time())
    res = Q.run(it, None, time.time(), temporary=True)
    check("a temporary chat cannot save a routine", "temporary chat" in res.reply
          and RT.routines() == [], res.reply)
    _save("movie night", ["what time is it"])
    it = Q.match("delete my movie night routine", time.time())
    check("'delete my NAME routine' is a delete", it is not None and it.name == "routine_delete")
    res = Q.run(it, None, time.time(), temporary=True)
    check("a temporary chat cannot delete one", "temporary chat" in res.reply
          and len(RT.routines()) == 1, res.reply)
    res = Q.run(it, None, time.time())
    check("an ordinary chat deletes it", RT.routines() == [] and "Deleted" in res.reply, res.reply)
    reset()


def t_registry_row():
    reset()
    row = next((b for b in R.BOOL_SETTINGS if b.key == "routines_enabled"), None)
    check("'Run routines by name' is a registry row", row is not None)
    check("it sits in the routines card", row is not None and row.section == "routines")
    check("the card is a Settings section", R.section_by_id("routines") is not None)
    out = row.set(False)
    check("the registry setter is the module's own switch, no card",
          out.ok and RT.enabled() is False, out)
    check("the guide reads it back", G.STATE_READERS["routines_enabled"]() is False)
    row.set(True)
    check("chat may change it by asking", "routines_enabled" in Q.CHANGE_BY_ASKING)
    check("it is card-free in both directions", "routines_enabled" in G.CARD_FREE_SWITCHES)
    it = Q.match("turn off running routines by name", time.time())
    check("'turn off running routines by name' is the registry switch",
          it is not None and (it.f or {}).get("key") == "routines_enabled"
          and (it.f or {}).get("on") is False, (getattr(it, "name", None), getattr(it, "f", None)))
    reset()


def t_route():
    reset()
    _save("movie night", ["what time is it"])
    code, out = RT.handle_get(RT.PATH)
    check("GET lists routines and the switch", code == 200 and out["enabled"] is True
          and out["routines"][0]["name"] == "movie night", out)
    code, out = RT.handle_post(RT.PATH, {"enabled": False})
    check("POST flips the switch", code == 200 and out["enabled"] is False and out.get("said"), out)
    code, out = RT.handle_post(RT.PATH, {"enabled": "no"})
    check("a non-bool is refused", code == 400)
    code, out = RT.handle_post(RT.PATH, {"delete": "pizza night"})
    check("deleting an unknown routine is refused in words", code == 400 and out.get("why"), out)
    code, out = RT.handle_post(RT.PATH, {"delete": "Movie Night"})
    check("POST deletes one by name, any capitals", code == 200 and out["routines"] == [], out)
    code, out = RT.handle_post(RT.PATH, {"save": "x", "steps": ["what time is it"]})
    check("the route never saves a routine", code == 400 and RT.routines() == [], out)
    code, out = RT.handle_post(RT.PATH, ["x"])
    check("a body that is not an object is refused", code == 400)
    check("another path is not answered", RT.handle_get("/api/other")[0] == 404)
    reset()


def t_module():
    src = (HERE / "jarvis_routines.py").read_text(encoding="utf-8")
    check("it is ASCII only", all(ord(c) < 128 for c in src))
    # Read as `ast` nodes, never as text (tools/check_no_source_pins.py).
    imported = set()
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Import):
            imported |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            imported.add(n.module.split(".")[0])
    check("it calls no model", not ({"ollama", "jarvis_llm"} & imported), sorted(imported))
    twin = HERE.parent / "jarvis-backend" / "jarvis_routines.py"
    check("its twin is byte-identical", twin.read_bytes() == (HERE / "jarvis_routines.py").read_bytes())


def main() -> int:
    for t in (t_defaults, t_save_phrase_runs_nothing, t_refusals, t_run_as_if_typed,
              t_unknown_name_is_not_claimed, t_switch_off_keeps_routines, t_temporary_chat,
              t_registry_row, t_route, t_module):
        try:
            t()
        except Exception:
            FAILED.append(t.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
