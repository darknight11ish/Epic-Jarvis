"""jarvis_code_box.py - the locked box that code Atlas wrote runs in.

WHY THIS EXISTS

The owner's choice of 2026-12-14, in their own words: *"C (my pick): when Atlas
writes and runs its own code or builds an app for you, do it inside a box, so
a mistake can't touch your files."* It is option (c) of
`docs/DOCKER-INTEGRATION-DESIGN.md`, asked again and answered.

Before this module, the one place Atlas ran a real build of code it wrote was
the Android app builder (`jarvis_android_builder.py`): `gradlew.bat
assembleDebug`, which runs other people's build code **with the owner's own
Windows permissions** - `docs/ARCHITECTURE.md` section 11 says a git worktree is
not a sandbox, and the build card says so in words. This module is the box that
build now runs in, and the one place any later runner of written code (project
test runs, larger scripts) must go through.

WHAT THE BOX IS

One Docker container per run, started from ONE local image this module names
(`IMAGE`, built on this PC by `prepare` below, never pulled by a run), with:

  * ``--network none``      no internet and no home network: nothing can leave.
  * ``--pull never``        a missing image is a refusal, never a download.
  * ``--cap-drop ALL`` and ``--security-opt no-new-privileges``: no extra
    powers inside the box, and no way to gain them.
  * ``--pids-limit``, ``--memory``, ``--cpus``: a runaway build cannot take the
    PC down with it.
  * ONE bind mount: the task's own copy, at ``/work``. Nothing else of the
    owner's - not the home folder, not the backend folder, not `.gradle`, not
    the Android SDK on Windows. `box_argv()` refuses a folder that is not
    inside Atlas's own apps folder (`jarvis_app_workspace.root()`).
  * ``--rm``: the box is thrown away when the run ends, with whatever the code
    wrote anywhere but `/work`.
  * no ``--privileged``, no ``-e``, no ``-p``, no ``-v``, no second mount, ever.
    `backend/test_code_box.py` reads this file's own syntax tree and fails if
    any of those appears outside `prepare`.

WHY THE BOX NEEDS NO INTERNET FOR A BUILD

A Gradle build normally downloads Gradle itself and the Android Gradle plugin
on its first run. The box does that ONCE, when the image is built by
`prepare`: the image's own build runs Atlas's fixed template project with the
network on, so Gradle, the plugin and the Android SDK parts it asks for are
inside the image. Every later build runs ``--offline`` with ``--network none``.
Atlas's template has no other dependency (`jarvis_android_builder.py` writes
every Gradle file itself), so nothing else is ever needed.

WHO PREPARES THE BOX, AND WHY IT IS NOT A CARD YET

`prepare` downloads (the Java base image from Docker Hub, Gradle from
services.gradle.org, the plugin and SDK parts from Google). A download is a way
out of the PC (`docs/DOCKER-INTEGRATION-DESIGN.md` section 3.2), so this module
never does it from a chat, a route or a card: it runs only when the owner types
the command on the PC themselves (`python jarvis_code_box.py prepare`). It also
needs the Android SDK licences, and accepting those is the owner's, so
`prepare` copies the licence records the owner's own SDK already holds (the
files Android Studio or `sdkmanager --licenses` wrote when the owner agreed) and
refuses, in words, when there are none. Nothing here ever accepts a licence.

THE SETTING

`code-box.json` in the owner's settings folder, ``{"mode": ...}``:

(This is the Android build's rule. A repository's own checks always need the
box: see below.)

  * ``"box_when_ready"`` (the default, also when the file is missing or
    damaged): use the box whenever it is ready; when it is not (no Docker, the
    engine not running, the image not prepared), the build runs as it did
    before, and the card SAYS so and says how to prepare the box.
  * ``"box_only"``: never run written code outside the box; when it is not
    ready, the build is refused in words.
  * ``"off"``: never use the box. The card still says the build runs with the
    owner's own permissions.

Changed on the PC only (`python jarvis_code_box.py mode <name>`), like other
deep config; no route writes it, so no phone and no chat can loosen it.

WHAT IT DOES NOT CLAIM

  * A container is a strong wall, not a perfect one: a bug in Docker or the
    Linux kernel could still let code out. It is far stronger than running
    with the owner's own permissions, which is what it replaces.
  * The box is Linux. Code that only runs on Windows cannot go in it.
  * It has not been driven on the owner's PC yet; see the field-test plan.

PROJECT TESTS AND ATLAS'S OWN BUG FIXES (2026-12-23)

The check stage of `jarvis_github.py` (the fix-and-push and open-a-pull-request
flows) runs a repository's own checks: the pull request's code, or the code
Atlas wrote. Those now run in a second box image (`test_image()`: Python, git and
the same packages CI installs), built by the same `prepare`. The box is given a
THROWAWAY copy of the scratch copy, made for that one run and deleted after it
(`check_test_folder`), so code inside cannot plant a hook or a setting in the
copy that is later pushed. Every other flag is the same as an Android build's.
The checks have NO way outside the box (2026-12-30): when it is not ready, or
its mode is "off", they are refused in words, whatever the mode says. The mode
still decides what an Android build does.

Standard library only. It runs only the `docker` program.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

#: Bumped by hand when the Dockerfile below changes, so an image prepared from
#: an older recipe is "not ready" rather than silently used.
BOX_REVISION = 1

#: The pinned Java base. A dated, versioned tag - never `latest` - so it cannot
#: change under the owner without a change to this file.
BASE_IMAGE = "eclipse-temurin:17.0.21_9-jdk-noble"

#: The test box: a pinned Python base, and the packages the `backend` job of
#: `.github/workflows/ci.yml` installs (`backend/test_code_box.py` compares the
#: two), so a suite that passes in CI can run here with no network.
TEST_REVISION = 1
TEST_BASE_IMAGE = "python:3.12.8-slim-bookworm"
TEST_PACKAGES = ("numpy==2.5.3", "sherpa-onnx==1.13.8", "onnxruntime==1.30.0",
                 "cryptography==50.0.1", "pyyaml==6.0.3", "pillow==13.1.0",
                 "fsrs==6.3.2", "img2pdf==0.6.3", "pikepdf==10.13.0.post1",
                 "sqlcipher3==0.6.5")
#: The folder, inside `jarvis_github`'s scratch root, that holds one run's
#: throwaway copy.
TEST_FOLDER = ".box"

#: Inside the box.
WORKDIR = "/work"
GRADLE_HOME = "/opt/gradle-home"
SDK_HOME = "/opt/android-sdk"

#: Limits for one run. A build that needs more than this is not a small app.
MEMORY = "6g"
CPUS = "4"
PIDS = "1024"
#: How long `docker` may take to answer a status question.
PROBE_SECONDS = 20.0

#: The three modes, and the default.
MODES = ("box_when_ready", "box_only", "off")
DEFAULT_MODE = "box_when_ready"
SETTING_FILE = "code-box.json"

#: A folder whose path holds one of these cannot be named safely to
#: `docker run --mount` (a comma splits the option; a quote or newline could
#: change what the line means), so it is refused rather than escaped.
_BAD_PATH = re.compile(r'[,"\'\n\r\t]')

#: What the box runs for an Android build: the fixed Gradle wrapper the
#: template carries, started by Java directly (the box is Linux, and the task
#: holds `gradlew.bat`, which Linux cannot run), offline.
ANDROID_TASK = "assembleDebug"


def _versions() -> tuple:
    """(Gradle, Android Gradle plugin) - read from the builder, so the box and
    the template can never disagree about the toolchain."""
    import jarvis_android_builder as A
    return A.GRADLE_VERSION, A.AGP_VERSION


def image() -> str:
    """The ONE image a run may use. Its tag names the toolchain and the recipe,
    so a newer template or recipe makes an older image "not ready"."""
    gradle, agp = _versions()
    return f"atlas-code-box:gradle{gradle}-agp{agp}-r{BOX_REVISION}"


DOCKERFILE = f"""\
# The locked box for code Atlas writes (backend/jarvis_code_box.py).
# Built ON THIS PC by `python jarvis_code_box.py prepare`, never pulled.
FROM {BASE_IMAGE}
RUN useradd --create-home --uid 1000 box \\
 && mkdir -p {SDK_HOME}/licenses {GRADLE_HOME} {WORKDIR} \\
 && chown -R box:box {SDK_HOME} {GRADLE_HOME} {WORKDIR}
