#!/usr/bin/env python3
"""test_personality_chat.py - changing Atlas's personality in chat, and what
the model then really gets (2026-12-12).

    python3 -B backend/test_personality_chat.py   (with JARVIS_BACKEND cleared)

WHY THIS SUITE EXISTS. The owner asked "if I ask Atlas to be a skeptic through
chat, can it change its personality?", and a read of main found four gaps:

  1. In a TEMPORARY chat, "act like a skeptic" answered "No-Nonsense Critic
     active" - and the model still got the PC's saved personality, because
     jarvis_agent.manner_message() asked jarvis_manner for the preset with no
     conversation id. The switch was announced and not applied.
  2. "From now on, be a skeptic" answered that only warm and plain existed -
     out of date since the ten presets landed on 2026-10-22.
  3. "Be a skeptic", "be blunt", "play devil's advocate", "switch to butler"
     and "go back to normal" were not recognised at all.
  4. The No-Nonsense Critic and the Reflective Coach were written as "my
     claim" / "if I say", never named Atlas, and the cadence lines said
     "Jarvis:".

It also holds the part the owner asked about tools: with each of the ten
personalities chosen, ONE real local turn (a stand-in model, Ollama's own wire
format) asks for the calculator - and the tool is offered, called, run and fed
back exactly as without a personality, and the line nearest the question says
a tool is still used whenever the task needs one. This proves the PLUMBING
with every persona; it cannot prove what the 8B model chooses, which needs the
owner's PC (see "What this does not prove" at the end).
"""
import atexit
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

# This suite's own empty config, log and home folders, made BEFORE any product
# module is imported - the same isolation test_approval_continuity.py uses, so
# the owner's own manner.json can never be read or written here.
_CFG = tempfile.TemporaryDirectory(prefix="persona-chat-cfg-")
_LOG = tempfile.TemporaryDirectory(prefix="persona-chat-log-")
_HOME = tempfile.TemporaryDirectory(prefix="persona-chat-home-")
_SAVED = {k: os.environ.get(k) for k in
          ("OPENJARVIS_CONFIG_DIR", "JARVIS_LOG_DIR", "OPENJARVIS_HOME", "JARVIS_HOME")}
os.environ["OPENJARVIS_CONFIG_DIR"] = _CFG.name
os.environ["JARVIS_LOG_DIR"] = _LOG.name
os.environ["OPENJARVIS_HOME"] = _HOME.name
os.environ["JARVIS_HOME"] = _HOME.name


def _restore_env():
    for key, was in _SAVED.items():
        if was is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = was
    for folder in (_CFG, _LOG, _HOME):
        folder.cleanup()


atexit.register(_restore_env)

from _where import require_shipped  # noqa: E402
require_shipped("jarvis_manner.py")
require_shipped("jarvis_quick.py")
require_shipped("jarvis_agent.py")
import jarvis_manner as M  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_agent as AG  # noqa: E402
import _ollama_wire as W  # noqa: E402

# Pin the folder even if a framework module was imported first, and keep the
# model/preset knowledge line (this PC's state) out of the requests.
M._config_dir = lambda: Path(_CFG.name)
try:
    import jarvis_model_knowledge as _model_knowledge
    _model_knowledge.prompt_line = lambda: ""
except Exception:
    pass
AG._record_chain = lambda chain: None
AG._publish_step = lambda step: None

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def _reset():
    """A fresh manner.json and no temporary-chat overrides."""
    path = M.settings_path()
    if path.exists():
        path.unlink()
    with M._TEMP_LOCK:
        M._TEMPORARY_PERSONALITY.clear()


def _system_texts(msgs):
    return [str(m.get("content") or "") for m in msgs if m.get("role") == "system"]


class _Verdict:
    def __init__(self):
        self.allowed = True
        self.outcome = "approved"
        self.tier = "auto"
        self.request_id = "card-0f1e2d3c"
        self.action = "calculate"
        self.reason = ""


def _gate(action, detail, prompt):
    return _Verdict()


