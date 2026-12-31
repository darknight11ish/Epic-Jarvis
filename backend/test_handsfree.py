"""test_handsfree.py - hands-free mode: the switch, the read-out, the spoken
answer, and the text message.

    py -3 -B backend/test_handsfree.py

THE OWNER'S REQUEST (2026-11-04, their own words): "a handfree setting that i
can turn off in chat, jarvis live, or through settings. in this mode any
approval card for a task i ask jarvis to do will automatically be read out and
i can answer confirm or deny (including verbally) and it will approve the card.
i want jarvis to be able to write text messages to contacts for me in
particular among the full fledged handsfree mode".

And their answer to the security question, on a clickable card: **"A voice yes
counts for every card."** The decision record is
`decisions.d/2026-11-04-handsfree-voice-approval.md`; the sentence it
supersedes ("Never approve-by-voice") is still in docs/ARCHITECTURE.md, marked.

WHAT IS PROVED HERE, and what is not:

  * the switch is OFF in both shipped templates, OFF is instant and cardless,
    and ON is ONE ask-tier card (`handsfree_enable`) - refused, it stays off;
  * the writer edits ONE line of the owner's settings file and leaves every
    other byte (comments, order) alone;
  * a waiting card is announced as `handsfree_card` with the card's OWN notice
    words, and the announcement approves nothing;
  * a spoken approval is refused unless the voice check is switched on in
    owner-only mode AND a print was found AND a voice-ID model can compare it:
    broad/other modes fail closed before any words, a print that could not be
    compared gets its real reason, turning hands-free on is refused while the
    voice check is off or not owner-only, the read-out only invites a yes when
    that check can actually run, and the default path passes the owner
    embedder;
  * one spoken clip answers ONE card: the words are transcribed on the PC,
    the OWNER'S VOICE IS CHECKED FIRST (a stranger's clip never becomes words),
    a closed vocabulary decides, the 60-second window is enforced, an unclear
    answer is asked once more and then treated as a deny, and the decision goes
    through the SAME `jarvis_gate.decide()` a tap uses - with the stamp a
    Windows Hello approval leaves, which is the narrow branch the owner chose;
  * outside hands-free mode nothing at all happens, and nothing else in the
    tree can take a voice yes (structural `ast` checks - no source-text pins);
  * a text message is ONE card naming the contact and the exact words, handed
    to the phone as `phone_command`, and the PC never claims it was sent: only
    the phone's own result makes a receipt.

NOT PROVED HERE, plainly: no real microphone clip is recorded, no real speech
model or voice print is loaded (both are stand-ins), no phone receives a
command, and no SMS is sent. Those are the phone lane's and a desk test's.

No pytest, no network, no model, no audio device. Real files in a temporary
folder for the setting and the receipts; everything else is a stand-in.
"""
from __future__ import annotations

import ast
import base64
import json
import shutil
import sys
import tempfile
import traceback
import types
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
REPO = HERE.parent

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-handsfree-"))
_CONFIG = _TMP / "config"
_CONFIG.mkdir(parents=True, exist_ok=True)
_TEMPLATE = HERE / "rebuilt" / "jarvis-framework.toml"
(_CONFIG / "jarvis-framework.toml").write_bytes(_TEMPLATE.read_bytes())
import os  # noqa: E402

os.environ["OPENJARVIS_CONFIG_DIR"] = str(_CONFIG)
os.environ["JARVIS_CONFIG_DIR"] = str(_CONFIG)

sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "rebuilt"))
# The two gate modules are the base folder's (they are patched, not
# shipped). Appended, never inserted: a copy there must never shadow one
# this repository ships.
sys.path.append(str(REPO / "jarvis-backend"))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_handsfree.py", "jarvis_card_words.py")

import jarvis_handsfree as HF  # noqa: E402
import jarvis_card_words as CW  # noqa: E402
import jarvis_voice as V  # noqa: E402

try:
    import tomllib
except ModuleNotFoundError:                       # Python < 3.11
    try:
        import tomli as tomllib                   # type: ignore
    except ModuleNotFoundError:
        tomllib = None

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok    " if cond else "FAIL  ") + name)
    if not cond and detail:
        print("        " + str(detail)[-900:])


def eq(name, got, want):
    check(name, got == want, f"got {got!r}, wanted {want!r}")


# --------------------------------------------------------------------------
#   Stand-ins: nothing here loads a model, a microphone or a phone
# --------------------------------------------------------------------------

CLIP = base64.b64encode(b"RIFF-fake-wav-bytes" * 8).decode("ascii")
SAMPLES = [0.0] * 3200
RATE = 16000


def _wav(_raw):
    return SAMPLES, RATE


def _real_verdict(is_owner, reason="", mode="owner", voice_print="general"):
    """A REAL `jarvis_voice.Verdict`, in the shape `verify()` returns on an
    owner-mode pass: mode "owner" and the label of the print that decided it.
    Broad mode and a no-print refusal pass their own mode/voice_print, so the
    approval path is tested against the real object, not a stand-in class."""
    return V.Verdict(is_owner=is_owner, mode=mode, voice_print=voice_print,
                     reason=reason)


def owner_voice(_samples, _rate):
    return _real_verdict(True, "recognised")


def stranger_voice(_samples, _rate):
    return _real_verdict(False, "does not match the owner's voice print")


class _Row(dict):
    pass


def row(rid="c1", action="send_text_message", expires_in=None):
    item = _Row(id=rid, action=action, tier="ask")
    if expires_in is not None:
        item["expires_in"] = expires_in
    return item


class _Notice(dict):
    pass


class _Gate:
    """The two reads `read_out`/`_row` make, and nothing else."""

    def __init__(self, rows=None):
        self.rows = list(rows or [])

    def notice_for(self, item):
        return _Notice(title=CW.title_for(item.get("action")),
                       body="it sends the message shown. nothing has happened yet.")

    def pending(self):
        return list(self.rows)


class _Checker:
    """jarvis_gate.check's shape: called once, returns a Verdict-like."""

    def __init__(self, allowed=True, reason="denied by a human"):
        self.allowed = allowed
        self.reason = reason
        self.calls = []

    def __call__(self, action, detail, prompt):
        self.calls.append({"action": action, "detail": detail, "prompt": prompt})
        return types.SimpleNamespace(allowed=self.allowed, reason=self.reason,
                                     request_id="card-1", tier="ask",
                                     outcome="approved" if self.allowed else "denied")


class _Ordered:
    """One recorder for stamp/decide/transcribe/verify, so ORDER is visible."""

    def __init__(self, decide_answer=True):
        self.calls = []
        self.decide_answer = decide_answer

    def stamp(self, card_id, action):
        self.calls.append(("stamp", card_id, action))

    def decide(self, card_id, approved):
        self.calls.append(("decide", card_id, approved))
        return self.decide_answer

    def transcribe(self, _samples, _rate):
        self.calls.append(("transcribe",))
        return self._heard

    def verify(self, _samples, _rate):
        self.calls.append(("verify",))
        return self._verdict

    def set_heard(self, heard, verdict=None):
        self._heard = heard
        self._verdict = verdict or _real_verdict(True, "recognised")
        return self


def _on():
    HF.set_enabled(True)
    HF._clear()


def _off():
    HF.set_enabled(False)
    HF._clear()


def _voice_cfg(*, mode=None, enabled=None):
    """Change `[voice]` in this suite's OWN temporary copy (never the owner's),
    then reload the real reader. Restore with `mode="owner", enabled=True`."""
    p = _CONFIG / "jarvis-framework.toml"
    lines = p.read_text(encoding="utf-8").splitlines(keepends=True)
    inside = False
    for i, line in enumerate(lines):
        s = line.strip()
        if s == "[voice]":
            inside = True
            continue
        if inside and s.startswith("[") and s.endswith("]"):
            break
        if not inside:
            continue
        if mode is not None and s.startswith("mode ="):
            lines[i] = f'mode = "{mode}"\n'
        elif enabled is not None and s.startswith("enabled ="):
            lines[i] = f"enabled = {str(bool(enabled)).lower()}\n"
    p.write_text("".join(lines), encoding="utf-8")
    HF._reload()


