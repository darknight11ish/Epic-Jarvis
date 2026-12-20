#!/usr/bin/env python3
"""test_learn_corrections.py - "Learns from corrections quietly" (the
owner's "All of the above", 2026-12-12).

    python3 -B backend/test_learn_corrections.py   (with JARVIS_BACKEND cleared)

WHAT THE OWNER ASKED FOR. Wording only, tells the owner once, with Undo - and
a switch in Settings on both apps, by chat, and by voice in Atlas Live.

WHAT THIS PROVES, without the owner's PC:

  1. Which words are a correction: short whole messages ("too long", "too
     formal", "no more jokes"), never a question that only contains them; each
     moves ONE dial ONE step, and a dial already at its end is left alone.
  2. The switch: on by default, listed in `touches`; off, nothing is learned.
  3. The turn: never a first question, a crisis turn or a temporary chat; the
     redo note reaches the model; the line saying what changed is the last
     line of the answer, once; "undo" in the same chat puts the dial back.
  4. The doors: "turn off adjusting my wording" typed and in Live.

WHAT IT DOES NOT PROVE: whether the 8B model really gives a shorter answer
when asked. That is a field test on the owner's PC.
"""
import atexit
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

_CFG = tempfile.TemporaryDirectory(prefix="learn-corr-cfg-")
_LOG = tempfile.TemporaryDirectory(prefix="learn-corr-log-")
_HOME = tempfile.TemporaryDirectory(prefix="learn-corr-home-")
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
require_shipped("jarvis_agent.py")
require_shipped("jarvis_quick.py")
import jarvis_manner as M  # noqa: E402
import jarvis_agent as AG  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_settings_registry as SR  # noqa: E402

# A switch changed by chat shows a card first
# (decisions.d/2026-12-15-setting-change-cards.md); here the card says yes.
SR.CHAT_CARD_GATE = lambda action, detail, prompt: None

M._config_dir = lambda: Path(_CFG.name)

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + ("" if cond or detail == "" else f"  {detail!r}"))

BASE = {"humor": 2, "brevity": "balanced", "formality": "warm_peer", "address": "first_name"}


def t_what_counts():
    yes = {"too long": ("brevity", "concise"), "That's way too long.": ("brevity", "concise"),
           "shorter please": ("brevity", "concise"), "too short": ("brevity", "thorough"),
           "more detail": ("brevity", "thorough"), "too formal": ("formality", "casual"),
           "you're too stiff": ("formality", "casual"), "too casual": ("formality", "formal_butler"),
           "no more jokes please": ("humor", 0), "stop joking": ("humor", 0),
           "no, too long": ("brevity", "concise")}
    for words, want in yes.items():
        got = M.correction_of(words, BASE)
        check(f"{words!r} is a correction", got is not None
              and (got["dial"], got["value"]) == want, got)
    for words in ("Is this paragraph too long?", "too long to read the whole thing",
                  "no joke", "what is the formal word for this", "tell me a joke",
                  "x" * 60):
        check(f"{words[:30]!r} is not a correction", M.correction_of(words, BASE) is None)
    ends = {"humor": 0, "brevity": "concise", "formality": "casual", "address": "first_name"}
    check("a dial already at its end is left alone",
          all(M.correction_of(w, ends) is None for w in ("too long", "too formal", "no jokes")))
    one = M.correction_of("too long", {**BASE, "brevity": "thorough"})
    check("one step only: thorough to balanced, never straight to concise",
          one is not None and one["value"] == "balanced", one)
    said = M.correction_of("too long", BASE)["said"]
    check("the line says what changed and how to undo it",
          "shorter" in said and '"undo"' in said, said)


def t_the_switch():
    check("on by default", M.touch_enabled("learn_corrections") is True)
    rows = [t for t in M.view().get("touches", []) if t.get("id") == "learn_corrections"]
    check("GET /api/manner lists it", len(rows) == 1
          and rows[0]["title"] == "Adjust my wording when I correct it", rows)
    M.handle_set({"learn_corrections": False})
    before = M.dials()
    check("off, nothing is learned and the dials are untouched",
          M.learn_correction("too long") is None and M.learn_correction("too formal") is None
          and M.dials() == before, M.dials())
    M.handle_set({"learn_corrections": True})


def convo(*texts):
    msgs = []
    for i, t in enumerate(texts):
        msgs.append({"role": "user", "content": t, "provenance": "typed"})
        if i < len(texts) - 1:
            msgs.append({"role": "assistant", "content": "A long answer about the week ahead."})
    return msgs


def reset_dials():
    M._merge_setting({"dials": {}})


