"""test_task_board.py - one Tasks board (2026-12-12).

    python3 backend/test_task_board.py

Proves: every state of the three lists lands in the right one of four columns
(Working, Ready for you, Stopped, Done), and a state the board has never seen
goes in Working, never Done; finished and stopped items stay until closed;
only a person closes one, only Stopped or Done items can be closed, and closing
cancels nothing; the board carries no owner text (no title, goal, label, note,
question or result reaches it, even when the readers hand those over); a list
that cannot be read is named and the rest is still drawn; the route, the chat
sentence and the board all reach the SAME functions; and the module opens no
socket, is not a learner and is not a tool the model can call.
"""
from __future__ import annotations

import ast
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-task-board-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "rebuilt"))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_task_board.py", "jarvis_quick.py", "jarvis_schedule.py")

import jarvis_task_board as B  # noqa: E402

PASSED, FAILED = [], []
SECRET = "Dr Patel's biopsy results for Sam"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def reset():
    B._reset_for_tests()


def readers(plans=(), jobs=(), runs=()):
    return {"plans": lambda: list(plans), "jobs": lambda: list(jobs),
            "runs": lambda: list(runs)}


def plan(i, state, since=100.0, **extra):
    row = {"source": "plan", "id": f"t{i}", "state": state, "tool": "web_search",
           "step": 2, "steps": 4, "since": since}
    row.update(extra)
    return row


def job(i, state, since=100.0, **extra):
    row = {"source": "job", "id": f"j{i}", "state": state, "tool": "", "since": since}
    row.update(extra)
    return row


def col(view, key):
    return next(c for c in view["columns"] if c["key"] == key)


def ids(view, key):
    return [i["id"] for i in col(view, key)["items"]]


def t_columns():
    reset()
    plans = [plan(n, s) for n, s in enumerate(
        ("queued", "running", "scheduled", "waiting_approval", "waiting_input",
         "paused", "blocked", "failed", "cancelled", "succeeded"))]
    jobs = [job(n, s) for n, s in enumerate(
        ("queued", "running", "waiting_approval", "done", "failed", "cancelled"))]
    view = B.board(readers(plans, jobs))
    check("four columns, in order", [c["key"] for c in view["columns"]] == list(B.COLUMNS))
    check("their titles are the agreed words",
          [c["title"] for c in view["columns"]] == ["Working", "Ready for you", "Stopped", "Done"])
    check("Working holds queued, running and scheduled",
          sorted(ids(view, "working")) == sorted(["plan:t0", "plan:t1", "plan:t2", "job:j0", "job:j1"]),
          ids(view, "working"))
    check("Ready for you holds the two waits",
          sorted(ids(view, "ready")) == sorted(["plan:t3", "plan:t4", "job:j2"]), ids(view, "ready"))
    check("Stopped holds paused, blocked, failed and cancelled",
          sorted(ids(view, "stopped")) == sorted(["plan:t5", "plan:t6", "plan:t7", "plan:t8",
                                                  "job:j4", "job:j5"]), ids(view, "stopped"))
    check("Done holds succeeded and done",
          sorted(ids(view, "done")) == sorted(["plan:t9", "job:j3"]), ids(view, "done"))
    check("every state either list uses has a column",
          all(s in B.STATE_COLUMN for s in
              ("queued", "running", "waiting_approval", "waiting_input", "paused", "scheduled",
               "blocked", "succeeded", "failed", "cancelled", "done")))
    view = B.board(readers([plan(1, "brand_new_state")]))
    check("a state the board does not know is Working, never Done",
          ids(view, "working") == ["plan:t1"] and not ids(view, "done"))
    check("... and its words do not claim anything",
          col(view, "working")["items"][0]["state_words"] == "Working")
    check("the counts match", col(B.board(readers(plans, jobs)), "stopped")["count"] == 6)


def t_order_and_cap():
    reset()
    plans = [plan(n, "succeeded", since=float(n)) for n in range(B.MAX_PER_COLUMN + 5)]
    view = B.board(readers(plans))
    done = col(view, "done")
    check("newest first", done["items"][0]["id"] == f"plan:t{B.MAX_PER_COLUMN + 4}")
    check("at most MAX_PER_COLUMN drawn", len(done["items"]) == B.MAX_PER_COLUMN)
    check("... but the count says how many there really are",
          done["count"] == B.MAX_PER_COLUMN + 5)


