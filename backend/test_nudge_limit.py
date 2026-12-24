#!/usr/bin/env python3
"""test_nudge_limit.py - the one limit on Atlas's own suggestions (2026-12-12).

    python -B backend/test_nudge_limit.py

The owner said "build all of it but make sure it doesn't become annoying". Every
offer Atlas makes by itself goes through jarvis_backoff; this proves the two
rules added on top of it, against the real module:
  * the daily cap - `[nudges].per_day`, 0, 1 (the default) or 3, the
    `nudges_per_day` row of the limits table - holds an offer back once today's
    are used, lets it through the next day, never counts one offer twice, and
    0 turns Atlas's own suggestions off;
  * the notification quiet hours hold an offer while they are on and it is
    inside them, including a window that runs past midnight;
  * neither is ever written down as a "no";
  * the limits row exists for both apps, with three choices and plain words,
    and the chat and Live setting reaches it.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-nudge-limit-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["JARVIS_BACKOFF_FILE"] = str(_TMP / "config" / "backoff.json")
os.environ["JARVIS_FRAMEWORK_TOML"] = str(_TMP / "jarvis-framework.toml")
os.environ.setdefault("TZ", "America/Los_Angeles")
if hasattr(time, "tzset"):
    time.tzset()

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_backoff.py", "jarvis_limits.py")
if str(HERE / "rebuilt") not in sys.path:
    sys.path.append(str(HERE / "rebuilt"))

import jarvis_backoff as BO  # noqa: E402
import jarvis_limits as JL  # noqa: E402

PASS = 0
FAIL = 0


def check(name, ok, detail=""):
    global PASS, FAIL
    if ok:
        PASS += 1
        print(f"ok    {name}")
    else:
        FAIL += 1
        print(f"FAIL  {name}\n        {detail}")


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


def _local(y, mo, d, h, mi=0) -> float:
    return time.mktime((y, mo, d, h, mi, 0, 0, 0, -1))


def write_toml(text: str) -> None:
    p = Path(os.environ["JARVIS_FRAMEWORK_TOML"])
    p.write_text(text, encoding="utf-8")
    # A new mtime every write, so the cached parse is re-read.
    st = p.stat()
    os.utime(p, (st.st_atime + 1, st.st_mtime + _bump()))


_N = [0]


def _bump() -> int:
    _N[0] += 1
    return _N[0]


def backoff(cap, t, quiet=lambda now: False):
    c = Clock(t)
    path = _TMP / f"bo-{time.monotonic_ns()}.json"
    return BO.Backoff(path, clock=c, mode=lambda: "active", cap=lambda: cap, quiet=quiet), c


def t_the_daily_cap():
    noon = _local(2026, 12, 12, 12)
    bo, c = backoff(1, noon)
    ok, why = bo.may_offer("a", kind="tidy_cards")
    check("one a day: the first offer may be made", ok, why)
    bo.opened("a")
    bo.closed("a")
    ok, why = bo.may_offer("b", kind="tidy_cards")
    check("one a day: a second offer the same day waits", (ok, why) == (False, "daily_cap"),
          (ok, why))
    check("... and says why in plain words", "today" in BO.REASONS["daily_cap"])
    # Only the day's count is kept since 2026-12-24 (a restart must not hand out a second one).
    check("held back by the cap is NOT a no: only the day's count is kept",
          not (json.loads(bo.path.read_text()).get("offers") if bo.path.exists() else None))
    c.t = _local(2026, 12, 13, 9)
    ok, why = bo.may_offer("b", kind="tidy_cards")
    check("one a day: the day after a card is left for chat", (ok, why) == (False, "card_turn"), (ok, why))
    c.t = _local(2026, 12, 14, 9)
    ok, why = bo.may_offer("b", kind="tidy_cards")
    check("the day after that it may be made", ok, why)

    bo, c = backoff(3, noon)
    bo.opened("x")
    bo.opened("x")
    check("handing out the same waiting offer twice counts once",
          bo.status()["offered_today"] == 1, bo.status())
    check("status says the cap", bo.status()["per_day"] == 3)

    bo, c = backoff(0, noon)
    ok, why = bo.may_offer("a", kind="tidy_cards")
    check("none: Atlas makes no suggestion of its own", (ok, why) == (False, "nudges_off"),
          (ok, why))
    check("... and says where to change it", "Settings" in BO.REASONS["nudges_off"])

    ok, why = backoff(1, noon)[0].may_offer("a", kind="connect_my_bank")
    check("an undeclared kind is still refused first", (ok, why) == (False, "not_declared"),
          (ok, why))


def t_the_cap_is_read_from_the_settings_file():
    write_toml("")
    check("nothing set: the default is one (the owner's pick, 2026-12-24)", BO.daily_cap() == 1, BO.daily_cap())
    write_toml("[nudges]\nper_day = 1\n")
    check("[nudges] per_day = 1 is read", BO.daily_cap() == 1, BO.daily_cap())
    write_toml("[nudges]\nper_day = 0\n")
    check("[nudges] per_day = 0 is read", BO.daily_cap() == 0, BO.daily_cap())
    write_toml("[nudges]\nper_day = 50\n")
    check("a value that is not a choice reads as the default, never as more",
          BO.daily_cap() == 1, BO.daily_cap())
    write_toml("[nudges]\nper_day = \"lots\"\n")
    check("nonsense reads as the default", BO.daily_cap() == 1, BO.daily_cap())
    write_toml("")


def t_the_quiet_hours():
    late = _local(2026, 12, 12, 23)
    bo, _ = backoff(3, late, quiet=lambda now: True)
    ok, why = bo.may_offer("a", kind="tidy_cards")
    check("inside quiet hours: the offer waits", (ok, why) == (False, "quiet_hours"), (ok, why))

    write_toml('[notifications]\nquiet_enabled = true\nquiet_start = "22:00"\n'
               'quiet_end = "07:00"\n')
    check("22:00-07:00, at 23:00: quiet", BO.in_quiet_hours(_local(2026, 12, 12, 23)))
    check("22:00-07:00, at 06:30: quiet", BO.in_quiet_hours(_local(2026, 12, 13, 6, 30)))
    check("22:00-07:00, at 07:00: not quiet",
          not BO.in_quiet_hours(_local(2026, 12, 13, 7, 0)))
    check("22:00-07:00, at noon: not quiet", not BO.in_quiet_hours(_local(2026, 12, 13, 12)))
    write_toml('[notifications]\nquiet_enabled = true\nquiet_start = "13:00"\n'
               'quiet_end = "15:00"\n')
    check("a daytime window: 14:00 is quiet", BO.in_quiet_hours(_local(2026, 12, 13, 14)))
    check("a daytime window: 16:00 is not", not BO.in_quiet_hours(_local(2026, 12, 13, 16)))
    write_toml('[notifications]\nquiet_enabled = false\nquiet_start = "00:00"\n'
               'quiet_end = "23:59"\n')
    check("quiet hours switched off: never quiet",
          not BO.in_quiet_hours(_local(2026, 12, 13, 12)))
    write_toml("")


def t_the_settings_row():
    row = JL.find("nudges_per_day")
    check("the limits table has the row", row is not None)
    if row is None:
        return
    check("it lives in [nudges].per_day", (row.section, row.name) == ("nudges", "per_day"))
    check("both apps draw it", row.app == "both")
    check("three choices: none, one, a few", tuple(row.choices) == (0, 1, 3))
    check("the default is one, matching jarvis_backoff",
          row.default == BO.NUDGES_DEFAULT == 1 and tuple(row.choices) == BO.NUDGES_CHOICES)
    check("neither direction asks for a card", row.loosening == "none"
          and not row.always_asks)
    check("each choice reads in plain words",
          [row.words(v) for v in row.choices] == ["no suggestions of its own",
                                                  "at most one suggestion a day",
                                                  "a few suggestions a day (up to 3)"])
    check("its note says your own reminders always go off", "always go off" in row.note)


def t_chat_and_live_reach_it():
    try:
        import jarvis_settings_registry as R
    except Exception as exc:
        check("the settings registry imports", False, repr(exc))
        return
    s = R.find_choice_setting("how often atlas suggests things")
    check("the chat setting is found by name", s is not None and s.key == "nudges_per_day",
          repr(s))
    if s is None:
        return
    opts = s.options()
    check("its choices are none, one a day and a few",
          opts.get("none") == 0 and opts.get("one a day") == 1
          and opts.get(R._choice_key("a few")) == 3,
          repr(opts))
    import jarvis_quick as Q
    for words, want in (("set suggestions to one a day", 1),
                        ("set how often atlas suggests things to none", 0),
                        ("set atlas's nudges to a few", 3)):
        got = Q.match(Q.normalise(words))
        check(f"chat and Live: {words!r} sets it to {want}",
              got is not None and got.name == "settings_choice"
              and got.f == {"key": "nudges_per_day", "value": want}, repr(got))
    check("with nothing set it reads as one a day", s.now() == "one a day",
          repr(s.now()))


if __name__ == "__main__":
    for fn in (t_the_daily_cap, t_the_cap_is_read_from_the_settings_file, t_the_quiet_hours,
               t_the_settings_row, t_chat_and_live_reach_it):
        print(f"\n--- {fn.__name__} ---")
        fn()
    print(f"\n{PASS} passed, {FAIL} failed")
    sys.exit(1 if FAIL else 0)
