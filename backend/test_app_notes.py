"""App notes: Atlas remembering how to use an app on the phone (2026-12-12).

The owner's app-learning picks: "offer to save what it learned, one card each
time" (the default), "save it automatically with a Forget button", or "don't
remember". The choice is jarvis_asks_first's (APP_NOTES_ACTION, on POST
/api/asks_first/tier); the notes are jarvis_phone_apps' (app_notes.json);
jarvis_agent's phone_apps "remember" action is the one way a note is made.

What this proves:
  1. The store: a note is about an app ON the owner's list, one short line,
     never a web address or anything the scrubber would mask, no repeats, at
     most ten per app; Forget removes exactly one.
  2. The choice: "offer" with no file, "offer" (and why) on a damaged file;
     "offer" and "off" are at once from either app; "auto" is ONE card of the
     loosening action, from this PC only, and only a person's yes sets it.
  3. The agent: "off" refuses before any card, "offer" is a card naming the
     note, and only "auto" with Lockdown OFF saves with no card.

Run: python3 -B backend/test_app_notes.py
"""
from __future__ import annotations

import json
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_asks_first.py", "jarvis_phone_apps.py", "jarvis_agent.py")
sys.path.append(str(HERE / "rebuilt"))
import jarvis_asks_first as AF  # noqa: E402
import jarvis_phone_apps as PA  # noqa: E402
import jarvis_agent as AG  # noqa: E402

FAILED, PASSED = [], []
TMP = Path(tempfile.mkdtemp(prefix="jarvis-app-notes-"))
AF._config_dir = lambda: TMP
TABLE = {"YouTube Music": "com.google.android.apps.youtube.music",
         "Google Photos": "com.google.android.apps.photos"}
PA._table = lambda cfg=None: dict(TABLE)


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def refused(fn, *a) -> str:
    try:
        fn(*a)
    except PA.PhoneAppsError as exc:
        return str(exc)
    return ""


def reset() -> None:
    for name in ("app_notes.json", "app_notes_choice.json", "lockdown.json"):
        (TMP / name).unlink(missing_ok=True)
    with AF._N_LOCK:
        AF._N_STATE["pending"].clear()
        AF._N_STATE["withdrawn"].clear()
        AF._N_STATE["last"].clear()


class Verdict:
    def __init__(self, allowed, tier, outcome):
        self.allowed, self.tier, self.outcome = allowed, tier, outcome
        self.reason, self.action, self.request_id = outcome, "x", None


# ============================================================ 1. the store

def t_a_note_is_about_a_listed_app_and_one_short_line():
    reset()
    check("an app off the list is refused",
          "not on your phone's app list" in refused(PA.check_note, "Banking", "Search is at the top"))
    check("the name is matched without case, and spaces are folded",
          PA.check_note("google photos", "  Albums are   under Library ") ==
          ("Google Photos", "Albums are under Library"))
    check("an empty note is refused", "empty" in refused(PA.check_note, "Google Photos", "   "))
    check("a note over 200 characters is refused",
          "at most 200" in refused(PA.check_note, "Google Photos", "x" * 201))
    check("a web address is refused",
          "web address" in refused(PA.check_note, "Google Photos", "Open www.example.com first"))
    check("a link-shaped word is refused too",
          "web address" in refused(PA.check_note, "Google Photos", "go to photos.app for albums"))


def t_save_forget_and_the_limits():
    reset()
    out = PA.add_note("Google Photos", "Albums are under Library", "card")
    check("a saved note says what was saved", out["ok"] and out["app"] == "Google Photos"
          and "Albums are under Library" in out["message"], out)
    rows = PA.read_notes()
    check("it is listed once, with how it was saved", len(rows) == 1 and rows[0]["how"] == "card")
    check("a repeat is refused", "already saved" in refused(PA.add_note, "Google Photos",
                                                             "albums are under library", "card"))
    for i in range(9):
        PA.add_note("Google Photos", f"Tip number {i}", "auto")
    check("ten notes per app at most",
          "already has 10 notes" in refused(PA.add_note, "Google Photos", "One more tip", "card"))
    check("another app has its own ten", PA.add_note("YouTube Music", "Search is the magnifier",
                                                     "card")["ok"])
    check("notes_for reads one app's notes",
          PA.notes_for("youtube music") == ["Search is the magnifier"])
    first = PA.read_notes()[0]["id"]
    check("Forget removes exactly that one", PA.forget_note(first)
          and first not in [r["id"] for r in PA.read_notes()] and len(PA.read_notes()) == 10)
    check("forgetting it again says it was gone", PA.forget_note(first) is False)
    (TMP / "app_notes.json").write_text("{not json", encoding="utf-8")
    check("a damaged file reads as no notes, never an error", PA.read_notes() == [])