def _turn(question, *, conversation_id=None, history=()):
    """One real run_local_turn whose model asks for the calculator, then
    answers. Returns the request bodies the model was sent."""
    bodies = iter([
        [("tool_calls", [{"name": "calculator", "arguments": {"expression": "6*7"}}]),
         ("done", "stop")],
        [("content", "That's 42."), ("done", "stop")],
    ])
    sent = []

    def opener(url, payload):
        sent.append(payload)
        return W.FakeResponse(W.stream(next(bodies)))

    msgs = list(history) + [{"role": "user", "content": question}]
    request = {"messages": msgs}
    if conversation_id:
        request["conversation_id"] = conversation_id
    AG.run_local_turn(msgs, "jarvis-primary", ollama_url="http://127.0.0.1:11434",
                      stream_out=lambda b: None, open_stream=opener,
                      enabled_tools={"calculator"}, gate_check=_gate,
                      keepalive_seconds=1000, status_delay=1000,
                      context_length=16384, request=request,
                      record_chain=lambda s: None, lane_choice=None)
    return sent


HISTORY = ({"role": "user", "content": "hi"}, {"role": "assistant", "content": "Hi."})


# --------------------------------------------------------------------------
#   1. A temporary chat's switch reaches the model
# --------------------------------------------------------------------------

def t_a_temporary_chat_switch_reaches_the_model():
    _reset()
    M.set_personality("classic_butler")
    cid = "temp-persona-0001"
    check("sanity: a temporary preset can be set for one chat",
          M.set_temporary_personality(cid, "skeptic"))
    msgs = AG.with_manner_note(list(HISTORY) + [{"role": "user", "content": "plan?"}],
                               "plain", conversation_id=cid)
    texts = _system_texts(msgs)
    check("the temporary chat's request carries the Critic's block, not the saved butler's",
          any('id="devils_advocate"' in t for t in texts)
          and not any('id="classic_butler"' in t for t in texts), [t[:60] for t in texts])
    check("... and the Critic's own per-turn hint, nearest the question",
          msgs[-2]["content"].startswith("Stay in character: no-nonsense critic"),
          msgs[-2]["content"][:80])
    block = next(t for t in texts if "<jarvis_persona" in t)
    check("... with the Critic's OWN dials, not the saved butler's 'sir'",
          "address none" in block and "address sir" not in block, block)
    other = AG.with_manner_note(list(HISTORY) + [{"role": "user", "content": "plan?"}],
                                "plain", conversation_id="ordinary-chat-0002")
    check("an ordinary chat still gets the saved personality",
          any('id="classic_butler"' in t for t in _system_texts(other)),
          [t[:60] for t in _system_texts(other)])
    nothing = AG.with_manner_note(list(HISTORY) + [{"role": "user", "content": "plan?"}],
                                  "plain")
    check("a caller with no conversation id gets the saved personality, as before",
          any('id="classic_butler"' in t for t in _system_texts(nothing)))
    check("the saved setting itself never moved", M.current_personality() == "classic_butler")


def t_the_real_turn_passes_the_conversation_id():
    """Through run_local_turn itself, not only the helper: the id on the
    request is the one the model's persona is chosen by."""
    _reset()
    M.set_personality("warm_peer")
    cid = "temp-persona-0003"
    M.set_temporary_personality(cid, "devils_advocate")
    sent = _turn("what is 6 times 7?", conversation_id=cid, history=HISTORY)
    texts = _system_texts(sent[0]["messages"])
    check("a real turn in the temporary chat sends the Critic's block",
          any('id="devils_advocate"' in t for t in texts)
          and not any('id="warm_peer"' in t for t in texts), [t[:60] for t in texts])


def t_the_quick_path_switch_and_the_model_agree():
    """End to end: the sentence the owner types, then the request the model gets."""
    _reset()
    M.set_personality("warm_peer")
    cid = "temp-persona-0004"
    intent = Q.match("be a skeptic")
    res = Q.run(intent, None, 0.0, conversation=cid, temporary=True)
    check("'be a skeptic' in a temporary chat answers in the Critic's voice",
          "Critic" in str(res.reply), getattr(res, "reply", res))
    msgs = AG.with_manner_note(list(HISTORY) + [{"role": "user", "content": "plan?"}],
                               "warm", conversation_id=cid)
    check("... and the model really gets the Critic for that chat",
          any('id="devils_advocate"' in t for t in _system_texts(msgs)))
    check("... while the PC's saved personality is untouched",
          M.current_personality() == "warm_peer")


