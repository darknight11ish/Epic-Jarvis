"""test_widget_sources.py - the three widget sources A11-A13 are about.

    python3 backend/test_widget_sources.py

WHY THIS FILE EXISTS, AND WHY IT IS NOT IN test_widgets.py

`docs/CLAIMS.tsv` carried three open rows saying three widget sources were
offered and not built:

    A11  "approvals waiting"       -> jarvis_widgets' `approvals_count`
    A12  "graphics memory per card"-> `gpu_memory`
    A13  "tokens per second"       -> `tokens_per_second`

Measured 2026-10-16, the truth was three different things:

  * A11 - the data EXISTS: `jarvis_gate.pending()` is the real list of waiting
    approval cards, the PC's menu already offers the source, and the PHONE
    already knows it. Only the desktop's own list was missing it, so the desktop
    drew the block as if it held the owner's own words.
  * A13 - the source was offered and its reader was a PLACEHOLDER: `_tokens()`
    returned the literal string "not measured". It now reads the current
    answer's `tokens_per_s` from process memory (`jarvis_speed`), and since
    LOG-02 (2026-12-30) there is no per-answer history on disk.
  * A12 - the data did NOT exist: `_gpu()` calls
    `jarvis_hardware.gpu_memory_used()`, and that function was defined in no
    file of this repository (nor in any patch, nor on the owner's PC) until
    2026-10-17 - so the block said "could not read the graphics card" on every
    PC, for ever. It is now real in `jarvis_hardware.py`, and its own suite
    (`backend/test_gpu_memory.py`) pins the value it must give: (used, total)
    bytes over every card, and (0.0, 0.0) only when no card could be read at
    all. `docs/CLAIMS.tsv` row A12 is built on that suite.

`test_widgets.py` is the module's own suite and is not this file's to change, so
the checks above live here - including the one that would have caught all three:
EVERY source on the PC's menu must be in both clients' lists.

    python3 backend/test_widget_sources.py
"""
from __future__ import annotations

import ast
import json
import os
import re
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import jarvis_speed  # noqa: E402
import jarvis_widgets as W  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def skip(why: str) -> None:
    """Said out loud, never counted as a pass (the project's rule)."""
    print(f"skip  {why}")


def _pin_config(where: Path):
    """Point `jarvis_speed` at a scratch folder for one check, even when
    `jarvis_framework` has already cached CONFIG_DIR at first import. The
    owner's own ~/.openjarvis is never touched."""
    old = jarvis_speed._config_dir
    jarvis_speed._config_dir = lambda: where
    return old


def _restore_config(old):
    jarvis_speed._config_dir = old


def _finish_current(tps: float, model: str = "a-test-model"):
    """One real answer through the Meter, kept in memory only. `tps` is the
    model's own completion count over one second of generation."""
    clock = [0.0]
    m = jarvis_speed.Meter(model, clock=lambda: clock[0])
    for text in ("one", " two"):
        m.feed(('data: ' + json.dumps({"choices": [{"delta": {"content": text}}]})
                + "\n\n").encode())
    m.feed(('data: ' + json.dumps({"choices": [], "usage": {
        "prompt_tokens": 10, "completion_tokens": int(round(tps))}}) + "\n\n").encode())
    clock[0] += 1.0
    return m.finish(gpu=lambda _: None, background=False)


def _legacy_answer_file(rows, where: Path) -> Path:
    """A `speed.jsonl` with old answer rows, written raw like an older
    version did; the current code never writes answer rows itself."""
    p = where / jarvis_speed.FILE_NAME
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return p


# --------------------------------------------------------------------------
#   A13 - tokens per second is a real measurement, or it says so
# --------------------------------------------------------------------------

