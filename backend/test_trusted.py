"""test_trusted.py - the plan card and trusted mode, wired up.

    python3 backend/test_trusted.py

`test_grants.py` proves the engine. This proves what was connected to it: the
plan card's words, one write per line, the "this is new" card when the job
grows or a target moves, the trusted window's sentences and bar, and both
driven through the REAL turn loop with a stand-in for GitHub and the model.
"""
from __future__ import annotations

import sys
import types
from datetime import timedelta

import test_web_search_grant as W  # the throwaway folders, gate and model
from test_web_search_grant import AG, DENIED, Gate, Model, check

import jarvis_trusted as T  # noqa: E402
import jarvis_grants as G  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_github as GH  # noqa: E402

REPO = "owner/scratch"
SHA = "a" * 40
STATE = {"fresh": True, "cards": (), "lockdown": False, "merge": (SHA, True)}
T.stream_fresh = lambda: STATE["fresh"]
T.pending_cards = lambda: STATE["cards"]
T.lockdown_on = lambda: STATE["lockdown"]
T._merge_state = lambda r: STATE["merge"]


def clean():
    STATE.update(fresh=True, cards=(), lockdown=False, merge=(SHA, True))
    T.STORE.clear()
    T._PLANS.clear()
    T._DONE.clear()
    T._ENDED.clear()
    T._OPENING.update(card=False, withdrawn=False)


def req(**kw):
    base = dict(repo=REPO, number="12", head_ref="", body={}, expected_sha="",
                file_path="", fix_stage="", open_stage="")
    base.update(kw)
    return types.SimpleNamespace(**base)


def comment(text="Looks good", number="12", repo=REPO):
    return ("github_comment", {"repo": repo, "number": number, "body": text},
            req(repo=repo, number=number, body={"body": text}))


def look(call, job="chat-1", tier="ask"):
    return T.consider(call[0], call[1], call[2], tier, job)


PLAN = {"job": "fix #12", "writes": [
    {"do": "prepare_fix", "repo": REPO, "number": 12},
    {"do": "edit_file", "repo": REPO, "number": 12, "files": ["a.py"]},
    {"do": "push_fix", "repo": REPO, "number": 12},
    {"do": "comment", "repo": REPO, "number": 12, "body": "Looks good"},
    {"do": "merge", "repo": REPO, "number": 12, "head_sha": SHA}]}


def approve(plan=PLAN, job="chat-1"):
    state, card = T.prepare_plan(plan, job)
    assert not state.get("problem"), state
    assert T.open_plan(state)
    return card


def t_the_card_names_every_write():
    clean()
    state, card = T.prepare_plan(PLAN, "chat-1")
    for words in ("Copy pull request #12", "Change the file a.py", "Push the new commits",
                  "Post a comment on #12", "Words: Looks good",
                  "Merging #12 asks again after the push"):
        check(f"the card says {words!r}", words in card, card)
    check("a merge after a push is not on the plan",
          not any(ln["kind"] == "merge" for ln in state["lines"]))
    for bad, why in (
            ({"writes": []}, "an empty list"),
            ({"writes": [{"do": "comment", "repo": REPO, "number": 1}]}, "no words"),
            ({"writes": [{"do": "force_push", "repo": REPO}]}, "a banned verb"),
            ({"writes": [{"do": "labels", "repo": REPO, "number": 1, "add": ["a"]},
                         {"do": "labels", "repo": "o/other", "number": 1, "add": ["a"]}]},
             "two repos"),
            ({"writes": [{"do": "labels", "repo": REPO, "number": 1, "add": ["a"]},
                         {"do": "labels", "repo": REPO, "number": 2, "add": ["a"]}]},
             "two pull requests")):
        check(f"refused with nobody asked: {why}",
              bool(T.prepare_plan(bad, "chat-1")[0].get("problem")))


