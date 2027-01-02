"""jarvis_framework.py - the config every other module reads.

REBUILT, NOT RECOVERED. READ THIS FIRST.

The original of this file does not exist anywhere. Not on the owner's machine,
not in any installer or package, not in a 104 MB export of every claude.ai
conversation, not in any local transcript store. It was searched for and it is
gone.

This is a reconstruction from three things that DO exist:

  1. `jarvis-framework.toml` - 979 lines, the exact file this module parses.
  2. `JARVIS-FRAMEWORK.md` - its written twin, which opens by saying
     "everything below is also written into jarvis-framework.toml, which the
     code actually reads."
  3. Fifty-six call sites across the fifteen surviving modules that import it.

Those call sites are the specification, and they are narrow. The whole of what
this module must provide is:

    load_framework()   the parsed config, as a dict
    action_tier(name)  which tier an action falls in
    audit_log(e, d)    one JSON line on disk
    CONFIG_DIR         where state lives
    LOG_DIR            where the log lives - log_dir() lets the config's
                       [logging].log_directory, or JARVIS_LOG_DIR, move it
                       (the latter is how a test run keeps out of the owner's
                       real log; see log_dir() and backend/run_suites.py)

Nothing else is referenced by anything. Where the original did more, that more
is not reconstructible and is not here. Anything below that could not be
derived from a call site or from the config is marked INFERRED, so a later
reader can tell what is known from what is guessed.

WHY IT MATTERS THAT THIS ONE IS FIRST

Fifteen of the sixteen surviving modules import it, `jarvis_gate` among them.
Until this file exists, `import jarvis_gate` raises ModuleNotFoundError and
nothing else in the backend can even be loaded, let alone tested. It is the
bottom of the stack.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Optional

# tomllib is stdlib from Python 3.11. The backend's own __pycache__ says
# cpython-312, so it is there. tomli is accepted as a fallback rather than
# assumed absent, because a config parser that dies on import takes the whole
# backend with it.
try:
    import tomllib as _toml
except ModuleNotFoundError:  # pragma: no cover - 3.10 and earlier
    try:
        import tomli as _toml  # type: ignore
    except ModuleNotFoundError:
        _toml = None  # type: ignore


# --------------------------------------------------------------------------
#   Where things live
# --------------------------------------------------------------------------
#
# `~/.openjarvis` is not a guess. The surviving code and docs put five separate
# things there by name: appearance.json, memory.db, the HUD token, holds.db and
# approvals.db. backend/README.md also records that the environment variable is
# read "because the backend does - reading a different directory from the
# backend would be worse than not reading one at all".

def _config_dir() -> Path:
    env = os.environ.get("OPENJARVIS_CONFIG_DIR") or os.environ.get("JARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


#: Where state lives. Used as `Path(fw.CONFIG_DIR)` in some call sites and as
#: `fw.CONFIG_DIR / "approvals.db"` in others, so it has to BE a Path - a str
#: would satisfy the first and raise TypeError on the second.
CONFIG_DIR: Path = _config_dir()

#: Where the audit log is written. `[logging].log_directory` in the config can
#: override it per call, and JARVIS_LOG_DIR (LOG_DIR_ENV) overrides both - that
#: last one is for test isolation; see log_dir(). Two call sites read this
#: constant directly as `Path(fw.LOG_DIR)`.
LOG_DIR: Path = CONFIG_DIR / "logs"

#: The name of the config file, looked for in several places below.
CONFIG_NAME = "jarvis-framework.toml"

#: The environment variable that moves the audit log for one process - test
#: isolation, read fresh by log_dir() so it also works with a config that names
#: the owner's real folder. See log_dir(); run_suites.py sets it for every
#: suite, and the logging-machinery suites clear it.
LOG_DIR_ENV = "JARVIS_LOG_DIR"


# --------------------------------------------------------------------------
#   Ruling 8.5 (2026-10-21): a hand-run test file can never write the owner's
#   real audit log
# --------------------------------------------------------------------------
#
# The runner (backend/run_suites.py) already keeps suites out of the owner's log
# by setting JARVIS_LOG_DIR (2026-10-20). That still depends on the developer
# remembering to use the runner: a hand-run `python -B backend/test_x.py` once
# put 191 synthetic gate.asked lines into ~/.openjarvis/logs while the run
# looked completely local. This is the automatic defence in depth Ruling 8.5
# asks for - the resolver itself notices it is inside a directly-run test file
# and moves the log to a throwaway directory, so the mistake is not possible
# from the outside either. It is deliberately tiny and only ever runs for a
# `__main__` whose file name starts with `test_` and ends with `.py`.

_DIRECT_TEST_WHERE: Optional[Path] = None
_DIRECT_TEST_ASKED = False


def _test_main_name() -> Optional[str]:
    """The file name of the interpreter's `__main__` when it is a test file.

    None for everything else: a production import, the runner, `python -c`,
    `-m pytest`, a repl. `__main__.__file__` is absent for `-c` and `-m`, so
    those can never trip the guard."""
    try:
        main = sys.modules.get("__main__")
        path = getattr(main, "__file__", None)
        if not path:
            return None
        name = os.path.basename(str(path))
        if name.startswith("test_") and name.endswith(".py"):
            return name
        return None
    except Exception:
        return None


def _is_real_log_dir(where: Path) -> bool:
    """Whether `where` resolves to the owner's real log folder.

    The shipped config names `~/.openjarvis/logs/`, and the fallback is
    CONFIG_DIR/logs, which is the same folder unless the config directory
    itself was moved. A suite that points the config somewhere temp on purpose
    (the logging-machinery suites) is already isolated and is left alone -
    that is #684's behaviour, unchanged."""
    try:
        got = os.path.normcase(os.path.abspath(str(where)))
        candidates = {
            os.path.normcase(os.path.abspath(str(LOG_DIR))),
            os.path.normcase(os.path.abspath(
                str(Path(os.path.expanduser("~")) / ".openjarvis" / "logs"))),
        }
        return got in candidates
    except Exception:
        return False


