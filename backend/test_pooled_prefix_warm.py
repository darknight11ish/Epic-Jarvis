"""test_pooled_prefix_warm.py - the pooled lane's prefix warm-up (2026-12-09).

    py -3 backend/test_pooled_prefix_warm.py

WHY. General (gemma4 26B) runs on the POOLED lane, whose turns are sent to
Ollama's native /api/chat naming the window, because /v1 ignores
`options.num_ctx` and was measured re-creating a resident runner at 8,192
(2026-11-15). `warm_prefix` (the warm-up that reads the rules and tool list in
before the first question) went to /v1 on EVERY lane, so on the pooled lane it
risked that very reload, and nothing warmed the prefix after a preset loaded
the model. What this proves, with no network and no Ollama (the send seam is a
recording stub):

  - on the pooled lane the warm-up goes to /api/chat with the lane's window and
    one token of answer, as a pooled turn is sent; nothing from /v1 leaks in;
  - when the pooled lane's window is unknown NOTHING is sent;
  - every other lane keeps today's /v1 request, byte for byte, with no options;
  - warm_after_preset starts the warm-up on the pooled lane only, never raises;
  - the preset apply starts it after a successful apply only, never in a suite
    run, never on a failed apply, and never lets an error out.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ["OPENJARVIS_CONFIG_DIR"] = tempfile.mkdtemp(prefix="pooled-prefix-warm-")
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_agent.py", "jarvis_presets.py")
import jarvis_agent as AG  # noqa: E402
import jarvis_presets as P  # noqa: E402

PASSED, FAILED = [], []
MODEL = "gemma4:26b-a4b-it-qat"
URL = "http://127.0.0.1:11450"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def run_warm(url, window, model=MODEL):
    sent = []
    real = AG._pooled_turn_window
    real_on, real_standby, real_tasks = AG.warm_prefix_on, AG._power_is_standby, AG._tasks_running
    AG._pooled_turn_window = lambda u: window
    AG.warm_prefix_on = lambda: True
    AG._power_is_standby = lambda: False
    AG._tasks_running = lambda: False
    try:
        out = AG.warm_prefix(model, ollama_url=url, enabled_tools=set(), why="t",
                             send=lambda u, b, c: sent.append((u, b)),
                             model_waking=lambda u, m: False)
    finally:
        AG._pooled_turn_window = real
        AG.warm_prefix_on, AG._power_is_standby, AG._tasks_running = real_on, real_standby, real_tasks
    return out, sent


def main():
    out, sent = run_warm(URL, (True, 32768))
    check("pooled lane: the warm-up is sent", out["state"] == "warmed" and len(sent) == 1, str(out))
    u, b = sent[0] if sent else ("", {})
    check("pooled lane: it goes to native /api/chat", u == URL + "/api/chat", u)
    check("pooled lane: it names the lane's window",
          (b.get("options") or {}).get("num_ctx") == 32768, str(b.get("options")))
    check("pooled lane: one token of answer", (b.get("options") or {}).get("num_predict") == 1)
    check("pooled lane: no /v1-only fields", "stream_options" not in b and "max_tokens" not in b)
    msgs = b.get("messages") or []
    check("pooled lane: the question is the one warm word",
          bool(msgs) and msgs[-1] == {"role": "user", "content": AG.WARM_WORD})

    out, sent = run_warm(URL, (True, None))
    check("pooled lane, window unknown: nothing is sent",
          out["state"] == "skipped" and not sent, str(out))

    out, sent = run_warm("http://127.0.0.1:11436", (False, None), "jarvis-primary")
    u, b = sent[0] if sent else ("", {})
    check("everyday lane: still /v1/chat/completions", u.endswith("/v1/chat/completions"), u)
    check("everyday lane: no options field, as before", "options" not in b and b.get("max_tokens") == 1)

    started = []
    real = AG._pooled_turn_window
    AG._pooled_turn_window = lambda u: (True, 32768)
    try:
        got = AG.warm_after_preset(MODEL, URL, spawn=started.append)
        check("after a preset on the pooled lane: the warm-up is started",
              got["state"] == "started" and len(started) == 1, str(got))
        AG._pooled_turn_window = lambda u: (False, None)
        started.clear()
        got = AG.warm_after_preset(MODEL, "http://127.0.0.1:11436", spawn=started.append)
        check("after a preset on another lane: nothing", got["state"] == "skipped" and not started)
        check("no model: nothing, no error", AG.warm_after_preset("", URL)["state"] == "skipped")

        def boom(u):
            raise RuntimeError("x")
        AG._pooled_turn_window = boom
        check("an error inside never escapes", AG.warm_after_preset(MODEL, URL)["state"] == "failed")
    finally:
        AG._pooled_turn_window = real

    calls = []
    real_w = AG.warm_after_preset
    AG.warm_after_preset = lambda m, u, **k: calls.append((m, u))
    saved = os.environ.pop("JARVIS_SUITE_RUNNING", None)
    try:
        ok = (200, {"ok": True, "model": MODEL, "base_url": URL})
        P._warm_after_apply(ok)
        check("a good apply starts the warm-up", calls == [(MODEL, URL)], str(calls))
        calls.clear()
        P._warm_after_apply((200, {"ok": False, "model": MODEL, "base_url": URL}))
        P._warm_after_apply((500, {"ok": True, "model": MODEL, "base_url": URL}))
        P._warm_after_apply((200, {"ok": True}))
        P._warm_after_apply("garbage")
        check("a failed or odd apply starts nothing", not calls, str(calls))
        os.environ["JARVIS_SUITE_RUNNING"] = "1"
        P._warm_after_apply(ok)
        check("a suite run never starts it", not calls, str(calls))
    finally:
        AG.warm_after_preset = real_w
        os.environ.pop("JARVIS_SUITE_RUNNING", None)
        if saved is not None:
            os.environ["JARVIS_SUITE_RUNNING"] = saved

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