def t_one_write_per_line():
    clean()
    approve()
    got = look(comment())
    check("the named comment runs with no card", got["run"], str(got))
    again = look(comment())
    check("a second time asks", not again["run"] and "second time" in again["new"], str(again))
    other = look(comment(text="Something else"))
    check("different words ask", not other["run"], str(other))
    check("a different chat is not covered", not look(comment(), job="chat-2")["run"])
    push = ("github_fix_and_push", {"stage": "push"}, req(fix_stage="push", head_ref="fix"))
    check("the named push runs", look(push)["run"])
    edit = ("github_fix_and_push", {"stage": "write", "path": "a.py"},
            req(fix_stage="write", file_path="a.py"))
    check("the named file change runs, twice",
          look(edit)["run"] and look(edit)["run"])
    test = ("github_fix_and_push", {"stage": "check"}, req(fix_stage="check"))
    got = look(test)
    check("running the checks always asks", not got["run"] and "NOT ON THE PLAN" in got["new"])


def t_growth_is_said_in_words():
    clean()
    approve()
    edit = ("github_fix_and_push", {"stage": "write"},
            req(fix_stage="write", file_path="b.py"))
    got = look(edit)
    check("a file the card did not name asks, and says which",
          not got["run"] and "b.py" in got["new"], str(got))
    after = look(comment())
    check("and the rest of that plan asks too", not after["run"] and after["new"], str(after))
    state, card = T.prepare_plan(
        {"job": "fix #12", "writes": PLAN["writes"]
         + [{"do": "edit_file", "repo": REPO, "number": 12, "files": ["b.py"]}]}, "chat-1")
    check("a new plan card can be approved for the rest", T.open_plan(state) is not None)
    clean()
    approve()
    state, card = T.prepare_plan(
        {"job": "more", "writes": PLAN["writes"]
         + [{"do": "labels", "repo": REPO, "number": 12, "add": ["bug"]}]}, "chat-1")
    check("a replacing card says what is new",
          "REPLACES" in card and "+ Add the label(s) bug on #12" in card, card)


def t_a_merge_that_moved_or_went_red_asks():
    plan = {"job": "merge", "writes": [
        {"do": "merge", "repo": REPO, "number": 12, "head_sha": SHA}]}
    merge = ("github_merge_pr", {"repo": REPO, "number": 12}, req(expected_sha=SHA))
    clean()
    approve(plan)
    check("a green merge at the named commit runs", look(merge)["run"])
    clean()
    approve(plan)
    STATE["merge"] = ("b" * 40, True)
    got = look(merge)
    check("a moved head asks and says so", not got["run"] and "new commits" in got["new"])
    clean()
    approve(plan)
    STATE["merge"] = (SHA, False)
    got = look(merge)
    check("a red check asks and says so", not got["run"] and "not passing" in got["new"])


def open_window(repo=REPO, answer=W.APPROVED):
    said = T.request_open(repo, gate_check=lambda *a: answer, start=lambda fn: fn())
    return said


def t_trusted_mode():
    clean()
    check("no repository: it asks which", "Which repository" in open_window(repo=""))
    open_window(answer=DENIED)
    check("a denied card opens nothing", not T.status()["on"])
    open_window()
    status = T.status()
    check("approved: on, with the bar's line",
          status["on"] and "Trusted until" in status["line"], str(status))
    check("a second ask says it is already on", "already on" in open_window())
    got = look(comment(), job="any-chat")
    check("a comment runs with no card, and says so",
          got["run"] and "trusted mode" in got["line"], str(got))
    T.did(got, True)
    check("it is counted", "1 GitHub action" in T.status()["line"])
    check("another repository asks", not look(comment(repo="o/other"))["run"])
    check("the fix flow's file write stays carded",
          not look(("github_fix_and_push", {"stage": "write"},
                    req(fix_stage="write", file_path="a.py")))["run"])
    STATE["cards"] = ("card-1",)
    check("a waiting card blocks it", not look(comment())["run"])
    STATE["cards"] = ()
    STATE["lockdown"] = True
    check("Lockdown outranks it", not look(comment())["run"])
    STATE["lockdown"] = False
    said = T.stop()
    check("off at once, with the list", "Trusted mode ended" in said and "#12" in said, said)
    check("and then it asks", not look(comment())["run"])
    open_window()
    STATE["fresh"] = False
    check("a stale stream does not run the write", not look(comment())["run"])
    STATE["fresh"] = True
    check("and the window is gone, not paused",
          not T.status()["on"] and "stale" in T.status()["ended"])
    open_window()
    T._window().__dict__["expires_at"] = T._now() - timedelta(seconds=1)
    check("after the hour it asks", not look(comment())["run"] and not T.status()["on"])


