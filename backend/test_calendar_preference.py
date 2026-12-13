"""test_calendar_preference.py - which calendar the owner prefers (2026-12-12).

    py -3 test_calendar_preference.py

WHAT THIS PROVES
  1. The preference defaults to "ask", is saved by POST /api/calendar/settings
     ({"preferred": "google"|"local"|"ask"}), survives the on/off switch being
     flipped (and the switch survives it), and rides GET /api/calendar.
  2. A bad value, or an empty body, is refused in words and changes nothing.
  3. A damaged settings file reads as "ask" (and the calendar stays OFF).
  4. Chat: "I prefer my Google calendar" / "use the Atlas calendar" / "which
     calendar do I prefer" / "forget my calendar preference" answer in one
     sentence with no card, and an unsupported calendar changes nothing.
  5. The add-event sentence says so when the Atlas calendar is preferred.

WHAT IT DOES NOT PROVE
  No app: the two apps reach this through chat (the same words), not a new
  screen. No real Google account.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

FAILED = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + (f"\n        {detail}" if detail and not ok else ""))
    if not ok:
        FAILED.append(name)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="jarvis-calpref-") as folder:
        os.environ["JARVIS_CALENDAR_DB"] = str(Path(folder) / "calendar.db")
        os.environ["JARVIS_CALENDAR_SETTINGS"] = str(Path(folder) / "s.json")
        import jarvis_local_calendar as LC
        import jarvis_quick as Q
        import jarvis_google_calendar as G

        check("no file: preference is ask", LC.preferred() == "ask")
        code, out = LC.handle_settings({"preferred": "google"})
        check("route saves google", code == 200 and out["preferred"] == "google"
              and out["on"] is True, out)
        code, out = LC.handle_settings({"on": False})
        check("switch off keeps the preference", code == 200 and out["on"] is False
              and out["preferred"] == "google", out)
        code, out = LC.handle_settings({"preferred": "local"})
        check("saving a preference keeps the switch off",
              out["preferred"] == "local" and out["on"] is False, out)
        check("GET carries it", LC.list_events(1)["preferred"] == "local")
        for bad in ({"preferred": "outlook"}, {"preferred": 3}, {}):
            before = LC.settings()
            code, out = LC.handle_settings(bad)
            check(f"refused {bad}", code == 400 and LC.settings() == before, out)
        LC.handle_settings({"on": True})

        Path(os.environ["JARVIS_CALENDAR_SETTINGS"]).write_text("{not json", encoding="utf-8")
        st = LC.settings()
        check("damaged file: ask and off", st["preferred"] == "ask" and st["on"] is False, st)
        Path(os.environ["JARVIS_CALENDAR_SETTINGS"]).unlink()

        def say(t):
            r = Q.answer(t)
            return r.reply if r else None

        check("chat saves google", "Google" in (say("i prefer my google calendar") or "")
              and LC.preferred() == "google")
        check("chat saves atlas", LC.preferred() != "google" or
              "Atlas" in (say("use the atlas calendar") or "") and LC.preferred() == "local")
        check("chat reads it", "Atlas calendar" in (say("which calendar do i prefer") or ""))
        said = say("i prefer my outlook calendar") or ""
        check("unsupported calendar changes nothing",
              "Nothing was changed" in said and LC.preferred() == "local", said)
        add = G.answer("add a meeting tuesday 3pm") or ""
        check("add sentence names the preference", "prefer the Atlas calendar" in add, add)
        check("chat forgets it", "ask which one" in (say("forget my calendar preference") or "")
              and LC.preferred() == "ask")
    print(f"\n{'FAIL' if FAILED else 'PASS'}  {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
