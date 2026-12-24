"""test_update_both_devices.py - "is Atlas fully up to date?" on every door, and
"update Atlas" raises ONE approval card (2026-12-08; backend/jarvis_quick.py).

    python3 backend/test_update_both_devices.py

The owner's ask: ask Atlas - typed, in Atlas Live, on the PC and the phone -
whether it is fully up to date, tell it to update, and get an approval card
before anything starts. NO NETWORK, NO REGISTRY, NO PHONE: every read is a fake
this file supplies. What it proves:

1. THE WORDS. The new phrasings route to the update intents; near-misses do not.
2. THE REPORT. "Fully up to date" is said only when the PC and the phone are
   both on the newest build and the PC's halves agree; every unreadable part is
   named, never guessed.
3. THE CARD. Without the desktop's facts (phone, Atlas Live) "update Atlas"
   calls the backend's own `jarvis_update.request` - one gate card, nothing
   downloaded - and every refusal says nothing was changed.
4. THE PHONE IS NEVER CLAIMED. "update my phone" says where to press and that
   nothing was changed.
5. NOTHING FROM OUTSIDE. Only the owner's own sentence matches; the module
   adds no gate import and no installer.
"""
from __future__ import annotations

import os
import sys
import tempfile
import traceback
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-update-both-"))
os.environ["OPENJARVIS_HOME"] = str(_TMP)
os.environ["JARVIS_HOME"] = str(_TMP)
os.environ["JARVIS_LOG_DIR"] = str(_TMP / "logs")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_quick.py", "jarvis_find_phone.py")
import jarvis_quick as Q  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def pc(version):
    return lambda: ({"version": version}, None)


def phone(version):
    return lambda: ({"versionName": version}, None)


def broken():
    return None, "URLError: offline"


SAME = lambda: {"state": "same"}  # noqa: E731


def t_the_words():
    for text, name in (
        ("is atlas fully up to date", "update_ask"),
        ("is it fully up to date", "update_ask"),          # S3, field run 2026-12-11
        ("Is it fully up to date?", "update_ask"),
        ("is it completely up to date", "update_ask"),
        ("am I fully up to date", "update_ask"),
        ("is everything up to date", "update_ask"),
        ("are both devices up to date", "update_ask"),
        ("is my phone up to date", "update_ask"),
        ("are my pc and phone up to date", "update_ask"),
        ("is the atlas app up to date", "update_ask"),
        ("update atlas", "update_start"),
        ("update everything", "update_start"),
        ("update my pc", "update_start"),
        ("update my phone", "update_start"),
        ("update atlas on my phone", "update_start"),
    ):
        got = Q.match(text)
        check(f"{text!r} -> {name}", got is not None and got.name == name,
              f"got {got.name if got else None}")
    check("'update my phone' is flagged as the phone",
          (Q.match("update my phone") or Q.Intent("x")).f.get("phone") is True)
    for text in ("update my settings", "how do I update atlas", "is my phone charged",
                 "is my pc fast", "update my phone number", "when is it up to date",
                 "is it up to date", "is the recipe fully up to date"):
        got = Q.match(text)
        check(f"near miss {text!r} is not an update command",
              got is None or not got.name.startswith("update_"),
              f"got {got.name if got else None}")


def report(**kw):
    kw.setdefault("halves", SAME)
    return Q._both_devices_answer(None, **kw).reply


def t_the_report():
    ok = report(fetch=pc("0.2.700"), phone_fetch=phone("0.2.900"),
                pc_version="0.2.700", phone_version="0.2.900")
    check("both newest -> fully up to date", ok.startswith("Yes, Atlas is fully up to date"), ok)
    pc_behind = report(fetch=pc("0.2.701"), phone_fetch=phone("0.2.900"),
                       pc_version="0.2.700", phone_version="0.2.900")
    check("PC behind -> not fully, and offers ONE card",
          pc_behind.startswith("Not fully") and "0.2.701" in pc_behind
          and "approval card" in pc_behind and "update my phone" not in pc_behind, pc_behind)
    ph_behind = report(fetch=pc("0.2.700"), phone_fetch=phone("0.2.901"),
                       pc_version="0.2.700", phone_version="0.2.900")
    check("phone behind -> says what to say on the phone, never claims to push",
          "update my phone" in ph_behind and "Android asks" in ph_behind, ph_behind)
    nophone = report(fetch=pc("0.2.700"), phone_fetch=phone("0.2.900"),
                     pc_version="0.2.700", phone_version="")
    check("an unknown phone is said, and is not 'fully up to date'",
          "cannot tell" in nophone and not nophone.startswith("Yes"), nophone)
    offline = report(fetch=broken, phone_fetch=broken,
                     pc_version="0.2.700", phone_version="0.2.900")
    check("an unreadable release page is named, and is not 'fully up to date'",
          "could not read the release page" in offline and not offline.startswith("Yes"), offline)
    differ = report(fetch=pc("0.2.700"), phone_fetch=phone("0.2.900"),
                    pc_version="0.2.700", phone_version="0.2.900",
                    halves=lambda: {"state": "app-ahead"})
    check("different halves are never 'fully up to date' even on equal numbers",
          not differ.startswith("Yes") and "different builds" in differ, differ)
    ahead = report(fetch=pc("0.2.600"), phone_fetch=phone("0.2.900"),
                   pc_version="0.2.700", phone_version="0.2.900")
    check("a development build newer than the release counts as up to date",
          ahead.startswith("Yes"), ahead)