def t_tokens_reads_the_current_answer_in_memory():
    """LOG-02: the widget's number is the current answer's tokens a second,
    from process memory. There is no saved answer history; old answer rows on
    disk are ignored, and after a restart there is no number until the next
    answer. A bench row is an explicit measurement, not the current answer."""
    d = Path(tempfile.mkdtemp(prefix="jarvis-widget-speed-"))
    old = _pin_config(d)
    jarvis_speed.clear_memory()
    try:
        row = _finish_current(22.0)
        check("CONTROL: the real Meter made a current answer",
              row and row.get("tokens_per_s") == 22.0, row)
        check("the current answer's rate is shown", W._tokens() == "22.0", W._tokens())
        _finish_current(33.0)
        check("a newer answer replaces it - there is no history list",
              W._tokens() == "33.0", W._tokens())
        check("... and no speed.jsonl is written for an answer",
              not (d / jarvis_speed.FILE_NAME).exists(), list(d.iterdir()))

        # A restart-like clear, then legacy answer rows already on disk: they
        # are old history and must not become the widget's current number.
        jarvis_speed.clear_memory()
        _legacy_answer_file([
            {"kind": "answer", "model": "a-test-model", "tokens_per_s": 99.0,
             "at": 1790589600},
            {"kind": "answer", "model": "a-test-model", "tokens_per_s": 88.0,
             "at": 1790589601},
        ], d)
        check("old answer rows on disk are ignored after a restart-like clear",
              W._tokens() == "", W._tokens())
        jarvis_speed.SpeedLog(d / jarvis_speed.FILE_NAME).append(
            {"kind": "bench", "model": "a-test-model", "tokens_per_s": 55.0})
        check("an explicit benchmark row is not the current answer",
              W._tokens() == "", W._tokens())
    finally:
        jarvis_speed.clear_memory()
        _restore_config(old)
        shutil.rmtree(d, ignore_errors=True)


def t_tokens_says_nothing_rather_than_zero():
    """No measurement must be "", never a 0 and never the old placeholder.

    The wording rule: a number that was never measured is not a number, and the
    block says so in words instead."""
    d = Path(tempfile.mkdtemp(prefix="jarvis-widget-speed-empty-"))
    old = _pin_config(d)
    jarvis_speed.clear_memory()
    try:
        empty = W._tokens()
        check("no current answer answers ''", empty == "", empty)
        check("... not the placeholder it used to answer", empty != "not measured", empty)
        clock = [0.0]
        m = jarvis_speed.Meter("m", clock=lambda: clock[0])
        m.feed(('data: ' + json.dumps({"choices": [{"delta": {"content": "one"}}]})
                + "\n\n").encode())
        m.finish(gpu=lambda _: None, background=False)
        no_tokens = W._tokens()
        check("a current answer with no tokens_per_s answers ''", no_tokens == "", no_tokens)
    finally:
        jarvis_speed.clear_memory()
        _restore_config(old)
        shutil.rmtree(d, ignore_errors=True)

    block = W.fill({"type": "number", "source": "tokens_per_second"},
                   W.Readers(tokens=lambda: ""))
    check("the block says why in a note, in words", block.get("note") == W.NO_SPEED_YET,
          block)
    check("... and its value is EMPTY, not 0", block.get("value") == "", block.get("value"))
    check("... so nothing shows a bare zero", block.get("value") != "0", block.get("value"))

    with_number = W.fill({"type": "number", "source": "tokens_per_second"},
                         W.Readers(tokens=lambda: "41.2"))
    check("a measured speed is what the block shows", with_number.get("value") == "41.2",
          with_number)


def t_tokens_never_raises_and_never_reaches_the_owner_itself():
    """A speed log that cannot be read is not an exception on a widget route:
    `fill()` catches, and the block says it could not read this."""
    block = W.fill({"type": "number", "source": "tokens_per_second"},
                   W.Readers(tokens=lambda: (_ for _ in ()).throw(RuntimeError("boom"))))
    check("a reader that raises is caught by fill()",
          block.get("note") == "Could not read this on your PC just now.", block)
    check("... and no value is invented", block.get("value") in (None, ""), block)


# --------------------------------------------------------------------------
#   A12 - the graphics card, and the bare zero that was not a measurement
# --------------------------------------------------------------------------

