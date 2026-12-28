"""test_github_setup.py - your main project, "set up GitHub" as one flow, and
the GitHub settings rows both apps draw (the owner, 2026-12-26: "build all of
the above").

    python3 backend/test_github_setup.py

Stand-ins for GitHub and the approval card, a throwaway settings folder.
"""
from __future__ import annotations

import json
import os
import sys

import test_web_search_grant as W  # the throwaway folders and check()
from test_web_search_grant import check

import jarvis_github as GH  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_trusted as T  # noqa: E402
import jarvis_asks_first as AF  # noqa: E402
import jarvis_connect_account as C  # noqa: E402

TOKEN = "ghp_setuptoken_0001"


def clean():
    try:
        os.remove(GH.prefs_path())
    except OSError:
        pass
    GH._SETUP_DUE[0] = 0.0
    T._ASKING.clear()


def t_main_project():
    clean()
    check("nothing saved: Atlas's own, as before", GH.main_repo() == GH.OWN_REPO)
    GH.save_account_login("someone-else")
    check("another account: ask, never assume Atlas's", GH.main_repo() == "")
    check("'my repo' is then not filled in", GH.repo_from_words("my repo") == "")
    check("Atlas by name is still Atlas", GH.repo_from_words("epic jarvis") == GH.OWN_REPO)
    GH.save_account_login(GH.OWN_REPO.split("/")[0])
    check("the owner's account: Atlas's own", GH.main_repo() == GH.OWN_REPO)
    old = GH._token
    GH._token = lambda: ""
    try:
        code, out = GH.set_main_repo("https://github.com/Octo/Blog.git")
    finally:
        GH._token = old
    check("a github.com address is read", code == 200 and out["main_repo"] == "Octo/Blog",
          str(out))
    check("'my repo' and 'my main project' mean it",
          GH.repo_from_words("show my open prs") == "Octo/Blog"
          and GH.repo_from_words("my main project") == "Octo/Blog")
    check("a repo named in full is never replaced",
          GH.repo_from_words("the prs on a/b") == "")
    check("forgetting it", GH.set_main_repo("")[0] == 200
          and GH.chosen_main_repo() == "")
    for bad in ("kitchen", "a/b/c", "a/..", "../x"):
        check(f"{bad!r} is refused", GH.set_main_repo(bad)[0] == 400)

    def missing(method, url, *, headers=None, body=None, timeout=None):
        return 404, json.dumps({"message": "Not Found"})

    def found(method, url, *, headers=None, body=None, timeout=None):
        return 200, json.dumps({"full_name": "Octo/Blog"})
    old = GH._token
    GH._token = lambda: TOKEN
    try:
        code, out = GH.set_main_repo("octo/nothing", fetch=missing)
        check("a project the token cannot open is not saved",
              code == 404 and GH.chosen_main_repo() == "", str(out))
        code, out = GH.set_main_repo("octo/blog", fetch=found)
        check("GitHub's own spelling is saved",
              code == 200 and GH.chosen_main_repo() == "Octo/Blog", str(out))
    finally:
        GH._token = old


def t_sentences_and_reads():
    clean()
    for said, value in (("my main project is octo/blog", "octo/blog"),
                        ("use octo/blog as my main repo", "octo/blog"),
                        ("set my main github project to octo/blog", "octo/blog"),
                        ("forget my main repo", "")):
        got = Q.match(said)
        check(f"{said!r}", got is not None and got.name == "github_main"
              and got.f.get("set") == value, str(got))
    check("a project that is not a repository stays elsewhere",
          getattr(Q.match("my main project is the kitchen remodel"), "name", "")
          != "github_main")
    old = (GH.connected, Q._github_reads_are_free)
    GH.connected, Q._github_reads_are_free = (lambda: True), (lambda: True)
    try:
        got = Q.match("show my pull requests in octo/blog")
        check("another project named: not answered from your own",
              got is None or got.name != "github_own_read", str(got))
        got = Q.match("show my pull requests")
        check("'my pull requests' is a quick read", got is not None
              and got.name == "github_own_read", str(got))
        GH.save_account_login("someone-else")
        said = Q._run_github_own_read(dict(got.f)).reply
        check("with no main project it asks which", "my main project is" in said, said)
    finally:
        GH.connected, Q._github_reads_are_free = old