# The licence records the owner's own Android SDK already holds - copied as
# they are; this recipe never agrees to anything itself.
COPY --chown=box:box licenses/ {SDK_HOME}/licenses/
ENV ANDROID_HOME={SDK_HOME} \\
    ANDROID_SDK_ROOT={SDK_HOME} \\
    ANDROID_USER_HOME={GRADLE_HOME}/android \\
    GRADLE_USER_HOME={GRADLE_HOME} \\
    GRADLE_OPTS=-Dorg.gradle.daemon=false
USER box
# One build of Atlas's own template, WITH the network, so Gradle, the Android
# Gradle plugin and the SDK parts it asks for are inside the image. Every later
# build runs offline with no network at all.
COPY --chown=box:box warmup/ /tmp/warmup/
RUN cd /tmp/warmup \\
 && java -cp gradle/wrapper/gradle-wrapper.jar org.gradle.wrapper.GradleWrapperMain {ANDROID_TASK} \\
 && cd / && rm -rf /tmp/warmup
WORKDIR {WORKDIR}
"""


def test_image() -> str:
    """The ONE image a test run may use, named after its own recipe."""
    return f"atlas-test-box:py3.12-r{TEST_REVISION}"


TEST_DOCKERFILE = f"""\
# The locked box for project tests and Atlas's own fixes (jarvis_code_box.py).
# Built ON THIS PC by `python jarvis_code_box.py prepare`, never pulled.
FROM {TEST_BASE_IMAGE}
RUN apt-get update && apt-get install -y --no-install-recommends git \\
 && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir --disable-pip-version-check \\
    {" ".join(TEST_PACKAGES)}
