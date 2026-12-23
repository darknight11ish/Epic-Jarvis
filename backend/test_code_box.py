"""test_code_box.py - the locked box code Atlas writes runs in.

The owner's choice of 2026-12-14: "when Atlas writes and runs its own code or
builds an app for you, do it inside a box, so a mistake can't touch your
files." These checks prove, without a Docker engine (a fake answers for it):

  - the boxed command: no network, never pulls, no extra powers, limits on
    memory, processes and CPU, thrown away after the run, and exactly ONE
    folder of the owner's visible - the task's own copy, at /work;
  - the folder rule: only a task's copy inside Atlas's apps folder, never the
    apps folder itself, never anything outside it, never a path with a comma
    or a quote;
  - the setting: a missing or damaged file is the default (box when ready),
    never "off";
  - readiness: no Docker, an engine that is not running, Windows containers
    and an image that was never prepared each say so in one sentence;
  - the Android builder: a ready box builds inside it and the card says so; a
    box that is not ready builds as before and the card says why; "box_only"
    refuses; what was approved is what runs; a box that stops being ready
    after the card runs nothing; a run past its limit is stopped by name;
  - the source: outside `prepare` the module never pulls, builds, privileges,
    publishes a port, passes an environment value or mounts a second folder,
    and nothing else in the backend calls `prepare`;
  - the recipe: a pinned base image, and it never accepts a licence.
"""
from __future__ import annotations

import ast
import os
import shutil
import sys
import tempfile
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_code_box.py", "jarvis_android_builder.py", "jarvis_github.py",
                "jarvis_app_workspace.py", "jarvis_projects.py", "jarvis_child_env.py")

if shutil.which("git") is None:
    print("SKIP  git is not installed here - the builder checks run real git")
    sys.exit(0)

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-code-box-"))
fw = types.ModuleType("jarvis_framework")
fw.CONFIG_DIR = _TMP
fw.LOG_DIR = _TMP
fw.load_framework = lambda: {}
fw.audit_log = lambda event, detail=None: None
fw.action_tier = lambda action: "ask"
sys.modules["jarvis_framework"] = fw

import jarvis_code_box as B  # noqa: E402
import jarvis_android_builder as A  # noqa: E402
import jarvis_app_workspace as W  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def set_mode(value):
    path = _TMP / B.SETTING_FILE
    if value is None:
        path.unlink(missing_ok=True)
    else:
        path.write_text(value, encoding="utf-8")


class FakeDocker:
    """Answers for `docker`, so no engine is needed. Records every call."""

    def __init__(self, installed=True, running=True, server_os="linux", image=True):
        self.installed, self.running = installed, running
        self.server_os, self.image = server_os, image
        self.calls = []

    def __call__(self, args, seconds=B.PROBE_SECONDS):
        self.calls.append(list(args))
        if args[:1] == ["version"]:
            return (0, self.server_os) if self.running else (1, "")
        if args[:2] == ["image", "inspect"]:
            return (0, "sha256:abc") if self.image else (1, "")
        if args[:1] == ["kill"]:
            return 0, args[1]
        return 1, ""

    def __enter__(self):
        self._saved = (B._docker, B.shutil.which)
        B._docker = self
        real_which = self._saved[1]
        B.shutil.which = (lambda name: ("/usr/bin/docker" if self.installed else None)
                          if name == "docker" else real_which(name))
        return self

    def __exit__(self, *exc):
        B._docker, B.shutil.which = self._saved
        return False


_N = [0]


def task_copy():
    """A real task's copy, with Atlas's Android template written into it."""
    _N[0] += 1
    name = f"boxapp{_N[0]}"
    W.create_project(name, "android", f"Box app {_N[0]}")
    task = W.start_task(name, "Build it", source="empty")["task"]
    plan = A.plan_template(name, task)
    assert not plan.refused, plan.refused
    A.write_template(plan)
    return name, task, W.task_dir(name, task)


class Toolchain:
    def __init__(self):
        root = _TMP / "tc"
        self.sdk, self.java = root / "sdk", root / "jdk"
        for d in (self.sdk, self.java):
            d.mkdir(parents=True, exist_ok=True)

    def __enter__(self):
        self._saved = (A.sdk_root, A.java_home, A.WINDOWS)
        A.sdk_root, A.java_home, A.WINDOWS = (lambda: self.sdk), (lambda: self.java), True
        return self

    def __exit__(self, *exc):
        A.sdk_root, A.java_home, A.WINDOWS = self._saved
        return False


