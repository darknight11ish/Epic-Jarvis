"""The seal on the sealed test set (2026-12-12). Standard library only.

WHAT IT IS FOR. `tools/tool_eval/sealed/` holds test cases that the parts of
Atlas which PROPOSE fixes must never see and never change (upgrade 1 of the
self-improvement write-up, 2026-12-12). A proposer that can read the test it is
judged on learns to pass that test instead of getting better; one that can
write it can make itself pass. The research behind this is in the write-up:
on small, visible test sets most measured "improvement" is test-set fitting.

HOW. `seal()` installs a Python audit hook (PEP 578) in the process that calls
it. From then on that process cannot open, list, rename, delete, copy or import
anything inside the sealed folder, and cannot start a program whose command
line names it. An audit hook CANNOT BE REMOVED once added - not by the code
that added it, not by anything that runs later in the same process - so a
proposer cannot undo its own seal halfway through a run.

WHO CALLS IT. `prompt_search.py` calls `seal()` before it imports the eval, so
the whole search - its proposing model, its scoring, its report - runs sealed.
`backend/jarvis_self_improve.py` (which `jarvis_homework.py` uses) runs inside
Atlas's own backend process, where a process-wide hook would be the wrong
tool; it carries its own two rules instead (never read a file in a
`tool_eval/sealed` folder, never draft a diff that touches one).
`backend/test_sealed_eval.py` proves all three bite.

HONEST LIMITS. This guards Atlas's own code paths, not the world: the
repository is public, so a person can read the cases on GitHub, and a person
who tunes Atlas by hand while looking at them spends the seal just the same.
It is not a sandbox against hostile code - a native extension or ctypes is
outside what an audit hook sees. The threat it closes is the realistic one: a
proposer loop that, by a later edit or by accident, starts reading or writing
the cases it is scored on.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
#: The sealed folder. Everything inside it is covered, whatever its name.
SEALED_DIR = os.path.join(HERE, "sealed")
#: The one module that may read the sealed cases. A sealed process may not
#: import it: there is no reason for a proposer to.
SEALED_RUNNER = "sealed_eval"

#: Audit events that carry a path, and which of their arguments are paths.
#: (CPython's table: https://docs.python.org/3/library/audit_events.html)
_PATH_EVENTS = {
    "open": (0,), "os.listdir": (0,), "os.scandir": (0,), "os.remove": (0,),
    "os.rename": (0, 1), "os.mkdir": (0,), "os.rmdir": (0,), "os.chmod": (0,),
    "os.chown": (0,), "os.truncate": (0,), "os.utime": (0,), "os.link": (0, 1),
    "os.symlink": (0, 1), "os.chdir": (0,), "os.startfile": (0,),
    "shutil.copyfile": (0, 1), "shutil.copymode": (0, 1), "shutil.copystat": (0, 1),
    "shutil.copytree": (0, 1), "shutil.move": (0, 1), "shutil.rmtree": (0,),
    "shutil.make_archive": (2,), "shutil.unpack_archive": (0, 1),
    "glob.glob": (0,), "glob.glob/2": (0, 2), "os.exec": (0,), "os.posix_spawn": (0,),
    "os.spawn": (1,),
}
#: Events that start another program. Their whole argument list is checked for
#: a mention of the sealed folder, by full path or by its tail.
_PROGRAM_EVENTS = ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn",
                   "os.spawn", "os.startfile")
_TAILS = ("tool_eval/sealed", "tool_eval\\sealed")

_installed = False
_busy = False


def _norm(path):
    return os.path.normcase(os.path.realpath(os.path.abspath(path)))


_SEALED = _norm(SEALED_DIR)


def is_sealed_path(path):
    """True when `path` is the sealed folder or anything inside it, however it
    is spelled (relative, `..`, a symlink, other case on Windows)."""
    if isinstance(path, int) or path is None:      # an open file descriptor
        return False
    try:
        text = os.fsdecode(os.fspath(path))
    except TypeError:
        return False
    if not text:
        return False
    try:
        full = _norm(text)
    except (OSError, ValueError):
        return False
    return full == _SEALED or full.startswith(_SEALED + os.sep)


def _mentions_sealed(value):
    """Does a program's command line name the sealed folder?"""
    if isinstance(value, (list, tuple)):
        return any(_mentions_sealed(v) for v in value)
    if isinstance(value, (str, bytes, os.PathLike)):
        try:
            text = os.fsdecode(os.fspath(value))
        except TypeError:
            return False
        low = os.path.normcase(text)
        if any(os.path.normcase(t) in low for t in _TAILS):
            return True
        return any(is_sealed_path(part) for part in text.split())
    return False


class SealedError(PermissionError):
    """Raised inside a sealed process that reached for the sealed test set."""


def _hook(event, args):
    global _busy
    if _busy:
        return
    _busy = True
    try:
        if event == "import" and args and str(args[0]).split(".")[-1] == SEALED_RUNNER:
            raise SealedError("this process is sealed: it may not import the sealed "
                              "test runner")
        where = _PATH_EVENTS.get(event)
        if where:
            for i in where:
                if i < len(args) and is_sealed_path(args[i]):
                    raise SealedError(f"this process is sealed: {event} on the sealed "
                                      "test set is refused")
        if event in _PROGRAM_EVENTS and _mentions_sealed(list(args)):
            raise SealedError("this process is sealed: a program that names the sealed "
                              "test set may not be started from it")
    finally:
        _busy = False


def seal():
    """Seal THIS process for the rest of its life. Safe to call twice."""
    global _installed
    if not _installed:
        sys.addaudithook(_hook)
        _installed = True
    return True


def is_sealed():
    """True once `seal()` has run in this process."""
    return _installed
