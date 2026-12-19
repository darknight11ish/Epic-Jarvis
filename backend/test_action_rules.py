"""test_action_rules.py - "Allow, ask or block": one choice per action, on one
screen (jarvis_asks_first.py, the owner's "Start all 5" of 2026-12-19, item 5).

    python3 backend/test_action_rules.py

Runs anywhere; no gate, no model and no network. What it proves:

1. Every row of GET /api/asks_first carries its choice ("rule"): what it is
   now, which choices are locked and why (a key into the screen's own words),
   and which open ones show one approval card first.
2. Nothing that must always ask can be set to run freely here: money, a way
   off this PC, a device, the hard limits, MUST_ASK, an unclassified action and
   anything off the short safe list are locked, each with its plain reason.
3. "Never" is at once and never a card, from either app, for any row but the
   few that undo, stop, narrow or approve (NEVER_BLOCK) - and the loosening
   card's own action is one of those, so there is always a way back.
4. "Ask first" is at once for ANY row (it only asks more) - except coming back
   from "Never", which is ONE card, the existing loosen_what_asks_first card
   with its own words, and only a person's "approved" writes the line.
5. "Run freely" is the existing loosening, unchanged: one card.
6. Lockdown: nothing is loosened or unblocked while it is on.
7. The unblock card names no file the gate protects (it IS the gate's prompt),
   and the screen's words say Atlas, never Jarvis.
"""
from __future__ import annotations

import ast
import re
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_asks_first.py", "jarvis_card_words.py",
                "jarvis_settings_registry.py", "jarvis_setup.py")
sys.path.append(str(HERE / "rebuilt"))
import jarvis_asks_first as AF  # noqa: E402

FAILED, PASSED = [], []
TMP = Path(tempfile.mkdtemp(prefix="jarvis-action-rules-"))
AF._config_dir = lambda: TMP


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


class Verdict:
    def __init__(self, allowed, tier, outcome):
        self.allowed, self.tier, self.outcome = allowed, tier, outcome
        self.reason, self.action, self.request_id = outcome, "x", None


class Tiers:
    def __init__(self, **t):
        self.t = dict(t)
        self.t.setdefault(AF.LOOSEN_ACTION, "ask")
        self.writes = []

    def __call__(self, action):
        return self.t.get(action, "ask")

    def write(self, action, tier):
        self.writes.append((action, tier))
        self.t[action] = tier


def _choose(action, choice, tiers, *, here=True, gate=None, armed=True, spawn=None,
            classified=None):
    AF._reset_for_tests()
    return AF.request_tier({"action": action, "choice": choice}, here=here, tier_of=tiers,
                           write=tiers.write,
                           gate=gate or (lambda a, d, p: Verdict(True, "ask", "approved")),
                           spawn=spawn or (lambda fn: fn()), armed=lambda: armed,
                           classified=classified or (lambda a: True))


def _row(action, tier):
    return {"action": action, "tier": tier, "fixed": False}


# ======================================================== 1. the rows

def t_every_row_carries_its_choice():
    AF._reset_for_tests()
    v = AF.view(here=True)
    rows = [r for g in v["groups"] for r in g["rows"]]
    check("every row of the page carries a rule", rows and all("rule" in r for r in rows))
    keys = set(AF.WHY)
    bad = []
    for r in rows:
        rule = r["rule"]
        if rule.get("now") is None:
            if rule.get("fixed") not in keys:
                bad.append(r["id"])
            continue
        if rule["now"] not in AF.CHOICES or any(k not in AF.CHOICES or w not in keys
                                                for k, w in rule["off"].items()) \
                or any(c not in ("allow", "ask") for c in rule["card"]):
            bad.append(r["id"])
    check("every reason a row names is in the screen's own words", not bad, bad)
    check("a fixed row is locked as fixed", all(
        r["rule"] == {"now": None, "fixed": "lights" if r.get("lights") else "fixed"}
        for r in rows if r.get("fixed")))
    words = v["rules"]
    check("the page carries the screen's title, labels and reasons",
          words["title"] == AF.RULES_TITLE and words["labels"] == AF.CHOICE_LABEL
          and words["why"] == AF.WHY and words["choices"] == list(AF.CHOICES), words)