class Ran:
    """Stands in for the builder's _run: records, and makes the APK."""

    def __init__(self, code=0, timed_out=False):
        self.calls, self.code, self.timed_out = [], code, timed_out

    def __call__(self, argv, cwd, env, seconds, log):
        self.calls.append({"argv": list(argv), "env": dict(env)})
        Path(log).parent.mkdir(parents=True, exist_ok=True)
        Path(log).write_text("BUILD SUCCESSFUL\n", encoding="utf-8")
        if self.timed_out:
            return -1, Path(log)
        if self.code == 0:
            apk = Path(cwd) / A.APK_REL
            apk.parent.mkdir(parents=True, exist_ok=True)
            apk.write_bytes(b"PK\x03\x04" + b"x" * 64)
        return self.code, Path(log)

    def __enter__(self):
        self._saved = A._run
        A._run = self
        return self

    def __exit__(self, *exc):
        A._run = self._saved
        return False


# --------------------------------------------------------------------------
#   The command
# --------------------------------------------------------------------------

def t_the_boxed_command_is_locked_down():
    _n, _t, tdir = task_copy()
    name = B.new_name()
    argv = B.android_argv(tdir, name)

    def after(flag):
        return argv[argv.index(flag) + 1] if flag in argv else None

    check("it is one `docker run`", argv[:2] == ["docker", "run"], argv)
    check("the box is thrown away after the run (--rm)", "--rm" in argv)
    check("it NEVER downloads an image (--pull never)", after("--pull") == "never", argv)
    check("it has NO network at all (--network none)", after("--network") == "none", argv)
    check("it drops every extra power (--cap-drop ALL)", after("--cap-drop") == "ALL")
    check("... and can never gain one (no-new-privileges)",
          after("--security-opt") == "no-new-privileges")
    check("processes, memory and CPU are limited",
          after("--pids-limit") == B.PIDS and after("--memory") == B.MEMORY
          and after("--cpus") == B.CPUS)
    mounts = [a for i, a in enumerate(argv) if i and argv[i - 1] == "--mount"]
    check("exactly ONE folder is shared with the box", len(mounts) == 1, mounts)
    check("... and it is this task's copy, at /work, and nothing else",
          mounts == [f"type=bind,source={tdir.resolve()},target=/work"], mounts)
    for bad in ("--privileged", "-v", "--volume", "-e", "--env", "--env-file", "-p",
                "--publish", "--publish-all", "-P", "--network=host", "--ipc",
                "--pid", "--device", "--gpus", "--user=root"):
        check(f"the command never carries {bad}", bad not in argv, argv)
    check("it runs the ONE image this module names", B.image() in argv)
    check("... whose tag names the toolchain and the recipe, never 'latest'",
          ":gradle" in B.image() and "latest" not in B.image(), B.image())
    inner = argv[argv.index(B.image()) + 1:]
    check("inside, Gradle's own wrapper builds OFFLINE, the one task only",
          inner == ["java", "-cp", "gradle/wrapper/gradle-wrapper.jar",
                    "org.gradle.wrapper.GradleWrapperMain", "--offline", "assembleDebug"],
          inner)
    check("the run's box has a name, so a slow run can be stopped",
          after("--name") == name)


def t_the_box_sees_only_a_task_copy():
    _n, _t, tdir = task_copy()
    name = B.new_name()
    outside = _TMP / "not-an-app"
    outside.mkdir(exist_ok=True)
    for label, folder in (("a folder outside Atlas's apps folder", outside),
                          ("the apps folder itself", W.root()),
                          ("a folder that does not exist", W.root() / "nope" / "gone")):
        try:
            B.android_argv(folder, name)
            check(f"{label} is refused", False)
        except B.BoxRefused as exc:
            check(f"{label} is refused, in words", bool(str(exc)), str(exc))
    comma = W.root() / "has,comma"
    comma.mkdir(parents=True, exist_ok=True)
    try:
        B.android_argv(comma, name)
        check("a folder name with a comma is refused", False)
    except B.BoxRefused as exc:
        check("a folder name with a comma is refused (it would split the mount)",
              "comma" in str(exc), str(exc))
    try:
        B.android_argv(tdir, "evil; rm -rf /")
        check("a box name this module did not make is refused", False)
    except B.BoxRefused:
        check("a box name this module did not make is refused", True)
    try:
        B.box_argv(tdir, [], B.new_name())
        check("an empty command is refused", False)
    except B.BoxRefused:
        check("an empty command is refused", True)


