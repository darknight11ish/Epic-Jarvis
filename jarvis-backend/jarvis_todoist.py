"""jarvis_todoist.py - read, add and tick off tasks in the owner's Todoist.

WHAT THIS IS (2026-12-09, item 2 of design/app-integrations-design-2026-12-08)

Atlas already has its own to-do list (`todo_add`, `todo_done`). This is the
second door beside it, for an owner whose real list lives in Todoist: three
operations, nothing else.

  * `list` - the owner's open tasks, newest-first as Todoist gives them, capped.
    READ-ONLY. Decided under the card-free `todoist_read` action.
  * `add`  - ONE new task with a title (and optionally a due phrase such as
    "tomorrow"). Raises ONE approval card showing the exact title that will be
    sent. Action `todoist_write`, tier "ask".
  * `done` - tick off ONE task, found by its title among the open tasks. The
    card names the task that matched; two matches refuse and ask which. Same
    action and tier.

WHAT IS NEVER DONE, AND EACH IS TESTED

  * No delete, no edit, no move, no project or label change, no sharing, no
    comment. Todoist's own app does those.
  * The token is read through `jarvis_token_store.resolve_secret` (the
    environment variable wins, then Windows Credential Manager) and goes only to
    `api.todoist.com` as a Bearer header. It is never logged, never returned and
    never in a card, a receipt or an error sentence.
  * Redirects are refused (a redirect could carry the token to another host).
  * Task titles leave this PC only on `add`, and only the one title the card
    showed. A listed title goes to the local model, never to a cloud lane
    (the tool is not offered to one - `test_tool_contract.py`).
  * Nothing is retried: a timed-out `add` may have succeeded, and a blind retry
    would make a duplicate (Todoist's own guidance).

THE API. Todoist's v1 REST API at `https://api.todoist.com/api/v1`: `GET /tasks`
(a bare list, or `{"results": [...]}` - both are read), `POST /tasks` with a
JSON body, `POST /tasks/{id}/close`. Not driven against a real account from this
repository; every test uses an injected stand-in (`_REQUEST`). The honest limit:
if Todoist's real answer differs in shape, the first live use finds out, and
the fix is in `_task_rows` below.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Callable, Dict, List, Optional, Tuple

TOKEN_ENV = "JARVIS_TODOIST_TOKEN"
TOKEN_TARGET = "Jarvis Backend/Todoist token"

API = "https://api.todoist.com/api/v1"
HOST = "api.todoist.com"

READ_ACTION = "todoist_read"
WRITE_ACTION = "todoist_write"

MAX_TASKS = 25            # the most `list` ever hands back
MAX_TITLE = 300           # Todoist's own limit for a task's content is 500
MAX_DUE = 60
TIMEOUT_S = 15.0
MAX_BYTES = 400_000

NOT_CONNECTED = ('Todoist is not connected yet. Say "connect Todoist" and one '
                 'card appears for your Todoist token. Nothing was sent.')

#: Tests replace this with `(method, url, headers, body_bytes, timeout) ->
#: (status, text)`. Nothing else opens a socket.
_REQUEST: Optional[Callable[..., Tuple[int, str]]] = None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None


def token() -> str:
    import jarvis_token_store
    return jarvis_token_store.resolve_secret(TOKEN_ENV, TOKEN_TARGET) or ""


def connected() -> bool:
    return bool(token())


def _real_request(method, url, headers, body, timeout) -> Tuple[int, str]:
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(req, timeout=timeout) as r:
            status = int(getattr(r, "status", 0) or 0)
            raw = r.read(MAX_BYTES) or b""
    except urllib.error.HTTPError as exc:
        return int(exc.code), ""
    except Exception:                                    # noqa: BLE001
        return 0, ""
    return status, raw.decode("utf-8", "replace")


def _call(method: str, path: str, payload: Optional[dict] = None) -> Tuple[int, str]:
    tok = token()
    if not tok:
        return -1, ""
    url = API + path
    if not url.startswith("https://" + HOST + "/"):
        return 0, ""
    headers = {"Authorization": f"Bearer {tok}", "Accept": "application/json",
               "User-Agent": "jarvis-todoist"}
    body = None
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    fn = _REQUEST if _REQUEST is not None else _real_request
    return fn(method, url, headers, body, TIMEOUT_S)


def _why(status: int) -> str:
    if status == -1:
        return NOT_CONNECTED
    if status == 0:
        return "api.todoist.com could not be reached from this PC. Nothing changed."
    if status in (401, 403):
        return (f"Todoist refused the saved token (HTTP {status}). Say \"connect "
                "Todoist\" to save a new one. Nothing changed.")
    if status == 429:
        return "Todoist says too many requests; try again in a few minutes. Nothing changed."
    return f"Todoist answered HTTP {status}. Nothing changed."


def _task_rows(text: str) -> List[dict]:
    """Open tasks as `{id, title, due}` from either answer shape."""
    try:
        data = json.loads(text or "[]")
    except ValueError:
        return []
    if isinstance(data, dict):
        data = data.get("results", data.get("items", []))
    rows = []
    for t in data if isinstance(data, list) else []:
        if not isinstance(t, dict) or t.get("checked") or t.get("is_completed"):
            continue
        tid = str(t.get("id") or "").strip()
        title = " ".join(str(t.get("content") or "").split())
        if not tid or not title:
            continue
        due = t.get("due")
        due_s = str((due or {}).get("string") or (due or {}).get("date") or "") \
            if isinstance(due, dict) else ""
        rows.append({"id": tid, "title": title[:MAX_TITLE], "due": due_s})
    return rows


def _clean(text, limit: int) -> str:
    return " ".join(str(text or "").split())[:limit]


# --------------------------------------------------------------------------
#   The three operations
# --------------------------------------------------------------------------

def read(args: dict) -> dict:
    """`list`: the open tasks. Read-only; never raises."""
    status, text = _call("GET", "/tasks")
    if status != 200:
        return {"ok": False, "error": _why(status)}
    rows = _task_rows(text)
    shown = rows[:MAX_TASKS]
    if not shown:
        return {"ok": True, "tasks": [], "count": 0,
                "say": "Your Todoist has no open tasks."}
    lines = [f"- {r['title']}" + (f" (due {r['due']})" if r["due"] else "")
             for r in shown]
    more = f" (showing the first {MAX_TASKS})" if len(rows) > MAX_TASKS else ""
    return {"ok": True, "tasks": [{"title": r["title"], "due": r["due"]} for r in shown],
            "count": len(rows),
            "say": f"{len(rows)} open task(s) in Todoist{more}:\n" + "\n".join(lines)}


def prepare(args: dict) -> Tuple[Optional[dict], str]:
    """Validate a write and say it in plain words for the card. A refusal
    raises ValueError BEFORE any card, with nothing sent."""
    op = str((args or {}).get("op") or "").strip().lower()
    if op not in ("add", "done"):
        raise ValueError("Todoist: op must be list, add or done.")
    if not connected():
        raise ValueError(NOT_CONNECTED)
    if op == "add":
        title = _clean(args.get("title"), MAX_TITLE + 1)
        if not title:
            raise ValueError("Todoist: add needs the task's title.")
        if len(title) > MAX_TITLE:
            raise ValueError(f"Todoist: that title is over {MAX_TITLE} characters; "
                             "say a shorter one.")
        due = _clean(args.get("due"), MAX_DUE + 1)
        if len(due) > MAX_DUE:
            raise ValueError("Todoist: that due phrase is too long.")
        words = f"Add to your Todoist: \"{title}\"" + (f", due {due}" if due else "")
        return {"op": "add", "title": title, "due": due}, words + \
            ". This sends that title to Todoist (api.todoist.com)."
    # done: resolve ONE task now, so the card names exactly what will be ticked.
    needle = _clean(args.get("title"), MAX_TITLE).casefold()
    if not needle:
        raise ValueError("Todoist: done needs the title of the task to tick off.")
    status, text = _call("GET", "/tasks")
    if status != 200:
        raise ValueError(_why(status))
    rows = _task_rows(text)
    exact = [r for r in rows if r["title"].casefold() == needle]
    found = exact or [r for r in rows if needle in r["title"].casefold()]
    if not found:
        raise ValueError(f"Todoist: no open task matches \"{needle}\". Nothing changed.")
    if len(found) > 1:
        names = "; ".join(f"\"{r['title']}\"" for r in found[:5])
        raise ValueError(f"Todoist: {len(found)} open tasks match (for example {names}). "
                         "Say the full title of the one you mean. Nothing changed.")
    one = found[0]
    return ({"op": "done", "id": one["id"], "title": one["title"]},
            f"Tick off in your Todoist: \"{one['title']}\". This tells Todoist "
            "(api.todoist.com) it is done; you can reopen it in the Todoist app.")


def run(plan: dict) -> dict:
    """Do exactly what the card showed - `plan` is the object `prepare` built."""
    if not isinstance(plan, dict):
        return {"ok": False, "error": "the Todoist tool is not available here"}
    if plan.get("op") == "add":
        body = {"content": plan["title"]}
        if plan.get("due"):
            body["due_string"] = plan["due"]
        status, text = _call("POST", "/tasks", body)
        if status not in (200, 201):
            return {"ok": False, "error": _why(status)}
        return {"ok": True, "say": f"Added to Todoist: \"{plan['title']}\"."}
    if plan.get("op") == "done":
        tid = str(plan.get("id") or "")
        if not tid.isalnum():
            return {"ok": False, "error": "that task has no usable id. Nothing changed."}
        status, _ = _call("POST", f"/tasks/{tid}/close")
        if status not in (200, 204):
            return {"ok": False, "error": _why(status)}
        return {"ok": True, "say": f"Ticked off in Todoist: \"{plan.get('title', '')}\"."}
    return {"ok": False, "error": "Todoist: nothing to do."}
