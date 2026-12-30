"""test_fresh_install.py - a new PC can be set up from today's published folder.

Setup stopped at step 3 on every new PC for weeks: 55 patches would not go on
top of `jarvis-backend/`, and CI could not notice because it ran the script with
the patch list emptied (audit, 2026-12-30). This builds a new install the way
`scripts/apply-patches.ps1` and `scripts/install-atlas-linux.sh` do, from the
real folder and the real patch list, and checks that nothing is missing.
`ci.yml`'s powershell-5 job runs the whole script as well.

IF THIS FAILS after a change to `jarvis-backend/` or to a patch, read the header
of tools/finish_new_install.py: `--refresh` carries most changes across.

Run: python -B backend/test_fresh_install.py
"""
import ast
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import finish_new_install as N  # noqa: E402
import reconcile_live_backend as DEPLOY  # noqa: E402
import repair_live_backend_gaps as GAPS  # noqa: E402

FAILED, PASSED = [], []


def check(name, ok, detail=""):
    (PASSED if ok else FAILED).append(name)
    print(("ok    " if ok else "FAIL  ") + name + (f"\n        {detail}" if detail and not ok else ""))


def patches():
    text = (ROOT / "scripts" / "apply-patches.ps1").read_text(encoding="utf-8")
    return DEPLOY.parse_powershell_list(text, "PATCHES")


#: Hunks whose words are not in the finished file because something LATER
#: rewrote them: a newer patch, or a change to the published copy. The number is
#: how many of the hunk's own lines are gone. A NEW entry needs a reason: read
#: the finished file and make sure the hunk's work is really there.
SUPERSEDED = json.loads((ROOT / "backend" / "new-install" / "superseded.json")
                        .read_text(encoding="utf-8"))


def gone(texts):
    """{"patch file hunk": lines not found} for every hunk with a line missing."""
    out = {}
    for patch in patches():
        raw = (ROOT / "backend" / patch).read_text(encoding="utf-8")
        for name in DEPLOY.parse_patch_files(raw):
            if name not in texts:
                continue
            pre = DEPLOY.patch_pre_image(raw, name)
            for number, hunk in enumerate(DEPLOY.patch_hunks(raw, name), 1):
                own = DEPLOY.distinctive_added_lines(hunk["added"], pre)
                lost = [line for line in own if line not in texts[name]]
                if lost:
                    out[f"{patch} {name} {number}"] = len(lost)
    return out


def t_the_real_stack_is_on():
    texts = N.build(ROOT)
    lost = gone(texts)
    new = {k: v for k, v in lost.items() if v > SUPERSEDED.get(k, 0)}
    check("every patch in the real list is in a new install", not new, str(new)[:1500])
    stale = sorted(k for k in SUPERSEDED if k not in lost)
    check("the superseded list names nothing that is there after all", not stale, str(stale))
    for name, text in texts.items():
        tree = ast.parse(text)
        twice = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.ClassDef, ast.FunctionDef)):
                names = [n.name for n in node.body if isinstance(n, ast.FunctionDef)]
                twice += [n for n in names if names.count(n) > 1]
        check(f"{name}: nothing was put in twice", not twice, str(sorted(set(twice))))
    was = N.published(ROOT)
    routes = {n: set(re.findall(r"""["'](/api/[a-z0-9_/\-]+)["']""", t[N.FILES[0]]))
              for n, t in (("was", was), ("now", texts))}
    check("no address of the published copy is lost", not routes["was"] - routes["now"],
          str(sorted(routes["was"] - routes["now"])))
    wanted = {"/api/limits/settings", "/api/tasks", "/api/bench/run", "/api/phone/apps",
              "/api/attention/settings", "/api/schedule/upcoming"}
    check("the addresses a new PC used to lack are there", wanted <= routes["now"],
          str(sorted(wanted - routes["now"])))
    return texts


def t_the_next_update_finds_it_complete(texts):
    """The deploy tool and the repair tool must both have nothing left to do."""
    with tempfile.TemporaryDirectory() as tmp:
        live = Path(tmp)
        for name, text in texts.items():
            (live / name).write_text(text, encoding="utf-8", newline="")
        _d, staged, refused = DEPLOY.plan_deltas(
            live, patches(), repo=ROOT, state_patches=(), literals=True,
            show=lambda _r, _ref, p: (ROOT / "backend" / p).read_bytes())
        check("the deploy route refuses nothing on a new install", not refused, str(refused)[:800])
        check("and has nothing to add", not staged, str(sorted(staged)))
        left = []
        for repair in GAPS.REPAIRS.values():
            try:
                if GAPS.check_one(live, repair) != "already":
                    left.append(repair.name)
            except GAPS.Refused as exc:
                left.append(str(exc)[:120])
        check("no repair is left to make", not left, str(left))


def t_which_folders_it_touches(texts):
    with tempfile.TemporaryDirectory() as tmp:
        live = Path(tmp) / "new"
        live.mkdir()
        for name in N.FILES:
            shutil.copy2(ROOT / "jarvis-backend" / name, live / name)
        args = ["--backend-path", str(live)]
        check("a check alone says there is work and writes nothing",
              N.main(args) == 1 and not (live / N.MARKER).exists())
        check("a fresh copy is finished", N.main(args + ["--apply"]) == 0
              and all((live / n).read_text(encoding="utf-8") == texts[n] for n in N.FILES))
        kept = list(live.glob("_jarvis-backup-*-new-install/jarvis_hud.py"))
        check("the old files are kept", len(kept) == 1)
        check("a second run has nothing to do", N.main(args) == 0)
        crlf = (live / "jarvis_gate.py").read_bytes().replace(b"\n", b"\r\n")
        (live / "jarvis_gate.py").write_bytes(crlf)
        check("Windows line endings do not make it another folder", N.main(args) == 0)
        (live / "jarvis_gate.py").write_bytes(crlf + b"# mine\r\n")
        check("one changed line and the folder is left to the patch list",
              N.main(args + ["--apply"]) == N.NOT_NEW
              and (live / "jarvis_gate.py").read_bytes().endswith(b"# mine\r\n"))


def t_a_piece_that_does_not_fit_writes_nothing():
    text = "one\ntwo\nthree\n"
    diff = "--- a/x\n+++ b/x\n@@ -1,3 +1,4 @@\n one\n+new\n two\n three\n"
    check("a diff goes in", N.apply_diff(text, diff, "x.py") == "one\nnew\ntwo\nthree\n")
    for bad in ("one\n2\nthree\n", text + text):
        try:
            N.apply_diff(bad, diff, "x.py")
            check("a part that fits nowhere, or twice, is refused", False)
        except N.Refused:
            check("a part that fits nowhere, or twice, is refused", True)


def t_the_installers_use_it():
    windows = (ROOT / "scripts" / "apply-patches.ps1").read_text(encoding="utf-8")
    linux = (ROOT / "scripts" / "install-atlas-linux.sh").read_text(encoding="utf-8")
    check("the Windows script runs it before the patch list",
          0 < windows.find("finish_new_install.py") < windows.find("$wanted = @{}"))
    check("the Linux installer runs it", "tools/finish_new_install.py" in linux)


def main():
    try:
        texts = t_the_real_stack_is_on()
    except (N.Refused, DEPLOY.Refused) as exc:
        check("the published copy can be finished", False, str(exc)[:2000])
        texts = None
    if texts:
        t_the_next_update_finds_it_complete(texts)
        t_which_folders_it_touches(texts)
    t_a_piece_that_does_not_fit_writes_nothing()
    t_the_installers_use_it()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