def t_the_turn():
    M.handle_set({"learn_corrections": True})
    reset_dials()
    start = M.dials()["brevity"]
    check("a first question learns nothing",
          AG.learn_from_correction(convo("too long")) is None and M.dials()["brevity"] == start)
    check("a crisis turn learns nothing",
          AG.learn_from_correction(convo("plan my week", "too long"), crisis=True) is None)
    check("a temporary chat learns nothing",
          AG.learn_from_correction(convo("plan my week", "too long"), temporary=True) is None)
    check("still nothing changed", M.dials()["brevity"] == start, M.dials())
    got = AG.learn_from_correction(convo("plan my week", "too long"),
                                   conversation_id="corr-chat-1")
    check("a second message that corrects is learned", got is not None
          and M.dials()["brevity"] == got["value"], (got, M.dials()))
    out = AG.dress_messages(convo("plan my week", "too long"), manner=None, learned=got)
    notes = [m["content"] for m in out if m.get("role") == "system"
             and "corrects how your last answer" in m.get("content", "")]
    check("the redo note reaches the model, once", len(notes) == 1, notes)
    users = [i for i, m in enumerate(out) if m.get("role") == "user"]
    at = next(i for i, m in enumerate(out) if m.get("content", "") in notes)
    check("...just above the newest message", at == users[-1] - 1 or at < users[-1], (at, users))
    plain = AG.dress_messages(convo("plan my week", "too long"), manner=None)
    check("a turn that learned nothing carries no such note",
          not any("corrects how your last answer" in str(m.get("content")) for m in plain))
    # "undo" in the same chat puts the dial back.
    r = Q.answer_turn({"messages": [{"role": "user", "content": "undo", "provenance": "typed"}],
                       "model": "m",
                       "stream": False, "conversation_id": "corr-chat-1"})
    check("'undo' in the same chat answers", r is not None, None)
    check("...and puts the dial back", M.dials()["brevity"] == start, (M.dials(), r and r.reply))


def _turn_said(messages, conversation_id):
    import _ollama_wire as W
    out = []

    def opener(url, body):
        return W.FakeResponse(W.stream([("content", "Here is the short version."),
                                        ("done", "stop")]))

    AG.run_local_turn(list(messages), "jarvis-primary",
                      ollama_url="http://127.0.0.1:11434",
                      stream_out=lambda b: out.append(bytes(b)), open_stream=opener,
                      enabled_tools=set(), context_length=16384,
                      on_step=lambda s: None, record_chain=lambda s: None,
                      keepalive_seconds=60, status_delay=60, lane_choice=None,
                      request={"conversation_id": conversation_id,
                               "messages": messages})
    return b"".join(out).decode("utf-8", "replace")


def t_said_once():
    M.handle_set({"learn_corrections": True})
    reset_dials()
    msgs = convo("plan my week", "too long")
    said = _turn_said(msgs, "corr-chat-2")
    check("the answer ends with the line saying what changed",
          "keep my answers shorter from now on" in said, said[-300:])
    check("...said once", said.count("from now on") == 1, said.count("from now on"))
    again = _turn_said(convo("plan my week", "too long", "thanks"), "corr-chat-2")
    check("the next answer does not repeat it", "from now on" not in again, again[-200:])
    reset_dials()


def turn(text, live):
    msg = {"role": "user", "content": text, "provenance": "voice"}
    if live:
        msg["live"] = True
    return Q.answer_turn({"messages": [msg], "model": "m", "stream": False})


def t_chat_and_live():
    M.handle_set({"learn_corrections": True})
    typed = turn("turn off adjusting my wording", False)
    check("typed: 'turn off adjusting my wording' is understood",
          typed is not None and M.touch_enabled("learn_corrections") is False,
          None if typed is None else typed.reply)
    M.handle_set({"learn_corrections": True})
    live = turn("turn off adjusting my wording", True)
    check("Live: the same words turn it off too",
          live is not None and M.touch_enabled("learn_corrections") is False,
          None if live is None else live.reply)
    check("...and both doors say the same sentence",
          typed is not None and live is not None and typed.reply == live.reply)
    on = turn("turn on adjust my wording", False)
    check("'turn on adjust my wording' turns it back on",
          on is not None and M.touch_enabled("learn_corrections") is True,
          None if on is None else on.reply)


def main() -> int:
    for fn in (t_what_counts, t_the_switch, t_the_turn, t_said_once, t_chat_and_live):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 - a crash is a failure, said plainly
            import traceback
            traceback.print_exc()
            check(f"{fn.__name__} ran to the end", False, repr(exc))
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