def t_an_unreadable_card_is_not_an_empty_card():
    """`gpu_memory_used()` answers (0.0, 0.0) when it can read no card at all -
    an unreachable nvidia-smi, a non-NVIDIA machine. The block must NOT turn
    that into "0 GB used of 0 GB": a card nobody could read is not a card with
    nothing on it.

    THE INVARIANT IS THE TEST, and it is a function of the WORKING TREE only.

    It used to also read the file as it was BEFORE this change out of git
    (`git log -1 origin/main -- <path>`, then `git show <sha>~1:<path>`) to prove
    the defect really shipped. That is a function of git history, not of the
    tree, and it detonates on the next commit that touches the file: the "last
    commit that touched it" becomes that commit, and its parent is the already
    fixed file, so the check fails ON `main` and reddens the required `backend`
    job on every open pull request. **A standing test must be a function of the
    working tree. Anything else is a test of the weather.** The "this defect
    really shipped" proof belongs in the pull request that fixes it, where it is
    read once and then kept by git itself."""
    block = W.fill({"type": "progress", "source": "gpu_memory"},
                   W.Readers(gpu=lambda: (0.0, 0.0)))
    check("an unreadable card shows no value", block.get("value") == "", block.get("value"))
    check("... and says it could not be read", block.get("note") == W.NO_GPU, block)
    check("... and the bar is empty", block.get("fraction") == 0.0, block.get("fraction"))

    # The same invariant on the CURRENT file: it reads `jarvis_widgets.py` as the
    # working tree has it - no git, no history - so it stays true for ever.
    now_src = (HERE / "jarvis_widgets.py").read_text(encoding="utf-8")
    check("... and the CODE does not print a bare zero any more",
          'else "0 GB used of 0 GB"' not in now_src,
          "the else-branch is still there (a comment mentioning the old words is fine)")
    check("... and the file no longer returns the placeholder 'not measured'",
          'return "not measured"' not in now_src)

    real = W.fill({"type": "progress", "source": "gpu_memory"},
                  W.Readers(gpu=lambda: (3 * 1024 ** 3, 12 * 1024 ** 3)))
    check("a card that CAN be read still shows its numbers",
          real.get("value") == "3.0 GB used of 12 GB" and abs(real.get("fraction") - 0.25) < 1e-9,
          real)
    check("... and carries no note", not real.get("note"), real)


def t_the_gpu_source_names_a_reader_that_exists():
    """The widget CALLS `jarvis_hardware.gpu_memory_used()`, and that reader is
    really defined in `jarvis_hardware.py` - the module shipped to the owner's PC
    beside the widget. Before 2026-10-17 the widget named a function that no file
    defined, so this is the check that the name is not a phantom again.

    THIS READS AST NODES, NOT SOURCE TEXT, and that is a deliberate rewrite. The
    first version of this check searched for `"jarvis_hardware.gpu_memory_used()"`
    and `"def gpu_memory_used("` in the files' text - four source-text pins, which
    `tools/check_no_source_pins.py` counts and refuses to let grow. A docstring
    mentioning the call, or a rename with identical meaning, would have moved the
    count for no change in behaviour. A call is an `ast.Call`; a definition is an
    `ast.FunctionDef`; a docstring is an `ast.Constant` and can never be mistaken
    for either. That is the whole reason this file's own README calls text pins
    the thing that goes red when the code is improved.
    """
    widgets_src = (HERE / "jarvis_widgets.py").read_text(encoding="utf-8")
    hardware_src = (HERE / "jarvis_hardware.py").read_text(encoding="utf-8")
    widgets_tree = ast.parse(widgets_src)
    hardware_tree = ast.parse(hardware_src)
    calls = [n for n in ast.walk(widgets_tree)
             if isinstance(n, ast.Call)
             and isinstance(n.func, ast.Attribute)
             and n.func.attr == "gpu_memory_used"]
    defs = [n for n in ast.walk(hardware_tree)
            if isinstance(n, ast.FunctionDef) and n.name == "gpu_memory_used"]
    check("the widget CALLS the reader", len(calls) == 1,
          f"{len(calls)} call site(s) in jarvis_widgets.py")
    check("... and that reader is really defined in jarvis_hardware.py",
          len(defs) == 1,
          "the function the widget calls does not exist in the module it imports")
    module_help = ast.get_docstring(widgets_tree) or ""
    check("... and the module no longer says in its own words that the reader is "
          "missing",
          "IS NOT DEFINED ANYWHERE" not in module_help, module_help[:200])
    # The fallback is the widget's own `return (0.0, 0.0)`: a Return node whose
    # value is a Tuple of two Constant 0.0s, found by walking - not by looking
    # for that spelling in the source.
    def _is_zero_pair(node):
        if not isinstance(node, ast.Return) or not isinstance(node.value, ast.Tuple):
            return False
        elts = node.value.elts
        return (len(elts) == 2
                and all(isinstance(e, ast.Constant)
                        and isinstance(e.value, float)
                        and e.value == 0.0 for e in elts))
    check("... and the widget keeps its (0.0, 0.0) fallback for an older backend",
          any(_is_zero_pair(n) for n in ast.walk(widgets_tree)),
          "the older-backend fallback was dropped")


