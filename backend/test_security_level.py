"""test_security_level.py - Minimal, Moderate or Maximum
(jarvis_security_level.py, the owner's ask of 2026-12-26).

    python3 backend/test_security_level.py

Runs anywhere; no model and no network. What it proves:

1. Moderate (no file) changes nothing at all.
2. No level ever makes a settings line looser, for any action.
3. Raising is at once; lowering is one card of the loosening action, refused
   under Lockdown, and only a person's "approved" writes it.
4. A damaged file counts as Maximum.
5. A choice on one item wins over the level until the level changes.
6. Maximum: two yeses, small cards ask Windows Hello on this PC, plug-ins
   ask at every start, trusted mode stays off.
7. Chat may raise the level and never lowers it.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_security_level.py", "jarvis_asks_first.py",
                "jarvis_owner_check.py", "jarvis_approval_policy.py",
                "jarvis_quick.py", "jarvis_mcp.py", "jarvis_trusted.py")
sys.path.append(str(HERE / "rebuilt"))
import jarvis_security_level as SL  # noqa: E402
import jarvis_asks_first as AF  # noqa: E402
import jarvis_approval_policy as AP  # noqa: E402
import jarvis_owner_check as OC  # noqa: E402
import jarvis_mcp as MCP  # noqa: E402
import jarvis_trusted as JT  # noqa: E402
import jarvis_quick as Q  # noqa: E402

FAILED, PASSED = [], []
TMP = Path(tempfile.mkdtemp(prefix="jarvis-level-"))
SL._config_dir = lambda: TMP
AF._config_dir = lambda: TMP


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" +
          (f"\n        {detail}" if detail and not cond else ""))


def fresh(level=None):
    SL._reset_for_tests()
    AF._reset_for_tests()
    for f in ("security_level.json", "asks_first.json", "lockdown.json", "app_notes.json"):
        (TMP / f).unlink(missing_ok=True)
    if level:
        SL.set_level(level)


class Verdict:
    def __init__(self, outcome, tier="ask"):
        self.outcome, self.tier = outcome, tier
        self.allowed = outcome == "approved"
        self.reason, self.action, self.request_id = outcome, "x", None


def ask(level, *, outcome="approved", here=True, locked=False, armed=True, tier="ask"):
    """Change the level with the card run at once. (code, body, cards)."""
    cards = []

    def gate(action, detail, prompt):
        cards.append((action, detail, prompt))
        return Verdict(outcome)

    code, out = SL.request(level, gate=gate, tier_of=lambda a: tier, spawn=lambda f: f(),
                           armed=lambda: armed, lockdown=lambda: locked, here=here)
    return code, out, cards


def t_moderate_changes_nothing():
    fresh()
    check("no file is Moderate", SL.level() == SL.MODERATE)
    same = all(SL.level_tier(a, t) == t for a in SL.COVERED_ACTIONS | SL.TWO_YES_ACTIONS
               for t in ("auto", "notify", "ask", "never"))
    check("Moderate changes no line", same)
    check("Moderate keeps the lights switch as it is",
          SL.lights(False) is False and SL.lights(True) is True)
    check("Moderate asks no extra yes", not any(SL.two_yeses(a) for a in SL.TWO_YES_ACTIONS))


def t_never_looser():
    order = {"auto": 0, "notify": 1, "ask": 2, "never": 3}
    every = SL.COVERED_ACTIONS | SL.TWO_YES_ACTIONS | AF.HARD_LIMITS | AF.MUST_ASK
    for lvl in SL.LEVELS:
        fresh(lvl)
        looser = [(a, t) for a in every for t in order
                  if order[SL.level_tier(a, t)] < order[t]]
        check(f"{lvl} makes no line looser", not looser, str(looser[:3]))
    check("the covered list is What asks first's own loosenable list",
          SL.COVERED_ACTIONS == set(AF.LOOSE) | {AF.BROWSER_ACTION},
          str(SL.COVERED_ACTIONS ^ (set(AF.LOOSE) | {AF.BROWSER_ACTION})))


def t_maximum_and_minimal():
    fresh(SL.MAXIMUM)
    check("Maximum makes reads ask", SL.level_tier("calendar_read", "auto") == "ask")
    check("Maximum leaves never alone", SL.level_tier("calendar_read", "never") == "never")
    check("Maximum: lights get a card even with the switch on", SL.lights(True) is False)
    fresh(SL.MINIMAL)
    check("Minimal: lights switch without a card", SL.lights(False) is True)
    check("Minimal changes no settings line",
          all(SL.level_tier(a, "ask") == "ask" for a in SL.COVERED_ACTIONS))


def t_raise_and_lower():
    fresh()
    code, out, cards = ask("maximum")
    check("raising is at once, with no card", code == 200 and not cards
          and SL.level() == "maximum", str((code, out)))
    code, out, cards = ask("moderate", outcome="denied")
    check("lowering raises one card", len(cards) == 1 and cards[0][0] == AF.LOOSEN_ACTION)
    check("no on the card: nothing changes", SL.level() == "maximum")
    code, out, cards = ask("moderate")
    check("yes on the card lowers it", code == 202 and SL.level() == "moderate", str(out))
    code, out, cards = ask("minimal", here=False)
    check("the phone may ask to lower; the card decides",
          code == 202 and SL.level() == "minimal" and "phone" in out["message"])
    card = cards[0][2]
    check("the card names no protected file",
          "jarvis" not in card.lower() and ".toml" not in card, card)
    fresh("maximum")
    code, out, cards = ask("moderate", locked=True)
    check("Lockdown refuses lowering", code == 409 and not cards and SL.level() == "maximum")
    code, out, cards = ask("moderate", armed=False)
    check("no Windows Hello check: refused", code == 503 and SL.level() == "maximum")
    code, out, cards = ask("moderate", tier="auto")
    check("a loosening card that would not ask: refused",
          code == 503 and not cards and SL.level() == "maximum")
    code, out, cards = ask("silly")
    check("an unknown level is refused", code == 400)

    fresh("moderate")
    held = []
    SL.request("minimal", gate=lambda *a: Verdict("approved"), tier_of=lambda a: "ask",
               spawn=held.append, armed=lambda: True, lockdown=lambda: False, here=True)
    ask("maximum")
    held[0]()
    check("raising withdraws a waiting card to lower", SL.level() == "maximum")


def t_damaged():
    fresh()
    SL.path().write_text("not json", encoding="utf-8")
    SL._reset_for_tests()
    check("a damaged file is Maximum, and says so",
          SL.level() == "maximum" and SL.setting()["why"] != "")
    code, out, cards = ask("moderate")
    check("and it can still be lowered with a card", len(cards) == 1
          and SL.level() == "moderate")


def t_one_item():
    fresh(SL.MAXIMUM)
    SL.note_choice("calendar_read", "allow")
    check("a choice on one item wins", SL.level_tier("calendar_read", "auto") == "auto")
    check("and only that item", SL.level_tier("email_read", "auto") == "ask")
    ask("moderate")
    ask("maximum")
    check("changing the level ends it", SL.level_tier("calendar_read", "auto") == "ask")
    SL.note_choice(SL.LIGHTS, "allow")
    check("lights can be allowed on Maximum", SL.lights(True) is True)
    fresh(SL.MINIMAL)
    AF.set_lights(False)
    check("turning lights off on Minimal holds", AF.lights_on() is False)
    AF.set_lights(True)
    check("and on again", AF.lights_on() is True)
    fresh()
    AF.set_lights(False)
    SL.set_level("minimal")
    check("Minimal turns the lights switch on", AF.lights_on() is True)


def t_route():
    fresh()
    code, out = AF.request_tier({"action": "security_level", "level": "maximum"},
                                here=True)
    check("the apps' route raises it", code == 200 and SL.level() == "maximum", str(out))
    block = out.get("view", {}).get("level") or {}
    check("the page carries the level and three choices",
          block.get("level") == "maximum" and len(block.get("choices", [])) == 3)
    check("lower choices are marked", [c["lower"] for c in block.get("choices", [])]
          == [True, True, False])


def t_maximum_elsewhere():
    fresh()
    check("Moderate: one yes to send", AP.approval_needs("send_email")["confirmations"] == 1)
    check("Moderate: plug-ins do not ask at every start by level",
          MCP.card_every_start() is False or MCP.CARD_EVERY_START)
    fresh(SL.MAXIMUM)
    check("Maximum: two yeses to send, pay, delete and add",
          all(AP.approval_needs(a)["confirmations"] == 2 for a in SL.TWO_YES_ACTIONS))
    check("Maximum: an ordinary read takes one",
          AP.approval_needs("calendar_read")["confirmations"] == 1)
    check("Maximum: small cards on this PC ask Windows Hello",
          OC._level_checks_small() is True)
    small = {"id": "s1", "action": "search_the_web",
             "risk": {"reversible": "yes", "reach": "outbound", "classified": True},
             "at": 1.0}

    def from_phone():
        real = OC._still_waiting
        OC._still_waiting = lambda *a: True
        try:
            return OC.approve_check({"id": "s1"}, peer="100.64.0.9", local="100.64.0.1",
                                    pending=lambda: [small], device="phone-1")
        finally:
            OC._still_waiting = real

    got = from_phone()
    check("Maximum: a phone's own key must sign a small card",
          got is not None and got[0] == 403, got)
    check("Maximum: plug-ins ask at every start", MCP.card_every_start() is True)
    said = JT.request_open("someone/something", here=True,
                           gate_check=lambda *a, **k: Verdict("approved"),
                           start=lambda f: None)
    check("Maximum: trusted mode stays off", "Maximum" in said, said)
    code, out = AF.set_github_mode(True, gate_check=lambda *a: Verdict("approved"),
                                   tier_of=lambda a: "ask")
    check("Maximum: full GitHub mode stays off", code == 409 and "Maximum" in out["error"],
          str((code, out)))
    fresh(SL.MAXIMUM)
    check("loosening one item on Maximum says it is an exception",
          "exception" in AF.loosen_card("calendar_read"))
    check("every two-yes action has card words to read",
          all(AP.has_written_title(a) for a in SL.TWO_YES_ACTIONS))


def t_the_gate_sees_it():
    class Gate:
        @staticmethod
        def _tiers(framework=None):
            return {"email_read": "auto", "create_joplin_note": "notify",
                    "send_email": "ask", "open_public_tunnel": "never", "set_timer": "auto"}

    fresh()
    check("the gate is covered", SL.cover_gate(Gate) and SL.cover_gate(Gate))
    check("Moderate: the gate's table is unchanged", Gate._tiers()["email_read"] == "auto")
    SL.set_level("maximum")
    got = Gate._tiers()
    check("Maximum: the gate asks before reading email", got["email_read"] == "ask")
    check("Maximum: never stays never, and a timer stays free",
          got["open_public_tunnel"] == "never" and got["set_timer"] == "auto")
    fresh()
    AF.set_lockdown(True)
    check("Lockdown reaches the gate too", Gate._tiers()["email_read"] == "ask")
    fresh()


def t_chat():
    fresh()
    got = Q._security_level("set security level to maximum")
    check("chat hears it", got and got.name == "security_level_set")
    Q._run_security_level(got)
    check("chat raises it", SL.level() == "maximum")
    real = AF.request_tier
    cards = []

    def request_tier(body, *, peer=None, local=None, **_):
        def gate(action, detail, prompt):
            cards.append((action, detail, prompt))
            return Verdict("denied")
        return SL.request(body["level"], gate=gate, tier_of=lambda a: "ask",
                          spawn=lambda f: f(), armed=lambda: True, lockdown=lambda: False,
                          here=False)

    AF.request_tier = request_tier
    try:
        said = Q._run_security_level(Q._security_level("set security level to minimal"))
    finally:
        AF.request_tier = real
    check("chat asks to lower it with one card", len(cards) == 1
          and cards[0][0] == AF.LOOSEN_ACTION and "Minimal" in cards[0][2], cards)
    check("saying no keeps the level", SL.level() == "maximum")
    check("chat says the card is waiting", SL.WAITING_PHONE in str(said), str(said))
    import jarvis_events
    check("the handshake carries the level",
          jarvis_events._security_level() == {"level": "maximum"})
    check("a change rings the phone's doorbell",
          any(e.kind == "security_level" and e.data == {"level": "maximum"}
              for e in jarvis_events.BUS._events))
    check("asking says the level",
          "Maximum" in str(Q._run_security_level(Q._security_level(
              "what is my security level"))))


def main():
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"\n--- {name} ---")
            fn()
    fresh()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    for f in FAILED:
        print(f"failed: {f}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
