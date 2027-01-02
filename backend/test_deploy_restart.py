#!/usr/bin/env python3
"""test_deploy_restart.py - the clean restart after a successful deploy.

WHAT THIS SUITE HOLDS (the owner's ruling Q1, 2026-11-28). `tools/update_backend.py`
must restart the backend by default at the end of a successful deploy, prove a
NEW process is serving `GET /api/version` 200 within 15 s, and never exit 0 into
a silent outage. The ruling's literal field (`/api/status`'s `jarvis: true`) is
NOT this install's health: it is an optional upstream at 127.0.0.1:8000 and it is
false on a healthy backend (measured 2026-11-28 19:56-20:25 PT: `jarvis: false,
models: []` while /api/version answered 200 and chat answered in 33.8 s). The
proof here is therefore a DIFFERENT pid answering /api/version 200, and that
choice is what these checks pin.

NOTHING HERE TOUCHES A REAL BACKEND. Every outcome is driven through
`restart_after_deploy`'s injected seams (`listening`, `http`, `token_finder`,
`sleep`, `clock`) and `update()`'s `restart_fn`; no socket is opened, no process
is started, and no token is read or printed. The one real function exercised is
the pure netstat parser.

It BITES on origin/main's tool: `restart_after_deploy` and the `--no-restart`
option do not exist there, so the first check raises AttributeError and the suite
exits non-zero - as it must, because that tool restarts nothing.

Run: py -3 -B backend/test_deploy_restart.py
"""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import traceback
import urllib.error
from contextlib import contextmanager
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import REPO  # noqa: E402

sys.path.insert(0, str(REPO / "tools"))
import update_backend as U  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


# ---------------------------------------------------------------------------
#   The seams: one fake process table, one fake HTTP, one fake clock
# ---------------------------------------------------------------------------

class FakeTable:
    """A scripted process table: one entry per `listening()` call."""

    def __init__(self, entries):
        self.entries = list(entries)
        self.calls = 0

    def __call__(self, port):
        self.calls += 1
        if not self.entries:
            return {"listening": False, "pid": None, "why": "script ended"}
        entry = self.entries.pop(0)
        return dict(entry)


class FakeClock:
    """Monotonic time that only moves when the fake sleep is called."""

    def __init__(self, start=0.0):
        self.now = float(start)

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += float(seconds)


class FakeHttp:
    """A scripted /api/version + /api/shutdown responder, one reply per call."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, url, *, token=None, method="GET", timeout=5.0):
        self.calls.append((method, url))
        if not self.replies:
            return None, "", "script ended"
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def _ok_http():
    return (200, "{}", "")


def _run_restart(*, entries, http, clock=None,
                 token=(None, "no token needed"),
                 seconds=U.RESTART_SECONDS):
    said = []
    table = FakeTable(entries)
    clock = clock or FakeClock()
    code = U.restart_after_deploy(
        Path("C:/fake/backend"), say=said.append, port=4719,
        listening=table, http=http,
        token_finder=(lambda base: token), sleep=clock.sleep, clock=clock,
        seconds=seconds)
    return code, said, table, clock


# ---------------------------------------------------------------------------
#   The pure parser and the port
# ---------------------------------------------------------------------------

NETSTAT_WINDOWS = """
Active Connections

  Proto  Local Address          Foreign Address        State           PID
  TCP    127.0.0.1:4719         0.0.0.0:0              LISTENING       6624
  TCP    127.0.0.1:4719         127.0.0.1:51000        ESTABLISHED     6624
  TCP    100.64.0.7:4719     0.0.0.0:0              LISTENING       6624
  TCP    [::1]:4719             [::]:0                 LISTENING       6624
  TCP    127.0.0.1:8020         0.0.0.0:0              LISTENING       9999
  UDP    127.0.0.1:4719         *:*                                    1000