def t_no_owner_text():
    reset()
    leaky_plan = plan(1, "waiting_input", title=SECRET, goal=SECRET, question=SECRET,
                      note=SECRET, result=SECRET)
    leaky_job = job(2, "done", label=SECRET, params={"q": SECRET}, result=SECRET, note=SECRET)
    view = B.board(readers([leaky_plan], [leaky_job]))
    blob = json.dumps(view)
    check("no title, goal, question, label, note or result reaches the board",
          SECRET not in blob and "Patel" not in blob, blob[:300])
    item = col(view, "ready")["items"][0]
    check("an item's words are fixed words", item["what"] in (
        "A job with several steps", B._tool_words("web_search") or "A job with several steps"))
    check("the state is in fixed words", item["state_words"] == "Waiting for your answer")
    check("it says where it is steered", item["where"] == "The job list")
    # The real readers must not hand text over either: read their source.
    src = (HERE / "jarvis_task_board.py").read_text(encoding="utf-8")
    for word in ('"title"', '"goal"', '"label"', '"question"', '"params"', '"result"'):
        check(f"no reader passes on {word}", f"row.get({word}" not in src
              and f"getattr(t, {word}" not in src)
    view = B.board(readers([plan("x y", "running"), plan("../../etc", "running")]))
    check("an id that is not a plain id is left off", view["total"] == 0, view)


def t_close():
    reset()
    r = readers([plan(1, "succeeded"), plan(2, "failed"), plan(3, "running"),
                 plan(4, "waiting_approval")])
    code, out = B.close("plan:t1", r)
    check("a Done item can be closed", code == 200 and out["ok"], out)
    check("... and it is off the board", "plan:t1" not in ids(out["task_board"], "done"))
    check("... and closing says nothing was cancelled", "nothing was cancelled" in out["message"])
    check("... and it stays off after a fresh read", "plan:t1" not in ids(B.board(r), "done"))
    code, out = B.close("plan:t2", r)
    check("a Stopped item can be closed", code == 200, out)
    code, out = B.close("plan:t3", r)
    check("a Working item cannot be closed", code == 409, out)
    check("... and says where to finish or cancel it", "the job list" in out["error"], out)
    code, out = B.close("plan:t4", r)
    check("a Ready-for-you item cannot be closed", code == 409, out)
    check("an unknown item is said in words", B.close("plan:nope", r)[0] == 404)
    check("no id is refused", B.close("", r)[0] == 400)
    check("only stopped and done can be closed", set(B.CLOSABLE) == {"stopped", "done"})
    # Nothing on the board ever closes on its own.
    reset()
    many = readers([plan(n, "succeeded") for n in range(5)])
    for _ in range(3):
        B.board(many)
    check("reading the board never closes anything", col(B.board(many), "done")["count"] == 5)
    src = (HERE / "jarvis_task_board.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    callers = set()
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef):
            for n in ast.walk(fn):
                if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "close":
                    callers.add(fn.name)
    check("only the route (a person's press) calls close()", callers == {"handle_post"}, callers)
    check("the closed list is capped", B.MAX_CLOSED >= 100)


def t_unreadable():
    reset()

    def boom():
        raise RuntimeError("database is locked")
    view = B.board({"plans": boom, "jobs": lambda: [job(1, "done")], "runs": lambda: []})
    check("a list that cannot be read is named", view["unread"] == ["The job list"], view)
    check("... and the rest is still drawn", ids(view, "done") == ["job:j1"])
    check("the same id is not drawn twice",
          B.board(readers([plan(1, "running"), plan(1, "running")]))["total"] == 1)


def t_runs_and_jobs():
    reset()
    view = B.board(readers(runs=[{"source": "run", "id": "task_abc", "state": "paused",
                                  "tool": "screen_control", "since": 5.0}],
                           jobs=[job(9, "running", percent=40, plan=True)]))
    check("a paused run is Stopped", ids(view, "stopped") == ["run:task_abc"])
    check("... and it is steered from What Atlas is doing",
          col(view, "stopped")["items"][0]["where"] == "What Atlas is doing")
    w = col(view, "working")["items"][0]
    check("a plan job says so in fixed words", w["what"] == "A plan with several steps", w)
    check("a running job keeps its percent", w.get("percent") == 40)
    check("progress counts as a percent", B._percent(0.4) == 40 and B._percent(None) is None)


