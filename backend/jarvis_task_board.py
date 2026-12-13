"""jarvis_task_board.py - one Tasks board (the owner's 2026-12-12 choice, the
second build from the competitive audit).

NEW MODULE, shipped whole. Its route, /api/task-board, is added by the ready
plug-in `task-board` (plugins/ready/task-board/plugin.json), so no patch is
needed. The chat sentences reach it through jarvis_schedule's seam
(`task_board_phrase_*`).

WHAT IT IS, IN PLAIN WORDS
Atlas already keeps three separate lists of work that outlives one chat turn:
  * the job list (jarvis_tasks: plan jobs with steps, GET /api/tasks),
  * background jobs (jarvis_jobs: Long Fuse, GET /api/jobs),
  * what is running or paused right now (jarvis_task_control, GET /api/task).
This board reads all three and sorts every item into four columns:

  Working        - queued, running or scheduled: Atlas is on it.
  Ready for you  - waiting on your approval card or your answer.
  Stopped        - paused, blocked, failed or cancelled.
  Done           - finished.

Finished and stopped work STAYS on the board until you close it. Atlas never
closes anything itself. Closing only takes an item off the board: it does not
cancel, undo or approve anything, and an item that is still Working or Ready
for you cannot be closed (finish or cancel it where it lives first).

WHAT IT DELIBERATELY DOES NOT DO
  * It carries NO owner text. A job's title, its goal, a note, a question it
    stopped on, a file name: none of them are on the board. Each item says
    what kind of work it is in fixed words written here (or the tool's own
    fixed name from jarvis_reach.TOOL_NAMES), the same rule /api/tasks and
    /api/task already follow, because the phone reads this and a phone can
    show it on a lock screen. The words of a job are in the PC's own window.
  * It never acts on the work. Pause, Resume, Cancel, Retry and answers stay
    where they already are (the job list, Background jobs, the approval cards).
  * Reading it never creates a database. A list this PC does not have is
    simply not on the board.
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from typing import Callable, Optional

try:
    import jarvis_framework as fw
except Exception:  # pragma: no cover - shipped beside it on the PC
    fw = None  # type: ignore

ROUTE = "/api/task-board"
SETTINGS_FILE = "task_board.json"

#: The four columns, in the order both apps draw them.
COLUMNS = ("working", "ready", "stopped", "done")
COLUMN_TITLES = {
    "working": "Working",
    "ready": "Ready for you",
    "stopped": "Stopped",
    "done": "Done",
}
COLUMN_NOTES = {
    "working": "Atlas is on it.",
    "ready": "Waiting on your approval card or your answer.",
    "stopped": "Paused, blocked, failed or cancelled. It stays here until you close it.",
    "done": "Finished. It stays here until you close it.",
}

#: Only these may be closed: work that is no longer moving.
CLOSABLE = ("stopped", "done")

#: Every state the three lists use, and the column it belongs in. A state not
#: listed here (a newer list's word) goes in Working, never in Done: claiming a
#: thing finished that is not would be the worse mistake.
STATE_COLUMN = {
    # jarvis_tasks.STATES
    "queued": "working", "running": "working", "scheduled": "working",
    "waiting_approval": "ready", "waiting_input": "ready",
    "paused": "stopped", "blocked": "stopped", "failed": "stopped",
    "cancelled": "stopped", "succeeded": "done",
    # jarvis_jobs.STATES (queued, running, waiting_approval, failed, cancelled
    # are shared above)
    "done": "done",
}

#: The fixed words for each state, so a screen never shows a code word.
STATE_WORDS = {
    "queued": "Waiting its turn",
    "running": "Running",
    "scheduled": "Set for later",
    "waiting_approval": "Waiting for your OK on a card",
    "waiting_input": "Waiting for your answer",
    "paused": "Paused",
    "blocked": "Stopped - it needs you to say what happens next",
    "failed": "Did not finish",
    "cancelled": "Cancelled",
    "succeeded": "Finished",
    "done": "Finished",
}

#: Where each kind of item can be steered. Fixed words, so the apps can show
#: them as a hint under the item; WHERE_IN is the same place inside a sentence.
WHERE = {
    "plan": "The job list",
    "job": "Background jobs",
    "run": "What Atlas is doing",
}
WHERE_IN = {
    "plan": "the job list",
    "job": "Background jobs",
    "run": "What Atlas is doing",
}

#: At most this many items per column, newest first. The count still says how
#: many there are, so nothing is hidden silently.
MAX_PER_COLUMN = 30
#: How many closed ids are remembered. An old id that falls off this list can
#: only come back if its own list still holds it, which by then it does not.
MAX_CLOSED = 500

_FILE_LOCK = threading.RLock()


# --------------------------------------------------------------------------
#   Where the closed list lives
# --------------------------------------------------------------------------

def _config_dir():
    from pathlib import Path
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def settings_path():
    return _config_dir() / SETTINGS_FILE


def _load_closed() -> dict:
    with _FILE_LOCK:
        try:
            raw = json.loads(settings_path().read_text(encoding="utf-8"))
        except Exception:
            return {}
        closed = raw.get("closed") if isinstance(raw, dict) else None
        if not isinstance(closed, dict):
            return {}
        return {str(k): float(v) for k, v in closed.items()
                if isinstance(k, str) and isinstance(v, (int, float))}


def _save_closed(closed: dict) -> None:
    with _FILE_LOCK:
        if len(closed) > MAX_CLOSED:
            keep = sorted(closed.items(), key=lambda kv: kv[1])[-MAX_CLOSED:]
            closed = dict(keep)
        path = settings_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"closed": closed}, indent=1), encoding="utf-8")
        os.replace(tmp, path)


# --------------------------------------------------------------------------
#   Reading the three lists (each reader may be swapped in a test)
# --------------------------------------------------------------------------

def _tool_words(tool: str) -> str:
    try:
        import jarvis_reach
        name = jarvis_reach.TOOL_NAMES.get(tool)
        if isinstance(name, str) and name.strip():
            return name.strip()[:60]
    except Exception:
        pass
    return ""


def _num(value) -> Optional[float]:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _read_plans() -> list:
    """The job list: plan jobs with steps (jarvis_tasks). Ids, kinds, states
    and tool names only - never the title, goal or question."""
    try:
        import jarvis_tasks
    except Exception:
        return []
    out = []
    for t in jarvis_tasks.JobList().store.list_tasks():
        steps = list(getattr(t, "steps", []) or [])
        at = int(getattr(t, "at", 0) or 0)
        tool = ""
        if steps:
            step = steps[min(at, len(steps) - 1)]
            if isinstance(step, dict):
                tool = str(step.get("tool") or "")
        out.append({"source": "plan", "id": str(t.id), "state": str(t.status),
                    "tool": tool, "step": min(at + 1, len(steps)) if steps else None,
                    "steps": len(steps) or None,
                    "since": _num(getattr(t, "updated_at", None))
                    or _num(getattr(t, "created", None))})
    return out


def _read_jobs() -> list:
    """Background jobs (jarvis_jobs). Ids, states and the handler's fixed name -
    never the label, the parameters or the result."""
    jobs_mod = sys.modules.get("jarvis_jobs")
    if jobs_mod is None:
        try:
            import jarvis_jobs as jobs_mod  # type: ignore[no-redef]
        except Exception:
            return []
    out = []
    plan_handler = getattr(jobs_mod, "PLAN_HANDLER", None)
    for row in jobs_mod.jobs(limit=200):
        if not isinstance(row, dict):
            continue
        handler = str(row.get("handler") or "")
        out.append({"source": "job", "id": str(row.get("id") or ""),
                    "state": str(row.get("state") or ""),
                    "tool": "" if handler == plan_handler else handler,
                    "plan": handler == plan_handler,
                    "percent": _percent(row.get("progress")),
                    "since": _num(row.get("finished")) or _num(row.get("started"))
                    or _num(row.get("created"))})
    return out


def _percent(progress) -> Optional[int]:
    p = _num(progress)
    if p is None or p <= 0:
        return None
    if p <= 1:
        p *= 100
    return max(0, min(100, int(p)))


def _read_runs() -> list:
    """What is running or paused right now (jarvis_task_control). Ids, the
    tool's name and times - never a note."""
    tc = sys.modules.get("jarvis_task_control")
    if tc is None:
        try:
            import jarvis_task_control as tc  # type: ignore[no-redef]
        except Exception:
            return []
    out = []
    for r in tc.running() or []:
        if isinstance(r, dict) and r.get("id"):
            out.append({"source": "run", "id": str(r["id"]), "state": "running",
                        "tool": str(r.get("tool") or ""), "since": _num(r.get("started"))})
    p = tc.paused()
    if isinstance(p, dict) and p.get("id"):
        out.append({"source": "run", "id": str(p["id"]), "state": "paused",
                    "tool": str(p.get("tool") or ""), "since": _num(p.get("paused_at"))})
    return out


