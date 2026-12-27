"""test_ci_suite_runners.py - the runners CI uses to run suites side by side.

    python3 backend/test_ci_suite_runners.py

`tools/run_windows_suites.py` (the Windows backend shards) and
`tools/run_desktop_suites.mjs` (the desktop page shards) replaced two one-at-a-
time loops inside ci.yml on 2026-12-27. A runner that dropped a suite, ran one
twice, or swallowed a failure would turn a required check green having proved
less, so that is what is pinned here: every suite is in exactly one shard, a
failing suite fails the run, an empty shard is a failure, and two suites running
at once never share a state folder.
"""
import io
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "tools"))
import run_windows_suites as W  # noqa: E402

PASSED, FAILED, SKIPPED = [], [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def t_every_windows_suite_is_in_exactly_one_shard():
    ci = (REPO / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    block = ci.split("\n  backend-windows-shard:\n", 1)[1].split("\n  backend-windows:\n", 1)[0]
    names = [line.strip().rstrip(",").strip("'") for line in block.splitlines()
             if line.strip().startswith("'test_")]
    check("the Windows list was read out of ci.yml", len(names) > 100, len(names))
    check("... and every name on it is a suite that exists",
          all((HERE / n).is_file() for n in names),
          [n for n in names if not (HERE / n).is_file()])
    got = [n for i in range(1, 5) for n in W.shard_of(names, i, 4, 4)]
    check("four shards run every suite once and nothing else",
          sorted(got) == sorted(names), (len(got), len(names)))
    check("ci.yml hands that list to the runner, four at a time",
          "run_windows_suites.py --list $list" in block and "--jobs 4" in block)


def t_the_linux_shards_run_four_at_a_time():
    """Said on 2026-12-27 and not done: only Windows and desktop got --jobs."""
    ci = (REPO / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    runs = [line for line in ci.splitlines()
            if "python backend/run_suites.py --shard" in line]
    check("the Linux shards run four suites at once",
          len(runs) == 1 and "--jobs 4" in runs[0], runs)


def t_a_failure_fails_and_states_are_separate():
    where = Path(tempfile.mkdtemp(prefix="jarvis-ci-runner-"))
    try:
        seen = where / "seen"
        seen.mkdir()
        body = ("import os, time, pathlib\n"
                "d = pathlib.Path(os.environ['OPENJARVIS_CONFIG_DIR'])\n"
                "m = d / 'busy'\n"
                "assert not m.exists(), 'two suites share one state folder'\n"
                "m.write_text('x'); time.sleep(0.3); m.unlink()\n")
        names = []
        for i in range(6):
            (where / f"test_fake_{i}.py").write_text(body, encoding="utf-8")
            names.append(f"test_fake_{i}.py")
        (where / "test_red.py").write_text("print('FAIL  on purpose'); raise SystemExit(3)\n",
                                           encoding="utf-8")
        out = io.StringIO()
        failed = W.run(names + ["test_red.py"], 3, where, where / "state", out=out)
        text = out.getvalue()
        check("only the failing suite is reported, and the rest still ran",
              failed == ["test_red.py"], (failed, text[-600:]))
        check("... with an annotation that carries its last lines",
              "::error title=test_red.py exited 3::FAIL  on purpose" in text, text[-600:])
        lst = where / "list.txt"
        lst.write_text("test_red.py\n", encoding="utf-8")
        cli = [sys.executable, str(REPO / "tools" / "run_windows_suites.py"),
               "--list", str(lst), "--backend", str(where), "--jobs", "4"]
        env = dict(__import__("os").environ, OPENJARVIS_CONFIG_DIR=str(where / "cli"))
        red = subprocess.run(cli + ["--shard", "1/1"], env=env, capture_output=True,
                             text=True, timeout=120)
        check("a failing suite makes the command exit non-zero", red.returncode != 0,
              red.stdout[-600:])
        empty = subprocess.run(cli + ["--shard", "2/2"], env=env, capture_output=True,
                               text=True, timeout=120)
        check("a shard that selects no suite is a failure, not an empty green",
              empty.returncode != 0 and "selected no suite" in empty.stdout,
              empty.stdout[-600:])
    finally:
        shutil.rmtree(where, ignore_errors=True)


def t_every_desktop_suite_is_in_exactly_one_shard():
    node = shutil.which("node")
    if not node:
        SKIPPED.append("node")
        print("skip  node is not installed: the desktop runner is not checked here")
        return
    runner = REPO / "tools" / "run_desktop_suites.mjs"
    script = (
        f"const m = await import({json.dumps(runner.as_uri())});\n"
        "const fs = await import('node:fs');\n"
        "const all = fs.readdirSync('tests').filter((n) => n.endsWith('.mjs') && !m.NOT_SUITES.has(n));\n"
        "const got = [1, 2, 3, 4].flatMap((i) => m.shardOf(all, i, 4, 3));\n"
        "console.log(JSON.stringify({ all: all.sort(), got: got.sort(),\n"
        "  alone: [...m.ALONE], not: [...m.NOT_SUITES] }));\n")
    done = subprocess.run([node, "--input-type=module", "-e", script],
                          cwd=REPO / "jarvis-desktop", capture_output=True,
                          text=True, timeout=120)
    check("the desktop runner loads", done.returncode == 0, done.stderr[-600:])
    if done.returncode:
        return
    r = json.loads(done.stdout)
    check("four shards run every desktop suite once and nothing else",
          r["got"] == r["all"], (len(r["got"]), len(r["all"])))
    check("the harness and the three non-suites are the only files left out",
          sorted(r["not"]) == ["make-before-overlay.mjs", "poll-hygiene-measure.mjs",
                               "shots.mjs", "uikit.mjs"], r["not"])
    check("the suites that must run alone are real suites",
          set(r["alone"]) <= set(r["all"]), r["alone"])
    # A suite that writes into src/ beside suites that read every file in src/
    # fails at random. Any new one must be added to ALONE.
    writers = []
    for path in sorted((REPO / "jarvis-desktop" / "tests").glob("*.mjs")):
        text = path.read_text(encoding="utf-8")
        if "writeFileSync(stubPath" in text or 'join(here, "..", "src"' in text \
                and "writeFileSync(" in text:
            writers.append(path.name)
    check("every suite known to write into src/ is on the run-alone list",
          set(writers) <= set(r["alone"]), writers)


def t_a_windows_run_alone_suite_has_nothing_beside_it():
    where = Path(tempfile.mkdtemp(prefix="suite-alone-"))
    try:
        body = ("import sys, time, pathlib\n"
                "log = pathlib.Path('log.txt')\n"
                "def at():\n"
                "    with log.open('a') as f: f.write(f'{sys.argv[0]}|{time.time()}\\n')\n"
                "at(); time.sleep(0.5); at()\n")
        lone = sorted(W.ALONE)[0]
        names = [lone, "test_a.py", "test_b.py", "test_c.py"]
        for name in names:
            (where / name).write_text(body, encoding="utf-8")
        failed = W.run(names, 3, where, where / "state", out=io.StringIO())
        times = {}
        for line in (where / "log.txt").read_text(encoding="utf-8").splitlines():
            path, at = line.rsplit("|", 1)
            times.setdefault(Path(path).name, []).append(float(at))
        check("every suite ran once and passed",
              failed == [] and sorted(times) == sorted(names), (failed, sorted(times)))
        check("the run-alone suite started after every other had ended",
              times[lone][0] >= max(times[n][1] for n in names[1:]), times)
        real = {p.name for p in HERE.glob("test_*.py")}
        check("the run-alone suites are real suites", W.ALONE <= real, W.ALONE)
    finally:
        shutil.rmtree(where, ignore_errors=True)


def t_two_face_suites_never_run_at_once():
    node = shutil.which("node")
    if not node:
        SKIPPED.append("node")
        print("skip  node is not installed: the face turns are not checked here")
        return
    where = Path(tempfile.mkdtemp(prefix="suite-turns-"))
    try:
        (where / "tests").mkdir()
        body = ("const fs = await import('node:fs');\n"
                "const at = () => fs.appendFileSync('log.txt', `${process.argv[1]}|${Date.now()}\\n`);\n"
                "at(); await new Promise((r) => setTimeout(r, 600)); at();\n")
        names = ["faces.mjs", "face-pace.mjs", "animal-lids.mjs", "a.mjs", "b.mjs"]
        for name in names:
            (where / "tests" / name).write_text(body, encoding="utf-8")
        runner = REPO / "tools" / "run_desktop_suites.mjs"
        script = (f"const m = await import({json.dumps(runner.as_uri())});\n"
                  f"console.log(JSON.stringify(await m.run({json.dumps(names)}, 3)));\n")
        done = subprocess.run([node, "--input-type=module", "-e", script], cwd=where,
                              capture_output=True, text=True, timeout=120)
        check("every suite ran and passed",
              done.returncode == 0 and done.stdout.strip().endswith("[]"),
              done.stdout[-400:] + done.stderr[-400:])
        times = {}
        for line in (where / "log.txt").read_text(encoding="utf-8").splitlines():
            path, at = line.rsplit("|", 1)
            times.setdefault(Path(path).name, []).append(int(at))
        check("all five ran", sorted(times) == sorted(names), sorted(times))
        heavy = sorted(times[n] for n in names[:3])
        check("no two face or animal suites overlapped",
              all(a[1] <= b[0] for a, b in zip(heavy, heavy[1:])), heavy)
        check("the others still ran beside them",
              times["a.mjs"][0] < heavy[0][1], (times["a.mjs"], heavy[0]))
    finally:
        shutil.rmtree(where, ignore_errors=True)


def t_the_job_picker_never_pipes_into_grep():
    """pipefail + `printf | grep -q` answered "no match" for a match on a big
    pull request, so rust and the Windows suites were skipped (2026-12-27)."""
    ci = (REPO / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    block = ci.split("\n  changes:\n", 1)[1].split("\n  backend-windows-shard:\n", 1)[0]
    pick = block.split("pick() {", 1)[1].split("\n          }", 1)[0]
    check("the picker was read out of ci.yml", "grep -qE" in pick, pick)
    check("... and nothing is piped into it",
          not any("| grep" in line for line in pick.splitlines()
                  if not line.strip().startswith("#")), pick)


def main():
    for fn in (t_every_windows_suite_is_in_exactly_one_shard,
               t_the_linux_shards_run_four_at_a_time,
               t_a_failure_fails_and_states_are_separate,
               t_every_desktop_suite_is_in_exactly_one_shard,
               t_two_face_suites_never_run_at_once,
               t_a_windows_run_alone_suite_has_nothing_beside_it,
               t_the_job_picker_never_pipes_into_grep):
        print(f"--- {fn.__name__} ---")
        try:
            fn()
        except Exception as exc:  # pragma: no cover
            check(f"{fn.__name__} ran without crashing", False, repr(exc))
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