def _answer(heard, *, verdict=None, decide_answer=True, has_print=True,
            card="c1", now=None, readout=True, rows=None, verify=None):
    """One whole answer through the real route function, with stand-ins."""
    rec = _Ordered(decide_answer).set_heard(heard, verdict)
    gate = _Gate(rows if rows is not None else [row(card)])
    if readout and gate.rows:
        HF.read_out(gate.rows[0], now=now, gate=gate)
    code, out = HF.answer(card, CLIP, RATE, gate=gate, decide=rec.decide,
                          stamp=rec.stamp, transcribe=rec.transcribe,
                          verify=verify or rec.verify, has_print=lambda: has_print,
                          read_wav=_wav, now=now)
    return code, out, rec, gate


# --------------------------------------------------------------------------
#   1. The switch
# --------------------------------------------------------------------------

def t_the_switch_is_off_in_both_shipped_templates():
    for path in (HERE / "rebuilt" / "jarvis-framework.toml",
                 REPO / "jarvis-backend" / "jarvis-framework.toml"):
        if tomllib is None:
            text = path.read_text(encoding="utf-8")
            check(f"{path.name} carries [handsfree] enabled = false", 
                  "[handsfree]\nenabled = false" in text)
            continue
        doc = tomllib.loads(path.read_text(encoding="utf-8"))
        eq(f"{path} [handsfree] enabled", (doc.get("handsfree") or {}).get("enabled"), False)
        eq(f"{path} [autonomy.tiers] send_text_message", 
           (doc.get("autonomy") or {}).get("tiers", {}).get("send_text_message"), "ask")
        check(f"{path} offers send_text_message to the model",
              "send_text_message" in (doc.get("tools") or {}).get("enabled", []))


def t_off_is_the_default_and_the_template_says_so():
    _off()
    eq("hands-free is off in a fresh install", HF.enabled(), False)


def t_off_is_instant_and_raises_nothing():
    _off()
    checker = _Checker()
    code, out = HF.request_enabled(False, gate=checker)
    eq("turning OFF answers 200", code, 200)
    eq("turning OFF approved nothing and asked nothing", checker.calls, [])
    eq("turning OFF leaves the mode off", HF.enabled(), False)


def t_on_is_one_ask_card_and_only_that_card_turns_it_on():
    _off()
    checker = _Checker(allowed=False, reason="the owner said no")
    code, out = HF.request_enabled(True, gate=checker)
    eq("a refused ON answers 403", code, 403)
    eq("a refused ON leaves the mode off", HF.enabled(), False)
    eq("a refused ON raised exactly ONE card", len(checker.calls), 1)
    eq("that card is the hands-free one", checker.calls[0]["action"], HF.ACTION_ENABLE)
    check("the card's words say what changes and how to answer",
          "spoken yes or no" in checker.calls[0]["prompt"]
          and "Windows Hello" in checker.calls[0]["prompt"], checker.calls[0]["prompt"][:200])
    _off()
    checker = _Checker(allowed=True)
    code, out = HF.request_enabled(True, gate=checker)
    eq("an approved ON answers 200", code, 200)
    eq("an approved ON raises exactly ONE card", len(checker.calls), 1)
    eq("an approved ON turns the mode on", HF.enabled(), True)
    again = _Checker()
    code, out = HF.request_enabled(True, gate=again)
    eq("ON already on asks nobody", again.calls, [])
    eq("ON already on still answers 200", code, 200)
    _off()


def t_hands_free_refuses_to_turn_on_while_the_voice_check_is_not_owner_only():
    """Broad mode (+ an unknown mode, and the voice check switched off) must
    not let hands-free turn on with a voice-check promise it cannot keep."""
    _off()
    _voice_cfg(mode="owner", enabled=True)
    try:
        for label, kwargs, needle in (
                ("broad mode", {"mode": "broad", "enabled": True}, "any voice"),
                ("any other voice mode", {"mode": "strict", "enabled": True},
                 "not owner-only"),
                ("the voice check switched off",
                 {"mode": "owner", "enabled": False}, "switched off")):
            _voice_cfg(**kwargs)
            checker = _Checker(allowed=True)
            code, out = HF.request_enabled(True, gate=checker)
            eq(f"turning hands-free on is refused in {label}", code, 409)
            eq(f"... and raises no card in {label}", checker.calls, [])
            eq(f"... and leaves hands-free off in {label}", HF.enabled(), False)
            check(f"... with a clear reason in {label}",
                  needle in out.get("error", ""), out)
        _voice_cfg(mode="owner", enabled=True)
        checker = _Checker(allowed=True)
        code, out = HF.request_enabled(True, gate=checker)
        eq("with the voice check back in owner mode, ON raises its card", code, 200)
        eq("... and turns the mode on", HF.enabled(), True)
    finally:
        _voice_cfg(mode="owner", enabled=True)
    _off()


def t_the_enable_card_and_settings_detail_state_the_real_condition():
    _off()
    _voice_cfg(mode="owner", enabled=True)
    checker = _Checker(allowed=False, reason="the owner said no")
    code, out = HF.request_enabled(True, gate=checker)
    eq("the enable card is still one ask-tier handsfree card", len(checker.calls), 1)
    prompt = checker.calls[0]["prompt"]
    check("the enable card says a spoken answer needs owner-only mode and a trained print",
          "owner-only" in prompt and "voice print" in prompt
          and "no print" in prompt, prompt)
    check("... and says broad mode refuses a spoken answer",
          "broad mode" in prompt and "refused" in prompt, prompt)
    check("the settings detail states the same real condition",
          "owner-only" in HF.DETAIL and "voice print" in HF.DETAIL
          and "broad mode" in HF.DETAIL
          and "turning hands-free on is refused while the voice check is off or not owner-only"
          in HF.DETAIL, HF.DETAIL)
    code, body = HF.handle_get(HF.PATH)
    eq("the read carries that detail", body["detail"], HF.DETAIL)
    _off()


def t_the_writer_changes_one_line_and_nothing_else():
    p = Path(tempfile.mkdtemp(prefix="hf-toml-")) / "jarvis-framework.toml"
    shutil.copyfile(_TEMPLATE, p)
    before = p.read_text(encoding="utf-8")
    HF.set_enabled(True, path=p)
    after = p.read_text(encoding="utf-8")
    eq("exactly ONE line differs when the mode is turned on",
       sum(1 for a, b in zip(before.splitlines(), after.splitlines()) if a != b)
       + abs(len(before.splitlines()) - len(after.splitlines())), 1)
    if tomllib is not None:
        eq("the file still parses and says on",
           (tomllib.loads(after).get("handsfree") or {}).get("enabled"), True)
        eq("and every other section is intact",
           tomllib.loads(after).get("tools"), tomllib.loads(before).get("tools"))
    HF.set_enabled(False, path=p)
    if tomllib is not None:
        eq("turning it off writes false",
           (tomllib.loads(p.read_text(encoding="utf-8")).get("handsfree") or {}).get("enabled"),
           False)
    # A missing [handsfree] section is ADDED, not assumed: an older settings
    # file that predates this feature must still be able to turn it on.
    older = Path(tempfile.mkdtemp(prefix="hf-old-")) / "jarvis-framework.toml"
    text = before.replace("[handsfree]\nenabled = false\n", "")
    older.write_text(text, encoding="utf-8")
    HF.set_enabled(True, path=older)
    if tomllib is not None:
        eq("a settings file with no [handsfree] gains one",
           (tomllib.loads(older.read_text(encoding="utf-8")).get("handsfree") or {}).get("enabled"),
           True)
    # A file that is not there is a plain refusal, never a silent success.
    try:
        HF.set_enabled(True, path=_TMP / "does-not-exist.toml")
        check("a missing settings file is refused", False)
    except HF.Refused as exc:
        check("a missing settings file is refused with a sentence",
              "settings file" in str(exc), str(exc))