RUN useradd --create-home --uid 1000 box && mkdir -p {WORKDIR} && chown box:box {WORKDIR} \\
 && git config --system --add safe.directory {WORKDIR} \\
 && git config --system core.autocrlf input
ENV PYTHONIOENCODING=utf-8 \\
    PYTHONDONTWRITEBYTECODE=1
USER box
WORKDIR {WORKDIR}
"""


# --------------------------------------------------------------------------
#   The setting
# --------------------------------------------------------------------------

def _config_dir() -> Path:
    """Where the owner's own state lives - never a repository folder."""
    try:
        import jarvis_framework as fw
        where = getattr(fw, "CONFIG_DIR", None)
        if where:
            return Path(where)
    except Exception:
        pass
    return Path(os.environ.get("OPENJARVIS_CONFIG_DIR")
                or os.environ.get("JARVIS_CONFIG_DIR")
                or (Path.home() / ".openjarvis"))


def setting_path() -> Path:
    return _config_dir() / SETTING_FILE


def mode() -> str:
    """The owner's mode. A missing or damaged file is the default, never "off":
    a broken setting must not quietly take the box away."""
    try:
        got = json.loads(setting_path().read_text(encoding="utf-8"))
        value = got.get("mode") if isinstance(got, dict) else None
        return value if value in MODES else DEFAULT_MODE
    except Exception:
        return DEFAULT_MODE


def set_mode(value: str) -> str:
    """Writes the mode. Called only by the command line on the PC."""
    if value not in MODES:
        raise ValueError("the mode must be one of: " + ", ".join(MODES))
    path = setting_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"mode": value}), encoding="utf-8")
    os.replace(tmp, path)
    return value


# --------------------------------------------------------------------------
#   Is the box ready?
# --------------------------------------------------------------------------

#: The one seam every `docker` call goes through, so a test can answer for
#: Docker without a Docker engine. Returns (exit code, stdout).
def _docker(args: list, seconds: float = PROBE_SECONDS) -> tuple:
    exe = shutil.which("docker")
    if not exe:
        return 127, ""
    try:
        done = subprocess.run([exe] + list(args), stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=seconds, env=_env())
    except subprocess.TimeoutExpired:
        return 124, ""
    except (OSError, ValueError):
        return 126, ""
    return done.returncode, done.stdout.decode("utf-8", "replace").strip()


