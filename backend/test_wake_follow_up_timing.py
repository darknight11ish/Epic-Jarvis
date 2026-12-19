""""Hey Atlas." ... a pause ... a long question: the follow-up window by when
the question BEGAN, not when it arrived.

    python3 backend/test_wake_follow_up_timing.py

WHY (field test, 2026-12-13). "Hey Atlas", a pause, then the question failed
every time. One part of that was on the PC: the window opened by a plain
"Hey Atlas" lasts `awake_timeout_s` (8 s shipped) and was judged when the
follow-up clip ARRIVED. The phone only sends a clip once its speaker has
finished, so a question that started inside the window but ran past its end
was refused as "no wake phrase" - the owner did nothing wrong.

WHAT THIS PROVES, each check against the real `_take_awake`, with the clock
moved by hand (`time.monotonic` patched):
  1. A clip that arrives after the window closed, but whose own length says it
     began inside it, still counts - once.
  2. A clip that began after the window closed does not count, however long.
  3. With no length given (every other caller, and the old behaviour), only
     arrival counts, exactly as before.
  4. The look-back is capped: a clip claiming to be a minute long is counted
     back no further than AWAKE_LONGEST_CLIP (+ the travel slack).
  5. A nonsense length is read as zero, never a crash.
  6. Another microphone's window is still not touched.
  7. hear() really passes the clip's length (read from its source, so a
     revert of that one argument fails here).
"""
import ast
import sys
import traceback
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import jarvis_speech as S  # noqa: E402

PASSED: list = []
FAILED: list = []


def check(name: str, ok: bool, detail=None) -> None:
    (PASSED if ok else FAILED).append(name)
    print(("PASS " if ok else "FAIL ") + name + ("" if ok or detail is None else f"  ({detail})"))


class Clock:
    """`time.monotonic` for jarvis_speech, moved by hand."""

    def __init__(self, at: float = 1000.0):
        self.at = at

    def __call__(self) -> float:
        return self.at


def _open(clock: Clock, mic: str = "phone", secs: float = 8.0) -> None:
    """Opens `mic`'s window at 1000, so it closes at 1000 + `secs`."""
    clock.at = 1000.0
    S._close_awake()
    with mock.patch.object(S, "_awake_seconds", return_value=secs):
        S._open_awake(mic)


def t_began_inside_counts():
    clock = Clock()
    with mock.patch.object(S.time, "monotonic", clock):
        _open(clock)
        # The window closes at 1008. The question began at 1006 and took 5 s,
        # and the clip arrived at 1011.5 (a second of quiet, half a second of trip).
        clock.at = 1011.5
        check("a question that began inside the window counts though it arrived late",
              S._take_awake("phone", spoke_for=5.5))
        check("...and only once", not S._take_awake("phone", spoke_for=5.5))


def t_began_after_does_not():
    clock = Clock()
    with mock.patch.object(S.time, "monotonic", clock):
        _open(clock)
        clock.at = 1020.0
        # 3 s long, arrived at 1020: began at about 1017 - well after 1008.
        check("a clip that began after the window closed does not count",
              not S._take_awake("phone", spoke_for=3.0))
        _open(clock)
        clock.at = 1000.0 + 8.0 + 3.0 + S.AWAKE_ARRIVAL_SLACK + 0.2
        check("...not even just past the slack",
              not S._take_awake("phone", spoke_for=3.0))


def t_no_length_is_arrival_only():
    clock = Clock()
    with mock.patch.object(S.time, "monotonic", clock):
        _open(clock)
        clock.at = 1007.9
        check("no length: arriving inside the window counts", S._take_awake("phone"))
        _open(clock)
        clock.at = 1008.1
        check("no length: arriving after it does not, as before", not S._take_awake("phone"))
        _open(clock)
        clock.at = 1008.1
        check("a length of zero is the old rule too", not S._take_awake("phone", spoke_for=0.0))


def t_look_back_is_capped():
    clock = Clock()
    with mock.patch.object(S.time, "monotonic", clock):
        _open(clock)
        clock.at = 1008.0 + S.AWAKE_LONGEST_CLIP + S.AWAKE_ARRIVAL_SLACK + 1.0
        check("a clip claiming a minute is counted back no further than the cap",
              not S._take_awake("phone", spoke_for=60.0))
        _open(clock)
        clock.at = 1008.0 + S.AWAKE_LONGEST_CLIP + S.AWAKE_ARRIVAL_SLACK - 1.0
        check("...while one inside the cap still counts",
              S._take_awake("phone", spoke_for=60.0))


def t_nonsense_length():
    clock = Clock()
    with mock.patch.object(S.time, "monotonic", clock):
        for bad in (None, "x", float("nan"), -5.0):
            _open(clock)
            clock.at = 1009.0
            try:
                got = S._take_awake("phone", spoke_for=bad)
                check(f"a length of {bad!r} is read as zero (window closed, so no)", not got, got)
            except Exception as e:  # noqa: BLE001
                check(f"a length of {bad!r} does not crash", False, e)


def t_other_microphone_untouched():
    clock = Clock()
    with mock.patch.object(S.time, "monotonic", clock):
        _open(clock, mic="desktop")
        clock.at = 1009.0
        check("the phone's late clip does not use the desktop's window",
              not S._take_awake("phone", spoke_for=5.0))
        check("...which is still there for the desktop",
              S._take_awake("desktop", spoke_for=5.0))


def t_hear_passes_the_length():
    tree = ast.parse((HERE / "jarvis_speech.py").read_text(encoding="utf-8"))
    hear = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "hear")
    calls = [c for c in ast.walk(hear) if isinstance(c, ast.Call)
             and getattr(c.func, "id", None) == "_take_awake"]
    ok = any(any(k.arg == "spoke_for" and isinstance(k.value, ast.Name) and k.value.id == "seconds"
                 for k in c.keywords) for c in calls)
    check("hear() checks the window with the clip's own length", ok,
          [ast.unparse(c) for c in calls])


if __name__ == "__main__":
    for fn in (t_began_inside_counts, t_began_after_does_not, t_no_length_is_arrival_only,
               t_look_back_is_capped, t_nonsense_length, t_other_microphone_untouched,
               t_hear_passes_the_length):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    S._close_awake()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