def _direct_test_log_dir(where: Path) -> Path:
    """`where` unless this process is a hand-run test file writing the owner's
    real log, in which case a throwaway directory (made once per process) and
    one plain line on stderr.

    The runner's per-suite JARVIS_LOG_DIR is checked before this, so a suite
    that runs through the runner never reaches here; that also means this
    cannot change any suite's behaviour, only a direct run's."""
    global _DIRECT_TEST_WHERE, _DIRECT_TEST_ASKED
    if _test_main_name() is None or not _is_real_log_dir(where):
        return where
    if not _DIRECT_TEST_ASKED:
        _DIRECT_TEST_ASKED = True
        try:
            _DIRECT_TEST_WHERE = Path(tempfile.mkdtemp(prefix="jarvis-direct-"))
            print(f"direct test run: audit log redirected to {_DIRECT_TEST_WHERE}; "
                  f"use backend/run_suites.py", file=sys.stderr)
        except Exception:
            _DIRECT_TEST_WHERE = None
    return _DIRECT_TEST_WHERE or where


# --------------------------------------------------------------------------
#   A suite or probe can never write the owner's live settings folder
#   (2026-11-18, the review's ruling after the config incident)
# --------------------------------------------------------------------------
#
# THE INCIDENT THIS ANSWERS. A lane admitted it briefly wrote the owner's live
# config while probing: it turned the standing escalation switch off and
# lowered his monthly money cap to $5, then restored both, and while it was in
# that state the app showed him a card saying "$5.00 of $5.00" while the money
# file said $10.00. The rule from the review has two halves: the harness keeps
# its rule that no scratch lane writes live config, and the product gets this
# fail-fast guard so the mistake cannot stay silent when a process that has
# SAID it is a test or a probe reaches the owner's folder.
#
# THE MARKER IS NOT NEW. `backend/_where.py` sets JARVIS_SUITE_RUNNING=1 for
# every suite, and it already gates three behaviours in `jarvis_presets` and
# the history keeper. Reusing it is the point: a second "is this a test"
# variable would be a second thing to keep right, and the two could disagree.
#
# WHY THE LIVE FOLDER IS NOT `CONFIG_DIR`. CONFIG_DIR is the folder this
# process was ASKED to use, and with OPENJARVIS_CONFIG_DIR / JARVIS_CONFIG_DIR
# pointing somewhere temporary it is already safe - that is exactly what
# backend/run_suites.py does for every suite. This guard is the last line, for
# the target that reached the owner's own `~/.openjarvis` anyway: a module that
# resolved the live default before the override was set, a hard-coded default,
# or a probe that built the path itself. Reads are NOT touched: a test may
# legitimately read the owner's ledger and settings, and that is how the
# battery measures.
#
# IT REFUSES BY RAISING, never by quietly redirecting the write to a temporary
# folder: a silent redirect lets a suite that believes it wrote the live path
# report a pass it never earned. Every writer of a live settings file calls
# `refuse_live_config_write(target)` before it creates a folder or a file, so a
# refused write leaves the owner's folder exactly as it was. The live backend
# never sets the marker, so this is inert on the owner's own PC.

#: The environment variable that says "this process is a suite or a probe".
#: `backend/_where.py` sets it at import for every suite in this repository.
SUITE_RUNNING_ENV = "JARVIS_SUITE_RUNNING"


def suite_running() -> bool:
    """True when this process says it is a test/probe (JARVIS_SUITE_RUNNING)."""
    return bool(os.environ.get(SUITE_RUNNING_ENV))


