"""test_heads_up.py - warning ahead which approvals a job will need.

    python3 backend/test_heads_up.py

The words, the switches, the off-the-plan notice, and the REAL turn loop with a
stand-in model and GitHub: the forecast is told, it changes no card and no
answer, and it approves nothing.
"""
from __future__ import annotations

import sys

import test_web_search_grant as W  # the throwaway folders, gate and model
from test_web_search_grant import AG, DENIED, Gate, Model, check

import jarvis_heads_up as H  # noqa: E402
import jarvis_trusted as T  # noqa: E402

REPO = "owner/scratch"
SEEN = []
H.publish = lambda kind, line: SEEN.append((kind, line))


class Fake:
    """github_comment with no network."""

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


def turn(rounds, gate, words, cid="heads-1", answer="done"):
    out = []
    model = Model(rounds + [[]], answer=answer)
    AG.run_local_turn(
        [{"role": "user", "content": words}], "m", ollama_url="http://127.0.0.1:11434",
        stream_out=out.append, post=model.post, gate_check=gate,
        enabled_tools={"github_comment"}, record_chain=lambda s: None,
        context_length=8192,
        request={"messages": [{"role": "user", "content": words, "provenance": "typed"}],
                 "conversation_id": cid})
    return b"".join(out).decode("utf-8", "replace"), model


def say(body):
    return ("github_comment", {"repo": REPO, "number": 12, "body": body})


def offered(model, i=0):
    return [t["function"]["name"] for t in model.sent[i].get("tools") or []]


JOB = "comment on owner/scratch and then comment again"


def clean():
    SEEN.clear()
    T.STORE.clear()
    T._PLANS.clear()


def t_the_words():
    line = H.ahead_line(["send an email", "send an email", "change a file"])
    check("one line counts each card", "3 times" in line and "send an email (2 times)" in line, line)
    check("it says nothing is approved", "Nothing is approved yet" in line, line)
    check("the card titles are used", H.words_for("github_comment") == "post a comment on GitHub",
          H.words_for("github_comment"))
    check("an unknown action is still readable", H.words_for("mcp__a__b") == "mcp a b",
          H.words_for("mcp__a__b"))
    for text, want in (("email Sam and then add it to the calendar", True),
                       ("which approvals will you need for this?", True),
                       ("what is the weather", False)):
        check(f"{text!r} reads as a job: {want}", H.looks_like_a_job(text) is want)


def t_the_tracker():
    clean()
    t = H.Tracker()
    check("no forecast, no off-plan notice", t.card_coming("x", "send_email") == "" and not SEEN)
    t.forecast(["a", "b"], lambda n: "send_email" if n == "a" else None)
    check("only the ones that ask are kept", t.expected == ["a"])
    check("a second forecast cannot widen it", t.forecast(["b"], lambda n: "x") == "")
    check("an expected card says nothing", t.card_coming("a", "send_email") == "")
    check("the same card again is off the plan", "was not in the heads-up" in
          t.card_coming("a", "send_email"))
    for _ in range(6):
        t.card_coming("z", "send_email")
    check("notices are capped", t.notices == H.MAX_NOTICES, str(t.notices))


def t_the_model_lists_its_steps():
    clean()
    with Fake() as gh:
        gate = Gate()
        said, model = turn([[(H.TOOL, {"steps": ["github_comment", "github_comment"]})],
                            [say("one")], [say("two")]], gate, JOB)
        check("the extra call is offered for a job", H.TOOL in offered(model), str(offered(model)))
        check("and not once it was used", H.TOOL not in offered(model, 1), str(offered(model, 1)))
        check("the owner is told in the answer", "I expect to ask for your yes 2 times" in said,
              said[-700:])
        check("both apps are told", [k for k, _ in SEEN] == ["ahead"], str(SEEN))
        check("the extra call raised no card",
              gate.actions() == ["github_comment", "github_comment"], str(gate.actions()))
        check("both went through their own card", gh.sent == ["one", "two"], str(gh.sent))


def t_it_approves_nothing():
    clean()
    with Fake() as gh:
        gate = Gate(default=DENIED)
        turn([[(H.TOOL, {"steps": ["github_comment"]})], [say("one")]], gate, JOB)
        check("a forecast card that is denied runs nothing", not gh.sent, str(gh.sent))
        check("and it was still put to a person", gate.actions() == ["github_comment"],
              str(gate.actions()))


def t_off_the_plan():
    clean()
    with Fake() as gh:
        gate = Gate()
        said, _ = turn([[(H.TOOL, {"steps": ["github_comment"]})], [say("one")], [say("two")]],
                       gate, JOB)
        check("the extra card is said off the plan", "was not in the heads-up" in said, said[-700:])
        check("told once, and to both apps", [k for k, _ in SEEN] == ["ahead", "off_plan"],
              str(SEEN))
        check("the card itself is unchanged",
              "heads-up" not in gate.cards[-1]["prompt"], gate.cards[-1]["prompt"])


def t_two_in_one_reply_need_no_model_help():
    clean()
    with Fake() as gh:
        said, model = turn([[say("one"), say("two")]], Gate(), "please post two comments")
        check("an ordinary request is not offered the extra call", H.TOOL not in offered(model))
        check("two asking calls in one reply are said ahead", "2 times" in said, said[-700:])
        check("before nothing else was off", [k for k, _ in SEEN] == ["ahead"], str(SEEN))


def t_one_card_is_no_heads_up():
    clean()
    with Fake():
        said, _ = turn([[say("one")]], Gate(), "comment on it")
        check("a single card says nothing", not SEEN and "Heads up" not in said, str(SEEN))


def t_a_plan_card_that_grows_is_reported():
    clean()
    plan = {"job": "say one thing", "writes": [
        {"do": "comment", "repo": REPO, "number": 12, "body": "one"}]}
    with Fake():
        said, _ = turn([[(AG.PLAN_TOOL, plan)], [say("one")], [say("two")]], Gate(),
                       "comment on it", cid="plan-1")
        check("a write the plan did not name is reported",
              ("off_plan", H.GITHUB_OFF_PLAN) in SEEN, str(SEEN) + said[-500:])


def t_the_switches():
    old = H.fw
    try:
        H.fw = type("F", (), {"load_framework": staticmethod(
            lambda: {"heads_up": {"popup": False}})})
        check("a switched-off place is off, a missing one on",
              H.settings() == {"popup": False, "phone": True}, str(H.settings()))
    finally:
        H.fw = old
    import jarvis_limits as L
    for key in ("heads_up_popup", "heads_up_phone"):
        row = L.find(key)
        check(f"{key} is a row both apps draw, on by default, with no card",
              row and row.app == "both" and row.default is True and row.loosening == "none")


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