# --------------------------------------------------------------------------
#   2 and 3. The sentences people actually type
# --------------------------------------------------------------------------

SWITCHES = {
    "be a skeptic": "devils_advocate",
    "Be a skeptic.": "devils_advocate",
    "be skeptical": "devils_advocate",
    "be more skeptic": "devils_advocate",
    "be blunt": "devils_advocate",
    "be more blunt": "devils_advocate",
    "be brutally honest": "devils_advocate",
    "play devil's advocate": "devils_advocate",
    "play devils advocate on this": "devils_advocate",
    "be my devil's advocate": "devils_advocate",
    "stop agreeing with me": "devils_advocate",
    "challenge me on this": "devils_advocate",
    "push back on me": "devils_advocate",
    "poke holes in my plan": "devils_advocate",
    "you're now a skeptic": "devils_advocate",
    "act as a critic": "devils_advocate",
    "be sarcastic": "dry_wit",
    "switch to butler": "classic_butler",
    "be the butler for me": "classic_butler",
    "use the calm personality": "calm_stoic",
    "go back to normal": "warm_peer",
    "from now on be a skeptic": "devils_advocate",
    "from now on, talk to me like a butler": "classic_butler",
    # the ones that already worked, so this change cannot break them
    "act like a skeptic": "devils_advocate",
    "be more skeptical": "devils_advocate",
    "switch to skeptic mode": "devils_advocate",
}

#: Ordinary sentences that must stay ordinary: none may change a personality.
NOT_SWITCHES = (
    "be careful", "be a dear", "be honest", "be nice", "be calm", "be brief",
    "be direct", "be a better listener", "be there at 5", "become a member",
    "switch to dark mode", "switch to spotify", "switch to english",
    "switch to deep thinking", "change to celsius", "change to dark",
    "go to settings", "go back", "go back to sleep", "go back to the last page",
    "play some music", "play the beatles", "play jazz", "play calm",
    "play the radio", "act as my lawyer", "use the calculator",
)


def t_the_sentences_people_type_switch():
    for words, pid in SWITCHES.items():
        got = Q.match(words)
        check(f"{words!r} switches to {pid}",
              got is not None and got.name == "personality_set"
              and got.f.get("personality") == pid, repr(got))
    got = Q.match("from now on, keep answers short")
    check("'from now on, keep answers short' sets the length dial",
          got is not None and got.name == "personality_dial"
          and got.f == {"name": "brevity", "value": "concise"}, repr(got))


def t_ordinary_sentences_stay_ordinary():
    for words in NOT_SWITCHES:
        got = Q.match(words)
        check(f"{words!r} changes no personality",
              got is None or got.name not in ("personality_set", "personality_dial"),
              repr(got))


def t_the_unmapped_reply_is_true_now():
    text = Q.FROM_NOW_ON_UNMAPPED
    check("the unmapped 'from now on' reply no longer says only warm and plain exist",
          "warm-and-brief and plain" not in text and "only change" not in text, text)
    check("... names a personality sentence that really works",
          "be a skeptic" in text and "what personalities do you have" in text, text)
    for example in ("from now on, be a skeptic", "talk to me like a butler",
                    "keep answers short", "what personalities do you have?"):
        got = Q.match(example)
        check(f"... and the example {example!r} really is understood",
              got is not None and got.name in ("personality_set", "personality_dial",
                                               "personality_status"), repr(got))
    check("... and never calls the assistant Jarvis", "Jarvis" not in text, text)


def t_the_status_reads_naturally_with_no_title():
    _reset()
    M.set_personality("devils_advocate")
    words = str(getattr(Q._run_personality_status(), "reply", ""))
    check("the status says 'no title' rather than 'addressing you as none'",
          "addressing you as none" not in words and "no title" in words, words[:200])