READERS: dict = {"plans": _read_plans, "jobs": _read_jobs, "runs": _read_runs}


# --------------------------------------------------------------------------
#   The board
# --------------------------------------------------------------------------

def _what(raw: dict) -> str:
    """What kind of work this is, in fixed words."""
    named = _tool_words(raw.get("tool") or "")
    if raw["source"] == "plan":
        return named or "A job with several steps"
    if raw["source"] == "job":
        if raw.get("plan"):
            return "A plan with several steps"
        return named or "A background job"
    return named or "A task with several steps"


_ID_OK = re.compile(r"^[A-Za-z0-9_.:-]{1,120}$")


def _item(raw: dict, closed: dict) -> Optional[dict]:
    rid = str(raw.get("id") or "")
    if not _ID_OK.match(rid):
        return None
    key = f"{raw['source']}:{rid}"
    if key in closed:
        return None
    state = str(raw.get("state") or "")
    column = STATE_COLUMN.get(state, "working")
    item = {"id": key, "source": raw["source"], "state": state,
            "column": column,
            "what": _what(raw),
            "state_words": STATE_WORDS.get(state, "Working"),
            "where": WHERE[raw["source"]],
            "can_close": column in CLOSABLE,
            "since": raw.get("since")}
    if raw.get("step") and raw.get("steps"):
        item["step"], item["steps"] = int(raw["step"]), int(raw["steps"])
    if raw.get("percent") is not None and column == "working":
        item["percent"] = raw["percent"]
    return item