def t_never_block_names_are_real_rows_and_never_run_freely():
    ids = {a for _, rows in AF.GROUPS for a in rows}
    check("every action that cannot be blocked is a row on the page",
          AF.NEVER_BLOCK <= ids, sorted(AF.NEVER_BLOCK - ids))
    check("none of them can be set to run freely here either",
          not (AF.NEVER_BLOCK & set(AF.LOOSE)), sorted(AF.NEVER_BLOCK & set(AF.LOOSE)))
    check("the loosening card's own action can never be blocked (the way back)",
          AF.LOOSEN_ACTION in AF.NEVER_BLOCK)


def t_what_each_row_says():
    yes = lambda a: True  # noqa: E731
    r = AF.rule_for(_row("calendar_read", "auto"), classified=yes)
    check("runs freely now: nothing locked, no card", r == {"now": "allow", "off": {}, "card": []}, r)
    r = AF.rule_for(_row("calendar_read", "ask"), classified=yes)
    check("asks now: running freely is one card", r == {"now": "ask", "off": {}, "card": ["allow"]}, r)
    r = AF.rule_for(_row("calendar_read", "never"), classified=yes)
    check("blocked: both ways back are one card each",
          r == {"now": "block", "off": {}, "card": ["allow", "ask"]}, r)
    for action, why in (("spend_money", "money"), ("send_email", "out"),
                        ("home_control", "device"), ("control_phone", "device"),
                        ("cloud_review", "out"), ("wiki_update", "always"),
                        ("delete_file", "hard"), ("download_model", "out"),
                        ("quiz_cloud_grade", "out"), ("switch_model", "hard"),
                        ("news_read", "out"), ("google_tasks_write", "file")):
        r = AF.rule_for(_row(action, "ask"), classified=yes)
        check(f"{action}: running freely is locked ({why})",
              r["off"].get("allow") == why and "allow" not in r["card"], r)
    r = AF.rule_for(_row("calendar_read", "ask"), classified=lambda a: False)
    check("an unclassified action can never run freely",
          r["off"].get("allow") == "not_classified", r)
    r = AF.rule_for(_row("send_email", "auto"), classified=yes)
    check("a MUST_ASK line set looser by hand is said as runs-freely, never offered",
          r["now"] == "allow" and r["off"].get("allow") == "out", r)
    r = AF.rule_for(_row(AF.LOOSEN_ACTION, "ask"), classified=yes)
    check("the loosening card's own action: blocking is locked",
          r["off"].get("block") == "no_block", r)
    r = AF.rule_for(_row("send_email", "ask"), classified=yes)
    check("an always-asks action CAN still be blocked", "block" not in r["off"], r)


# ======================================================== 2. never

def t_block_is_at_once_from_either_app():
    for here in (False, True):
        tiers = Tiers(send_email="ask")
        asked = []
        code, out = _choose("send_email", "block", tiers, here=here,
                            gate=lambda a, d, p: asked.append(a))
        check(f"block from {'the PC' if here else 'the phone'}: 200, 'never' written, no card",
              code == 200 and tiers.writes == [("send_email", "never")] and asked == []
              and out["changed"] is True, (code, out))
    tiers = Tiers(send_email="never")
    code, out = _choose("send_email", "block", tiers)
    check("already blocked: nothing written", code == 200 and tiers.writes == []
          and out["changed"] is False, (code, out))
    for action in AF.NEVER_BLOCK:
        tiers = Tiers(**{action: "ask"})
        code, out = _choose(action, "block", tiers)
        check(f"{action} cannot be blocked: 403 and nothing written",
              code == 403 and tiers.writes == [] and out["error"] == AF.WHY_NO_BLOCK, (code, out))


