#!/usr/bin/env python3
"""test_github_issue_real_title.py - the close/reopen issue card shows GitHub's title.

Found live 2026-12-06: the close/reopen card named a title the model had written.
Now `live_issue_state_plan` reads the issue first, so the card shows the real
title, a pull request is refused, and a change that would do nothing raises no
card. No network and no real token: the fake fetch and token come from
test_github_tools.py.

Run: py -3 -B backend/test_github_issue_real_title.py   (JARVIS_BACKEND cleared)
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

PASSED, FAILED = [], []


def check(name, condition, detail=""):
    if condition:
        PASSED.append(name)
        print(f"ok   {name}")
    else:
        FAILED.append(name)
        print(f"FAIL {name}  {str(detail)[:300]}")


import jarvis_github as GH                      # noqa: E402
import test_github_tools as T                   # noqa: E402

REPO = "darknight11ish/jarvis-coding-field-test"


def _issue(**over):
    doc = {"number": 2, "title": "The real title from GitHub", "state": "open",
           "html_url": f"https://github.com/{REPO}/issues/2"}
    doc.update(over)
    return (200, json.dumps(doc))


def _plan(direction, doc, number="2", title="A title the model made up"):
    fake = T.Routed([(f"/issues/{number}", doc)])
    with T._Token():
        try:
            r = GH.live_issue_state_plan({"repo": REPO, "number": number, "action": direction,
                                          "title": title}, fetch=fake)
            return r, None, fake
        except GH.GitHubError as exc:
            return None, str(exc), fake


def t_card_shows_the_real_title():
    r, err, fake = _plan("close", _issue())
    check("a card is planned", r is not None and err is None, err)
    shown = r.shows if r else ""
    check("the real title is on the card", "The real title from GitHub" in shown, shown)
    check("the model's made-up title is NOT on the card", "made up" not in shown, shown)
    check("exactly one GET was made to read it", [c["method"] for c in fake.calls] == ["GET"], fake.calls)
    check("the PATCH body is still only the state", r.body == {"state": "closed"}, r.body)


def t_reopen_uses_the_real_title_too():
    r, err, _ = _plan("reopen", _issue(state="closed"))
    check("reopen planned", r is not None, err)
    check("reopen card shows the real title", r is not None and "The real title from GitHub" in r.shows)
    check("reopen body is open", r is not None and r.body == {"state": "open"})


def t_a_pull_request_is_refused():
    r, err, _ = _plan("close", _issue(pull_request={"url": "x"}))
    check("no card for a pull request", r is None)
    check("the sentence says it is a pull request", err and "is a pull request" in err, err)


def t_no_op_changes_raise_no_card():
    r, err, _ = _plan("close", _issue(state="closed"))
    check("closing a closed issue raises no card", r is None and err and "already closed" in err, err)
    r, err, _ = _plan("reopen", _issue(state="open"))
    check("reopening an open issue raises no card", r is None and err and "already open" in err, err)


def t_read_failures_are_plain_and_raise_no_card():
    for status in (404, 403, 500):
        r, err, _ = _plan("close", (status, "{}"))
        check(f"a {status} read gives no card", r is None and err is not None, err)
        check(f"a {status} read says nothing was changed", err and "nothing was changed" in err, err)


def t_a_bad_action_is_still_refused_before_any_read():
    r, err, fake = _plan("delete", _issue())
    check("bad action refused", r is None and err is not None)
    check("and nothing was read", fake.calls == [], fake.calls)


def t_no_token_no_read():
    import jarvis_agent as A
    fake_calls = []
    was = GH._token
    GH._token = lambda: ""
    try:
        res = A._prepare_github_issue_state({"repo": REPO, "number": "2", "action": "close", "title": "x"})
    finally:
        GH._token = was
    check("no token answers 'connect GitHub' with no card", res[1] == "" and not fake_calls, repr(res)[:200])


def t_the_agent_uses_the_live_planner():
    import ast
    tree = ast.parse((HERE / "jarvis_agent.py").read_text(encoding="utf-8"))
    funcs = [n for n in ast.walk(tree)
             if isinstance(n, ast.FunctionDef) and n.name == "_prepare_github_issue_state"]
    used = {n.attr for f in funcs for n in ast.walk(f) if isinstance(n, ast.Attribute)}
    check("the agent has the issue-state prepare function", len(funcs) == 1, len(funcs))
    check("the agent calls live_issue_state_plan", "live_issue_state_plan" in used, used)
    check("and no longer the model-title planner", "plan_issue_state" not in used, used)


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("t_") and callable(fn):
            fn()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