def t_the_chat_and_voice_phrase_reaches_the_same_writer():
    import jarvis_quick as Q
    for said in ("turn on hands-free mode", "turn off hands-free",
                 "turn on hands free mode", "enable hands-free",
                 "disable handsfree", "switch off hands-free mode"):
        got = Q.match(said)
        ok = got is not None and got.name == "settings_bool" \
            and got.f.get("key") == "handsfree"
        check(f'"{said}" reaches the hands-free switch', ok, got)


# --------------------------------------------------------------------------
#   2. The read-out
# --------------------------------------------------------------------------

def t_the_read_out_says_who_and_what():
    """The owner's pick of 2026-12-27: a spoken yes follows who and what."""
    _on()

    class _Cards(_Gate):
        def card_text(self, detail, prompt):
            return (detail or {}).get("text") or prompt

    def said(text, **extra):
        item = row("w1", "send_email")
        item["detail"] = {"text": text}
        item.update(extra)
        return HF.read_out(item, now=1000.0, gate=_Cards([item]))["say"]

    email = ("Send this email from your account? It goes only if you approve.\n\n"
             "From: me@example.com\nTo: alex@example.com\nCc: (nobody)\n"
             "Subject: Lunch on Friday\n\nTo: someone-else@example.com\nsecret body")
    out = said(email)
    check("an email says who and the subject",
          "To alex@example.com." in out and "Subject: Lunch on Friday." in out, out)
    check("... never the body, nor a To: line written inside it",
          "secret body" not in out and "someone-else" not in out, out)
    out = said("Send a text message to Mom:\n\nRunning late\n\n" + HF.SMS_CARD_TAIL)
    check("a text says who and the words", "To Mom. It says: Running late." in out, out)
    out = said("Send a text message to Mom:\n\nThe door code is 4411\n\n" + HF.SMS_CARD_TAIL)
    check("... but a code is never said aloud", "4411" not in out and "To Mom" in out, out)
    out = said('tool send_email {"to": "x"}', risk={"reach": "outbound"})
    check("unreadable details say to look", HF.SAID_CHECK_CARD in out, out)
    out = said(email, raised={"quote": "hurry"})
    check("a rushed card says so", HF.SAID_RUSHED in out and "hurry\"" not in out, out)


def t_the_read_out_carries_the_cards_own_words():
    _on()
    # The readiness gate itself is proved in
    # t_the_read_out_invites_a_yes_only_when_the_voice_check_can_run; here we
    # only ask what the read-out says when a spoken answer can be taken.
    with mock.patch.object(HF, "_spoken_ready", lambda: (True, "")):
        gate = _Gate([row("c9", "send_text_message")])
        payload = HF.read_out(gate.pending()[0], now=1000.0, gate=gate)
        eq("the read-out names the card", payload["card_id"], "c9")
        eq("the read-out names the action", payload["action"], "send_text_message")
        eq("the payload is exactly the frozen four fields",
           sorted(payload), ["action", "card_id", "expires_in_sec", "say"])
        check("the say starts with the card's own title",
              payload["say"].startswith(CW.title_for("send_text_message")), payload["say"])
        check("the say ends with the one sentence that says how to answer",
              payload["say"].endswith(CW.HANDSFREE_ASK), payload["say"])
        eq("the window is the whole minute", payload["expires_in_sec"], 60)
        # A card with less time left than the window gets the shorter one: the
        # spoken answer must never outlive the card it answers.
        tight = HF.read_out(_Gate([row("c10", "send_text_message", expires_in=12)]).rows[0],
                            now=1000.0, gate=_Gate([row("c10", "send_text_message")]))
        ok = tight["expires_in_sec"] <= 12
        check("a card with 12 seconds left gets at most 12", ok, tight["expires_in_sec"])
    HF._clear()


def t_the_read_out_is_a_notification_and_never_an_approval():
    _on()
    published = []
    rows = [row("c1"), row("c2", "edit_vault_note")]
    out = HF.tick(publish=lambda kind, data: published.append((kind, data)),
                  pending=lambda: list(rows), now=2000.0)
    eq("one event per waiting card", len(out), 2)
    eq("the event kind is handsfree_card",
       {k for k, _ in published}, {HF.READOUT_KIND})
    check("nothing was approved by reading a card out",
          all("approved" not in json.dumps(d) for _, d in published))
    again = HF.tick(publish=lambda kind, data: published.append((kind, data)),
                    pending=lambda: list(rows), now=2001.0)
    eq("a card is read out once, not every two seconds", again, [])
    rows.pop(0)
    HF.tick(publish=lambda kind, data: published.append((kind, data)),
            pending=lambda: list(rows), now=2002.0)
    check("an answered card's read-out is forgotten",
          "c1" not in HF._READOUTS, list(HF._READOUTS))
    _off()
    eq("with the mode off nothing is read out",
       HF.tick(publish=lambda *a: published.append(a), pending=lambda: [row("c3")]), [])


# --------------------------------------------------------------------------
#   3. The spoken answer
# --------------------------------------------------------------------------

def t_a_spoken_yes_approves_that_one_card_through_the_same_decision():
    _on()
    code, out, rec, _gate = _answer("yes")
    eq("a spoken yes answers 200", code, 200)
    eq("the heard words come back", out["heard"], "yes")
    eq("the decision is approved", out["decision"], "approved")
    eq("the card state is approved", out["card_state"], "approved")
    eq("it stamped, then decided - in that order",
       [c[0] for c in rec.calls if c[0] in ("stamp", "decide")], ["stamp", "decide"])
    stamps = [c for c in rec.calls if c[0] == "stamp"]
    check("the stamp names the card's real action",
          len(stamps) == 1 and stamps[0][2] == "send_text_message", stamps)
    check("it decided with a yes",
          [c for c in rec.calls if c[0] == "decide"] == [("decide", "c1", True)], rec.calls)
    check("the read-out is gone, so a second yes has nothing to answer",
          "c1" not in HF._READOUTS)
    code, out, rec2, _ = _answer("yes", readout=False)
    eq("a second yes for the same card is refused", code, 409)
    eq("... and decides nothing", rec2.calls, [])
    _off()


def t_a_spoken_no_denies_and_never_stamps():
    _on()
    code, out, rec, _ = _answer("no")
    eq("a spoken no answers 200", code, 200)
    eq("the decision is denied", out["decision"], "denied")
    eq("a denial stamps nothing (refusing needs no proof)",
       [c[0] for c in rec.calls if c[0] in ("stamp", "decide")], ["decide"])
    check("it decided with a no",
          [c for c in rec.calls if c[0] == "decide"] == [("decide", "c1", False)], rec.calls)
    _off()


def t_an_unclear_answer_is_asked_once_more_and_then_treated_as_a_deny():
    _on()
    code, out, rec, _ = _answer("yes please")
    eq("the first unclear answer answers 200", code, 200)
    eq("... and decides nothing yet", out["decision"], "again")
    eq("... the card is still waiting", out["card_state"], "pending")
    eq("... and it asks the question again", out["say"], HF.SAID_AGAIN)
    eq("... changing nothing", [c for c in rec.calls if c[0] in ("stamp", "decide")], [])
    code, out, rec, _ = _answer("what was that", readout=False)
    eq("the second unclear answer decides", code, 200)
    eq("... as a deny", out["decision"], "denied")
    check("... with no stamp", ("stamp", "c1", "send_text_message") not in rec.calls)
    eq("... and says so", out["say"], HF.SAID_UNCLEAR_DENIED)
    _off()


def t_the_window_is_sixty_seconds_and_the_clock_is_the_read_out_s():
    eq("the window is 60 seconds", HF.WINDOW_SEC, 60.0)
    _on()
    code, out, rec, _ = _answer("yes", now=1000.0)
    eq("a read-out answered at once works", code, 200)
    HF._clear()
    code, out, rec, _ = _answer("yes", now=2000.0)
    eq("a read-out answered inside the minute works", code, 200)
    HF._clear()
    # Read out at 3000, answered at 3060.5: the window is over.
    gate = _Gate([row("c1")])
    HF.read_out(gate.pending()[0], now=3000.0, gate=gate)
    late = _Ordered().set_heard("yes")
    code, out = HF.answer("c1", CLIP, RATE, gate=gate, decide=late.decide,
                          stamp=late.stamp, transcribe=late.transcribe,
                          verify=late.verify, has_print=lambda: True,
                          read_wav=_wav, now=3060.5)
    eq("an answer one second after the minute is refused", code, 409)
    eq("... and decides nothing", late.calls, [])
    _off()


