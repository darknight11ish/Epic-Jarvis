#!/usr/bin/env python3
"""tools/check_installed_matches.py, against a made-up installed folder.

The folder is filled from this checkout's own commit (HEAD), then changed: one
file edited, one removed, one given Windows line endings. Nothing outside the
temporary folder is read or written.

    python3 backend/test_installed_matches.py
"""
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tools"))
import check_installed_matches as CHECK  # noqa: E402

PASSED: list = []
FAILED: list = []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def snapshot(folder: Path) -> dict:
    return {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in folder.iterdir()}


def main() -> int:
    repo, D = CHECK.REPO, CHECK.DEPLOY
    commit = D.git_rev_parse(repo, "HEAD")
    with tempfile.TemporaryDirectory() as tmp:
        live = Path(tmp)
        check("an empty folder is NOT CHECKED, never a match",
              CHECK.main(["--backend-path", tmp, "--ref", "HEAD"]) == 2)
        script = D.git_show_path(repo, commit, "scripts/apply-patches.ps1").decode("utf-8-sig")
        shipped = D.parse_powershell_list(script, "SHIPPED")
        listed = {Path(e).name for e in shipped}
        shipped += [n for n in D.BESIDE_DEPLOY_FILES if n not in listed]
        for repo_path, name in D.flatten_shipped(shipped):
            (live / name).write_bytes(D.git_show(repo, commit, repo_path))
        for name in D.PATCHED_FILES:
            (live / name).write_bytes(D.git_show_path(repo, commit, "jarvis-backend/" + name))

        got = CHECK.compare(repo, "HEAD", live)
        text, code = CHECK.report(got, "HEAD", live)
        check("a folder made from the commit matches", code == 0 and "MATCHES:" in text
              and not got["differs"] and not got["missing"] and got["checked"] > 100, text[:600])

        edited, gone, crlf = "jarvis_quick.py", "jarvis_agent.py", "jarvis_claims.py"
        (live / edited).write_bytes((live / edited).read_bytes() + b"# changed\n")
        (live / gone).unlink()
        (live / crlf).write_bytes((live / crlf).read_bytes().replace(b"\n", b"\r\n"))
        (live / "jarvis_gate.py").write_bytes(b"# an older gate\n")
        before = snapshot(live)
        got = CHECK.compare(repo, "HEAD", live)
        text, code = CHECK.report(got, "HEAD", live)
        check("an edited file is named as different", got["differs"] == [edited], str(got["differs"]))
        check("a removed file is named as missing", got["missing"] == [gone], str(got["missing"]))
        check("line endings alone are not a difference", got["line_ends"] == [crlf])
        check("a patched file is reported, without claiming it is wrong",
              got["patched_differs"] == ["jarvis_gate.py"] and "cannot tell" in text)
        check("then it does not match", code == 1 and "DOES NOT MATCH" in text)
        check("the folder is left exactly as it was", snapshot(live) == before)

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