# =========================================================== 2. the choice

def t_the_choice_starts_at_offer_and_a_damaged_file_says_so():
    reset()
    check("no file: offer", AF.app_notes_setting() == {"mode": "offer", "why": ""})
    (TMP / "app_notes_choice.json").write_text('{"mode": "always"}', encoding="utf-8")
    st = AF.app_notes_setting()
    check("a damaged file: offer, and why", st["mode"] == "offer" and st["why"])
    reset()
    v = AF.app_notes_status(here=False)
    check("the status has three choices, each with pros and cons",
          [c["id"] for c in v["choices"]] == ["offer", "auto", "off"]
          and all(c["pros"] and c["cons"] for c in v["choices"]))
    check("the auto choice says plainly it is screen learning, not the owner's words",
          "not from your own words" in v["choices"][1]["cons"])
    check("either app may ask for the looser choice (2026-12-20)", v["can_loosen"] is True)


def t_lockdown_shuts_the_looser_choice():
    reset()
    real = AF.lockdown_on
    AF.lockdown_on = lambda: True
    try:
        for here in (True, False):
            code, out = AF.request_app_notes(
                {"action": "app_notes", "mode": "auto"}, here=here,
                gate=lambda *a: (_ for _ in ()).throw(AssertionError("card")),
                tier_of=lambda a: "ask", armed=lambda: True)
            check(f"Lockdown on: auto refused before any card (here={here})",
                  code == 409 and out.get("lockdown") and AF.app_notes_mode() == "offer", out)
        check("Lockdown on: neither app is offered the looser choice",
              AF.app_notes_status(here=True)["can_loosen"] is False)
        code, out = AF.request_app_notes({"action": "app_notes", "mode": "off"}, here=False)
        check("Lockdown on: the stricter choices still work at once", code == 200, out)
    finally:
        AF.lockdown_on = real


def t_offer_and_off_are_at_once_from_either_app():
    reset()
    code, out = AF.request_app_notes({"action": "app_notes", "mode": "off"}, here=False)
    check("off from a phone: 200, at once", code == 200 and out["changed"]
          and AF.app_notes_mode() == "off", out)
    code, out = AF.request_app_notes({"action": "app_notes", "mode": "offer"}, here=False)
    check("offer from a phone: 200, at once", code == 200 and AF.app_notes_mode() == "offer")
    code, out = AF.request_app_notes({"action": "app_notes", "mode": "sometimes"}, here=True)
    check("an unknown mode is 400, nothing changed", code == 400 and AF.app_notes_mode() == "offer")


