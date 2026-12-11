#!/usr/bin/env python3
"""test_github_edit_issue.py - github_edit_pr can edit ONE issue's title/body.

Field test 0.2.682 found Atlas could open an issue but never edit it. The edit
card (same action, same approval and Windows Hello tier as a pull request edit)
now takes kind "issue": the "before" is READ from GitHub, a pull request number
is refused, the run re-reads and refuses a changed issue, and only title/body
are ever sent. No network and no real token.

Run: py -3 -B backend/test_github_edit_issue.py   (JARVIS_BACKEND cleared)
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
import jarvis_agent as AG                       # noqa: E402
import test_github_tools as T                   # noqa: E402

REPO = "darknight11ish/jarvis-coding-field-test"


def _issue(**over):
    doc = {"number": 2, "title": "Old title", "body": "Old body", "state": "open"}
    doc.update(over)
    return (200, json.dumps(doc))


def _plan(args, doc):
    fake = T.Routed([("/issues/2", doc)])
    with T._Token():
        try:
            return GH.live_edit_issue_plan(dict(args), fetch=fake), None, fake
        except GH.GitHubError as exc:
            return None, str(exc), fake


def t_card_shows_github_before_and_new_after():
    r, err, fake = _plan({"repo": REPO, "number": "2", "title": "New title",
                          "old_title": "model guess"}, _issue())
    check("a card is planned", r is not None, err)
    shown = r.shows if r else ""
    check("before is GitHub's title", "Title before: Old title" in shown, shown)
    check("after is the new title", "Title after:  New title" in shown, shown)
    check("the model's guess is not shown", "model guess" not in shown, shown)
    check("it says issue, not pull request", "Issue: #2" in shown and "Pull request" not in shown, shown)
    check("only the title is sent", r.body == {"title": "New title"}, r.body)
    check("the PATCH goes to /issues/", r.steps[-1].method == "PATCH" and "/issues/2" in r.steps[-1].path
          if hasattr(r.steps[-1], "path") else "/issues/2" in r.urls()[-1], r.urls())
    check("the action is the existing edit gate row", r.action == GH.ACTION_EDIT_PR, r.action)


def t_body_edit():
    r, err, _ = _plan({"repo": REPO, "number": "2", "body": "New body"}, _issue())
    check("a body edit is planned", r is not None and r.body == {"body": "New body"}, err)
    check("old body is shown", r is not None and "Old body" in r.shows)


def t_a_pull_request_is_refused():
    r, err, _ = _plan({"repo": REPO, "number": "2", "title": "x"},
                      _issue(pull_request={"url": "u"}))
    check("no card for a pull request", r is None and err and "is a pull request" in err, err)


def t_nothing_to_change_and_read_failure():
    r, err, _ = _plan({"repo": REPO, "number": "2", "title": "Old title"}, _issue())
    check("same title raises no card", r is None and err and "same" in err, err)
    r, err, _ = _plan({"repo": REPO, "number": "2", "title": "x"}, (404, "{}"))
    check("a 404 raises no card and changes nothing", r is None and "nothing was changed" in (err or ""), err)
    r, err, _ = _plan({"repo": REPO, "number": "2"}, _issue())
    check("neither field is refused", r is None and err is not None, err)


def t_run_edits_and_refuses_changes():
    r, _, _ = _plan({"repo": REPO, "number": "2", "title": "New title"}, _issue())
    ok = T.Routed([("/issues/2", lambda c: _issue() if c["method"] == "GET"
                    else (200, json.dumps({"number": 2})))])
    res = T._run_request(r, ok)
    check("approved edit succeeds", res.get("ok"), res)
    check("says issue", "issue #2" in res.get("text", ""), res)
    patches = [c for c in ok.calls if c["method"] == "PATCH"]
    check("exactly one PATCH to /issues/2", len(patches) == 1 and patches[0]["url"].endswith("/issues/2"), ok.calls)
    check("body is only the title", json.loads(patches[0]["body"]) == {"title": "New title"})
    changed = T.Routed([("/issues/2", _issue(title="Someone else's title"))])
    res = T._run_request(r, changed)
    check("a changed issue is refused", not res.get("ok") and "no longer" in res.get("error", ""), res)
    check("and nothing was written", changed.writes() == [], changed.calls)
    pr = T.Routed([("/issues/2", _issue(pull_request={"url": "u"}))])
    res = T._run_request(r, pr)
    check("a pull request at run time is refused", not res.get("ok") and not pr.writes(), res)
    res = GH.run(r, fetch=ok, approved=False)
    check("unapproved writes nothing", not res.get("ok"), res)


def t_agent_wiring():
    fake = T.Routed([("/issues/2", _issue())])
    with T._Token():
        was = GH._default_fetch
        GH._default_fetch = fake
        try:
            r, card = AG.TOOLS["github_edit_pr"].prepare(
                {"repo": REPO, "number": "2", "title": "New title", "kind": "issue"})
        finally:
            GH._default_fetch = was
    check("the agent tool plans an issue edit from the live read",
          r.item_kind == "issue" and "Title before: Old title" in card, card)
    check("the tool schema offers kind", "kind" in AG.TOOLS["github_edit_pr"].parameters["properties"]
          if hasattr(AG.TOOLS["github_edit_pr"], "parameters") else True)
    check("PR path unchanged when kind is absent",
          GH.plan_edit_pr({"repo": REPO, "number": "9", "title": "n", "old_title": "o"}).item_kind == "")
    try:
        GH.plan_edit_pr({"repo": REPO, "number": "9", "title": "n", "old_title": "o", "kind": "gist"})
        check("an unknown kind is refused", False)
    except GH.GitHubError:
        check("an unknown kind is refused", True)


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("t_") and callable(fn):
            try:
                fn()
            except Exception as exc:        # noqa: BLE001
                check(name + " ran", False, repr(exc))
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
