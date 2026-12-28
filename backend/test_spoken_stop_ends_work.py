"""test_spoken_stop_ends_work.py - a bare spoken "stop" also ends Atlas's work.

    python -B backend/test_spoken_stop_ends_work.py

The owner's request of 2026-12-15: quick phrases like "Stop" that Atlas hears
ALWAYS - no "Hey Atlas" first - and acts on "even mid-answer or mid-task".
The stop-word model (jarvis_wakeword.spot_stop, 2026-09-24) already heard a
bare "stop", but it only silenced the reply being spoken. Now it also calls
jarvis_stop_all.stop_work(): the running task and the tools of the answer
being written stop, and nothing the owner turned on as a mode does.

What is proved here, with fakes only (no model, no microphone, no network):

  1. stop_work() stops a running task and the answer's tools, calls the
     windowless browser's stopper, and does NOT call focus, Live or screen
     watching's stoppers; with nothing running it says so and stops nothing.
  2. POST /api/stop_all with {"scope": "work"} is stop_work(); an empty body
     (and anything else) is still Stop everything.
  3. hear(): a wake-word clip that is "stop" while work runs -> stop: true AND
     stopped_work: true with the PC's sentence; with nothing running ->
     stop: true only, and stop_work() is never called; with
     [voice] stop_word_ends_work = false -> stop: true only; when Atlas said
     "stop" itself a moment ago (its own voice may be what was heard) ->
     nothing is stopped at all, as before.
  4. The same in Atlas Live, where the session itself keeps going.
  5. The [voice] stop_word_ends_work switch reads true unless it says false.
     (/api/voice/status is deliberately unchanged: its shape is pinned by
     three generated fixtures, and no app needs the switch yet.)

WHAT IT DOES NOT PROVE: that the model hears a real person's "stop" (the
stop word's own suite, test_stopword.py, measures that on synthetic voices),
or anything on a real microphone.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_stop_all.py", "jarvis_speech.py")

import jarvis_stop_all as SA  # noqa: E402
import jarvis_speech as S  # noqa: E402


class FakeTasks:
    """jarvis_task_control's two calls that stop_all/stop_work use."""

    def __init__(self, running=True):
        self._running = [{"tool": "browser_control"}] if running else []
        self.stops = []

    def running(self):
        return list(self._running)

    def handle_post(self, path, body, by=""):
        self.stops.append((path, by))
        if not self._running:
            return 409, {"error": "nothing running"}
        self._running = []
        return 200, {"stopping": True}


class Stoppers:
    """Registers one stopper per name and records which were called."""

    NAMES = ("focus", "live", "screen", "headless_browser")

    def __init__(self):
        self.called = []
        for name in self.NAMES:
            SA.register(name, self._make(name))

    def _make(self, name):
        def stop():
            self.called.append(name)
            return f"{name} stopped."
        return stop


class StopWork(unittest.TestCase):
    def setUp(self):
        SA._reset_for_tests()

    def tearDown(self):
        SA._reset_for_tests()

    def test_it_stops_the_task_and_the_answer_and_not_the_modes(self):
        st = Stoppers()
        tc = FakeTasks(running=True)
        mark = SA.begin_turn()
        out = SA.stop_work("desktop, a spoken stop", task_control=tc)
        SA.end_turn()
        self.assertEqual(out["scope"], "work")
        self.assertTrue(out["message"].startswith(SA.STOPPED_WORK))
        self.assertEqual(tc.stops, [("/api/task/stop", "desktop, a spoken stop")])
        self.assertTrue(SA.stopped_since(mark), "the answer's tools are latched off")
        self.assertEqual(st.called, ["headless_browser"],
                         "focus, Live and screen watching keep going")

    def test_with_nothing_running_it_says_so(self):
        out = SA.stop_work("phone", task_control=FakeTasks(running=False))
        self.assertEqual(out["stopped"], [])
        self.assertEqual(out["message"], SA.NOTHING)

    def test_work_running_reads_answers_and_tasks(self):
        self.assertFalse(SA.work_running(task_control=FakeTasks(running=False)))
        self.assertTrue(SA.work_running(task_control=FakeTasks(running=True)))
        SA.begin_turn()
        try:
            self.assertTrue(SA.work_running(task_control=FakeTasks(running=False)))
        finally:
            SA.end_turn()

    def test_stop_all_is_unchanged_and_still_ends_every_mode(self):
        st = Stoppers()
        SA.stop_all("this PC", task_control=FakeTasks(running=False))
        self.assertEqual(sorted(st.called), sorted(Stoppers.NAMES))


