"""test_live_open_on_phone.py - "open Spotify" in Live on the phone opens on
the phone, and that is a setting the owner can change back to the PC.

WHY (2026-12-13, the owner's pick 5A in the Atlas Live tool review, "5a but
preferences for number 5 built with the ability to be changeable"): a Live
turn from the phone that said "open Spotify" was answered "I have asked this
PC to open Spotify", so the app opened on a PC across the room. Now:

  * the setting (`jarvis_live.open_apps_on`) is "phone" unless he changes it;
  * with it on the phone, the quick grammar hands the sentence to the model,
    the model is SHOWN control_phone (its card is unchanged: a tap opens it),
    and with phone control off he hears that plainly;
  * "pc", a typed turn and a desktop turn keep the old answer exactly;
  * "set where apps open from Live on my phone to PC" changes it, by chat or
    by voice, and the settings registry reads it back.

    python3 test_live_open_on_phone.py
"""
import atexit
import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "rebuilt"))
sys.path.append(str(HERE.parent / "jarvis-backend"))

# An empty config folder of this suite's own, made before any product module
# is imported: nothing here may read or write the owner's real settings.
_CFG = tempfile.TemporaryDirectory(prefix="jarvis-live-open-cfg-")
_SAVED_CONFIG_DIR = os.environ.get("OPENJARVIS_CONFIG_DIR")
os.environ["OPENJARVIS_CONFIG_DIR"] = _CFG.name


def _restore_env():
    if _SAVED_CONFIG_DIR is None:
        os.environ.pop("OPENJARVIS_CONFIG_DIR", None)
    else:
        os.environ["OPENJARVIS_CONFIG_DIR"] = _SAVED_CONFIG_DIR
    _CFG.cleanup()


atexit.register(_restore_env)

import jarvis_agent as A                     # noqa: E402
import jarvis_live as L                      # noqa: E402
import jarvis_quick as Q                     # noqa: E402
import jarvis_settings_registry as R         # noqa: E402
import jarvis_surface as S                   # noqa: E402

PASSED: list = []
FAILED: list = []


def check(name, ok, detail=None):
    (PASSED if ok else FAILED).append(name)
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  -> {detail!r}"))


def _reset_setting():
    try:
        L._open_apps_path().unlink()
    except FileNotFoundError:
        pass


def _run_open(text, *, surface, live, phone_tool_on=True):
    """The quick grammar's own answer to `text` on `surface`, Live or not."""
    saved = Q._enabled_tools_turn
    Q._enabled_tools_turn = (lambda: {"control_phone"}) if phone_tool_on else (lambda: set())
    S.set_current(surface)
    try:
        intent = Q.match(text)
        if intent is None:
            return "no-intent", None
        return intent, Q.run(intent, None, 0.0, live=live)
    finally:
        Q._enabled_tools_turn = saved
        S.set_current(None)


def t_the_phone_is_the_default_and_the_setting_changes():
    _reset_setting()
    check("default is the phone", L.open_apps_on() == "phone", L.open_apps_on())
    out = L.set_open_apps_on("pc")
    check("pc saves", out.get("ok") and L.open_apps_on() == "pc", out)
    check("pc words name the PC", "on the PC" in out.get("message", ""), out)
    out = L.set_open_apps_on("PC")
    check("same value again changes nothing", out.get("changed") is False, out)
    out = L.set_open_apps_on("tablet")
    check("an unknown place is refused", out.get("ok") is False and L.open_apps_on() == "pc", out)
    L._open_apps_path().write_text("not json", encoding="utf-8")
    check("a broken file reads as the phone", L.open_apps_on() == "phone", L.open_apps_on())
    _reset_setting()


def t_only_a_live_phone_turn_opens_on_the_phone():
    _reset_setting()
    check("live + phone", L.opens_on_phone(live=True, phone=True) is True)
    check("typed on the phone", L.opens_on_phone(live=False, phone=True) is False)
    check("live on the desktop", L.opens_on_phone(live=True, phone=False) is False)
    L.set_open_apps_on("pc")
    check("pc choice", L.opens_on_phone(live=True, phone=True) is False)
    _reset_setting()


