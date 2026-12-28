"""test_github_loosen.py - the three optional GitHub loosenings (the owner,
2026-12-26: "All three, off to start"): one card for a whole job, no cards for
low-risk steps, and merging by itself for chosen projects.

    python3 backend/test_github_loosen.py

Stand-ins for GitHub and the model, a throwaway settings folder, and the real
turn loop for the job card.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import timedelta

import test_web_search_grant as W  # the throwaway folders, gate and model
from test_web_search_grant import AG, DENIED, Gate, Model, check

import jarvis_trusted as T  # noqa: E402
import jarvis_github as GH  # noqa: E402
import jarvis_pr_worker as PW  # noqa: E402
import jarvis_quick as Q  # noqa: E402

REPO = "owner/scratch"
STATE = {"fresh": True, "lockdown": False}
T.stream_fresh = lambda: STATE["fresh"]
T.lockdown_on = lambda: STATE["lockdown"]
T.pending_cards = lambda: ()


def clean(**switches):
    STATE.update(fresh=True, lockdown=False)
    try:
        os.remove(GH.prefs_path())
    except OSError:
        pass
    T.STORE.clear()
    T._PLANS.clear()
    T._JOBS.clear()
    T._ASKING.clear()
    PW._AUTO_SAID.clear()
    PW._AUTO_NEXT[0] = 0.0
    PW.take_news()
    for name, on in switches.items():
        GH.save_switch(name, on)


def req(**kw):
    base = dict(action="x", what="x", repo=REPO, number="12", head_ref="", body={})
    base.update(kw)
    return GH.Request(**base)


def look(name, args, request, job="chat-1", tier="ask", **kw):
    return T.consider(name, args, request, tier, job, **kw)


RERUN = ("github_rerun_workflow", {"repo": REPO, "pr": 12}, req())
MERGE = ("github_merge_pr", {"repo": REPO, "number": 12}, req(expected_sha="a" * 40))


def draft_pr(draft=True, number="", **kw):
    return ("github_open_pr", {"repo": REPO, "stage": "open", "draft": draft},
            req(number=number, open_stage="open", head_ref="atlas/fix",
                body={"draft": draft}, **kw))


def t_off_until_turned_on():
    clean()
    check("all off to start", not GH.switch_on("job_card")
          and not GH.switch_on("skip_low_risk") and GH.auto_merge_repos() == ())
    with open(GH.prefs_path(), "w") as fh:
        fh.write('{"job_card": "yes", "skip_low_risk": 1, "auto_merge": "x/y"}')
    check("only a real true turns a switch on", not GH.switch_on("job_card")
          and not GH.switch_on("skip_low_risk") and GH.auto_merge_repos() == ())
    with open(GH.prefs_path(), "w") as fh:
        fh.write("not json")
    check("a damaged file means off", not GH.switch_on("job_card"))
    clean()
    GH.set_explain_level("experienced")
    GH.save_switch("job_card", True)
    check("the explanation level and a switch keep each other",
          GH.explain_level() == "experienced" and GH.switch_on("job_card"))


def ask(name, on=True, answer=W.APPROVED, repo="", here=True):
    cards = []

    def gate(action, detail, prompt):
        cards.append((action, detail, prompt))
        return answer
    said = T.request_loosen(name, on, repo, gate_check=gate, here=here,
                            start=lambda fn: fn())
    return said, cards


def t_turning_on_is_one_card_and_off_is_instant():
    for name in ("job_card", "skip_low_risk"):
        clean()
        said, cards = ask(name)
        check(f"{name}: one settings card, then on",
              len(cards) == 1 and cards[0][0] == "change_own_config"
              and GH.switch_on(name), str((said, cards)))
        check(f"{name}: a second ask says it is on", "Already on" in ask(name)[0])
        said, cards = ask(name, on=False)
        check(f"{name}: off at once, no card", not cards and not GH.switch_on(name), said)
        clean()
        ask(name, answer=DENIED)
        check(f"{name}: a no leaves it off", not GH.switch_on(name))
        said, cards = ask(name, here=False)
        check(f"{name}: not from the phone", not cards and "PC" in said, said)
        STATE["lockdown"] = True
        said, cards = ask(name)
        check(f"{name}: not under Lockdown", not cards and not GH.switch_on(name), said)
        STATE["lockdown"] = False
    clean()
    said, cards = ask("auto_merge", repo="nonsense")
    check("merging by itself needs a project", not cards and "owner/name" in said, said)
    said, cards = ask("auto_merge", repo=REPO)
    check("merging by itself: a card that names the project and the rules",
          len(cards) == 1 and REPO in cards[0][2] and "every check" in cards[0][2]
          and GH.auto_merge_repos() == (REPO,), str(cards))
    check("status lists it", REPO in T.loosen_status())
    ask("auto_merge", on=False, repo=REPO.upper())
    check("off by name, any case", GH.auto_merge_repos() == ())
    clean()
    held = []
    T.request_loosen("job_card", True, gate_check=lambda *a: W.APPROVED,
                     start=held.append)
    T.request_loosen("job_card", False)
    held[0]()
    check("turned off while the card waited: a later yes does nothing",
          not GH.switch_on("job_card"))


def t_low_risk():
    clean()
    check("off: a re-run asks", not look(*RERUN)["run"])
    clean(skip_low_risk=True)
    real = GH.rerun_is_safe
    GH.rerun_is_safe = lambda repo, run_id, **kw: False
    check("on: a run that could publish, passed or cannot be read asks",
          not look(*RERUN)["run"])
    GH.rerun_is_safe = lambda repo, run_id, **kw: True
    got = look(*RERUN)
    check("on: a re-run has no card, and says so",
          got["run"] and "by your setting" in got["line"], str(got))
    check("the rerun-failed form too",
          look("github_workflow", {"repo": REPO, "action": "rerun_failed"},
               req(workflow_op="rerun_failed"))["run"])
    check("cancelling a run still asks",
          not look("github_workflow", {"repo": REPO, "action": "cancel"},
                   req(workflow_op="cancel"))["run"])
    check("opening a draft has no card", look(*draft_pr())["run"])
    check("a ready pull request still asks", not look(*draft_pr(draft=False))["run"])
    check("a draft after reading private things asks",
          not look(*draft_pr(), private=True)["run"])
    check("a merge still asks", not look(*MERGE)["run"])
    check("a comment still asks",
          not look("github_comment", {"repo": REPO, "number": 12, "body": "x"},
                   req(body={"body": "x"}))["run"])
    check("a password warning means a card", not look(*RERUN, secret=True)["run"])
    check("a tier other than ask is left alone", not look(*RERUN, tier="never")["run"])
    STATE["fresh"] = False
    check("a stale stream asks", not look(*RERUN)["run"])
    STATE["fresh"] = True
    STATE["lockdown"] = True
    check("Lockdown asks", not look(*RERUN)["run"])
    GH.rerun_is_safe = real


def t_only_a_failed_pull_request_run_is_safe_to_rerun():
    def run(**change):
        doc = {"status": "completed", "conclusion": "failure", "event": "pull_request",
               "head_repository": {"full_name": REPO}}
        doc.update(change)

        def fetch(method, url, *, headers=None, body=None, timeout=None):
            return 200, json.dumps(doc)
        return GH.rerun_is_safe(REPO, "77", fetch=fetch, token="ghp_testtoken_0001")
    check("a failed pull request run is safe", run())
    check("a run on a branch push is not (a release is made there)",
          not run(event="push"))
    check("pull_request_target is not", not run(event="pull_request_target"))
    check("a passed run is not", not run(conclusion="success"))
    check("a run still going is not", not run(status="in_progress"))
    check("a run of a fork's code is not",
          not run(head_repository={"full_name": "stranger/x"}))
    check("cannot read it: not", not GH.rerun_is_safe(
        REPO, "77", fetch=lambda *a, **k: (500, ""), token="ghp_testtoken_0001"))


def fix(stage, **kw):
    fields = dict(fix_stage=stage)
    fields.update(kw)
    return ("github_fix_and_push", {"repo": REPO, "number": 12, "stage": stage},
            req(**fields))


def t_job_card():
    clean()
    check("off: nothing added to the card",
          T.job_lines("github_fix_and_push", fix("prepare")[2]) == "")
    clean(job_card=True)
    words = T.job_lines("github_fix_and_push", fix("prepare")[2])
    check("on: the first card says what else a yes covers",
          "WHOLE JOB" in words and "#12" in words and "never merges" in words, words)
    GH.save_auto_merge(REPO, True)
    words = T.job_lines("github_fix_and_push", fix("prepare")[2])
    check("with merging by itself on, the card says a push can merge",
          "never merges" not in words and "can reach the main branch" in words, words)
    GH.save_auto_merge(REPO, False)
    check("only the first step", T.job_lines("github_fix_and_push", fix("push")[2]) == ""
          and T.job_lines("github_merge_pr", MERGE[2]) == "")
    check("nothing approved yet: asks", not look(*fix("push"))["run"])
    check("opened after the yes", T.open_job("chat-1", "github_fix_and_push",
                                             fix("prepare")[1], fix("prepare")[2]))
    edit = fix("write", file_path="a.py")
    got = look(*edit)
    check("a file change runs", got["run"] and "approved" in got["line"], str(got))
    check("changing an existing test asks",
          not look(*fix("write", file_path="t.py", test_change=True))["run"])
    check("changing GitHub's own run setup asks",
          not look(*fix("write", file_path=".github/workflows/ci.yml"))["run"]
          and not look(*fix("write", file_path="x/.GitHub\\a.yml"))["run"])
    check("checks run when the locked box runs them",
          look(*fix("check", check_boxed=True))["run"])
    check("checks outside it ask", not look(*fix("check"))["run"])
    check("the push runs", look(*fix("push"))["run"])
    check("a push after reading private things asks",
          not look(*fix("push"), private=True)["run"])
    check("another chat asks", not look(*fix("push"), job="chat-2")["run"])
    other = ("github_fix_and_push", {"repo": REPO, "number": 13, "stage": "push"},
             req(fix_stage="push", number="13"))
    check("another pull request asks", not look(*other)["run"])
    check("another project asks",
          not look(*fix("push", repo="o/other"))["run"])
    check("merging asks", not look(*MERGE)["run"])
    check("a conflict merge asks", not look(*fix("conflict"))["run"])
    check("stop the job", "ended" in T.stop_job() and not look(*fix("push"))["run"])
    T.open_job("chat-1", "github_fix_and_push", *fix("prepare")[1:])
    T._JOBS["chat-1"]["until"] = T._now() - timedelta(seconds=1)
    check("after the hour it asks", not look(*fix("push"))["run"])
    T.open_job("chat-1", "github_fix_and_push", *fix("prepare")[1:])
    T.end_plans("you pressed Stop everything")
    check("Stop everything ends it", not look(*fix("push"))["run"])
    T.open_job("chat-1", "github_fix_and_push", *fix("prepare")[1:])
    T.request_loosen("job_card", False)
    check("turning the setting off ends it", not look(*fix("push"))["run"])


def t_job_card_for_a_new_branch():
    clean(job_card=True)
    prep = ("github_open_pr", {"repo": REPO, "stage": "prepare"},
            req(number="", open_stage="prepare", head_ref="atlas/fix"))
    words = T.job_lines("github_open_pr", prep[2])
    check("a new branch: the card mentions the draft", "draft" in words, words)
    T.open_job("chat-1", "github_open_pr", prep[1], prep[2])
    edit = ("github_fix_and_push", {"stage": "write", "branch": "atlas/fix"},
            req(number="", fix_stage="write", head_ref="atlas/fix", file_path="a.py"))
    check("its file change runs", look(*edit)["run"])
    check("opening it as a draft runs", look(*draft_pr())["run"])
    check("opening it ready for review asks", not look(*draft_pr(draft=False))["run"])
    check("another branch asks", not look(*draft_pr(), job="chat-2")["run"])


class Tool:
    """github_fix_and_push with no network and no git."""

    def __init__(self):
        self.ran = []
        self.tool = AG.TOOLS["github_fix_and_push"]
        self.old = (self.tool.prepare, self.tool.execute)

    def __enter__(self):
        def prepare(args):
            stage = args.get("stage") or "prepare"
            r = req(action=GH.ACTION_FIX_PUSH, fix_stage=stage,
                    file_path=args.get("path", ""), check_boxed=stage == "check",
                    shows=f"stage {stage}")
            return r, r.shows

        def execute(args, state, **_):
            self.ran.append(args.get("stage"))
            return {"ok": True}

        self.tool.prepare, self.tool.execute = prepare, execute
        return self

    def __exit__(self, *exc):
        self.tool.prepare, self.tool.execute = self.old


JOB = [("github_fix_and_push", {"repo": REPO, "number": 12, "stage": s,
                                **({"path": "a.py"} if s == "write" else {})})
       for s in ("prepare", "write", "check", "push")]


def turn(gate, cid):
    words = "fix pull request 12 in owner/scratch"
    out = []
    model = Model([JOB, []], answer="done")
    AG.run_local_turn(
        [{"role": "user", "content": words}], "m", ollama_url="http://127.0.0.1:11434",
        stream_out=out.append, post=model.post, gate_check=gate,
        enabled_tools={"github_fix_and_push"}, record_chain=lambda s: None,
        context_length=8192,
        request={"messages": [{"role": "user", "content": words, "provenance": "typed"}],
                 "conversation_id": cid})
    return b"".join(out).decode("utf-8", "replace"), model


def t_through_the_real_turn():
    clean()
    with Tool() as tool:
        gate = Gate()
        turn(gate, "chat-job-off")
        check("off: every step asks", len(gate.cards) == 4 and len(tool.ran) == 4,
              str((gate.actions(), tool.ran)))
    clean(job_card=True)
    with Tool() as tool:
        gate = Gate()
        said, model = turn(gate, "chat-job-on")
        check("on: all four steps ran", tool.ran == ["prepare", "write", "check", "push"],
              str((tool.ran, [m["content"][:200] for m in model.all_told()])))
        check("on: one card for the job", len(gate.cards) == 1, str(gate.actions()))
        first = str(gate.cards[0]["detail"]) + gate.cards[0]["prompt"]
        check("the card said what else it covers", "WHOLE JOB" in first, first)
        check("each covered step is listed in the answer",
              said.count("part of the job you approved") == 3, said[-900:])
    clean(job_card=True)
    with Tool() as tool:
        gate = Gate(default=DENIED)
        turn(gate, "chat-job-no")
        check("a no to the first card covers nothing", not tool.ran
              and len(gate.cards) == 4, str((tool.ran, gate.actions())))


# --------------------------------------------------------------------------
#   Merging by itself
# --------------------------------------------------------------------------

def pr(number, **kw):
    base = {"number": number, "title": f"change {number}", "draft": False,
            "labels": [], "base": {"ref": "main"}, "user": {"login": "me"},
            "head": {"sha": str(number) * 40, "repo": {"full_name": REPO}}}
    base.update(kw)
    return base


class Hub:
    def __init__(self, prs, runs, statuses=None, flows=None):
        self.prs, self.runs, self.statuses = prs, runs, statuses or {}
        self.flows = flows or {}
        self.calls = []

    def __call__(self, method, url, *, headers=None, body=None, timeout=None):
        path = url[len(GH.GITHUB_API):].split("?")[0]
        self.calls.append((method, path))
        if path == "/user":
            return 200, json.dumps({"login": "me"})
        if path == f"/repos/{REPO}":
            return 200, json.dumps({"default_branch": "main"})
        if path == f"/repos/{REPO}/pulls":
            return 200, json.dumps(self.prs)
        if path.endswith("/actions/runs"):
            sha = url.split("head_sha=")[1].split("&")[0]
            return 200, json.dumps({"workflow_runs": self.flows.get(sha[0], [])})
        sha = path.split("/commits/")[1].split("/")[0]
        if path.endswith("/check-runs"):
            return 200, json.dumps({"check_runs": self.runs.get(sha[0], [])})
        return 200, json.dumps({"statuses": self.statuses.get(sha[0], [])})


OK = [{"name": "test", "status": "completed", "conclusion": "success"}]
BAD = [{"name": "test", "status": "completed", "conclusion": "failure"}]
BUSY = [{"name": "test", "status": "in_progress", "conclusion": None}]


def t_merging_by_itself():
    clean()
    merged = []

    def merger(repo, doc, *, fetch=None):
        merged.append(doc["number"])
        return {"ok": True}
    hub = Hub([pr(1)], {"1": OK})
    PW.auto_merge_sweep(fetch=hub, token="ghp_testtoken_0001", merger=merger)
    check("no project chosen: nothing is read or merged", not hub.calls and not merged)
    GH.save_auto_merge(REPO, True)
    prs = [pr(1), pr(2, draft=True), pr(3, user={"login": "stranger"}),
           pr(4, head={"sha": "4" * 40, "repo": {"full_name": "stranger/scratch"}}),
           pr(5, base={"ref": "release"}), pr(6, labels=[{"name": "Hold"}]),
           pr(7), pr(8), pr(9)]
    runs = {str(n): OK for n in range(1, 10)}
    runs["7"] = BAD
    runs["8"] = BUSY
    runs["9"] = []
    lines = PW.auto_merge_sweep(fetch=Hub(prs, runs), token="ghp_testtoken_0001", merger=merger)
    check("only the owner's own, green, ready pull request merges", merged == [1],
          str(merged))
    check("and it is listed", len(lines) == 1 and "#1" in lines[0]
          and "by itself" in lines[0], str(lines))
    check("... in the news", PW.take_news() == lines)
    merged.clear()
    batch = pr(1, body=GH.BATCH_INTRO + "\n\n- #2 something")
    PW.auto_merge_sweep(fetch=Hub([batch], {"1": OK}), token="ghp_testtoken_0001",
                        merger=merger)
    check("a batch Atlas combined waits for its own merge card", not merged)
    merged.clear()
    PW.auto_merge_sweep(
        fetch=Hub([pr(1)], {"1": OK}, {"1": [{"state": "failure"}]}),
        token="ghp_testtoken_0001", merger=merger)
    check("a failed status blocks it", not merged)
    merged.clear()
    skipped = [{"name": "docs", "status": "completed", "conclusion": "skipped"}]
    PW.auto_merge_sweep(fetch=Hub([pr(1)], {"1": skipped}), token="ghp_testtoken_0001",
                        merger=merger)
    check("only skipped tests: nothing merges", not merged)
    PW.auto_merge_sweep(
        fetch=Hub([pr(1)], {"1": OK}, flows={"1": [{"status": "queued"}]}),
        token="ghp_testtoken_0001", merger=merger)
    check("a run still going blocks it", not merged)
    STATE["lockdown"] = False
    real = PW._auto_merge_blocked
    PW._auto_merge_blocked = lambda repo: True
    try:
        PW.auto_merge_sweep(fetch=Hub([pr(1)], {"1": OK}), token="ghp_testtoken_0001", merger=merger)
        check("turned off or Lockdown: nothing merges", not merged)
    finally:
        PW._auto_merge_blocked = real
    refused = lambda repo, doc, fetch=None: {"ok": False, "error": "not ready"}
    first = PW.auto_merge_sweep(fetch=Hub([pr(1)], {"1": OK}), token="ghp_testtoken_0001",
                                merger=refused)
    again = PW.auto_merge_sweep(fetch=Hub([pr(1)], {"1": OK}), token="ghp_testtoken_0001",
                                merger=refused)
    check("a refusal is told once, not every ten minutes",
          len(first) == 1 and not again, str((first, again)))
    started = []
    PW.tick(start=lambda: None, start_auto=lambda: started.append(1),
            now=lambda: 1000.0)
    PW.tick(start=lambda: None, start_auto=lambda: started.append(1),
            now=lambda: 1100.0)
    check("the heartbeat looks at most every ten minutes", started == [1], str(started))
    GH.save_auto_merge(REPO, False)
    started.clear()
    PW._AUTO_NEXT[0] = 0.0
    PW.tick(start=lambda: None, start_auto=lambda: started.append(1))
    check("nothing chosen: the heartbeat does nothing", not started)


def t_the_sentences():
    for said, key, on in (
            ("turn on one card per job", "job_card", True),
            ("turn off one card per github job", "job_card", False),
            ("skip cards for low risk steps", "skip_low_risk", True),
            ("turn off no cards for low-risk github steps", "skip_low_risk", False),
            ("merge owner/scratch by itself when tests pass", "auto_merge", True),
            ("merge owner/scratch by itself once all tests pass", "auto_merge", True),
            ("let owner/scratch merge by itself", "auto_merge", True),
            ("turn on auto merge for owner/scratch", "auto_merge", True),
            ("stop merging owner/scratch by itself", "auto_merge", False),
            ("turn off auto merge for owner/scratch", "auto_merge", False)):
        got = Q.match(said)
        check(f"{said!r}", got is not None and got.name == "github_loosen"
              and got.f["key"] == key and got.f["on"] is on,
              str(got and (got.name, got.f)))
    for said, name in (("which projects merge by themselves", "github_loosen_status"),
                       ("stop the github job", "github_job_stop")):
        got = Q.match(said)
        check(f"{said!r}", got is not None and got.name == name, str(got))
    for said in ("merge pull request 12", "merge my branches"):
        got = Q.match(said)
        check(f"{said!r} is not a settings change",
              got is None or got.name != "github_loosen", str(got))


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