def board(readers: Optional[dict] = None) -> dict:
    """The four columns. Never raises: a list that cannot be read is named in
    `unread`, and the rest of the board is still drawn."""
    readers = dict(READERS if readers is None else readers)
    closed = _load_closed()
    items: list = []
    seen: set = set()
    unread: list = []
    for name in ("plans", "jobs", "runs"):
        fn = readers.get(name)
        if not callable(fn):
            continue
        try:
            raws = list(fn() or [])
        except Exception:
            unread.append(name)
            continue
        for raw in raws:
            if not isinstance(raw, dict) or raw.get("source") not in WHERE:
                continue
            got = _item(raw, closed)
            if got is None or got["id"] in seen:
                continue
            seen.add(got["id"])
            items.append(got)
    columns = []
    for col in COLUMNS:
        mine = [i for i in items if i["column"] == col]
        mine.sort(key=lambda i: -(i.get("since") or 0))
        columns.append({"key": col, "title": COLUMN_TITLES[col],
                        "note": COLUMN_NOTES[col], "count": len(mine),
                        "items": mine[:MAX_PER_COLUMN]})
    return {"columns": columns, "total": len(items),
            "unread": [{"plans": "The job list", "jobs": "Background jobs",
                        "runs": "What Atlas is doing"}[n] for n in unread]}


def close(item_id, readers: Optional[dict] = None) -> tuple:
    """Take ONE finished or stopped item off the board. Only the owner does
    this (a person pressing Close, or saying so in chat); Atlas never does."""
    key = str(item_id or "").strip()
    if not key or ":" not in key:
        return 400, {"ok": False, "error": "say which item to close"}
    view = board(readers)
    found = None
    for col in view["columns"]:
        for i in col["items"]:
            if i["id"] == key:
                found = i
    if found is None:
        return 404, {"ok": False, "error": "That item is not on the board any more.",
                     "task_board": view}
    if not found["can_close"]:
        return 409, {"ok": False,
                     "error": ("That one is still going, so it cannot be closed. Finish "
                               f"or cancel it in {WHERE_IN[found['source']]} first."),
                     "task_board": view}
    closed = _load_closed()
    closed[key] = time.time()
    _save_closed(closed)
    _audit("task_board_closed", {"id": key, "column": found["column"]})
    return 200, {"ok": True,
                 "message": "Closed. It is off the board; nothing was cancelled or undone.",
                 "task_board": board(readers)}