def t_live_on_the_phone_hands_open_to_the_phone_tool():
    _reset_setting()
    intent, res = _run_open("open Spotify", surface=S.PHONE, live=True)
    check("the grammar still recognises the open", getattr(intent, "name", "") == "open_app", intent)
    check("with phone control on, the model takes it", res is None, res)
    intent, res = _run_open("open Spotify", surface=S.PHONE, live=True, phone_tool_on=False)
    said = str(getattr(res, "said", "") or getattr(res, "text", "") or res)
    check("with phone control off, it is said plainly and nothing opens",
          res is not None and not getattr(res, "open_app", None), res)
    check("...and it does not claim the PC", "this PC to open" not in said, said)
    _reset_setting()


def t_the_old_answer_stands_everywhere_else():
    _reset_setting()
    for label, surface, live in (("typed on the phone", S.PHONE, False),
                                 ("live on the desktop", S.DESKTOP, True)):
        _intent, res = _run_open("open Spotify", surface=surface, live=live)
        check(label + " keeps the PC open", getattr(res, "open_app", None) == "spotify", res)
    L.set_open_apps_on("pc")
    _intent, res = _run_open("open Spotify", surface=S.PHONE, live=True)
    check("the pc choice keeps the PC open", getattr(res, "open_app", None) == "spotify", res)
    _intent, res = _run_open("open the brain", surface=S.PHONE, live=True)
    check("Atlas's own Brain keeps its phone words", res is not None and not getattr(res, "open_app", None), res)
    _reset_setting()


def t_the_model_is_shown_the_phone_tool():
    _reset_setting()
    S.set_current(S.PHONE)
    try:
        q = A.phone_open_question("open Spotify", live=True)
        check("the diet reads the sentence as a phone request", q == "open Spotify on my phone", q)
        check("control_phone's own hints match it",
              any(rx.search(q) for rx in A._TOOL_HINTS_RX["control_phone"]), q)
        check("the note is added for this turn", A._phone_open_applies("open Spotify", live=True))
        check("a typed turn is left alone", A.phone_open_question("open Spotify", live=False) == "open Spotify")
        check("a non-app sentence is left alone",
              A.phone_open_question("what time is it", live=True) == "what time is it")
        L.set_open_apps_on("pc")
        check("the pc choice is left alone", A.phone_open_question("open Spotify", live=True) == "open Spotify")
    finally:
        S.set_current(None)
        _reset_setting()
    S.set_current(S.DESKTOP)
    try:
        check("a desktop Live turn is left alone",
              A.phone_open_question("open Spotify", live=True) == "open Spotify")
    finally:
        S.set_current(None)


def t_it_is_changed_by_chat_or_voice():
    _reset_setting()
    intent = Q.match("set where apps open from live on my phone to pc")
    check("the sentence names the setting",
          getattr(intent, "name", "") == "settings_choice"
          and intent.f.get("key") == "live_phone_open_apps" and intent.f.get("value") == "pc", intent)
    row = next(c for c in R.CHOICE_SETTINGS if c.key == "live_phone_open_apps")
    out = row.set("pc")
    check("the setter saves it", out.ok and L.open_apps_on() == "pc", out)
    check("the registry reads it back in its own words", row.now() in ("pc",), row.now())
    out = row.set("phone")
    check("and back to the phone", out.ok and L.open_apps_on() == "phone" and row.now() == "phone", out)
    _reset_setting()


if __name__ == "__main__":
    for fn in (t_the_phone_is_the_default_and_the_setting_changes,
               t_only_a_live_phone_turn_opens_on_the_phone,
               t_live_on_the_phone_hands_open_to_the_phone_tool,
               t_the_old_answer_stands_everywhere_else,
               t_the_model_is_shown_the_phone_tool,
               t_it_is_changed_by_chat_or_voice):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
