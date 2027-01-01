"""Faults found field-testing approval cards and reminders on a real phone.

The settings card names the setting and the change, its undo words are true,
Past approvals names it, the learning switches raise one card instead of two,
and two reminder phrasings are read without the model.

Run:  python -B backend/test_phone_approval_faults_2026_12_31.py
"""
from __future__ import annotations

import os
import sys
import tempfile
import traceback
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ["JARVIS_CONFIG_DIR"] = tempfile.mkdtemp()

import jarvis_card_risk as CR               # noqa: E402
import jarvis_card_words as CW              # noqa: E402
import jarvis_quick as Q                    # noqa: E402
import jarvis_settings_registry as R        # noqa: E402

PASSED: list = []
FAILED: list = []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def card(**detail):
    d = {"text": "x", "setting": "web_search", "was": "off", "now": "on",
         "asked_in_chat": True}
    d.update(detail)
    return {"id": "c1", "action": "change_own_config", "detail": d,
            "risk": {"reversible": "hard", "reach": "local"}}


def t_the_card_names_the_setting():
    name = R.chat_title_for_key("web_search")
    notice = CW.name_the_model(card(), {"title": "t", "summary": "s"})
    check("title says the setting and the change",
          notice["title"] == f'Atlas wants to change "{name}": off to on', notice)
    check("short line says both values", "from off to on" in notice["summary"], notice)
    check("the widget's line is plain words", notice["body"].startswith(
          "Now: off. Asked for: on.") and "revertible" not in notice["body"], notice)
    for bad in ({"setting": "no_such"}, {"now": "x\ny"}, {"asked_in_chat": False}):
        out = CW.name_the_model(card(**bad), {"title": "t"})
        check(f"words not from our tables are not shown {bad}", out["title"] == "t", out)


def t_the_voice_card_says_voice():
    import jarvis_voice_enroll as VE
    said = {VE._SETTING_WHAT[k] for k in VE._SETTING_WHAT}
    check("every voice setting line has words", said <= set(CW.VOICE_CHANGES), said)
    for what in ("replace the enrolled owner voice print",
                 VE.clear_card_detail({})["what"]):
        if not what:
            continue
        notice = CW.name_the_model(
            {"action": "change_own_config", "detail": {"what": what}}, {"title": "t"})
        check(f"title names the voice change: {what[:30]}",
              "voice" in notice["title"], notice)


def t_the_undo_words_are_true():
    words = [r["words"] for r in CR.reasons_for(card())]
    check("a settings card can be switched back", "Can be switched back" in words
          and "Hard to undo" not in words, words)
    other = card()
    other["detail"] = {"text": "edit a file"}
    words = [r["words"] for r in CR.reasons_for(other)]
    check("another config change still says hard", "Hard to undo" in words, words)


def t_past_approvals_name_the_setting():
    row = card()
    row["notice"] = CW.name_the_model(row, {"title": "t"})
    gate = types.SimpleNamespace(
        pending=lambda: [row],
        history=lambda limit=50: [{"id": "c1", "action": "change_own_config"},
                                  {"id": "c2", "action": "learning_sensitive_enable"}])
    CR.install(gate)
    gate.pending()
    first, second = gate.history()
    check("the decided card keeps the setting's name",
          first["notice"]["title"] == row["notice"]["title"], first)
    check("any other row gets the written title",
          second["notice"]["title"] == CW.title_for("learning_sensitive_enable"), second)


def t_learning_switches_raise_one_card():
    for key in ("background_learning", "learn_sensitive_topics", "learn_paraphrase"):
        setting = next(b for b in R.BOOL_SETTINGS if b.key == key)
        check(f"{key} on: only its own card", R.chat_change_needs_card(setting, True)[0] is False)


def t_reminders():
    for said, words in (("remind me in 3 mins stretch", "stretch"),
                        ("remind me in an hour and a half check the oven", "check the oven")):
        got = Q.match(said)
        check(said, got is not None and got.name == "reminder_set"
              and got.f["text"] == words, got)
    got = Q.match("in 3 mins stretch", said="When should I remind you?")
    check("answer to 'when?' sets the reminder",
          got is not None and got.name == "reminder_set" and got.f["text"] == "stretch", got)
    for said in (None, "When is the meeting?"):
        got = Q.match("in 3 mins stretch", said=said)
        check(f"not without that question ({said})", got is None, got)


def t_plain_words_for_the_sensitive_switch():
    for said in ("turn on remembering sensitive topics", "turn on remember sensitive topics"):
        got = Q.match(said)
        check(said, got is not None and got.f.get("key") == "learn_sensitive_topics", got)


def main() -> int:
    for t in [v for k, v in sorted(globals().items()) if k.startswith("t_")]:
        try:
            t()
        except Exception:
            FAILED.append(t.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
