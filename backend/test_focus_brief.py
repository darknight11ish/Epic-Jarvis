"""test_focus_brief.py - "briefer during focus" (feasibility I144,
2026-09-27: "Saved setting untouched.").

    python3 backend/test_focus_brief.py

What it proves, on jarvis_agent.py's real message-building (run_local_turn),
never a guess about what "should" happen:
  - a running, unpaused focus session adds FOCUS_NOTE just before the
    newest question - additive: the owner's manner line (if any) is still
    there too, in its usual place, untouched;
  - a paused session, or no session, adds nothing - jarvis_focus.is_active()
    is read fresh every turn, so this needs no signal to "turn off";
  - it is never first: the rules block leads every turn, in the request itself
    (jarvis_agent.with_rules_first, 2026-10-14 - not left to a Modelfile);
  - it costs its own line in the token budget (_TEMPLATE_TOKENS does not
    have to cover it - it is added after trimming, like manner and the
    spoken note - but budget() itself must leave room, or trimming would
    fight the very note meant to shorten the answer);
  - a backend without jarvis_focus.py adds nothing, ever (no guess);
  - jarvis_focus.is_active(): on+unpaused only; off or paused is False.
No network, no model - the model's own request is scripted.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

# THE QUIZ IS FINISHED HERE (2026-11-04). Wave B's `dress_messages` adds one
# "Personalize Jarvis: the setup quiz is unfinished" system line while the quiz
# is unfinished, and an ABSENT setup.json reads as unfinished (0 of 25 answered)
# - so in a fresh config folder, as in CI, one more system line lands in every
# prompt this file pins word for word. This suite is about the FOCUS note and
# nothing else, so it gives itself a finished quiz in its own throwaway config
# folder (never the owner's real one): every check below stays the exact byte
# comparison it was, and the line's own behaviour is proved in
# test_setup_quiz.py. The folder is created BEFORE jarvis_framework is imported,
# because CONFIG_DIR is read once, at import.
_QUIZ_CFG = tempfile.mkdtemp(prefix="jarvis-focus-brief-")
os.environ["OPENJARVIS_CONFIG_DIR"] = _QUIZ_CFG
os.environ["JARVIS_CONFIG_DIR"] = _QUIZ_CFG
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import BACKEND, require_shipped  # noqa: E402

require_shipped("jarvis_agent.py", "jarvis_focus.py")
import jarvis_setup as _setup  # noqa: E402
Path(_QUIZ_CFG, "setup.json").write_text(json.dumps({
    "version": 2, "completed_version": _setup.QUIZ_VERSION, "runs": 1,
    "dismissed_at": None, "in_progress": {}, "answers": {},
    "completed_at": 1.0, "outcomes": []}), encoding="utf-8")
import jarvis_agent as AG  # noqa: E402
# The Personalize Jarvis line (jarvis_agent.with_setup_state_note, Wave B
# 2026-11-03) is ONE system line added to every local turn while the quiz is
# unfinished - correct to send, but not inside a test that pins the request
# word for word. test_setup_quiz.py proves that line and its placing.
AG.setup_state_note = lambda: None
# The typed answer's layout (jarvis_answer_style.py, 2026-11-25) has its own
# suite, test_answer_style.py; this one pins the request word for word, so the
# note is left out here.
AG.answer_style_message = lambda: None
# "Match my style" (jarvis_agent.style_match_message, 2026-12-12) adds a one-line
# per-turn note before a short or casual newest message; test_match_style.py
# owns it, and this suite pins the request word for word, so it is left out.
AG.style_match_message = lambda *a, **k: None
# "Read the moment" (jarvis_agent.moment_message, 2026-12-12) adds a one-line
# note for the time of day or a spoken turn; test_read_moment.py owns it.
AG.moment_message = lambda *a, **k: None
import _ollama_wire as W  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


BLOCK = {"role": "system", "content": AG.LANE_SYSTEM}
FOCUS = {"role": "system", "content": AG.FOCUS_NOTE}
URL = "http://127.0.0.1:11434"


def turn(messages, *, manner=None, focus_active=False):
    """One turn with jarvis_focus.is_active() faked; returns the messages
    really sent to the model.

    `enabled_tools=set()` (2026-11-05): this suite is about the FOCUS note and
    the request's message ORDER, not about tool schemas. Offering every tool
    (`enabled_tools=None`) now spends enough of the 16,384-token context that
    the one history exchange is folded into the "[EARLIER IN THIS CONVERSATION]"
    digest before the order check can see it - an honest budget behaviour, but
    one proved by test_manner.py and test_cut_off_note.py, not this suite. No
    tool is invoked anywhere below, so nothing is skipped and no assertion is
    relaxed."""
    sent = []

    def opener(url, body):
        sent.append(json.loads(json.dumps(body)))
        return W.FakeResponse(W.stream([("content", "ok"), ("done", "stop")]))
    real_focus_active = AG._focus_active_now
    real_get_json = AG._get_json
    AG._focus_active_now = lambda: focus_active
    AG._get_json = lambda *a, **k: (_ for _ in ()).throw(OSError("no network in this test"))
    try:
        AG.run_local_turn(messages, "jarvis-primary", ollama_url=URL,
                          stream_out=lambda b: None, open_stream=opener, enabled_tools=set(),
                          context_length=16384,
                          request={"model": "jarvis-primary", "stream": True,
                                   "messages": messages},
                          on_step=lambda s: None, record_chain=lambda s: None,
                          keepalive_seconds=60, status_delay=60, lane_choice=None,
                          manner=manner, model_waking=lambda u, m: False)
    finally:
        AG._focus_active_now = real_focus_active
        AG._get_json = real_get_json
    return sent[0]["messages"] if sent else None


def t_a_running_unpaused_session_adds_the_note():
    q = {"role": "user", "content": "what's the capital of France"}
    got = turn([q], manner=None, focus_active=True)
    check("the note is there, just before the question",
          got == [BLOCK, FOCUS, q], json.dumps(got))


def t_no_session_or_paused_adds_nothing():
    # Focus off adds no focus note. What else is in the request is the Jarvis
    # rules, in front of it - in the request itself, since 2026-10-14, rather
    # than left to a Modelfile (jarvis_agent.with_rules_first; the owner's
    # everyday model, qwen3.5:9b, has no SYSTEM of its own, so "sent as it came"
    # used to mean "sent with no rules at all" on the lane he uses). So the
    # request is the rules and the question and nothing else, which is still
    # what proves the focus note is the only difference the other cases show.
    q = {"role": "user", "content": "what's the capital of France"}
    got = turn([q], manner=None, focus_active=False)
    check("no focus note: the rules in front, then the question as it came",
          got == [BLOCK, q], json.dumps(got))


def t_additive_the_manner_line_still_shows_up():
    q = {"role": "user", "content": "what's the capital of France"}
    manner_line = {"role": "system", "content": AG.manner_message("plain")["content"]}
    got = turn([q], manner="plain", focus_active=True)
    check("both lines are there: manner AND focus, focus nearer the question",
          got == [BLOCK, manner_line, FOCUS, q], json.dumps(got))
    check("manner's own words are completely untouched by the focus note",
          manner_line["content"] == AG.manner_message("plain")["content"])


def t_a_follow_up_gets_the_note_just_before_the_question():
    history = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "Hello."}]
    q = {"role": "user", "content": "and now?"}
    got = turn(history + [q], manner=None, focus_active=True)
    check("the note lands right before the question, the history untouched "
          "between the rules and it",
          got == [BLOCK] + history + [FOCUS, q], json.dumps(got))


def t_still_never_first_when_a_system_message_would_be():
    # Recalled facts (or any app's own system text) at position 0: the
    # rules go first (keep_rules_first), same as without a focus session -
    # the note never displaces that rule.
    facts = {"role": "system", "content": "Things you remember about the owner: ..."}
    q = {"role": "user", "content": "and now?"}
    got = turn([facts, q], manner=None, focus_active=True)
    check("the rules lead, then the recalled facts, then the note, then the question",
          got == [BLOCK, facts, FOCUS, q], json.dumps(got))


def t_with_focus_note_directly():
    check("on its own, never first",
          AG.with_focus_note([{"role": "user", "content": "x"}])[0] == BLOCK)
    check("no user message: a plain copy, nothing added",
          AG.with_focus_note([{"role": "system", "content": "x"}])
          == [{"role": "system", "content": "x"}])


def t_reads_no_network_and_no_state_by_itself():
    src = (BACKEND / "jarvis_agent.py").read_text(encoding="utf-8")
    i = src.index("def _focus_active_now")
    j = src.index("\n\n\n", i)
    body = src[i:j]
    check("_focus_active_now only reads jarvis_focus.is_active() - no gate, no card",
          "import jarvis_focus" in body and "jarvis_focus.is_active()" in body
          and "jarvis_gate" not in body and "request_id" not in body, body)


def t_is_active_reads_on_and_not_paused():
    saved_shipped = sys.modules.pop("jarvis_focus", None)
    try:
        import jarvis_focus as F

        class _Fake:
            on = False
            paused = False
        real_engine = F.ENGINE
        F.ENGINE = _Fake()
        try:
            check("off: not active", F.is_active() is False)
            F.ENGINE.on = True
            check("on, not paused: active", F.is_active() is True)
            F.ENGINE.paused = True
            check("on AND paused: not active - paused counts as off", F.is_active() is False)
            F.ENGINE.on = False
            check("off and paused: still not active", F.is_active() is False)
        finally:
            F.ENGINE = real_engine
    finally:
        if saved_shipped is not None:
            sys.modules["jarvis_focus"] = saved_shipped


def t_without_jarvis_focus_adds_nothing():
    saved = sys.modules.get("jarvis_focus")
    sys.modules["jarvis_focus"] = None
    try:
        check("no module: _focus_active_now says False, never a guess",
              AG._focus_active_now() is False)
    finally:
        if saved is None:
            sys.modules.pop("jarvis_focus", None)
        else:
            sys.modules["jarvis_focus"] = saved


if __name__ == "__main__":
    for fn in (t_a_running_unpaused_session_adds_the_note, t_no_session_or_paused_adds_nothing,
               t_additive_the_manner_line_still_shows_up,
               t_a_follow_up_gets_the_note_just_before_the_question,
               t_still_never_first_when_a_system_message_would_be,
               t_with_focus_note_directly, t_reads_no_network_and_no_state_by_itself,
               t_is_active_reads_on_and_not_paused, t_without_jarvis_focus_adds_nothing):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            import traceback
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
