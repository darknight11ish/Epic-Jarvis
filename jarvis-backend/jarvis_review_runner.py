"""jarvis_review_runner.py - Atlas reviews itself, one step at a time (2026-12-21).

THE OWNER'S ASK. Atlas should look over itself and PROPOSE improvements. It
never applies one: there is no "apply" anywhere in this module, only a list
the owner reads and marks "want it" or "not for me".

A STEP is a small job (`register_step`) that returns findings. The runner
runs them ONE at a time, on one thread, and asks between steps whether it
may carry on (`gate`). A run that is stopped keeps the steps it had not
reached, so the next automatic run carries on from there. "Run now" always
starts from the first step.

STANDBY. A step that needs the model is skipped, with the reason, while Atlas
is on standby: standby unloaded the model to free the graphics card, and a
review must never load it again behind the owner's back.

WHAT IS KEPT: self-review.json in the Atlas settings folder - the findings
(title, detail, suggestion, when first seen, the owner's mark) and the last
run's counts. A finding keeps the same id each run, so one marked "not for
me" stays gone. The audit log gets step ids and counts only.

ROUTES (install(), from plugins/ready/self-review):
    GET  /api/self_review
    POST /api/self_review {"do": "run"} | {"do": "stop"}
                        | {"do": "mark", "id": "...", "mark": "want"|"no"|"new"}
                        | {"do": "mode", "mode": "quiet_idle"|"any_idle", "on": bool}
                        | {"do": "mode", "mode": "asked"}   (turns both automatic ones off)
Both apps and chat use these. No card: a run reads, writes its own file, and
changes nothing else.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import os
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urlsplit

ROUTE = "/api/self_review"

#: Modules that register steps on import. A missing one is skipped.
STEP_MODULES = ("jarvis_review_steps",)

#: The owner's three marks. "new" is the unmarked state.
MARKS = ("new", "want", "no")
MAX_FINDINGS = 200
#: A step's findings in one run; the rest wait for the next.
MAX_PER_STEP = 30


@dataclass
class Step:
    id: str
    title: str
    run: Callable          # run(ctx) -> list of {"key","title","detail","suggestion"}
    needs_model: bool = False
    order: int = 100


STEPS: dict = {}


def register_step(sid: str, title: str, run: Callable, *, needs_model: bool = False,
                  order: int = 100) -> None:
    STEPS[sid] = Step(sid, title, run, needs_model, order)


def steps() -> list:
    for name in STEP_MODULES:
        try:
            importlib.import_module(name)
        except Exception:                               # noqa: BLE001 - not on this PC
            pass
    return sorted(STEPS.values(), key=lambda s: (s.order, s.id))


@dataclass
class Context:
    """What a step is given. `stop()` says why to stop now ("" = carry on);
    a long step asks it between its own parts."""
    stop: Callable[[], str]
    seen: dict          # what this step kept last time
    keep: dict          # fill this to have the runner remember it for next time
    trigger: str = "auto"       # "asked" when the owner pressed Run now


# --------------------------------------------------------------------------
#   The file
# --------------------------------------------------------------------------

def _config_dir() -> Path:
    fw = sys.modules.get("jarvis_framework")
    if fw is None:
        try:
            import jarvis_framework as fw           # type: ignore
        except Exception:
            fw = None
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR")
    return Path(os.path.expanduser(env)) if env else Path.home() / ".openjarvis"


def path() -> Path:
    return _config_dir() / "self-review.json"


_FILE_LOCK = threading.RLock()


def load() -> dict:
    try:
        doc = json.loads(path().read_text(encoding="utf-8"))
        if not isinstance(doc, dict):
            raise ValueError
    except FileNotFoundError:
        doc = {}
    except Exception:                                   # noqa: BLE001 - damaged: start again
        doc = {}
    for key, empty in (("findings", {}), ("last", {}), ("queue", []), ("memo", {})):
        if not isinstance(doc.get(key), type(empty)):
            doc[key] = empty
    return doc


def save(doc: dict) -> None:
    with _FILE_LOCK:
        p = path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(doc, indent=1), encoding="utf-8")
        os.replace(tmp, p)


def finding_id(step_id: str, key: str) -> str:
    return hashlib.sha256(f"{step_id}\n{key}".encode("utf-8")).hexdigest()[:12]


def _merge(doc: dict, step: Step, got: list, now: float) -> int:
    """Put one step's findings in the list. Returns how many are new. One
    this step no longer finds is dropped, unless the owner said "want it" or
    the step says it "stays" (something new is only new once)."""
    found = doc["findings"]
    live, new = set(), 0
    for row in got[:MAX_PER_STEP]:
        fid = finding_id(step.id, str(row.get("key") or row.get("title")))
        live.add(fid)
        old = found.get(fid)
        if old is None:
            new += 1
            old = {"mark": "new", "first": now}
        old.update(step=step.id, title=str(row.get("title") or ""),
                   detail=str(row.get("detail") or ""),
                   suggestion=str(row.get("suggestion") or ""),
                   stays=bool(row.get("stays")))
        found[fid] = old
    if len(got) <= MAX_PER_STEP:
        for fid in [f for f, r in found.items()
                    if r.get("step") == step.id and f not in live and r.get("mark") == "new"
                    and not r.get("stays")]:
            del found[fid]
    if len(found) > MAX_FINDINGS:
        rank = {"no": 0, "new": 1, "want": 2}
        for fid in sorted(found, key=lambda f: (rank.get(found[f].get("mark"), 1),
                                                found[f].get("first", 0)))[:len(found)
                                                                           - MAX_FINDINGS]:
            del found[fid]
    return new


# --------------------------------------------------------------------------
#   Running
# --------------------------------------------------------------------------

def on_standby() -> bool:
    try:
        import jarvis_power
        return jarvis_power.current() == "standby"
    except Exception:                                   # noqa: BLE001 - no power module
        return False


def _audit(event: str, detail: dict) -> None:
    try:
        import jarvis_framework as fw
        fw.audit_log("self_review." + event, detail)
    except Exception:                                   # noqa: BLE001
        pass


_RUN_LOCK = threading.Lock()
_STOP = threading.Event()


def running() -> bool:
    return _RUN_LOCK.locked()


def run(trigger: str = "asked", *, gate: Optional[Callable[[], str]] = None,
        now: Optional[float] = None, standby: Callable[[], bool] = on_standby) -> dict:
    """One run, on this thread. `gate()` answers why to stop now, "" to go on.
    "asked" runs every step; anything else carries on from the kept queue."""
    out = {"ran": [], "skipped": {}, "new": 0, "stopped": "", "trigger": trigger}
    if not _RUN_LOCK.acquire(blocking=False):
        out["stopped"] = "already running"
        return out
    try:
        _STOP.clear()

        def why() -> str:
            if _STOP.is_set():
                return "you stopped it"
            return (gate() or "") if gate is not None else ""

        all_steps = {s.id: s for s in steps()}
        order = list(all_steps)
        doc = load()
        queue = [s for s in doc["queue"] if s in all_steps] if trigger != "asked" else []
        queue = queue or order
        while queue:
            stop = why()
            if stop:
                out["stopped"] = stop
                break
            step = all_steps[queue[0]]
            if step.needs_model and standby():
                out["skipped"][step.id] = "on standby, so the model is not loaded"
                queue.pop(0)
                continue
            ctx = Context(why, dict(doc["memo"].get(step.id) or {}), {}, trigger)
            try:
                got = list(step.run(ctx) or [])
            except Exception as exc:                    # noqa: BLE001 - one step, not all
                out["skipped"][step.id] = f"it failed ({type(exc).__name__})"
                queue.pop(0)
                continue
            stop = why()
            if stop:
                out["stopped"] = stop                   # a cut-short step runs again
                break
            with _FILE_LOCK:
                doc = load()                            # the owner may have marked one
                out["new"] += _merge(doc, step, got, time.time() if now is None else now)
                if ctx.keep:
                    doc["memo"][step.id] = ctx.keep
                save(doc)
            out["ran"].append(step.id)
            queue.pop(0)
        with _FILE_LOCK:
            doc = load()
            doc["queue"] = queue
            doc["last"] = dict(out, at=time.time() if now is None else now)
            save(doc)
        _audit("run", {"trigger": trigger, "ran": out["ran"], "new": out["new"],
                       "stopped": bool(out["stopped"])})
    finally:
        _RUN_LOCK.release()
    return out


def run_in_background(trigger: str = "asked", *, gate=None, spawn=None) -> bool:
    """False when one is already going."""
    if running():
        return False
    def go():
        run(trigger, gate=gate)
    if spawn is None:
        threading.Thread(target=go, name="jarvis-self-review", daemon=True).start()
    else:
        spawn(go)
    return True


def stop() -> bool:
    if not running():
        return False
    _STOP.set()
    return True


def mark(fid: str, value: str) -> bool:
    if value not in MARKS:
        raise ValueError("mark must be one of: " + ", ".join(MARKS))
    with _FILE_LOCK:
        doc = load()
        row = doc["findings"].get(fid)
        if row is None:
            return False
        row["mark"] = value
        save(doc)
    return True


def open_findings(doc: Optional[dict] = None) -> list:
    """The findings not turned down: unmarked first, newest first."""
    doc = load() if doc is None else doc
    rows = [dict(r, id=f) for f, r in doc["findings"].items() if r.get("mark") != "no"]
    return sorted(rows, key=lambda r: (r.get("mark") != "new", -r.get("first", 0),
                                       r.get("step", ""), r.get("title", "")))


def _modes_view() -> dict:
    try:
        import jarvis_review_modes as M
        return M.view()
    except Exception:                                   # noqa: BLE001 - older PC
        return {}


def last_line(last: dict) -> str:
    """One sentence about the last run, the same on both apps."""
    if not last:
        return "No self-review has run yet."
    ran, new = len(last.get("ran") or []), int(last.get("new") or 0)
    said = f"Last run: {ran} step{'s' if ran != 1 else ''}, {new} new suggestion" \
           f"{'s' if new != 1 else ''}."
    if last.get("stopped"):
        said += f" It stopped because {last['stopped']}."
    skipped = last.get("skipped") or {}
    if skipped:
        said += " Skipped: " + "; ".join(f"{k} ({v})" for k, v in skipped.items()) + "."
    return said


def _test_view() -> dict:
    try:
        import jarvis_test_with_me as T
        return T.view()
    except Exception:                                   # noqa: BLE001 - not on this PC
        return {"current": None, "tested": 0, "left": 0, "results": []}


def view() -> dict:
    doc = load()
    return {"ok": True, "running": running(), "last": doc["last"], "line": last_line(doc["last"]),
            "auto": _modes_view(), "test": _test_view(),
            "steps": [{"id": s.id, "title": s.title} for s in steps()],
            "findings": open_findings(doc)}


# --------------------------------------------------------------------------
#   Chat (jarvis_quick)
# --------------------------------------------------------------------------

#: How many findings one chat answer lists.
CHAT_LIST = 8


def chat(act: str, number: Optional[int] = None) -> str:
    if act == "run":
        if not run_in_background("asked"):
            return "A self-review is already running."
        return ("Started a self-review on this PC. It only suggests things and changes "
                "nothing. Ask \"what did the self-review find\" in a moment.")
    if act == "stop":
        return "Stopping the self-review." if stop() else "No self-review is running."
    rows = open_findings()
    if act in ("want", "no"):
        if not number or not 1 <= number <= len(rows):
            return ("I don't have a suggestion with that number. Say \"what did the "
                    "self-review find\" to see them.")
        row = rows[number - 1]
        mark(row["id"], act)
        if act == "no":
            return f"Okay, I will not suggest \"{row['title']}\" again."
        return (f"Noted that you want: {row['title']}. Nothing changes by itself; it is "
                "kept on the list for when it is built.")
    doc = load()
    if not rows:
        if running():
            return "The self-review is still running."
        if not doc["last"]:
            return "No self-review has run yet. Say \"run a self-review\"."
        return "The self-review has no open suggestions."
    lines = [f"{len(rows)} suggestion{'s' if len(rows) != 1 else ''} from the self-review:"]
    for i, row in enumerate(rows[:CHAT_LIST], 1):
        mark_word = " (you want this)" if row.get("mark") == "want" else ""
        lines.append(f"{i}. {row['title']}{mark_word}\n   {row['suggestion']}")
    if len(rows) > CHAT_LIST:
        lines.append(f"...and {len(rows) - CHAT_LIST} more, as you mark these.")
    lines.append("Say \"I want suggestion 2\" or \"dismiss suggestion 2\". "
                 "I never change anything myself.")
    return "\n".join(lines)


# --------------------------------------------------------------------------
#   The routes
# --------------------------------------------------------------------------

def handle_post(body) -> tuple:
    do = body.get("do") if isinstance(body, dict) else None
    if do == "run":
        started = run_in_background("asked")
        return (202 if started else 200), dict(view(), started=started, running=True)
    if do == "stop":
        stop()
        return 200, view()
    if do == "mark":
        try:
            done = mark(str(body.get("id") or ""), str(body.get("mark") or ""))
        except ValueError as exc:
            return 400, {"ok": False, "error": str(exc)}
        if not done:
            return 404, {"ok": False, "error": "That suggestion is no longer on the list."}
        return 200, view()
    if do == "test":
        import jarvis_test_with_me as T
        return T.handle_post(body)
    if do == "mode":
        try:
            import jarvis_review_modes as M
            if body.get("mode") == "asked":
                M.set_only_when_asked()
            else:
                M.set_mode(str(body.get("mode") or ""), body.get("on") is True)
        except ValueError as exc:
            return 400, {"ok": False, "error": str(exc)}
        return 200, view()
    return 400, {"ok": False, "error": 'need {"do": "run"|"stop"|"mark"|"mode"|"test"}'}


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap do_GET/do_POST for /api/self_review, after the server's own origin
    and token checks (the jarvis_smart_memory shape, so no patch)."""
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(get0, "_jarvis_self_review", False):
        return "self-review     Atlas's self-review (already on)"

    def _mine(self) -> bool:
        return urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/") == ROUTE

    def _allowed(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:                               # noqa: BLE001
            self._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False
        return True

    def do_GET(self):
        if not _mine(self):
            return get0(self)
        if not _allowed(self):
            return None
        try:
            return self._send(200, view())
        except Exception as exc:                        # noqa: BLE001
            return self._send(503, {"ok": False, "error": type(exc).__name__})

    def do_POST(self):
        if not _mine(self):
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception:                               # noqa: BLE001
            body = None
        try:
            code, out = handle_post(body)
        except Exception as exc:                        # noqa: BLE001
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_self_review = True
    do_POST._jarvis_self_review = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    return "self-review     Atlas's self-review (GET/POST /api/self_review)"