def t_a_card_that_was_never_read_out_cannot_be_answered():
    _on()
    code, out, rec, _ = _answer("yes", readout=False)
    eq("a card with no read-out is refused", code, 409)
    eq("... and decides nothing", rec.calls, [])
    code, out, rec, _ = _answer("yes", card="another-card", rows=[row("c1")])
    eq("a different card's id answers nothing", code, 409)
    _off()


def t_a_stranger_is_refused_before_any_words_are_made():
    _on()
    code, out, rec, _ = _answer("yes", verdict=_real_verdict(False, "does not match"))
    eq("a clip that is not the owner is refused", code, 403)
    eq("the sentence is the voice module's own", out["say"], HF.SAID_NOT_YOUR_VOICE)
    check("it never turns a stranger's voice into words",
          ("transcribe",) not in rec.calls, rec.calls)
    check("... and never decides anything",
          [c for c in rec.calls if c[0] in ("stamp", "decide")] == [], rec.calls)
    _off()


def t_no_enrolled_voice_print_means_no_spoken_yes():
    _on()
    # No print enrolled: verify() is the voice module's own refusal, and the
    # module says why rather than falling back to words alone.
    code, out, rec, _ = _answer(
        "yes", verdict=_real_verdict(False, "no enrolled voice profile - run enrolment first",
                                     voice_print=""), has_print=False)
    eq("with no voice print a yes is refused", code, 403)
    check("... and the sentence says how to fix it",
          "train my voice" in out["say"], out["say"])
    check("... and no longer offers a 'say no' this path refuses too",
          "say no" not in out["say"].lower(), out["say"])
    check("... and nothing was stamped or decided",
          [c for c in rec.calls if c[0] in ("stamp", "decide")] == [], rec.calls)
    _off()


def t_broad_mode_and_another_voice_cannot_approve():
    """AUDIT H-4: broad mode makes the REAL verify() say is_owner True for any
    voice, with no print. The approval path must still refuse, before words."""
    _on()
    stranger = [0.25, -0.25] * 1600

    def verify_any_voice(samples, rate):
        with mock.patch.object(V, "_cfg",
                               lambda k, d=None: "broad" if k == "mode" else d):
            return V.verify(samples, sample_rate=rate)

    with mock.patch.object(V, "_cfg",
                           lambda k, d=None: "broad" if k == "mode" else d):
        broad = V.verify(stranger, sample_rate=RATE)
    check("the real voice check accepts any voice in broad mode, with no print",
          broad.is_owner is True and broad.mode == "broad"
          and broad.voice_print == "", broad)
    gate = _Gate([row("c1")])
    HF.read_out(gate.pending()[0], now=1000.0, gate=gate)
    rec = _Ordered()
    code, out = HF.answer("c1", CLIP, RATE, gate=gate, decide=rec.decide,
                          stamp=rec.stamp, transcribe=rec.transcribe,
                          verify=verify_any_voice, has_print=lambda: True,
                          read_wav=_wav, now=1000.0)
    eq("a broad-mode verdict is refused", code, 403)
    eq("... with the honest broad-mode sentence", out["say"], HF.SAID_BROAD)
    check("... that names any voice and does not send the owner to train",
          "any voice" in out["say"] and "train my voice" not in out["say"], out["say"])
    check("... and decides nothing: no words, no stamp, no decision",
          [c[0] for c in rec.calls if c[0] in ("transcribe", "stamp", "decide")] == [],
          rec.calls)
    eq("... the card is still waiting", out["card_state"], "unchanged")
    _off()


def t_broad_mode_already_on_still_refuses_spoken_approvals():
    _on()
    try:
        _voice_cfg(mode="broad")
        code, out, rec, _ = _answer(
            "yes", verdict=_real_verdict(True, "mode is broad: any voice is accepted",
                                         mode="broad", voice_print=""))
        eq("broad mode is refused even when hands-free was already on", code, 403)
        eq("... with the broad-mode sentence", out["say"], HF.SAID_BROAD)
        check("... and nothing was stamped or decided",
              [c for c in rec.calls if c[0] in ("stamp", "decide")] == [], rec.calls)
        code, out, rec, _ = _answer("yes", verdict=_real_verdict(True, "recognised"))
        eq("an owner-mode verdict cannot pass while the config says broad", code, 403)
        eq("... and it still gets the broad sentence", out["say"], HF.SAID_BROAD)
        check("... and nothing was decided", [c for c in rec.calls
                                             if c[0] in ("stamp", "decide")] == [], rec.calls)
    finally:
        _voice_cfg(mode="owner", enabled=True)
    _off()


def t_a_non_owner_or_missing_voice_mode_cannot_approve():
    _on()
    try:
        for mode in ("strict", "very strict", "off"):
            _voice_cfg(mode=mode)
            code, out, rec, _ = _answer(
                "yes", verdict=_real_verdict(True, "recognised", mode=mode))
            eq(f"a verdict in mode {mode!r} is refused", code, 403)
            eq(f"... with the not-owner-only sentence ({mode!r})",
               out["say"], HF.SAID_NOT_OWNER_ONLY)
            check(f"... and decides nothing ({mode!r})",
                  [c for c in rec.calls if c[0] in ("stamp", "decide")] == [], rec.calls)
        _voice_cfg(mode="owner")
        for label, v in (("no mode at all", _real_verdict(True, "recognised", mode="")),
                         ("a verdict without a mode field",
                          types.SimpleNamespace(is_owner=True))):
            code, out, rec, _ = _answer("yes", verdict=v)
            eq(f"{label} cannot approve", code, 403)
            eq(f"... and fails closed as not owner-only ({label})",
               out["say"], HF.SAID_NOT_OWNER_ONLY)
            check(f"... and decides nothing ({label})",
                  [c for c in rec.calls if c[0] in ("stamp", "decide")] == [], rec.calls)
    finally:
        _voice_cfg(mode="owner", enabled=True)
    _off()


def t_no_voice_print_cannot_approve_even_with_an_owner_mode_verdict():
    _on()
    with mock.patch.object(V, "_cfg", lambda k, d=None: d), \
            mock.patch.object(V, "find_profile", lambda mic="": (None, "")):
        real = V.verify(SAMPLES, sample_rate=RATE)
    check("the real voice check refuses owner mode with no profile",
          real.is_owner is False and real.mode == "owner"
          and "no enrolled voice profile" in real.reason, real)
    code, out, rec, _ = _answer("yes", verdict=real, has_print=False)
    eq("no print in owner mode cannot approve", code, 403)
    eq("... with the no-print sentence", out["say"], HF.SAID_NO_PRINT)
    check("... that tells the owner to train a voice",
          "train my voice" in out["say"], out["say"])
    check("... and stamps and decides nothing",
          [c for c in rec.calls if c[0] in ("stamp", "decide")] == [], rec.calls)
    # The print must be visible in the verdict too: a missing profile on disk
    # still gets the training sentence, while a print found with no print label
    # in the verdict is a "could not check" refusal, never "train my voice".
    for label, v, hp, want in (
            ("print found, verdict has no print label",
             _real_verdict(True, "recognised", voice_print=""), True,
             HF.SAID_VOICE_UNCHECKED),
            ("no profile found", _real_verdict(True, "recognised"), False,
             HF.SAID_NO_PRINT)):
        code, out, rec, _ = _answer("yes", verdict=v, has_print=hp)
        eq(f"{label} cannot approve", code, 403)
        eq(f"... with the honest sentence ({label})", out["say"], want)
        if hp:
            check(f"... which does not tell the owner to train ({label})",
                  "train my voice" not in out["say"], out["say"])
        check(f"... decides nothing ({label})",
              [c for c in rec.calls if c[0] in ("stamp", "decide")] == [], rec.calls)
    _off()