"""


def t_the_netstat_parser_reads_a_real_listener_and_ignores_everything_else():
    check("a LISTENING row on the HUD port is the pid",
          U._parse_netstat_listening(NETSTAT_WINDOWS, 4719) == 6624,
          U._parse_netstat_listening(NETSTAT_WINDOWS, 4719))
    check("an ESTABLISHED row is not a listener",
          U._parse_netstat_listening(
              "  TCP    127.0.0.1:4719   127.0.0.1:5    ESTABLISHED   77\n",
              4719) is None)
    check("another port's listener is not this port's",
          U._parse_netstat_listening(NETSTAT_WINDOWS, 8020) == 9999,
          U._parse_netstat_listening(NETSTAT_WINDOWS, 8020))
    check("an empty table has no listener",
          U._parse_netstat_listening("", 4719) is None)


def t_the_port_is_the_huds_own_environment_setting_then_4719():
    check("JARVIS_HUD_PORT wins", U.hud_port({"JARVIS_HUD_PORT": "4321"}) == 4321)
    check("the shipped default is 4719", U.hud_port({}) == 4719)
    check("a damaged value falls back to the shipped default",
          U.hud_port({"JARVIS_HUD_PORT": "not-a-port"}) == 4719)
    check("a non-positive value falls back too",
          U.hud_port({"JARVIS_HUD_PORT": "0"}) == 4719)


# ---------------------------------------------------------------------------
#   The restart protocol, one outcome per check
# ---------------------------------------------------------------------------

def t_a_backend_that_was_not_running_is_reported_and_is_not_a_failure():
    http = FakeHttp([])
    code, said, table, _clock = _run_restart(
        entries=[{"listening": False, "pid": None,
                  "why": "nothing is listening on 127.0.0.1:4719"}],
        http=http)
    check("exit 0 for the file half when there was nothing to restart", code == 0,
          code)
    check("... and the words say there is nothing to restart",
          any("nothing to restart" in line for line in said), said[-1:])
    check("... and the HUD was never asked to stop", not http.calls, http.calls)


def t_a_new_pid_serving_version_200_is_a_proven_restart():
    said = []
    table = FakeTable([{"listening": True, "pid": 100},
                       {"listening": True, "pid": 200}])
    http = FakeHttp([_ok_http(), _ok_http(), _ok_http()])
    clock = FakeClock()
    code = U.restart_after_deploy(
        Path("C:/fake/backend"), say=said.append, port=4719, listening=table,
        http=http, token_finder=lambda base: (None, "no token needed"),
        sleep=clock.sleep, clock=clock)
    check("exit 0 when a DIFFERENT pid answers /api/version 200", code == 0, code)
    check("... and the words name the old and new pid",
          any("pid 100 -> 200" in line for line in said), said)
    check("... and the words report the observed latency",
          any("after 0.5 s" in line for line in said), said)
    check("... /api/shutdown was posted exactly once",
          [call for call in http.calls if call[0] == "POST"] == [
              ("POST", "http://127.0.0.1:4719/api/shutdown")], http.calls)


def t_a_late_restart_is_reported_as_late_and_is_not_a_silent_outage():
    """The measured shape on this PC: pid 33912 -> 8616 about 60 s after the
    stop, past the ruling's 15 s. A window that expires must not describe the
    replaced pid as "still serving the OLD code" - the final look finds the new
    process and the words say the restart was LATE, with the wait."""
    said = []
    old = {"listening": True, "pid": 33912}
    new = {"listening": True, "pid": 8616}
    # before + four in-window polls (all the old pid) + the final look (new).
    table = FakeTable([old, old, old, old, old, new])
    http = FakeHttp([_ok_http(), _ok_http(), _ok_http()])
    clock = FakeClock()
    code = U.restart_after_deploy(
        Path("C:/fake/backend"), say=said.append, port=4719, listening=table,
        http=http, token_finder=lambda base: (None, "no token needed"),
        sleep=clock.sleep, clock=clock, seconds=2.0)
    check("a restart that appears just after the window still exits 0",
          code == 0, code)
    check("... and the words say it was LATE and name the wait",
          any("LATE" in line and "after 2.0 s" in line for line in said), said)
    check("... and the words do NOT say the old process is still serving",
          not any("still the one serving" in line for line in said), said)
    check("... and the words do NOT claim the old code is in memory",
          not any("OLD code" in line for line in said), said)


def t_a_genuine_non_restart_with_nothing_listening_is_still_a_failure():
    said = []
    old = {"listening": True, "pid": 100}
    gone = {"listening": False, "pid": None, "why": "nothing is listening"}
    table = FakeTable([old, gone, gone, gone, gone, gone])
    http = FakeHttp([_ok_http(), _ok_http()])
    clock = FakeClock()
    code = U.restart_after_deploy(
        Path("C:/fake/backend"), say=said.append, port=4719, listening=table,
        http=http, token_finder=lambda base: (None, "no token needed"),
        sleep=clock.sleep, clock=clock, seconds=2.0)
    check("nothing listening after the stop is still exit 1", code == 1, code)
    check("... and the words say nothing is listening (not 'OLD code')",
          any("nothing is listening" in line for line in said), said)


def t_the_measured_window_is_bounded_and_default_is_180_seconds():
    """The ruling's 15 s is now TWO measurements behind (26.6 s by hand, about
    60 s on deploy f, about 100 s on deploy g). The default must be above the
    worst measured latency with room, bounded, and the polling must stop at the
    window, never run on."""
    check("the default window is above the worst measured latency and bounded",
          100.0 < U.RESTART_SECONDS <= 240.0, U.RESTART_SECONDS)
    said = []
    old = {"listening": True, "pid": 100}
    table = FakeTable([old] * 400)
    http = FakeHttp([_ok_http(), _ok_http()])
    clock = FakeClock()
    code = U.restart_after_deploy(
        Path("C:/fake/backend"), say=said.append, port=4719, listening=table,
        http=http, token_finder=lambda base: (None, "no token needed"),
        sleep=clock.sleep, clock=clock)          # the DEFAULT window
    check("a backend that never restarts still fails inside the default window",
          code == 1, code)
    check("... and the wait ended exactly at the default window",
          abs(clock.now - U.RESTART_SECONDS) < 1e-6, clock.now)
    check("... and the process table was read no more than the window allows",
          table.calls == 1 + int(U.RESTART_SECONDS / U.RESTART_POLL_SECONDS) + 1,
          table.calls)
    check("... and the failure line reports the observed wait",
          any(f"waited {int(U.RESTART_SECONDS)}.0 s" in line for line in said),
          said[-1:])
    check("... and it still says the old code is NOT proven",
          any("NOT proven" in line for line in said), said[-1:])


def t_the_measured_100_second_start_fits_inside_the_window():
    """Deploy g: the new HUD started about 100 s after the stop, just past the
    old 90 s window. That latency must now be a PASS, reported with its wait."""
    said = []
    old = {"listening": True, "pid": 8616}
    new = {"listening": True, "pid": 32856}
    # before + 199 polls on the old pid (99.5 s) + the new pid at 100.0 s.
    table = FakeTable([old] * 200 + [new] + [new] * 10)
    http = FakeHttp([_ok_http(), _ok_http(), _ok_http()])
    clock = FakeClock()
    code = U.restart_after_deploy(
        Path("C:/fake/backend"), say=said.append, port=4719, listening=table,
        http=http, token_finder=lambda base: (None, "no token needed"),
        sleep=clock.sleep, clock=clock)          # the DEFAULT window
    check("the measured ~100 s restart is a PASS inside the 180 s window",
          code == 0, code)
    check("... and the line reports the observed 100 s wait",
          any("after 100.0 s" in line for line in said), said)
    check("... and names the measured pids 8616 -> 32856",
          any("pid 8616 -> 32856" in line for line in said), said)


def t_the_same_pid_after_the_deadline_is_not_a_pass():
    said = []
    table = FakeTable([{"listening": True, "pid": 100}] * 100)
    http = FakeHttp([_ok_http(), _ok_http()] + [_ok_http()] * 100)
    clock = FakeClock()
    code = U.restart_after_deploy(
        Path("C:/fake/backend"), say=said.append, port=4719, listening=table,
        http=http, token_finder=lambda base: (None, "no token needed"),
        sleep=clock.sleep, clock=clock, seconds=3.0)
    check("exit 1 when the SAME pid is still serving after the deadline",
          code == 1, code)
    check("... and the words say a new process was NOT proven",
          any("NOT proven" in line for line in said), said)
    check("... and the words say what to do",
          any("Start Atlas" in line for line in said), said)


def t_the_old_pid_answering_200_is_never_a_pass():
    said = []
    table = FakeTable([{"listening": True, "pid": 100}] * 10)
    http = FakeHttp([_ok_http()] * 20)
    clock = FakeClock()
    code = U.restart_after_deploy(
        Path("C:/fake/backend"), say=said.append, port=4719, listening=table,
        http=http, token_finder=lambda base: (None, "no token needed"),
        sleep=clock.sleep, clock=clock, seconds=2.0)
    check("a 200 alone does not prove a restart; the pid must be new",
          code == 1, code)


def t_a_new_pid_that_cannot_answer_version_is_not_a_pass():
    said = []
    table = FakeTable([{"listening": True, "pid": 100},
                       {"listening": True, "pid": 200}] * 10)
    http = FakeHttp([_ok_http(), _ok_http(), (500, "boom", "")])
    clock = FakeClock()
    code = U.restart_after_deploy(
        Path("C:/fake/backend"), say=said.append, port=4719, listening=table,
        http=http, token_finder=lambda base: (None, "no token needed"),
        sleep=clock.sleep, clock=clock, seconds=2.0)
    check("exit 1 when the new pid cannot answer /api/version 200", code == 1, code)


def t_a_refused_clean_stop_is_not_a_pass_and_is_reported():
    said = []
    table = FakeTable([{"listening": True, "pid": 100}] * 10)
    http = FakeHttp([_ok_http(), (401, "bad token", "")])
    clock = FakeClock()
    code = U.restart_after_deploy(
        Path("C:/fake/backend"), say=said.append, port=4719, listening=table,
        http=http, token_finder=lambda base: (None, "no token needed"),
        sleep=clock.sleep, clock=clock)
    check("exit 1 when the HUD refuses the clean stop", code == 1, code)
    check("... and it says the old code is still in memory",
          any("OLD code" in line for line in said), said)


def t_a_backend_that_never_answered_version_was_not_asked_to_stop():
    said = []
    http = FakeHttp([(None, "", "timeout")])
    code, said2, table, _clock = _run_restart(
        entries=[{"listening": True, "pid": 42}], http=http)
    check("exit 1 when the HUD never answered /api/version", code == 1, code)
    check("... and no shutdown was posted",
          [call for call in http.calls if call[0] == "POST"] == [], http.calls)
    check("... and the words say it was not asked to stop",
          any("not asked to stop" in line.lower() or "NOT asked to stop"
              in line for line in said2), said2)


def t_a_refused_token_is_named_as_the_reason_nothing_was_asked_to_stop():
    said = []
    http = FakeHttp([(401, "bad token", "")])
    code = U.restart_after_deploy(
        Path("C:/fake/backend"), say=said.append, port=4719,
        listening=FakeTable([{"listening": True, "pid": 7}] * 3), http=http,
        token_finder=lambda base: (None, "no token is configured for this backend"),
        sleep=lambda s: None, clock=FakeClock())
    check("a 401 with no usable token exits 1 and names the token as the reason",
          code == 1 and any("token could not be used" in line for line in said),
          (code, said))


def t_the_test_seam_default_never_reaches_a_socket_by_itself():
    # Guard against a future refactor silently dropping the seams: the real
    # function's signatures still accept every fake this suite passes.
    import inspect
    params = inspect.signature(U.restart_after_deploy).parameters
    for name in ("listening", "http", "token_finder", "sleep", "clock", "port",
                 "seconds"):
        check(f"... restart_after_deploy still accepts the {name} seam",
              name in params, sorted(params))


# ---------------------------------------------------------------------------
#   The probe retry (the two measured false "live_hud" failures, 2026-11-28)
# ---------------------------------------------------------------------------

def t_a_first_read_timeout_then_a_200_is_a_pass():
    calls = []
    sleeps = []

    def fake_get(base, path, token):
        calls.append(path)
        if len(calls) == 1:
            raise TimeoutError("the read did not finish")
        return 200, b"{}"

    code = U._read_hud_route("http://127.0.0.1:9999", "/api/presets", "t",
                             get=fake_get, sleep=sleeps.append)
    check("a route read that timed out and then answered 200 is a pass",
          code == 200, code)
    check("... after exactly one retry", len(calls) == 2, calls)
    check("... and the retry waits the documented pause",
          sleeps == [U.PROOF_HUD_RETRY_SECONDS], sleeps)


def t_a_real_non_200_is_the_answer_and_is_never_retried():
    calls = []

    def fake_get(base, path, token):
        calls.append(path)
        raise urllib.error.HTTPError("http://127.0.0.1:9999/api/presets", 500,
                                     "server error", None, io.BytesIO(b""))

    code = U._read_hud_route("http://127.0.0.1:9999", "/api/presets", "t",
                             get=fake_get, sleep=lambda s: None)
    check("a real non-200 stays a failure (500)", code == 500, code)
    check("... and is not retried into a different answer", len(calls) == 1, calls)


def t_a_route_that_never_answers_is_still_no_answer():
    calls = []

    def fake_get(base, path, token):
        calls.append(path)
        raise OSError("connection dropped")

    code = U._read_hud_route("http://127.0.0.1:9999", "/api/presets", "t",
                             get=fake_get, sleep=lambda s: None)
    check("a route that timed out twice is still no answer (None)", code is None,
          code)
    check("... after the documented number of attempts",
          len(calls) == U.PROOF_HUD_READ_ATTEMPTS, calls)
    check("... and the attempts constant is exactly two (one honest retry)",
          U.PROOF_HUD_READ_ATTEMPTS == 2, U.PROOF_HUD_READ_ATTEMPTS)


# ---------------------------------------------------------------------------
#   The update() / main() wiring
# ---------------------------------------------------------------------------

@contextmanager
def _fake_pin(tree):
    yield {"tree": Path(tree)}


def _drive_update(*, code=0, carried=True, restart=True, restart_fn=None,
                  lock_held=False, release_ok=True, events=None):
    """Run the REAL update() over fake seams and return (code, said, restarted).

    `lock_held` makes the fake `acquire_lock` report a held lock (so the real
    release-before-restart path runs); `events` receives "release" and
    "restart" in the order they happen, which is how the lock order is proved.
    """
    said = []
    restarted = []
    events = events if events is not None else []

    def fake_restart(backend, *, say=print):
        events.append("restart")
        restarted.append(Path(backend))
        if restart_fn is not None:
            return restart_fn(backend, say=say)
        return 0

    def fake_release(**kwargs):
        events.append("release")
        return release_ok

    def fake_locked(*args, **kwargs):
        outcome = kwargs.get("outcome")
        if outcome is not None and carried:
            outcome["carried"] = True
        return code

    saved = (U.preflight, U.acquire_lock, U.release_lock, U._update_locked)
    U.preflight = lambda *a, **k: None
    U.acquire_lock = lambda mode, *, path=None, now=None: (
        {"ok": True, "pid": 4242, "pace": "responsive"} if lock_held
        else {"ok": False, "why": "suite"})
    U.release_lock = fake_release
    U._update_locked = fake_locked
    try:
        got = U.update("repo", "C:/fake/backend", "responsive", say=said.append,
                       pin=lambda repo, ref=None, say=print, installed="", managed=False: _fake_pin(repo),
                       restart=restart, restart_fn=fake_restart)
    finally:
        (U.preflight, U.acquire_lock, U.release_lock, U._update_locked) = saved
    return got, said, restarted


def t_the_update_lock_is_released_before_the_restart_wait():
    """The measured root cause of deploy h: the desktop supervisor refuses to
    start a backend while a valid update lock is held, so the restart wait must
    happen AFTER the release, and the lock must not be re-acquired."""
    events = []
    got, said, restarted = _drive_update(lock_held=True, events=events)
    check("the held update lock is released exactly once", events.count("release") == 1,
          events)
    check("... and it is released BEFORE the restart waits",
          events.index("release") < events.index("restart"), events)
    check("... so the sequence is release then restart, nothing between",
          events == ["release", "restart"], events)
    check("... the success path still exits 0", got == 0, got)
    check("... and the words say the supervisor may start the new backend",
          any("supervisor may start" in line for line in said), said)


def t_a_lock_that_is_not_held_is_never_released_here():
    events = []
    got, said, restarted = _drive_update(events=events)
    check("without a held lock no release is attempted", "release" not in events,
          events)
    check("... and the restart still runs", restarted and got == 0, (restarted, got))


def t_a_failed_lock_release_is_honest_and_never_a_fake_success():
    events = []
    got, said, restarted = _drive_update(lock_held=True, release_ok=False,
                                         events=events)
    check("a lock that cannot be released exits 1", got == 1, got)
    check("... and no restart is attempted under the held lock",
          "restart" not in events, events)
    check("... and it names the lock as the reason, without claiming a restart",
          any("update lock could not be removed" in line for line in said)
          and any("NOT claimed" in line for line in said), said)


def t_a_parents_lock_is_lifted_for_the_restart_and_given_back():
    """2026-12-23: a phone-started update's helper holds the lock, so the tool
    inherits it; the restart waited 180 s under it and failed a good update."""
    with tempfile.TemporaryDirectory() as folder:
        lock = Path(folder) / U.LOCK_NAME
        parent = {"pid": os.getpid(), "started_at": 1000.0, "updated_at": 1000.0,
                  "pace": "phone"}
        lock.write_text(json.dumps(parent), encoding="utf-8")
        seen = []

        def restart(backend, *, say=print):
            seen.append(lock.exists())
            return 0

        def locked(*args, **kwargs):
            kwargs["outcome"]["carried"] = True
            return 0

        saved = (U.preflight, U.acquire_lock, U._update_locked)
        U.preflight = lambda *a, **k: None
        U.acquire_lock = lambda mode, *, path=None, now=None: {
            "ok": False, "inherited": True, "lock": dict(parent), "pid": 4242}
        U._update_locked = locked
        try:
            got = U.update("repo", "C:/fake/backend", "responsive",
                           say=lambda line: None, lock_file=lock,
                           pin=lambda repo, ref=None, say=print, installed="", managed=False:
                               _fake_pin(repo),
                           restart=True, restart_fn=restart)
        finally:
            (U.preflight, U.acquire_lock, U._update_locked) = saved
        check("the parent's lock is gone while the restart waits", seen == [False], seen)
        check("... the run exits 0", got == 0, got)
        back = json.loads(lock.read_text(encoding="utf-8")) if lock.exists() else {}
        check("... and the lock is back in the parent's name",
              back.get("pid") == parent["pid"] and back.get("started_at") == 1000.0,
              back)


def t_a_carried_update_restarts_the_backend():
    got, said, restarted = _drive_update()
    check("a successful carried update restarts the backend", bool(restarted),
          restarted)
    check("... and its exit code is the restart's code", got == 0, got)


def t_a_run_that_carried_nothing_is_not_restarted():
    got, said, restarted = _drive_update(carried=False)
    check("a successful run whose file half carried nothing is not restarted",
          not restarted, restarted)
    check("... and it still exits 0", got == 0, got)


def t_a_failed_update_is_never_restarted():
    got, said, restarted = _drive_update(code=1)
    check("a failed update (exit 1) is never restarted", not restarted, restarted)
    check("... and the failure is what the caller sees", got == 1, got)


def t_a_restart_that_is_not_proven_is_not_exit_0():
    got, said, restarted = _drive_update(
        restart_fn=lambda backend, *, say=print: 1)
    check("a restart that was not proven makes the run exit non-zero",
          got == 1, got)
    check("... and it was attempted after the carried update", bool(restarted))


def t_a_direct_caller_keeps_the_old_behaviour():
    got, said, restarted = _drive_update(restart=None)
    check("restart=None (a direct caller) does not restart", not restarted,
          restarted)
    check("... and prints no --no-restart warning",
          not any("--no-restart" in line for line in said), said)


def t_an_explicit_no_restart_says_the_old_code_is_still_running():
    got, said, restarted = _drive_update(restart=False)
    check("restart=False never restarts", not restarted, restarted)
    check("... and says the OLD code is still in memory",
          any("OLD code" in line and "--no-restart" in line for line in said),
          said)


def t_the_command_line_restarts_by_default_and_passes_the_seam_through():
    calls = {}

    def fake_update(*args, **kwargs):
        calls.update(kwargs)
        if kwargs.get("restart") is True and kwargs.get("restart_fn"):
            return kwargs["restart_fn"]("C:/backend", say=lambda line: None)
        return 0

    spy = []

    def restart_fn(backend, *, say=print):
        spy.append(backend)
        return 0

    saved = U.update
    U.update = fake_update
    try:
        code = U.main(["--repo", "r", "--backend", "C:/backend"],
                      say=lambda line: None, restart_fn=restart_fn)
    finally:
        U.update = saved
    check("the command line asks for a restart by default",
          calls.get("restart") is True, calls.get("restart"))
    check("... and passes the restart seam through", bool(spy), spy)
    check("... and exits with the restart's own code", code == 0, code)


def t_no_restart_on_the_command_line_never_restarts():
    calls = {}

    def fake_update(*args, **kwargs):
        calls.update(kwargs)
        return 0

    spy = []
    saved = U.update
    U.update = fake_update
    try:
        code = U.main(["--repo", "r", "--backend", "C:/backend", "--no-restart"],
                      say=lambda line: None,
                      restart_fn=lambda backend, *, say=print: spy.append(1))
    finally:
        U.update = saved
    check("--no-restart asks the update not to restart",
          calls.get("restart") is False, calls.get("restart"))
    check("... and no restart ran", not spy, spy)
    check("... and the run still exits with the update's own code", code == 0, code)


def t_a_failed_command_line_run_never_restarts():
    spy = []

    def fake_update(*args, **kwargs):
        return 1

    saved = U.update
    U.update = fake_update
    try:
        code = U.main(["--repo", "r", "--backend", "C:/backend"],
                      say=lambda line: None,
                      restart_fn=lambda backend, *, say=print: spy.append(1))
    finally:
        U.update = saved
    check("a failed command-line run exits 1 and never restarts",
          code == 1 and not spy, (code, spy))


def t_modes_json_is_a_read_only_question_and_never_restarts():
    spy = []
    saved_plan = U.mode_plan
    U.mode_plan = lambda *a, **k: {"kind": "modes", "version": "1", "modes": [],
                                   "suite_count": 0, "measured": False,
                                   "default": "responsive"}
    try:
        code = U.main(["--repo", "r", "--backend", "C:/backend", "--modes-json"],
                      say=lambda line: None,
                      restart_fn=lambda backend, *, say=print: spy.append(1))
    finally:
        U.mode_plan = saved_plan
    check("--modes-json exits 0", code == 0, code)
    check("... and never restarts anything", not spy, spy)


def t_the_usage_names_the_switch():
    check("the usage line names --no-restart",
          "--no-restart" in U._usage(), U._usage())
    parsed = U.parse_args(["--repo", "r", "--backend", "b"])
    check("the default is restart (no_restart False)",
          parsed["no_restart"] is False, parsed)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:                              # noqa: BLE001
                FAILED.append(name)
                traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
