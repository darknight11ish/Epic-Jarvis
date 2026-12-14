"""test_phone_yes_starts_chat_update.py - a phone yes on the desktop chat's
update card starts the update (field report of 2026-12-13).

    python3 -B backend/test_phone_yes_starts_chat_update.py

WHAT HAPPENED. The owner typed "update Atlas" in the desktop app's chat,
approved the card on his phone with his fingerprint, and nothing ran. The PC's
logs had the approval recorded and accepted, then no `update.requested` line
and no update step in the desktop app's log.

WHY. The chat's card (`jarvis_quick._run_update_start`) was only ever carried
out by the desktop shell: `commands.rs` `answer_approval` runs `update.rs` when
its OWN Approve button answers. A phone answer reaches only the backend, and the
card's thread ignored the verdict. The card's own words offer the phone ("or on
your phone with its fingerprint or PIN"), so that yes must start the update.

WHAT THIS PINS.
  1. A phone yes (and a HUD-page yes) starts the backend's updater helper ONCE,
     with the card's id and the move it named, and writes the audit line.
  2. The PC app's own Approve (`by: "desktop_spotlight"`) starts nothing here,
     because the app runs its own updater - no second update.
  3. A denial, a timeout, a refusal, a tier other than "ask", or an answerer
     that cannot be read starts nothing.
  4. A busy PC (another update running) or a missing backend folder starts
     nothing and says why.
  5. Who answered is read from the real gate's approvals store.
  6. End to end through `jarvis_quick`: the chat's card thread hands the
     verdict over, and a gate that fails hands nothing over.

Runs anywhere Python 3 does. No network, no real updater: every helper start is
a recorder this file supplies.
"""
from __future__ import annotations

import importlib
import os
import sys
import tempfile
import time
import traceback
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