def t_block_overtakes_a_waiting_card():
    tiers = Tiers(calendar_read="ask")
    held = []
    code, _ = _choose("calendar_read", "allow", tiers, spawn=held.append)
    check("running freely raises a card that waits", code == 202 and len(held) == 1)
    # Not through _choose: it would reset the waiting card.
    code, out = AF.request_tier({"action": "calendar_read", "choice": "block"}, here=True,
                                tier_of=tiers, write=tiers.write, spawn=held.append,
                                armed=lambda: True, classified=lambda a: True,
                                gate=lambda a, d, p: Verdict(True, "ask", "approved"))
    check("blocking while it waits: written at once", code == 200
          and tiers.writes == [("calendar_read", "never")], (code, out))
    held[0]()
    check("... and the late yes on the old card writes nothing",
          tiers.writes == [("calendar_read", "never")], tiers.writes)


# ======================================================== 3. ask first

def t_ask_is_at_once_for_any_row():
    for action in ("calendar_read", "news_read", "send_email"):
        tiers = Tiers(**{action: "auto"})
        asked = []
        code, out = _choose(action, "ask", tiers, here=False,
                            gate=lambda a, d, p: asked.append(a))
        check(f"{action} auto -> ask from the phone: at once, no card",
              code == 200 and tiers.writes == [(action, "ask")] and asked == [], (code, out))
    tiers = Tiers(news_read="ask")
    code, out = _choose("news_read", "ask", tiers)
    check("already asks: nothing written", code == 200 and tiers.writes == [], (code, out))


def t_unblocking_is_one_card():
    for here in (False, True):
        tiers = Tiers(send_email="never")
        asked = []
        code, out = _choose("send_email", "ask", tiers, here=here,
                            gate=lambda a, d, p: asked.append((a, p)) or
                            Verdict(True, "ask", "approved"))
        check(f"never -> ask from {'the PC' if here else 'the phone'}: 202, ONE card, "
              f"'ask' written on a yes",
              code == 202 and [a for a, _ in asked] == [AF.LOOSEN_ACTION]
              and tiers.writes == [("send_email", "ask")], (code, out, tiers.writes))
        check("... the card says it was blocked and what it lets happen",
              asked and "You blocked this" in asked[0][1] and "asking you first" in asked[0][1])
        last = AF.view(here=here)["last"]
        check("... and the page says it is unblocked",
              last and last["outcome"] == "unblocked"
              and last["message"] == AF.UNBLOCK_LAST_WORDS["unblocked"], last)
    for outcome in ("denied", "timed_out"):
        tiers = Tiers(send_email="never")
        code, out = _choose("send_email", "ask", tiers,
                            gate=lambda a, d, p: Verdict(False, "ask", outcome))
        last = AF.view(here=True)["last"]
        check(f"card {outcome}: nothing written, and it stays blocked",
              tiers.writes == [] and last["message"] == AF.UNBLOCK_LAST_WORDS[outcome], last)
    tiers = Tiers(send_email="never")
    code, out = _choose("send_email", "ask", tiers,
                        gate=lambda a, d, p: Verdict(True, "auto", "auto"))
    check("a card the gate let through unasked writes nothing", tiers.writes == [])
    tiers = Tiers(send_email="never")
    code, out = _choose("send_email", "ask", tiers, armed=False)
    check("without the PC's own Windows Hello check: 503, no card", code == 503
          and tiers.writes == [], (code, out))
    tiers = Tiers(calendar_read="never")
    code, out = _choose("calendar_read", "allow", tiers)
    check("never -> run freely on the short safe list: ONE card, the shipped tier written",
          code == 202 and tiers.writes == [("calendar_read", AF.LOOSE["calendar_read"])],
          (code, out))
    tiers = Tiers(send_email="never")
    code, out = _choose("send_email", "allow", tiers)
    check("never -> run freely on something that always asks: 403, nothing written",
          code == 403 and tiers.writes == [] and out.get("why") == "out", (code, out))