def t_a_valid_owner_mode_yes_with_a_print_still_approves():
    _on()
    v = _real_verdict(True, "recognised", mode="owner", voice_print="general")
    check("the verdict is the real Verdict type, owner mode with a print",
          isinstance(v, V.Verdict) and v.mode == "owner"
          and v.voice_print == "general", v)
    code, out, rec, _ = _answer("yes", verdict=v)
    eq("a valid owner-mode yes still answers 200", code, 200)
    eq("... and approves the card", out["decision"], "approved")
    check("... stamping then deciding",
          [c[0] for c in rec.calls if c[0] in ("stamp", "decide")]
          == ["stamp", "decide"], rec.calls)
    _off()


def t_a_real_owner_mode_verify_yes_still_approves():
    """The strongest form: the real `jarvis_voice.verify` runs with a semantic
    stand-in embedder and an in-memory print, returns a real owner-mode
    Verdict with a print label, and the route approves through the same gate."""
    _on()
    profile = V.VoiceProfile(embedder="test-owner-model", centroid=[1.0, 0.0, 0.0],
                             threshold=0.35, samples=5)

    class _OwnerEmbedder:
        name = "test-owner-model"
        semantic = True

        def embed(self, audio):
            return [1.0, 0.0, 0.0]

    seen = []

    def verify_owner(samples, rate):
        with mock.patch.object(V, "_cfg", lambda k, d=None: d), \
                mock.patch.object(V, "find_profile", lambda mic="": (profile, "general")):
            got = V.verify(samples, embedder=_OwnerEmbedder(), sample_rate=rate,
                           strong=False)
        seen.append(got)
        return got

    gate = _Gate([row("c1")])
    HF.read_out(gate.pending()[0], now=1000.0, gate=gate)
    rec = _Ordered().set_heard("yes")
    code, out = HF.answer("c1", CLIP, RATE, gate=gate, decide=rec.decide,
                          stamp=rec.stamp, transcribe=rec.transcribe,
                          verify=verify_owner, has_print=lambda: True,
                          read_wav=_wav, now=1000.0)
    check("the real voice check says owner, in owner mode, with a print label",
          bool(seen) and isinstance(seen[0], V.Verdict) and seen[0].is_owner is True
          and seen[0].mode == "owner" and seen[0].voice_print == "general", seen)
    eq("a real owner-mode yes still answers 200", code, 200)
    eq("... and approves the card", out["decision"], "approved")
    check("... stamping then deciding through the same gate",
          [c[0] for c in rec.calls if c[0] in ("stamp", "decide")]
          == ["stamp", "decide"], rec.calls)
    _off()


def t_the_default_verify_path_passes_the_owner_embedder():
    """`_verify_default` must give `jarvis_voice.verify` an embedder, as
    `jarvis_speech` does. Without one, verify() uses the non-semantic spectral
    fallback and refuses EVERY owner-mode yes as "no voice-ID model"."""
    _on()
    profile = V.VoiceProfile(embedder="default-path-model", centroid=[1.0, 0.0, 0.0],
                             threshold=0.35, samples=5)

    class _OwnerEmbedder:
        name = "default-path-model"
        semantic = True

        def embed(self, audio):
            return [1.0, 0.0, 0.0]

    gate = _Gate([row("c1")])
    HF.read_out(gate.pending()[0], now=1000.0, gate=gate)
    rec = _Ordered().set_heard("yes")
    with mock.patch.object(V, "_cfg", lambda k, d=None: d), \
            mock.patch.object(V, "find_profile", lambda mic="": (profile, "general")), \
            mock.patch.object(V, "EcapaEmbedder", lambda *a, **k: _OwnerEmbedder()), \
            mock.patch.object(V, "strong_embedder", lambda primary=None: None):
        code, out = HF.answer("c1", CLIP, RATE, gate=gate, decide=rec.decide,
                              stamp=rec.stamp, transcribe=rec.transcribe,
                              has_print=lambda: True, read_wav=_wav, now=1000.0)
    eq("the default verify path uses the owner embedder and answers 200", code, 200)
    eq("... and approves the card", out["decision"], "approved")
    check("... stamping then deciding through the same gate",
          [c[0] for c in rec.calls if c[0] in ("stamp", "decide")]
          == ["stamp", "decide"], rec.calls)
    _off()


def t_a_print_that_could_not_be_compared_gets_the_real_reason():
    """A print found + no model / wrong model / unreadable clip must not be
    told to train a voice they already have when training cannot help."""
    _on()
    profile = V.VoiceProfile(embedder="test-owner-model", centroid=[1.0, 0.0, 0.0],
                             threshold=0.35, samples=5)
    # (a) a print is found, but no semantic voice-ID model is available.
    with mock.patch.object(V, "_cfg", lambda k, d=None: d), \
            mock.patch.object(V, "find_profile", lambda mic="": (profile, "general")):
        no_model = V.verify(SAMPLES, sample_rate=RATE)
    check("the real voice check says no voice-ID model, with a print found",
          no_model.is_owner is False and no_model.mode == "owner"
          and no_model.voice_print == "" and "no voice-ID model" in no_model.reason,
          no_model)
    code, out, rec, _ = _answer("yes", verdict=no_model, has_print=True)
    eq("no voice-ID model cannot approve", code, 403)
    eq("... with the install-the-model sentence", out["say"], HF.SAID_NO_MODEL)
    check("... which does not tell the owner to train a voice they already have",
          "train my voice" not in out["say"], out["say"])
    check("... and decides nothing",
          [c for c in rec.calls if c[0] in ("stamp", "decide")] == [], rec.calls)

    # (b) a print was made with another embedder: training again IS the fix.
    class _OtherEmbedder:
        name = "other-model"
        semantic = True

        def embed(self, audio):
            return [1.0, 0.0, 0.0]

    with mock.patch.object(V, "_cfg", lambda k, d=None: d), \
            mock.patch.object(V, "find_profile", lambda mic="": (profile, "general")):
        mismatch = V.verify(SAMPLES, embedder=_OtherEmbedder(), sample_rate=RATE,
                            strong=False)
    check("the real voice check says the print was enrolled with another model",
          mismatch.is_owner is False and mismatch.voice_print == ""
          and "re-enrol" in mismatch.reason, mismatch)
    code, out, rec, _ = _answer("yes", verdict=mismatch, has_print=True)
    eq("a print/model mismatch cannot approve", code, 403)
    eq("... with the train-again sentence", out["say"], HF.SAID_RETRAIN)
    check("... which does say to train again",
          "train my voice again" in out["say"], out["say"])
    check("... and decides nothing",
          [c for c in rec.calls if c[0] in ("stamp", "decide")] == [], rec.calls)

    # (c) a print is found, but the clip could not be compared at all.
    class _BrokenEmbedder:
        name = "test-owner-model"
        semantic = True

        def embed(self, audio):
            raise RuntimeError("unreadable audio")

    with mock.patch.object(V, "_cfg", lambda k, d=None: d), \
            mock.patch.object(V, "find_profile", lambda mic="": (profile, "general")):
        unread = V.verify(SAMPLES, embedder=_BrokenEmbedder(), sample_rate=RATE,
                          strong=False)
    check("the real voice check could not compare the clip",
          unread.is_owner is False and unread.voice_print == ""
          and "clip too short or silent" in unread.reason, unread)
    code, out, rec, _ = _answer("yes", verdict=unread, has_print=True)
    eq("a print that could not be compared cannot approve", code, 403)
    eq("... with the generic could-not-check sentence",
       out["say"], HF.SAID_VOICE_UNCHECKED)
    check("... which does not tell the owner to train",
          "train my voice" not in out["say"], out["say"])
    check("... and decides nothing",
          [c for c in rec.calls if c[0] in ("stamp", "decide")] == [], rec.calls)
    _off()


def t_with_the_voice_check_off_a_spoken_answer_is_refused_honestly():
    _on()
    try:
        _voice_cfg(mode="owner", enabled=False)
        code, out, rec, _ = _answer(
            "yes", verdict=_real_verdict(False, "voice is switched off in the config"))
        eq("with the voice check off a spoken yes is refused", code, 403)
        eq("... with the switched-off sentence", out["say"], HF.SAID_VOICE_OFF)
        check("... not 'that was not your voice'",
              "not your voice" not in out["say"], out["say"])
        check("... and decides nothing",
              [c for c in rec.calls if c[0] in ("stamp", "decide")] == [], rec.calls)
    finally:
        _voice_cfg(mode="owner", enabled=True)
    _off()