def live_config_dir() -> Path:
    """The owner's own settings folder: `~/.openjarvis`, expanded fresh.

    Deliberately NOT built from CONFIG_DIR: an explicit
    OPENJARVIS_CONFIG_DIR / JARVIS_CONFIG_DIR that resolves to the live folder
    is still the live folder, and the safe answer for a suite is a folder that
    is not this one.
    """
    return Path(os.path.expanduser("~")) / ".openjarvis"


class LiveConfigWriteRefused(RuntimeError):
    """A suite or probe tried to write the owner's live settings folder.

    Raised instead of writing. The message names the file that was about to be
    written, says that nothing was written, and says which folder a suite must
    pass instead - the plain sentence the review asked for.
    """


def is_live_config_path(path) -> bool:
    """Whether `path` is (or is inside) the owner's live settings folder.

    Compared the way this platform compares names - separators and, on
    Windows, letter case are normalised - and normalised, so
    `~/.openjarvis/../.openjarvis/x` and (on Windows) an upper-case spelling
    are caught too. Never raises: a path it cannot read is not called live, and
    the refusal that matters is checked with the paths the writers really pass.
    """
    try:
        if isinstance(path, bytes):
            path = os.fsdecode(path)
        got = os.path.expanduser(os.fspath(path))
        got = os.path.normcase(os.path.normpath(os.path.abspath(got)))
        live = os.path.normcase(os.path.normpath(
            os.path.abspath(os.fspath(live_config_dir()))))
        return got == live or got.startswith(live + os.sep)
    except Exception:
        return False


def refuse_live_config_write(path) -> None:
    """Refuse a live-settings write while this process is a suite or a probe.

    A no-op in the live backend and in any suite that points its settings
    folder somewhere temporary; raises LiveConfigWriteRefused for a suite or
    probe that resolved the owner's `~/.openjarvis`. It writes nothing itself,
    so a refusal always means "the folder is exactly as it was".
    """
    if not suite_running() or not is_live_config_path(path):
        return
    raise LiveConfigWriteRefused(
        "a suite or probe tried to write the owner's live settings file "
        f"{os.fspath(path)}, so nothing was written. A suite must pass a "
        "temporary settings folder (--config-dir / OPENJARVIS_CONFIG_DIR) and "
        f"never write {live_config_dir()}."
    )


def _explicit() -> Optional[Path]:
    """The JARVIS_FRAMEWORK_TOML override, and a complaint if it is wrong.

    An explicit override that cannot be honoured used to be dropped from the
    candidate list in silence, falling through to whatever copy sat beside the
    module - a different config, no warning, and a tier table nobody chose.
    """
    raw = os.environ.get("JARVIS_FRAMEWORK_TOML")
    if not raw:
        return None
    p = Path(os.path.expanduser(raw))
    if p.is_file():
        return p
    _warn_once(f"JARVIS_FRAMEWORK_TOML points at {p}, which is not a file. "
               f"Falling back to the search path.", key="explicit_missing")
    return None


def config_path() -> Optional[Path]:
    """Where jarvis-framework.toml actually is, or None.

    Four places, in order of how specific they are. The owner's own copy sits
    BESIDE the modules and also one directory up - both were present in the
    folder - so both are searched rather than picking one and being right half
    the time.
    """
    here = Path(__file__).resolve().parent
    candidates = [
        _explicit(),
        CONFIG_DIR / CONFIG_NAME,
        here / CONFIG_NAME,
        here.parent / CONFIG_NAME,
    ]
    for c in candidates:
        if c and c.is_file():
            return c
    return None


# --------------------------------------------------------------------------
#   The config
# --------------------------------------------------------------------------

_LOCK = threading.RLock()
_CACHE: Optional[dict] = None
_CACHE_KEY: Optional[tuple] = None
_WARNED: set = set()


def _warn_once(msg: str, key: Optional[str] = None) -> None:
    """Say it to stderr, once per PROBLEM - where the problem is identified
    by `key`, not merely by having occurred before.

    A config problem that prints on every one of fifty-six calls is noise
    nobody reads; one that prints never is a silent default nobody notices.

    A single global flag was the wrong "once": the first bad tier value
    latched it, and every later problem - three more bad tiers, "config could
    not be parsed", "no TOML parser available" - was then silent for the rest
    of the process. Keyed now, so each distinct problem gets its one line.

    THE KEY MUST NAME THE VALUE, not just the setting, for anything a config
    reload can toggle back and forth. `unknown_action_tier` calls this with
    `key=f"unknown_tier_permissive:{val}"` rather than a bare
    "unknown_tier_permissive" - an admin who sets `unknown_action_tier =
    "auto"` (warned), fixes it, and later sets it to "auto" again gets a
    second warning, because that is a second occurrence of a dangerous
    config someone should see, not a repeat of the first one. A key that
    named only the setting would latch on the first bad value and stay
    silent for the rest of the process no matter how many times the danger
    came back.
    """
    k = key or msg
    if k in _WARNED:
        return
    _WARNED.add(k)
    print(f"jarvis_framework: {msg}", file=sys.stderr)