def t_route():
    reset()
    old = B.READERS
    B.READERS = readers([plan(1, "succeeded")])
    try:
        code, out = B.handle_get()
        check("GET answers the board", code == 200 and ids(out["task_board"], "done") == ["plan:t1"])
        check("POST close", B.handle_post({"close": "plan:t1"})[0] == 200)
        check("a body that is not an object is refused", B.handle_post([1])[0] == 400)
        check("an unknown body is refused", B.handle_post({"x": 1})[0] == 400)

        class H:
            def do_GET(self):
                return "old get"

            def do_POST(self):
                return "old post"

            def _send(self, code, out):
                return code, out
        words = B.install(H, origin_ok=lambda s: True, token_ok=lambda s: True,
                          read_body=lambda s: b'{"close": "plan:t1"}')
        check("install names the route", "/api/task-board" in words)
        check("install twice is a no-op", "already on" in B.install(
            H, origin_ok=lambda s: True, token_ok=lambda s: True, read_body=lambda s: b""))
        h = H()
        h.path = "/api/other"
        check("other routes pass through", h.do_GET() == "old get" and h.do_POST() == "old post")
        h.path = "/api/task-board"
        check("the route answers GET", h.do_GET()[0] == 200)

        class Refusing:
            def do_GET(self):
                return "old get"

            def do_POST(self):
                return "old post"

            def _send(self, code, out):
                self.sent = (code, out)
                return code, out
        B.install(Refusing, origin_ok=lambda s: True, token_ok=lambda s: False,
                  read_body=lambda s: b"")
        r = Refusing()
        r.path = "/api/task-board"
        r.do_GET()
        check("a missing token is refused", getattr(r, "sent", (0,))[0] == 401)
    finally:
        B.READERS = old


def t_phrases():
    reset()
    for s in ("what's on my task board", "show my tasks board", "open the task board",
              "what's waiting for me on my task board", "task board"):
        got = B.parse_phrase(s)
        check(f"'{s}' -> show", got is not None and got[0] == "show", str(got))
    for s in ("what's waiting for me", "show my tasks", "add a task to my board",
              "close the board meeting"):
        check(f"'{s}' is not a board command", B.parse_phrase(s) is None)
    old = B.READERS
    B.READERS = readers([plan(1, "waiting_approval"), plan(2, "succeeded")])
    try:
        words = B.summary_words()
        check("the summary counts the columns", "Ready for you: 1" in words and "Done: 1" in words,
              words)
        check("... and says closed items stay until closed", "until you close them" in words)
        import jarvis_quick as Q
        r = Q.answer("what's on my task board", sched=None)
        check("chat answers through the same function", r is not None
              and "Ready for you: 1" in str(getattr(r, "text", r)), str(r))
        check("... and the answer is private", getattr(r, "private", False) is True)
    finally:
        B.READERS = old
    B.READERS = readers()
    try:
        check("an empty board says so", "empty" in B.summary_words())
    finally:
        B.READERS = old


def _imports(fname, mod):
    tree = ast.parse((HERE / fname).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(a.name == mod for a in node.names):
            return True
        if isinstance(node, ast.ImportFrom) and node.module == mod:
            return True
    return False


def t_not_a_tool_and_not_a_learner():
    check("jarvis_agent does not import it", not _imports("jarvis_agent.py", "jarvis_task_board"))
    check("jarvis_quick reaches it only through the scheduler seam",
          not _imports("jarvis_quick.py", "jarvis_task_board"))
    check("it imports no learner", not any(_imports("jarvis_task_board.py", m) for m in
                                           ("jarvis_intake", "jarvis_auto_learn", "jarvis_memory")))
    check("it opens no socket", not any(_imports("jarvis_task_board.py", m) for m in
                                        ("socket", "urllib.request", "requests", "http.client")))
    plug = (ROOT / "plugins" / "ready" / "task-board" / "plugin.json")
    check("the ready plug-in names this module", plug.exists()
          and '"jarvis_task_board"' in plug.read_text(encoding="utf-8"))


def main():
    for fn in (t_columns, t_order_and_cap, t_no_owner_text, t_close, t_unreadable,
               t_runs_and_jobs, t_route, t_phrases, t_not_a_tool_and_not_a_learner):
        print("\n-- " + fn.__name__ + " " + "-" * 40)
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            check(fn.__name__ + " ran", False, traceback.format_exc()[-900:])
    print("\n" + "=" * 74)
    print(f"PASS {len(PASSED)}  FAIL {len(FAILED)}  SKIP 0")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
