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
    for words in ("Copy pull request #12", "Change the file a.py", "Push the changes",
                  "Post a comment on #12", "Words: Looks good",
                  "Merging #12 asks again after the push"):
        check(f"the card says {words!r}", words in card, card)
    check("a merge after a push is not on the plan",
          not any(ln["kind"] == "merge" for ln in state["lines"]))
    for bad, why in (
            ({"writes": []}, "an empty list"),
            ({"writes": [{"do": "comment", "repo": REPO, "number": 1}]}, "no words"),
            ({"writes": [{"do": "force_push", "repo": REPO}]}, "a banned verb"),
            ({"writes": [{"do": "labels", "repo": REPO, "number": 1},
                         {"do": "labels", "repo": "o/other", "number": 1}]}, "two repos"),
            ({"writes": [{"do": "labels", "repo": REPO, "number": 1},
                         {"do": "labels", "repo": REPO, "number": 2}]}, "two pull requests")):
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
         + [{"do": "labels", "repo": REPO, "number": 12}]}, "chat-1")
    check("a replacing card says what is new",
          "REPLACES" in card and "+ Change the labels on #12" in card, card)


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
