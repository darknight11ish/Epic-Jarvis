"""Plain words for GitHub (the owner, 2026-12-26): "assume that a user who
uses Atlas may not have any experience with GitHub even though they want to do
projects", without annoying people who do.

No network and no token: every request is built by jarvis_github's own planners.

    python3 test_github_plain.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

from _where import BACKEND  # noqa: F401 - puts the backend on sys.path

_TMP = tempfile.mkdtemp(prefix="gh-plain-")
os.environ["JARVIS_GITHUB_TOKEN"] = "not-a-real-token"

import jarvis_github as GH  # noqa: E402
import jarvis_task_control as TC  # noqa: E402

GH.prefs_path = lambda: str(Path(_TMP) / GH.PREFS_NAME)

PASSED = FAILED = 0


def check(label: str, ok: bool, detail: object = "") -> None:
    global PASSED, FAILED
    if ok:
        PASSED += 1
    else:
        FAILED += 1
        print(f"FAIL  {label}  {str(detail)[:400]}")


def _cards() -> dict:
    sha = "a" * 40
    return {
        "comment": GH.plan_comment({"repo": "me/app", "number": "4", "body": "hi"}),
        "issue": GH.plan_open_issue({"repo": "me/app", "title": "Bug", "body": "x"}),
        "rerun": GH.plan_rerun({"repo": "me/app", "run_id": "9"}),
        "create": GH.plan_create_repo({"name": "recipe-box"}),
        "merge": GH.plan_merge_pr({"repo": "me/app", "number": "5", "head_sha": sha,
                                   "title": "Fix", "base_ref": "main"}),
        "labels": GH.plan_issue_labels({"repo": "me/app", "number": "4",
                                        "add": ["bug"]}),
        "review": GH.plan_pr_review({"repo": "me/app", "number": "5",
                                     "event": "COMMENT", "body": "ok"}),
    }


def t_a_beginner_card_starts_in_plain_words_and_keeps_everything_else():
    cards = _cards()
    for name, request in cards.items():
        card = GH.describe(request)
        full = GH._describe_card(request)
        check(f"{name}: starts in plain words", card.startswith("IN PLAIN WORDS: "), card[:80])
        check(f"{name}: says what a no does", "If you say no: nothing happens." in card, card)
        check(f"{name}: says whether it can be undone", "Can it be undone?" in card, card)
        check(f"{name}: the whole card is still there, word for word",
              card.endswith(full), card[-200:])
        check(f"{name}: still fits one card", len(card) <= GH.MAX_CARD_LENGTH, len(card))


def t_an_experienced_owner_gets_the_card_as_it_was():
    code, out = GH.set_explain_level("experienced")
    check("saving experienced works", code == 200 and out.get("ok"), out)
    for name, request in _cards().items():
        check(f"{name}: no plain block", GH.describe(request) == GH._describe_card(request))
    code, out = GH.set_explain_level("beginner")
    check("back to beginner", code == 200 and GH.explain_level() == "beginner", out)


def t_a_missing_or_damaged_choice_explains():
    path = Path(GH.prefs_path())
    path.write_text("{not json", encoding="utf-8")
    check("damaged file reads as beginner", GH.explain_level() == "beginner")
    path.write_text(json.dumps({"explain": "none"}), encoding="utf-8")
    check("unknown value reads as beginner", GH.explain_level() == "beginner")
    path.unlink()
    code, _ = GH.set_explain_level("loud")
    check("an unknown level is refused", code == 400)


def t_a_long_card_is_never_refused_because_of_the_plain_block():
    request = GH.plan_comment({"repo": "me/app", "number": "4", "body": "x"})
    saved = GH.MAX_CARD_LENGTH
    try:
        GH.MAX_CARD_LENGTH = len(GH._describe_card(request)) + 10
        check("no room: the card is shown without the block",
              GH.describe(request) == GH._describe_card(request))
    finally:
        GH.MAX_CARD_LENGTH = saved


def t_results_link_to_what_they_did():
    comment = GH.plan_comment({"repo": "me/app", "number": "4", "body": "hi"})
    url = "https://github.com/me/app/issues/4#issuecomment-1"
    said = GH._said(comment, [(201, json.dumps({"html_url": url}))])
    check("a posted comment says where it is", url in said, said)
    bad = GH._said(comment, [(201, json.dumps({"html_url": "https://evil.example/x"}))])
    check("only a github.com address is repeated", "evil.example" not in bad, bad)
    rerun = GH.plan_rerun({"repo": "me/app", "run_id": "9"})
    said = GH._said(rerun, [(201, "{}")])
    check("a re-run says where to watch it",
          "https://github.com/me/app/actions/runs/9" in said, said)


def t_a_403_says_whether_it_is_the_token_or_too_many_requests():
    token = GH._plain_failure(403, body=json.dumps(
        {"message": "Resource not accessible by personal access token"}))
    check("a permission refusal names the token", "not allowed to do this" in token
          and "connect GitHub" in token, token)
    rate = GH._plain_failure(403, body=json.dumps(
        {"message": "API rate limit exceeded for 1.2.3.4."}))
    check("a rate limit says wait", rate.startswith("Too many requests"), rate)
    plain = GH._plain_failure(403)
    check("with no message both causes are still named",
          "Either the token" in plain, plain)


def t_long_jobs_say_which_stage_they_are_in():
    for tool, stage, words in (
            ("github_fix_and_push", "prepare", "copying pull request #5"),
            ("github_fix_and_push", "check", "running the tests for pull request #5"),
            ("github_fix_and_push", "push", "sending the fix for pull request #5"),
            ("github_open_pr", "check", "running the tests on the new copy"),
            ("github_open_pr", "open", "opening a pull request")):
        got = TC.tool_task(tool, {"stage": stage, "number": "5"})
        check(f"{tool}/{stage}", words in got, got)
    check("an unknown stage is not shown", "zzz" not in TC.tool_task(
        "github_fix_and_push", {"stage": "zzz", "number": "5"}))


def t_getting_started_is_said_plainly():
    import jarvis_connect_account as C
    import jarvis_quick as Q
    hint = " ".join(f.hint for f in C.SERVICES["github"].fields)
    check("the connect card gives the pre-filled token page",
          C.GITHUB_TOKEN_LINK in hint, hint[:200])
    got = Q.match("how do I get a github token")
    check("a GitHub token question is a GitHub answer",
          got is not None and got.name == "adding_key_howto"
          and got.f.get("service") == "github", got)
    reply = Q._run_adding_howto("adding_key_howto", "github").reply
    check("... with the link and the next step", C.GITHUB_TOKEN_LINK in reply
          and "connect my GitHub" in reply, reply)
    other = Q.match("how do I get an api key")
    check("other keys keep their own answer",
          other is not None and not other.f.get("service"), other)
    for phrase, level in (("I know GitHub already", "experienced"),
                          ("stop explaining GitHub", "experienced"),
                          ("set github explanations to experienced", "experienced"),
                          ("I'm new to GitHub", "beginner"),
                          ("explain GitHub simply", "beginner")):
        got = Q.match(phrase)
        check(f"{phrase!r} -> {level}", got is not None and got.name == "settings_choice"
              and got.f.get("key") == "github_explain"
              and got.f.get("value") == level, got)


def main() -> int:
    for name, fn in sorted(globals().items()):
        if name.startswith("t_") and callable(fn):
            fn()
    print(f"\n{PASSED} passed, {FAILED} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
