"""jarvis_learn_mistakes.py - learning from mistakes without the paperwork
(2026-12-14).

THE OWNER'S ASK (2026-12-14): "Is there anyway to make atlas more adaptive to my
needs and preferences overall?" He chose to build all five options; this is
option 3: "the playbook exists but is hard to use. This turns it on and makes
three steps easier. In Live, 'no, I meant...' counts as a correction too, not
only a typed answer. The PC runs the check-test by itself overnight while you
sleep, so you don't have to start it. And the morning brief says '2 new
lessons to keep' instead of you asking for them. Each lesson still waits for
your Keep."

WHAT WAS ALREADY THERE (and is not repeated here)
  * jarvis_corrections.py - the private notebook: question, missed answer,
    wanted answer. Its source "retry" had no caller.
  * jarvis_playbook.py - overnight it turns notebook rows into PROPOSED notes;
    a note reaches a prompt only after the owner's Keep AND a passed
    regression run with exactly the kept set (the three locks).
  * tools/tool_eval/ollama_tool_eval.py --playbook and playbook_gate.py - the
    run and the verdict, which the owner had to start by hand.

WHAT THIS ADDS
  1. "No, I meant ..." counts. When the owner's own newest words (typed or
     spoken, in chat or Live - Live asks over the same /api/chat route with
     the session's earlier turns) say "no, I meant X" right after an answer,
     the notebook keeps one "retry" row: his earlier question, the answer that
     missed, and X in his own words. Nothing is said in the reply and the turn
     is answered as before. Never in a private or temporary chat, never when
     the notebook's own switch is off, and never from pasted, shared or
     clipboard text. Forgetting works as for every notebook row.
  2. The overnight check runs by itself. Inside the overnight tidy that
     already runs (jarvis_tidy.run_night - never a second nightly job), when
     the playbook is on, notes are kept, and that exact kept set has never
     been checked, the PC runs the same two steps the owner used to run:
     the tool test with --playbook on this PC's own model, then
     playbook_gate.py. In the background, at a lower priority, at most once
     a night, only when the graphics card is not busy (a game, say), and it
     stops at once if the owner starts using Atlas or after MAX_MINUTES. A
     set that failed is not tried again until the kept notes change. The
     check itself is unchanged: this module never reads the test's cases and
     never records a verdict of its own - the gate does, as before.
  3. The morning brief says what is waiting: how many new lessons wait for a
     Keep, and what last night's check found.
  4. The switches, by chat: "turn on/off the playbook" (the owner's choice
     wins over the framework file's line; switching on only lets the night
     PROPOSE notes), and "turn off the overnight playbook check".

WHAT IT NEVER DOES
  * It never keeps a note, never makes a note live, never sends anything off
    this PC, never calls a cloud model, and never changes a permission.
  * Only kinds of things are logged: counts, times and pass or fail.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Optional

#: The longest one overnight check may run before it is stopped.
MAX_MINUTES = 45
#: How often the running check looks whether the owner came back.
POLL_SECONDS = 5.0
#: A graphics card at or above this load is busy with something else.
GPU_BUSY_PERCENT = 40
#: At most one check in this many hours.
MIN_GAP_HOURS = 20
#: A check result older than this is not news in the morning brief.
BRIEF_HOURS = 36
#: The suites the committed baseline holds (docs/tool-eval-baseline.json).
SUITES = ("pick", "ask", "multi", "injection", "behaviour")
#: The owner's "I meant" words are kept only up to this length.
MAX_MEANT = 300

_LOCK = threading.RLock()
_RUNNING = {"thread": None}

#: What the last check did - counts and words only. For status and tests.
LAST: dict = {}


# --------------------------------------------------------------------------
#   State: the auto-check switch and the last result (no words of his)
# --------------------------------------------------------------------------

def _config_dir() -> Path:
    try:
        import jarvis_corrections
        return jarvis_corrections.db_path().parent
    except Exception:                               # noqa: BLE001
        env = os.environ.get("OPENJARVIS_CONFIG_DIR")
        return Path(os.path.expanduser(env)) if env else Path.home() / ".openjarvis"


def state_path() -> Path:
    env = os.environ.get("JARVIS_LEARN_MISTAKES_STATE")
    return Path(env) if env else _config_dir() / "learn_mistakes.json"


def _load() -> dict:
    try:
        raw = json.loads(state_path().read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            last = raw.get("last") if isinstance(raw.get("last"), dict) else None
            return {"auto": raw.get("auto") is not False,
                    "tried_fp": str(raw.get("tried_fp") or ""),
                    "last": last}
    except Exception:                               # noqa: BLE001
        pass
    return {"auto": True, "tried_fp": "", "last": None}


def _save(st: dict) -> None:
    p = state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(st), encoding="utf-8")
    tmp.replace(p)


def auto_on() -> bool:
    return _load()["auto"]


def set_auto(on: bool) -> None:
    with _LOCK:
        st = _load()
        st["auto"] = bool(on)
        _save(st)


def last_check() -> Optional[dict]:
    return _load()["last"]


# --------------------------------------------------------------------------
#   1. "No, I meant ..."
# --------------------------------------------------------------------------

_MEANT = re.compile(
    r"^(?:(?:no+|nope|nah|wait|sorry|hmm|um|uh|not\s+(?:that|quite)|wrong|that'?s\s+(?:wrong|not\s+(?:it|right|what\s+i\s+(?:meant|asked|said))))"
    r"[\s,.!;:-]+)+"
    r"(?:atlas[\s,]+)?"
    r"(?:i\s+meant|i\s+mean|i\s+said|i\s+asked(?:\s+(?:about|for))?|what\s+i\s+meant\s+(?:was|is)"
    r"|i\s+was\s+(?:asking|talking)\s+about)"
    r"[\s,:]+(?P<x>.+)$")


def meant_words(text) -> Optional[str]:
    """What the owner says he meant, from a whole "no, I meant X" message, or
    None. The message has to START with the no ("no", "nope", "not that",
    "that's not what I meant" ...), so "I meant to ask you yesterday" or
    "what I meant was fine" on its own counts as nothing."""
    s = " ".join(str(text or "").strip().lower().split())
    s = s.replace("’", "'")
    m = _MEANT.match(s)
    if not m:
        return None
    x = m.group("x").strip(" .!?,;:\"'")
    if not x or len(x.split()) > 60 or len(x) > MAX_MEANT:
        return None
    # Keep the owner's own casing: cut the same span from the original words.
    orig = " ".join(str(text).strip().split()).replace("’", "'")
    at = orig.lower().rfind(x)
    return orig[at:at + len(x)] if at >= 0 else x


_NOT_OWN = ("shared", "clipboard", "pasted", "file", "web", "tool", "email")


def _plain(m) -> Optional[str]:
    if not isinstance(m, dict):
        return None
    c = m.get("content")
    if isinstance(c, str):
        return c.strip() or None
    return None


def earlier_pair(body) -> tuple:
    """(his earlier question, the answer that came back) for the turn before
    the newest message, or (None, None). Both must be plain text; the
    question must not be pasted, shared or clipboard text."""
    msgs = body.get("messages") if isinstance(body, dict) else None
    if not isinstance(msgs, list) or len(msgs) < 3:
        return None, None
    msgs = [m for m in msgs if isinstance(m, dict)]
    if len(msgs) < 3 or msgs[-2].get("role") != "assistant" or msgs[-3].get("role") != "user":
        return None, None
    if str(msgs[-3].get("provenance") or "").lower() in _NOT_OWN:
        return None, None
    return _plain(msgs[-3]), _plain(msgs[-2])


def note_turn(body, own_words, *, private: bool = False, temporary: bool = False,
              record: Optional[Callable] = None) -> dict:
    """Keep one "retry" row when `own_words` (the owner's own newest words,
    as jarvis_quick.newest_own_words read them) say "no, I meant X" right
    after an answer. Returns {"saved", "why"}. Never raises."""
    out = {"saved": False, "why": ""}
    try:
        if private or temporary:
            out["why"] = "private"
            return out
        x = meant_words(own_words)
        if not x:
            out["why"] = "not a correction"
            return out
        q, a = earlier_pair(body)
        if not q or not a:
            out["why"] = "no earlier answer"
            return out
        if record is None:
            import jarvis_corrections
            record = jarvis_corrections.record
        got = record(q, a, x, source="retry", private=False)
        out["saved"] = bool(got.get("saved"))
        out["why"] = str(got.get("reason") or "")
    except Exception as exc:                        # noqa: BLE001 - never breaks a turn
        out["why"] = type(exc).__name__
    return out


# --------------------------------------------------------------------------
#   2. The overnight check, run by the PC itself
# --------------------------------------------------------------------------

def _playbook():
    import jarvis_playbook
    return jarvis_playbook


def find_tool_eval() -> Optional[str]:
    """The repository's tools/tool_eval folder, found the way the model
    comparison already finds it, or None. Never guessed."""
    try:
        import jarvis_model_compare
        got = jarvis_model_compare.find_tool_eval()
        if got:
            return got
    except Exception:                               # noqa: BLE001
        pass
    cands = [os.environ.get("JARVIS_REPO") and
             os.path.join(os.environ["JARVIS_REPO"], "tools", "tool_eval"),
             str(Path(__file__).resolve().parent.parent / "tools" / "tool_eval")]
    for c in cands:
        if c and os.path.isfile(os.path.join(c, "ollama_tool_eval.py")) \
                and os.path.isfile(os.path.join(c, "playbook_gate.py")):
            return c
    return None


def gpu_busy() -> bool:
    """True when a graphics card is already working hard (a game, a render).
    No reading (no card, no driver tool) is not busy."""
    try:
        import jarvis_hardware
        rows = jarvis_hardware._read_health()
    except Exception:                               # noqa: BLE001
        return False
    for r in rows or []:
        try:
            if float(r.get("load_percent") or 0) >= GPU_BUSY_PERCENT:
                return True
        except (TypeError, ValueError):
            continue
    return False


def _flags() -> dict:
    """Windows: no console window, below-normal priority."""
    if os.name != "nt":
        return {}
    return {"creationflags": 0x08000000 | 0x00004000}


def _child_env() -> dict:
    """What the overnight check's child may inherit: jarvis_child_env's
    allowlist (OLLAMA_HOST and friends, PATH), never HUD_TOKEN or a key."""
    try:
        import jarvis_child_env as CE  # type: ignore
        env = CE.inherited(names=("OLLAMA_HOST", "OLLAMA_MODELS"))
    except Exception:                       # noqa: BLE001 - absent: almost nothing
        env = {}
    env.setdefault("PATH", os.environ.get("PATH", ""))
    return env


def _spawn(args, cwd):
    return subprocess.Popen(args, cwd=cwd, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            env=_child_env(), **_flags())


def _wait(proc, *, stop: Optional[Callable], limit: float, clock=time.monotonic,
          sleep=time.sleep) -> str:
    """"done", "stopped" (the owner came back) or "too long"."""
    start = clock()
    while proc.poll() is None:
        if stop is not None:
            try:
                if stop():
                    proc.kill()
                    return "stopped"
            except Exception:                       # noqa: BLE001
                pass
        if clock() - start > limit:
            proc.kill()
            return "too long"
        sleep(POLL_SECONDS)
    return "done"


def why_not(now: float, *, framework=None, busy: Optional[Callable] = None) -> str:
    """"" when tonight's check should run, else the reason in a few words."""
    st = _load()
    if not st["auto"]:
        return "the overnight check is off"
    PB = _playbook()
    if PB.mode(framework) != "on":
        return "the playbook is off"
    s = PB.status()
    if not s.get("kept"):
        return "no lessons are kept"
    if s.get("live"):
        return "the kept lessons already passed"
    fp = PB.fingerprint()
    if fp and fp == st["tried_fp"]:
        return "this set was already checked"
    last = st["last"] or {}
    if now - float(last.get("at") or 0) < MIN_GAP_HOURS * 3600:
        return "checked recently"
    if _RUNNING["thread"] is not None and _RUNNING["thread"].is_alive():
        return "already running"
    if find_tool_eval() is None:
        return "the test files were not found"
    if (busy or gpu_busy)():
        return "the graphics card was busy"
    return ""