def _fresh(value: Any) -> Any:
    """A new copy of parsed TOML: tables and arrays copied, values shared.

    `deepcopy` did this and was the slowest part of an instant answer that
    changes something: the config is loaded over a thousand times in one.
    Parsed TOML is a plain tree (no shared or self-referring containers)
    whose values cannot be changed in place, so walking the two containers
    is the same copy.
    """
    if isinstance(value, dict):
        return {k: _fresh(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_fresh(v) for v in value]
    return value


def load_framework(*_args: Any, **_kwargs: Any) -> dict:
    """The parsed config, as a plain dict of sections.

    Takes and ignores arguments. That is not laziness - the surviving test
    suites wrap this function and forward whatever they were given:

        _orig_load = fw.load_framework
        def _patched_load(*a, **k):
            d = _orig_load(*a, **k)
            d.setdefault("logging", {})["log_directory"] = _TMP
            return d

    A signature of `()` would break every one of those on the first call.

    RETURNS A FRESH COPY EVERY TIME, and that is load-bearing rather than
    tidy. The wrapper above MUTATES what it is handed. If this returned the
    cached object, that `setdefault(...)["log_directory"] = _TMP` would write
    the test's temp path into the shared cache and leak into every module
    loaded afterwards - a test that quietly reconfigures the process. The
    parse is cached; the dict handed out is not the cached one.
    """
    global _CACHE, _CACHE_KEY
    with _LOCK:
        path = config_path()
        # Re-read when the file changes on disk. `change_own_config` is an
        # approvable action in [autonomy.tiers], so the config is expected to
        # be edited while the backend runs; a cache with no invalidation would
        # make an approved change appear to do nothing until a restart.
        key: tuple
        if path is None:
            key = ("missing",)
        else:
            try:
                st = path.stat()
                key = (str(path), st.st_mtime_ns, st.st_size)
            except OSError:
                key = (str(path), None, None)

        if _CACHE is not None and key == _CACHE_KEY:
            return _fresh(_CACHE)

        data: dict = {}
        if path is None:
            _warn_once(
                f"no {CONFIG_NAME} found (looked in {CONFIG_DIR}, "
                f"{Path(__file__).resolve().parent} and its parent). "
                "Every setting falls back to its default.")
        elif _toml is None:
            _warn_once(
                "no TOML parser available (needs Python 3.11+, or `pip install "
                f"tomli`). {path} is NOT being read.")
        else:
            try:
                # READ AS BYTES AND STRIP A BOM FIRST (2026-10-09). `tomllib`
                # refuses a UTF-8 byte-order mark: `\ufeff` is not a legal
                # first character of a TOML document, so `load()` on a BOM'd
                # file raises TOMLDecodeError. Every Windows program that
                # offers "UTF-8 with BOM" writes one, and Notepad's "UTF-8"
                # option did exactly that for years, so a settings file that
                # had been opened and saved once was suddenly unreadable.
                #
                # What made it worth fixing rather than documenting: the
                # except below turns that into an empty dict, so EVERY setting
                # silently fell back to its default - the owner edited their
                # settings and nothing they could see said the file was not
                # being read at all. `jarvis_limits._rewrite` already strips
                # the BOM before writing a line back; this is the reading half
                # of the same care.
                # `utf-8-sig` decodes a file with a BOM as plain text and one
                # without it exactly as `utf-8` would, so there is no "did we
                # strip it" branch to get wrong - and a stray U+FEFF that is
                # NOT at the start still raises, as it should.
                data = _toml.loads(path.read_bytes().decode("utf-8-sig"))
            except UnicodeDecodeError as exc:
                _warn_once(f"{path} is not valid UTF-8 text ({exc}). "
                           "Every setting falls back to its default.")
                data = {}
            except Exception as exc:
                # Never raise. Fifteen modules call this at import time; an
                # exception here means the whole backend fails to start over a
                # stray character in a config file, with a traceback pointing
                # at whichever module happened to import first.
                _warn_once(f"{path} could not be parsed ({type(exc).__name__}: "
                           f"{exc}). Every setting falls back to its default.")
                data = {}

        _CACHE, _CACHE_KEY = data, key
        return _fresh(data)


def reload_framework() -> dict:
    """Drop the cache and read from disk. INFERRED - no surviving call site
    uses this. It exists because `change_own_config` is an approvable action,
    and something has to be able to act on an approval without a restart."""
    global _CACHE, _CACHE_KEY
    with _LOCK:
        _CACHE = _CACHE_KEY = None
    return load_framework()


def section(name: str) -> dict:
    """One section, always a dict. INFERRED helper - the surviving code writes
    `fw.load_framework().get("logging", {})` by hand at seventeen sites, which
    is what this would have replaced."""
    val = load_framework().get(name)
    return val if isinstance(val, dict) else {}


# --------------------------------------------------------------------------
#   Tiers
# --------------------------------------------------------------------------

#: The four tiers, weakest first. `jarvis_gate` has its own copy of this order
#: (`_RANK`) for resolving a prompt that matches several patterns; this one is
#: here so an unrecognised value in the config can be rejected rather than
#: passed through to a caller that will compare it against these names.
TIERS = ("auto", "notify", "ask", "never")

#: What an unclassified action gets when the config does not say. The config's
#: own comment is the argument: "an action nobody classified is not thereby
#: safe." Both this and the config default to "ask", so the fallback chain
#: cannot bottom out in something permissive.
DEFAULT_UNKNOWN_TIER = "ask"


def unknown_action_tier() -> str:
    """The tier for an action that is in no table. Read from
    `[autonomy].unknown_action_tier`, and "ask" if that is missing, invalid,
    or MORE PERMISSIVE than "ask".

    THIS CLAMPS, and an earlier version of this function did not - it is the
    "no approve-all anywhere in Atlas; do not build one" rule, applied to a
    fallback rather than a feature. `[autonomy].unknown_action_tier = "auto"`
    used to be honoured after one stderr line, on the reasoning that
    jarvis_jobs._freeze_caps enforces a ceiling downstream and this module
    only reads config. That module is real - it is on the machine that runs
    Atlas, not in this repository - but nothing HERE can verify it, and a
    single edit to one config key is exactly the shape of "a control that
    approves everything nobody got round to classifying". The config's own
    comment already says the honest answer: "'ask' is the only defensible
    answer" for this key. Only "ask" and "never" are honoured now - both are
    at or below the safe default, so passing them through creates no
    approval, only a stricter one. "auto" and "notify" are refused exactly
    like a value that is not a tier at all: warned about, and clamped.
    """
    val = section("autonomy").get("unknown_action_tier", DEFAULT_UNKNOWN_TIER)
    val = str(val).strip().lower()
    if val in ("auto", "notify"):
        _warn_once(
            f"[autonomy].unknown_action_tier is {val!r}: an action NOBODY "
            f"CLASSIFIED would be auto-approved. Refusing to honour it - "
            f"there is no approve-all in Atlas - and using "
            f"{DEFAULT_UNKNOWN_TIER!r} instead.",
            key=f"unknown_tier_permissive:{val}")
        return DEFAULT_UNKNOWN_TIER
    if val not in TIERS:
        _warn_once(f"[autonomy].unknown_action_tier is {val!r}, which is not "
                   f"one of {TIERS}. Using {DEFAULT_UNKNOWN_TIER!r}.",
                   key=f"unknown_tier_invalid:{val}")
        return DEFAULT_UNKNOWN_TIER
    return val


def action_tier(action: str) -> str:
    """Which tier an action falls in: "auto", "notify", "ask" or "never" -
    the settings file's own line (file_action_tier, below), made stricter
    while Lockdown is on.

    LOCKDOWN (2026-09-28, jarvis_asks_first.py; docs/JARVIS-API.md section
    75): one tap makes every way out of the PC ask first, or stop. While it
    is on, a way out (jarvis_asks_first.LOCKDOWN_ACTIONS) whose line says
    "auto" or "notify" is "ask" here - so the gate asks, and every module
    that runs by itself (it accepts only "auto") stops. Only ever stricter:
    "ask" and "never" are left as they are, and nothing is written to the
    file. Without jarvis_asks_first.py (or an older copy of it) the file's
    own line is returned unchanged - the feature is simply not there.
    """
    tier = file_action_tier(action)
    try:
        import jarvis_asks_first
    except Exception:
        return tier
    try:
        got = str(jarvis_asks_first.lockdown_tier(str(action), tier))
    except Exception:
        # Lockdown could not be asked: a way out is stricter, never looser.
        try:
            way_out = bool(jarvis_asks_first.is_way_out(str(action)))
        except Exception:
            way_out = False
        return "ask" if way_out and tier in ("auto", "notify") else tier
    return got if got in TIERS else "ask"


def file_action_tier(action: str) -> str:
    """Which tier the settings file gives an action: "auto", "notify", "ask"
    or "never", without Lockdown (action_tier, above, adds it).

    The contract is pinned by a surviving test, which is the only reason this
    function's behaviour is known rather than guessed - test_jobs.py:253:

        self.assertEqual(fw.action_tier("web_research"), "auto")

    and `jarvis-framework.toml` has `web_research = "auto"` under
    `[autonomy.tiers]`, so the lookup is that table, keyed by the action name
    exactly as written.

    An action that is not in the table gets `unknown_action_tier`. An action
    that is in the table with a value that is not a tier is treated as absent
    and warned about - a typo'd tier must not silently become permission.
    """
    tiers = section("autonomy").get("tiers")
    if not isinstance(tiers, dict):
        # [autonomy.tiers] is a sub-table of [autonomy], so a TOML parse gives
        # it back nested. If it is missing entirely, every action is unknown,
        # which fails closed - and is worth saying out loud, because a config
        # that lost its tier table looks identical from the outside to one
        # where every action really is unclassified.
        return unknown_action_tier()

    raw = tiers.get(str(action))
    if raw is None:
        return unknown_action_tier()

    val = str(raw).strip().lower()
    if val not in TIERS:
        _warn_once(f"[autonomy.tiers].{action} is {raw!r}, which is not one of "
                   f"{TIERS}. Treating it as unclassified.")
        return unknown_action_tier()
    return val


def all_tiers() -> dict:
    """Every classified action and its tier. INFERRED - no surviving caller,
    but `jarvis_gate --review` and the HUD's autonomy pane both need a way to
    show the table, and reaching into load_framework() twice for it is the
    thing this module exists to avoid."""
    tiers = section("autonomy").get("tiers")
    if not isinstance(tiers, dict):
        return {}
    return {k: str(v).strip().lower() for k, v in tiers.items()
            if str(v).strip().lower() in TIERS}


# --------------------------------------------------------------------------
#   The audit log
# --------------------------------------------------------------------------
#
# What the config promises, and therefore what this has to do:
#
#   log_directory = "~/.openjarvis/logs/"      -> expanduser, and honour it
#   persistence_implemented = true             -> "one JSON line each"
#   log_write_failures_are_visible = true      -> "A failed log write now
#                                                 prints once to stderr
#                                                 instead of vanishing."
#
# That last line is a requirement, not a description, and it is the reason
# this function is more than three lines long.

_LOG_LOCK = threading.Lock()
_LOG_FAILED = False


def log_dir() -> Path:
    """Where the log goes, honouring `[logging].log_directory`.

    Read fresh each call rather than resolved once at import. The surviving
    test suites redirect logging by patching `load_framework` to rewrite
    log_directory to a temp folder - if this were captured at import time,
    that patch would do nothing and every test run would write into the real
    ~/.openjarvis/logs.

    THE TEST OVERRIDE, AND WHY IT EXISTS. `JARVIS_LOG_DIR`, when set and not
    empty, wins over BOTH the config's `[logging].log_directory` and
    CONFIG_DIR/logs. Moving the config folder alone is not enough: the config
    shipped beside these modules sets log_directory = "~/.openjarvis/logs/",
    which a temporary config folder does not move, and on 2026-10-20 local
    test suites appended synthetic events (191 gate.asked, 180
    backup.restore.card, 420 media_index.deleted ...) to the OWNER's real
    audit log while only their approvals DB was redirected. The environment
    override is read fresh each call, like the config, so it applies to the
    whole process without a restart. `backend/run_suites.py` sets it for every
    suite; the suites that test this machinery themselves clear it, because
    they choose their own log directory.

    THE HAND-RUN TEST GUARD (Ruling 8.5, 2026-10-21). The override only helps
    when the developer remembered the runner. A `__main__` whose file name
    starts with `test_` and ends with `.py` - a hand-run `python -B
    backend/test_x.py` - therefore gets a throwaway directory instead of the
    real folder, and one plain line on stderr saying so; see
    _direct_test_log_dir(). It is the last step only: an explicit JARVIS_LOG_DIR
    still wins, a config naming a temp folder is already isolated, and a
    production import never has such a `__main__`, so nothing else changes.
    """
    override = os.environ.get(LOG_DIR_ENV)
    if override:
        return Path(os.path.expanduser(override))
    cfg = section("logging")
    raw = cfg.get("log_directory")
    if raw:
        return _direct_test_log_dir(Path(os.path.expanduser(str(raw))))
    return _direct_test_log_dir(Path(LOG_DIR))


def logging_enabled() -> bool:
    cfg = section("logging")
    # Default true: the config ships with enabled = true, and a missing config
    # should not silently turn the audit trail off. A log that is not written
    # is indistinguishable from an event that did not happen.
    return bool(cfg.get("enabled", True))


#: TECHNICAL USAGE LINES (2027-01-01). These say only how busy Atlas was or what
#: its own machinery did: no card, no permission, no refusal, no setting, nothing
#: sent, changed or deleted, nothing a screen or a feature reads back. They are
#: written only while "usage history" is on (jarvis_speed.recording_on(), off
#: until the owner turns it on with a card).
#:
#: EVERY OTHER LINE IS WRITTEN WHATEVER THAT SWITCH SAYS - approvals, grants,
#: refusals, security events, actions taken, failures, and any name not listed
#: here. backend/fixtures/audit_events.json sorts every line name in the code,
#: and test_audit_usage_lines.py holds the two together.
USAGE_EVENTS = frozenset({
    "arbiter.foreground", "arbiter.spoke", "arbiter.dropped",
    "deep.asked", "deep.done",
    "jobs.tick", "jobs.collected",
    "next_time.brought_up",
    "skills.suggest.offered",
    "voice.live_errand",
    "big_model.sleep", "second_card.sleep", "voices.f5.sleep", "voices.f5.start",
    "model_lanes.duplicate_unloaded", "power.warm_up",
})


#: The router's reasons (its "gate") that only say "an easy question, no cloud
#: to ask, a checked answer, or the lane you picked". Every other reason, a new
#: one included, records why words were kept here or sent, so it is written.
PLAIN_ROUTES = frozenset({"complexity", "unavailable", "checked", "manual"})


def _stayed_here(detail: Optional[dict]) -> bool:
    """Is this "route" line only usage: an ordinary answer from this PC's own
    model? One that went to another lane, was tainted, changed lane or was kept
    here for a reason is a record of where words went, so it is kept. Unsure
    means kept."""
    if not isinstance(detail, dict) or detail.get("tainted") is not False \
            or detail.get("degraded_from") or detail.get("gate") not in PLAIN_ROUTES:
        return False
    lane = str(detail.get("lane") or "")
    if not lane or "cloud" in lane.lower():
        return False
    # The same two places jarvis_hud.py takes the local model's name from.
    models = sys.modules.get("jarvis_models")      # never imported from here
    mine = str((models.current_model() if models is not None else None) or "")
    if not mine:
        raw = (Path(CONFIG_DIR) / "config.toml").read_text(encoding="utf-8-sig")
        mine = str((_toml.loads(raw).get("intelligence") or {}).get("default_model") or "")
    return lane == mine


def _usage_only(event: str, detail: Optional[dict]) -> bool:
    """A technical usage line, by the list above. Any doubt says no."""
    try:
        return event in USAGE_EVENTS or (event == "route" and _stayed_here(detail))
    except Exception:                                         # noqa: BLE001
        return False


def _usage_history_on() -> bool:
    try:
        import jarvis_speed
        # A private or Incognito answer being timed on this thread records nothing.
        meter = getattr(jarvis_speed._current, "meter", None)
        if getattr(meter, "keep", True) is False:
            return False
        return jarvis_speed.recording_on() is True
    except Exception:                                         # noqa: BLE001
        return False


def audit_log(event: str, detail: Optional[dict] = None) -> bool:
    """Append one JSON line to the audit log. Returns whether it was written.

    Called twelve times across the surviving modules, always as
    `fw.audit_log(event, detail)`, and always inside a `try: ... except:
    pass`. So callers already treat it as best-effort - but that is exactly
    why the failure has to be visible HERE. Every caller swallowing the
    exception plus this function raising silently equals an audit trail that
    stops working and tells nobody.

    WHAT IS NOT DONE HERE. This does not redact. `jarvis_gate._redact` is
    applied by the caller before the dict arrives, and `backend/README.md`
    records why that must not move: redaction is per-destination, and a
    redactor shared between a local log and an outbound push is how the same
    bug was shipped three times. A log-level redactor here would be a fourth.
    """
    global _LOG_FAILED
    if not logging_enabled():
        return False
    if _usage_only(str(event), detail) and not _usage_history_on():
        return False

    row = {
        "t": round(time.time(), 3),
        "iso": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + "Z",
        "event": str(event),
        "detail": detail if isinstance(detail, dict) else {"value": detail},
    }
    try:
        # default=str so a Path, a datetime or a set cannot make the line
        # unserialisable. Losing the audit entry to a TypeError over a value's
        # type is a worse outcome than logging its repr.
        # allow_nan=False: the default emits bare NaN/Infinity tokens, which
        # Python reads back but jq and every strict parser reject - one such
        # value makes that audit line unreadable to anything but Python.
        line = json.dumps(row, default=str, ensure_ascii=False, allow_nan=False)
    except Exception:
        line = json.dumps({"t": row["t"], "event": row["event"],
                           "detail": "<unserialisable>"})

    where = log_dir()
    try:
        with _LOG_LOCK:
            where.mkdir(parents=True, exist_ok=True)
            # One file per day. The config keeps 90 days; rotating by name
            # makes retention a matter of deleting files rather than rewriting
            # one growing file, which cannot be done safely while appending.
            # The name comes from log_name() so prune_logs can skip today's
            # file by comparing names instead of guessing at dates.
            name = log_name()
            with open(where / name, "a", encoding="utf-8", newline="\n") as fh:
                fh.write(line + "\n")
            _LOG_FAILED = False
        return True
    except Exception as exc:
        # "log_write_failures_are_visible = true". Once per outage, not once
        # per call: a disk that is full fails on every write, and a hundred
        # identical lines on stderr buries whatever the program was actually
        # doing.
        #
        # THE CHECK-AND-SET IS INSIDE THE LOCK. It used to sit in this except
        # block, entered only after _LOG_LOCK had already been released by the
        # `with` above - so two threads hitting the same outage could both
        # read _LOG_FAILED as False before either set it, and both print.
        # Moving the flag write on the success path inside the lock (above)
        # is the other half: it closes the same window from that side.
        with _LOG_LOCK:
            already = _LOG_FAILED
            _LOG_FAILED = True
        if not already:
            print(f"jarvis_framework: audit log write FAILED ({type(exc).__name__}: "
                  f"{exc}) to {where}. Events are not being recorded.",
                  file=sys.stderr)
        return False


def log_name(when: Optional[float] = None) -> str:
    """The audit log's file name for a moment in time - today, by default.

    One place makes this name, so the writer and the pruner cannot disagree
    about which file is "today's". They did disagree until 2026-10-05: the
    writer built the name here inline while prune_logs could only compare a
    modification time against a cutoff, and a name is the stronger statement.
    """
    return f"jarvis-{time.strftime('%Y-%m-%d', time.gmtime(when))}.jsonl"


def prune_logs(days: Optional[int] = None) -> int:
    """Delete audit log files older than the retention window. Returns how many.

    WHAT THE SETTING MEANS. `[logging].retention_days` in
    jarvis-framework.toml (90 in the shipped file) is how many days of audit
    log to keep. After that many days a whole day's file is deleted - not
    trimmed, not compressed, gone. `days=` overrides it for one call, which is
    how a test drives a 90-day window without owning a 90-day-old file.

    WHAT IS DELETED. Only `jarvis-*.jsonl` files directly inside this module's
    log directory (`[logging].log_directory`, ~/.openjarvis/logs). Nothing
    else, in that folder or anywhere: the glob cannot leave the folder (it
    matches names, and a name cannot contain a separator), so a file the owner
    keeps beside the logs - or a shortcut pointing out of the folder - is not
    reachable from here. This deletes; it never moves and never rewrites.

    THREE THINGS THAT MUST STAY TRUE, because this runs on the owner's machine
    while the backend is writing those same files:

      * TODAY'S FILE IS NEVER TOUCHED, even if its own timestamp is old (a
        quiet day, a restored backup, a clock that moved). The writer and this
        function both build the name with log_name(), so the skip is exact
        rather than a guess about dates.
      * The delete runs under _LOG_LOCK, the same lock audit_log appends
        under. A file can therefore never be unlinked between the moment the
        writer chooses its name and the moment it opens it.
      * Running twice changes nothing the second time: the files are already
        gone, so "delete what is old" is a no-op. That is what makes it safe to
        run on a timer at all.

    A window of 0 or less means "delete nothing" and a value that cannot be
    read as a number does too. Keep-till-deleted is the safe reading of a
    setting nobody can parse - the alternative deletes the owner's audit trail
    over a typo.

    WHO CALLS THIS. Nothing in this module: it is imported by everything and
    runs on its own never. jarvis_events.py's `_poll_log_retention`, one of
    the pump's pollers, calls it once a day - so the 90-day promise now has
    the code behind it that JARVIS-FRAMEWORK.md's "a control that doesn't do
    anything" warning asks for. It said INFERRED and uncalled until
    2026-10-05, and the log grew with no cap until then.
    """
    keep = days if days is not None else section("logging").get("retention_days", 90)
    try:
        keep = int(keep)
    except (TypeError, ValueError):
        return 0
    if keep <= 0:
        return 0

    cutoff = time.time() - keep * 86400
    today_name = log_name()
    removed = 0
    where = log_dir()
    try:
        entries = list(where.glob("jarvis-*.jsonl"))
    except OSError:
        return 0
    with _LOG_LOCK:
        for f in entries:
            if f.name == today_name:
                # Still being written. Checked by name, before the timestamp,
                # and outside the try below so a stat failure cannot turn this
                # into a delete.
                continue
            try:
                if f.stat().st_mtime < cutoff:
                    f.unlink()
                    removed += 1
            except OSError:
                # Gone already, or held open by something that is not the
                # writer. Either way it is not an error worth stopping for:
                # one unreadable file must not abandon the rest of the sweep.
                continue
    return removed


# --------------------------------------------------------------------------
#   Told-you-so
# --------------------------------------------------------------------------

def status() -> dict:
    """What this module actually loaded. INFERRED, and worth having: the
    failure mode of a config layer is looking like it is working while every
    value is a default."""
    path = config_path()
    data = load_framework()
    return {
        "config_file": str(path) if path else None,
        "config_loaded": bool(data),
        "sections": sorted(data.keys()),
        "config_dir": str(CONFIG_DIR),
        "log_dir": str(log_dir()),
        "logging_enabled": logging_enabled(),
        "classified_actions": len(all_tiers()),
        "unknown_action_tier": unknown_action_tier(),
        "toml_parser": getattr(_toml, "__name__", None),
    }


if __name__ == "__main__":
    for k, v in status().items():
        print(f"  {k:<22} {v}")