def t_the_sentences():
    clean()
    for said, name in (("go trusted for an hour", "trusted_on"),
                       ("trusted mode on", "trusted_on"),
                       ("go trusted for an hour on owner/scratch", "trusted_on"),
                       ("trusted mode off", "trusted_off"),
                       ("is trusted mode on", "trusted_status"),
                       ("how long has trusted mode got", "trusted_left")):
        got = Q._trusted(said)
        check(f"{said!r} is {name}", got is not None and got.name == name, str(got))
    check("a longer sentence is left to the model",
          Q._trusted("the page says go trusted for an hour") is None)


class Fake:
    """github_comment with no network: the real Request, a fake send."""

    def __init__(self):
        self.sent = []
        self.tool = AG.TOOLS["github_comment"]
        self.old = (self.tool.prepare, self.tool.execute)

    def __enter__(self):
        import jarvis_github as GH

        def prepare(args):
            r = GH.plan_comment(args)
            return r, GH.describe(r)

        def execute(args, state, **_):
            self.sent.append(args["body"])
            return {"ok": True}

        self.tool.prepare, self.tool.execute = prepare, execute
        return self

    def __exit__(self, *exc):
        self.tool.prepare, self.tool.execute = self.old


def turn(calls, gate, cid="chat-real-1", words="please comment on owner/scratch",
         answer="done"):
    out = []
    model = Model([calls, []], answer=answer)
    AG.run_local_turn(
        [{"role": "user", "content": words}], "m", ollama_url="http://127.0.0.1:11434",
        stream_out=out.append, post=model.post, gate_check=gate,
        enabled_tools={"github_comment"}, record_chain=lambda s: None,
        context_length=8192,
        request={"messages": [{"role": "user", "content": words, "provenance": "typed"}],
                 "conversation_id": cid})
    return b"".join(out).decode("utf-8", "replace"), model


def t_through_the_real_turn():
    clean()
    plan = {"job": "say two things", "writes": [
        {"do": "comment", "repo": REPO, "number": 12, "body": "one"},
        {"do": "comment", "repo": REPO, "number": 12, "body": "two"}]}
    check("the plan tool rides with a GitHub write tool",
          AG.PLAN_TOOL in AG.offered_tools({"github_comment"})
          and AG.PLAN_TOOL not in AG.offered_tools({"web_search"}))
    with Fake() as gh:
        gate = Gate()
        say = [("github_comment", {"repo": REPO, "number": 12, "body": b})
               for b in ("one", "two", "three")]
        _, model = turn([(AG.PLAN_TOOL, plan)] + say, gate)
        check("all three were sent", gh.sent == ["one", "two", "three"],
              str((gh.sent, [m["content"][:200] for m in model.all_told()])))
        check("two cards: the plan, and the one it did not name",
              gate.actions() == ["github_plan", "github_comment"], str(gate.actions()))
        last = str(gate.cards[-1]["detail"]) + gate.cards[-1]["prompt"]
        check("the extra card says it is new", "NOT ON THE PLAN" in last, last)
    clean()
    with Fake() as gh:
        gate = Gate(default=DENIED)
        turn([(AG.PLAN_TOOL, plan),
              ("github_comment", {"repo": REPO, "number": 12, "body": "one"})], gate)
        check("a denied plan grants nothing", not gh.sent
              and gate.actions() == ["github_plan", "github_comment"], str(gate.actions()))
    clean()
    with Fake() as gh:
        said, _ = turn([("github_comment", {"repo": REPO, "number": 12, "body": "no"})],
                       Gate(default=DENIED), answer="")
        check("a refused card with a silent model still gets an answer",
              not gh.sent and "You said no on the card" in said, said[-600:])
    clean()
    open_window()
    with Fake() as gh:
        gate = Gate()
        said, _ = turn([("github_comment", {"repo": REPO, "number": 12, "body": "hi"})], gate)
        check("in a trusted hour nothing is asked", gh.sent == ["hi"] and not gate.cards,
              str(gate.actions()))
        check("and the answer lists it", "trusted mode." in said, said[-600:])


