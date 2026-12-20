"""test_hands_off.py - "Hands off, you take over" (2026-12-19).

    python3 backend/test_hands_off.py

Proves: the switch is OFF by default and "ask" is the default after a takeover;
Atlas's own (injected) clicks and keys never count, a bumped mouse does not, a
plain pointer move during Atlas's own step does not, but a real click or key
does; with "ask" a takeover pauses the run before its next step; with "resume"
it waits for stillness, then carries on, and gives up (pauses) after the
longest wait; Esc twice ends the job and a lone Esc only pauses; the job's own
Stop comes first; the run's result carries the owner's reason; through the real
jarvis_ui_control.run a takeover stops before step 2 and Esc twice stops the
job; with the switch off the agent's control_computer runs exactly as before;
the route and the registry rows change the switch and the choice; nothing is
written but the switch; the hooks are only made for a running job; and the
module is ASCII and its twin matches.
"""
from __future__ import annotations

import ast
import os
import sys
import tempfile
import traceback
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-handsoff-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_hands_off.py", "jarvis_ui_control.py", "jarvis_settings_registry.py")

import jarvis_hands_off as H  # noqa: E402
import jarvis_ui_control as U  # noqa: E402

PASSED, FAILED = [], []


def case(name):
    def wrap(fn):
        try:
            fn()
            PASSED.append(name)
            print(f"ok    {name}")
        except Exception:
            FAILED.append(name)
            print(f"FAIL  {name}")
            traceback.print_exc()
        return fn
    return wrap


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


def _tree(name):
    return ast.parse((HERE / name).read_text(encoding="utf-8"))


def _called(call):
    f = call.func
    return f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")


def reset():
    p = H.file_path()
    if p.exists():
        p.unlink()


@case("OFF by default, and 'ask' is the default after a takeover")
def _():
    reset()
    assert H.enabled() is False
    assert H.after() == "ask"
    v = H.view()
    assert v["enabled"] is False and v["after"] == "ask"
    # A damaged file is OFF too.
    H.file_path().parent.mkdir(parents=True, exist_ok=True)
    H.file_path().write_text("{not json", encoding="utf-8")
    assert H.enabled() is False and H.after() == "ask"
    reset()


@case("the switch and the choice are saved, and an unknown choice is refused")
def _():
    reset()
    out = H.set_enabled(True)
    assert out["enabled"] is True and "Esc twice" in out["said"]
    out = H.set_after("resume")
    assert out["after"] == "resume" and out["enabled"] is True
    try:
        H.set_after("whenever")
        raise AssertionError("an unknown choice was saved")
    except H.Refused:
        pass
    assert H.after() == "resume"
    H.set_enabled(False)
    assert H.after() == "resume", "turning it off keeps the choice"
    reset()


@case("Atlas's own clicks and keys never count")
def _():
    w = H.Watch()
    w.feed_mouse(injected=True, moved=False)
    w.feed_mouse(injected=True, moved=True, x=0, y=0)
    w.feed_mouse(injected=True, moved=True, x=500, y=500)
    w.feed_key(injected=True, vk=0x41)
    w.feed_key(injected=True, vk=H.VK_ESCAPE)
    w.feed_key(injected=True, vk=H.VK_ESCAPE)
    assert not w.touched and not w.hard_stopped
    assert w.checkpoint() is None


@case("a bumped mouse is not a takeover, a real move is")
def _():
    w = H.Watch()
    w.feed_mouse(injected=False, moved=True, x=100, y=100)   # first sample only
    w.feed_mouse(injected=False, moved=True, x=103, y=102)   # under MOVE_PX
    assert not w.touched
    w.feed_mouse(injected=False, moved=True, x=100 + H.MOVE_PX, y=100)
    assert w.touched


@case("during Atlas's own step a pointer MOVE is ignored, a real click is not")
def _():
    w = H.Watch()
    w.acting(True)
    w.feed_mouse(injected=False, moved=True, x=0, y=0)
    w.feed_mouse(injected=False, moved=True, x=900, y=900)
    assert not w.touched
    w.feed_mouse(injected=False, moved=False)
    assert w.touched
    w2 = H.Watch()
    w2.acting(True)
    w2.feed_key(injected=False, vk=0x41)
    assert w2.touched


@case("a key release alone is not a takeover")
def _():
    w = H.Watch()
    w.feed_key(injected=False, vk=0x41, down=False)
    assert not w.touched


@case("'ask': a takeover pauses before the next step, with the owner's reason")
def _():
    w = H.Watch(mode="ask")
    assert w.checkpoint() is None
    w.feed_key(injected=False, vk=0x41)
    assert w.checkpoint() == "pause"
    out = H.explain({"ok": False, "paused": True, "reason": "paused by request"}, w)
    assert out["reason"] == H.TOOK_OVER_ASK_WORDS and out["hands_off"] == "took_over"


@case("'resume': waits for stillness, says so once, then carries on")
def _():
    c = Clock()
    told = []
    w = H.Watch(mode="resume", clock=c, sleep=c.sleep)
    w.feed_mouse(injected=False, moved=False)
    start = c.t
    assert w.checkpoint(tell=told.append) is None
    assert c.t - start >= H.RESUME_AFTER_S - 1e-9
    assert told == [H.WAITING_WORDS]
    assert not w.touched, "the takeover was answered by carrying on"
    assert w.checkpoint() is None