def t_the_read_out_does_not_invite_a_yes_that_would_be_refused():
    _on()
    try:
        _voice_cfg(mode="broad", enabled=True)
        gate = _Gate([row("c1")])
        payload = HF.read_out(gate.pending()[0], now=1000.0, gate=gate)
        check("in broad mode the read-out says spoken answers are off",
              CW.HANDSFREE_ASK not in payload["say"]
              and "spoken answers are off" in payload["say"]
              and "any voice" in payload["say"], payload["say"])
        _voice_cfg(mode="owner", enabled=False)
        gate = _Gate([row("c2")])
        payload = HF.read_out(gate.pending()[0], now=1000.0, gate=gate)
        check("with the voice check off the read-out says spoken answers are off",
              CW.HANDSFREE_ASK not in payload["say"]
              and "spoken answers are off" in payload["say"], payload["say"])
        _voice_cfg(mode="strict", enabled=True)
        gate = _Gate([row("c3")])
        payload = HF.read_out(gate.pending()[0], now=1000.0, gate=gate)
        check("in any other voice mode the read-out says not owner-only",
              CW.HANDSFREE_ASK not in payload["say"]
              and "not set to owner-only" in payload["say"], payload["say"])
        # P2 (review F1): owner mode + NO PRINT. Hands-free may be on, but no
        # spoken yes can pass, so the read-out must not say "Say yes".
        _voice_cfg(mode="owner", enabled=True)
        eq("the real readiness check says no print in this suite's config",
           HF._spoken_ready(), (False, "no_print"))
        gate = _Gate([row("c4")])
        payload = HF.read_out(gate.pending()[0], now=1000.0, gate=gate)
        check("in owner mode with no print the read-out does not invite a yes",
              CW.HANDSFREE_ASK not in payload["say"]
              and "train my voice" in payload["say"]
              and "won't take a spoken answer" in payload["say"], payload["say"])
    finally:
        _voice_cfg(mode="owner", enabled=True)
    _off()


def t_the_read_out_invites_a_yes_only_when_the_voice_check_can_run():
    """Owner mode alone is not enough: with no print, no voice-ID model, a
    print that needs retraining, or an unreadable voice check, the read-out
    says spoken answers are off instead of asking for a yes."""
    _on()
    model = _TMP / "model.onnx"
    profile = V.VoiceProfile(embedder="test-owner-model", centroid=[1.0, 0.0, 0.0],
                             threshold=0.35, samples=5)
    ready = {"enabled": True, "mode": "owner", "enrolled": True,
             "speaker_model": True, "needs_retraining": False}
    model.write_bytes(b"not a real model")
    try:
        with mock.patch.object(V, "find_profile", lambda mic="": (profile, "general")), \
                mock.patch.object(V, "speaker_model_path", lambda: model), \
                mock.patch.object(V, "status", lambda: dict(ready)):
            eq("owner mode + a print + a voice-ID model -> ready",
               HF._spoken_ready(), (True, ""))
            gate = _Gate([row("c1")])
            payload = HF.read_out(gate.pending()[0], now=1000.0, gate=gate)
            check("... and the read-out asks for one word again",
                  payload["say"].endswith(CW.HANDSFREE_ASK), payload["say"])
            with mock.patch.object(V, "speaker_model_path",
                                   lambda: _TMP / "missing.onnx"):
                eq("no voice-ID model -> not ready",
                   HF._spoken_ready(), (False, "no_model"))
                gate = _Gate([row("c2")])
                payload = HF.read_out(gate.pending()[0], now=1000.0, gate=gate)
                check("... and the read-out says the voice-ID model is missing, not 'say yes'",
                      CW.HANDSFREE_ASK not in payload["say"]
                      and "voice-ID model" in payload["say"]
                      and "Answer the card on your screen" in payload["say"],
                      payload["say"])
        with mock.patch.object(V, "find_profile", lambda mic="": (profile, "general")), \
                mock.patch.object(V, "speaker_model_path", lambda: model), \
                mock.patch.object(V, "status",
                                  lambda: {**ready, "needs_retraining": True}):
            eq("a print that needs retraining -> not ready",
               HF._spoken_ready(), (False, "retrain"))
            gate = _Gate([row("c3")])
            payload = HF.read_out(gate.pending()[0], now=1000.0, gate=gate)
            check("... and the read-out says train again, not 'say yes'",
                  CW.HANDSFREE_ASK not in payload["say"]
                  and "train my voice again" in payload["say"], payload["say"])
        with mock.patch.object(V, "find_profile", lambda mic="": (profile, "general")), \
                mock.patch.object(V, "speaker_model_path", lambda: model), \
                mock.patch.object(V, "status", side_effect=RuntimeError("broken")):
            eq("an unreadable voice status -> not ready",
               HF._spoken_ready(), (False, "unreadable"))
            gate = _Gate([row("c4")])
            payload = HF.read_out(gate.pending()[0], now=1000.0, gate=gate)
            check("... and the read-out does not say 'say yes'",
                  CW.HANDSFREE_ASK not in payload["say"]
                  and "couldn't check your voice" in payload["say"], payload["say"])
    finally:
        try:
            model.unlink()
        except OSError:
            pass
    _off()


def t_the_refusal_sentences_are_honest():
    check("the broad sentence names any voice and owner-only",
          "any voice" in HF.SAID_BROAD and "owner-only" in HF.SAID_BROAD,
          HF.SAID_BROAD)
    check("... and does not send the owner to train a voice first",
          "train my voice" not in HF.SAID_BROAD, HF.SAID_BROAD)
    check("the no-print sentence says train my voice, with no 'say no' this path refuses",
          "train my voice" in HF.SAID_NO_PRINT
          and "say no" not in HF.SAID_NO_PRINT.lower(), HF.SAID_NO_PRINT)
    check("the no-model sentence names the missing voice-ID model and does not send the owner to train",
          "voice-ID model" in HF.SAID_NO_MODEL
          and "train my voice" not in HF.SAID_NO_MODEL, HF.SAID_NO_MODEL)
    check("the retrain sentence says to train again",
          "train my voice again" in HF.SAID_RETRAIN, HF.SAID_RETRAIN)
    check("the could-not-check sentence does not claim a missing print",
          "couldn't check your voice" in HF.SAID_VOICE_UNCHECKED
          and "train my voice" not in HF.SAID_VOICE_UNCHECKED,
          HF.SAID_VOICE_UNCHECKED)
    check("the voice-off sentence names the switched-off check",
          "switched off" in HF.SAID_VOICE_OFF, HF.SAID_VOICE_OFF)
    check("the enable broad sentence names any voice",
          "any voice" in HF.SAID_ENABLE_BROAD, HF.SAID_ENABLE_BROAD)


def t_with_the_mode_off_a_spoken_yes_does_nothing_at_all():
    _off()
    code, out, rec, _ = _answer("yes")
    eq("with hands-free off the answer is refused", code, 403)
    eq("... with the sentence that says so", out["say"], HF.SAID_OFF)
    eq("... and nothing at all was done", rec.calls, [])
    code, out = HF.answer("c1", CLIP, RATE, now=0)
    eq("... even with no stand-ins at all", code, 403)


def t_a_card_that_is_no_longer_waiting_is_refused():
    _on()
    code, out, rec, _ = _answer("yes", rows=[])
    eq("a card that is not in the queue is refused", code, 409)
    eq("... and decides nothing", rec.calls, [])
    _off()


def t_a_late_decision_is_refused_and_never_claimed():
    _on()
    code, out, rec, _ = _answer("yes", decide_answer=False)
    eq("a card already settled answers 409", code, 409)
    eq("... and the answer says the card is gone", out["card_state"], "gone")
    _off()