def _audit(event: str, detail: dict) -> None:
    try:
        if fw is not None:
            fw.audit_log(event, detail)
    except Exception:
        pass


def summary_words(readers: Optional[dict] = None) -> str:
    """The board in one short answer for chat and Atlas Live. Counts and fixed
    words only."""
    view = board(readers)
    if not view["total"]:
        return "Your Tasks board is empty: nothing is running, waiting or finished."
    parts = []
    for col in view["columns"]:
        if col["count"]:
            parts.append(f"{col['title']}: {col['count']}")
    lead = "Your Tasks board - " + ", ".join(parts) + "."
    ready = next(c for c in view["columns"] if c["key"] == "ready")
    lines = [f"- {i['what']}: {i['state_words']}" for i in ready["items"][:5]]
    if lines:
        lead += "\nReady for you:\n" + "\n".join(lines)
    left = sum(c["count"] for c in view["columns"] if c["key"] in CLOSABLE)
    if left:
        lead += ("\nFinished and stopped items stay until you close them on the "
                 "board, in either app.")
    if view["unread"]:
        lead += "\nI could not read: " + ", ".join(view["unread"]) + "."
    return lead


def _reset_for_tests() -> None:
    try:
        settings_path().unlink()
    except Exception:
        pass


# --------------------------------------------------------------------------
#   The route (both apps)
# --------------------------------------------------------------------------

def handle_get() -> tuple:
    return 200, {"ok": True, "task_board": board()}


def handle_post(body) -> tuple:
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "send a JSON object"}
    if "close" in body:
        return close(body.get("close"))
    return 400, {"ok": False, "error": "send which item to close"}


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap do_GET/do_POST so this module answers /api/task-board. The shape
    jarvis_checkin_list.install uses; the ready plug-in task-board names this
    module, so no patch is needed."""
    import json as _json
    from urllib.parse import urlsplit
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(get0, "_jarvis_task_board", False):
        return "task-board      one Tasks board (already on)"

    def _allowed(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:                                  # noqa: BLE001
            self._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False
        return True

    def do_GET(self):
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        if route != ROUTE:
            return get0(self)
        if not _allowed(self):
            return None
        try:
            code, out = handle_get()
        except Exception as exc:                           # noqa: BLE001
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        if route != ROUTE:
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = _json.loads(read_body(self) or b"{}")
        except Exception:                                  # noqa: BLE001
            body = None
        try:
            code, out = handle_post(body)
        except Exception as exc:                           # noqa: BLE001
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_task_board = True       # type: ignore[attr-defined]
    do_POST._jarvis_task_board = True      # type: ignore[attr-defined]
    handler_cls.do_GET, handler_cls.do_POST = do_GET, do_POST
    return "task-board      one Tasks board (GET/POST /api/task-board)"


# --------------------------------------------------------------------------
#   Chat sentences (whole-match; reached through the scheduler's seam)
# --------------------------------------------------------------------------

_BOARD = r"(?:my\s+|the\s+)?tasks?\s+board"
_P_SHOW = re.compile(r"(?:what(?:'s|\s+is)\s+on|show(?:\s+me)?|read(?:\s+me)?|open)\s+" + _BOARD)
_P_READY = re.compile(r"what(?:'s|\s+is)\s+(?:waiting\s+(?:for|on)\s+me|ready\s+for\s+me)"
                      r"(?:\s+on\s+" + _BOARD + r")?")


def parse_phrase(sentence: str):
    s = str(sentence or "").strip().lower().rstrip(".!?")
    if not s or len(s) > 80:
        return None
    if _P_SHOW.fullmatch(s) or s in ("tasks board", "task board"):
        return "show", {}
    if "board" in s and _P_READY.fullmatch(s):
        return "show", {}
    return None


def run_phrase(kind: str, fields: dict) -> str:
    if kind == "show":
        return summary_words()
    return "That did not work."