def t_set_up_github_is_one_flow():
    clean()
    for said in ("set up github", "help me set up github", "set github up"):
        got = Q.match(said)
        check(f"{said!r} is the whole flow", got is not None
              and got.f.get("setup") is True, str(got))
    check("the token alone keeps the plain card",
          not Q.match("set up my github token").f.get("setup"))
    raised = []
    asked = []
    old = (GH.connected, C.raise_card, AF.request_tool_enable)
    GH.connected = lambda: False
    C.raise_card = lambda sid, why: raised.append(sid) or {}
    AF.request_tool_enable = lambda body, **kw: asked.append(body) or (
        202, {"ok": True})
    try:
        said = Q._run_connect({"ask": "card", "service": "github", "setup": True}).reply
        check("not connected: the token card, and how to make one",
              raised == ["github"] and C.GITHUB_TOKEN_LINK in said, said)
        step = GH.offer_tools_after_setup()
        check("when the token saves, the tools card follows",
              asked == [{"tool": AF.GITHUB_TOOLS_GROUP, "enabled": True}]
              and "card is up" in step, step)
        check("only once", GH.offer_tools_after_setup() == "")
        GH.expect_setup()
        GH._SETUP_DUE[0] -= 901
        check("not after a quarter of an hour", GH.offer_tools_after_setup() == ""
              and len(asked) == 1)
        GH.connected = lambda: True
        said = Q._run_connect({"ask": "card", "service": "github", "setup": True}).reply
        check("connected: says where it stands",
              "Connected: yes" in said and "main project" in said
              and len(raised) == 1, said)
    finally:
        GH.connected, C.raise_card, AF.request_tool_enable = old


def t_settings_rows():
    clean()
    view = AF.github_prefs_view(here=False)
    ids = [r["id"] for r in view["rows"]]
    check("three rows", ids == ["github_pref:explain", "github_pref:job_card",
                                "github_pref:skip_low_risk"], str(ids))
    check("from the phone a shortcut cannot be turned on",
          not view["rows"][1]["can_turn_on"] and view["rows"][0]["can_turn_on"])
    GH.save_auto_merge("o/n", True)
    view = AF.github_prefs_view(here=True)
    check("a merging project has its own row",
          view["rows"][-1]["id"] == "github_pref:auto_merge:o/n")

    def send(tool, enabled, here=True):
        return AF.request_tool_enable({"tool": tool, "enabled": enabled}, here=here)
    code, _ = send("github_pref:auto_merge:o/n", False, here=False)
    check("off from the phone", code == 200 and GH.auto_merge_repos() == ())
    code, _ = send("github_pref:job_card", True, here=False)
    check("on from the phone is refused", code == 403 and not GH.switch_on("job_card"))
    code, _ = send("github_pref:explain", False, here=False)
    check("the plain words from the phone",
          code == 200 and GH.explain_level() == "experienced")
    code, _ = send("github_pref:nonsense", False)
    check("an unknown row", code == 403)
    real = T.request_loosen
    calls = []

    def fake(name, on, repo="", **kw):
        calls.append((name, on, repo))
        if on:
            T._ASKING[name] = {"withdrawn": False}
        return "I have put a card on your PC."
    T.request_loosen = fake
    try:
        code, out = send("github_pref:job_card", True)
        check("on from the PC: one card, waiting", code == 202 and out["waiting"]
              and calls == [("job_card", True, "")], str((code, calls)))
        rows = out["tools"]["github_prefs"]["rows"]
        check("the row shows it waiting", rows[1]["waiting"], str(rows[1]))
    finally:
        T.request_loosen = real
        T._ASKING.clear()


if __name__ == "__main__":
    W.reset()
    for test in [v for k, v in list(globals().items()) if k.startswith("t_")]:
        print(f"\n--- {test.__name__} ---")
        try:
            test()
        except Exception:  # noqa: BLE001
            W.traceback.print_exc()
            check(f"{test.__name__} raised", False)
    print(f"\n{len(W.PASSED)} passed, {len(W.FAILED)} failed")
    for name in W.FAILED:
        print("failed:", name)
    sys.exit(1 if W.FAILED else 0)