def _finish(now: float, result: str, fp: str, kept: int) -> dict:
    with _LOCK:
        st = _load()
        st["last"] = {"at": now, "result": result, "kept": int(kept)}
        if result in ("passed", "failed"):
            st["tried_fp"] = fp
        _save(st)
    LAST.clear()
    LAST.update(st["last"])
    try:
        import jarvis_framework
        jarvis_framework.audit_log("playbook.autocheck", {"result": result, "kept": int(kept)})
    except Exception:                               # noqa: BLE001
        pass
    return dict(st["last"])


def run_check(now: Optional[float] = None, *, stop: Optional[Callable] = None,
              spawn: Callable = _spawn, folder: Optional[str] = None,
              out_path: Optional[Path] = None, limit: float = MAX_MINUTES * 60.0,
              sleep=time.sleep) -> dict:
    """The two steps the owner used to run by hand: the tool test with the
    kept notes, then the gate that records its verdict. Returns the result
    {"at", "result", "kept"}; result is "passed", "failed", "stopped",
    "too long" or "error". Never raises."""
    now = time.time() if now is None else float(now)
    PB = _playbook()
    fp, kept = PB.fingerprint(), int(PB.status().get("kept") or 0)
    try:
        folder = folder or find_tool_eval()
        if not folder:
            return _finish(now, "error", fp, kept)
        out_path = out_path or (_config_dir() / "playbook_run.json")
        try:
            out_path.unlink()
        except FileNotFoundError:
            pass
        run = spawn([sys.executable, os.path.join(folder, "ollama_tool_eval.py"), "--playbook",
                     "--out", str(out_path), "--suites", *SUITES], folder)
        how = _wait(run, stop=stop, limit=limit, sleep=sleep)
        if how != "done":
            return _finish(now, how, fp, kept)
        if run.returncode != 0 or not out_path.exists():
            return _finish(now, "error", fp, kept)
        gate = spawn([sys.executable, os.path.join(folder, "playbook_gate.py"), str(out_path)],
                     folder)
        how = _wait(gate, stop=None, limit=120.0, sleep=sleep)
        if how != "done":
            return _finish(now, "error", fp, kept)
        # The gate records the verdict; read it back rather than trusting a
        # return code alone.
        result = "passed" if PB.status().get("live") else "failed"
        return _finish(now, result, fp, kept)
    except Exception:                               # noqa: BLE001
        return _finish(now, "error", fp, kept)


