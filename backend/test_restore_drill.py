"""tools/restore_drill.py restores the newest backups into a spare folder and
says honestly whether the data came back.

    python3 test_restore_drill.py

A drill that always says PASS is worse than none, so most of this breaks a
backup on purpose and checks that the drill notices. Everything is made-up data
in a temp folder."""
import contextlib
import io
import sqlite3
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_backup.py", "jarvis_token_store.py")
sys.path.append(str(HERE / "rebuilt"))
sys.path.insert(0, str(HERE.parent / "tools"))
import jarvis_token_store as ts  # noqa: E402
import restore_drill as D  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


class Store:
    def __init__(self, _target):
        pass

    def read(self):
        return "made-up"


@contextlib.contextmanager
def fixture():
    was = D.weekly.KEY_STORE
    D.weekly.KEY_STORE = Store
    try:
        with tempfile.TemporaryDirectory(prefix="drill-") as tmp:
            yield D.made_up(Path(tmp))
    finally:
        D.weekly.KEY_STORE = was


def files_of(folder: Path) -> dict:
    return {str(p.relative_to(folder)): p.read_bytes()
            for p in sorted(folder.rglob("*")) if p.is_file()}


def sql(path: Path, text: str) -> None:
    c = sqlite3.connect(str(path))
    c.execute(text)
    c.commit()
    c.close()


def t_good_backups_pass_and_nothing_live_is_touched():
    with fixture() as (source, folder, code):
        before, store = files_of(source), ts.WindowsStore
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            results = D.run(source, folder, code=code)
            for r in results:
                r.show()
        check("both kinds pass", [r.verdict for r in results] == [D.PASS, D.PASS],
              out.getvalue())
        check("every row was compared", "memory.db: 9 rows identical" in out.getvalue())
        check("the live data is byte for byte what it was", files_of(source) == before)
        check("the real key store is back in place", ts.WindowsStore is store)
        check("no recovery code and no row is printed",
              code not in out.getvalue() and "made-up 1" not in out.getvalue())


def t_changes_since_the_backup_are_said_and_are_not_a_failure():
    with fixture() as (source, folder, code):
        sql(source / "memory.db", "DELETE FROM things WHERE id < 2")
        sql(source / "memory.db", "INSERT INTO things VALUES (99, 'new')")
        for r in D.run(source, folder, code=code):
            said = " ".join(r.good)
            check(f"{r.title}: counts what changed",
                  r.verdict == D.PASS and "7 rows identical" in said
                  and "2 you have since changed" in said and "1 new" in said, r.good + r.bad)


def t_a_database_the_backup_never_held_is_a_failure():
    with fixture() as (source, folder, code):
        extra = source / "forgotten.db"
        sql(extra, "CREATE TABLE t (x)")
        import os
        os.utime(extra, (1_600_000_000, 1_600_000_000))   # here long before the backup
        for r in D.run(source, folder, code=code):
            check(f"{r.title}: a forgotten database is a failure",
                  r.verdict == D.FAIL and "forgotten.db" in " ".join(r.bad), r.bad)


def t_a_damaged_file_or_a_wrong_code_is_a_failure():
    with fixture() as (source, folder, code):
        r = D.run(source, folder, code="AAAAA-BBBBB-CCCCC-DDDDD", do_weekly=False)[0]
        check("a wrong code fails", r.verdict == D.FAIL, r.bad)
        for f in list(folder.glob("*.jbak")) + list(folder.glob("*.jba")):
            data = bytearray(f.read_bytes())
            data[len(data) // 2] ^= 1
            f.write_bytes(bytes(data))
        for r in D.run(source, folder, code=code):
            check(f"{r.title}: one changed byte fails", r.verdict == D.FAIL, r.good)


def t_nothing_to_test_is_never_a_pass():
    with tempfile.TemporaryDirectory(prefix="drill-") as tmp:
        for name in ("data", "backups"):
            (Path(tmp) / name).mkdir()
        got = D.run(Path(tmp) / "data", Path(tmp) / "backups", code="")
        check("no backups at all is NOT TESTED",
              [r.verdict for r in got] == [D.NOT_TESTED] * 2)
    with fixture() as (source, folder, _code):
        r = D.run(source, folder, code="", do_weekly=False)[0]
        check("no recovery code is NOT TESTED", r.verdict == D.NOT_TESTED)


def t_an_incomplete_weekly_run_is_a_failure():
    with fixture() as (source, folder, code):
        (folder / "jarvis-snap-20260101-030000-INCOMPLETE").mkdir()
        r = D.run(source, folder, do_app=False)[0]
        check("an INCOMPLETE run beside a good one is still reported",
              r.verdict == D.FAIL and "INCOMPLETE" in " ".join(r.bad), r.bad)


def t_what_is_left_out_is_named():
    with fixture() as (source, folder, code):
        (source / "personas").mkdir()
        (source / "personas" / "mine.txt").write_text("x", encoding="utf-8")
        r = D.run(source, folder, code=code, do_weekly=False)[0]
        check("a folder the app's backup skips is named",
              any("personas/" in n and "left out" in n for n in r.notes), r.notes)


def t_the_spare_folder_is_deleted():
    root = Path(tempfile.gettempdir())
    before = set(root.glob("atlas-restore-drill-*"))
    with fixture() as (source, folder, code):
        D.run(source, folder, code=code)
    check("no readable copy is left behind", set(root.glob("atlas-restore-drill-*")) == before)


def main() -> int:
    for name, fn in sorted(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:                      # noqa: BLE001
                FAILED.append(name)
                traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