def t_the_hour_does_not_send_private_words_or_merge_for_a_stranger():
    """Audit S2: mail read in the hour must not leave without a card, and a
    stranger's text must not get a merge through the window."""
    clean()
    open_window()
    got = T.consider(*comment(), "ask", "chat-1", mine=True)
    check("after reading something private, a comment asks",
          not got["run"] and "not GitHub" in got["new"], str(got))
    check("an ordinary comment still needs no card",
          T.consider(*comment(), "ask", "chat-1")["run"])
    merge = ("github_merge_pr", {"repo": REPO, "number": "12"},
             req(expected_sha=SHA))
    got = T.consider(*merge, "ask", "chat-1", outside=True, asked_merge=False)
    check("a merge the owner did not ask for, after outside text, asks",
          not got["run"] and "did not ask" in got["new"], str(got))
    check("a merge the owner asked for still runs",
          T.consider(*merge, "ask", "chat-1", outside=True, asked_merge=True)["run"])
    for words, number, want in (("merge #12 please", "12", True),
                                ("merge 13", "12", False),
                                ("merge all the green ones", "12", True),
                                ("what is new on pull request 12?", "12", False),
                                ("do not merge it, what did they say on 12?", "12", False),
                                ("should i merge 12?", "12", False),
                                ("what does the comment on 12 say about the merge?", "12", False),
                                ("can you merge 12?", "12", True),
                                ("ok, merge pull request 12", "12", True)):
        watch = types.SimpleNamespace(newest_own_words=words)
        check(f"asked to merge {number!r}: {words!r} -> {want}",
              AG._asked_to_merge(watch, {"number": number}) is want)


def t_a_mail_read_makes_the_hour_ask_through_the_real_turn():
    clean()
    open_window()
    with Fake() as gh:
        gate = Gate()
        AG._PRIVATE_CHATS.add("chat-real-1")
        try:
            turn([("github_comment", {"repo": REPO, "number": 12, "body": "secret"})], gate)
        finally:
            AG._PRIVATE_CHATS.discard("chat-real-1")
        check("a chat that read private things asks before commenting",
              gate.actions() == ["github_comment"], str(gate.actions()))


def t_history_this_process_did_not_run_counts_as_private():
    """A turn answered elsewhere, or no chat id, may have shown private words."""
    AG._MET_CHATS.clear()
    AG._PRIVATE_CHATS.clear()

    def watch(cid, *said):
        msgs = []
        for i, words in enumerate(said):
            if i:
                msgs.append({"role": "assistant", "content": "ok"})
            msgs.append({"role": "user", "content": words, "provenance": "typed"})
        req = {"messages": msgs, "conversation_id": cid} if cid else {"messages": msgs}
        return AG._TurnWatch(msgs, req, tainted=False)

    check("a new chat is not private", not AG._private_chat(watch("c1", "hello")))
    check("the next turn run here is not either",
          not AG._private_chat(watch("c1", "hello", "and again")))
    check("a turn answered somewhere else makes it private",
          AG._private_chat(watch("c1", "hello", "and again", "what is in my mail", "comment")))
    check("a chat first met part way is private",
          AG._private_chat(watch("c2", "one", "two")))
    check("no chat id with earlier turns is private",
          AG._private_chat(watch("", "one", "two")))
    AG._MET_CHATS.clear()
    AG._PRIVATE_CHATS.clear()