class Route(unittest.TestCase):
    def setUp(self):
        SA._reset_for_tests()

    def tearDown(self):
        SA._reset_for_tests()

    def _post(self, body):
        class H:
            def __init__(self):
                self.path = "/api/stop_all"
                self.headers = {}
                self.client_address = ("100.64.0.2", 5000)
                self.sent = None

            def do_POST(self):
                raise AssertionError("not this route")

            def _send(self, code, payload):
                self.sent = (code, payload)

        SA.install(H, origin_ok=lambda h: True, token_ok=lambda h: True,
                   read_body=lambda h: body)
        h = H()
        h.do_POST()
        return h.sent

    def test_scope_work_is_stop_work(self):
        st = Stoppers()
        code, out = self._post(b'{"scope": "work"}')
        self.assertEqual(code, 200)
        self.assertEqual(out.get("scope"), "work")
        self.assertNotIn("focus", st.called)

    def test_the_phones_spoken_stop_is_stop_work(self):
        st = Stoppers()
        with mock.patch.object(SA, "_spoken_stop_on", lambda: True):
            code, out = self._post(b'{"scope": "work", "spoken": true}')
        self.assertEqual((code, out.get("scope")), (200, "work"))
        self.assertNotIn("off", out)
        self.assertNotIn("focus", st.called)

    def test_the_phones_spoken_stop_obeys_the_switch(self):
        st = Stoppers()
        with mock.patch.object(SA, "_spoken_stop_on", lambda: False):
            code, out = self._post(b'{"scope": "work", "spoken": true}')
        self.assertEqual(code, 200)
        self.assertTrue(out["off"])
        self.assertEqual(out["stopped"], [])
        self.assertEqual(st.called, [])

    def test_the_switch_is_not_asked_without_spoken(self):
        with mock.patch.object(SA, "_spoken_stop_on", lambda: False):
            code, out = self._post(b'{"scope": "work"}')
        self.assertNotIn("off", out)

    def test_an_empty_or_other_body_is_still_stop_everything(self):
        for body in (b"", b"{}", b'{"scope": "everything"}', b"not json scope",
                     b'["scope"]'):
            SA._reset_for_tests()
            st = Stoppers()
            code, out = self._post(body)
            self.assertEqual(code, 200, body)
            self.assertNotIn("scope", out, body)
            self.assertIn("focus", st.called, body)