def t_what_ships_never_stays_never_here():
    text = (REPO / "backend" / "rebuilt" / "jarvis-framework.toml").read_text(encoding="utf-8")
    m = re.search(r"^\[autonomy\.tiers\]\s*$(.*?)^\[", text, re.M | re.S)
    shipped = set(re.findall(r'^\s*([a-z_]+)\s*=\s*"never"', m.group(1), re.M)) if m else set()
    check("SHIPPED_NEVER is exactly the shipped file's \"never\" lines",
          shipped and shipped == set(AF.SHIPPED_NEVER), (sorted(shipped), sorted(AF.SHIPPED_NEVER)))
    check("the public tunnel is one of them (CLAUDE.md rule 2)",
          "open_public_tunnel" in AF.SHIPPED_NEVER)
    for action in AF.SHIPPED_NEVER:
        for choice in ("ask", "allow"):
            tiers = Tiers(**{action: "never"})
            asked = []
            code, out = _choose(action, choice, tiers, gate=lambda a, d, p: asked.append(a))
            check(f"{action} never -> {choice}: refused here, no card, nothing written",
                  code == 403 and asked == [] and tiers.writes == []
                  and out.get("why") == "shipped_never", (code, out))
        r = AF.rule_for(_row(action, "never"), classified=lambda a: True)
        check(f"... and its row is locked both ways",
              r["off"].get("ask") == "shipped_never" and r["off"].get("allow") == "shipped_never"
              and r["card"] == [], r)


# ======================================================== 4. run freely

def t_allow_is_the_existing_loosening():
    tiers = Tiers(calendar_read="ask")
    asked = []
    code, out = _choose("calendar_read", "allow", tiers,
                        gate=lambda a, d, p: asked.append((a, p)) or
                        Verdict(True, "ask", "approved"))
    check("ask -> run freely: ONE loosening card, the shipped tier written on a yes",
          code == 202 and [a for a, _ in asked] == [AF.LOOSEN_ACTION]
          and asked[0][1] == AF.loosen_card("calendar_read")
          and tiers.writes == [("calendar_read", "auto")], (code, out))
    for action, why in (("spend_money", "money"), ("home_control", "device"),
                        ("send_email", "out"), ("google_tasks_write", "file")):
        tiers = Tiers(**{action: "ask"})
        asked = []
        code, out = _choose(action, "allow", tiers, gate=lambda a, d, p: asked.append(a))
        check(f"{action}: run freely refused (403, {why}), no card, nothing written",
              code == 403 and asked == [] and tiers.writes == [] and out.get("why") == why
              and out["error"] == AF.WHY[why], (code, out))
    tiers = Tiers(calendar_read="ask")
    code, out = _choose("calendar_read", "allow", tiers, classified=lambda a: False)
    check("an unclassified action: refused, nothing written", code == 403
          and tiers.writes == [], (code, out))


def t_bad_bodies():
    for body in ({"action": "calendar_read", "choice": "maybe"},
                 {"action": 3, "choice": "ask"}, {"choice": "ask"}):
        AF._reset_for_tests()
        code, out = AF.request_tier(body, here=True, tier_of=Tiers(), write=Tiers().write)
        check(f"bad body {body}: 400", code == 400, (code, out))
    for action in ("lockdown", "fixed:timers", "todo_add", "nonsense_action"):
        tiers = Tiers()
        code, out = _choose(action, "block", tiers)
        check(f"{action}: not a row this screen changes, 403", code == 403
              and tiers.writes == [], (code, out))


# ======================================================== 5. Lockdown