def t_no_window_creates_a_repository():
    make = ("github_create_repo", {"name": "newthing"}, req(repo="", number=""))
    clean()
    open_window()
    got = look(make)
    check("trusted mode never creates a repository", not got["run"], str(got))
    check("the trusted card says it asks by itself",
          "Creating a repository always asks by itself" in T.OPEN_CARD
          and "empty repo" not in T.OPEN_CARD)
    clean()
    state, card = T.prepare_plan(
        {"job": "new project", "writes": [
            {"do": "create_repo", "repo": "newthing"},
            {"do": "comment", "repo": REPO, "number": 12, "body": "Looks good"}]},
        "chat-1")
    check("a plan leaves it off, and says so",
          "Creating a repository always asks on its own card." in card
          and [ln["kind"] for ln in state["lines"]] == ["comment"], card)
    T.open_plan(state)
    got = look(make)
    check("and under a plan it still asks", not got["run"] and got["new"], str(got))
    only = T.prepare_plan({"writes": [{"do": "create_repo", "repo": "x"}]}, "chat-1")[0]
    check("a plan of nothing else asks nobody",
          "Creating a repository" in str(only.get("problem")), str(only))
    live = T.STORE.open_trusted("w", {"github_comment"}, [G.Target(REPO)], T._now(),
                                seconds=60, owner_approved=True)
    decision = G.consult(live, "github_create_repo", {"repo": "me/x"}, T._now(),
                         stream_fresh=True)
    check("the engine itself cards it", decision.outcome == "card", str(decision))


def t_a_password_or_key_warning_means_a_card():
    for name, opened in (("a plan", approve), ("trusted mode", open_window)):
        clean()
        opened()
        got = T.consider(*comment(), "ask", "chat-1", secret=True)
        check(f"{name} does not cover a write when the warning is set",
              not got["run"] and "password or key" in got["new"], str(got))
        check(f"{name}: and nothing was used up", look(comment())["run"])
    clean()
    open_window()
    old = AG._TurnWatch.__init__

    def init(self, *a, **k):
        old(self, *a, **k)
        self.secrets.append("GitHub token")

    AG._TurnWatch.__init__ = init
    try:
        with Fake():
            gate = Gate()
            turn([("github_comment", {"repo": REPO, "number": 12, "body": "hi"})], gate)
    finally:
        AG._TurnWatch.__init__ = old
    check("through the real turn: the warning raises a card",
          gate.actions() == ["github_comment"], str(gate.actions()))


def t_stopping_ends_the_plan():
    import jarvis_stop_all as SA
    for name, stop in (("trusted mode off", T.stop),
                       ("stop everything", lambda: SA.stop_all("test")["message"])):
        clean()
        approve()
        said = stop()
        check(f"{name} says the plan is ended", "GitHub plan you approved" in said, said)
        got = look(comment())
        check(f"{name}: the plan no longer covers", not got["run"]
              and "no longer stands" in got["new"], str(got))
        clean()
        state, _ = T.prepare_plan(PLAN, "chat-1")
        stop()
        check(f"{name}: a plan card still waiting is withdrawn",
              T.open_plan(state) is None)


def t_plan_writes_are_listed():
    clean()
    with Fake():
        said, _ = turn([(AG.PLAN_TOOL, {"job": "say it", "writes": [
            {"do": "comment", "repo": REPO, "number": 12, "body": "one"}]}),
            ("github_comment", {"repo": REPO, "number": 12, "body": "one"})], Gate())
    check("the answer lists what the plan covered",
          "Post a comment on #12 in owner/scratch - on the plan you approved." in said,
          said[-600:])
    clean()
    approve()
    got = look(comment())
    check("a failed one is listed as failed",
          T.did(got, False).startswith("Tried, and it did not work: Post a comment"))
    check("and is not counted as trusted mode's", not T._DONE)