# --------------------------------------------------------------------------
#   A11 - approvals waiting
# --------------------------------------------------------------------------

def t_approvals_count_is_the_real_waiting_list():
    """The count is `len(jarvis_gate.pending())` - the approval cards really
    waiting - and a reader that answers something else is not counted twice."""
    block = W.fill({"type": "number", "source": "approvals_count"},
                   W.Readers(pending=lambda: [{"id": "a1"}, {"id": "a2"}]))
    check("two waiting cards show as 2", block.get("value") == "2", block)
    check("... and it is not private", block.get("private") is False, block)

    none = W.fill({"type": "number", "source": "approvals_count"},
                  W.Readers(pending=lambda: []))
    check("none waiting shows as 0, which IS a count and not a read failure",
          none.get("value") == "0", none)

    odd = W.fill({"type": "number", "source": "approvals_count"},
                 W.Readers(pending=lambda: "not a list"))
    check("a reader that answers a non-list counts as none, never as 1",
          odd.get("value") == "0", odd)

    src = (HERE / "jarvis_widgets.py").read_text(encoding="utf-8")
    check("the real reader is the gate's own waiting list",
          "import jarvis_gate" in src and "jarvis_gate.pending()" in src)


def t_the_three_sources_are_on_the_pcs_menu():
    for key in ("approvals_count", "gpu_memory", "tokens_per_second"):
        src = W.SOURCES.get(key)
        check(f"{key} is on the PC's menu", src is not None, sorted(W.SOURCES))
        if src:
            check(f"... and says it is not private", src.private is False, src.private)
    menu = W.menu()
    ids = {s["id"] for s in menu["sources"]}
    check("... and the menu a builder reads carries all three",
          {"approvals_count", "gpu_memory", "tokens_per_second"} <= ids, sorted(ids))


# --------------------------------------------------------------------------
#   The drift guard: every menu source must be in BOTH clients' lists
# --------------------------------------------------------------------------

def _js_known_sources(text: str):
    """The EFFECTIVE list `widget-board.js` uses: the array it spreads in
    (`PRIVATE_SOURCES`) plus the explicit names. Reading only the explicit half
    was measured to under-report six sources and fail the check below for the
    wrong reason."""
    m = re.search(r"const KNOWN_SOURCES = \[(.*?)\];", text, re.S)
    if not m:
        return None
    private = re.search(r'PRIVATE_SOURCES = \[(.*?)\];', text, re.S)
    names = set(re.findall(r'"([a-z_0-9]+)"', m.group(1)))
    if private:
        names |= set(re.findall(r'"([a-z_0-9]+)"', private.group(1)))
    return names