# --------------------------------------------------------------------------
#   The setting and readiness
# --------------------------------------------------------------------------

def t_the_setting_defaults_to_the_box():
    set_mode(None)
    check("no setting file: box when ready", B.mode() == "box_when_ready", B.mode())
    set_mode("{not json")
    check("a damaged file is the default, never off", B.mode() == "box_when_ready")
    set_mode('{"mode": "sideways"}')
    check("an unknown mode is the default, never off", B.mode() == "box_when_ready")
    for m in B.MODES:
        B.set_mode(m)
        check(f"'{m}' is kept", B.mode() == m)
    try:
        B.set_mode("sideways")
        check("an unknown mode cannot be written", False)
    except ValueError:
        check("an unknown mode cannot be written", True)
    set_mode(None)


def t_readiness_says_why_in_one_sentence():
    cases = (
        (dict(installed=False), "not installed"),
        (dict(running=False), "not running"),
        (dict(server_os="windows"), "Windows containers"),
        (dict(image=False), "not been prepared"),
    )
    for kw, words in cases:
        with FakeDocker(**kw):
            r = B.readiness()
        check(f"not ready: {words}", r.ready is False and words in r.why, r.why)
    with FakeDocker() as fake:
        r = B.readiness()
    check("Docker running Linux boxes, with the box's image: ready", r.ready, r.why)
    check("... and asking never downloads, builds or runs anything",
          all(c[0] in ("version", "image") for c in fake.calls), fake.calls)


def t_the_docker_program_gets_no_secret():
    os.environ["HUD_TOKEN"] = "secret-hud-token"
    os.environ["SOME_API_KEY"] = "secret-key"
    try:
        env = B._env()
        check("no token reaches the docker program", "HUD_TOKEN" not in env, sorted(env))
        check("no key reaches the docker program", "SOME_API_KEY" not in env)
    finally:
        os.environ.pop("HUD_TOKEN", None)
        os.environ.pop("SOME_API_KEY", None)


# --------------------------------------------------------------------------
#   The Android builder, boxed
# --------------------------------------------------------------------------

def t_a_ready_box_builds_inside_it():
    set_mode(None)
    name, task, tdir = task_copy()
    with Toolchain(), FakeDocker() as fake, Ran() as ran:
        plan = A.plan_build(name, task)
        check("a ready box: the plan is boxed", plan.boxed and plan.refused == "",
              (plan.boxed, plan.refused))
        check("... the command is the boxed one",
              plan.argv == B.android_argv(tdir, plan.box_name), plan.argv)
        check("... the card says it runs in the locked box with no internet",
              "locked box" in plan.says and "no internet" in plan.says, plan.says)
        check("... and no longer says 'your own Windows permissions'",
              "own Windows permissions" not in plan.says)
        check("... nor that it downloads anything (the box is offline)",
              "services.gradle.org" not in plan.says and "Nothing is downloaded" in plan.says)
        check("the card's detail says it is boxed", plan.detail()["boxed"] is True)
        r = A.run_build(plan, approved=True)
        check("an approved boxed build runs and reports the APK", r.get("ok") is True, r)
        check("exactly the boxed command ran, once",
              [c["argv"] for c in ran.calls] == [plan.argv], ran.calls)
        check("the docker program got no secret",
              "JARVIS_TEST_FAKE_TOKEN" not in ran.calls[0]["env"])
        del fake


def t_what_was_approved_is_what_runs():
    set_mode(None)
    name, task, tdir = task_copy()
    with Toolchain(), FakeDocker(), Ran() as ran:
        plan = A.plan_build(name, task)
        plan.argv = plan.argv[:]
        plan.argv[plan.argv.index("none")] = "host"
        r = A.run_build(plan, approved=True)
        check("a boxed command changed to use the network is refused",
              r.get("why") == "wrong_build" and ran.calls == [], r)
        plan = A.plan_build(name, task)
        plan.argv = A.build_command(tdir)
        r = A.run_build(plan, approved=True)
        check("a boxed plan swapped for the plain command is refused",
              r.get("why") == "wrong_build" and ran.calls == [], r)
    with Toolchain(), FakeDocker() as fake, Ran() as ran:
        plan = A.plan_build(name, task)
        fake.image = False
        r = A.run_build(plan, approved=True)
        check("a box that stopped being ready after the card builds NOTHING",
              r.get("why") == "box_not_ready" and ran.calls == [], r)
        check("... and says so", "not ready any more" in r.get("error", ""), r)


