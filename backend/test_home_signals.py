"""test_home_signals.py - sleep and steps in the briefing, from the owner's own
Home Assistant (2026-12-08, narrow v1).

    python3 backend/test_home_signals.py

Proves, with a stand-in for Home Assistant (no socket) and real files in a
temporary folder:
  - everything is off by default and nothing is read or written;
  - turning ONE source on names a sensor.* entity (a lock or a door is refused),
    raises ONE change_own_config card, and a denied card leaves it off; the two
    sources have separate switches; off is at once;
  - the briefing shows the value as it is ("Sleep: 7.2 h"), with no score or
    advice, says "not available" for an unknown sensor, and says so when the PC
    asks for a yes on every Home Assistant read;
  - only the sensor name and the switch are saved, never a value;
  - the chat sentences match whole sentences only.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import traceback
from pathlib import Path
from types import SimpleNamespace

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-home-signals-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["JARVIS_SCHEDULE_DB"] = str(_TMP / "schedule.db")
os.environ["JARVIS_HOME_URL"] = "http://homeassistant.local:8123"

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_briefing.py", "jarvis_home.py", "jarvis_schedule.py")

import jarvis_briefing as B  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def v(allowed=True, tier="ask", outcome=None):
    return SimpleNamespace(allowed=allowed, tier=tier, outcome=outcome)


def reset():
    B._signals_reset_for_tests()
    try:
        B.signals_path().unlink()
    except FileNotFoundError:
        pass


STATES = {
    "sensor.sleep_hours": {"state": "7.2", "attributes": {"unit_of_measurement": "h"}},
    "sensor.steps_today": {"state": "5400", "attributes": {"unit_of_measurement": "steps"}},
    "sensor.gone": {"state": "unavailable", "attributes": {}},
}


def fetch(q):
    return STATES[q.entity_id]


def deps(tier="auto", home=True):
    return B.Deps(tools_enabled=lambda: {"home_read"} if home else set(),
                  tier_of=lambda a: tier,
                  gate=lambda a, d, p: v(True, tier, "approved"),
                  home_fetch=fetch, publish=lambda k, d: None)


def on(source, entity):
    B.request_signal(source, True, entity, gate=lambda a, d, p: v(True, "ask", "approved"),
                     tier_of=lambda a: "ask", spawn=lambda f: f())


def t_off_by_default():
    reset()
    check("all off", all(not x["on"] for x in B.signals_setting().values()))
    check("nothing wanted, nothing read", B._signals_wanted() == {})
    check("no file written", not B.signals_path().exists())


def t_turning_on_needs_a_sensor_and_a_card():
    reset()
    seen = []
    code, body = B.request_signal("sleep", True, "lock.front_door",
                                  gate=lambda *a: seen.append(a), tier_of=lambda a: "ask",
                                  spawn=lambda f: f())
    check("a lock is refused, no card", code == 400 and not seen, str((code, body)))
    code, body = B.request_signal("sleep", True, "", tier_of=lambda a: "ask")
    check("no sensor named says how", code == 400 and "which Home Assistant sensor" in body["error"])
    code, _ = B.request_signal("sleep", True, "sensor.sleep_hours",
                               gate=lambda a, d, p: (seen.append((a, d)) or v(False, "ask", "denied")),
                               tier_of=lambda a: "ask", spawn=lambda f: f())
    check("a card is raised for change_own_config and names the sensor",
          code == 202 and seen[0][0] == "change_own_config"
          and "sensor.sleep_hours" in seen[0][1]["text"])
    check("a denied card leaves it off", not B.signals_setting()["sleep"]["on"])
    B._signals_reset_for_tests()
    on("sleep", "sensor.sleep_hours")
    s = B.signals_setting()
    check("approved turns sleep on, steps stays off",
          s["sleep"]["on"] and s["sleep"]["entity"] == "sensor.sleep_hours"
          and not s["steps"]["on"], str(s))
    B._signals_reset_for_tests()
    on("steps", "sensor.steps_today")
    check("each source has its own switch", B.signals_setting()["steps"]["on"]
          and B.signals_setting()["sleep"]["on"])
    code, _ = B.request_signal("sleep", False)
    check("off is at once and leaves steps alone", code == 200
          and not B.signals_setting()["sleep"]["on"] and B.signals_setting()["steps"]["on"])
    B._signals_reset_for_tests()
    code, _ = B.request_signal("sleep", True, "sensor.sleep_hours", tier_of=lambda a: "auto",
                               spawn=lambda f: f())
    check("a tier that is not ask refuses", code == 503)
    check("an unknown source is refused", B.request_signal("mood", True, "sensor.x")[0] == 400)


def t_the_briefing_shows_the_value_as_it_is():
    reset()
    on("sleep", "sensor.sleep_hours")
    B._signals_reset_for_tests()
    on("steps", "sensor.steps_today")
    sec = B._read_signals(deps())
    check("shows both values", sec["state"] == "ok"
          and sec["items"] == ["Sleep: 7.2 h", "Steps: 5400 steps"], str(sec))
    text = " ".join(sec["items"] + [sec["summary"]]).lower()
    check("no score, advice or comparison words",
          not any(w in text for w in ("goal", "good", "poor", "should", "average", "streak",
                                       "better", "worse")), text)
    doc = json.loads(B.signals_path().read_text(encoding="utf-8"))
    check("only names and switches are saved, never a value", "7.2" not in json.dumps(doc))
    STATES["sensor.steps_today"] = {"state": "unavailable", "attributes": {}}
    sec = B._read_signals(deps())
    check("an unavailable sensor says so", "not available right now" in sec["items"][1], str(sec))
    STATES["sensor.steps_today"] = {"state": "5400", "attributes": {"unit_of_measurement": "steps"}}
    sec = B._read_signals(deps(tier="ask"))
    check("a PC that asks for a yes on each read leaves it out and says why",
          sec["state"] == "refused" and "yes each time" in sec["summary"], str(sec))
    sec = B._read_signals(deps(home=False))
    check("Home Assistant not set up says so", sec["state"] == "refused", str(sec))


def t_a_real_build_carries_the_section():
    reset()
    d = deps()
    d.news_read = lambda: {}
    d.people_section = lambda e, n: None
    off = B.build(deps=d, now=1_800_000_000)
    check("off: no section", all(s["key"] != "signals" for s in off["sections"]))
    on("sleep", "sensor.sleep_hours")
    got = B.build(deps=d, now=1_800_000_000)
    sec = next((s for s in got["sections"] if s["key"] == "signals"), None)
    check("on: the section is in the briefing and its text", sec is not None
          and "Sleep: 7.2 h" in got["text"], str(sec))
    check("it is marked as read from Home Assistant", "home_read" in got["read"])


def t_phrases():
    for text, want in (("use sensor.sleep_hours for sleep in my briefing",
                        ("on", "sleep", "sensor.sleep_hours")),
                       ("turn on steps in my morning briefing", ("on", "steps", "")),
                       ("turn off sleep in my briefing", ("off", "sleep", "")),
                       ("is sleep in my briefing", ("status", "sleep", ""))):
        got = B.parse_signal_phrase(text)
        check(f"parses {text!r}", got is not None and (got[0], got[1]["source"], got[1]["entity"]) == want,
              str(got))
    for text in ("use lock.front_door for sleep in my briefing", "turn on sleep",
                 "turn on sleep in my briefing and email my doctor", "how did i sleep"):
        check(f"does not match {text!r}", B.parse_signal_phrase(text) is None)
    check("the chat seam routes it", B.parse_changes_phrase("turn off steps in my briefing")
          == ("signal_off", {"source": "steps", "entity": ""}))
    reset()
    check("status answers plainly", B.run_changes_phrase("signal_status", {"source": "sleep"})
          .startswith("No, sleep is not in the briefing"))


def main():
    for fn in (t_off_by_default, t_turning_on_needs_a_sensor_and_a_card,
               t_the_briefing_shows_the_value_as_it_is, t_a_real_build_carries_the_section,
               t_phrases):
        print("\n-- " + fn.__name__ + " " + "-" * 40)
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            check(fn.__name__ + " ran", False, traceback.format_exc()[-900:])
    print("\n" + "=" * 74)
    print(f"PASS {len(PASSED)}  FAIL {len(FAILED)}  SKIP 0")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