def _env() -> dict:
    """The `docker` program gets the same allow-list every child gets - no
    token, no key, no password - and nothing is passed on into the box."""
    try:
        import jarvis_child_env
        return jarvis_child_env.inherited()
    except Exception:
        keep = ("PATH", "SYSTEMROOT", "SystemRoot", "TEMP", "TMP", "HOME",
                "USERPROFILE", "APPDATA", "LOCALAPPDATA", "ProgramData",
                "ProgramFiles", "DOCKER_HOST", "DOCKER_CONTEXT")
        return {k: v for k, v in os.environ.items() if k in keep}


@dataclass
class Ready:
    ready: bool
    why: str = ""          # one plain sentence when not ready

    def detail(self) -> dict:
        return {"ready": self.ready, "why": self.why}


PREPARE_HINT = ("To set it up once, run this on the PC: "
                "python jarvis_code_box.py prepare (in the backend folder)")


def readiness(tag: Optional[str] = None) -> Ready:
    """Docker present, its engine running Linux boxes, and the box's own image
    on this PC. Each failure is one plain sentence. Nothing is downloaded.
    `tag` is the image asked about: the Android box's unless a test box."""
    if not shutil.which("docker"):
        return Ready(False, "Docker is not installed on this PC")
    code, out = _docker(["version", "--format", "{{.Server.Os}}"])
    if code != 0:
        return Ready(False, "Docker is installed but not running")
    if out.strip().lower() != "linux":
        return Ready(False, "Docker is set to Windows containers, and the box needs "
                            "Linux containers")
    code, _ = _docker(["image", "inspect", "--format", "{{.Id}}", tag or image()])
    if code != 0:
        return Ready(False, "the box has not been prepared on this PC yet")
    return Ready(True)


# --------------------------------------------------------------------------
#   The one command a boxed run is
# --------------------------------------------------------------------------

class BoxRefused(Exception):
    """A plain-words reason the box will not run something."""