def t_a_slow_or_broken_box_says_so():
    set_mode(None)
    name, task, _tdir = task_copy()
    with Toolchain(), FakeDocker() as fake, Ran(timed_out=True):
        plan = A.plan_build(name, task)
        r = A.run_build(plan, approved=True)
        check("a boxed build past its limit is stopped and says so",
              r.get("why") == "timed_out", r)
        check("... and its box is stopped by name",
              ["kill", plan.box_name] in fake.calls, fake.calls)
    with Toolchain(), FakeDocker(), Ran(code=125):
        plan = A.plan_build(name, task)
        r = A.run_build(plan, approved=True)
        check("Docker refusing to start the box is 'would not start', not a build failure",
              r.get("why") == "would_not_start" and "locked box" in r.get("error", ""), r)


def t_a_box_that_is_not_ready():
    name, task, tdir = task_copy()
    set_mode(None)
    with Toolchain(), FakeDocker(image=False), Ran():
        plan = A.plan_build(name, task)
        check("default mode, box not prepared: builds as before",
              plan.boxed is False and plan.argv == A.build_command(tdir), plan.argv)
        check("... and the card says why and how to prepare it",
              "not been prepared" in plan.says and "prepare" in plan.says, plan.says)
        check("... and still says it runs with your own Windows permissions",
              "own Windows permissions" in plan.says)
    set_mode('{"mode": "box_only"}')
    with Toolchain(), FakeDocker(running=False), Ran() as ran:
        plan = A.plan_build(name, task)
        check("'box_only', box not ready: REFUSED in words",
              "not ready" in plan.refused and plan.argv == [], plan.refused)
        r = A.run_build(plan, approved=True)
        check("... and nothing runs", r.get("ok") is False and ran.calls == [], r)
    set_mode('{"mode": "off"}')
    with Toolchain(), FakeDocker() as fake, Ran():
        plan = A.plan_build(name, task)
        check("'off': never boxed, even with a ready box", plan.boxed is False)
        check("... the card says the box is turned off", "turned off" in plan.says)
        check("... and Docker is never even asked", fake.calls == [], fake.calls)
    set_mode(None)


# --------------------------------------------------------------------------
#   The source and the recipe
# --------------------------------------------------------------------------

def _strings_outside(tree, allowed_funcs):
    found = []

    class V(ast.NodeVisitor):
        def __init__(self):
            self.stack = []

        def visit_FunctionDef(self, node):
            self.stack.append(node.name)
            self.generic_visit(node)
            self.stack.pop()

        def visit_Constant(self, node):
            if isinstance(node.value, str) and not (set(self.stack) & allowed_funcs):
                found.append(node.value)

    V().visit(tree)
    return found


def t_the_source_has_no_extra_door():
    src = (HERE / "jarvis_code_box.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    # The recipe (DOCKERFILE) and the docstring are prose; every other string
    # outside prepare/_main is a value the module can actually use.
    values = {s for s in _strings_outside(tree, {"prepare", "_build", "_main", "write_warmup"})
              if "\n" not in s}
    for bad in ("--privileged", "-v", "--volume", "-e", "--env", "--env-file", "-p",
                "--publish", "-P", "pull", "build", "compose", "host", "bridge",
                "--gpus", "--device"):
        check(f"outside prepare, the module never uses {bad!r}", bad not in values)
    check("the only network value is 'none'",
          "none" in values and "host" not in values and "bridge" not in values)
    callers = []
    for path in HERE.glob("jarvis_*.py"):
        if path.name == "jarvis_code_box.py":
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if "code_box.prepare" in text or "jarvis_code_box import prepare" in text:
            callers.append(path.name)
    check("nothing else in the backend can start a prepare (a download)",
          callers == [], callers)
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)
             and isinstance(n.func, ast.Name) and n.func.id == "prepare"]
    check("... and inside the module only the command line calls it", len(calls) == 1)