def _kt_known_sources(text: str):
    """The same for `JarvisWidgets.kt`: `PRIVATE_SOURCES + listOf(...)`."""
    m = re.search(r"KNOWN_SOURCES\s*=\s*PRIVATE_SOURCES\s*\+\s*listOf\((.*?)\)", text, re.S)
    if not m:
        return None
    private = re.search(r'PRIVATE_SOURCES\s*=\s*listOf\((.*?)\)', text, re.S)
    names = set(re.findall(r'"([a-z_0-9]+)"', m.group(1)))
    if private:
        names |= set(re.findall(r'"([a-z_0-9]+)"', private.group(1)))
    return names


def _unlisted(menu_keys, listed):
    """The sources a client would draw as private although the PC fills them."""
    return sorted(set(menu_keys) - set(listed or ()))


def t_every_source_on_the_menu_is_known_to_both_apps():
    """THE CHECK THAT WOULD HAVE CAUGHT A11-A13.

    A source a client does not list is drawn as PRIVATE (`widget-board.js:91`,
    `JarvisWidgets.kt:171`), so a client list that lags the PC's menu hides a
    value the PC says is not private. This compares all three lists directly."""
    board = ROOT / "jarvis-desktop" / "src" / "widget-board.js"
    phone = (ROOT / "jarvis-client" / "app" / "src" / "main" / "java" / "com" /
             "jarvis" / "client" / "net" / "JarvisWidgets.kt")
    if not board.is_file() or not phone.is_file():
        skip("this is not a checkout of the repository, so the two clients are not here")
        return
    js = _js_known_sources(board.read_text(encoding="utf-8"))
    kt = _kt_known_sources(phone.read_text(encoding="utf-8"))
    check("the desktop's list was found", js is not None)
    check("the phone's list was found", kt is not None)
    if js is None or kt is None:
        return
    menu = set(W.SOURCES)
    check("the desktop knows every source the PC's menu can fill",
          not _unlisted(menu, js), _unlisted(menu, js))
    check("the phone knows every source the PC's menu can fill",
          not _unlisted(menu, kt), _unlisted(menu, kt))
    check("... and neither app lists a source the PC cannot fill",
          not (js - menu) and not (kt - menu), sorted((js | kt) - menu))
    check("... and the two apps agree with each other", js == kt, sorted(js ^ kt))


def t_that_drift_guard_bites():
    """BITE: put the three back out of the desktop's list and the guard reports
    exactly them - which is the state main was in when A11-A13 were filed."""
    menu = set(W.SOURCES)
    old_js = {"current_task", "now_playing", "reminders", "timers", "today", "todo",
              "disk_free", "email_count", "events_count", "focus", "reminders_count",
              "todo_count"}
    # The three sources added 2026-12-11 (events, habits_today, jobs_tracked)
    # were not in that old list either, so they are named too.
    check("BITE: the guard names the three the desktop was missing",
          _unlisted(menu, old_js) == ["approvals_count", "events", "gpu_memory",
                                       "habits_today", "jobs_tracked", "tokens_per_second"],
          _unlisted(menu, old_js))
    check("... and nothing is reported once they are in", _unlisted(menu, menu) == [])


# --------------------------------------------------------------------------
#   The shared cases both apps are held to
# --------------------------------------------------------------------------

def t_the_shared_cases_cover_the_three_sources():
    """`tools/gen_widget_cases.py` writes the answers both apps must draw the
    same way. A source with NO case in there is a source nothing compares - which
    is how the desktop's list drifted from the PC's menu three times unnoticed."""
    fixture = ROOT / "jarvis-desktop" / "tests" / "fixtures" / "widget-cases.json"
    phone_fixture = ROOT / "jarvis-client" / "app" / "src" / "test" / "resources" / "contract" / "widget-cases.json"
    if not fixture.is_file():
        skip("the widget cases fixture is not here")
        return
    data = json.loads(fixture.read_text(encoding="utf-8"))
    used = set()
    for name, case in (data.get("cases") or {}).items():
        if name == "hostile":
            continue          # it carries "brand_new_source" ON PURPOSE
        for block in (case.get("answer") or {}).get("blocks") or []:
            if isinstance(block, dict) and isinstance(block.get("source"), str):
                used.add(block["source"])
    for key in ("approvals_count", "gpu_memory", "tokens_per_second"):
        check(f"a shared case uses {key}", key in used, sorted(used))
    check("... and every source a real case uses is on the menu",
          used <= set(W.SOURCES), sorted(used - set(W.SOURCES)))
    if phone_fixture.is_file():
        check("the phone's copy of the cases is byte-identical",
              phone_fixture.read_bytes() == fixture.read_bytes())
    else:
        skip("the phone's copy of the cases is not here")