def _inside(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except (ValueError, OSError):
        return False


def check_folder(folder: Path) -> Path:
    """The ONE folder a box may see: a task's copy inside Atlas's own apps
    folder, an existing directory, with a path Docker can be told plainly."""
    import jarvis_app_workspace as W
    folder = Path(folder)
    if not folder.is_dir():
        raise BoxRefused("that folder does not exist")
    if not _inside(folder, W.root()) or folder.resolve() == W.root().resolve():
        raise BoxRefused("the box may only see a task's own copy inside Atlas's apps folder")
    if _BAD_PATH.search(str(folder.resolve())):
        raise BoxRefused("that folder's name has a comma or a quote in it, which the box "
                         "cannot be told safely")
    return folder.resolve()


def new_name() -> str:
    """A name for one run's box, so a run past its time limit can be stopped."""
    return "atlas-box-" + uuid.uuid4().hex[:12]


def check_test_folder(folder: Path) -> Path:
    """The ONE folder a test box may see: a throwaway copy made for one run,
    directly inside `.box` in the GitHub tool's scratch root."""
    import jarvis_github as G
    folder = Path(folder)
    if not folder.is_dir():
        raise BoxRefused("that folder does not exist")
    home = (Path(G.scratch_root()) / TEST_FOLDER).resolve()
    if folder.resolve().parent != home or not re.fullmatch(r"atlas-box-[0-9a-f]{12}",
                                                          folder.resolve().name):
        raise BoxRefused("the test box may only see the throwaway copy made for this run")
    if _BAD_PATH.search(str(folder.resolve())):
        raise BoxRefused("that folder's name has a comma or a quote in it, which the box "
                         "cannot be told safely")
    return folder.resolve()


def box_argv(folder: Path, inner: list, name: str) -> list:
    """THE boxed command. Every flag is fixed here; only the task folder, the
    run's name and the command inside vary, and each is checked."""
    return _locked(check_folder(folder), inner, name, image())


def test_box_argv(folder: Path, inner: list, name: str) -> list:
    """The same locked command for a test run: the throwaway copy, the test image."""
    return _locked(check_test_folder(folder), inner, name, test_image())


def _locked(folder: Path, inner: list, name: str, tag: str) -> list:
    if not re.fullmatch(r"atlas-box-[0-9a-f]{12}", name or ""):
        raise BoxRefused("that is not a box name this module made")
    if not inner or not all(isinstance(a, str) for a in inner):
        raise BoxRefused("there is nothing to run")
    return ["docker", "run", "--rm", "--pull", "never", "--network", "none",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--pids-limit", PIDS, "--memory", MEMORY, "--cpus", CPUS,
            "--name", name,
            "--mount", f"type=bind,source={folder},target={WORKDIR}",
            "--workdir", WORKDIR,
            tag] + list(inner)


def android_inner() -> list:
    """What runs inside the box for an Android build: Gradle's own wrapper,
    offline, the one task the builder allows."""
    return ["java", "-cp", "gradle/wrapper/gradle-wrapper.jar",
            "org.gradle.wrapper.GradleWrapperMain", "--offline", ANDROID_TASK]


def android_argv(folder: Path, name: str) -> list:
    return box_argv(folder, android_inner(), name)


def stop(name: str) -> None:
    """Stops one run's box (a run past its time limit). Best effort: the box is
    `--rm`, so a stopped box is also removed."""
    if re.fullmatch(r"atlas-box-[0-9a-f]{12}", name or ""):
        _docker(["kill", name], seconds=PROBE_SECONDS)


@dataclass
class Choice:
    """What the builder should do for one build, decided before the card."""
    boxed: bool
    refused: str = ""      # set only in "box_only" mode when the box is not ready
    line: str = ""         # the sentence the card carries about the box
    name: str = ""         # the run's box name, when boxed


BOXED_LINE = ("It runs inside Atlas's locked box: the box can see only this task's "
              "folder, has no internet, and cannot touch the rest of your PC. "
              "Nothing is downloaded.")


def android_choice(folder: Path) -> Choice:
    """Box or not, for one Android build, and the words that say which."""
    chosen = mode()
    if chosen == "off":
        return Choice(False, line="The locked box is turned off in your settings, so "
                                  "this runs with your own Windows permissions.")
    ready = readiness()
    if ready.ready:
        try:
            check_folder(folder)
        except BoxRefused as exc:
            ready = Ready(False, str(exc))
    if ready.ready:
        return Choice(True, line=BOXED_LINE, name=new_name())
    if chosen == "box_only":
        return Choice(False, refused=f"The locked box is not ready ({ready.why}), and your "
                                     f"setting says to build only inside it. {PREPARE_HINT}.")
    return Choice(False, line=f"The locked box is not ready ({ready.why}), so this runs "
                              f"with your own Windows permissions, as before. "
                              f"{PREPARE_HINT}.")


TEST_BOXED_LINE = ("The checks run inside Atlas's locked box: it sees only a throwaway "
                   "copy of this folder, has no internet, and cannot touch the rest of "
                   "your PC. Nothing is downloaded.")


def tests_choice() -> Choice:
    """The box, or a refusal. NO BOX, NO RUN (the owner's plan of 2026-12-30):
    the checks run code from a pull request or from a model, so no mode setting
    lets them run with this PC's own permissions."""
    if mode() == "off":
        return Choice(False, refused="The locked box is turned off in your settings, and "
                                     "code checks only run inside it, so nothing was run. "
                                     "On the PC: python jarvis_code_box.py mode "
                                     "box_when_ready")
    ready = readiness(test_image())
    if ready.ready:
        return Choice(True, line=TEST_BOXED_LINE)
    return Choice(False, refused=f"The locked box is not ready ({ready.why}), and code "
                                 f"checks only run inside it, so nothing was run. "
                                 f"{PREPARE_HINT}.")


# --------------------------------------------------------------------------
#   prepare - typed by the owner on the PC, never reached from anywhere else
# --------------------------------------------------------------------------

def _licences() -> Optional[Path]:
    import jarvis_android_builder as A
    sdk = A.sdk_root()
    if not sdk:
        return None
    folder = Path(sdk) / "licenses"
    if folder.is_dir() and any(p.is_file() for p in folder.iterdir()):
        return folder
    return None


def write_warmup(dest: Path) -> None:
    """Atlas's own fixed template, written into the image's build folder, so
    the image's one networked build fetches exactly what a real build needs."""
    import jarvis_android_builder as A
    texts = A._texts("warmup", "Warmup", "#101828", "#7cc4ff")
    texts[f"{A.ASSET_DIR}/index.html"] = "<!doctype html><title>Warmup</title>"
    texts[f"{A.ASSET_DIR}/app.css"] = "body{}"
    texts[f"{A.ASSET_DIR}/app.js"] = ""
    for rel, text in texts.items():
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode("utf-8"))
    _bat, jar = A.wrapper_files()
    target = dest / "gradle" / "wrapper" / "gradle-wrapper.jar"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(Path(jar).read_bytes())


