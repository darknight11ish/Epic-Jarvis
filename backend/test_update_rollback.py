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
from pathlib import Path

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


def t_pruning_keeps_the_newest_and_touches_nothing_else():
    root = T._make_root()
    live = _live(root)
    for day in range(1, 15):
        _deploy_into(live, f"202612{day:02d}-000000", {"jarvis_a.py": f"A = {day}\n"})
    others = ["_jarvis-backup-2026-10-17-000001", "_jarvis-deploy-backup-tool-mine",
              "_jarvis-deploy-backup-tool-20200101-000000", "_jarvis-logs", "notes"]
    for name in others:
        (live / name).mkdir(exist_ok=True)
        (live / name / "keep.txt").write_text("x", encoding="utf-8")
    oldest = "_jarvis-deploy-backup-tool-20261201-000000"
    R.write_record(live, {"state": R.HEALTHY, "backups": [oldest]})
    got = R.prune_backups(live)
    left = R.backup_folders(live)
    check("only the oldest real backups go, and the newest ten stay",
          got["deleted"] == [f"_jarvis-deploy-backup-tool-202612{d:02d}-000000"
                             for d in (2, 3, 4)], got)
    check("a backup the last update still points at is kept", oldest in left, left)
    check("folders that are not this tool's backups are untouched (no journal, "
          "another name, another tool)",
          all((live / name / "keep.txt").exists() for name in others))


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
                restart_state=""):
    base = T._bounded_handler(repo, backend, patch=False)

    def handler(cmd, cwd, on_line, state):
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
                        timings_path=root / "timings.json", pin=T._no_pin,
                        deploy=deploy or _journalled_deploy(backend),
                        restart=restart, restart_fn=restart_fn)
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