def t_lockdown_loosens_and_unblocks_nothing():
    AF.set_lockdown(True)
    try:
        check("Lockdown is on for this test", AF.lockdown_on())
        tiers = Tiers(calendar_read="never")
        code, out = _choose("calendar_read", "ask", tiers)
        check("unblocking during Lockdown: 409, nothing written", code == 409
              and tiers.writes == [], (code, out))
        r = AF.rule_for(_row("calendar_read", "never"), classified=lambda a: True)
        check("... and the row says so", r["off"] == {"allow": "lockdown", "ask": "lockdown"}, r)
        tiers = Tiers(calendar_read="ask")
        code, out = _choose("calendar_read", "block", tiers)
        check("blocking during Lockdown still works (it only does less)",
              code == 200 and tiers.writes == [("calendar_read", "never")], (code, out))
    finally:
        AF.set_lockdown(False)


# ======================================================== 6. one shared setting

def t_every_other_door_writes_the_same_line():
    """The owner's pick of 2026-12-19: one shared setting per action. The
    chat's change (jarvis_settings_registry.set_asks_first) and the setup quiz
    and first-use question (jarvis_setup's "asks_first" change, which
    jarvis_first_use applies) all reach this module's handle_tier() - proven by
    calling them with handle_tier replaced by a spy, so no second copy of the
    setting can appear unnoticed."""
    import jarvis_settings_registry as R
    import jarvis_setup as S
    seen = []
    real = AF.handle_tier

    def spy(body, peer=None, local=None):
        seen.append(dict(body))
        return 200, {"ok": True, "changed": True, "message": "Done.", "view": {}}

    AF.handle_tier = spy
    try:
        R.set_asks_first("calendar_read", True)
        check("the chat's change writes through handle_tier",
              seen == [{"action": "calendar_read", "ask": True}], seen)
        seen.clear()
        S._apply_change({"kind": "asks_first", "action": "email_read", "ask": False})
        check("the setup quiz (and so the first-use question) applies through that same call",
              seen == [{"action": "email_read", "ask": False}], seen)
    finally:
        AF.handle_tier = real
    check("every action the quiz can loosen is on the screen's Run-freely list",
          set(S.ASKS_FIRST_ACTIONS) <= set(AF.LOOSE),
          sorted(set(S.ASKS_FIRST_ACTIONS) - set(AF.LOOSE)))


# ======================================================== 7. words

def _published_gate_names() -> list:
    """jarvis_gate.py's own `_PROTECTED` list, read with `ast` from the
    published base - never imported (see test_asks_first.py for why)."""
    tree = ast.parse((REPO / "jarvis-backend" / "jarvis_gate.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "_PROTECTED" for t in node.targets):
            return [str(e.value) for e in node.value.elts]
    return []


def t_the_unblock_card_can_be_raised():
    names = _published_gate_names()
    check("the gate's protected list was read", bool(names))
    for action, to in (("send_email", "ask"), ("calendar_read", "auto"),
                       ("create_joplin_note", "notify")):
        card = AF.unblock_card(action, to)
        hits = sorted(n for n in names if re.search(re.escape(n), card, re.I))
        check(f"the unblock card for {action} names no protected file", not hits, hits)
        check(f"... and shows the exact line it writes", f'{action} = "{to}"' in card, card)


def t_the_screen_says_atlas():
    text = " ".join([AF.RULES_TITLE, AF.RULES_DETAIL, *AF.CHOICE_LABEL.values(),
                     *AF.WHY.values(), *AF.CARD_WORDS.values(), *AF.UNBLOCK_LAST_WORDS.values(),
                     AF.unblock_card("send_email", "ask"), AF.BLOCKED_DONE])
    new = text.replace(AF.LOCKDOWN_NO_LOOSEN, "")   # Lockdown's own sentence is older
    check("the screen's own words never say Jarvis", "Jarvis" not in new)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"\n--- {name} ---")
            try:
                fn()
            except Exception:
                FAILED.append(name)
                traceback.print_exc()
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