def _build(say: Callable[[str], None], tag: str, dockerfile: str,
           fill: Callable[[Path], None]) -> bool:
    with tempfile.TemporaryDirectory(prefix="atlas-code-box-") as tmp:
        ctx = Path(tmp)
        (ctx / "Dockerfile").write_text(dockerfile, encoding="utf-8")
        fill(ctx)
        exe = shutil.which("docker") or "docker"
        done = subprocess.run([exe, "build", "--tag", tag, str(ctx)], env=_env())
    if done.returncode != 0:
        say(f"{tag} was not prepared: docker build failed (exit code "
            f"{done.returncode}). Nothing else was changed.")
        return False
    return True


def prepare(say: Callable[[str], None] = print) -> int:
    """Builds the two box images on this PC. ONLY the command line calls this."""
    ready = readiness()
    if ready.why in ("Docker is not installed on this PC", "Docker is installed but not running",
                     "Docker is set to Windows containers, and the box needs Linux containers"):
        say("Cannot prepare the box: " + ready.why + ".")
        return 2
    say("This downloads, once: the Python base image " + TEST_BASE_IMAGE + " from Docker "
        "Hub, git from Debian and the test packages from PyPI. Nothing of yours is sent. "
        "Building " + test_image() + " ...")
    tests_ok = _build(say, test_image(), TEST_DOCKERFILE, lambda ctx: None)
    if tests_ok:
        say("The test box is ready. Project checks and Atlas's own fixes now run inside it.")
    licences = _licences()
    if licences is None:
        say("Cannot prepare the box for Android builds: your Android SDK has no accepted "
            "licences yet. Accept them yourself first (Android Studio, or sdkmanager "
            "--licenses), then run this again. Atlas never accepts a licence for you.")
        return 2
    say("This downloads, once: the Java base image " + BASE_IMAGE + " from Docker Hub, "
        "Gradle from services.gradle.org, and the Android Gradle plugin and SDK parts "
        "from Google. Nothing of yours is sent. Building " + image() + " ...")

    def fill(ctx: Path) -> None:
        shutil.copytree(licences, ctx / "licenses")
        write_warmup(ctx / "warmup")

    if not _build(say, image(), DOCKERFILE, fill) or not tests_ok:
        return 1
    say("The box is ready. Android app builds now run inside it.")
    return 0


def _main(argv: list) -> int:
    if argv[:1] == ["prepare"]:
        return prepare()
    if argv[:1] == ["mode"] and len(argv) == 2:
        try:
            print("The locked box's mode is now: " + set_mode(argv[1]))
            return 0
        except ValueError as exc:
            print(str(exc))
            return 2
    if argv[:1] == ["status"] or not argv:
        r = readiness()
        print(f"mode: {mode()}")
        print("ready" if r.ready else f"not ready: {r.why}")
        return 0
    print("usage: python jarvis_code_box.py [status | prepare | mode "
          + "|".join(MODES) + "]")
    return 2


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