def t_a_broken_clip_is_refused_plainly():
    _on()
    gate = _Gate([row("c1")])
    HF.read_out(gate.pending()[0], gate=gate)
    code, out = HF.answer("c1", "not base64 at all!!", RATE, gate=gate)
    eq("an unreadable clip answers 400", code, 400)
    code, out = HF.answer("c1", CLIP, 44100, gate=gate, read_wav=_wav)
    eq("a sample rate that disagrees with the clip answers 400", code, 400)
    code, out = HF.answer("", CLIP, RATE, gate=gate)
    eq("no card id answers 400", code, 400)
    _off()


def t_the_vocabulary_is_closed():
    eq("the confirm words are the seven the owner was promised",
       list(HF.CONFIRM),
       ["yes", "yeah", "confirm", "approve", "do it", "go ahead", "okay", "ok"])
    eq("the deny words are the seven the owner was promised",
       list(HF.DENY), ["no", "nope", "deny", "cancel", "stop", "don't", "do not"])
    eq('"Yes." is a yes', HF.match_words("Yes."), "confirm")
    eq('"go ahead" is a yes', HF.match_words("go ahead"), "confirm")
    eq('"No." is a no', HF.match_words("No."), "deny")
    eq('"don\'t" is a no', HF.match_words("don't"), "deny")
    eq('a sentence containing a yes is NOT a yes', HF.match_words("yes but wait"), "")
    eq('a sentence with no decision in it decides nothing', HF.match_words("what time is it"), "")
    eq("nothing heard decides nothing", HF.match_words(""), "")


def t_the_one_sentence_that_says_how_to_answer_matches_the_vocabulary():
    check("the ask sentence names both answers",
          "yes" in CW.HANDSFREE_ASK and "no" in CW.HANDSFREE_ASK, CW.HANDSFREE_ASK)
    # ONE definition, proved STRUCTURALLY rather than by pinning the text: a
    # definition is an ast.Assign/AnnAssign to that name (a docstring or a
    # comment can never be one), and the read-out is then asked to speak it.
    tree = ast.parse((HERE / "jarvis_card_words.py").read_text(encoding="utf-8"))
    defs = [node for node in ast.walk(tree)
            if isinstance(node, (ast.Assign, ast.AnnAssign))
            and any(isinstance(t, ast.Name) and t.id == "HANDSFREE_ASK"
                    for t in (getattr(node, "targets", None)
                              or [getattr(node, "target", None)]))]
    eq("the sentence has ONE definition in the card words", len(defs), 1)
    gate = _Gate([row("c1")])
    with mock.patch.object(HF, "_spoken_ready", lambda: (True, "")):
        said = HF.read_out(gate.pending()[0], gate=gate)
    check("and the read-out speaks that sentence, not a copy of its own words",
          CW.HANDSFREE_ASK in said["say"], said["say"])


# --------------------------------------------------------------------------
#   4. The narrow branch, and that it stays narrow
# --------------------------------------------------------------------------

def t_a_hello_card_is_approvable_by_voice_only_inside_hands_free():
    import jarvis_owner_check as OC
    import jarvis_gate as G
    # The gate believes an "approved" row only with a stamp from this process.
    # Nothing stamped: the gate's own check refuses (this is the non-hands-free
    # path, unchanged: Windows Hello is what leaves that stamp).
    check("an approval with no stamp is not believed",
          G._approval_stamped("card-x", "send_text_message") is False)
    # Hands-free: approve_one leaves the stamp a Hello approval would leave.
    OC.stamp("card-x", "send_text_message")
    check("a stamp from the hands-free branch IS believed",
          G._approval_stamped("card-x", "send_text_message") is True)
    check("and it is taken once, never twice",
          G._approval_stamped("card-x", "send_text_message") is False)


def t_nothing_outside_this_module_can_take_a_voice_yes():
    # Structural, not textual: the stamp a Hello approval leaves is CALLED in
    # exactly one place (an ast.Call, so a docstring or a comment can never
    # satisfy it), approve_one is the ONE function that calls it, and the other
    # modules cannot reach a voice yes because they never import this one.
    tree = ast.parse((HERE / "jarvis_handsfree.py").read_text(encoding="utf-8"))
    stamps = [node for node in ast.walk(tree)
              if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
              and node.func.attr == "stamp"
              and isinstance(node.func.value, ast.Name)
              and node.func.value.id == "jarvis_owner_check"]
    eq("the stamp is left in exactly ONE place", len(stamps), 1)
    approvers = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)
                 and node.name == "approve_one"]
    eq("and approve_one is the ONE function that does it", len(approvers), 1)
    defaults = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)
                and node.name == "_stamp_default"]
    inside = [s for s in stamps if defaults
              and defaults[0].lineno <= s.lineno <= (defaults[0].end_lineno
                                                     or defaults[0].lineno)]
    eq("... the ONE stamp call is in the module's own default stamp helper",
       len(inside), 1)
    wired = [node for node in ast.walk(approvers[0])
             if isinstance(node, ast.Name) and node.id == "_stamp_default"] if approvers else []
    check("... and approve_one is the ONE function that uses that helper",
          len(wired) == 1, len(wired))
    for name in ("jarvis_gate.py", "jarvis_owner_check.py", "jarvis_hud.py"):
        path = HERE / name
        if not path.is_file():
            path = REPO / "jarvis-backend" / name
        mod = ast.parse(path.read_text(encoding="utf-8"))
        imported = set()
        for node in ast.walk(mod):
            if isinstance(node, ast.Import):
                imported.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        check(f"{name} never imports hands-free, so no other path can stamp by voice",
              "jarvis_handsfree" not in imported, sorted(imported))
    # The test that proves the OTHER half: jarvis_owner_check's own risky path
    # is untouched. Its Hello decision has no hands-free branch in it - no name,
    # attribute or string anywhere in its own AST mentions the mode.
    oc = ast.parse((REPO / "jarvis-backend" / "jarvis_owner_check.py").read_text(
        encoding="utf-8"))
    mentions = [node for node in ast.walk(oc)
                if ((isinstance(node, ast.Constant) and isinstance(node.value, str)
                     and "handsfree" in node.value.lower())
                    or (isinstance(node, ast.Name) and "handsfree" in node.id.lower())
                    or (isinstance(node, ast.Attribute)
                        and "handsfree" in node.attr.lower()))]
    check("jarvis_owner_check has no hands-free exception in it", not mentions,
          mentions[:3])


def t_the_voice_is_checked_before_the_words_exist():
    _on()
    rec = _Ordered().set_heard("yes")
    gate = _Gate([row("c1")])
    HF.read_out(gate.pending()[0], gate=gate)
    HF.answer("c1", CLIP, RATE, gate=gate, decide=rec.decide, stamp=rec.stamp,
              transcribe=rec.transcribe, verify=rec.verify,
              has_print=lambda: True, read_wav=_wav)
    order = [c[0] for c in rec.calls]
    eq("the voice check comes before the transcription", order, ["verify", "transcribe",
                                                                "stamp", "decide"])
    _off()


# --------------------------------------------------------------------------
#   5. Text messages
# --------------------------------------------------------------------------

def _phone_one(_status=None):
    return {"devices": [{"id": "d1", "name": "Pixel 9", "kind": "phone",
                         "last_seen": int(__import__("time").time())}],
            "readable": True, "why": ""}


def t_the_text_card_names_the_contact_and_the_exact_words():
    _on()
    state, card = HF.prepare_sms({"contact": "Ann Example",
                                  "text": "Running ten minutes late."},
                                 phone=_phone_one)
    check("the card names the contact", "Ann Example" in card, card[:200])
    check("the card shows the message word for word",
          "Running ten minutes late." in card, card[:400])
    check("the card says the phone sends it and nothing has happened yet",
          "never stores a phone number" in card and "until you approve" in card, card[-300:])
    eq("the plan carries the contact", state["contact"], "Ann Example")
    eq("the plan carries the text", state["text"], "Running ten minutes late.")
    check("the plan has its own command id", bool(state.get("id")), state)
    _off()


def t_the_text_tool_refuses_when_hands_free_is_off():
    _off()
    try:
        HF.prepare_sms({"contact": "Ann", "text": "hello"}, phone=_phone_one)
        check("with hands-free off the text tool refuses", False)
    except HF.Refused as exc:
        check("with hands-free off the text tool refuses, and says why",
              "Hands-free mode is off" in str(exc), str(exc))