def night_check(now: Optional[float] = None, *, stop: Optional[Callable] = None,
                framework=None, busy: Optional[Callable] = None,
                background: bool = True, **kw) -> dict:
    """The tidy's call. Starts tonight's check when `why_not` finds no reason
    against it; in the background unless `background=False` (tests). Returns
    {"started", "why"}. Never raises."""
    now = time.time() if now is None else float(now)
    try:
        why = why_not(now, framework=framework, busy=busy)
    except Exception as exc:                        # noqa: BLE001
        why = type(exc).__name__
    if why:
        return {"started": False, "why": why}
    if not background:
        got = run_check(now, stop=stop, **kw)
        return {"started": True, "why": "", "result": got.get("result")}
    t = threading.Thread(target=run_check, args=(now,), kwargs=dict(stop=stop, **kw),
                         name="playbook-autocheck", daemon=True)
    _RUNNING["thread"] = t
    t.start()
    return {"started": True, "why": ""}


# --------------------------------------------------------------------------
#   3. The morning brief
# --------------------------------------------------------------------------

_RESULT_WORDS = {
    "passed": "Last night's check passed, so your {n} kept lesson{s} {are} now in use.",
    "failed": ("Last night's check found a score drop with your {n} kept lesson{s}, so "
               "{they} stay off. Forget one and it will be checked again."),
    "stopped": "Last night's check stopped because you started using Atlas. It tries again tonight.",
    "too long": "Last night's check took too long and was stopped. It tries again tonight.",
    "error": "Last night's check could not run. It tries again tonight.",
}


