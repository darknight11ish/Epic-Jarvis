"""Automatic rollback, change-picked checks and backup pruning (2026-12-24).

    python3 backend/test_update_rollback.py

Everything happens in temporary folders. No backend is started or stopped, no
port is opened, no model is asked anything and no program is launched: each of
those is a seam that a test replaces.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import traceback
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import REPO  # noqa: E402

sys.path.insert(0, str(Path(REPO) / "tools"))
sys.path.insert(0, str(Path(REPO) / "backend"))
import update_backend as U            # noqa: E402
import update_checks as C             # noqa: E402
import update_rollback as R           # noqa: E402
import test_update_backend as T       # noqa: E402 - its fixtures, not its checks

D = U.load_deploy_tool()

PASSED: list = []
FAILED: list = []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


@contextmanager
def patched(**names):
    """Replace names on update_backend for one test."""
    old = {name: getattr(U, name) for name in names}
    for name, value in names.items():
        setattr(U, name, value)
    try:
        yield
    finally:
        for name, value in old.items():
            setattr(U, name, value)


def _live(root: Path) -> Path:
    live = root / "live"
    live.mkdir()
    for name, text in (("jarvis_a.py", "A = 1\n"), ("jarvis_b.py", "B = 1\n"),
                       ("VERSION", "0.2.1"), ("memory.db", "old memories"),
                       ("jarvis-framework.toml", "old settings"),
                       ("jarvis-visual-spec.json", "old look")):
        (live / name).write_text(text, encoding="utf-8")
    return live


def _deploy_into(live: Path, stamp: str, files: dict) -> None:
    """Write `files` the way the deploy tool does: its own Backup and journal."""
    backup = D.Backup(live, stamp=stamp)
    backup.start()
    for name, text in files.items():
        backup.save(live / name) if (live / name).exists() else backup.record_new(live / name)
        (live / name).write_bytes(text.encode("utf-8"))


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def t_a_restore_puts_program_files_back_and_nothing_else():
    root = T._make_root()
    live = _live(root)
    record = R.begin(live, commit="c" * 40)
    _deploy_into(live, "20261224-010000",
                 {"jarvis_a.py": "A = 2\n", "jarvis_b.py": "B = 2\n",
                  "jarvis_new.py": "N = 1\n", "VERSION": "0.2.2"})
    R.note_new_backups(live, record)
    changed, problems = R.changed_files(live, record)
    check("the changed program files are read from the journal, markers left out",
          changed == ["jarvis_a.py", "jarvis_b.py", "jarvis_new.py"] and not problems,
          (changed, problems))
    R.seal(live, record)
    R.keep_look_spec(live, record)
    (live / "jarvis-visual-spec.json").write_text("new look", encoding="utf-8")
    R.seal_path(live, record, "jarvis-visual-spec.json")
    (live / "memory.db").write_text("new memories", encoding="utf-8")
    (live / "jarvis-framework.toml").write_text("new settings", encoding="utf-8")
    (live / "jarvis_b.py").write_text("B = 'fixed by hand'\n", encoding="utf-8")
    report = R.restore(live, record)
    check("the restore finished", report["ok"], report)
    check("a changed file, the version and the look spec are back",
          _read(live / "jarvis_a.py") == "A = 1\n" and _read(live / "VERSION") == "0.2.1"
          and _read(live / "jarvis-visual-spec.json") == "old look")
    check("a new file is gone from the folder but kept aside, not deleted",
          not (live / "jarvis_new.py").exists()
          and list(live.glob("*/_replaced-by-rollback/jarvis_new.py")))
    check("memory and settings keep their NEWER contents",
          _read(live / "memory.db") == "new memories"
          and _read(live / "jarvis-framework.toml") == "new settings")
    check("a file changed after the update is left alone and named",
          _read(live / "jarvis_b.py") == "B = 'fixed by hand'\n"
          and any("jarvis_b.py" in line for line in report["skipped"]), report)
    check("the record remembers which release was undone",
          R.read_record(live)["state"] == R.ROLLED_BACK
          and R.read_record(live)["undone_commit"] == "c" * 40)
    check("running it again changes nothing and still succeeds",
          R.restore(live, record)["ok"] and _read(live / "jarvis_a.py") == "A = 1\n")


def t_a_journal_cannot_make_a_restore_touch_data_or_leave_the_folder():
    root = T._make_root()
    live = _live(root)
    record = R.begin(live)
    _deploy_into(live, "20261224-010000",
                 {"memory.db": "written by a bad deploy", "jarvis_a.py": "A = 2\n"})
    R.note_new_backups(live, record)
    journal = live / record["backups"][0] / R.JOURNAL_NAME
    doc = json.loads(_read(journal))
    doc["entries"].append({"path": "../outside.py", "existed": False, "kind": "file"})
    journal.write_text(json.dumps(doc), encoding="utf-8")
    (root / "outside.py").write_text("mine", encoding="utf-8")
    report = R.restore(live, record)
    check("a database is never restored over, even when a journal names it",
          _read(live / "memory.db") == "written by a bad deploy", report)
    check("a path outside the backend folder is refused and reported",
          (root / "outside.py").exists() and not report["ok"]
          and any("leaves the backend folder" in line for line in report["failed"]))


def t_a_cut_off_update_keeps_the_way_back_to_the_last_finished_one():
    root = T._make_root()
    live = _live(root)
    first = R.begin(live)
    _deploy_into(live, "20261224-010000", {"jarvis_a.py": "A = 2\n", "VERSION": "0.2.2"})
    R.note_new_backups(live, first)                      # then the power goes
    second = R.begin(live)
    _deploy_into(live, "20261224-020000", {"jarvis_a.py": "A = 3\n", "VERSION": "0.2.3"})
    R.note_new_backups(live, second)
    R.seal(live, second)
    check("the next run carries the unfinished run's backup",
          len(second["backups"]) == 2 and second["version_before"] == "0.2.1", second)
    check("and a restore goes back past both, to what last finished",
          R.restore(live, second)["ok"] and _read(live / "jarvis_a.py") == "A = 1\n"
          and _read(live / "VERSION") == "0.2.1")


def t_an_interrupted_restore_finishes_on_the_next_try():
    root = T._make_root()
    live = _live(root)
    record = R.begin(live)
    _deploy_into(live, "20261224-010000", {"jarvis_a.py": "A = 2\n",
                                           "jarvis_b.py": "B = 2\n"})
    R.note_new_backups(live, record)
    R.seal(live, record)
    (live / "jarvis_a.py").write_text("A = 1\n", encoding="utf-8")   # done already
    (live / "jarvis_b.py").unlink()                     # cut off between two moves
    record["state"] = R.ROLLING_BACK
    R.write_record(live, record)
    report = R.restore(live, R.read_record(live))
    check("the restore completes, including the file that was mid-move",
          report["ok"] and _read(live / "jarvis_b.py") == "B = 1\n"
          and report["restored"] == ["jarvis_b.py"], report)
    (live / record["backups"][0] / R.JOURNAL_NAME).write_text("{", encoding="utf-8")
    broken = R.restore(live, record)
    check("an unreadable backup list is a failed restore, never a quiet success",
          not broken["ok"] and R.read_record(live)["state"] == R.ROLLBACK_FAILED, broken)


def _old_backups(live: Path, stamps) -> list:
    for stamp in stamps:
        _deploy_into(live, stamp, {"jarvis_a.py": f"A = '{stamp}'\n"})
    return R.backup_folders(live)


def t_a_trim_keeps_the_newest_ten_and_two_weeks_and_touches_nothing_else():
    root = T._make_root()
    live = _live(root)
    _old_backups(live, [f"202611{d:02d}-000000" for d in range(1, 16)]
                 + [f"202612{d:02d}-000000" for d in range(20, 24)])
    others = ["_jarvis-backup-2026-10-17-000001", "_jarvis-deploy-backup-tool-mine",
              "_jarvis-deploy-backup-gatepatch-20200101-000000",
              "_jarvis-deploy-backup-tool-20200101-000000", "_jarvis-logs", "notes"]
    for name in others:
        (live / name).mkdir(exist_ok=True)
        (live / name / "keep.txt").write_text("x", encoding="utf-8")
    pinned = "_jarvis-deploy-backup-tool-20261101-000000"
    R.write_record(live, {"state": R.HEALTHY, "backups": [pinned]})
    now = datetime(2026, 12, 24)
    plan = R.trim_plan(live, now=now)
    check("19 copies: the 9 oldest that are not in use are listed, ten newest stay",
          plan["remove"] == [f"_jarvis-deploy-backup-tool-202611{d:02d}-000000"
                             for d in range(2, 10)] and plan["kept"] == 11, plan)
    check("everything from the last 14 days stays, however many there are",
          R.trim_plan(live, keep=1, days=60, now=now)["remove"] == [])
    got = R.trim_backups(live, plan["remove"] + others, now=now)
    check("only listed backups are deleted; other folders are untouched",
          got["deleted"] == plan["remove"] and pinned in R.backup_folders(live)
          and all((live / n / "keep.txt").exists() for n in others), got)


def t_nothing_is_deleted_without_the_yes_and_the_yes_is_remembered():
    import jarvis_update as J
    root = T._make_root()
    live = _live(root)
    before = _old_backups(live, [f"202601{d:02d}-000000" for d in range(1, 16)])
    U.prune_old_backups(live, say=lambda s: None)
    check("the updater deletes nothing before the card was approved",
          R.backup_folders(live) == before)
    asked: list = []
    no = SimpleNamespace(allowed=False, tier="ask", outcome="denied")
    J.ask_trim(backend=live, rules=R, tier_of=lambda a: "ask",
               gate=lambda *a: asked.append(a) or no)
    check("a no deletes nothing and is not asked again",
          R.backup_folders(live) == before
          and J.ask_trim(backend=live, rules=R, gate=lambda *a: asked.append(a) or no,
                         tier_of=lambda a: "ask") == "declined before" and len(asked) == 1)
    action, detail, text = asked[0]
    check("the card says how many, that it is for good, and that it repeats unasked",
          action == "delete_file" and "5 old update copies" in text
          and "for good" in text and "WITHOUT asking again" in text, text[:600])
    J.change_setting({"ask_again": True}, backend=live)
    yes = SimpleNamespace(allowed=True, tier="ask", outcome="approved")
    J.ask_trim(backend=live, rules=R, tier_of=lambda a: "ask", gate=lambda *a: yes)
    check("a yes trims to ten and is remembered",
          len(R.backup_folders(live)) == 10 and R.trim_approved(live))
    _old_backups(live, ["20260201-000000"])
    U.prune_old_backups(live, say=lambda s: None)
    check("after that the updater trims by itself", len(R.backup_folders(live)) <= 11)
    check("switching it off is direct, switching it on is not",
          J.change_setting({"trim_backups": True}, backend=live)[0] == 400
          and J.change_setting({"trim_backups": False}, backend=live)[0] == 200
          and not R.trim_approved(live))


def t_missing_ratings_are_listed_on_a_card_and_added_only_on_a_yes():
    import jarvis_update as J
    root = T._make_root()
    live = _live(root)
    repo = root / "repo"
    (repo / "jarvis-backend").mkdir(parents=True)
    (repo / "jarvis-backend" / "jarvis_gate.py").write_text(
        '_RISK = {"a": ("yes", "local", "old words")}\n'
        '_RISK.update({"b": ("hard", "outbound", "does b")})\n', encoding="utf-8")
    original = b'_RISK: dict = {"a": ("no", "local", "mine")}\r\n'
    (live / "jarvis_gate.py").write_bytes(original)
    check("only what is missing is listed; an existing rating is never offered",
          list(J.missing_ratings(live, repo)) == ["b"], J.missing_ratings(live, repo))
    seen: list = []
    no = SimpleNamespace(allowed=False, tier="ask", outcome="timed_out")
    J.ask_ratings(backend=live, repo=repo, tier_of=lambda a: "ask",
                  gate=lambda *a: seen.append(a) or no)
    check("no yes, no change", (live / "jarvis_gate.py").read_bytes() == original)
    check("the card names each rating it wants to add",
          seen[0][0] == "change_own_config" and "* b: hard to undo, leaves this PC" in seen[0][2])
    check("a loosened tier raises no card",
          J.ask_ratings(backend=live, repo=repo, tier_of=lambda a: "auto",
                        gate=lambda *a: seen.append(a)) == "the action is not tier ask"
          and len(seen) == 1)
    yes = SimpleNamespace(allowed=True, tier="ask", outcome="approved")
    got = J.ask_ratings(backend=live, repo=repo, tier_of=lambda a: "ask",
                        gate=lambda *a: yes)
    ratings = J.read_ratings(live / "jarvis_gate.py")
    check("a yes adds exactly the listed rating and keeps a copy of the old file",
          got == "added 1" and ratings["a"][2] == "mine" and ratings["b"][0] == "hard"
          and [p.read_bytes() for p in live.glob("jarvis_gate.py.before-ratings-*")]
          == [original], (got, ratings))


def t_a_long_list_of_ratings_is_split_so_each_card_can_be_approved():
    """Field test 2026-12-25: 15 ratings made a card the gate cut off."""
    import jarvis_update as J
    root = T._make_root()
    live = _live(root)
    repo = root / "repo"
    (repo / "jarvis-backend").mkdir(parents=True)
    names = [f"action_{i:02d}" for i in range(30)]
    (repo / "jarvis-backend" / "jarvis_gate.py").write_text(
        "_RISK = {%s}\n" % ", ".join(
            f"{n!r}: ('no', 'outbound', {'words ' * 40!r})" for n in names),
        encoding="utf-8")
    (live / "jarvis_gate.py").write_text(
        '_RISK = {"a": ("no", "local", "mine")}\n', encoding="utf-8")
    seen: list = []
    yes = SimpleNamespace(allowed=True, tier="ask", outcome="approved")
    for _ in range(30):
        if J.ask_ratings(backend=live, repo=repo, tier_of=lambda a: "ask",
                         gate=lambda *a: seen.append(a) or yes) == "nothing missing":
            break
    check("every card is short enough for the gate to keep it whole",
          len(seen) > 1 and all(len(json.dumps(a[1])) <= 4000 for a in seen),
          [len(json.dumps(a[1])) for a in seen])
    check("... each card names exactly what it adds, and nothing is lost",
          sum(a[1]["count"] for a in seen) == len(names)
          and all(n in J.read_ratings(live / "jarvis_gate.py") for n in names),
          [a[1]["count"] for a in seen])
    check("... and says that more will follow",
          "later card" in seen[0][2] and "later card" not in seen[-1][2])


def t_a_failed_check_is_remembered_and_the_choice_is_honoured():
    import jarvis_update as J
    for choice in ("warn", "undo"):
        root, repo, backend = _managed()
        (repo / "backend" / "test_one.py").write_text("import one\n", encoding="utf-8")
        J.change_setting({"on_failed_check": choice}, backend=backend)
        code, said = _run_update(root, repo, backend, fail_suite="test_one.py")
        prefs = J.update_preferences(backend)
        if choice == "warn":
            check("keep and warn: kept, and the problem is there in plain words",
                  code == 0 and _is_new(backend)
                  and "the one tests" in prefs["problem"]["plain"]
                  and prefs["problem"]["undone"] is False, prefs)
        else:
            check("undo chosen: the old version is back",
                  code == 1 and _is_old(backend) and prefs["problem"]["undone"] is True,
                  said[-500:])


def t_a_fix_raises_the_ordinary_card_once():
    import jarvis_update as J
    root = T._make_root()
    live = _live(root)
    R.write_problem(live, ["one"], version="0.2.2", commit="a" * 40, undone=True)
    asked: list = []
    kw = dict(backend=live, repo=root, ask=lambda body, note="": (
        asked.append(note) or (202, {})))
    check("the same release is not looked at",
          J.offer_fix(published_now=lambda: {"version": "0.2.2"},
                      check=lambda r, b: 0, **kw) == "nothing newer to look at")
    check("a release that still fails raises nothing",
          J.offer_fix(published_now=lambda: {"version": "0.2.3"},
                      check=lambda r, b: 1, **kw) == "not shown to be fixed" and not asked)
    J.offer_fix(published_now=lambda: {"version": "0.2.3"}, check=lambda r, b: 0, **kw)
    J.offer_fix(published_now=lambda: {"version": "0.2.3"}, check=lambda r, b: 0, **kw)
    check("a fixed one raises one card that says so",
          len(asked) == 1 and "passes what failed last time" in asked[0], asked)

    @contextmanager
    def pin(repo_arg, **kwargs):
        yield {"tree": Path(REPO), "commit": "b" * 40}

    ran: list = []
    check("the check runs the failed suite from the new release",
          U.check_fix(root, live, say=lambda s: None, pin=pin,
                      run=lambda *a: ran.append(a) or 0) == 2 and not ran)
    R.write_problem(live, ["gate_egress"], version="0.2.2", commit="a" * 40, undone=True)
    check("... and passes only when it passes",
          U.check_fix(root, live, say=lambda s: None, pin=pin,
                      run=lambda cmd, cwd, on_line: 0) == 0)
    check("... and not when it fails",
          U.check_fix(root, live, say=lambda s: None, pin=pin,
                      run=lambda cmd, cwd, on_line: 1) == 1)

    asked_for: dict = {}

    @contextmanager
    def unproven(repo_arg, **kwargs):
        # What `deploy_source` yields when it cannot use the sealed release: a
        # commit with a `why`, and the program folder itself as the tree.
        asked_for.update(kwargs)
        yield {"tree": Path(REPO), "commit": "b" * 40, "why": "not proven"}

    ran = []
    got = U.check_fix(root, live, say=lambda s: None, pin=unproven,
                      run=lambda *a: ran.append(a) or 0)
    check("the background check only ever runs the sealed release's code",
          asked_for.get("managed") is True, asked_for)
    check("... and runs nothing when that copy could not be made",
          got == 2 and not ran, (got, len(ran)))


def t_the_floor_always_runs_and_the_unknown_widens():
    every = [p.name for p in (Path(REPO) / "backend").glob("test_*.py")]
    check("every floor, standing and wider-set suite really exists",
          not [s for s in C.FLOOR_SUITES + C.STANDING_SUITES + C.WIDE_SUITES
               if s not in every])
    narrow = C.plan(REPO, ["jarvis_habits.py"])
    check("a change to one module runs that module's suites and no wider set",
          "test_habits.py" in narrow["extra"] and not narrow["wide"]
          and len(narrow["extra"]) <= C.IMPORTER_LIMIT + 1, narrow["extra"])
    for label, chosen in (
            ("nothing known", C.plan(REPO, [], unknown="no journal")),
            ("a new module no suite covers", C.plan(REPO, ["jarvis_brand_new_thing.py"])),
            ("a core file", C.plan(REPO, ["jarvis_hud.py"])),
            ("an unrecognised kind of file", C.plan(REPO, ["new-model." + "zz9"]))):
        check(f"{label}: the wider set runs as well",
              set(C.WIDE_SUITES) <= set(chosen["extra"]), chosen["extra"])
    check("no changes at all still runs the whole floor",
          C.plan(REPO, [])["floor"] == list(C.FLOOR_SUITES)
          and C.plan(REPO, [])["extra"] == {})
    real = U.choose_checks(REPO, ["jarvis_chatbot_web.py"])
    check("a suite that would open a window is never chosen",
          "test_handoff.py" not in real["extra"]
          and "test_chatbot_sites.py" not in real["extra"], real["extra"])
    words = "\n".join(C.report_lines(narrow, ["jarvis_habits.py"]))
    check("the report says what ran, why and how much was skipped",
          "test_habits.py" in words and "jarvis_habits.py changed" in words
          and "skipped: the other" in words, words)


# ---------------------------------------------------------------------------
#   The whole update, driven with fakes
# ---------------------------------------------------------------------------

def _journalled_deploy(backend: Path, *, stamp="20261224-030000", ok=True):
    def deploy(repo_arg, backend_arg, *, say):
        files = {name: data.decode() for name, data in T.NEW.items()}
        files["VERSION"] = "0.2.487"
        _deploy_into(Path(backend_arg), stamp, files)
        say("RESULT: PASS" if ok else "RESULT: FAIL")
        return {"ok": ok, "why": "" if ok else "a write failed", "lines": [],
                "version": "0.2.487", "ref": "a" * 40}
    return deploy


def _managed():
    root = T._make_root()
    repo, backend = T._make_repo(root)
    T._mark_deploy_managed(backend)
    return root, repo, backend


def _run_update(root, repo, backend, *, fail_suite="", deploy=None, restart=None,
                restart_state="", defer=False, later=None, ran=None, pin=None):
    base = T._bounded_handler(repo, backend, patch=False)

    def handler(cmd, cwd, on_line, state):
        if ran is not None:
            ran.extend(str(part) for part in cmd if str(part).startswith("test_"))
        if fail_suite and any(str(part) == fail_suite for part in cmd):
            on_line(f"FAIL  {fail_suite}")
            return 1
        return base(cmd, cwd, on_line, state)

    said: list = []

    def restart_fn(b, say=print):
        U.LAST_RESTART.clear()
        U.LAST_RESTART["state"] = restart_state
        return 0 if restart_state in ("restarted", "nothing_running") else 1

    with T._fake_proof_checks():
        code = U.update(repo, backend, "responsive", run=T.FakeRun(handler),
                        say=said.append, clock=lambda: 0.0,
                        timings_path=root / "timings.json", pin=pin or T._no_pin,
                        deploy=deploy or _journalled_deploy(backend),
                        restart=restart, restart_fn=restart_fn, defer=defer,
                        later_starter=(None if later is None else
                                       lambda r, b, row, say=print: later.append(row)))
    return code, "\n".join(said)


def _is_old(backend: Path) -> bool:
    return all((backend / n).read_bytes() == T.OLD[n] for n in T.OLD)


def _is_new(backend: Path) -> bool:
    return all((backend / n).read_bytes() == T.NEW[n] for n in T.NEW)


def t_a_failed_safety_check_puts_the_old_version_back():
    root, repo, backend = _managed()
    with patched(installed_desktop_version=lambda: "0.2.487"):
        code, said = _run_update(root, repo, backend,
                                 fail_suite="test_gate_unknown_risk.py")
    check("the run fails and the old files are back",
          code == 1 and _is_old(backend)
          and (backend / "VERSION").read_bytes() == b"0.2.491", said[-900:])
    check("it says why, and that the desktop app cannot be rolled back",
          "required check failed: gate_unknown_risk" in said
          and "desktop app stays on 0.2.487 and cannot be rolled back"
          in said.splitlines()[-1], said.splitlines()[-4:])
    check("the last line is one the phone can show (200 characters at most)",
          len(said.splitlines()[-1]) <= 200, said.splitlines()[-1])


def t_an_extra_check_failing_keeps_the_update_and_says_so():
    root, repo, backend = _managed()
    (repo / "backend" / "test_one.py").write_text("import one\n", encoding="utf-8")
    code, said = _run_update(root, repo, backend, fail_suite="test_one.py")
    check("kept, restart allowed, and never called proven",
          code == 0 and _is_new(backend) and "UNDO:" not in said
          and "NOT fully proven: these extra checks failed: one" in said
          and "patched and proven" not in said, said[-900:])
    check("the changed module's suite is listed with why",
          "CHECKS: added (one.py changed): test_one.py." in said, said)


def t_a_deploy_that_fails_half_way_is_undone():
    root, repo, backend = _managed()
    code, said = _run_update(root, repo, backend,
                             deploy=_journalled_deploy(backend, ok=False))
    check("the files written before the failure are put back",
          code == 1 and _is_old(backend) and "UNDO: Update undone" in said, said[-600:])


def t_a_backend_that_does_not_come_back_is_undone():
    root, repo, backend = _managed()
    started: list = []
    with patched(start_desktop_app=lambda say=print: started.append(1) or False,
                 wait_for_hud=lambda b, **kw: _is_old(Path(b)),
                 installed_desktop_version=lambda: ""):
        code, said = _run_update(root, repo, backend, restart=True,
                                 restart_state="not_back")
    check("the old version is restored, started and confirmed",
          code == 1 and _is_old(backend) and started
          and "0.2.491 is back and answering" in said, said[-700:])


def t_a_slow_start_is_not_undone_and_a_good_one_is_proved():
    root, repo, backend = _managed()
    proved: list = []
    with patched(start_desktop_app=lambda say=print: True,
                 wait_for_hud=lambda b, **kw: True,
                 prove_after_restart=lambda *a, **kw: proved.append(1)):
        code, said = _run_update(root, repo, backend, restart=True,
                                 restart_state="not_back")
    check("a backend that does start after all keeps the update",
          code == 0 and _is_new(backend) and proved
          and R.read_record(backend)["state"] == R.HEALTHY, said[-500:])


def t_the_app_path_waits_to_be_told_it_started():
    root, repo, backend = _managed()
    code, said = _run_update(root, repo, backend, restart=True,
                             restart_state="nothing_running")
    check("with nothing running the update waits for the app",
          code == 0 and R.read_record(backend)["state"] == R.AWAITING_START, said[-400:])
    said2: list = []
    with patched(installed_desktop_version=lambda: "0.2.487"):
        got = U.confirm_start(repo, backend, say=said2.append, wait=lambda b: False)
        check("--confirm undoes it when the backend never came back",
              got == 1 and _is_old(backend), said2)
    check("--confirm does nothing when no update is waiting",
          U.confirm_start(repo, backend, say=said2.append,
                          wait=lambda b: (_ for _ in ()).throw(AssertionError())) == 0)


def t_an_undone_release_is_not_retried_by_itself():
    root, repo, backend = _managed()

    @contextmanager
    def pin(repo_arg, **kw):
        yield {"tree": Path(repo_arg), "commit": "b" * 40, "why": "", "note": ""}

    R.write_record(backend, {"state": R.ROLLED_BACK, "undone_commit": "b" * 40})
    said: list = []
    deploys: list = []
    os.environ[U.AUTOMATIC_ENV] = "1"
    try:
        code = U.update(repo, backend, "responsive", say=said.append, pin=pin,
                        timings_path=root / "t.json", run=T.FakeRun(None),
                        deploy=lambda *a, **kw: deploys.append(1))
    finally:
        os.environ.pop(U.AUTOMATIC_ENV, None)
    check("the unasked retry stops before writing anything",
          code == 1 and not deploys and "not tried again by itself" in "\n".join(said),
          said)


def t_the_release_before_is_read_from_the_backend_for_tool_defaults():
    root, repo, backend = _managed()
    seen: list = []
    with patched(enable_new_tool_defaults=lambda r, b, p, **kw: seen.append(p) or []):
        _run_update(root, repo, backend)
    check("no --previous-release: the commit the backend was on is used",
          seen == ["d7003442e"], seen)


def t_the_restart_reports_when_nothing_took_over():
    listening = iter([{"listening": True, "pid": 1}] + [{"listening": False}] * 9)
    ticks = iter(range(0, 1000, 100))
    U.restart_after_deploy(
        "x", say=lambda s: None, port=1, listening=lambda p: next(listening),
        http=lambda url, **kw: (200, "", ""), token_finder=lambda b: (None, "none"),
        sleep=lambda s: None, clock=lambda: next(ticks))
    check("the old process stopped and no new one appeared: not_back",
          U.LAST_RESTART.get("state") == "not_back", U.LAST_RESTART)


def t_after_a_restart_the_model_and_versions_are_reported():
    root, repo, backend = _managed()
    (backend / "VERSION").write_text("0.2.5", encoding="utf-8")
    said: list = []
    commands: list = []

    def run(cmd, cwd, on_line):
        commands.append(cmd)
        return 0

    with patched(installed_desktop_version=lambda: "0.2.4"):
        ok = U.prove_after_restart(repo, backend, say=said.append, run=run)
    check("one model question is asked through selftest's own check",
          ok and "selftest" in commands[0][3] and "'model'" in commands[0][3], commands)
    check("both versions are named when they differ",
          "0.2.5" in said[-1] and "0.2.4" in said[-1] and "do not match" in said[-1], said)
    said.clear()
    with patched(installed_desktop_version=lambda: "0.2.5"):
        U.prove_after_restart(repo, backend, say=said.append, run=lambda *a: 1)
    check("a model that does not answer is NOT PROVEN, never a pass",
          any("NOT PROVEN" in line for line in said), said)


def t_half_an_update_is_never_done():
    import jarvis_update as J
    root = T._make_root()
    (root / "VERSION").write_text("0.2.1029", encoding="utf-8")
    words = J.half_done_words(root, lambda: {"version": "0.2.1027"})
    check("a different app version is HALF DONE, naming both",
          words.startswith("HALF DONE") and "0.2.1029" in words and "0.2.1027" in words,
          words)
    check("matching or unreadable versions are not called half done",
          J.half_done_words(root, lambda: {"version": "0.2.1029"}) == ""
          and J.half_done_words(root, lambda: {"version": None}) == "")
    for line in ("UNDO: Update undone: Atlas is back on 0.2.1.",
                 "  1. HALF DONE: the backend is on 2, but the desktop app was not"):
        phase, reason = J.outcome_from(1, "DONE WITH PROBLEMS\n" + line)
        check("the plain sentence becomes the phone's reason: " + reason[:30],
              phase == J.FAILED and reason.startswith(("Update undone", "HALF DONE")),
              reason)


# ---------------------------------------------------------------------------
#   The extra checks that run after Atlas is back (2026-12-27)
# ---------------------------------------------------------------------------

@contextmanager
def _pin_a(repo, ref=None, say=print, installed="", managed=False):
    yield {"tree": Path(repo), "commit": "a" * 40, "from": "a test", "why": "",
           "note": ""}


def t_the_extra_checks_wait_until_atlas_is_back():
    root, repo, backend = _managed()
    (repo / "backend" / "test_one.py").write_text("import one\n", encoding="utf-8")
    later, ran = [], []
    code, said = _run_update(root, repo, backend, fail_suite="test_one.py",
                             defer=True, later=later, ran=ran, pin=_pin_a)
    check("the update does not run or wait for the extra check",
          code == 0 and _is_new(backend) and "test_one.py" not in ran
          and "these run after Atlas is back: test_one.py." in said, said[-900:])
    check("every safety check still ran before it ended",
          all(name in ran for name in C.FLOOR_SUITES if (repo / "backend" / name).exists()),
          ran)
    check("the extra check is handed on, with its version",
          later == [{"suites": ["test_one.py"], "commit": "a" * 40,
                     "version": "0.2.487"}], later)


def t_nothing_is_put_off_when_a_failure_would_undo_or_a_safety_check_fails():
    root, repo, backend = _managed()
    (repo / "backend" / "test_one.py").write_text("import one\n", encoding="utf-8")
    logs = backend / "_jarvis-logs"
    logs.mkdir(exist_ok=True)
    (logs / "update-settings.json").write_text('{"on_failed_check": "undo"}',
                                               encoding="utf-8")
    later, ran = [], []
    _run_update(root, repo, backend, defer=True, later=later, ran=ran, pin=_pin_a)
    check("with 'undo on a failed check' the extras run before the end",
          "test_one.py" in ran and later == [], (ran, later))
    root, repo, backend = _managed()
    later = []
    with patched(installed_desktop_version=lambda: "0.2.487"):
        code, said = _run_update(root, repo, backend, defer=True, later=later,
                                 fail_suite="test_gate_unknown_risk.py", pin=_pin_a)
    check("a safety check still undoes the update, and nothing is started",
          code == 1 and _is_old(backend) and later == [], said[-600:])


def t_an_update_kept_with_a_failed_check_still_owes_the_extra_ones():
    root, repo, backend = _managed()
    (repo / "backend" / "test_one.py").write_text("import one\n", encoding="utf-8")
    later = []
    code, said = _run_update(root, repo, backend, defer=True, later=later,
                             fail_suite="test_projects.py", pin=_pin_a)
    check("kept with a problem, and the extra check is still handed on",
          code == 1 and _is_new(backend)
          and [row["suites"] for row in later] == [["test_one.py"]],
          (later, said[-600:]))
    R.write_problem(backend, ["projects"], version="0.2.487", commit="a" * 40,
                    undone=False)
    U.write_later(backend, {"state": "running", "commit": "a" * 40,
                            "version": "0.2.487", "suites": ["test_one.py"]})

    def run(cmd, cwd, on_line):
        on_line("FAIL  test_one.py   1.0s")
        return 1

    with patched(installed_commit=lambda b: "a" * 40):
        U.run_later_checks(repo, backend, "a" * 40, say=lambda line: None, run=run,
                           pin=_pin_a, tell=lambda b: None)
    check("both failures stay remembered",
          R._read_dict(backend / R.PROBLEM_REL)["checks"] == ["projects", "one"],
          R._read_dict(backend / R.PROBLEM_REL))


def _late(fail_times=0, *, commit="a" * 40, installed="a" * 40):
    """Run the late checks with a suite that fails `fail_times` times."""
    root, repo, backend = _managed()
    U.write_later(backend, {"state": "running", "commit": "a" * 40,
                            "version": "0.2.487", "suites": ["test_one.py"]})
    calls, told = [], []

    def run(cmd, cwd, on_line):
        calls.append(os.environ.get("OLLAMA_URL"))
        bad = len(calls) <= fail_times
        on_line(f"{'FAIL' if bad else 'ok'}    test_one.py   1.0s")
        return 1 if bad else 0

    with patched(installed_commit=lambda b: installed):
        code = U.run_later_checks(repo, backend, commit, say=lambda line: None,
                                  run=run, pin=_pin_a, tell=told.append)
    problem = R._read_dict(backend / R.PROBLEM_REL)
    return code, U.read_later(backend), problem, told, calls


def t_late_checks_report_a_failure_and_only_a_real_one():
    code, doc, problem, told, calls = _late(0)
    check("passing extras are recorded and nothing is reported",
          code == 0 and doc["state"] == "passed" and not problem and not told, doc)
    check("no late check can reach the model",
          calls == [U.LATER_NO_MODEL_URL], calls)
    code, doc, problem, told, calls = _late(1)
    check("one that fails once and then passes is not a failure",
          code == 0 and doc["state"] == "passed" and len(calls) == 2 and not problem,
          (doc, calls))
    code, doc, problem, told, calls = _late(2)
    check("one that fails twice is kept, remembered and reported",
          code == 1 and doc["state"] == "failed" and problem["checks"] == ["one"]
          and problem["undone"] is False and len(told) == 1
          and "Settings, under Updates" in doc["plain"], (doc, problem))
    code, doc, problem, told, calls = _late(2, installed="b" * 40)
    check("a result for a version no longer installed is dropped",
          code == 0 and not problem and not told, (doc, problem))


def t_an_undone_update_is_never_said_to_be_kept():
    root, repo, backend = _managed()
    with patched(installed_desktop_version=lambda: "0.2.487"):
        _run_update(root, repo, backend, pin=_pin_a)
    record = R.read_record(backend)
    commit = str(record.get("commit") or "")
    U.write_later(backend, {"state": "failed", "commit": commit,
                            "version": "0.2.487", "suites": ["test_one.py"],
                            "plain": "an extra check failed, the update was kept"})
    R.write_problem(backend, ["one"], version="0.2.487", commit=commit,
                    undone=False)
    with patched(installed_desktop_version=lambda: "0.2.487"):
        ok = U.undo_update(backend, record, "you asked for it",
                           say=lambda line: None)
    problem = R._read_dict(backend / R.PROBLEM_REL)
    check("the late result is forgotten, so no notice can say 'kept'",
          ok and commit and not U.later_path(backend).exists(), (ok, commit))
    check("the remembered problem now says it was undone",
          problem.get("undone") is True and problem.get("checks") == ["one"]
          and "was kept" not in problem.get("plain", ""), problem)


def t_a_check_the_runner_skips_by_name_did_not_fail():
    root, repo, backend = _managed()
    U.write_later(backend, {"state": "running", "commit": "a" * 40,
                            "version": "0.2.487",
                            "suites": ["test_one.py", "test_two.py"]})
    said, told = [], []

    def run(cmd, cwd, on_line):
        on_line("ok    test_one.py   1.0s")
        on_line("skip  test_two.py                       needs the owner's x.py")
        return 0

    with patched(installed_commit=lambda b: "a" * 40):
        code = U.run_later_checks(repo, backend, "a" * 40, say=said.append,
                                  run=run, pin=_pin_a, tell=told.append)
    check("nothing is reported as failed",
          code == 0 and U.read_later(backend)["state"] == "passed" and not told,
          said)
    check("but it is not called a pass of all of them",
          "1 could not run here" in said[-1], said[-1:])


def t_late_checks_run_at_once_when_they_cannot_be_started():
    root, repo, backend = _managed()
    ran = []

    def popen(argv, **kw):
        raise OSError("no new processes")

    started = U.start_later_checks(
        repo, backend, {"suites": ["test_one.py"], "commit": "a" * 40},
        say=lambda line: None, popen=popen,
        inline=lambda r, b, commit, say=print: ran.append(commit))
    check("they run here instead, so none is dropped",
          started is False and ran == ["a" * 40], ran)
    seen = []
    started = U.start_later_checks(
        repo, backend, {"suites": ["test_one.py"], "commit": "a" * 40},
        say=lambda line: None, popen=lambda argv, **kw: seen.append(argv))
    check("normally they start in a process of their own",
          started is True and "--later-checks" in seen[0]
          and U.read_later(backend)["state"] == "running", seen)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:                              # noqa: BLE001
                FAILED.append(name)
                traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