def opening(title="Fix it", body="Why", **more):
    sent = {"title": title, "body": body}
    return ("github_open_pr", {"stage": "open", "repo": REPO, "branch": "b", **sent},
            req(number="", head_ref="b", open_stage="open", pr_title=title,
                pr_body=body, body=sent, **more))


def one_line(**line):
    clean()
    return approve({"job": "one", "writes": [dict(line, repo=REPO)]})


def t_open_pr_needs_its_words():
    card = one_line(do="open_pr", branch="b", title="Fix it", body="Why")
    check("the card shows the title and the body",
          "Title: Fix it" in card and "Words: Why" in card, card)
    check("the pull request it showed opens with no card", look(opening())["run"])
    for name, call in (("another title", opening(title="Other")),
                       ("another body", opening(body="Other")),
                       ("words moved", opening(title="Fix", body="it Why"))):
        one_line(do="open_pr", branch="b", title="Fix it", body="Why")
        check(f"{name} asks", not look(call)["run"])
    check("a line with no words is refused", bool(T.prepare_plan(
        {"writes": [{"do": "open_pr", "repo": REPO, "branch": "b"}]},
        "chat-1")[0].get("problem")))
    one_line(do="open_pr", branch="b", title="Fix it")
    check("a body the card did not show asks", not look(opening())["run"])


def t_labels_close_and_push_say_what():
    card = one_line(do="labels", number=12, add=["bug"], remove=["wip"])
    check("labels: which ones", "Add the label(s) bug and remove the label(s) wip on #12"
          in card, card)
    labels = lambda add: ("github_issue_labels", {"add": add, "remove": ["wip"]},
                          req(label_add=tuple(add), label_remove=("wip",)))
    check("other labels ask", not look(labels(["urgent"]))["run"])
    one_line(do="labels", number=12, add=["bug"], remove=["wip"])
    check("the named labels run", look(labels(["bug"]))["run"])
    for do, tool, field, yes, no, words in (
            ("issue_state", "github_issue_state", "issue_state", "closed", "open",
             "Close issue #12"),
            ("workflow", "github_workflow", "workflow_op", "cancel", "rerun_failed",
             "Cancel run #12")):
        action = "close" if do == "issue_state" else "cancel"
        card = one_line(do=do, number=12, action=action)
        check(f"{do}: which way", words in card, card)
        check(f"{do}: the other way asks",
              not look((tool, {}, req(**{field: no})))["run"])
        one_line(do=do, number=12, action=action)
        check(f"{do}: the named way runs", look((tool, {}, req(**{field: yes})))["run"])
    for do in ("labels", "issue_state", "workflow"):
        got = T.prepare_plan({"writes": [{"do": do, "repo": REPO, "number": 12}]}, "c")[0]
        check(f"a bare {do} line is refused", bool(got.get("problem")), str(got))
    card = approve()
    check("a push says what changes",
          "Push the new commits made to a.py to pull request #12" in card, card)


def t_after_a_new_branch_the_next_step_is_said():
    words = GH._next_step(REPO, "", "my-branch")
    check("a new branch is pushed with github_open_pr, and no other PR is read",
          "github_open_pr" in words and "my-branch" in words
          and "other pull request" in words, words)


def t_the_tables():
    gate = W.GATE
    check("the gate imports", gate is not None)
    for name in ("github_plan", "github_trusted_mode"):
        check(f"{name} has a risk row", name in gate._RISK)
        check(f"{name}: a denial writes no rule", name in gate._NO_RULE_FROM_DENIAL)
        check(f"{name} ships at ask", AG._tier_of(name) == "ask")
    import jarvis_owner_check as OC
    check("trusted mode is always checked", "github_trusted_mode" in OC.PC_ONLY_ACTIONS)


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
