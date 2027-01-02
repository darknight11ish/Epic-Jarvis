"""The chat model is loaded when Atlas starts (plan batch 8, speed fix 1).

Before this, a PC restart left nothing loaded unless a start-up preset was set,
so the first question waited 20 to 50 seconds. The load asks for one throwaway
word on /api/chat, naming no context size, which loads the model exactly as the
first real question would (a load with an empty prompt can load it at Ollama's
small default - see jarvis_power_switch). No socket, model or card here.
"""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import _base  # noqa: E402
_base.put_on_path(_base.folder("jarvis_models.py"))
import jarvis_presets as P  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok   " if cond else "FAIL ") + name + (f"\n        {detail}" if detail and not cond else ""))


class FakeOllama:
    def __init__(self, ps_answers, url="http://127.0.0.1:11436"):
        self.url = url
        self._ps = list(ps_answers)
        self.posts = []

    def ps(self):
        return self._ps.pop(0) if len(self._ps) > 1 else self._ps[0]

    def _post(self, path, body, timeout):
        self.posts.append((path, body))
        return {}


def run(ollama, **kw):
    kw.setdefault("model", "qwen3.5:9b")
    kw.setdefault("why_not", lambda: "")
    kw.setdefault("sleep", lambda s: None)
    return P.warm_chat_model(ollama=ollama, **kw)


def t_loads_the_chat_model_without_naming_a_context():
    o = FakeOllama([[]])
    got = run(o)
    check("an empty Ollama gets one load", got["state"] == "ready" and len(o.posts) == 1, got)
    if not o.posts:
        return
    path, body = o.posts[0]
    check("it is a chat request, not a promptless generate",
          path == "/api/chat" and body.get("messages"), (path, body))
    check("for the chat model, one word, not streamed",
          body["model"] == "qwen3.5:9b" and body["stream"] is False
          and body["options"] == {"num_predict": 1}, body)
    check("it names no context and no keep_alive",
          "num_ctx" not in body["options"] and "keep_alive" not in body, body)


def t_waits_for_ollama_to_come_up():
    o = FakeOllama([None, None, []])
    got = run(o)
    check("Ollama not up yet at logon is waited for",
          got["state"] == "ready" and len(o.posts) == 1, got)


def t_gives_up_quietly():
    o = FakeOllama([None])
    got = run(o, tries=3)
    check("Ollama never answering loads nothing and says why",
          got["state"] == "skipped" and not o.posts and got["why"], got)


def t_never_swaps_a_model_out():
    o = FakeOllama([["gemma4:26b"]])
    got = run(o)
    check("a model already loaded is left alone",
          got["state"] == "skipped" and not o.posts, got)


def t_respects_standby_and_rest_hours():
    o = FakeOllama([[]])
    got = run(o, why_not=lambda: "your rest hours are on now")
    check("standby or rest hours: nothing is loaded",
          got["state"] == "skipped" and not o.posts and "rest hours" in got["why"], got)


def t_never_the_three_card_lane():
    o = FakeOllama([[]])
    real = P.is_pooled_lane
    P.is_pooled_lane = lambda url: True
    try:
        got = run(o)
    finally:
        P.is_pooled_lane = real
    check("the three-card lane, whose size each request names, is not loaded",
          got["state"] == "skipped" and not o.posts, got)


def t_a_preset_applied_during_the_wait_wins():
    import jarvis_power_switch as PS
    names = iter(["old-model", "new-model"])
    real = PS.chat_model
    PS.chat_model = lambda: next(names, "new-model")
    o = FakeOllama([None, []])
    try:
        got = run(o, model=None)
    finally:
        PS.chat_model = real
    check("the chat model changing while we waited loads nothing",
          got["state"] == "skipped" and not o.posts, got)


def t_never_a_cloud_model_or_a_far_server():
    o = FakeOllama([[]])
    check("an Ollama cloud model is not asked",
          run(o, model="gpt-oss:120b-cloud")["state"] == "skipped" and not o.posts)
    far = FakeOllama([[]], url=None)
    check("a server that is not this PC is not asked",
          run(far)["state"] == "skipped" and not far.posts)
    check("no known model loads nothing",
          run(FakeOllama([[]]), model="")["state"] == "skipped")


def t_a_test_run_never_reaches_a_real_server():
    """On the owner's PC OLLAMA_URL names the live lane: a suite that reaches
    install() must not load a model there."""
    saved = os.environ.get("JARVIS_SUITE_RUNNING")
    os.environ["JARVIS_SUITE_RUNNING"] = "1"
    try:
        got = P.warm_chat_model(model="qwen3.5:9b", why_not=lambda: "", sleep=lambda s: None)
    finally:
        if saved is None:
            os.environ.pop("JARVIS_SUITE_RUNNING", None)
        else:
            os.environ["JARVIS_SUITE_RUNNING"] = saved
    check("a test run with no server of its own asks none",
          got["state"] == "skipped" and "test run" in got["why"], got)


def t_install_asks_for_it():
    """With no start-up preset and nothing lost, install()'s start step must
    still load the chat model."""
    asked = []
    saved = (P.startup_preset, P._lost_lane_preset, P.reconcile_after_restart,
             P._start_warm_check)
    P.startup_preset = lambda: ""
    P._lost_lane_preset = lambda probe=None: ""
    P.reconcile_after_restart = lambda **k: {"changed": False, "why": ""}
    P._start_warm_check = lambda: asked.append(1) or True
    try:
        P._run_start_step()
    finally:
        (P.startup_preset, P._lost_lane_preset, P.reconcile_after_restart,
         P._start_warm_check) = saved
    check("no start-up preset: the chat model is still loaded", asked == [1], asked)


def t_a_failed_startup_preset_still_loads_the_chat_model():
    asked = []
    saved = (P.apply_startup_preset, P.warm_chat_model, P._record_load)
    P.apply_startup_preset = lambda: {"changed": False, "startup_error": "no",
                                      "startup_applied": False, "preset": "general", "why": "no"}
    P.warm_chat_model = lambda **k: asked.append(1) or {"state": "ready"}
    P._record_load = lambda *a, **k: None
    try:
        P._startup_check_in_background()
        check("a start-up preset that fails still leaves a loaded model", asked == [1], asked)
        asked.clear()
        P.apply_startup_preset = lambda: {"changed": True, "startup_applied": True, "why": "ok"}
        P._startup_check_in_background()
        check("one that loaded is not followed by a second load", asked == [], asked)
    finally:
        P.apply_startup_preset, P.warm_chat_model, P._record_load = saved


def main() -> int:
    for name, fn in sorted(globals().items()):
        if name.startswith("t_") and callable(fn):
            try:
                fn()
            except Exception as exc:
                check(name, False, f"{type(exc).__name__}: {exc}")
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