def check_words(last: Optional[dict], now: float) -> str:
    if not last or now - float(last.get("at") or 0) > BRIEF_HOURS * 3600:
        return ""
    n = int(last.get("kept") or 0)
    words = _RESULT_WORDS.get(str(last.get("result")), "")
    return words.format(n=n, s="" if n == 1 else "s", are="is" if n == 1 else "are",
                        they="it" if n == 1 else "they")


def briefing_section(now: Optional[float] = None) -> Optional[dict]:
    """{"key", "title", "summary", "items"} or None when there is nothing to
    say. Never raises."""
    now = time.time() if now is None else float(now)
    try:
        s = _playbook().status()
    except Exception:                               # noqa: BLE001
        return None
    items = []
    proposed = int(s.get("proposed") or 0)
    if proposed:
        items.append(f"{proposed} new lesson{'s' if proposed != 1 else ''} from your "
                     "corrections to keep or discard. Say \"show my playbook\".")
    line = check_words(last_check(), now)
    if line:
        items.append(line)
    if not items:
        return None
    return {"key": "lessons", "title": "Lessons from your corrections",
            "summary": items[0], "items": items}


# --------------------------------------------------------------------------
#   4. The switches, by chat
# --------------------------------------------------------------------------

_THING = (r"(?:(?:my|the)\s+)?(?:playbook|learning\s+from\s+(?:my\s+)?(?:mistakes|corrections)"
          r"|lessons\s+from\s+(?:my\s+)?corrections)")
