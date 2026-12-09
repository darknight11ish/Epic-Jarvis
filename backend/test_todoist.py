"""jarvis_todoist.py and the `todoist` tool: no network, no real token.

    python -B backend/test_todoist.py

Proves: nothing is sent without a token; `list` is read-only; `add` and `done`
send exactly what their prepare() showed; `done` refuses zero or several
matches; the token only ever goes to api.todoist.com as a Bearer header and
never appears in an answer; the gate resolves the tool's two actions to their
own rows and tiers; the tool is switched off by default.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="jarvis-todoist-test-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP)
os.environ["JARVIS_CONFIG_DIR"] = str(TMP)
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

import jarvis_todoist as T  # noqa: E402

PASSED, FAILED = [], []
SECRET = "tok_SECRET_value_123"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


TASKS = {"results": [
    {"id": "11", "content": "Buy oat milk", "checked": False, "due": {"string": "tomorrow"}},
    {"id": "12", "content": "Call the dentist", "checked": False, "due": None},
    {"id": "13", "content": "Call the bank", "checked": False},
    {"id": "14", "content": "Already finished", "checked": True},
], "next_cursor": None}


class Fake:
    def __init__(self, status=200, body=None):
        self.calls, self.status, self.body = [], status, body

    def __call__(self, method, url, headers, data, timeout):
        self.calls.append((method, url, dict(headers), data))
        if method == "GET":
            return self.status, json.dumps(self.body if self.body is not None else TASKS)
        return self.status, "{}"


class With:
    def __init__(self, fake, token=SECRET):
        self.fake, self.token = fake, token

    def __enter__(self):
        self.old = (T._REQUEST, T.token)
        T._REQUEST = self.fake
        T.token = lambda: self.token
        return self.fake

    def __exit__(self, *a):
        T._REQUEST, T.token = self.old
        return False


def t_no_token_sends_nothing():
    f = Fake()
    with With(f, token=""):
        r = T.read({})
        try:
            T.prepare({"op": "add", "title": "x"})
            refused = False
        except ValueError as e:
            refused = "connect Todoist" in str(e)
    check("list without a token says how to connect", r["ok"] is False and "connect Todoist" in r["error"], r)
    check("add without a token is refused before any card", refused)
    check("... and nothing was sent", f.calls == [], f.calls)


def t_list_is_read_only_and_skips_done_tasks():
    f = Fake()
    with With(f):
        r = T.read({})
    check("list is one GET", [c[0] for c in f.calls] == ["GET"], f.calls)
    check("list shows the three open tasks, not the ticked one",
          r["ok"] and r["count"] == 3 and "Already finished" not in r["say"], r)
    check("a due phrase is shown", "(due tomorrow)" in r["say"], r["say"])
    check("the token is not in the answer", SECRET not in json.dumps(r))


def t_the_token_goes_only_to_todoist_as_bearer():
    f = Fake()
    with With(f):
        T.read({})
    m, url, h, _ = f.calls[0]
    check("host is api.todoist.com over https", url.startswith("https://api.todoist.com/api/v1/"), url)
    check("Bearer header", h.get("Authorization") == f"Bearer {SECRET}")
    check("the URL itself carries no token", SECRET not in url)


def t_add_sends_exactly_the_title_on_the_card():
    f = Fake()
    with With(f):
        plan, words = T.prepare({"op": "add", "title": "  Buy   milk ", "due": "tomorrow"})
        check("nothing is sent while the card is being built", f.calls == [], f.calls)
        check("the card shows the cleaned title and due", '"Buy milk"' in words and "tomorrow" in words, words)
        out = T.run(plan)
    check("add posts once", [c[0] for c in f.calls] == ["POST"] and f.calls[0][1].endswith("/tasks"), f.calls)
    body = json.loads(f.calls[0][3])
    check("body is the card's title and due only", body == {"content": "Buy milk", "due_string": "tomorrow"}, body)
    check("a good answer is ok", out["ok"] is True, out)


def t_a_failed_add_is_not_reported_as_done():
    f = Fake(status=401)
    with With(f):
        plan, _ = ({"op": "add", "title": "x", "due": ""}, "")
        out = T.run(plan)
    check("401 is a refusal in plain words", out["ok"] is False and "refused the saved token" in out["error"], out)
    check("... and says nothing changed", "Nothing changed" in out["error"])
    check("... and never shows the token", SECRET not in json.dumps(out))


def t_done_needs_exactly_one_match():
    f = Fake()
    with With(f):
        plan, words = T.prepare({"op": "done", "title": "oat milk"})
        check("one match: the card names the task", "Buy oat milk" in words, words)
        out = T.run(plan)
        check("close is POST /tasks/<id>/close", f.calls[-1][0] == "POST" and f.calls[-1][1].endswith("/tasks/11/close"), f.calls[-1][:2])
        check("done is ok", out["ok"] is True, out)
        for title, want in (("call the", "2 open tasks match"), ("zebra", "no open task matches"),
                            ("Already finished", "no open task matches")):
            try:
                T.prepare({"op": "done", "title": title})
                got = ""
            except ValueError as e:
                got = str(e)
            check(f"{title!r} is refused: {want}", want in got, got)


def t_a_bad_id_cannot_become_a_path():
    f = Fake()
    with With(f):
        out = T.run({"op": "done", "id": "../projects", "title": "x"})
    check("a non-alphanumeric id is refused and nothing sent", out["ok"] is False and f.calls == [], f.calls)


def t_limits():
    f = Fake()
    with With(f):
        for args in ({"op": "add", "title": ""}, {"op": "add", "title": "x" * 301},
                     {"op": "add", "title": "x", "due": "d" * 61}, {"op": "delete"}):
            try:
                T.prepare(args)
                ok = False
            except ValueError:
                ok = True
            check(f"refused: {str(args)[:40]}", ok)
    check("nothing was sent by any refusal", f.calls == [])


def t_a_plain_list_answer_also_reads():
    f = Fake(body=[{"id": "1", "content": "A"}])
    with With(f):
        r = T.read({})
    check("a bare list works as well as {results: []}", r["ok"] and r["count"] == 1, r)


def t_the_gate_and_the_tool_are_wired():
    import jarvis_agent as A
    tool = A.TOOLS.get("todoist")
    check("the tool exists", tool is not None)
    check("list resolves to the read action", tool.gate_lookup_name({"op": "list"}) == "todoist_read")
    check("add and done resolve to the write action",
          tool.gate_lookup_name({"op": "add"}) == "todoist_write"
          and tool.gate_lookup_name({"op": "done"}) == "todoist_write")
    toml = (HERE / "rebuilt" / "jarvis-framework.toml").read_text(encoding="utf-8")
    check("shipped tiers: read auto, write ask",
          'todoist_read               = "auto"' in toml and 'todoist_write              = "ask"' in toml)
    enabled = [l for l in toml.splitlines() if l.startswith("enabled = [")][0]
    check("the tool ships switched OFF", '"todoist"' not in enabled)
    base = (HERE.parent / "jarvis-backend" / "jarvis_gate.py").read_text(encoding="utf-8")
    check("the base gate carries both rows, the denial entry and both mappings",
          all(x in base for x in ('"todoist_read": ("yes", "outbound",', '"todoist_write": ("yes", "outbound",',
                                  '"todoist_write",  # jarvis_todoist.py acts only on tier "ask"',
                                  '"todoist_read": "todoist_read"', '"todoist_write": "todoist_write"')))
    import importlib.util
    spec = importlib.util.spec_from_file_location("rl", HERE.parent / "tools" / "repair_live_backend_gaps.py")
    rl = importlib.util.module_from_spec(spec)
    sys.modules["rl"] = rl
    spec.loader.exec_module(rl)
    check("the repair tool registers the Todoist rows", "todoist-gate-rows" in rl.REPAIRS)


RUN = (t_no_token_sends_nothing, t_list_is_read_only_and_skips_done_tasks,
       t_the_token_goes_only_to_todoist_as_bearer, t_add_sends_exactly_the_title_on_the_card,
       t_a_failed_add_is_not_reported_as_done, t_done_needs_exactly_one_match,
       t_a_bad_id_cannot_become_a_path, t_limits, t_a_plain_list_answer_also_reads,
       t_the_gate_and_the_tool_are_wired)

if __name__ == "__main__":
    for fn in RUN:
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