def t_auto_is_one_card_on_this_pc_and_only_a_yes_sets_it():
    reset()
    jobs, seen = [], {}
    phone_jobs = []
    code, out = AF.request_app_notes(
        {"action": "app_notes", "mode": "auto"}, here=False, spawn=phone_jobs.append,
        gate=lambda *a: Verdict(False, "ask", "denied"), tier_of=lambda a: "ask",
        armed=lambda: True)
    check("auto from a phone: the same one card, approved with its fingerprint",
          code == 202 and out.get("waiting") and AF.PHONE_APPROVES in out.get("message", "")
          and AF.app_notes_mode() == "offer", out)
    for job in phone_jobs:
        job()
    check("... and a no changes nothing", AF.app_notes_mode() == "offer")

    def gate(action, detail, prompt):
        seen.update(action=action, prompt=prompt)
        return Verdict(False, "ask", "denied")

    kw = dict(gate=gate, tier_of=lambda a: "ask", spawn=jobs.append, armed=lambda: True, here=True)
    code, out = AF.request_app_notes({"action": "app_notes", "mode": "auto"}, **kw)
    check("auto on the PC: 202, waiting, and nothing changed yet",
          code == 202 and out["waiting"] and AF.app_notes_mode() == "offer", out)
    code2, _ = AF.request_app_notes({"action": "app_notes", "mode": "auto"}, **kw)
    check("a second ask while one waits is 409", code2 == 409)
    jobs.pop()()
    check("the card is the loosening action, with the cons on it",
          seen["action"] == AF.LOOSEN_ACTION and "Watch out:" in seen["prompt"])
    check("a no leaves offer", AF.app_notes_mode() == "offer"
          and AF.app_notes_status()["last"]["outcome"] == "denied")
    kw["gate"] = lambda a, d, p: Verdict(True, "ask", "approved")
    AF.request_app_notes({"action": "app_notes", "mode": "auto"}, **kw)
    jobs.pop()()
    check("a yes sets auto", AF.app_notes_mode() == "auto")
    kw["gate"] = lambda a, d, p: Verdict(True, "auto", "auto")
    reset()
    AF.request_app_notes({"action": "app_notes", "mode": "auto"}, **kw)
    jobs.pop()()
    check("an auto verdict is not a person's yes", AF.app_notes_mode() == "offer")
    reset()
    code, out = AF.request_app_notes({"action": "app_notes", "mode": "auto"},
                                     **dict(kw, armed=lambda: False))
    check("no Windows Hello check: 503, nothing raised", code == 503 and not jobs)


def t_forget_is_at_once_from_anywhere():
    reset()
    PA.add_note("Google Photos", "Albums are under Library", "card")
    nid = PA.read_notes()[0]["id"]
    code, out = AF.request_app_notes({"action": "app_notes", "forget": nid}, here=False)
    check("forget from a phone: 200, gone", code == 200 and out["changed"] is True
          and PA.read_notes() == [], out)
    code, out = AF.request_app_notes({"action": "app_notes", "forget": ""}, here=False)
    check("forget with no id is 400", code == 400)


# =========================================================== 3. the agent

def t_the_agent_follows_the_choice():
    reset()
    args = {"action": "remember", "name": "Google Photos", "note": "Albums are under Library"}
    AF.set_app_notes_mode("off")
    state, _words = AG._prepare_phone_apps(args)
    check("off: refused before any card", isinstance(state, AG._PhoneAppsRefused)
          and "chose not to" in state.problem)
    AF.set_app_notes_mode("offer")
    state, words = AG._prepare_phone_apps(args)
    check("offer: a card that quotes the note", isinstance(state, dict) and state["how"] == "card"
          and "Albums are under Library" in words)
    check("offer: never without a card", AG._app_note_without_card(AG.PHONE_APPS_TOOL, state) is False)
    AF.set_app_notes_mode("auto")
    state, _ = AG._prepare_phone_apps(args)
    check("auto: no card", state["how"] == "auto"
          and AG._app_note_without_card(AG.PHONE_APPS_TOOL, state) is True)
    AF.set_lockdown(True)
    check("auto under Lockdown: a card again",
          AG._app_note_without_card(AG.PHONE_APPS_TOOL, state) is False)
    AF.set_lockdown(False)
    out = AG._execute_phone_apps(args, state)
    check("saving writes the note, marked auto", out.get("ok") and PA.read_notes()[0]["how"] == "auto",
          out)
    bad = dict(args, name="Banking")
    state, _ = AG._prepare_phone_apps(bad)
    check("an app off the list is refused before any card", isinstance(state, AG._PhoneAppsRefused))


if __name__ == "__main__":
    try:
        for name, fn in list(globals().items()):
            if name.startswith("t_") and callable(fn):
                print(f"\n--- {name} ---")
                try:
                    fn()
                except Exception:
                    FAILED.append(name)
                    traceback.print_exc()
    finally:
        import shutil
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
