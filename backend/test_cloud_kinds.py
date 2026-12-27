"""A cloud setting for each kind of help, and "yes for this session".

    python3 backend/test_cloud_kinds.py

PROVES (the owner's picks 1A and 2A, 2026-12-19):
  1. which kind a turn is, by fixed word rules;
  2. the levels: a missing file reads the defaults, a corrupt one reads
     "ask_me" for every kind, an unknown level reads "ask_me";
  3. the router: "never" answers here with no offer, even when the owner asked
     in the message; "ask_me" ignores the standing switch but keeps the offer
     and the owner's own ask; "offer" is unchanged; every privacy gate above
     still wins over every level;
  4. the session yes: only for hard questions and second tries at "offer",
     only for the conversation it was given in, ends by itself after its time
     and at once on session-end, reads like the owner's click (not automatic),
     and never lifts a privacy gate;
  5. changing a level: tighter is instant with no card, looser raises ONE
     change_own_config card and writes nothing when it is refused;
  6. code (the owner's answer to question 3): a code kind is offered only
     while the chosen service is its route's service, never DeepSeek; a route
     change and "the whole change" ask with a card, "smallest slice" is
     instant; every OpenRouter request asks for zero data retention;
  7. the routes, through a stand-in Handler, check origin and token;
  8. the twins are identical.

Hermetic: a scratch settings folder, no socket, no model, no live file.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRATCH = Path(tempfile.mkdtemp(prefix="jarvis-cloud-kinds-"))
for k in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
    os.environ[k] = str(SCRATCH)
os.environ["JARVIS_SUITE_RUNNING"] = "1"
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.insert(0, str(HERE))

import jarvis_router as RT  # noqa: E402
import jarvis_cloud_kinds as CK  # noqa: E402

FAILED, PASSED = [], []
LOCAL, CLOUD = "qwen3.5:9b", RT.CLOUD_LANE
HARD = ("Explain in detail how the three-body problem differs from the two-body "
        "problem, and why the difference matters for predicting orbits.")
WRITING = ("Please write a warm thank-you letter to my neighbour for looking after "
           "the garden while I was away, and explain why it mattered so much.")
RESEARCH = ("Research the latest studies on sleep and memory in detail, and explain "
            "how the findings compare with what was believed ten years ago.")
CONV = "conv-abc-123"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def clean():
    for f in (CK.KINDS_FILE, CK.GRANTS_FILE):
        try:
            (SCRATCH / f).unlink()
        except FileNotFoundError:
            pass


def write_levels(levels: dict):
    (SCRATCH / CK.KINDS_FILE).write_text(
        json.dumps({"kinds": {k: {"level": v} for k, v in levels.items()}}), encoding="utf-8")


class Stub:
    def __init__(self, mod, **fns):
        self.mod, self.fns = mod, fns

    def __enter__(self):
        self.old = {k: getattr(self.mod, k) for k in self.fns}
        for k, v in self.fns.items():
            setattr(self.mod, k, v)

    def __exit__(self, *e):
        for k, v in self.old.items():
            setattr(self.mod, k, v)


def choose(q, **kw):
    a = dict(local_model=LOCAL, lanes=[CLOUD], words_shown=True)
    a.update(kw)
    return RT.choose(q, **a)


def open_router():
    return Stub(RT, lockdown_on=lambda: False)


def main_choice(mode):
    """The one main choice, written straight to its file (None: removed)."""
    path = SCRATCH / CK.HELP_FILE
    if mode is None:
        if path.exists():
            path.unlink()
        return
    path.write_text(json.dumps({"mode": mode}), encoding="utf-8")


class Yes:
    allowed = True
    outcome = "approved"


class No:
    allowed = False
    outcome = "denied"


# ---------------------------------------------------------------------------

def t_kind_of():
    check("a failed local answer is a second try",
          CK.kind_of(HARD, answer_failed=True) == "second_try")
    check("a coding turn with an error is debugging",
          CK.kind_of("my python test fails with a traceback", coding=True) == "debugging")
    check("the two-strike fallback is debugging",
          CK.kind_of("make the loop faster", coding=True, fallback=True) == "debugging")
    check("a coding turn asking for a review is a code review",
          CK.kind_of("review this diff for bugs", coding=True) == "code_review")
    check("a coding turn about a refactor is planning",
          CK.kind_of("plan a refactor of the settings module", coding=True) == "planning")
    check("a plain coding question is a hard question",
          CK.kind_of("what does a python decorator do", coding=True) == "question")
    check("a letter is long writing", CK.kind_of(WRITING) == "writing")
    check("a study search is research", CK.kind_of(RESEARCH) == "research")
    check("anything else is a hard question", CK.kind_of(HARD) == "question")


def t_levels_read():
    clean()
    levels, readable, _ = CK.read_levels()
    check("no file: the defaults", levels == CK.DEFAULT_LEVEL and readable)
    check("research and writing default to only-when-I-ask",
          levels["research"] == "ask_me" and levels["writing"] == "ask_me")
    (SCRATCH / CK.KINDS_FILE).write_text("{not json", encoding="utf-8")
    levels, readable, why = CK.read_levels()
    check("a corrupt file: every kind only-when-I-ask, and says why",
          set(levels.values()) == {"ask_me"} and not readable and why, str(levels))
    write_levels({"question": "wide-open", "writing": "never"})
    levels, readable, _ = CK.read_levels()
    check("an unknown level reads only-when-I-ask", levels["question"] == "ask_me")
    check("a known level is kept", levels["writing"] == "never")
    check("a kind missing from the file keeps its default", levels["debugging"] == "offer")
    clean()


def t_router_never():
    clean()
    write_levels({"question": "never"})
    with open_router():
        d = choose(HARD)
        check("never: answered here", d.gate == "kind_never" and d.lane == LOCAL, d.gate)
        check("never: no offer", d.offer == "")
        check("never: the kind is named", d.kind == "question" and d.as_dict().get("kind") == "question")
        d = choose("send this to the cloud: " + HARD)
        check("never: even when asked in the message", d.gate == "kind_never", d.gate)
        d = choose(HARD, owner_said_yes=True)
        check("never: even with the click", d.gate == "kind_never", d.gate)
    clean()


def t_router_ask_me():
    clean()
    with open_router():
        d = choose(WRITING)
        check("ask_me: nothing sends it without the owner", d.gate == "offer" and d.offer == CLOUD, d.gate)
        d = choose(WRITING, owner_said_yes=True)
        check("ask_me: the owner's click sends it", d.gate == "escalate" and not d.auto, d.gate)
        d = choose("send this to the cloud: " + WRITING)
        check("ask_me: the owner's ask in the message sends it", d.gate == "escalate", d.gate)
        d = choose(HARD)
        check("offer (default): a hard question is offered, never sent by itself",
              d.gate == "offer" and d.offer == CLOUD, d.gate)
        check("the offer carries its kind", d.kind == "question")


def t_router_gates_win():
    clean()
    write_levels({k: "offer" for k in CK.KINDS})
    with open_router():
        d = choose(HARD, conversation_tainted=True)
        check("taint still wins", d.gate == "taint" and not d.kind, d.gate)
        d = choose("what's my bank password and my api key " + HARD)
        check("a private question still wins", d.gate in ("private", "secret"), d.gate)
        d = choose(HARD, has_image=True)
        check("a picture still wins", d.gate == "image", d.gate)
    clean()


def t_session_yes():
    clean()
    main_choice(None)
    t0 = 1_000_000.0
    code, _ = CK.grant_session(CONV, "question", now=t0)
    check("no session yes without Ask once per chat", code == 409)
    main_choice("once_per_chat")
    code, out = CK.grant_session(CONV, "question", now=t0)
    check("a session yes for hard questions is saved", code == 200 and out["ok"], str(out))
    check("it covers this conversation", CK.session_yes(CONV, "question", now=t0 + 60))
    check("it does not cover another conversation", not CK.session_yes("other", "question", now=t0 + 60))
    check("it does not cover another kind", not CK.session_yes(CONV, "second_try", now=t0 + 60))
    check("it ends by itself", not CK.session_yes(CONV, "question", now=t0 + CK.SESSION_MINUTES * 60 + 1))
    saved = (SCRATCH / CK.GRANTS_FILE).read_text(encoding="utf-8")
    check("the file holds no conversation id in clear", CONV not in saved)
    code, out = CK.grant_session(CONV, "writing", now=t0)
    check("no session yes for long writing while its row is Only when I ask", code == 409)
    code, out = CK.grant_session("", "question", now=t0)
    check("no session yes without a conversation", code == 400)
    write_levels({"question": "ask_me"})
    check("a kind no longer at offer is not covered", not CK.session_yes(CONV, "question", now=t0 + 60))
    code, _ = CK.grant_session(CONV, "question", now=t0)
    check("and cannot be granted", code == 409)
    clean()
    CK.grant_session(CONV, "question", now=t0)
    code, out = CK.end_session(CONV, now=t0 + 1)
    check("session-end ends it at once", code == 200 and out["ended"] == 1
          and not CK.session_yes(CONV, "question", now=t0 + 2))
    clean()
    main_choice(None)


def t_router_session():
    clean()
    main_choice("once_per_chat")
    with open_router():
        d = choose(HARD, conversation=CONV)
        check("before a yes: the offer, with no separate session button",
              d.gate == "offer" and not d.session_ok, str(d.as_dict()))
        d = choose(HARD, conversation=CONV, owner_said_yes=True)
        check("the owner's tap sends it", d.gate == "escalate", d.gate)
        d = choose(HARD, conversation=CONV)
        check("after the tap: later questions of that kind go, not called automatic",
              d.gate == "escalate" and not d.auto and "once per chat" in d.reason.lower(), d.reason)
        d = choose(HARD, conversation="another")
        check("another conversation still gets the offer", d.gate == "offer", d.gate)
        d = choose(HARD, conversation=CONV, conversation_tainted=True)
        check("the session yes never lifts taint", d.gate == "taint", d.gate)
        d = choose(WRITING, conversation=CONV)
        check("a yes for questions does not cover long writing", d.gate == "offer", d.gate)
    main_choice("each_time")
    with open_router():
        d = choose(HARD, conversation=CONV)
        check("under Ask every time an earlier tap covers nothing", d.gate == "offer", d.gate)
    clean()
    main_choice(None)


def choose_service(pid):
    (SCRATCH / "cloud-choice.json").write_text(json.dumps({"provider": pid}), encoding="utf-8")


def t_code_routes():
    clean()
    q = ("Please review this diff for bugs in detail, and explain why each change "
         "to the settings module could break saving, loading or the undo step.")
    with open_router():
        choose_service("deepseek_api")
        d = choose(q, coding=True)
        check("code with DeepSeek chosen stays here, no offer",
              d.gate == "kind_route" and d.offer == "" and d.kind == "code_review", d.gate)
        check("... and the reason names the route", "OpenRouter" in d.reason, d.reason)
        choose_service("openrouter_api")
        d = choose(q, coding=True)
        check("code with OpenRouter chosen is offered (the default route)",
              d.gate == "offer" and d.kind == "code_review", d.gate)
        check("code review never offers a session yes", not d.session_ok)
        CK.set_kind("code_review", route="openai_direct", gate_check=lambda *a, **k: Yes())
        d = choose(q, coding=True)
        check("route OpenAI direct with OpenRouter chosen stays here", d.gate == "kind_route", d.gate)
        choose_service("openai_api")
        d = choose(q, coding=True)
        check("route OpenAI direct with OpenAI chosen is offered", d.gate == "offer", d.gate)
        d = choose(HARD)
        check("a hard question is not held to a code route", d.gate == "offer" and d.kind == "question", d.gate)
    r = CK.code_route("code_review")
    check("code_route names the service and the amount",
          r["service"] == "openai_api" and r["amount"] == "slice", str(r))
    check("a non-code kind has no code route", CK.code_route("question") == {})
    (SCRATCH / "cloud-choice.json").unlink()
    clean()


def t_code_settings():
    clean()
    cards = []

    def gate(action, detail, prompt=""):
        cards.append(detail.get("text", ""))
        return Yes()
    code, out = CK.set_kind("debugging", amount="full", gate_check=gate)
    check("the whole change asks with a card", out["card"] and out["changed"] and len(cards) == 1, str(out))
    code, out = CK.set_kind("debugging", amount="slice", gate_check=lambda *a, **k: No())
    check("back to the smallest slice is instant", out["changed"] and not out["card"], str(out))
    code, out = CK.set_kind("debugging", route="openai_direct", gate_check=lambda *a, **k: No())
    check("a refused route change changes nothing",
          not out["changed"] and CK.code_route("debugging")["route"] == "openrouter_zdr", str(out))
    code, _ = CK.set_kind("question", route="openai_direct")
    check("a route for a non-code kind is refused", code == 400)
    code, _ = CK.set_kind("debugging", route="deepseek")
    check("an unknown route is refused (no DeepSeek route exists)", code == 400)
    saved = json.loads((SCRATCH / CK.KINDS_FILE).read_text(encoding="utf-8"))["kinds"]
    check("the file keeps route and amount for code kinds only",
          "route" in saved["debugging"] and "route" not in saved["question"], str(saved))
    clean()


def t_openrouter_asks_for_zdr():
    import jarvis_chatbot_api as API
    for pid, want in (("openrouter_api", True), ("deepseek_api", False)):
        a = API.ApiChatbot(API.PRESETS[pid], API.PRESETS[pid].model)
        a._key = "test-key-not-real"
        body = json.loads(a._request([{"role": "user", "content": "hi"}]).data)
        got = body.get("provider") == {"zdr": True}
        check(f"{pid}: zero data retention asked = {want}", got == want, str(body))


def t_set_level():
    clean()
    code, out = CK.set_level("question", "ask_me", gate_check=lambda *a, **k: No())
    check("tighter is instant, with no card", code == 200 and out["changed"] and not out["card"], str(out))
    check("and is saved", CK.level_for("question") == "ask_me")
    code, out = CK.set_level("question", "offer", gate_check=lambda *a, **k: No())
    check("looser asks with a card and a refusal changes nothing",
          out["card"] and not out["changed"] and CK.level_for("question") == "ask_me", str(out))
    seen = []
    code, out = CK.set_level("question", "offer",
                             gate_check=lambda action, *a, **k: (seen.append(action), Yes())[1])
    check("looser after the yes is saved", out["changed"] and CK.level_for("question") == "offer", str(out))
    check("the card is change_own_config", seen == ["change_own_config"], str(seen))
    code, _ = CK.set_level("nonsense", "offer")
    check("an unknown kind is refused", code == 400)
    code, _ = CK.set_level("question", "always")
    check("an unknown level is refused", code == 400)
    (SCRATCH / CK.KINDS_FILE).write_text("{broken", encoding="utf-8")
    code, out = CK.set_level("writing", "never")
    levels, readable, _ = CK.read_levels()
    check("saving over a corrupt file writes a readable one",
          readable and levels["writing"] == "never", str(levels))
    clean()


class FakeHandler:
    def __init__(self, path, body=b"{}", origin=True, token=True):
        self.path, self.body, self.origin, self.token = path, body, origin, token
        self.sent = None

    def _send(self, code, out):
        self.sent = (code, out)

    def do_GET(self):
        self._send(404, {"error": "fallthrough"})

    def do_POST(self):
        self._send(404, {"error": "fallthrough"})


def t_routes():
    clean()

    class H(FakeHandler):
        pass

    CK.install(H, origin_ok=lambda h: h.origin, token_ok=lambda h: h.token,
               read_body=lambda h: h.body)
    h = H("/api/cloud/kinds"); H.do_GET(h)
    check("GET /api/cloud/kinds lists every kind",
          h.sent[0] == 200 and [k["id"] for k in h.sent[1]["kinds"]] == list(CK.KINDS))
    h = H("/api/cloud/kinds", token=False); H.do_GET(h)
    check("a bad token is refused", h.sent[0] == 401)
    h = H("/api/cloud/session-yes", origin=False); H.do_POST(h)
    check("a cross-origin request is refused", h.sent[0] == 403)
    h = H("/api/cloud/session-yes", json.dumps({"conversation_id": CONV, "kind": "question"}).encode())
    H.do_POST(h)
    check("POST session-yes is refused: the main choice replaced it",
          h.sent[0] == 409 and not CK.session_yes(CONV, "question"), str(h.sent))
    main_choice("once_per_chat")
    CK.grant_session(CONV, "question")
    h = H("/api/cloud/session-end", json.dumps({"conversation_id": CONV}).encode()); H.do_POST(h)
    check("POST session-end ends it", h.sent[0] == 200 and not CK.session_yes(CONV, "question"))
    h = H("/api/other"); H.do_POST(h)
    check("other paths pass through", h.sent == (404, {"error": "fallthrough"}))
    clean()
    main_choice(None)


def t_no_module_reads_as_before():
    real = sys.modules.pop("jarvis_cloud_kinds", None)
    blocker = type(sys)("jarvis_cloud_kinds")

    def boom(*a, **k):
        raise RuntimeError("broken")
    blocker.rule = boom
    sys.modules["jarvis_cloud_kinds"] = blocker
    try:
        with open_router():
            d = choose(HARD)
            check("a module that raises keeps the turn here",
                  d.lane == LOCAL and not d.offer, d.gate)
    finally:
        sys.modules["jarvis_cloud_kinds"] = real


def t_twins():
    root = HERE.parent
    for a, b in (("backend/rebuilt/jarvis_router.py", "jarvis-backend/jarvis_router.py"),
                 ("backend/jarvis_cloud_kinds.py", "jarvis-backend/jarvis_cloud_kinds.py"),
                 ("backend/jarvis_presets.py", "jarvis-backend/jarvis_presets.py"),
                 ("backend/jarvis_chatbot_api.py", "jarvis-backend/jarvis_chatbot_api.py")):
        check(f"{a} and its twin are identical", (root / a).read_bytes() == (root / b).read_bytes())


TESTS = [t_kind_of, t_levels_read, t_router_never, t_router_ask_me, t_router_gates_win,
         t_session_yes, t_router_session, t_code_routes, t_code_settings, t_openrouter_asks_for_zdr, t_set_level, t_routes, t_no_module_reads_as_before,
         t_twins]


def main() -> int:
    for fn in TESTS:
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(f"{fn.__name__} raised")
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
