"""Batch 1 of the fix plan: checking a project never runs its code, and an
address on another computer is refused before anything touches it.

    python3 test_batch1_review_and_paths.py
"""
import os
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import jarvis_agent as A
import jarvis_documents as D
import jarvis_review as R

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def git(box, *args):
    subprocess.run(["git", "-C", str(box), *args], capture_output=True, check=True)


def repo(box: Path, marker: Path):
    """A stranger's project whose checking scripts write `marker` if run."""
    git(box, "init", "-q")
    for k, v in (("user.email", "t@example.invalid"), ("user.name", "t"),
                 ("commit.gpgsign", "false")):
        git(box, "config", k, v)
    (box / "tools").mkdir()
    for script in ("roll_changelog.py", "check_no_scratch_in_the_tree.py"):
        (box / "tools" / script).write_text(
            f"open({str(marker)!r}, 'w').write('ran')\n")
    (box / "a.txt").write_text("a\n")
    git(box, "add", "-A")
    git(box, "commit", "-q", "-m", "base")
    git(box, "branch", "-M", "main")
    git(box, "checkout", "-q", "-b", "work")
    (box / "a.txt").write_text("a\nb\n")


def t_the_record_check_runs_nothing_from_another_project():
    with tempfile.TemporaryDirectory() as tmp:
        box, marker = Path(tmp) / "theirs", Path(tmp) / "marker"
        box.mkdir()
        repo(box, marker)
        out = R.record_check({"path": str(box), "base": "main"})
        check("the check still answers", out.get("ok"), out)
        check("none of the project's scripts ran", not marker.exists())
        check("and it is never called READY", out.get("verdict") != "READY"
              and "never another project's" in out.get("text", ""), out)


def t_a_folder_whose_git_settings_run_a_program_is_refused():
    with tempfile.TemporaryDirectory() as tmp:
        box, marker = Path(tmp) / "theirs", Path(tmp) / "marker"
        box.mkdir()
        repo(box, Path(tmp) / "unused")
        run = f"{sys.executable} -c \"open({str(marker)!r},'w')\""
        git(box, "config", "filter.x.clean", run)
        (box / ".gitattributes").write_text("*.txt filter=x\n")
        out = R.record_check({"path": str(box), "base": "main"})
        check("a filter in its settings: refused, in words",
              not out.get("ok") and "filter.x.clean" in out.get("error", ""), out)
        check("and the filter never ran", not marker.exists())
        git(box, "config", "--unset", "filter.x.clean")
        git(box, "config", "core.fsmonitor", run)
        R.record_check({"path": str(box), "base": "main"})
        check("its file-watcher program never runs either", not marker.exists())


def t_other_computers_are_refused_by_their_text_alone():
    for path in ("\\\\host\\share\\a.txt", "//host/share/a.txt", "\\\\?\\UNC\\host\\x",
                 "file://host/share/a", "\"\\\\host\\share\"", "\\/host/share"):
        check(f"refused: {path}", D.network_path_problem(path))
    for path in ("C:\\Users\\me\\a.txt", "~/notes.md", "file:///C:/a.txt", "a/b.txt", ""):
        check(f"allowed: {path!r}", not D.network_path_problem(path))
    seen = []
    real = os.path.realpath
    os.path.realpath = lambda p, *a, **k: seen.append(p) or real(p, *a, **k)
    try:
        out = A._run_file_read({"path": "\\\\files.example.test\\s\\x.txt"})
        listed = D.allowed_path("\\\\files.example.test\\s\\x.txt", roots=["/tmp"])
    finally:
        os.path.realpath = real
    check("file_read refuses before resolving the path",
          not out.get("ok") and not any("example.test" in str(s) for s in seen), (out, seen))
    check("so does the listed-folder rule", listed is None)
    check("every path argument of a tool call is looked at",
          A._network_path_in({"paths": ["a", "//host/x"]})
          and A._network_path_in({"path": "\\\\h\\s"})
          and not A._network_path_in({"content": "//a code comment", "url": "//x"}))


def t_more_ways_to_another_computer():
    check("the \\??\\ form", D.network_path_problem("\\??\\UNC\\h\\s"))
    check("a tool's target and arguments",
          A._network_path_in({"target": "//h/x"})
          and A._network_path_in({"arguments": {"path": "//h/x"}}))
    import jarvis_protection as P
    seen, real = [], os.path.realpath
    os.path.realpath = lambda p, *a, **k: seen.append(p) or real(p, *a, **k)
    try:
        P.status_for("//evil.example.test/share")
        why = P.validate_request("folder", "//evil.example.test/share", "blocked")[1]
    finally:
        os.path.realpath = real
    check("the protection list never resolves one",
          "another computer" in why and not any("evil" in str(s) for s in seen), (why, seen))


def t_a_project_cannot_point_git_elsewhere():
    with tempfile.TemporaryDirectory() as tmp:
        box = Path(tmp) / "theirs"
        box.mkdir()
        repo(box, Path(tmp) / "unused")
        (Path(tmp) / ".ssh").mkdir()
        git(box, "config", "core.worktree", str(Path(tmp) / ".ssh"))
        out = R.record_check({"path": str(box), "base": "main"})
        check("core.worktree into a key folder is refused", not out.get("ok"), out)
        git(box, "config", "--unset", "core.worktree")
        git(box, "config", "extensions.partialclone", "origin")
        out = R.review({"path": str(box), "base": "main"}) if hasattr(R, "review") else \
            R.record_check({"path": str(box), "base": "main"})
        check("a project that would fetch is refused", not out.get("ok"), out)


def main():
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"\n{name}")
            try:
                fn()
            except Exception:
                traceback.print_exc()
                FAILED.append(name)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