_CHECK = r"(?:(?:the|my)\s+)?(?:overnight|nightly|automatic)\s+(?:playbook\s+|lessons?\s+)?(?:check|test)"
_ON = re.compile(r"^(?:please\s+)?(?:turn|switch)\s+on\s+" + _THING + r"$"
                 r"|^(?:please\s+)?(?:turn|switch)\s+" + _THING + r"\s+on$"
                 r"|^(?:please\s+)?(?:start|enable)\s+" + _THING + r"$")
_OFF = re.compile(r"^(?:please\s+)?(?:turn|switch)\s+off\s+" + _THING + r"$"
                  r"|^(?:please\s+)?(?:turn|switch)\s+" + _THING + r"\s+off$"
                  r"|^(?:please\s+)?(?:stop|disable)\s+" + _THING + r"$")
_CHECK_ON = re.compile(r"^(?:please\s+)?(?:turn|switch)\s+on\s+" + _CHECK + r"$"
                       r"|^(?:please\s+)?(?:turn|switch)\s+" + _CHECK + r"\s+on$")
_CHECK_OFF = re.compile(r"^(?:please\s+)?(?:turn|switch)\s+off\s+" + _CHECK + r"$"
                        r"|^(?:please\s+)?(?:turn|switch)\s+" + _CHECK + r"\s+off$"
                        r"|^(?:please\s+)?(?:stop|disable)\s+" + _CHECK + r"$")
_STATUS = re.compile(r"^(?:how\s+is|how'?s)\s+(?:the\s+)?(?:learning\s+from\s+(?:my\s+)?mistakes"
                     r"|" + _CHECK + r")(?:\s+going)?$"
                     r"|^(?:did|how\s+did)\s+(?:the\s+)?(?:" + _CHECK
                     + r"|last\s+night'?s\s+(?:playbook\s+|lessons?\s+)?(?:check|test))"
                     r"(?:\s+(?:go|pass|run))?$")


def parse(text) -> Optional[str]:
    """"on", "off", "check_on", "check_off", "status" or None."""
    s = " ".join(str(text or "").lower().replace("’", "'").split()).strip(" .!?")
    for name, rx in (("check_on", _CHECK_ON), ("check_off", _CHECK_OFF),
                     ("on", _ON), ("off", _OFF), ("status", _STATUS)):
        if rx.match(s):
            return name
    return None


def status_words(now: Optional[float] = None) -> str:
    now = time.time() if now is None else float(now)
    PB = _playbook()
    s = PB.status()
    head = ("Learning from your corrections is on." if s.get("on")
            else "Learning from your corrections is off. Say \"turn on the playbook\" to start.")
    parts = [head]
    parts.append(f"{int(s.get('proposed') or 0)} lesson(s) wait for your Keep and "
                 f"{int(s.get('kept') or 0)} are kept"
                 + (", in use." if s.get("live") else
                    (", waiting for the overnight check." if s.get("kept") else ".")))
    parts.append("The overnight check is " + ("on." if auto_on() else "off."))
    if s.get("on") and s.get("kept") and not s.get("live") and auto_on():
        try:
            why = why_not(now, busy=lambda: False)
        except Exception:                           # noqa: BLE001
            why = ""
        if why in ("the test files were not found", "this set was already checked"):
            parts.append(f"It won't run tonight: {why}.")
    line = check_words(last_check(), now)
    if line:
        parts.append(line)
    return " ".join(parts)


def handle(act: str, now: Optional[float] = None) -> str:
    """The reply for one parsed act. Changes only the two switches."""
    PB = _playbook()
    if act == "on":
        if not PB.set_chat_choice(True):
            return "I couldn't save that, so learning from your corrections is unchanged."
        return ("Learning from your corrections is on. Overnight, a correction you typed or a "
                "\"no, I meant ...\" becomes a lesson that waits for your Keep. Nothing is used "
                "until you keep it and the overnight check passes.")
    if act == "off":
        if not PB.set_chat_choice(False):
            return "I couldn't save that, so learning from your corrections is unchanged."
        return ("Learning from your corrections is off. No new lessons are made, and kept "
                "ones stay as they are. Say \"forget my playbook\" to erase them.")
    if act == "check_on":
        set_auto(True)
        return ("The overnight check is on. When you keep a lesson, the PC tests it overnight "
                "on its own model while you're not using Atlas.")
    if act == "check_off":
        set_auto(False)
        return ("The overnight check is off. Kept lessons stay unused until you run the "
                "check yourself.")
    return status_words(now)