_TMP = Path(tempfile.mkdtemp(prefix="atlas-phone-yes-update-"))
os.environ["OPENJARVIS_HOME"] = str(_TMP)
os.environ["JARVIS_HOME"] = str(_TMP)
os.environ["JARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["JARVIS_LOG_DIR"] = str(_TMP / "logs")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import REPO, require_shipped  # noqa: E402

require_shipped("jarvis_update.py")
require_shipped("jarvis_quick.py")
import jarvis_update as U  # noqa: E402
import jarvis_quick as Q  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def verdict(allowed=True, tier="ask", outcome="approved", rid="card-1"):
    return SimpleNamespace(allowed=allowed, tier=tier, outcome=outcome,
                           request_id=rid, reason="test")


class Helper:
    """Records each helper start; returns `why` (None = started)."""

    def __init__(self, why=None):
        self.calls, self.why = [], why

    def __call__(self, doc):
        self.calls.append(doc)
        return self.why


def start(v, by, helper, *, backend="C:/fake/backend",
          script="C:/fake/repo/scripts/update-jarvis.ps1"):
    return U.start_after_chat_card(
        v, from_version="0.2.830", to_version="0.2.871",
        who=lambda rid: by,
        backend=lambda: Path(backend) if backend else None,
        script=lambda: Path(script) if script else None,
        spawn_helper=helper)


# --------------------------------------------------------------------------
#  1. a yes from the phone starts the update
# --------------------------------------------------------------------------

def t_a_phone_yes_starts_the_helper_once():
    helper = Helper()
    got = start(verdict(), "phone", helper)
    check("the phone's yes starts the update", got["outcome"] == "started", got)
    check("... exactly once", len(helper.calls) == 1, helper.calls)
    doc = helper.calls[0] if helper.calls else {}
    check("... carrying the card's own id", doc.get("request_id") == "card-1", doc)
    check("... and the move the card named",
          doc.get("from") == "0.2.830" and doc.get("to") == "0.2.871", doc)
    check("... with the backend folder and the repository's updater",
          doc.get("backend", "").replace("\\", "/").endswith("fake/backend")
          and doc.get("script", "").endswith("update-jarvis.ps1"), doc)
    check("the answer names who said yes", got["by"] == "phone", got)


def t_a_hud_page_yes_starts_it_too():
    helper = Helper()
    got = start(verdict(), "hud", helper)
    check("a HUD-page yes (no updater of its own) starts the update",
          got["outcome"] == "started" and len(helper.calls) == 1, got)


def t_the_yes_is_written_to_the_audit_log():
    seen = []
    import jarvis_framework as FW
    old = FW.audit_log
    FW.audit_log = lambda event, detail: seen.append((event, dict(detail)))
    try:
        start(verdict(), "phone", Helper())
        start(verdict(), "desktop_spotlight", Helper())
    finally:
        FW.audit_log = old
    events = [e for e, _ in seen]
    check("each answer writes one update.requested line",
          events == ["update.requested", "update.requested"], seen)
    first = seen[0][1] if seen else {}
    check("... the phone's says started, from the desktop chat, by the phone",
          first.get("outcome") == "started" and first.get("via") == "desktop_chat"
          and first.get("by") == "phone" and first.get("request_id") == "card-1",
          first)


# --------------------------------------------------------------------------
#  2. the PC app's own Approve runs its own updater - no second update
# --------------------------------------------------------------------------

def t_the_pc_apps_approve_starts_nothing_here():
    helper = Helper()
    got = start(verdict(), "desktop_spotlight", helper)
    check("an Approve on the PC app starts nothing here",
          got["outcome"] == "left_to_pc_app" and helper.calls == [], got)
    check("desktop_spotlight is the PC app's answerer name",
          "desktop_spotlight" in U.SHELL_DECIDERS, U.SHELL_DECIDERS)
    src = (REPO / "jarvis-desktop" / "src-tauri" / "src" / "commands.rs")
    if src.is_file():
        text = src.read_text(encoding="utf-8")
        check("... and it is the name commands.rs sends with its Approve",
              '"by": "desktop_spotlight"' in text)
        check("... and commands.rs still starts update.rs on its own Approve",
              "start_update = approved && waiting_update(" in text)


# --------------------------------------------------------------------------
#  3. anything but a person's yes starts nothing
# --------------------------------------------------------------------------

def t_no_yes_starts_nothing():
    cases = (
        ("denied", verdict(allowed=False, outcome="denied")),
        ("timed out", verdict(allowed=False, outcome="timed_out")),
        ("refused (unstamped approval)", verdict(allowed=False, outcome="refused")),
        ("allowed at tier auto, not a person", verdict(tier="auto", outcome=None)),
        ("allowed but the outcome is not approved", verdict(outcome="refused")),
        ("no verdict at all", None),
    )
    for label, v in cases:
        helper = Helper()
        got = start(v, "phone", helper)
        check(f"{label}: nothing starts",
              got["outcome"] == "not_approved" and helper.calls == [], got)


def t_an_unreadable_answerer_starts_nothing():
    helper = Helper()
    got = start(verdict(), "", helper)
    check("who answered cannot be read: nothing starts",
          got["outcome"] == "unknown_answer" and helper.calls == [], got)


# --------------------------------------------------------------------------
#  4. a busy PC or a missing folder starts nothing, and says why
# --------------------------------------------------------------------------

def t_a_busy_pc_or_a_missing_folder_says_why():
    helper = Helper(why="an update was already running: patching")
    got = start(verdict(), "phone", helper)
    check("another update running: the answer is failed, with the reason",
          got["outcome"] == "failed" and "already running" in got["reason"], got)

    helper = Helper()
    got = start(verdict(), "phone", helper, backend=None)
    check("no backend folder: nothing starts, and the reason says so",
          got["outcome"] == "failed" and helper.calls == []
          and "could not be found" in got["reason"], got)
    state = U.read_state()
    check("... and the update's state says it failed, for the progress card",
          state.get("phase") == U.FAILED, state)

    def boom(doc):
        raise OSError("no")
    got = start(verdict(), "phone", boom)
    check("a helper that cannot start: failed, naming the error",
          got["outcome"] == "failed" and "OSError" in got["reason"], got)


# --------------------------------------------------------------------------
#  5. who answered, read from the real gate's store
# --------------------------------------------------------------------------

def t_who_answered_is_read_from_the_approvals_store():
    base = REPO / "jarvis-backend"
    if not (base / "jarvis_gate.py").is_file():
        print("skip  jarvis_gate.py is not in jarvis-backend/")
        return
    tmp = tempfile.mkdtemp(prefix="atlas-phone-yes-gate-")
    os.environ["JARVIS_APPROVALS_DB"] = os.path.join(tmp, "approvals.db")
    sys.path.insert(0, str(base))
    for name in [m for m in list(sys.modules) if m.startswith("jarvis_gate")]:
        del sys.modules[name]
    gate = importlib.import_module("jarvis_gate")
    gate._init()
    with closing(gate._connect()) as c:
        for rid in ("card-phone", "card-pc"):
            c.execute(
                "INSERT INTO approvals (id, action, tier, detail, prompt, state,"
                " created, waited_until) VALUES (?,?,?,?,?,'pending',?,?)",
                (rid, "desktop_update", "ask", "{}", "update", time.time(),
                 time.time() + 600))
        c.commit()
    gate.decide("card-phone", True, by="phone")
    gate.decide("card-pc", True, by="desktop_spotlight")
    check("a phone answer reads back as the phone",
          U.decided_by("card-phone", history=gate.history) == "phone",
          gate.history(5))
    check("the PC app's answer reads back as the PC app",
          U.decided_by("card-pc", history=gate.history) == "desktop_spotlight")
    check("an unknown id reads back as nobody",
          U.decided_by("card-none", history=gate.history) == "")
    check("no id reads back as nobody", U.decided_by(None, history=gate.history) == "")

    def broken(limit):
        raise RuntimeError("locked")
    check("a store that cannot be read reads back as nobody",
          U.decided_by("card-phone", history=broken) == "")


# --------------------------------------------------------------------------
#  6. end to end through the desktop chat's card
# --------------------------------------------------------------------------

DESKTOP = {"version": "0.2.830", "can_update": True}
NEWER = {"version": "0.2.871", "notes": "Fixes."}


def _raise_chat_card():
    held = {}
    Q._run_update_start(DESKTOP, fetch=lambda: (dict(NEWER), None),
                        tier_of=lambda a: "ask",
                        spawn=lambda fn: held.setdefault("fn", fn))
    return held.get("fn")


def t_the_chat_card_hands_a_phone_yes_to_the_updater():
    handed = []
    old_gate, old_after = Q._update_gate, Q._update_after_yes
    Q._update_gate = lambda action, detail, prompt: verdict(rid="chat-card")
    Q._update_after_yes = lambda v, d: handed.append((v, d))
    try:
        fn = _raise_chat_card()
        check("the chat raises its card thread", fn is not None)
        if fn:
            fn()
    finally:
        Q._update_gate, Q._update_after_yes = old_gate, old_after
    check("the card's verdict is handed over once", len(handed) == 1, handed)
    if handed:
        v, d = handed[0]
        check("... the verdict itself", getattr(v, "request_id", "") == "chat-card")
        check("... with the move the card names",
              d.get("from") == "0.2.830" and d.get("to") == "0.2.871", d)

    # And the real hand-over reaches jarvis_update with that move.
    seen = []
    old_start = U.start_after_chat_card
    U.start_after_chat_card = lambda v, **kw: seen.append(kw) or {"outcome": "x"}
    try:
        Q._update_after_yes(verdict(), {"from": "0.2.830", "to": "0.2.871"})
    finally:
        U.start_after_chat_card = old_start
    check("_update_after_yes calls jarvis_update.start_after_chat_card",
          seen == [{"from_version": "0.2.830", "to_version": "0.2.871"}], seen)


def t_a_phone_yes_on_the_chat_card_starts_the_helper_end_to_end():
    helper = Helper()
    olds = (Q._update_gate, U.decided_by, U.backend_folder, U.script_path,
            U._start_helper)
    Q._update_gate = lambda action, detail, prompt: verdict(rid="chat-card")
    U.decided_by = lambda rid, **kw: "phone"
    U.backend_folder = lambda: Path("C:/fake/backend")
    U.script_path = lambda: Path("C:/fake/repo/scripts/update-jarvis.ps1")
    U._start_helper = helper
    try:
        fn = _raise_chat_card()
        if fn:
            fn()
    finally:
        (Q._update_gate, U.decided_by, U.backend_folder, U.script_path,
         U._start_helper) = olds
    check("typed 'update' in the desktop chat + phone yes: the updater starts",
          len(helper.calls) == 1, helper.calls)
    if helper.calls:
        check("... for the card that was approved",
              helper.calls[0].get("request_id") == "chat-card", helper.calls[0])


def t_a_gate_that_fails_hands_nothing_over():
    handed = []

    def boom(action, detail, prompt):
        raise RuntimeError("store locked")
    Q._update_card_thread({"from": "a", "to": "b"}, "p", gate=boom,
                          after=lambda v, d: handed.append(v))
    check("a gate that raises hands nothing over", handed == [], handed)


def t_the_reply_offers_the_phone_too():
    got = Q._run_update_start(DESKTOP, fetch=lambda: (dict(NEWER), None),
                              tier_of=lambda a: "ask", spawn=lambda fn: None)
    check("the chat's reply says it can be approved on the PC or the phone",
          "on this PC or on your phone" in got.reply, got.reply)


def t_the_twins_are_byte_identical():
    for name in ("jarvis_update.py", "jarvis_quick.py"):
        a, b = HERE / name, REPO / "jarvis-backend" / name
        check(f"{name}: jarvis-backend/ is the byte-identical twin",
              b.is_file() and a.read_bytes() == b.read_bytes())


if __name__ == "__main__":
    for fn in (t_a_phone_yes_starts_the_helper_once,
               t_a_hud_page_yes_starts_it_too,
               t_the_yes_is_written_to_the_audit_log,
               t_the_pc_apps_approve_starts_nothing_here,
               t_no_yes_starts_nothing,
               t_an_unreadable_answerer_starts_nothing,
               t_a_busy_pc_or_a_missing_folder_says_why,
               t_who_answered_is_read_from_the_approvals_store,
               t_the_chat_card_hands_a_phone_yes_to_the_updater,
               t_a_phone_yes_on_the_chat_card_starts_the_helper_end_to_end,
               t_a_gate_that_fails_hands_nothing_over,
               t_the_reply_offers_the_phone_too,
               t_the_twins_are_byte_identical):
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