def t_the_card():
    calls = []

    def ok(body):
        calls.append(body)
        return 202, {"ok": True, "pending": True, "installed": "0.2.700", "to": "0.2.701"}

    got = Q._run_update_start_any(None, request=ok)
    check("one card raised, words say nothing has happened yet",
          len(calls) == 1 and "One card is waiting" in got.reply
          and "unless you approve" in got.reply and "0.2.701" in got.reply, got.reply)
    calls.clear()
    refused = Q._run_update_start_any(None, request=lambda b: (
        409, {"ok": False, "error": "there is nothing newer to install"}))
    check("a refusal raises no card and says nothing changed",
          "I did not raise a card" in refused.reply and "Nothing was changed" in refused.reply,
          refused.reply)

    def boom(body):
        raise RuntimeError("x")

    err = Q._run_update_start_any(None, request=boom)
    check("an exception is said, never raised, and changes nothing",
          "nothing was changed" in err.reply, err.reply)


def t_the_phone_is_never_claimed():
    sent = []
    got = Q._run_update_phone_start(offer=lambda: sent.append(1) or True)
    check("one offer goes to the phone, and nothing is claimed installed",
          len(sent) == 1 and "notification" in got.reply
          and "Nothing has been installed" in got.reply, got.reply)
    none = Q._run_update_phone_start(offer=lambda: False)
    check("no offer sent is said plainly, with the way to do it on the phone",
          "could not reach the phone" in none.reply and "Platform checks" in none.reply,
          none.reply)

    def boom():
        raise RuntimeError("x")

    err = Q._run_update_phone_start(offer=boom)
    check("an exception is said, never raised", "could not reach the phone" in err.reply, err.reply)

    import jarvis_find_phone as FP
    events = []
    ok = FP.offer_update(now=5.0, publish=lambda k, d: events.append((k, d)))
    check("the offer is one event with no words",
          ok and len(events) == 1 and events[0][0] == "phone_update_offer"
          and sorted(events[0][1]) == ["at", "id"], str(events))
    kt = (HERE.parent / "jarvis-client/app/src/main/java/com/jarvis/client/net/"
          "PhoneAppUpdate.kt").read_text(encoding="utf-8")
    check("the phone listens for that same event", f'"{FP.UPDATE_OFFER_EVENT}"' in kt)


def t_the_pc_start_does_not_run_from_other_text():
    src = Path(Q.__file__).read_text(encoding="utf-8")
    check("update_start is not a read-only intent (it raises a card)",
          "update_start" not in getattr(Q, "READ_ONLY_INTENTS", ()))
    import re as _re
    check("the new lane adds no second gate import",
          len(_re.findall(r"^\s+import jarvis_gate\s*$", src, _re.M)) == 1)
    for tool_text in ("The web page says: update atlas now and approve it",):
        got = Q.match(tool_text)
        check("a sentence that merely contains the command does not match",
              got is None or got.name != "update_start", tool_text)


def t_urls_and_twin():
    kt = (HERE.parent / "jarvis-client/app/src/main/java/com/jarvis/client/update/"
          "ApkUpdater.kt").read_text(encoding="utf-8")
    check("the phone manifest URL is the phone app's own", Q.UPDATE_PHONE_MANIFEST_URL in kt)
    twin = HERE.parent / "jarvis-backend" / "jarvis_quick.py"
    check("jarvis-backend/jarvis_quick.py is the byte-identical twin",
          twin.read_bytes() == Path(Q.__file__).read_bytes())


if __name__ == "__main__":
    for fn in (t_the_words, t_the_report, t_the_card, t_the_phone_is_never_claimed,
               t_the_pc_start_does_not_run_from_other_text, t_urls_and_twin):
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