@case("'resume': input during the wait restarts the wait")
def _():
    c = Clock()
    w = H.Watch(mode="resume", clock=c)
    w.feed_mouse(injected=False, moved=False)
    pokes = [1]

    def sleep(s):
        c.sleep(s)
        if pokes and c.t - 100.0 >= 2.0:
            pokes.pop()
            w.feed_key(injected=False, vk=0x41)   # still typing 2 s in

    w._sleep = sleep
    assert w.checkpoint() is None
    assert c.t - 100.0 >= 2.0 + H.RESUME_AFTER_S - 1e-6


@case("'resume': gives up and pauses after the longest wait")
def _():
    c = Clock()
    w = H.Watch(mode="resume", clock=c, max_wait_s=5.0)

    def sleep(s):
        c.sleep(s)
        w.feed_key(injected=False, vk=0x41)   # never stops typing

    w._sleep = sleep
    w.feed_key(injected=False, vk=0x41)
    assert w.checkpoint() == "pause"
    assert H.explain({"ok": False}, w)["reason"] == H.TOOK_OVER_WAITED_WORDS


@case("Esc twice ends the job; one Esc, or two far apart, only pauses")
def _():
    c = Clock()
    w = H.Watch(clock=c)
    w.feed_key(injected=False, vk=H.VK_ESCAPE)
    c.t += H.DOUBLE_ESC_S + 0.5
    w.feed_key(injected=False, vk=H.VK_ESCAPE)
    assert not w.hard_stopped
    assert w.checkpoint() == "pause"
    w2 = H.Watch(clock=c)
    w2.feed_key(injected=False, vk=H.VK_ESCAPE)
    c.t += 0.3
    w2.feed_key(injected=False, vk=H.VK_ESCAPE)
    assert w2.hard_stopped and w2.checkpoint() == "stop"
    assert H.explain({"ok": False}, w2)["reason"] == H.HARD_STOP_WORDS


@case("Esc twice during a 'resume' wait ends the job at once")
def _():
    c = Clock()
    w = H.Watch(mode="resume", clock=c)
    w.feed_key(injected=False, vk=0x41)

    def sleep(s):
        c.sleep(s)
        w.feed_key(injected=False, vk=H.VK_ESCAPE)

    w._sleep = sleep
    assert w.checkpoint() == "stop"


@case("the job's own Stop and pause come first")
def _():
    w = H.Watch()
    w.feed_key(injected=False, vk=0x41)
    assert w.checkpoint(lambda: "stop") == "stop"
    assert w.checkpoint(lambda: "pause") == "pause"
    assert w.why == "", "the owner's reason is not claimed for the job's own signal"


@case("a finished run and an untouched run keep their own result")
def _():
    w = H.Watch()
    done = {"ok": True, "done": [], "not_run": []}
    assert H.explain(done, w) is done
    other = {"ok": False, "reason": "step 2 no longer matches"}
    assert H.explain(other, w) == other
    assert H.explain(other, None) is other


def _plan(n=3):
    steps = [U.Step(window="Notepad", control=f"Button {i}", automation_id=f"b{i}",
                    action="click") for i in range(1, n + 1)]
    return U.Plan(goal="test", window="Notepad", steps=steps)


TREE = [{"name": f"Button {i}", "automation_id": f"b{i}", "enabled": True,
         "control_type": "ButtonControl"} for i in range(1, 4)]


@case("through the real run(): a takeover after step 1 stops before step 2")
def _():
    acted = []
    session = H.Session(mode="ask", hooks=lambda w: None)

    def actor(step):
        acted.append(step.control)
        if step.control == "Button 1":
            session.watch.feed_key(injected=False, vk=0x41)

    result = U.run(_plan(), read=lambda _w: TREE, act=session.act(actor),
                   checkpoint=session.checkpoint, audit=lambda *_a: None, approved=True)
    result = session.explain(result)
    session.close()
    assert acted == ["Button 1"], acted
    assert result["ok"] is False and result.get("paused") is True
    assert result["reason"] == H.TOOK_OVER_ASK_WORDS
    assert [s["control"] for s in result["not_run"]] == ["Button 2", "Button 3"]
    assert "hands_off_note" in result, "no hooks: the result says it ran without listening"


@case("through the real run(): Esc twice stops the job")
def _():
    acted = []
    session = H.Session(mode="resume", hooks=lambda w: object())

    def actor(step):
        acted.append(step.control)
        session.watch.feed_key(injected=False, vk=H.VK_ESCAPE)
        session.watch.feed_key(injected=False, vk=H.VK_ESCAPE)

    result = session.explain(U.run(_plan(), read=lambda _w: TREE, act=session.act(actor),
                                   checkpoint=session.checkpoint,
                                   audit=lambda *_a: None, approved=True))
    assert acted == ["Button 1"]
    assert result["reason"] == H.HARD_STOP_WORDS and not result.get("paused")
    assert "hands_off_note" not in result