def t_the_text_tool_refuses_when_no_phone_is_paired():
    _on()
    for label, status in (
            ("no phone at all", {"devices": [], "readable": True, "why": ""}),
            ("an unreadable list", {"devices": [], "readable": False, "why": "broken"}),
    ):
        try:
            HF.prepare_sms({"contact": "Ann", "text": "hello"}, phone=lambda: status)
            check(f"with {label} the text tool refuses", False)
        except HF.Refused as exc:
            check(f"with {label} the text tool refuses, and says why",
                  bool(str(exc)), str(exc))
    # A phone that checked in a week ago still gets the command when it
    # reconnects, and the answer says so rather than pretending it is fresh.
    ok, why = HF._phone_ready(lambda: {"devices": [
        {"kind": "phone", "last_seen": 0}], "readable": True, "why": ""})
    check("a stale phone is still a phone", ok)
    check("... and the answer says it will get this when it connects",
          "next connects" in why, why)
    _off()


def t_the_dispatch_is_a_phone_command_and_never_claims_sent():
    _on()
    state, _card = HF.prepare_sms({"contact": "Ann", "text": "hello there"},
                                  phone=_phone_one)
    published = []
    out = HF.send(state, publish=lambda kind, data: published.append((kind, data)),
            phone=_phone_one)
    eq("the dispatch says asked, not sent", out.get("sent"), False)
    eq("... once", len(published), 1)
    kind, data = published[0]
    eq("the event kind is phone_command", kind, HF.PHONE_COMMAND_KIND)
    eq("it is a send_sms command", data["kind"], "send_sms")
    eq("it names the contact, and only the phone resolves it", data["contact"], "Ann")
    eq("it carries the text", data["text"], "hello there")
    eq("it carries the command id", data["id"], state["id"])
    eq("the frozen payload is exactly these four fields",
       sorted(data), ["contact", "id", "kind", "text"])
    check("the answer to the owner says the phone has not reported yet",
          "not sent" in out["said"], out.get("said"))
    _off()


def t_only_the_phones_own_result_makes_a_receipt():
    _on()
    state, _card = HF.prepare_sms({"contact": "Ann", "text": "hello there"},
                                  phone=_phone_one)
    HF.send(state, publish=lambda *a: None, phone=_phone_one)
    eq("no receipt exists before the phone reports", HF.receipts(), [])
    published = []
    code, out = HF.phone_result({"id": state["id"], "ok": True,
                                 "receipt": "SMS sent", "why": ""},
                                publish=lambda kind, data: published.append((kind, data)))
    eq("the result is accepted", code, 200)
    eq("... and says it was sent", out["sent"], True)
    eq("... and the event kind is phone_result", published[0][0], HF.PHONE_RESULT_KIND)
    rows = HF.receipts()
    eq("exactly one receipt was recorded", len(rows), 1)
    eq("the receipt names the contact", rows[0]["contact"], "Ann")
    eq("the receipt carries the phone's own words", rows[0]["receipt"], "SMS sent")
    check("the receipt keeps a hash of the text, never the text",
          len(rows[0].get("text_sha256") or "") == 64 and "hello there" not in json.dumps(rows[0]))
    code, out = HF.phone_result({"id": state["id"], "ok": True, "receipt": "again"})
    eq("a second result for the same command is refused", code, 409)


def t_a_result_for_a_command_this_pc_never_sent_is_refused():
    code, out = HF.phone_result({"id": "made-up-id", "ok": True, "receipt": "sent"})
    eq("an unknown command id is refused", code, 409)
    check("... and invents no receipt", "sent" not in json.dumps(out) or
          out.get("ok") is False, out)
    code, out = HF.phone_result({"ok": True})
    eq("a result with no id is refused", code, 400)


def t_a_result_that_failed_is_recorded_honestly():
    _on()
    state, _card = HF.prepare_sms({"contact": "Ann", "text": "hello"},
                                  phone=_phone_one)
    HF.send(state, publish=lambda *a: None, phone=_phone_one)
    code, out = HF.phone_result({"id": state["id"], "ok": False,
                                 "receipt": "", "why": "no signal"},
                                publish=lambda *a: None)
    eq("a failed send is accepted as a result", code, 200)
    eq("... and never says it was sent", out["sent"], False)
    check("... and the sentence says it did not send, with the phone's reason",
          "did not send" in out["say"] and "no signal" in out["say"], out["say"])
    eq("... and the receipt records the failure", HF.receipts()[-1]["ok"], False)
    _off()


# --------------------------------------------------------------------------
#   6. The audit receipt and the routes
# --------------------------------------------------------------------------

def t_the_audit_receipt_names_the_clip_the_words_and_the_decision():
    _on()
    seen = []
    real = HF._audit
    HF._audit = lambda event, detail: seen.append((event, dict(detail)))
    try:
        _answer("yes")
    finally:
        HF._audit = real
    answered = [d for e, d in seen if e == "handsfree.answer"]
    eq("exactly one decision receipt", len(answered), 1)
    d = answered[0]
    eq("the receipt names the card", d.get("card"), "c1")
    eq("the receipt names the action", d.get("action"), "send_text_message")
    eq("the receipt names the heard words", d.get("heard"), "yes")
    eq("the receipt names the decision", d.get("decision"), "approved")
    check("the receipt carries the clip's hash, not the clip",
          len(d.get("clip") or "") == 64 and CLIP not in json.dumps(d), d.get("clip"))
    eq("the receipt names who decided", d.get("by"), HF.BY)
    _off()


def t_the_routes_answer_one_card_at_a_time():
    _off()
    code, out = HF.handle_get(HF.PATH)
    eq("GET /api/handsfree is a read", code, 200)
    eq("... and says the mode is off", out["enabled"], False)
    eq("... and the window it advertises is the real one", out["window_sec"], 60)
    check("... and the vocabulary it advertises is the real one",
          out["vocabulary"]["confirm"] == list(HF.CONFIRM), out["vocabulary"])
    code, out = HF.handle_post(HF.PATH, {"enabled": False})
    eq("POST /api/handsfree takes a boolean", code, 200)
    code, out = HF.handle_post(HF.PATH, {"enabled": "yes please"})
    eq("... and refuses anything else", code, 400)
    _on()
    code, out = HF.handle_post(HF.ANSWER_PATH, {"card_id": ["a", "b"], "data_b64": CLIP})
    eq("the answer route takes ONE card id, never a list", code, 400)
    code, out = HF.handle_post("/api/not-a-route", {})
    eq("an unknown route is 404", code, 404)
    _off()


def t_the_module_adds_no_second_way_to_change_anything():
    tree = ast.parse((HERE / "jarvis_handsfree.py").read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    for forbidden in ("urllib", "requests", "http", "socket", "subprocess",
                      "webbrowser"):
        check(f"jarvis_handsfree.py imports no {forbidden}", forbidden not in imported,
              sorted(imported))
    # No second way to run anything or write the approvals table: a CALL to
    # os.system/os.popen and any SQL string of its own, walked as nodes rather
    # than matched as text; and the approval really goes through the gate's own
    # decide() - an import of jarvis_gate and a call to `.decide`.
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Attribute)
             and isinstance(node.func.value, ast.Name)
             and node.func.value.id == "os" and node.func.attr in ("system", "popen")]
    check("jarvis_handsfree.py has no os.system or popen", not calls, calls)
    sql = [node for node in ast.walk(tree)
           if isinstance(node, ast.Constant) and isinstance(node.value, str)
           and "UPDATE approvals" in node.value]
    gate_import = any(isinstance(node, ast.Import)
                      and any(a.name == "jarvis_gate" for a in node.names)
                      for node in ast.walk(tree))
    decide_calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "decide"]
    check("the approval goes through jarvis_gate.decide, not a SQL write of its own",
          not sql and gate_import and bool(decide_calls),
          (sql, gate_import, len(decide_calls)))


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:
                FAILED.append(name)
                traceback.print_exc()
    try:
        HF._clear()
    except Exception:
        pass
    shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