# --------------------------------------------------------------------------
#   The three sources added 2026-12-11: events, habits_today, jobs_tracked
# --------------------------------------------------------------------------

_NOW = 1790589600.0


def _briefing_with(calendar):
    sections = [{"key": "email", "state": "ok", "summary": "1 unread email.", "items": []}]
    if calendar is not None:
        sections.append(calendar)
    return lambda: {"made": _NOW - 60, "sections": sections}


def _readers_for_new(**kw):
    class _NoSched:
        def listed(self):
            return []

        def todos(self):
            return []

    base = dict(sched=_NoSched, now=lambda: _NOW, briefing=_briefing_with(None),
                habits=lambda: (0, 0), jobs=lambda: 0)
    base.update(kw)
    return W.Readers(**base)


def t_events_lists_todays_calendar_lines_and_is_private():
    cal = {"key": "calendar", "state": "ok", "summary": "3 events today.",
           "items": ["09:30 Dentist", "13:00 Lunch", "... and 1 more"]}
    block = W.fill({"type": "list", "source": "events", "max": 5},
                   _readers_for_new(briefing=_briefing_with(cal)))
    texts = [i["text"] for i in block["items"]]
    check("the event lines come through", texts == ["09:30 Dentist", "13:00 Lunch"], texts)
    check("... the briefing's own 'and N more' tail is not an event",
          not any(t.startswith("... and") for t in texts))
    check("... and the block says it is private", block["private"] is True)
    none = W.fill({"type": "list", "source": "events"}, _readers_for_new())
    check("no calendar section says so instead of showing nothing quietly",
          none["items"] == [] and "briefing" in none.get("note", "").lower(), none)
    off = W.fill({"type": "list", "source": "events"}, _readers_for_new(
        briefing=_briefing_with({"key": "calendar", "state": "off", "summary": "", "items": []})))
    check("a calendar that is not in the briefing says so",
          off["items"] == [] and off.get("note") == "Not in today's briefing.", off)


def t_habits_today_is_a_count_never_a_name():
    block = W.fill({"type": "progress", "source": "habits_today"},
                   _readers_for_new(habits=lambda: (2, 3)))
    check("two of three is a bar at 0.667", block["fraction"] == 0.667, block)
    check("... with a count in words", block["value"] == "2 of 3 done", block)
    check("... and it is not private", block["private"] is False)
    none = W.fill({"type": "progress", "source": "habits_today"},
                  _readers_for_new(habits=lambda: (0, 0)))
    check("no habits is a note, not '0 of 0'",
          none["value"] == "" and none.get("note") == W.NO_HABITS, none)
    over = W.fill({"type": "progress", "source": "habits_today"},
                  _readers_for_new(habits=lambda: (9, 3)))
    check("a done count over the total is held at the total", over["fraction"] == 1.0, over)

    def boom():
        raise RuntimeError("the habits file is locked")
    bad = W.fill({"type": "progress", "source": "habits_today"}, _readers_for_new(habits=boom))
    check("an unreadable habits file gives the usual note and never raises",
          "Could not read" in bad.get("note", ""), bad)
    # Structural (ast), not a text search: no `h.get("text")` call and no name
    # called habit_text anywhere in the module.
    import ast
    tree = ast.parse((HERE / "jarvis_widgets.py").read_text(encoding="utf-8"))
    copies_text = any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "get"
                      and isinstance(n.func.value, ast.Name) and n.func.value.id == "h"
                      and n.args and isinstance(n.args[0], ast.Constant) and n.args[0].value == "text"
                      for n in ast.walk(tree))
    has_habit_text = any(isinstance(n, ast.Name) and n.id == "habit_text" for n in ast.walk(tree))
    check("the reader asks for counts only (no habit text is copied out)",
          not copies_text and not has_habit_text)