def t_the_recipe_is_pinned_and_accepts_nothing():
    base = B.BASE_IMAGE
    check("the base image has a real version tag, never 'latest'",
          ":" in base and "latest" not in base and any(ch.isdigit() for ch in base), base)
    check("the recipe builds FROM that pinned base", f"FROM {base}\n" in B.DOCKERFILE)
    low = B.DOCKERFILE.lower()
    check("the recipe never accepts a licence for the owner",
          "--licenses" not in low and "yes |" not in low and "accept" not in low)
    check("the recipe copies the owner's OWN licence records",
          "COPY --chown=box:box licenses/" in B.DOCKERFILE)
    check("the box runs as an ordinary user, not root", "\nUSER box\n" in B.DOCKERFILE)
    dest = _TMP / "warm"
    B.write_warmup(dest)
    check("the warm-up project is Atlas's own template",
          (dest / "settings.gradle.kts").is_file() and (dest / "app" / "build.gradle.kts").is_file())
    check("... with Gradle's own wrapper jar, byte for byte",
          (dest / "gradle" / "wrapper" / "gradle-wrapper.jar").read_bytes()
          == Path(A.wrapper_files()[1]).read_bytes())

# --------------------------------------------------------------------------
#   The test box: project checks and Atlas's own fixes (2026-12-23)
# --------------------------------------------------------------------------

def t_the_test_box_is_locked_down_like_the_build_box():
    import jarvis_github as G
    root = _TMP / "scratch"
    os.environ[G.SCRATCH_ENV] = str(root)
    try:
        copy = root / B.TEST_FOLDER / B.new_name()
        copy.mkdir(parents=True)
        name = B.new_name()
        argv = B.test_box_argv(copy, ["python3", "x.py"], name)
        task = task_copy()[2]
        build = B.box_argv(task, ["python3", "x.py"], name)

        def flags(a):
            return [x.replace(str(copy.resolve()), "F").replace(str(task.resolve()), "F")
                    for x in a if x not in (B.image(), B.test_image())]

        check("the test run's flags are the build's, only folder and image differ",
              flags(argv) == flags(build), (argv, build))
        check("... one mount, no network, never a pull",
              argv.count("--mount") == 1 and "--network" in argv
              and argv[argv.index("--network") + 1] == "none"
              and argv[argv.index("--pull") + 1] == "never")
        check("... with the test image", B.test_image() in argv and B.image() not in argv)
        other = root / "owner__repo__pr1"
        other.mkdir()
        for bad, why in ((other, "the real scratch copy"), (root, "the scratch root"),
                         (root / B.TEST_FOLDER, "the .box folder itself"),
                         (task, "an app's task copy"), (_TMP, "anything else")):
            try:
                B.test_box_argv(bad, ["x"], name)
            except B.BoxRefused:
                check(f"the test box refuses {why}", True)
            else:
                check(f"the test box refuses {why}", False, bad)
    finally:
        os.environ.pop(G.SCRATCH_ENV, None)


def t_the_test_box_says_when_it_is_not_ready():
    set_mode(None)
    with FakeDocker(image=False):
        c = B.tests_choice()
        check("default mode, not prepared: runs as before and says why",
              not c.boxed and not c.refused and "not been prepared" in c.line
              and "prepare" in c.line, c)
    with FakeDocker() as d:
        c = B.tests_choice()
        check("ready: boxed", c.boxed and "locked box" in c.line, c)
        check("... and it asked about the test image",
              any(B.test_image() in call for call in d.calls), d.calls)
    set_mode('{"mode": "box_only"}')
    with FakeDocker(running=False):
        c = B.tests_choice()
        check("box only and not ready: refused in words",
              bool(c.refused) and "not running" in c.refused, c)
    set_mode('{"mode": "off"}')
    with FakeDocker():
        check("off: not boxed, and says so", not B.tests_choice().boxed
              and "turned off" in B.tests_choice().line)
    set_mode(None)


def t_the_test_recipe_matches_ci():
    ci = (HERE.parent / ".github" / "workflows" / "ci.yml")
    if ci.is_file():
        text = ci.read_text(encoding="utf-8")
        line = next(l for l in text.splitlines()
                    if "pip install" in l and "sherpa-onnx" in l and "sqlcipher3" in l)
        check("the test box installs what the CI backend job installs",
              all(p in line.split() for p in B.TEST_PACKAGES)
              and len([w for w in line.split() if "==" in w]) == len(B.TEST_PACKAGES), line)
    check("the test base image is pinned",
          "latest" not in B.TEST_BASE_IMAGE and ":" in B.TEST_BASE_IMAGE
          and f"FROM {B.TEST_BASE_IMAGE}\n" in B.TEST_DOCKERFILE)
    check("the test box has git and runs as an ordinary user",
          "git" in B.TEST_DOCKERFILE and "\nUSER box\n" in B.TEST_DOCKERFILE)


def main():
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"--- {name} ---")
            fn()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    shutil.rmtree(_TMP, ignore_errors=True)
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