@case("through the real run(): Atlas's own clicks never pause it")
def _():
    acted = []
    session = H.Session(mode="ask", hooks=lambda w: object())

    def actor(step):
        acted.append(step.control)
        session.watch.feed_mouse(injected=True, moved=False)
        session.watch.feed_mouse(injected=False, moved=True, x=0, y=0)
        session.watch.feed_mouse(injected=False, moved=True, x=400, y=400)

    result = U.run(_plan(), read=lambda _w: TREE, act=session.act(actor),
                   checkpoint=session.checkpoint, audit=lambda *_a: None, approved=True)
    assert result["ok"] is True and len(acted) == 3


@case("with the switch off there is no session, so the job runs as before")
def _():
    reset()
    assert H.session_for_run(lambda: None) is None
    H.set_enabled(True)
    made = []
    s = H.session_for_run(lambda: None, hooks=lambda w: made.append(w) or object())
    assert s is not None and made and s.listening
    s.close()
    reset()


@case("the hooks are made only for a running job, and taken out at close")
def _():
    events = []

    class Hooks:
        def stop(self):
            events.append("stop")

    s = H.Session(hooks=lambda w: events.append("start") or Hooks())
    assert events == ["start"]
    s.close()
    s.close()
    assert events == ["start", "stop"], "taken out once"
    calls = [n for n in ast.walk(_tree("jarvis_hands_off.py"))
             if isinstance(n, ast.Call) and _called(n) == "SetWindowsHookExW"]
    assert len(calls) == 2, "one mouse hook and one keyboard hook"
    # With no hooks given, a session asks for the real ones, with its own watch.
    seen, real = [], H._default_hooks
    H._default_hooks = lambda watch: seen.append(watch) or None
    try:
        s = H.Session()
        assert seen == [s.watch] and not s.listening
    finally:
        H._default_hooks = real


@case("the agent's control_computer wraps the run only through session_for_run")
def _():
    fn = next(n for n in ast.walk(_tree("jarvis_agent.py"))
              if isinstance(n, ast.FunctionDef) and n.name == "_run_control_computer")
    calls = [n for n in ast.walk(fn) if isinstance(n, ast.Call)]
    assert any(_called(n) == "session_for_run" for n in calls)
    assert any(_called(n) == "close" for t in ast.walk(fn) if isinstance(t, ast.Try)
               for part in t.finalbody for n in ast.walk(part) if isinstance(n, ast.Call))
    assert any(k.arg == "checkpoint" and isinstance(k.value, ast.Name)
               and k.value.id == "checkpoint" for n in calls for k in n.keywords), \
        "the plain run is kept for the switch off"


@case("the route reads and changes, and refuses a bad body")
def _():
    reset()
    code, out = H.handle("GET")
    assert code == 200 and out["enabled"] is False
    code, out = H.handle("POST", {"enabled": True, "after": "resume"})
    assert code == 200 and out["enabled"] is True and out["after"] == "resume"
    assert H.handle("POST", {"enabled": "yes"})[0] == 400
    assert H.handle("POST", {"after": "later"})[0] == 400
    assert H.handle("PUT")[0] == 405
    reset()


@case("the registry rows change the switch and the choice, at once, no card")
def _():
    import jarvis_settings_registry as R
    reset()
    row = next(b for b in R.BOOL_SETTINGS if b.key == "hands_off_enabled")
    assert row.section == "hands-off"
    out = row.set(True)
    assert out.ok and H.enabled() is True
    choice = next(c for c in R.CHOICE_SETTINGS if c.key == "hands_off_after")
    assert choice.options()["carry on by itself"] == "resume"
    assert choice.set("resume").ok and H.after() == "resume"
    assert choice.now() == "resume" or "carry on" in str(choice.now())
    assert row.set(False).ok and H.enabled() is False
    import jarvis_feature_guide as G
    assert "hands_off_enabled" in G.CARD_FREE_SWITCHES
    reset()


@case("nothing is written but the switch file")
def _():
    reset()
    before = sorted(p.name for p in H.file_path().parent.glob("*")) \
        if H.file_path().parent.exists() else []
    w = H.Watch()
    for _ in range(5):
        w.feed_key(injected=False, vk=0x41)
        w.feed_mouse(injected=False, moved=False)
    w.checkpoint()
    after = sorted(p.name for p in H.file_path().parent.glob("*")) \
        if H.file_path().parent.exists() else []
    assert before == after
    used = set()
    for node in ast.walk(_tree("jarvis_hands_off.py")):
        if isinstance(node, ast.Name):
            used.add(node.id)
        elif isinstance(node, ast.alias):
            used.add(node.name)
    assert not used & {"audit", "logging", "jarvis_audit"}


@case("the module is ASCII and its twin matches")
def _():
    src = (HERE / "jarvis_hands_off.py").read_bytes()
    src.decode("ascii")
    twin = HERE.parent / "jarvis-backend" / "jarvis_hands_off.py"
    assert twin.read_bytes() == src


if __name__ == "__main__":
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    sys.exit(1 if FAILED else 0)