class Hear(unittest.TestCase):
    """hear() with just enough fakes that the stop decision is the question."""

    def setUp(self):
        SA._reset_for_tests()
        S._reset_speaking_for_tests()
        self._stops = []
        self.stop_work_calls = []
        self.running = True
        self.cfg = {}
        p = mock.patch.object(S, "_read_wav", lambda raw: ([0] * 8000, 16000))
        self._stops.append(p)
        for name, value in {
            "_speech_span": lambda *a, **k: "skip",
            "_has_print": lambda mic: True,
            "_min_command_seconds": lambda: 0,
            "_wake_enabled": lambda: True,
            "_take_awake": lambda mic=None: False,
            "_question_open": lambda mic="": False,
            "_note_for_history": lambda *a, **k: None,
            "_flow": lambda *a, **k: None,
            "_note_timing": lambda *a, **k: None,
            "jarvis_live": None,
            "_cfg": lambda key, default=None: self.cfg.get(key, default),
        }.items():
            self._stops.append(mock.patch.object(S, name, value))

        class _Stop:
            ran = True
            heard = True

        class _W:
            @staticmethod
            def spot_stop(samples, rate):
                return _Stop()

        self._stops.append(mock.patch.object(S, "jarvis_wakeword", _W))
        self._stops.append(mock.patch.object(
            SA, "work_running", lambda **k: self.running))
        real = SA.stop_work

        def spy(by="", **k):
            self.stop_work_calls.append(by)
            return real(by, task_control=FakeTasks(running=self.running))
        self._stops.append(mock.patch.object(SA, "stop_work", spy))
        for p in self._stops:
            p.start()

    def tearDown(self):
        for p in reversed(self._stops):
            p.stop()
        SA._reset_for_tests()
        S._reset_speaking_for_tests()
        with S._SAYS_LOCK:
            S._RECENT_SAYS.clear()

    def test_stop_while_work_runs_ends_it(self):
        h = S.hear(b"clip", source="wake_word", mic="desktop").as_dict()
        self.assertTrue(h["stop"])
        self.assertTrue(h["stopped_work"])
        self.assertTrue(h["stopped_said"].startswith(SA.STOPPED_WORK))
        self.assertEqual(self.stop_work_calls, ["desktop, a spoken stop"])
        self.assertEqual(h["text"], "", "never transcribed")

    def test_stop_mid_answer_while_speaking_still_works(self):
        S._mark_speaking("desktop", 1.0)
        h = S.hear(b"clip", source="wake_word", mic="desktop")
        self.assertTrue(h.stop)
        self.assertTrue(h.stopped_work)

    def test_with_nothing_running_it_only_silences_speech(self):
        self.running = False
        h = S.hear(b"clip", source="wake_word", mic="desktop")
        self.assertTrue(h.stop)
        self.assertFalse(h.stopped_work)
        self.assertEqual(h.stopped_said, "")
        self.assertEqual(self.stop_work_calls, [], "nothing to stop: not even asked")

    def test_the_switch_off_keeps_the_old_behaviour(self):
        for off in (False, "false", "off"):
            self.cfg = {S.STOP_ENDS_WORK_KEY: off}
            self.stop_work_calls.clear()
            h = S.hear(b"clip", source="wake_word", mic="desktop")
            self.assertTrue(h.stop, off)
            self.assertFalse(h.stopped_work, off)
            self.assertEqual(self.stop_work_calls, [], off)

    def test_atlas_saying_stop_itself_stops_nothing(self):
        S._remember_said("I will stop the timer now.", mic="desktop")
        h = S.hear(b"clip", source="wake_word", mic="desktop")
        self.assertFalse(h.stop)
        self.assertTrue(h.stop_ignored)
        self.assertFalse(h.stopped_work)
        self.assertEqual(self.stop_work_calls, [])

    def test_a_stop_work_failure_never_loses_the_speech_stop(self):
        def boom(**k):
            raise RuntimeError("no")
        with mock.patch.object(SA, "work_running", boom):
            h = S.hear(b"clip", source="wake_word", mic="phone")
        self.assertTrue(h.stop)
        self.assertFalse(h.stopped_work)

    def test_the_switch_reads_true_unless_it_says_false(self):
        self.assertTrue(S._stop_ends_work_on())
        self.cfg = {S.STOP_ENDS_WORK_KEY: False}
        self.assertFalse(S._stop_ends_work_on())


class InLive(unittest.TestCase):
    """The Live path: "stop" ends the work and the session keeps going."""

    def test_live_stop_ends_work_and_keeps_live(self):
        self.assertIn("**_stop_work(mic), **_live_fields(mic)", Path(S.__file__).read_text(
            encoding="utf-8"), "the Live stop carries the same fields")
        # jarvis_live registers as "live", jarvis_screen as "screen", focus as
        # "focus": none of them is work a bare "stop" may end.
        self.assertEqual(SA.WORK_STOPPERS, ("headless_browser", "phone_app_control"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