def t_jobs_tracked_is_a_private_count():
    block = W.fill({"type": "number", "source": "jobs_tracked"},
                   _readers_for_new(jobs=lambda: 5))
    check("the count is 5", block["value"] == "5", block)
    check("... and it is private, so it is hidden under App lock", block["private"] is True)

    def boom():
        raise RuntimeError("no tracker")
    bad = W.fill({"type": "number", "source": "jobs_tracked"}, _readers_for_new(jobs=boom))
    check("a tracker that cannot be read gives the usual note",
          "Could not read" in bad.get("note", ""), bad)
    import ast
    tree = ast.parse((HERE / "jarvis_widgets.py").read_text(encoding="utf-8"))
    calls_tracker = any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                        and n.func.attr == "track_list" and isinstance(n.func.value, ast.Name)
                        and n.func.value.id == "jarvis_job_hunt" for n in ast.walk(tree))
    check("the reader is the job tracker's own list, counted", calls_tracker)


def t_the_new_sources_are_on_the_menu_and_the_model_may_pick_them():
    for key, block, private in (("events", "list", True), ("habits_today", "progress", False),
                                ("jobs_tracked", "number", True)):
        src = W.SOURCES.get(key)
        check(f"{key} is on the PC's menu as a {block}",
              src is not None and src.block == block, sorted(W.SOURCES))
        if src:
            check(f"... with private = {private}", src.private is private)
    ok = W.validate({"name": "Day", "blocks": [
        {"type": "list", "source": "events", "max": 3},
        {"type": "progress", "source": "habits_today"},
        {"type": "number", "source": "jobs_tracked"}]})
    check("a description using all three passes the check", len(ok["blocks"]) == 3)
    try:
        W.validate({"name": "Bad", "blocks": [{"type": "number", "source": "events"}]})
        check("a source shown as the wrong block is refused", False)
    except W.Refused:
        check("a source shown as the wrong block is refused", True)


# --------------------------------------------------------------------------
#   The suite's own registration (the trap the project has been bitten by)
# --------------------------------------------------------------------------

def _unregistered(names, run) -> list:
    return sorted(set(names) - set(run))


def t_every_test_here_is_registered():
    """A `def t_...` that is not in RUN never runs, and this file hand-lists
    them, so the file is checked against its own tuple."""
    tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    defined = sorted(n.name for n in tree.body
                     if isinstance(n, ast.FunctionDef) and n.name.startswith("t_"))
    running = sorted(fn.__name__ for fn in RUN)
    check("every t_ function here is in the RUN tuple", not _unregistered(defined, running),
          _unregistered(defined, running))
    check("... and every name in RUN is a function here", not _unregistered(running, defined),
          _unregistered(running, defined))
    check("BITE: a name left out of RUN would be named",
          _unregistered(["t_a", "t_never_run"], ["t_a"]) == ["t_never_run"])


if __name__ == "__main__":
    RUN = (
        t_tokens_reads_the_current_answer_in_memory,
        t_tokens_says_nothing_rather_than_zero,
        t_tokens_never_raises_and_never_reaches_the_owner_itself,
        t_an_unreadable_card_is_not_an_empty_card,
        t_the_gpu_source_names_a_reader_that_exists,
        t_approvals_count_is_the_real_waiting_list,
        t_the_three_sources_are_on_the_pcs_menu,
        t_every_source_on_the_menu_is_known_to_both_apps,
        t_that_drift_guard_bites,
        t_the_shared_cases_cover_the_three_sources,
        t_events_lists_todays_calendar_lines_and_is_private,
        t_habits_today_is_a_count_never_a_name,
        t_jobs_tracked_is_a_private_count,
        t_the_new_sources_are_on_the_menu_and_the_model_may_pick_them,
        t_every_test_here_is_registered,
    )
    for fn in RUN:
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