# --------------------------------------------------------------------------
#   4. Every persona speaks as Atlas
# --------------------------------------------------------------------------

def t_every_persona_is_atlas_in_the_model_text():
    _reset()
    for preset in M._BUILTIN:
        pid = preset["id"]
        M.set_personality(pid)
        block = M.prompt_block()
        hint = M.post_history_hint()
        check(f"{pid}: the persona block names Atlas", "Atlas" in preset["prompt_block"],
              preset["prompt_block"])
        check(f"{pid}: nothing the model reads calls it Jarvis",
              "Jarvis" not in block and "Jarvis" not in hint, block + " | " + hint)
        check(f"{pid}: the block speaks about the owner, not as them",
              "my claim" not in preset["prompt_block"].lower()
              and "if i say" not in preset["prompt_block"].lower(), preset["prompt_block"])
    crisis = M.prompt_block(crisis_active=True)
    check("the crisis block says Atlas too", "Jarvis" not in crisis and "Atlas" in crisis,
          crisis)


# --------------------------------------------------------------------------
#   The tool part: every persona, one real tool round trip, no real model
# --------------------------------------------------------------------------

def t_every_persona_still_offers_calls_and_feeds_back_a_tool():
    _reset()
    for preset in M._BUILTIN:
        pid = preset["id"]
        M.set_personality(pid)
        sent = _turn("what is 6 times 7?", history=HISTORY)
        first = sent[0] if sent else {}
        names = [((t or {}).get("function") or {}).get("name")
                 for t in (first.get("tools") or [])]
        check(f"{pid}: the calculator is offered with this persona", "calculator" in names,
              repr(names))
        texts = _system_texts(first.get("messages") or [])
        check(f"{pid}: the request carries this persona's block",
              any(f'id="{pid}"' in t for t in texts), [t[:50] for t in texts])
        msgs = first.get("messages") or []
        check(f"{pid}: the rules still come first", msgs and msgs[0].get("content") == AG.LANE_SYSTEM,
              repr(msgs[:1])[:120])
        # The persona's hint is the last persona line before the question (the
        # typed-layout note may sit between them; it says nothing about tools).
        after = [str(m.get("content") or "") for m in msgs[1:-1]
                 if m.get("role") == "system"]
        hint_at = next((i for i, t in enumerate(after) if t.startswith("Stay in character")), -1)
        check(f"{pid}: the persona's hint, just before the question, says tools still apply",
              hint_at >= 0 and M.TOOLS_STILL_APPLY in after[hint_at]
              and msgs[-1].get("role") == "user", [t[:40] for t in after])
        persona = next((t for t in texts if "<jarvis_persona" in t), "")
        check(f"{pid}: the persona text carries no tool-call or template marker",
              not any(mark in persona for mark in ("<tool_call>", "<|im_start|>",
                                                   "<|im_end|>", "<think>")), persona)
        check(f"{pid}: the tool's call came back to the model as a tool result",
              len(sent) >= 2 and any(m.get("role") == "tool"
                                     for m in sent[1].get("messages") or []),
              repr([m.get("role") for m in (sent[1].get("messages") if len(sent) > 1 else [])]))


def t_the_tool_line_is_small():
    words = M.TOOLS_STILL_APPLY
    check("the tools line is short (under 120 characters, about 25 tokens)",
          len(words) < 120, f"{len(words)} chars")
    check("... and every preset's own hint still keeps its 220-character cap",
          all(len(p["post_history_hint"]) <= 220 for p in M._BUILTIN))


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("t_") and callable(v)]
    for test in tests:
        try:
            test()
        except Exception as exc:  # a crash is a failure, never a skip
            import traceback
            traceback.print_exc()
            check(f"{test.__name__} ran without crashing", False, f"{type(exc).__name__}: {exc}")
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    # What this does not prove: whether qwen3:8b CHOOSES the calculator with a
    # given persona. The stand-in model above always asks for it; the real
    # model's choice per persona is a field test on the owner's PC.
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
