"""test_asks_first.py - "What asks first", "Lights, plugs and fans without
a card" (jarvis_asks_first.py, asks-first.patch; the owner's decisions of
2026-09-26, after the approvals audit), and offering a reading tool to the
AI model at all (the owner's answer of 2026-09-27, ease-of-use audit).

    python3 backend/test_asks_first.py

Runs anywhere; no Home Assistant, no model and no network. What it proves:

1. The page lists every action an approval card can name
   (jarvis_card_words.TITLES), grouped, with its tier in plain words, and
   says which ones always ask.
2. The short safe list never meets NEEDS_A_PERSON's actions, the hard
   limits, or the actions whose module accepts only "ask" - and the wiki is
   not on it (it is written only on a person's yes).
3. Writing the settings file changes ONE line - or adds one - and keeps
   every other byte (comments, CRLF line endings, a byte-order mark). An
   unusual file is refused, and nothing is written.
4. Stricter is immediate from anywhere; looser is refused from another
   device, off the list, without the backend's Windows Hello check, or when
   the card's own tier is not "ask" - and otherwise waits for ONE card, and
   only a person's "approved" writes the line.
5. jarvis_owner_check: a loosening card is approved on this PC only, and
   always with Windows Hello.
6. The lights setting: off by default, ON through one card, OFF at once.
7. The chat loop: with the setting on, named lights in a clean turn run
   with no card; a lock, a garage "switch", an unnamed device, or a turn
   after outside text still gets its card.
8. The patch: applies after focus.patch, reverses, and touches only
   jarvis_hud.py and jarvis_gate.py; the module is shipped.
9. Offering a tool to the AI model at all (a DIFFERENT setting from
   1-5: [tools].enabled, never [autonomy.tiers]) is the same shape as
   loosening - the PC only, one card (enable_reading_tool) plus Windows
   Hello to turn ON; OFF is instant, from either app - and writes ONE line
   of the settings file the same careful way. Since the owner's decision of
   2026-11-04 EVERY tool the model can be offered is switchable this way -
   the raw Tier C set and the everyday helpers included - and only the three
   whose own switch decides them are named instead of switched.
10. Neither card may NAME a file jarvis_gate.py protects (2026-10-10, after
   two cards that could never be approved by anyone). Both cards ARE the
   `prompt` `jarvis_gate.check()` is handed, and the gate's first rule -
   before the tier table, before any card is raised - refuses a prompt that
   names a file in its own `_PROTECTED` list at tier "never". The loosening
   card and the reading-tool card both said
   "(jarvis-framework.toml)", so `gate.refused_protected` fired 21 times for
   each of them in the owner's audit log and NO card was ever shown. Both
   are held here against the gate's own `_PROTECTED` list, read out of
   `jarvis-backend/jarvis_gate.py` with `ast`.
"""
from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_asks_first.py", "jarvis_home.py", "jarvis_agent.py",
                "jarvis_owner_check.py", "jarvis_card_words.py", "jarvis_local_http.py")
sys.path.append(str(HERE / "rebuilt"))
import _stack  # noqa: E402
import jarvis_asks_first as AF  # noqa: E402
import jarvis_agent as AG  # noqa: E402
import jarvis_card_words as W  # noqa: E402
import jarvis_home as H  # noqa: E402
import jarvis_owner_check as OC  # noqa: E402

FAILED, PASSED = [], []
TMP = Path(tempfile.mkdtemp(prefix="jarvis-asks-first-"))
AF._config_dir = lambda: TMP


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


class Verdict:
    def __init__(self, allowed, tier, outcome):
        self.allowed, self.tier, self.outcome = allowed, tier, outcome
        self.reason, self.action, self.request_id = outcome, "x", None


SAMPLE = (
    "# my settings\r\n"
    "[autonomy]\r\n"
    "unknown_action_tier = \"ask\"\r\n"
    "\r\n"
    "[autonomy.tiers]\r\n"
    "web_research              = \"auto\"\r\n"
    "calendar_read             = \"auto\"   # I like this one\r\n"
    "email_read = 'auto'\r\n"
    "# a comment in the middle\r\n"
    "append_obsidian_daily     = \"auto\"\r\n"
    "\r\n"
    "# ---- 3. the next section ----\r\n"
    "[self_modification]\r\n"
    "enabled = true\r\n"
)


# ======================================================== 1. the page

def t_the_page_lists_every_action():
    ids = [a for _, rows in AF.GROUPS for a in rows]
    # An older name is folded into the row of the name its tool uses.
    # The browser choice and the app-notes choice each have their own block on
    # the page, with three choices (test_browser_trust.py, test_app_notes.py),
    # not a row in a group.
    shown = set(ids) | set(AF.OLDER_NAMES) | {AF.BROWSER_ACTION, AF.APP_NOTES_ACTION}
    check("the browser choice has its block", AF.view(here=False)["browser"]["choices"])
    # "connect_account" has card words because the phone signs its connect card
    # under that name (jarvis_connect_account.SIGN_ACTION). The gate card itself
    # is change_own_config, which has its own row.
    unlisted = [a for a in W.TITLES if a not in shown and a != "connect_account"]
    check("every action a card can name is on the page", not unlisted, unlisted)
    check("an older name's row is on the page, and the older name is not",
          all(new in ids and old not in ids for old, new in AF.OLDER_NAMES.items()))
    check("each is listed once", len(ids) == len(set(ids)))
    v = AF.view(here=False)
    rows = {r["id"]: r for g in v["groups"] for r in g["rows"]}
    check("the page's words", v["title"] == "What asks first" and v["switch_label"] == "Ask me first"
          and v["can_loosen"] is False and v["available"] is True)
    check("a row's title is its card's own words",
          rows["calendar_read"]["title"] == "Read your calendar"
          and rows["send_email"]["title"] == "Send an email", rows["calendar_read"])
    check("sending email always asks, and says it cannot be changed from an app",
          rows["send_email"]["note"] == AF.NOTE_ALWAYS and "switch" not in rows["send_email"])
    # M7: the card a file-reading sandbox run raises has its own row, worded as
    # the ask it is; no app switch, because loosening it is a hand edit.
    sandbox_row = rows["sandbox_file_run"]
    check("the sandbox file-run card has its own row, said as an ask",
          sandbox_row["title"] == "Run a small script that reads the files you listed"
          and sandbox_row["says"] == AF.SAYS["ask"]
          and sandbox_row["note"] == AF.NOTE_FILE
          and "switch" not in sandbox_row, sandbox_row)
    check("home control always asks; the lights row is its own",
          "switch" not in rows["home_control"] and rows["fixed:lights"]["lights"] is True
          and rows["fixed:lights"]["says"] == AF.SAYS["ask"])
    check("plain repeats: 'Does it without asking' (2026-09-26)",
          rows["fixed:repeats"]["says"] == "Does it without asking")
    # The Reject-click row (the owner's decision of 2026-10-10; entry 003 of
    # docs/RULE-FLEXIBILITY.md, whose step 3 asks for it here). It is the third
    # step of a relaxation that HAS no gate action of its own - a "no" is the
    # decision - so this row is the only place on the page the owner can find
    # it, and its words must not claim Atlas does it without asking.
    check("the Reject-click row is on the page, worded as a guess",
          rows["fixed:playbook_rejection"]["title"] == "Learn a rule from a Reject click"
          and rows["fixed:playbook_rejection"]["says"]
          == "Writes a guessed rule for you to Keep or Discard",
          rows.get("fixed:playbook_rejection"))
    check("... and its note says nothing is applied without your Keep",
          "Keep" in rows["fixed:playbook_rejection"]["note"]
          and "never a saved fact" in rows["fixed:playbook_rejection"]["note"],
          rows["fixed:playbook_rejection"]["note"])
    check("the wiki says why it cannot be loosened", rows["wiki_update"]["note"] == AF.NOTE_WIKI)
    check("from the phone, a switch cannot loosen",
          all(r["switch"]["can_loosen"] is False for r in rows.values() if r.get("switch")))
    rows_pc = {r["id"]: r for g in AF.view(here=True)["groups"] for r in g["rows"]}
    check("from the PC it can", all(r["switch"]["can_loosen"] is True for r in rows_pc.values()
                                    if r.get("switch")))
    check("the switches are exactly the short safe list",
          sorted(r["id"] for r in rows_pc.values() if r.get("switch")) == sorted(AF.SWITCHABLE))
    keep = AF._tier
    AF._tier = lambda a: "auto"
    try:
        r = AF._row("send_email", here=True)
        check("an always-ask action set looser in the file says it is refused, not 'does it'",
              r["says"] == AF.SAYS_REFUSED, r)
    finally:
        AF._tier = keep


def t_the_web_search_row_tells_the_truth():
    """Ease-of-use audit 2026-09-27 #1a: a search from the owner's own
    question needs no card, so "Asks you first, every time" was untrue - it
    is true only with "Ask before every web search" on."""
    keep_t, keep_e, keep_f = AF._tier, AF._search_asks_every_time, AF._file_tiers
    try:
        AF._tier = lambda a: "ask"
        AF._search_asks_every_time = lambda: False
        r = AF._row("search_the_web", here=True)
        check("by default: asks only when something private could slip in",
              r["says"] == AF.SAYS_SEARCH and r["note"] == AF.NOTE_SEARCH
              and "switch" not in r, r)
        check("... and the note names every reason jarvis_agent asks",
              all(w in AF.NOTE_SEARCH for w in ("your own question", "outside text",
                                                "pasted or shared", "repeat",
                                                "sensitive saved fact",
                                                "Ask before every web search")))
        AF._search_asks_every_time = lambda: True
        r = AF._row("search_the_web", here=False)
        check("with \"Ask before every web search\" on: asks every time",
              r["says"] == AF.SAYS["ask"] and r["note"] == AF.NOTE_SEARCH_EVERY, r)
        AF._tier = lambda a: "never"
        r = AF._row("search_the_web", here=True)
        check("\"never\": switched off", r["says"] == AF.SAYS["never"], r)
        AF._tier = lambda a: "auto"
        r = AF._row("search_the_web", here=True)
        check("set looser in the file: refused, as before",
              r["says"] == AF.SAYS_REFUSED and r["note"] == AF.NOTE_ALWAYS, r)
        # One "Read your calendar" row, and a differing older line is said.
        AF._tier = lambda a: {"calendar_read": "ask"}.get(a, "auto")
        AF._file_tiers = lambda: {"calendar_read": "ask", "read_calendar": "auto"}
        v = AF.view(here=True)
        titles = [r["title"] for g in v["groups"] for r in g["rows"]]
        check("\"Read your calendar\" is listed once", titles.count("Read your calendar") == 1,
              titles)
        rows = {r["id"]: r for g in v["groups"] for r in g["rows"]}
        check("... and the older line, when it differs, is named on it",
              "read_calendar" not in rows and 'read_calendar = "auto"' in rows["calendar_read"]["note"],
              rows["calendar_read"]["note"])
        AF._file_tiers = lambda: {"calendar_read": "ask", "read_calendar": "ask"}
        check("... and not when it agrees",
              "read_calendar" not in AF._row("calendar_read", here=True)["note"])
    finally:
        AF._tier, AF._search_asks_every_time, AF._file_tiers = keep_t, keep_e, keep_f


def t_the_tool_updates_row_tells_the_truth():
    """"Check for tool updates" is the only MUST_ASK row that really asks
    only ONCE, ever - every other row in that group asks every time - so it
    needs its own words (SAYS_ONCE/NOTE_TOOL_UPDATES), and they must say
    that ONLY while the tier is really "ask" (a bug caught here: the first
    version showed "asks once" even for a tier of "never")."""
    keep = AF._tier
    try:
        AF._tier = lambda a: "ask"
        r = AF._row("check_tool_updates", here=True)
        check("tier ask: 'asks the first time only, then never again'",
              r["says"] == AF.SAYS_ONCE and r["note"] == AF.NOTE_TOOL_UPDATES, r)
        AF._tier = lambda a: "never"
        r = AF._row("check_tool_updates", here=True)
        check("tier never: switched off - NOT 'asks once' (the bug this guards)",
              r["says"] == AF.SAYS["never"], r)
        AF._tier = lambda a: "auto"
        r = AF._row("check_tool_updates", here=True)
        check("set looser in the file: refused, like every other MUST_ASK row",
              r["says"] == AF.SAYS_REFUSED, r)
    finally:
        AF._tier = keep


def t_the_safe_list_never_meets_the_hard_limits():
    s = set(AF.SWITCHABLE)
    # Grew on 2026-10-08: the audit found seven rows running without asking and
    # switchable nowhere; these five are on the list now. The expectation is
    # still an exact set, deliberately - a row joining the list is a decision,
    # not a detail, so it has to be written here on purpose.
    check("the short safe list is the owner's: reads, note writes and the power mode",
          s == {"calendar_read", "email_read", "notes_search", "home_read",
                "append_obsidian_daily", "append_logseq_journal", "create_joplin_note",
                "read_files_readonly", "read_joplin_note", "read_logseq_page",
                "create_logseq_page", "power_manage",
                # 2026-11-10 23:00 PT, the owner's "make GitHub reads card-free":
                # the one action the four GitHub READ tools share. READS ONLY -
                # nothing on GitHub changes - so it is a read row like the rest,
                # and the six GitHub writes keep their own ask actions.
                "github_inspect",
                # 2026-12-12, the owner's trust-level picks for the phone: open
                # an app they named or press a media key, and read the screen
                # of an app they named. Their own phone, their own named apps,
                # never a bank, password, messages, dialer or Settings app.
                "phone_everyday", "phone_screen_read", "computer_read_named"}, s)
    # The two of the seven left OFF the list, and why - so a later change has
    # to argue with the reason, not just add a name.
    # browse_model_catalog: a way out of this PC (LOCKDOWN_ACTIONS,
    # docs/ARCHITECTURE.md section 4). test_lockdown.py pins the only ways out
    # that may be switched at all.
    check("... and not the catalogue browse: it leaves this PC",
          "browse_model_catalog" not in s and "browse_model_catalog" in AF.LOCKDOWN_ACTIONS)
    # rollback_model: the undo for a model switch, which must never wait -
    # jarvis_tripwire.py's "keep the previous model" rolls back with no
    # approval at all ("rollback needs no approval").
    check("... and not the model rollback: the undo must never wait",
          "rollback_model" not in s and "rollback_model" not in AF.MUST_ASK)
    check("... never a hard limit", not s & AF.HARD_LIMITS)
    check("... never an action whose module accepts only 'ask'", not s & AF.MUST_ASK)
    person = set()
    for tool in AG.NEEDS_A_PERSON:
        person.add(tool)
        t = AG.TOOLS.get(tool)
        if t is not None and t.gate_lookup_name:
            person.add(t.gate_lookup_name({}))
    person |= {"home_control", "send_email", "control_computer", "control_phone",
               "control_browser", "run_shell_on_host", "web_research"}
    check("... never the action of a tool that only runs on a person's yes", not s & person)
    check("... and not the wiki (written only on a person's yes, security audit L1)",
          "wiki_update" not in s and "wiki_update" in AF.MUST_ASK)
    check("the loosening card's own action is a hard limit and must ask",
          AF.LOOSEN_ACTION in AF.HARD_LIMITS and AF.LOOSEN_ACTION in AF.MUST_ASK)
    check("loosening writes back the shipped tier, never 'auto' for a Joplin note",
          AF.LOOSE["create_joplin_note"] == "notify"
          and all(t in ("auto", "notify") for t in AF.LOOSE.values()))
    toml = (HERE / "rebuilt" / "jarvis-framework.toml").read_text(encoding="utf-8")
    check("the shipped settings file has loosen_what_asks_first = \"ask\"",
          'loosen_what_asks_first    = "ask"' in toml)


# ======================================================== 3. the file

def t_one_line_changes_and_every_other_byte_stays():
    out = AF.rewrite(SAMPLE, "calendar_read", "ask")
    a, b = SAMPLE.split("\r\n"), out.split("\r\n")
    changed = [(x, y) for x, y in zip(a, b) if x != y]
    check("exactly one line changed, and only its value", len(a) == len(b) and changed == [
        ('calendar_read             = "auto"   # I like this one',
         'calendar_read             = "ask"   # I like this one')], changed)
    check("CRLF line endings kept", out.count("\r\n") == SAMPLE.count("\r\n")
          and "\n" not in out.replace("\r\n", ""))
    out = AF.rewrite(SAMPLE, "email_read", "ask")
    check("a single-quoted value keeps its quotes", "email_read = 'ask'" in out)
    out = AF.rewrite(SAMPLE, "home_read", "ask")
    lines = out.split("\r\n")
    at = lines.index('home_read = "ask"' + AF._INSERTED_NOTE)
    check("a missing line is added after the table's last line, and nothing else moves",
          lines[at - 1].startswith("append_obsidian_daily") and
          [x for x in lines if not x.startswith("home_read")] == SAMPLE.split("\r\n"), lines)
    for label, text in (
            ("the table twice", SAMPLE + "[autonomy.tiers]\r\n"),
            ("the key twice", SAMPLE.replace('web_research              = "auto"',
                                             'calendar_read = "auto"')),
            ("an inline table", "[autonomy]\ntiers = { calendar_read = \"auto\" }\n"),
            ("no table at all", "[autonomy]\nx = 1\n")):
        try:
            AF.rewrite(text, "calendar_read", "ask")
            check(f"{label}: refused", False)
        except AF.TierFileError as exc:
            check(f"{label}: refused, with how to do it by hand",
                  "by hand" in str(exc) or "mistake" in str(exc), str(exc))
    try:
        AF.rewrite("[autonomy.tiers\nbroken", "calendar_read", "ask")
        check("a file with a mistake: refused", False)
    except AF.TierFileError as exc:
        check("a file with a mistake: refused", "mistake" in str(exc), str(exc))


def t_set_tier_writes_atomically_and_keeps_a_bom():
    p = TMP / "jarvis-framework.toml"
    raw = b"\xef\xbb\xbf" + SAMPLE.encode("utf-8")
    p.write_bytes(raw)
    got = AF.set_tier("calendar_read", "ask", path=p)
    new = p.read_bytes()
    check("set_tier answers from and to", got == {"ok": True, "from": "auto", "to": "ask"}, got)
    check("the byte-order mark is kept", new.startswith(b"\xef\xbb\xbf"))
    check("only that line differs, byte for byte",
          new.replace(b'calendar_read             = "ask"', b'calendar_read             = "auto"')
          == raw)
    check("no temporary file is left behind",
          sorted(x.name for x in TMP.iterdir() if x.name.startswith("jarvis-framework.toml"))
          == ["jarvis-framework.toml"])
    p.write_bytes(b"[autonomy.tiers]\nx = \"\xff\"\n")
    before = p.read_bytes()
    try:
        AF.set_tier("calendar_read", "ask", path=p)
        check("not UTF-8: refused", False)
    except AF.TierFileError:
        check("not UTF-8: refused, and the file is untouched", p.read_bytes() == before)
    try:
        AF.set_tier("calendar_read", "ask", path=TMP / "nowhere.toml")
        check("no file: refused", False)
    except AF.TierFileError as exc:
        check("no file: refused in words", "could not find" in str(exc))


# ======================================================== 4. stricter and looser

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


def _req(body, tiers, *, here, gate=None, armed=True, spawn=None):
    AF._reset_for_tests()
    return AF.request_tier(body, here=here, tier_of=tiers, write=tiers.write,
                           gate=gate or (lambda a, d, p: Verdict(True, "ask", "approved")),
                           spawn=spawn or (lambda fn: fn()), armed=lambda: armed)


def t_stricter_is_immediate_from_either_app():
    for here in (False, True):
        tiers = Tiers(calendar_read="auto")
        asked = []
        code, out = _req({"action": "calendar_read", "ask": True}, tiers, here=here,
                         gate=lambda a, d, p: asked.append(a))
        check(f"stricter from {'the PC' if here else 'the phone'}: 200, written 'ask', no card",
              code == 200 and tiers.writes == [("calendar_read", "ask")] and asked == [],
              (code, out))
    tiers = Tiers(calendar_read="ask")
    code, out = _req({"action": "calendar_read", "ask": True}, tiers, here=False)
    check("already asks: nothing written", code == 200 and tiers.writes == []
          and out["changed"] is False)
    code, out = _req({"action": "send_email", "ask": True}, Tiers(), here=True)
    check("stricter on something off the list: refused too (the app only switches its list)",
          code == 403)


def t_looser_from_either_app_only_from_the_list_only_with_a_card():
    tiers = Tiers(calendar_read="ask")
    asked = []
    code, out = _req({"action": "calendar_read", "ask": False}, tiers, here=False,
                     gate=lambda a, d, p: asked.append(a) or Verdict(False, "ask", "denied"))
    # The owner's ruling of 2026-12-13: the phone may ASK. It gets the SAME one
    # card (an always-checked action: its yes is the phone's signed fingerprint
    # or PIN), and nothing is written unless a person approves that card.
    check("from the phone: 202, ONE card, nothing written while it is not approved",
          code == 202 and out.get("waiting") is True and asked == [AF.LOOSEN_ACTION]
          and tiers.writes == [], (code, out, asked))
    check("... and it says the phone's fingerprint or PIN approves it",
          "fingerprint or PIN" in out.get("message", ""), out)
    for action in ("send_email", "home_control", "write_notes_after_outside_text",
                   "wiki_update", "run_shell_on_host", "search_the_web", AF.LOOSEN_ACTION,
                   "spend_money", "delete_file", "learning_sensitive_enable", "nonsense"):
        tiers = Tiers(**{action: "ask"})
        code, out = _req({"action": action, "ask": False}, tiers, here=True)
        check(f"{action}: cannot be loosened from an app (403), nothing written",
              code == 403 and tiers.writes == [] and out["error"] == AF.NOT_ON_LIST, (code, out))
    tiers = Tiers(calendar_read="ask")
    code, out = _req({"action": "calendar_read", "ask": False}, tiers, here=True, armed=False)
    check("without the backend's own Windows Hello check: 503, nothing written",
          code == 503 and tiers.writes == [] and "Windows Hello" in out["error"])
    tiers = Tiers(calendar_read="ask", **{AF.LOOSEN_ACTION: "auto"})
    code, out = _req({"action": "calendar_read", "ask": False}, tiers, here=True)
    check("the card's own tier not 'ask': 503 - a line is not a yes", code == 503
          and tiers.writes == [])
    asked = []
    tiers = Tiers(calendar_read="ask")
    code, out = _req({"action": "calendar_read", "ask": False}, tiers, here=True,
                     gate=lambda a, d, p: (asked.append((a, d, p)),
                                           Verdict(True, "ask", "approved"))[1])
    check("from the PC: ONE card, loosen_what_asks_first", code == 202
          and [a for a, _, _ in asked] == [AF.LOOSEN_ACTION], (code, asked))
    card = asked[0][2] if asked else ""
    check("the card says what, the exact line, Windows Hello, and what no means",
          card.startswith("Let Atlas read your calendar without asking you first?")
          and 'calendar_read = "auto"' in card and "Windows Hello" in card
          and "If you say no: nothing changes" in card, card)
    check("approved by a person: the line goes back to the shipped tier",
          tiers.writes == [("calendar_read", "auto")])
    check("... and the page says so", AF._L_STATE["last"].get("outcome") == "loosened")
    for verdict, why in ((Verdict(False, "ask", "denied"), "denied"),
                         (Verdict(False, "ask", "timed_out"), "timed out"),
                         (Verdict(True, "auto", "auto"), "allowed at 'auto' (nobody asked)"),
                         (Verdict(True, "notify", "notify"), "allowed at 'notify'")):
        tiers = Tiers(calendar_read="ask")
        _req({"action": "calendar_read", "ask": False}, tiers, here=True,
             gate=lambda a, d, p, v=verdict: v)
        check(f"{why}: nothing written", tiers.writes == [])
    tiers = Tiers(create_joplin_note="ask")
    _req({"action": "create_joplin_note", "ask": False}, tiers, here=True)
    check("a Joplin note goes back to 'notify' (told afterwards), not 'auto'",
          tiers.writes == [("create_joplin_note", "notify")])
    # A stricter press while the card waits withdraws it.
    held = []
    tiers = Tiers(calendar_read="ask")
    AF._reset_for_tests()
    AF.request_tier({"action": "calendar_read", "ask": False}, here=True, tier_of=tiers,
                    write=tiers.write, gate=lambda a, d, p: Verdict(True, "ask", "approved"),
                    spawn=held.append, armed=lambda: True)
    code, out = AF.request_tier({"action": "calendar_read", "ask": True}, here=False,
                                tier_of=tiers, write=tiers.write, armed=lambda: True)
    held[0]()
    check("stricter while the card waited: approving it later changes nothing",
          tiers.writes == [] and AF._L_STATE["last"].get("outcome") == "withdrawn",
          (tiers.writes, AF._L_STATE["last"]))
    tiers = Tiers(calendar_read="never")
    code, out = _req({"action": "calendar_read", "ask": True}, tiers, here=True)
    check("'never' in the file: left alone either way (409)", code == 409 and tiers.writes == [])
    code, out = AF.request_tier({"action": "calendar_read"}, here=True)
    check("a body without ask: 400", code == 400)


# ======================================================== 5. the approval

def t_a_loosening_card_is_approved_on_the_pc_only_with_windows_hello():
    row = {"id": "r1", "action": AF.LOOSEN_ACTION, "expires_in": 100,
           "risk": {"classified": True, "reach": "local", "reversible": "yes"}}
    asked = []
    OC.set_verifier(lambda m, t: (asked.append(m), OC.CONFIRMED)[1])
    try:
        got = OC.approve_check({"id": "r1"}, peer="100.64.0.9", local="100.64.0.2",
                               pending=lambda: [row], own=["100.64.0.2"])
        check("from another device with no approval key of its own: 403, nothing asked",
              got is not None and got[0] == 403 and got[1]["owner_check"] == "no_approval_key"
              and asked == [], got)
        got = OC.approve_check({"id": "r1"}, peer="127.0.0.1", pending=lambda: [row])
        check("from this PC: Windows Hello, even though the card is not risky",
              got is None and len(asked) == 1)
        OC.set_verifier(lambda m, t: OC.UNAVAILABLE)
        got = OC.approve_check({"id": "r1"}, peer="127.0.0.1", pending=lambda: [row])
        check("no Windows Hello: refused", got is not None and got[0] == 403)
        other = dict(row, action="wiki_update")
        OC.set_verifier(lambda m, t: (asked.append(m), OC.CONFIRMED)[1])
        n = len(asked)
        got = OC.approve_check({"id": "r1"}, peer="100.64.0.9", local="100.64.0.2",
                               pending=lambda: [other], own=["100.64.0.2"])
        check("any other card from the phone is as before (stamped, no prompt here)",
              got is None and len(asked) == n)
    finally:
        OC.set_verifier(None)
    check("the card has a title in plain words",
          W.title_for(AF.LOOSEN_ACTION) == "Atlas wants to loosen what asks first")


# ======================================================== 6. the lights setting

def t_the_lights_setting():
    AF._reset_for_tests()
    (TMP / "asks_first.json").unlink(missing_ok=True)
    check("off by default", AF.lights_setting() == {"on": False, "why": ""} and not AF.lights_on())
    asked = []
    code, out = AF.request_lights(True, gate=lambda a, d, p: (asked.append((a, p)),
                                                             Verdict(True, "ask", "approved"))[1],
                                  tier_of=lambda a: "ask", spawn=lambda fn: fn())
    check("ON: 202, ONE card, change_own_config", code == 202
          and [a for a, _ in asked] == ["change_own_config"], (code, asked))
    check("the card says only lights, plugs and fans, named, and what always asks",
          "Only lights, plugs" in asked[0][1] and "Locks, doors, alarms, covers" in asked[0][1]
          and "outside text" in asked[0][1] and "If you say no" in asked[0][1])
    check("approved: on", AF.lights_on())
    code, out = AF.request_lights(False)
    check("OFF: at once, no card", code == 200 and not AF.lights_on())
    for v in (Verdict(False, "ask", "denied"), Verdict(True, "auto", "auto")):
        AF.request_lights(True, gate=lambda a, d, p, v=v: v, tier_of=lambda a: "ask",
                          spawn=lambda fn: fn())
        check(f"a card that ends {v.outcome!r}: still off", not AF.lights_on())
    code, out = AF.request_lights(True, tier_of=lambda a: "auto", spawn=lambda fn: fn())
    check("change_own_config not 'ask': 503", code == 503 and not AF.lights_on())
    held = []
    AF.request_lights(True, gate=lambda a, d, p: Verdict(True, "ask", "approved"),
                      tier_of=lambda a: "ask", spawn=held.append)
    AF.request_lights(False)
    held[0]()
    check("turned off while the card waited: approving it changes nothing", not AF.lights_on())
    (TMP / "asks_first.json").write_text("{not json", encoding="utf-8")
    check("a damaged file: off, and it says why", AF.lights_setting()["on"] is False
          and "damaged" in AF.lights_setting()["why"])
    (TMP / "asks_first.json").unlink()


def t_what_counts_as_named_and_everyday():
    check("'turn off the kitchen light' names light.kitchen",
          AF.named_in("light.kitchen", "turn off the kitchen light"))
    check("... and light.kitchen_light", AF.named_in("light.kitchen_light", "kitchen light off"))
    check("... but not light.kitchen_ceiling", not AF.named_in("light.kitchen_ceiling",
                                                                "turn off the kitchen light"))
    check("plurals: 'the hall lights' names light.hall",
          AF.named_in("light.hall", "turn off the hall lights"))
    check("'all the lights' names nobody", not AF.named_in("light.hall", "turn off all the lights"))
    check("an id with only device words is never named", not AF.named_in("light.light", "light"))
    from test_home_several import Env
    with Env():
        cases = (("lights off", H.plan_services("light", "turn_off",
                                                 ["light.kitchen", "light.hall"]), ""),
                 ("a fan on", H.plan_service("fan", "turn_on", "fan.bedroom",
                                             {"percentage": 40}), ""),
                 ("a plug toggled", H.plan_service("switch", "toggle", "switch.kettle"), ""),
                 ("a lock", H.plan_service("lock", "unlock", "lock.front_door"), "x"),
                 ("a garage opener that is a switch",
                  H.plan_service("switch", "turn_on", "switch.garage_door"), "x"),
                 ("homeassistant.turn_off on a light (forwards to anything)",
                  H.plan_service("homeassistant", "turn_off", "light.kitchen"), "x"),
                 ("a cover", H.plan_service("cover", "open_cover", "cover.blinds"), "x"),
                 ("a scene", H.plan_service("scene", "turn_on", "scene.movie"), "x"),
                 ("light.turn_on with a strange data key",
                  H.plan_service("light", "turn_on", "light.kitchen", {"flash": "long"}), "x"),
                 ("a light's service on a switch",
                  H.plan_service("light", "turn_on", "switch.kettle"), "x"))
        for label, plan, want in cases:
            got = H.everyday_problem(plan)
            check(f"{label}: {'no card' if not want else 'a card'}", bool(got) == bool(want), got)
        everyday = H.plan_services("light", "turn_off", ["light.kitchen", "light.hall"])
        check("the everyday check weighs only the CALLS: the readback each one carries "
              "is a read, not a change, so the no-card path still qualifies",
              H.everyday_problem(everyday) == ""
              and [q.method for q in H.service_queries(everyday)] == ["POST", "POST"]
              and [q.method for q in everyday.queries] == ["POST", "GET", "POST", "GET"],
              H.everyday_problem(everyday))
        unpaired = H.plan_services("light", "turn_off", ["light.kitchen"])
        unpaired.queries = H.service_queries(unpaired)
        check("... but a call with NO readback paired is not an everyday change either - "
              "it fails closed to a card",
              H.everyday_problem(unpaired) != "", H.everyday_problem(unpaired))


# ======================================================== 7. the chat loop

def _turn(args, gate, *, words="turn off the kitchen and hall lights", prov="typed",
          extra_messages=(), request=None):
    from test_agent import NoRealIO, scripted_stream
    responses = [{"choices": [{"message": {"role": "assistant", "tool_calls": [
        {"id": "1", "function": {"name": "home_control", "arguments": json.dumps(args)}}]}}]},
                 {"choices": [{"message": {"role": "assistant", "content": "done"}}]}]
    opener, bodies = scripted_stream(responses)
    real_tier = AG._tier_of
    AG._tier_of = lambda action: "ask"
    try:
        with NoRealIO():
            AG.run_local_turn(list(extra_messages) + [{"role": "user", "content": words,
                                                       "provenance": prov}],
                              "qwen3:8b", ollama_url="http://127.0.0.1:11434",
                              stream_out=lambda x: None, gate_check=gate, open_stream=opener,
                              enabled_tools={"home_control"}, request=request)
    finally:
        AG._tier_of = real_tier
    # What the MODEL was told about the call - the same shape test_home_several's
    # turn() returns, so a check can read the answer the tool gave back.
    return [m["content"] for m in bodies[-1]["messages"] if m.get("role") == "tool"]


def t_the_loop_switches_named_lights_without_a_card():
    from test_home_several import Env, Recorder, Gate
    lights = {"domain": "light", "service": "turn_off",
              "entity_ids": ["light.kitchen", "light.hall"]}
    AF.set_lights(False)
    gate = Gate(Verdict(True, "ask", "approved"))
    with Env(), Recorder() as rec:
        _turn(lights, gate)
    check("setting off (the default): a card, as before", len(gate.asked) == 1 and
          len(rec.calls) == 2 and len(rec.readbacks) == 2, rec.sent)
    AF.set_lights(True)
    try:
        audit = []
        keep = AF._audit
        AF._audit = lambda e, d: audit.append((e, d))
        gate = Gate(Verdict(False, "ask", "denied"))
        with Env(), Recorder() as rec:
            _turn(lights, gate)
        AF._audit = keep
        check("setting on, named lights, a clean typed turn: NO card, both switched",
              gate.asked == [] and [b["entity_id"] for _, _, b in rec.calls]
              == ["light.kitchen", "light.hall"], (gate.asked, rec.sent))
        check("... and the no-card path carries each device's readback too, so a 200 "
              "from Home Assistant is still never the whole answer",
              [u for _, u, _ in rec.readbacks]
              == ["https://ha.local:8123/api/states/light.kitchen",
                  "https://ha.local:8123/api/states/light.hall"], rec.sent)
        check("... and the audit log names each device ONCE, and the service - not a "
              "readback",
              audit and audit[-1][0] == "asks_first.lights.no_card"
              and audit[-1][1]["entities"] == ["light.kitchen", "light.hall"]
              and audit[-1][1]["service"] == "light/turn_off", audit)
        # The no-card path is verified the same way the carded one is. Home
        # Assistant takes both calls with a 200 and says both entities are
        # unavailable; the model must be told they did not respond, not that
        # the lights went off.
        dead_gate = Gate(Verdict(True, "ask", "approved"))
        with Env(), Recorder(state_of={"light.kitchen": "unavailable",
                                       "light.hall": "unavailable"}) as dead_rec:
            told_dead = _turn(lights, dead_gate)
        check("... and a no-card light Home Assistant says is unavailable is reported "
              "as NOT done, never as switched",
              bool(told_dead) and "did not respond" in told_dead[-1]
              and "light.kitchen is unavailable in Home Assistant" in told_dead[-1],
              told_dead[-1] if told_dead else told_dead)
        check("... with both calls still sent and both readbacks sent after them",
              len(dead_rec.calls) == 2 and len(dead_rec.readbacks) == 2, dead_rec.sent)
        for label, args, kw in (
                ("a lock", {"domain": "lock", "service": "unlock",
                            "entity_id": "lock.front_door"}, {"words": "unlock the front door"}),
                ("a garage switch", {"domain": "switch", "service": "turn_on",
                                     "entity_id": "switch.garage_door"},
                 {"words": "open the garage door"}),
                ("a light the owner did not name", lights, {"words": "turn off the lights"}),
                ("pasted words", lights, {"prov": "pasted"}),
                ("a voice turn this PC could not check", lights, {"prov": "voice_unverified"}),
                ("an app's own text with the message", lights,
                 {"request": {"messages": [
                     {"role": "system", "content": "clipboard: x"},
                     {"role": "user", "content": "turn off the kitchen and hall lights",
                      "provenance": "typed"}]}})):
            gate = Gate(Verdict(False, "ask", "denied"))
            with Env(), Recorder() as rec:
                _turn(args, gate, **kw)
            check(f"{label}: still a card, and denied sends nothing",
                  len(gate.asked) == 1 and rec.sent == [], (gate.asked, rec.sent))
        with Env():
            one = H.plan_services("light", "turn_off", ["light.kitchen"])
        check("the plain check: named, clean turn, setting on - no card",
              AF.lights_without_card(one, "kitchen light off", shaped="") == "")
        check("after outside text: never", AF.lights_without_card(
            one, "kitchen light off", shaped=AG.NOTE_AFTER_READING) != "")
        w = AG._TurnWatch([{"role": "user", "content": "Kitchen light off",
                            "provenance": "voice"}], tainted=False)
        check("said aloud by the owner counts as their own words",
              w.newest_own_words == "kitchen light off" and w.note_needs_a_person() == "")
        w = AG._TurnWatch([{"role": "user", "content": "kitchen light off",
                            "provenance": "shared"}], tainted=False)
        check("shared words are not the owner's", w.newest_own_words == "")
        check("home_control is still in NEEDS_A_PERSON", "home_control" in AG.NEEDS_A_PERSON)
    finally:
        AF.set_lights(False)


# ======================================================== 8. the patch

def t_the_patch():
    order = _stack.order()
    # Last when it was written; documents.patch (2026-09-26) comes after it.
    check("asks-first.patch comes after focus.patch in apply-patches.ps1's list",
          "asks-first.patch" in order
          and order.index("focus.patch") < order.index("asks-first.patch"), order[-3:])
    order = order[:order.index("asks-first.patch") + 1]
    patch = (HERE / "asks-first.patch").read_text(encoding="utf-8")
    check("it patches jarvis_hud.py and jarvis_gate.py and nothing else",
          sorted(l[6:].strip() for l in patch.splitlines() if l.startswith("+++ b/"))
          == ["jarvis_gate.py", "jarvis_hud.py"])
    git = shutil.which("git")
    if not git:
        check("git is here to apply it", False)
        return
    for target in ("jarvis_hud.py", "jarvis_gate.py"):
        text, log = _stack.stand_in(target, order[:-1])
        if text is None:
            check(f"a stand-in of {target} could be built", False, log)
            continue
        d = Path(tempfile.mkdtemp(prefix="jarvis-asks-first-patch-"))
        try:
            (d / target).write_text(text, encoding="utf-8", newline="\n")
            one = "".join(_stack.hunks(patch, target) and
                          [h for h, _ in _stack.hunks(patch, target)])
            (d / "p.patch").write_text(f"--- a/{target}\n+++ b/{target}\n{one}",
                                       encoding="utf-8", newline="\n")
            r = subprocess.run([git, "apply", "p.patch"], cwd=d, capture_output=True, text=True)
            ok = r.returncode == 0
            r2 = subprocess.run([git, "apply", "-R", "p.patch"], cwd=d, capture_output=True,
                                text=True)
            back = (d / target).read_text(encoding="utf-8") == text
            check(f"{target}: applies to what the earlier patches wrote, and reverses",
                  ok and r2.returncode == 0 and back, (r.stderr, r2.stderr))
        finally:
            shutil.rmtree(d, ignore_errors=True)
    import _where
    ps1 = (REPO / "scripts" / "apply-patches.ps1").read_text(encoding="utf-8")
    check("the module is shipped: apply-patches.ps1 and _where.SHIPPED",
          "'jarvis_asks_first.py'" in ps1[ps1.index("$SHIPPED = @("):]
          and "jarvis_asks_first.py" in _where.SHIPPED)
    # The notice (a card's bottom line, and the lock screen's words) must not
    # contradict the card above it: a "tell me when" signs in to the owner's
    # mail server every few minutes, and a briefing reads the calendar.
    line = next((l for l in patch.splitlines()
                 if l.startswith('+    "schedule_repeat": (')), "")
    check("schedule_repeat's notice says each run reads the owner's own servers, "
          "and never 'sends nothing anywhere'",
          "sends nothing anywhere" not in line and "calendar and email" in line
          and "own mail server or Home Assistant" in line
          and "deleting it is immediate" in line, line)
    check("the route answers GET and POST", '"/api/asks_first"' in patch
          and '"/api/asks_first/tier"' in patch and '"/api/asks_first/lights"' in patch)


def t_the_tools_enable_patch():
    """tools-enable.patch: the route for offering a reading tool to the AI
    model, built on top of asks-first.patch (same shape as t_the_patch,
    section 8, for the new patch)."""
    order = _stack.order()
    check("tools-enable.patch comes after asks-first.patch in apply-patches.ps1's list",
          "tools-enable.patch" in order
          and order.index("asks-first.patch") < order.index("tools-enable.patch"), order[-3:])
    order = order[:order.index("tools-enable.patch") + 1]
    patch = (HERE / "tools-enable.patch").read_text(encoding="utf-8")
    check("it patches jarvis_hud.py and jarvis_gate.py and nothing else",
          sorted(l[6:].strip() for l in patch.splitlines() if l.startswith("+++ b/"))
          == ["jarvis_gate.py", "jarvis_hud.py"])
    git = shutil.which("git")
    if not git:
        check("git is here to apply it", False)
        return
    for target in ("jarvis_hud.py", "jarvis_gate.py"):
        text, log = _stack.stand_in(target, order[:-1])
        if text is None:
            check(f"a stand-in of {target} could be built", False, log)
            continue
        d = Path(tempfile.mkdtemp(prefix="jarvis-tools-enable-patch-"))
        try:
            (d / target).write_text(text, encoding="utf-8", newline="\n")
            one = "".join(_stack.hunks(patch, target) and
                          [h for h, _ in _stack.hunks(patch, target)])
            (d / "p.patch").write_text(f"--- a/{target}\n+++ b/{target}\n{one}",
                                       encoding="utf-8", newline="\n")
            r = subprocess.run([git, "apply", "p.patch"], cwd=d, capture_output=True, text=True)
            ok = r.returncode == 0
            r2 = subprocess.run([git, "apply", "-R", "p.patch"], cwd=d, capture_output=True,
                                text=True)
            back = (d / target).read_text(encoding="utf-8") == text
            check(f"{target}: applies to what the earlier patches wrote, and reverses",
                  ok and r2.returncode == 0 and back, (r.stderr, r2.stderr))
        finally:
            shutil.rmtree(d, ignore_errors=True)
    ps1 = (REPO / "scripts" / "apply-patches.ps1").read_text(encoding="utf-8")
    check("tools-enable.patch is in apply-patches.ps1's list",
          "'tools-enable.patch'" in ps1[ps1.index("$PATCHES = @("):])
    check("the risk words entry (RISKY since 2026-11-10) and the must-stay-ask entry "
          "are both there",
          '"enable_reading_tool": ("no", "local"' in patch
          and '"enable_reading_tool",  # jarvis_asks_first.py acts only on tier "ask"' in patch)


def t_the_shipped_settings_and_the_case_table_agree():
    """The page's cases (tools/gen_asks_first_cases.py SHIPPED) are the
    shipped settings file's tiers, line for line. And draft_email - on the
    never-loosened list - ships asking (feasibility audit step 0.3,
    2026-09-26: it shipped "auto")."""
    import ast
    try:
        import tomllib
    except ImportError:
        import tomli as tomllib
    toml = tomllib.loads((REPO / "backend" / "rebuilt" / "jarvis-framework.toml")
                         .read_text(encoding="utf-8"))
    tiers = toml["autonomy"]["tiers"]
    src = (REPO / "tools" / "gen_asks_first_cases.py").read_text(encoding="utf-8")
    shipped = next(ast.literal_eval(n.value) for n in ast.parse(src).body
                   if isinstance(n, ast.Assign)
                   and any(getattr(t, "id", "") == "SHIPPED" for t in n.targets))
    differ = {a: (t, tiers.get(a)) for a, t in shipped.items() if tiers.get(a) != t}
    check("every tier in the case table is the shipped file's", not differ, differ)
    check("draft_email ships as \"ask\" (a card), in the file and the case table",
          tiers.get("draft_email") == "ask" and shipped.get("draft_email") == "ask",
          (tiers.get("draft_email"), shipped.get("draft_email")))
    check("... and stays on the never-loosened list", "draft_email" in AF.HARD_LIMITS
          and "draft_email" not in AF.SWITCHABLE)
    loose = {a for a, t in tiers.items() if t in ("auto", "notify")}
    # web_research ships "ask" since 2026-11-07. It always ASKED in practice -
    # jarvis_agent.NEEDS_A_PERSON refused to run the github_search tool without
    # a person's yes until the card-free GitHub reads decision (2026-11-10
    # 23:00 PT) and the Q3/Q4 ruling gave github_search its own "auto" action
    # names - but the web_research line itself said "auto", so the live "What
    # asks first" page showed the owner "Always asks" beside a tier of "auto"
    # and the developer diagnostic SAYS_REFUSED (measured 2026-11-07). The
    # line now says what the code does - every OTHER research egress still
    # asks - so it is held by the same rule as every other never-loosened
    # action instead of being the one exception.
    check("nothing on the never-loosened list ships looser than \"ask\"",
          not (loose & AF.HARD_LIMITS), sorted(loose & AF.HARD_LIMITS))


# ======================================================== 9. offering a reading tool
#
# A DIFFERENT thing from sections 4 and 5: those change whether an action
# asks first ([autonomy.tiers]); this changes whether the AI model is
# offered the tool AT ALL ([tools].enabled). Same shape - the PC only, one
# card plus Windows Hello to turn it ON; OFF is instant, from either app.

class ToolsFile:
    """A fake [tools].enabled, for request_tool_enable's write=."""

    def __init__(self, *enabled):
        self.on = set(enabled)
        self.writes = []

    def write(self, tool, on):
        self.writes.append((tool, on))
        if AF.real_tool(tool) == AF.GITHUB_TOOLS_GROUP:
            # The master GitHub group switch writes its ten names in ONE call.
            for name in AF.GITHUB_TOOLS:
                if on:
                    self.on.add(name)
                else:
                    self.on.discard(name)
            return
        if on:
            self.on.add(tool)
        else:
            self.on.discard(tool)

    def enabled(self):
        return set(self.on)


def _treq(body, tools, *, here, tiers=None, gate=None, armed=True, spawn=None):
    AF._reset_for_tests()
    keep = AF.tools_enabled_set
    AF.tools_enabled_set = tools.enabled
    try:
        return AF.request_tool_enable(
            body, here=here, tier_of=tiers or Tiers(), write=tools.write,
            gate=gate or (lambda a, d, p: Verdict(True, "ask", "approved")),
            spawn=spawn or (lambda fn: fn()), armed=lambda: armed)
    finally:
        AF.tools_enabled_set = keep


def t_offering_a_tool_is_a_different_thing_from_loosening():
    # 2026-11-04, the owner's decision: "few restrictions on its tools beyond
    # the core values of jarvis that have already been established,
    # particularly reverse engineer anything among other things". The ON half of
    # the 2026-10-31 tiered ruling is gone - EVERY tool the AI model can be
    # offered is switchable from the Tools page now, 67 of them: wave 16's
    # three GitHub tools (2026-11-10: the PR cockpit, the carded merge and the
    # carded fix-and-push) joined the 62, and wave 16E's two local review
    # gates (the review packet and the record check) joined them the same day -
    # the six on-demand GitHub tools, hands-free's send_text_message (48 at
    # 2026-11-04), wave 13's carded github_create_repo and project_read. The
    # only ones that are not are the ones whose own switch (or another tool)
    # decides them.
    check("every tool the model can be offered is switchable in-app, 97 in the union",
          AF.TOOLS_SWITCHABLE == (AF.TIER_A + AF.TIER_B
                                  + tuple(t for t in AF.TIER_C
                                          if t not in AF.NOT_A_SWITCH)
                                  + AF.TIER_UNLISTED + AF.TIER_EXTRA)
          and len(AF.TOOLS_SWITCHABLE) == 97 and "calendar_read" in AF.TIER_A)
    # A combined tool (skills_and_plugins, the tool cleanup of 2026-12-12) has
    # no switch of its own: it is offered exactly when one of the tools it
    # stands in for is switched on (jarvis_agent.offered_tools), so it is in
    # neither list.
    # picture_look (2026-12-15) has no switch either: it is offered exactly when
    # the chat holds a picture the owner attached and the model is offered any
    # tool at all (jarvis_agent._with_picture_look), and it only reads that
    # picture - the same read with_picture_text makes on every picture turn
    # with no switch. A Tools-page row whose state the turn ignored would be a
    # lie, so it is in neither list.
    own = (set(AG.TOOLS) - set(getattr(AG, "COMBINED_TOOLS", {}))
           - set(getattr(AG, "RIDES_WITH_A_PICTURE", ()))
           # point_on_screen rides with the owner's words and its own switch
           - set(getattr(AG, "RIDES_WITH_POINTING", ())))
    check("the tier lists plus the exceptions ARE the model's own tool list",
          set(AF.TOOLS_SWITCHABLE) | set(AF.NOT_A_SWITCH) == own,
          sorted(own ^ (set(AF.TOOLS_SWITCHABLE) | set(AF.NOT_A_SWITCH))))
    check("the exceptions are the sandbox, the product check, the two "
          "web-search grant tools, the GitHub plan card and the cloud "
          "escalation switch",
          set(AF.NOT_A_SWITCH) == {"run_data_script", "product_check", "github_plan"}
          | set(AG.GRANT_ASK_TOOLS) | set(AG.RIDES_WITH_SETTINGS)
          and AF.CLOUD_RIDES_WITH_SETTINGS == AG.RIDES_WITH_SETTINGS,
          AF.NOT_A_SWITCH)
    check("no row is both switchable and an exception",
          not set(AF.TOOLS_SWITCHABLE) & set(AF.NOT_A_SWITCH))
    check("its own action, always 'ask', never loosened by the tier mechanism above",
          AF.ENABLE_TOOL_ACTION in AF.HARD_LIMITS and AF.ENABLE_TOOL_ACTION in AF.MUST_ASK
          and AF.ENABLE_TOOL_ACTION not in AF.SWITCHABLE)
    check("its card is RISKY, not PC-only (owner's ruling 2026-11-10: the phone may "
          "approve tool switches too), so the PC still asks Windows Hello and the phone "
          "needs its own signed approval",
          AF.ENABLE_TOOL_ACTION not in OC.PC_ONLY_ACTIONS
          and '"enable_reading_tool": ("no", "local"' in
          (HERE / "tools-enable.patch").read_text(encoding="utf-8"))
    check("its card has a title in plain words",
          W.title_for(AF.ENABLE_TOOL_ACTION)
          == "Atlas wants to offer a tool to the AI model")


def t_off_is_instant_from_either_app():
    for here in (False, True):
        tools = ToolsFile("calendar_read")
        code, out = _treq({"tool": "calendar_read", "enabled": False}, tools, here=here,
                          gate=lambda a, d, p: (_ for _ in ()).throw(AssertionError("no card")))
        check(f"off from {'the PC' if here else 'the phone'}: 200, written, no card",
              code == 200 and tools.writes == [("calendar_read", False)]
              and "calendar_read" not in tools.on, (code, out))
    tools = ToolsFile()
    code, out = _treq({"tool": "calendar_read", "enabled": False}, tools, here=True)
    check("already off: nothing written", code == 200 and tools.writes == []
          and out["changed"] is False)


def t_on_from_either_app_only_from_the_list_only_with_a_card():
    tools = ToolsFile()
    asked = []
    code, out = _treq({"tool": "calendar_read", "enabled": True}, tools, here=False,
                      gate=lambda a, d, p: asked.append(a) or Verdict(False, "ask", "denied"))
    # 2026-12-13: the phone may ASK; the card is risky, so the phone's yes is
    # its signed fingerprint or PIN. Nothing is written unless it is approved.
    check("from the phone: 202, ONE card, nothing written while it is not approved",
          code == 202 and asked == [AF.ENABLE_TOOL_ACTION] and tools.writes == [],
          (code, out, asked))
    for tool in ("send_email", "home_control", "append_obsidian_daily",
                 "github_search", "send_file_to_phone", "calendar_read"):
        tools = ToolsFile()
        code, out = _treq({"tool": tool, "enabled": True}, tools, here=True)
        check(f"{tool}: offered in-app from the PC with one card",
              code == 202 and tools.writes == [(AF.real_tool(tool), True)],
              (code, out, tools.writes))
    # THE POINT OF 2026-11-04: the seven raw tools that used to be refused with
    # a 403 now go through the SAME one-card path. `run_data_script` is the
    # eighth Tier C tool and is NOT here: its line in [tools].enabled is
    # ignored by the turn (the data sandbox's own switch decides it), so its
    # answer names that switch instead - see the next loop.
    for tool in ("shell_exec", "control_computer", "control_phone",
                 "browser_control", "read_web_page", "connect_account",
                 "rea_investigate"):
        asked = []
        tools = ToolsFile()
        code, out = _treq({"tool": tool, "enabled": True}, tools, here=True,
                          gate=lambda a, d, p: (asked.append((a, d, p)),
                                                Verdict(True, "ask", "approved"))[1])
        check(f"{tool}: formerly Tier C, now switchable with ONE ask-tier card",
              code == 202 and [a for a, _, _ in asked] == [AF.ENABLE_TOOL_ACTION]
              and tools.writes == [(tool, True)], (code, out, tools.writes, asked))
        check(f"{tool}: ... and its card names what is being switched on",
              AF.tool_label(tool) in (asked[0][2] if asked else ""), asked[0][2] if asked else "")
    # Nothing is written before a person answers: the card is held, the file is
    # untouched, and a refused card changes nothing either.
    for tool in ("shell_exec", "browser_control", "rea_investigate", "calculator",
                 "propose_plan", "web_search"):
        held = []
        tools = ToolsFile()
        code, out = _treq({"tool": tool, "enabled": True}, tools, here=True,
                          gate=lambda a, d, p: Verdict(True, "ask", "approved"),
                          spawn=held.append)
        check(f"{tool}: 202 with the card waiting, and NOTHING written yet",
              code == 202 and out.get("waiting") is True and tools.writes == []
              and len(held) == 1, (code, out, tools.writes))
        check(f"{tool}: ... the page reports it as waiting, not as on",
              next(i for i in out["tools"]["items"] if i["id"] == tool)["waiting"] is True
              and next(i for i in out["tools"]["items"] if i["id"] == tool)["on"] is False,
              out["tools"]["items"][:2])
        held[0]()
        check(f"{tool}: approving that card writes exactly one line",
              tools.writes == [(AF.real_tool(tool), True)], tools.writes)
        tools = ToolsFile()
        _treq({"tool": tool, "enabled": True}, tools, here=True,
              gate=lambda a, d, p: Verdict(False, "ask", "denied"))
        check(f"{tool}: a denied card changes nothing", tools.writes == [], tools.writes)
    # The unlisted everyday helpers, all eight, the same way.
    for tool in AF.TIER_UNLISTED:
        tools = ToolsFile()
        code, out = _treq({"tool": tool, "enabled": True}, tools, here=True)
        check(f"{tool}: formerly 'not this slice', now switchable with one card",
              code == 202 and tools.writes == [(AF.real_tool(tool), True)], (code, out))
    # And Atlas's own tools, which had no switch row at all.
    for tool in AF.TIER_EXTRA:
        tools = ToolsFile()
        code, out = _treq({"tool": tool, "enabled": True}, tools, here=True)
        check(f"{tool}: had no switch row before 2026-11-04, now switchable",
              code == 202 and tools.writes == [(AF.real_tool(tool), True)], (code, out))
    # The four whose own switch decides them are refused with a sentence that
    # names that switch - never the false "does not know that name".
    for tool in AF.NOT_A_SWITCH:
        if tool == AF.GITHUB_MODE_ID:
            # Full GitHub mode (2026-11-25) is not one of those any more: it has
            # a REAL switch of its own (the Settings row and the chat tool both
            # go through jarvis_asks_first.set_github_mode), so the route raises
            # its own card instead of answering with a note. It is in this tuple
            # only because it rides with change_setting in the offered list; the
            # check below proves the switch is real.
            continue
        tools = ToolsFile()
        code, out = _treq({"tool": tool, "enabled": True}, tools, here=True)
        check(f"{tool}: refused with its own real switch, not 'does not know that name'",
              code == 403 and tools.writes == []
              and out["error"] == AF.NO_SWITCH_NOTE[tool]
              and out.get("not_a_switch") is True, (code, out))
    tools = ToolsFile()
    code, out = _treq({"tool": AF.GITHUB_MODE_ID, "enabled": True}, tools, here=True)
    check("github_mode is a REAL switch: its own card, and the twenty names written",
          code == 202 and out.get("waiting") is True
          and tools.writes == [(AF.GITHUB_TOOLS_GROUP, True)], (code, out, tools.writes))
    AF.set_github_mode(False, write=lambda t, on: None)
    tools = ToolsFile()
    code, out = _treq({"tool": "nonsense", "enabled": True}, tools, here=True)
    check("an unknown tool: 403, the 'does not know that name' answer",
          code == 403 and out["error"] == AF.TOOLS_NOT_ON_LIST, (code, out))
    tools = ToolsFile()
    code, out = _treq({"tool": "calendar_read", "enabled": True}, tools, here=True, armed=False)
    check("without the backend's own Windows Hello check: 503, nothing written",
          code == 503 and tools.writes == [] and "Windows Hello" in out["error"])
    tools = ToolsFile()
    code, out = _treq({"tool": "calendar_read", "enabled": True}, tools, here=True,
                      tiers=Tiers(**{AF.ENABLE_TOOL_ACTION: "auto"}))
    check("the card's own tier not 'ask': 503 - a line is not a yes", code == 503
          and tools.writes == [])
    asked = []
    tools = ToolsFile()
    code, out = _treq({"tool": "calendar_read", "enabled": True}, tools, here=True,
                      gate=lambda a, d, p: (asked.append((a, d, p)),
                                            Verdict(True, "ask", "approved"))[1])
    check("from the PC: ONE card, enable_reading_tool", code == 202
          and [a for a, _, _ in asked] == [AF.ENABLE_TOOL_ACTION], (code, asked))
    card = asked[0][2] if asked else ""
    check("the card says what, the one-line change, Windows Hello, each-use and what no means",
          card.startswith('Offer this ability to the AI model: "')
          and AF.tool_label('calendar_read') in card
          and "changes one line in your settings file on this PC" in card
          and "Ask me first" in card and "each time the AI uses it" in card
          and "Windows Hello" in card and "If you say no: nothing changes" in card, card)
    sf = AF.tool_enable_card("send_file_to_phone")
    check("the send-file card says it is off by default and chat is the normal door",
          "off by default" in sf and "asking in chat" in sf, sf)
    rea = AF.tool_enable_card("rea_investigate")
    check("REA's card says it turns its own [rea] switch on too, in the same change",
          "[rea] enabled" in rea and "BOTH on in one change" in rea, rea)
    # 2026-11-04: the card must let the person picture what they switch on. A
    # tool whose own label is a name ("Phone control") gets one line saying
    # what using it means; one whose label already says it does not.
    for tool, means in (("control_computer", "click and type in other programs"),
                        ("control_phone", "tap and type on your phone"),
                        ("browser_control", "open a web page and click or type")):
        card = AF.tool_enable_card(tool)
        check(f"{tool}: the card says what using it means", means in card, card)
    check("a tool whose label already says what it does gets no extra line",
          "What that means in use" not in AF.tool_enable_card("shell_exec"))
    check("web search's card names its own Settings switch",
          "Settings, Web search" in AF.tool_enable_card("web_search"))
    check("browser control's card names its browser lane",
          "browser lane" in AF.tool_enable_card("browser_control"))
    check("approved by a person: the tool is added",
          tools.writes == [("calendar_read", True)] and "calendar_read" in tools.on)
    check("... and the page says so", AF._T_STATE["last"].get("outcome") == "enabled")
    for verdict, why in ((Verdict(False, "ask", "denied"), "denied"),
                        (Verdict(False, "ask", "timed_out"), "timed out"),
                        (Verdict(True, "auto", "auto"), "allowed at 'auto' (nobody asked)")):
        tools = ToolsFile()
        _treq({"tool": "calendar_read", "enabled": True}, tools, here=True,
             gate=lambda a, d, p, v=verdict: v)
        check(f"{why}: nothing written", tools.writes == [])
    tools = ToolsFile("calendar_read")
    code, out = _treq({"tool": "calendar_read", "enabled": True}, tools, here=True)
    check("already offered: nothing written", code == 200 and tools.writes == []
          and out["changed"] is False)
    # A stricter/off press while the card waits withdraws it (mirrors the
    # tier mechanism's own R5-style test above).
    held = []
    tools = ToolsFile()
    AF._reset_for_tests()
    keep = AF.tools_enabled_set
    AF.tools_enabled_set = tools.enabled
    try:
        AF.request_tool_enable({"tool": "calendar_read", "enabled": True}, here=True,
                               tier_of=Tiers(), write=tools.write,
                               gate=lambda a, d, p: Verdict(True, "ask", "approved"),
                               spawn=held.append, armed=lambda: True)
        AF.request_tool_enable({"tool": "calendar_read", "enabled": False}, here=False,
                               tier_of=Tiers(), write=tools.write, armed=lambda: True)
        held[0]()
    finally:
        AF.tools_enabled_set = keep
    check("off while the card waited: approving it later changes nothing",
          tools.writes == [] and AF._T_STATE["last"].get("outcome") == "withdrawn",
          (tools.writes, AF._T_STATE["last"]))
    code, out = AF.request_tool_enable({"tool": "calendar_read"}, here=True)
    check("a body without enabled: 400", code == 400)


def t_the_tools_status_and_the_page():
    tools = ToolsFile("calendar_read")
    keep = AF.tools_enabled_set
    AF.tools_enabled_set = tools.enabled
    try:
        st = AF.tools_status(here=True)
        # AF.SWITCHABLE_GROUPS, not AF.TOOL_GROUPS: jarvis_storage_health.py
        # (PR #1117) appends a row of tools that raise cards but are never
        # switchable from an app, so the SWITCH list is the switchable subset.
        # The storage row adds none of them, so the items are the 67 now that
        # the six on-demand GitHub tools have their own rows, hands-free's
        # send_text_message joined them, the four pack tools did too, wave 13's
        # carded github_create_repo made it 61, project_read's own row made it
        # 62, and wave 16's PR cockpit, carded merge and carded fix-and-push
        # (2026-11-10) made it 65, wave 16E's review packet and record check
        # made it 67, and the 22:30/23:00 rulings' seven GitHub tools make the
        # union 74.
        check("the label, the 97 grouped items, the vault row and the four "
              "exceptions",
              st["label"] == AF.TOOLS_LABEL and st["can_enable"] is True
              and len(st["items"]) == 97
              and [g["title"] for g in st["groups"]]
              == [title for title, _tools in AF.SWITCHABLE_GROUPS]
              and st["items"][0]["group"] == AF.SWITCHABLE_GROUPS[0][0]
              and next(i for i in st["items"] if i["id"] == "calendar_read")["on"] is True
              and next(i for i in st["items"] if i["id"] == "email_check")["on"] is False
              and st["vault"]["id"] == "vault_organizer"
              and st["vault"]["can_enable"] is True
              and set(st["not_switchable"]["ids"]) == set(AF.NOT_A_SWITCH)
              and st["not_switchable"]["labels"]["run_data_script"]
              == AF.tool_label("run_data_script")
              and st["not_switchable"]["why"] == AF.TOOLS_NOT_SWITCHED_WHY, st)
        check("the page offers an ON switch for every formerly locked tool",
              all(next(i for i in st["items"] if i["id"] == tool)["group"]
                  == "Raw and powerful"
                  for tool in ("shell_exec", "control_computer", "control_phone",
                               "browser_control", "read_web_page", "connect_account",
                               "rea_investigate")))
        check("... and for every everyday helper too",
              all(next(i for i in st["items"] if i["id"] == tool)["group"]
                  == "Everyday helpers" for tool in AF.TIER_UNLISTED))
        check("the old 'not offered in-app' block is gone, never a stale promise",
              "not_offered" not in st)
        check("the vault row is a separate switch, not a tool item",
              all(i["id"] != "vault_organizer" for i in st["items"]))
        v = AF.view(here=False)
        check("the page's view carries it, can_enable false off the PC",
              v["tools"]["can_enable"] is False)
    finally:
        AF.tools_enabled_set = keep


def t_off_a_tool_the_page_was_never_told_about():
    """D4, 2026-11-04: the Tools page may turn OFF anything that is ON.

    The old rule (2026-10-31 tiered ruling) refused every request for a tool
    outside the 21 in-app switches. The owner reversed the OFF half on
    2026-11-04, and the ON half on the same day: every tool the PC knows now
    has a switch row, so what is left for this test is the OFF half's real
    remaining case - a name this PC does not know at all (a drop-in program's
    own tool), and the four tools whose own switch decides them.
    """
    # A name this PC does not know at all: the settings file lists it, so it is
    # ON, and OFF must remove exactly that one entry with no card.
    tools = ToolsFile("web_search", "plugin_scan", "calendar_read")
    code, out = _treq({"tool": "plugin_scan", "enabled": False}, tools, here=False,
                      gate=lambda a, d, p: (_ for _ in ()).throw(
                          AssertionError("OFF must not raise a card")))
    check("an enabled name the PC does not know: OFF works and only it goes",
          code == 200 and tools.writes == [("plugin_scan", False)]
          and tools.on == {"web_search", "calendar_read"}, (code, tools.on))
    check("... and the answer says how to put it back, in plain words",
          "off now" in str(out.get("message"))
          and "jarvis-framework.toml" in str(out.get("message"))
          and "add" in str(out.get("message")).lower(), out.get("message"))

    # A tool that IS on, and that this page now has an ON switch for: OFF is
    # the ordinary instant path (the 2026-11-04 ON half must not have broken
    # the D4 OFF half).
    for tool in ("web_search", "read_web_page", "shell_exec", "calculator"):
        tools = ToolsFile(tool)
        code, out = _treq({"tool": tool, "enabled": False}, tools, here=False,
                          gate=lambda a, d, p: (_ for _ in ()).throw(
                              AssertionError("OFF must not raise a card")))
        check(f"{tool}: ON and now a switch row: OFF is instant, no card",
              code == 200 and tools.writes == [(tool, False)]
              and "not offered this tool any more" in str(out.get("message")),
              (code, out, tools.writes))

    # The three whose own switch decides them: OFF removes the line, and the
    # answer says plainly that the REAL switch still offers it - never "not
    # offered any more", which the turn would contradict.
    for tool, said in (
            ("run_data_script", AF.TOOLS_OFF_A_TOOL_WITH_ITS_OWN_SWITCH),
            ("approve_web_search_for_conversation", AF.TOOLS_OFF_A_TOOL_THAT_RIDES_ALONG),
            ("stop_web_search_approval", AF.TOOLS_OFF_A_TOOL_THAT_RIDES_ALONG)):
        tools = ToolsFile(tool)
        code, out = _treq({"tool": tool, "enabled": False}, tools, here=False)
        check(f"{tool}: OFF removes its line and names the real switch",
              code == 200 and tools.writes == [(tool, False)]
              and out.get("message") == said, (code, out))

    # The page lists every name that is ON but has no switch row - with the
    # real state and a plain reason.
    AF._reset_for_tests()
    keep = AF.tools_enabled_set
    AF.tools_enabled_set = lambda: {"plugin_scan", "calendar_read", "run_data_script"}
    import jarvis_sandbox_exec as _SBX
    _sb_keep = _SBX.enabled
    _SBX.enabled = lambda: True            # the sandbox's OWN switch is on here
    try:
        st = AF.tools_status(here=True)
        _SBX.enabled = lambda: False       # 2026-12-08: file names it, switch off
        st_off = AF.tools_status(here=True)
    finally:
        AF.tools_enabled_set = keep
        _SBX.enabled = _sb_keep
    _off = {row["id"]: row for row in st_off.get("extra") or []}
    check("file names the data script but its own switch is off: row says OFF",
          _off["run_data_script"]["on"] is False
          and "Data sandbox" in _off["run_data_script"]["why"], _off)
    extra = {row["id"]: row for row in st.get("extra") or []}
    check("the page lists the unknown and the sandbox name, and only those",
          set(extra) == {"plugin_scan", "run_data_script"}, sorted(extra))
    check("  ... with their real state: On",
          all(row.get("on") is True for row in extra.values()), extra)
    check("  ... their human label, not the raw id",
          all(row.get("title") for row in extra.values())
          and extra["plugin_scan"]["title"] != "plugin_scan", extra)
    check("  ... and a plain reason each",
          all(row.get("why") for row in extra.values())
          and "Data sandbox" in extra["run_data_script"]["why"], extra)
    check("  ... and none of them pretends an in-app ON switch exists",
          all(row.get("switchable") is False for row in extra.values()), extra)
    # The old file that saved "email_read" adds BOTH names to the enabled set
    # (normalise_enabled keeps the old one); that must not draw a second row
    # beside the email_check switch.
    keep = AF.tools_enabled_set
    AF.tools_enabled_set = lambda: {"email_read", "email_check"}
    try:
        st = AF.tools_status(here=True)
    finally:
        AF.tools_enabled_set = keep
    check("an old 'email_read' saved name is not a second row beside email_check",
          not [r for r in st.get("extra") or [] if r["id"] in ("email_read", "email_check")],
          st.get("extra"))

    # After OFF through the route, the row STAYS and says OFF truthfully,
    # rather than vanishing from the page on the next read.
    tools = ToolsFile("plugin_scan", "calendar_read")
    AF._reset_for_tests()
    keep = AF.tools_enabled_set
    AF.tools_enabled_set = tools.enabled
    try:
        code, out = AF.request_tool_enable({"tool": "plugin_scan", "enabled": False},
                                           here=False, tier_of=Tiers(),
                                           write=tools.write, armed=lambda: True)
        st = AF.tools_status(here=True)
    finally:
        AF.tools_enabled_set = keep
    extra = {row["id"]: row for row in st.get("extra") or []}
    row = extra.get("plugin_scan")
    check("after OFF the row is still there and says Off, never silently gone",
          row is not None and row.get("on") is False, extra)
    check("  ... with the line the owner just saw",
          row is not None
          and "off now" in str((row.get("last") or {}).get("message")),
          row)
    check("  ... and still no in-app ON switch",
          row is not None and row.get("switchable") is False, row)
    check("  ... while a tool that is still on remains On",
          next(i for i in st["items"] if i["id"] == "calendar_read")["on"] is True, extra)

    # A no-op OFF for a name this PC does not know, that is NOT on, keeps the
    # old "does not know that name" refusal.
    tools = ToolsFile()
    code, out = _treq({"tool": "plugin_scan", "enabled": False}, tools, here=True)
    check("OFF for an unknown name that is already off: 403, nothing written",
          code == 403 and out["error"] == AF.TOOLS_NOT_ON_LIST and tools.writes == [],
          (code, out))
    # ... and for one of the three it names the real switch instead.
    tools = ToolsFile()
    code, out = _treq({"tool": "run_data_script", "enabled": False}, tools, here=True)
    check("OFF for the sandbox tool that is already off: 403 naming its real switch",
          code == 403 and out["error"] == AF.NO_SWITCH_NOTE["run_data_script"]
          and tools.writes == [], (code, out))


def t_writing_the_tools_table():
    toml_with_tools = SAMPLE.replace(
        "[self_modification]", "[tools]\r\nenabled = [\"web_search\"]\r\n\r\n[self_modification]")
    out = AF.rewrite_tools(toml_with_tools, "calendar_read", True)
    check("adds the tool, keeps web_search, keeps everything else",
          'enabled = ["web_search", "calendar_read"]' in out
          and "# a comment in the middle" in out and "\r\n" in out, out)
    out2 = AF.rewrite_tools(out, "web_search", False)
    check("removes a tool, keeps the array shape",
          'enabled = ["calendar_read"]' in out2, out2)
    check("removing a tool not present is a no-op",
          AF.rewrite_tools(toml_with_tools, "home_read", False) == toml_with_tools)
    created = AF.rewrite_tools(SAMPLE, "calendar_read", True, seed=["web_search"])
    check("no [tools] header: the table is created, seeded with what is in use",
          "[tools]" in created and 'enabled = ["calendar_read", "web_search"]' in created,
          created)
    check("  ...and removing from a table that does not exist changes nothing",
          AF.rewrite_tools(SAMPLE, "calendar_read", False) == SAMPLE)
    two_tables = toml_with_tools + "\n[tools]\nenabled = []\n"
    try:
        AF.rewrite_tools(two_tables, "calendar_read", True)
        check("two [tools] headers: refused", False)
    except AF.TierFileError:
        check("two [tools] headers: refused", True)


def t_both_apps_read_the_current_contract():
    r = subprocess.run([sys.executable, str(REPO / "tools" / "gen_asks_first_cases.py"),
                        "--check"], capture_output=True, text=True, timeout=120,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    check("asks-first-cases.json (desktop and phone) is what the backend says today "
          "(python3 tools/gen_asks_first_cases.py)", r.returncode == 0, r.stdout + r.stderr)


def t_the_shared_note_does_not_name_the_wrong_place():
    """THE NOTE UNDER A ROW MAY NOT SAY "not in the app" ABOUT A ROW AN APP
    CHANGES (2026-10-09).

    `NOTE_FILE` used to read "This can only be changed in your PC's settings
    file (jarvis-framework.toml), not in the app." It sits under every row that
    has no "Ask me first" switch - and the page shows it under rows that ARE
    changed from an app, each with ONE approval card: raising one of the limits
    (`raise_a_limit`), raising the interruption budget
    (`raise_attention_budget`), and lowering the voice check's bar
    (`lower_the_voice_check_bar`, whose loosening is the way DOWN). So the
    sentence named the wrong place for exactly the changes the owner makes from
    a Settings screen.

    This is the check that keeps it honest, and it is deliberately about the
    PROMISE rather than about the sentence: any note under a loosening row on
    the page must not tell the owner that no app can change it. Writing the old
    sentence back fails it.
    """
    page = AF.view(here=True)
    #: The actions on this page that some app screen turns into one approval
    #: card. Read from the page's own rows: each of these is named by a row, and
    #: the card each raises is the app's own control.
    card_actions = {"raise_a_limit", "raise_attention_budget", "lower_the_voice_check_bar"}
    seen = {}
    for group in page["groups"]:
        for row in group.get("rows") or []:
            if not isinstance(row, dict):
                continue
            key = row.get("action") or row.get("id")
            if key in card_actions:
                seen[key] = row
    check("the page names every action an app raises a loosening card for",
          card_actions <= set(seen), sorted(seen))
    for action in sorted(seen):
        note = str(seen[action].get("note") or "")
        check(f"{action}: the page names it", bool(note), seen[action])
        # Both shapes of the false claim, not just the first one written down:
        # an earlier attempt at this fix ended "by hand - never from an app",
        # which is the same promise with "never" moved.
        check(f"{action}: ... and does not tell the owner an app cannot change it",
              "not in the app" not in note.lower()
              and "never from an app" not in note.lower(), note)
    # And the shared note itself, said plainly: every row that carries it has no
    # switch, so the one thing the note may claim is about the switch.
    check("the shared note no longer points only at the settings file",
          "not in the app" not in AF.NOTE_FILE.lower()
          and "never from an app" not in AF.NOTE_FILE.lower(), AF.NOTE_FILE)
    check("... and says what IS true of every row it sits under - there is no switch",
          "no switch" in AF.NOTE_FILE.lower(), AF.NOTE_FILE)


# ============================================ 10. the two cards the gate refused

def _published_gate_names() -> list:
    """jarvis_gate.py's own `_PROTECTED` list, read out of the copy of the
    owner's gate published in `jarvis-backend/`.

    Read with `ast`, never by importing it: the file is the owner's live
    module and importing it here would open its approvals database and read
    his real settings. A check about a list of names needs the list, not the
    module - and an empty answer means the list could not be read, which
    every check that uses it says out loud rather than passing quietly."""
    path = REPO / "jarvis-backend" / "jarvis_gate.py"
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, UnicodeDecodeError):
        return []
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "_PROTECTED" for t in node.targets):
            try:
                return [str(e.value) for e in node.value.elts]
            except AttributeError:
                return []
    return []


def _protected_hits(text: str, names: list) -> list:
    """The names from `names` that `text` contains, the way the gate looks for
    them: `_PROTECTED_RE` is those names `re.escape`d and joined with "|",
    searched case-insensitively over the prompt AND the detail beside it."""
    return sorted(n for n in names if re.search(re.escape(n), str(text), re.I))


def t_the_gate_would_raise_both_cards_again():
    """THE BUG, 2026-10-10: two of the owner's cards could never be approved
    by anyone.

    `jarvis_gate.check()` scans the `prompt` it is handed - and for a card
    raised by a route, the prompt IS that route's card text - against its own
    `_PROTECTED` filename list, and it does that BEFORE the tier branches.
    So a card whose own wording names a protected file is refused at tier
    "never" before any card is raised: no card, no prompt, no Windows Hello,
    for anybody, ever.

    MEASURED IN THE OWNER'S OWN AUDIT LOG (counted from the seven logfiles
    that hold one, 2026-10-03 to 2026-10-10): `gate.refused_protected`
    appears 21 times for `enable_reading_tool` and 21 times for
    `loosen_what_asks_first`, every one of them naming a "<redacted 21
    chars>" file with its own `{"outcome": "refused"}` line beside it.
    Twenty-one characters is "jarvis-framework.toml"; the same log's
    `restore_backup` entries are "<redacted 13 chars>", and thirteen is
    "jarvis_hud.py", which was the same bug in `jarvis_backup.restore_card()`
    (fixed on branch fix/restore-route-tells-the-truth).

    Both cards said "(jarvis-framework.toml)". They now say "your settings
    file on this PC", which means the same thing and is plainer. This check
    holds BOTH the card text and the `detail` handed to the gate beside it
    against the gate's own list - so writing either name back fails here
    instead of silently killing the card again."""
    names = _published_gate_names()
    check("the published jarvis_gate.py is here and its _PROTECTED list could be read",
          bool(names), "jarvis-backend/jarvis_gate.py")
    if not names:
        return
    check("... and it still names the file both cards used to name, so this check "
          "would catch it (a list that lost that entry would pass for the wrong reason)",
          "jarvis-framework.toml" in names, names)

    # Call each builder the way the route calls it, and keep what the gate
    # would be handed: the card as the prompt, and the detail beside it.
    for label, card, setting in (("the loosening card", AF.loosen_card("calendar_read"),
                                  "calendar_read"),
                                 ("the tool card", AF.tool_enable_card("calendar_read"),
                                  "calendar_read")):
        detail = {"text": card, "what": "x", "setting": setting, "to": "auto",
                  "leaves_this_pc": False}
        check(f"{label} names no file jarvis_gate.py protects (naming one refuses the "
              f"card at tier 'never', so nobody is ever asked)",
              _protected_hits(card, names) == [], _protected_hits(card, names))
        check(f"... nor does the detail handed to the gate beside {label}",
              _protected_hits(json.dumps(detail), names) == [],
              _protected_hits(json.dumps(detail), names))

    # The rewording must not have cost the card its meaning: everything the
    # owner is deciding by is still on it.
    card = AF.loosen_card("calendar_read")
    check("the loosening card still shows the exact line the owner is agreeing to",
          'calendar_read = "auto"' in card, card)
    check("... still says it is only your settings file that changes",
          "your settings file on this PC" in card and "Nothing else in it changes" in card, card)
    check("... and still names Windows Hello and what 'no' means",
          "Windows Hello" in card and "If you say no: nothing changes" in card, card)
    card = AF.tool_enable_card("calendar_read")
    check("the tool card still shows the exact one-line change it agrees to",
          "changes one line in your settings file on this PC" in card, card)
    check("... still says it is only your settings file that changes",
          "your settings file on this PC" in card and "nothing else changes" in card, card)
    check("... and still names Windows Hello and what 'no' means",
          "Windows Hello" in card and "If you say no: nothing changes" in card, card)


def _recording_request(body, *, tiers, here, tools=None):
    """Run a route with a gate that records what it was handed, exactly as
    the route would hand it to the real gate."""
    seen = {}
    AF._reset_for_tests()

    def recording_gate(action, detail, prompt):
        seen.update(action=action, detail=detail, prompt=prompt)
        return Verdict(True, "ask", "approved")

    keep = AF.tools_enabled_set
    if tools is not None:
        AF.tools_enabled_set = tools.enabled
    try:
        if tools is None:
            return AF.request_tier(body, here=here, tier_of=tiers, write=tiers.write,
                                   gate=recording_gate, spawn=lambda fn: fn(),
                                   armed=lambda: True), seen
        return AF.request_tool_enable(body, here=here, tier_of=tiers, write=tools.write,
                                      gate=recording_gate, spawn=lambda fn: fn(),
                                      armed=lambda: True), seen
    finally:
        AF.tools_enabled_set = keep


def t_both_routes_raise_a_card_the_gate_can_actually_show():
    """The same bug seen from the ROUTE, not from the builder: what the route
    actually hands `jarvis_gate.check()` is the card text, and the gate reads
    that prompt for its `_PROTECTED` names before it raises anything.

    These two routes are the only way either setting can be changed from an
    app (`jarvis_owner_check.PC_ONLY_ACTIONS` holds both action names), so if
    the card is refused at tier "never" the setting is unreachable for the
    owner from anywhere - which is what the 42 audit lines describe."""
    names = _published_gate_names()
    check("the published jarvis_gate.py's _PROTECTED list could be read", bool(names))
    if not names:
        return

    tiers = Tiers(calendar_read="ask")
    (code, out), seen = _recording_request(
        {"action": "calendar_read", "ask": False}, tiers=tiers, here=True)
    check("the loosening route reached the gate with a card (not refused earlier)",
          code == 202 and seen.get("action") == AF.LOOSEN_ACTION, (code, out, seen.get("action")))
    check("... and the prompt the gate is handed names no protected file",
          _protected_hits(seen.get("prompt", ""), names) == [],
          _protected_hits(seen.get("prompt", ""), names))
    check("... nor does the detail handed beside it",
          _protected_hits(json.dumps(seen.get("detail", {})), names) == [],
          _protected_hits(json.dumps(seen.get("detail", {})), names))

    tools = ToolsFile()
    (code, out), seen = _recording_request(
        {"tool": "calendar_read", "enabled": True}, tiers=Tiers(), here=True, tools=tools)
    check("the reading-tool route reached the gate with a card (not refused earlier)",
          code == 202 and seen.get("action") == AF.ENABLE_TOOL_ACTION,
          (code, out, seen.get("action")))
    check("... and the prompt the gate is handed names no protected file",
          _protected_hits(seen.get("prompt", ""), names) == [],
          _protected_hits(seen.get("prompt", ""), names))
    check("... nor does the detail handed beside it",
          _protected_hits(json.dumps(seen.get("detail", {})), names) == [],
          _protected_hits(json.dumps(seen.get("detail", {})), names))


# ========================= 11. the master GitHub group switch (2026-11-10)
#
# The owner's ruling (Q1 step 2, 2026-11-10 22:30 PT): never leave this page
# telling him "There is no switch for this one" about a GitHub ability. The ten
# GitHub tools keep their own switches; ONE master switch offers/removes all
# ten together, and the GitHub ACTION rows now name it instead of the blanket
# sentence. The group is a SEPARATE object (`tools.github_group`), not an item
# in `tools.items`, so the per-tool list (and every app's pin on it) does not
# move for it.

GITHUB_GATE_ACTIONS = ("github_inspect", "github_comment", "github_open_issue",
                       "github_rerun_workflow", "github_create_repo",
                       "github_merge_pr", "github_fix_and_push")


def t_the_github_master_switch_speaks_for_exactly_the_twenty_tools():
    check("the twenty union tools are the ones this module names, in order",
          AF.GITHUB_TOOLS == ("github_search", "github_list", "github_read_file", "github_ci_status",
                              "github_pr_scan", "github_pr_detail", "github_comment",
                              "github_open_issue", "github_rerun_workflow",
                              "github_create_repo", "github_merge_pr",
                              "github_fix_and_push", "github_open_pr",
                              "github_workflow", "github_issue_labels",
                              "github_edit_pr", "github_pr_review",
                              "github_issue_state", "review_changes",
                              "check_records"), AF.GITHUB_TOOLS)
    check("each is a real model tool and has its own per-tool switch row",
          all(t in AG.TOOLS and t in AF.TOOLS_SWITCHABLE for t in AF.GITHUB_TOOLS),
          [t for t in AF.GITHUB_TOOLS if t not in AG.TOOLS or t not in AF.TOOLS_SWITCHABLE])
    check("none is one of the tools whose own switch decides it",
          not set(AF.GITHUB_TOOLS) & set(AF.NOT_A_SWITCH))
    check("the group id is not a model tool and not a switchable row",
          AF.GITHUB_TOOLS_GROUP not in AG.TOOLS
          and AF.GITHUB_TOOLS_GROUP not in AF.TOOLS_SWITCHABLE)
    st = AF.tools_status(here=True)
    ids = [i["id"] for i in st["items"]]
    check("the per-tool list is unchanged: it is still every switchable tool",
          len(st["items"]) == len(AF.TOOLS_SWITCHABLE)
          and all(t in ids for t in AF.GITHUB_TOOLS))
    check("the group is a SEPARATE object, never a per-tool item",
          AF.GITHUB_TOOLS_GROUP not in ids
          and st["github_group"]["id"] == AF.GITHUB_TOOLS_GROUP)
    g = st["github_group"]
    check("it names the twenty, sits in \"Atlas's own tools\", and the two "
          "enabled-by-default local review gates make a fresh page partial",
          g["tools"] == list(AF.GITHUB_TOOLS)
          and g["group"] == "Atlas's own tools"
          and g["on"] is False and g["partial"] is True
          and g["on_count"] == 2 and g["total"] == 20, g)
    check("it carries the PC's one-sentence honest description",
          g["what"] == AF.GITHUB_TOOLS_GROUP_WHAT
          and "every use is still decided by" in g["what"]
          and "Off: instantly, none of them is offered" in g["what"], g["what"])
    check("it is NOT in not_switchable, new_off or extra",
          AF.GITHUB_TOOLS_GROUP not in st["not_switchable"]["ids"]
          and all(i["id"] not in AF.GITHUB_TOOLS for i in st["new_off"]["items"])
          and all(i["id"] not in AF.GITHUB_TOOLS for i in st["extra"]))
    check("the tools card's own detail says the one master switch turns twenty together",
          "Offer GitHub tools to the AI model" in st["detail"]
          and "twenty" in st["detail"].lower(), st["detail"])
    # A partial list is truthful: same object, on=False, partial=True, counts.
    keep = AF.tools_enabled_set
    AF.tools_enabled_set = lambda: set(AF.GITHUB_TOOLS[:4])
    try:
        st = AF.tools_status(here=True)
    finally:
        AF.tools_enabled_set = keep
    g = st["github_group"]
    check("some on is PARTIAL, never shown as on",
          g["on"] is False and g["partial"] is True and g["on_count"] == 4, g)
    keep = AF.tools_enabled_set
    AF.tools_enabled_set = lambda: set(AF.GITHUB_TOOLS)
    try:
        st = AF.tools_status(here=True)
    finally:
        AF.tools_enabled_set = keep
    g = st["github_group"]
    check("all twenty on is ON, not partial",
          g["on"] is True and g["partial"] is False and g["on_count"] == 20, g)


def t_the_github_action_rows_name_the_tool_switch_not_a_missing_one():
    page = AF.view(here=True)
    rows = {}
    for group in page["groups"]:
        for row in group.get("rows") or ():
            if isinstance(row, dict):
                rows[row.get("action") or row.get("id")] = row
    for action in GITHUB_GATE_ACTIONS:
        row = rows.get(action)
        check(f"{action}: the GitHub action row is on the page", row is not None, sorted(rows))
        note = str((row or {}).get("note") or "")
        if action == "github_inspect":
            # The READ row is switchable since 2026-11-10 23:00 PT (the owner's
            # "make GitHub reads card-free"): it has its own "Ask me first"
            # switch, so its note must say reads only + where the switch is, and
            # never the old "there is no switch for this one" dead end.
            check("github_inspect: the read row really carries its own switch",
                  isinstance((row or {}).get("switch"), dict)
                  and row["switch"]["can_loosen"] is True, row)
            check("github_inspect: the note says reads only, that the token still goes "
                  "out, and that the switch is one card",
                  "Reads only" in note and "nothing on GitHub changes" in note
                  and "GitHub token" in note and "ONE approval card" in note, note)
            check("github_inspect: ... and never says there is no switch for it",
                  "There is no switch for this one" not in note
                  and "no switch for this one" not in note.lower(), note)
            continue
        check(f"{action}: the note names the tool's own switch and the master switch, "
              f"and where they are",
              "Let the AI use this" in note and "Atlas's own tools" in note
              and "master switch" in note and "its own switch" in note, note)
        check(f"{action}: ... and never says there is no switch for it",
              "There is no switch for this one" not in note
              and "no switch for this one" not in note.lower(), note)
        check(f"{action}: it still says what IS true - the tier itself is a hand edit",
              "going looser here is only possible by hand" in note
              and "jarvis-framework.toml" in note, note)
    check("the shared NOTE_FILE is unchanged for the rows it really covers",
          "There is no switch for this one" in AF.NOTE_FILE
          and "github_inspect" not in AF.NOTE_EXTRA)


def _tools_text_with(*enabled) -> str:
    """SAMPLE with a [tools].enabled line holding `enabled`, CRLF and all."""
    line = ", ".join(f'"{x}"' for x in enabled)
    return SAMPLE.replace(
        "[self_modification]",
        f'[tools]\r\nenabled = [{line}]\r\n\r\n[self_modification]')


def t_the_github_master_switch_writes_all_twenty_in_one_step():
    p = TMP / "tools-master.toml"
    p.write_bytes(_tools_text_with("web_search", "calendar_read").encode("utf-8"))
    out = AF.set_tools_enabled_many(AF.GITHUB_TOOLS, True, path=p)
    text = p.read_bytes().decode("utf-8")
    items = list(AF._parse(text)["tools"]["enabled"])
    check("ON writes all twenty in ONE step", out["changed"] is True
          and [x for x in items if x in AF.GITHUB_TOOLS] == list(AF.GITHUB_TOOLS), items)
    check("... each name exactly once", len(items) == len(set(items)), items)
    check("... and the owner's own names keep their place and order",
          items[:2] == ["web_search", "calendar_read"], items)
    check("... while every other byte of the file survives (CRLF, comments, tables)",
          "\r\n" in text and "# a comment in the middle" in text
          and "[self_modification]" in text, text)
    # Partial: only the missing names are added.
    p.write_bytes(_tools_text_with("web_search", "github_list", "github_merge_pr",
                                   "github_fix_and_push").encode("utf-8"))
    AF.set_tools_enabled_many(AF.GITHUB_TOOLS, True, path=p)
    items = list(AF._parse(p.read_text(encoding="utf-8"))["tools"]["enabled"])
    check("a partial file gets only the missing sixteen, and no duplicates",
          len([x for x in items if x in AF.GITHUB_TOOLS]) == 20
          and len(items) == len(set(items)), items)
    # OFF: all ten go, everything else stays, and a second OFF writes nothing.
    out = AF.set_tools_enabled_many(AF.GITHUB_TOOLS, False, path=p)
    items = list(AF._parse(p.read_text(encoding="utf-8"))["tools"]["enabled"])
    check("OFF removes all twenty and keeps the owner's own names",
          out["changed"] is True and items == ["web_search"], items)
    out = AF.set_tools_enabled_many(AF.GITHUB_TOOLS, False, path=p)
    check("... a group that is already off reports changed=False", out["changed"] is False)
    # A file the page cannot change safely is refused BEFORE anything is written.
    broken = TMP / "tools-two-tables.toml"
    before = _tools_text_with("web_search") + "\n[tools]\nenabled = []\n"
    broken.write_bytes(before.encode("utf-8"))
    try:
        AF.set_tools_enabled_many(AF.GITHUB_TOOLS, True, path=broken)
        check("two [tools] tables: refused", False)
    except AF.TierFileError:
        check("two [tools] tables: refused, and the file is untouched",
              broken.read_bytes() == before.encode("utf-8"))


def t_the_github_master_switch_is_one_card_and_instant_off():
    tools = ToolsFile()
    phone_asked = []
    code, out = _treq({"tool": AF.GITHUB_TOOLS_GROUP, "enabled": True}, tools, here=False,
                      gate=lambda a, d, p: phone_asked.append(a)
                      or Verdict(False, "ask", "denied"))
    check("ON from the phone (2026-12-13): 202, ONE card, nothing written unapproved",
          code == 202 and len(phone_asked) == 1 and tools.writes == [],
          (code, out, phone_asked))
    asked, held = [], []
    tools = ToolsFile("plugin_scan", "web_search")
    # The card's own words: the default spawn runs the card synchronously, so
    # the gate records exactly what the owner would be shown and what an
    # approval writes.
    code, out = _treq({"tool": AF.GITHUB_TOOLS_GROUP, "enabled": True}, tools, here=True,
                      gate=lambda a, d, p: (asked.append((a, d, p)),
                                            Verdict(True, "ask", "approved"))[1])
    check("ON from the PC: 202, ONE card, the same enable_reading_tool action",
          code == 202 and [a for a, _, _ in asked] == [AF.ENABLE_TOOL_ACTION],
          (code, [a for a, _, _ in asked]))
    card = asked[0][2] if asked else ""
    check("the card says it offers ALL TEN and names every one",
          card.startswith(AF.GITHUB_TOOLS_GROUP_CARD_TITLE)
          and all(t in card for t in AF.GITHUB_TOOLS), card[:400])
    check("... says ten lines change in ONE step, each use still asks, Windows Hello",
          "written into your settings file on this PC in ONE step" in card
          and '"Ask me first"' in card and "Windows Hello" in card
          and "If you say no: nothing changes" in card, card)
    check("... and names no file jarvis_gate.py protects",
          "jarvis-framework.toml" not in card)
    check("approving that card writes all ten through ONE write call",
          tools.writes == [(AF.GITHUB_TOOLS_GROUP, True)]
          and set(AF.GITHUB_TOOLS) <= tools.on, (tools.writes, tools.on))
    check("... and the page says so", AF._T_STATE["last"].get("outcome") == "enabled"
          and "all twenty" in AF._T_STATE["last"].get("message", ""),
          AF._T_STATE["last"])
    # A HELD card writes nothing until the person answers.
    asked_held = []
    tools = ToolsFile()
    code, out = _treq({"tool": AF.GITHUB_TOOLS_GROUP, "enabled": True}, tools, here=True,
                      gate=lambda a, d, p: (asked_held.append(p),
                                            Verdict(True, "ask", "approved"))[1],
                      spawn=held.append)
    check("... a card that waits writes NOTHING yet, and the row says waiting",
          code == 202 and tools.writes == []
          and out["tools"]["github_group"]["waiting"] is True,
          (code, tools.writes, out["tools"]["github_group"]["waiting"]))
    held[0]()
    check("... and only an approval writes the ten",
          tools.writes == [(AF.GITHUB_TOOLS_GROUP, True)]
          and set(AF.GITHUB_TOOLS) <= tools.on, (tools.writes, tools.on))
    # OFF: instant from EITHER app, one write, and only the ten go.
    tools = ToolsFile(*AF.GITHUB_TOOLS, "web_search")
    code, out = _treq({"tool": AF.GITHUB_TOOLS_GROUP, "enabled": False}, tools, here=False)
    check("OFF from the phone: 200 at once, one write, all ten gone, the rest kept",
          code == 200 and out["changed"] is True
          and tools.writes == [(AF.GITHUB_TOOLS_GROUP, False)]
          and not (set(AF.GITHUB_TOOLS) & tools.on) and "web_search" in tools.on,
          (code, tools.writes, tools.on))
    check("... and the answer says the twenty are not offered any more",
          "twenty tools in the group" in out.get("message", ""),
          out.get("message"))
    tools = ToolsFile("web_search")
    code, out = _treq({"tool": AF.GITHUB_TOOLS_GROUP, "enabled": False}, tools, here=True)
    check("a group already off: 200, changed=False, nothing written",
          code == 200 and out["changed"] is False and tools.writes == [], (code, out))
    tools = ToolsFile(*AF.GITHUB_TOOLS)
    code, out = _treq({"tool": AF.GITHUB_TOOLS_GROUP, "enabled": True}, tools, here=True)
    check("all ten already on: 200, changed=False, no card",
          code == 200 and out["changed"] is False and tools.writes == [], (code, out))
    # A PARTIAL list's card is honest about how many are already on.
    asked = []
    tools = ToolsFile(*AF.GITHUB_TOOLS[:4])
    _treq({"tool": AF.GITHUB_TOOLS_GROUP, "enabled": True}, tools, here=True,
          gate=lambda a, d, p: (asked.append(p), Verdict(True, "ask", "approved"))[1])
    check("a partial list's card says how many are on and that the rest are offered",
          "4 of the twenty are already on. This card offers the other 16 and leaves "
          "those 4 on." in (asked[0] if asked else ""), asked[0] if asked else "")
    # Refusals that keep the ON half safe: not armed, tier not ask.
    tools = ToolsFile()
    code, out = _treq({"tool": AF.GITHUB_TOOLS_GROUP, "enabled": True}, tools, here=True,
                      armed=False)
    check("without the backend's own Windows Hello check: 503, nothing written",
          code == 503 and tools.writes == [] and "Windows Hello" in out["error"], (code, out))
    tools = ToolsFile()
    code, out = _treq({"tool": AF.GITHUB_TOOLS_GROUP, "enabled": True}, tools, here=True,
                      tiers=Tiers(**{AF.ENABLE_TOOL_ACTION: "auto"}))
    check("the card's own tier not 'ask': 503 - a line is not a yes",
          code == 503 and tools.writes == [], (code, out))
    # One card at a time, and an OFF while it waits withdraws it. The calls are
    # made directly, not through _treq, because _treq resets the pending state
    # between calls and this check is about that state surviving them.
    held, tools = [], ToolsFile(*AF.GITHUB_TOOLS[:4])
    AF._reset_for_tests()
    keep = AF.tools_enabled_set
    AF.tools_enabled_set = tools.enabled
    try:
        def raise_group() -> tuple:
            return AF.request_tool_enable(
                {"tool": AF.GITHUB_TOOLS_GROUP, "enabled": True}, here=True,
                tier_of=Tiers(), write=tools.write,
                gate=lambda a, d, p: Verdict(True, "ask", "approved"),
                spawn=held.append, armed=lambda: True)

        def off_group() -> tuple:
            return AF.request_tool_enable(
                {"tool": AF.GITHUB_TOOLS_GROUP, "enabled": False}, here=True,
                tier_of=Tiers(), write=tools.write, armed=lambda: True)

        code, out = raise_group()
        check("a tool card is already waiting: the group's own ON is refused 409",
              code == 202 and len(held) == 1, (code, out))
        code, out = raise_group()
        check("... a second request while it waits: 409",
              code == 409 and "already waiting" in out["error"], (code, out))
        code, out = off_group()
        check("OFF while its card waits: instant, and the ten go",
              code == 200 and not (set(AF.GITHUB_TOOLS) & tools.on), (code, out))
        writes_before = list(tools.writes)
        held[0]()
        check("... approving the card later changes nothing",
              tools.writes == writes_before
              and AF._T_STATE["last"].get("outcome") == "withdrawn",
              (tools.writes, AF._T_STATE["last"]))
    finally:
        AF.tools_enabled_set = keep
    code, out = AF.request_tool_enable({"tool": AF.GITHUB_TOOLS_GROUP}, here=True)
    check("a body without enabled: 400", code == 400)


def t_the_rea_tool_card_turns_both_rea_switches_in_one_write():
    """2026-12-11: REA needs `rea_investigate` in [tools].enabled AND `[rea] enabled`.
    The page's ONE card for the tool writes both, and OFF turns both off."""
    p = TMP / "tools-rea.toml"
    p.write_bytes(_tools_text_with("web_search").encode("utf-8"))
    out = AF.set_tools_enabled("rea_investigate", True, path=p)
    doc = AF._parse(p.read_bytes().decode("utf-8"))
    check("ON adds the tool AND creates [rea] enabled = true",
          out["changed"] is True and "rea_investigate" in doc["tools"]["enabled"]
          and doc["rea"]["enabled"] is True, doc)
    check("... the owner's other names stay", "web_search" in doc["tools"]["enabled"], doc)
    out = AF.set_tools_enabled("rea_investigate", True, path=p)
    check("... doing it again changes nothing", out["changed"] is False, out)
    AF.set_tools_enabled("rea_investigate", False, path=p)
    doc = AF._parse(p.read_bytes().decode("utf-8"))
    check("OFF removes the tool AND sets [rea] enabled = false",
          "rea_investigate" not in doc["tools"]["enabled"] and doc["rea"]["enabled"] is False,
          doc)
    # The shipped template already has `[rea]` / `enabled = false`: that line is edited in place.
    tpl = TMP / "tools-rea-tpl.toml"
    tpl.write_bytes(("[tools]\r\nenabled = []\r\n\r\n# note\r\n[rea]\r\nenabled = false  # off\r\n"
                     "\r\n[other]\r\nenabled = false\r\n").encode("utf-8"))
    AF.set_tools_enabled_many(["rea_investigate", "web_search"], True, path=tpl)
    text = tpl.read_bytes().decode("utf-8")
    doc = AF._parse(text)
    check("the template's own [rea] line is edited in place and its comment survives",
          doc["rea"]["enabled"] is True and "# off" in text and doc["other"]["enabled"] is False
          and "\r\n" in text and text.count("[rea]") == 1, text)
    check("a card naming several tools including REA turns REA's second switch on too",
          set(doc["tools"]["enabled"]) == {"rea_investigate", "web_search"}, doc)
    twice = TMP / "tools-rea-two.toml"
    twice.write_bytes(b"[rea]\nenabled = true\n[rea]\nenabled = false\n")
    try:
        AF.set_tools_enabled("rea_investigate", True, path=twice)
        refused = False
    except AF.TierFileError:
        refused = True
    check("a settings file that is not plain TOML is refused, not guessed at", refused)
    other = TMP / "tools-other.toml"
    other.write_bytes(_tools_text_with("web_search").encode("utf-8"))
    AF.set_tools_enabled("web_search", True, path=other)
    check("any other tool leaves [rea] alone", "[rea]" not in other.read_text(encoding="utf-8"))


def t_the_phone_steps_card():
    """One card after an update for the two missing phone lines (2026-12-30)."""
    f = TMP / "phone.toml"
    base = "[autonomy.tiers]\nread_something = \"auto\"\n"
    state = AF._phone_card_path()
    yes = lambda a, d, p: Verdict(True, "ask", "approved")
    no = lambda a, d, p: Verdict(False, "ask", "denied")
    silent = lambda a, d, p: Verdict(False, "ask", "timed_out")
    kw = dict(tier_of=lambda a: "ask", armed=lambda: True, classified=lambda a: True, path=f)

    def fresh(text=base):
        AF._reset_for_tests()
        state.unlink(missing_ok=True)
        f.write_text(text, encoding="utf-8")

    fresh()
    seen = []
    got = AF.offer_phone_card(gate=lambda a, d, p: seen.append((a, p)) or yes(a, d, p), **kw)
    text = f.read_text(encoding="utf-8")
    check("approved writes both lines", got == "approved"
          and 'phone_everyday = "auto"' in text and 'phone_screen_read = "auto"' in text, (got, text))
    check("it is one loosening card naming both", len(seen) == 1
          and seen[0][0] == AF.LOOSEN_ACTION and "phone_screen_read" in seen[0][1])
    check("the card names no settings file", "jarvis-framework" not in seen[0][1])
    check("never offered again", AF.offer_phone_card(gate=yes, **kw) == "done")
    fresh()
    check("no: nothing written, and never again",
          AF.offer_phone_card(gate=no, **kw) == "denied" and f.read_text(encoding="utf-8") == base
          and AF.offer_phone_card(gate=yes, **kw) == "done")
    fresh()
    for _ in range(AF.PHONE_CARD_TRIES):
        AF.offer_phone_card(gate=silent, **kw)
    check("unanswered cards stop after a few, nothing written",
          AF.offer_phone_card(gate=yes, **kw) == "done" and f.read_text(encoding="utf-8") == base)
    fresh(base + 'phone_everyday = "ask"\nphone_screen_read = "ask"\n')
    check("a line the owner wrote is left alone", AF.offer_phone_card(gate=yes, **kw) == "set")
    fresh(base + 'phone_everyday = "ask"\n')
    AF.offer_phone_card(gate=yes, **kw)
    text = f.read_text(encoding="utf-8")
    check("only the missing line is added", 'phone_everyday = "ask"' in text
          and 'phone_screen_read = "auto"' in text, text)
    fresh()
    check("no Windows Hello check: no card",
          AF.offer_phone_card(gate=yes, **dict(kw, armed=lambda: False)) == "later"
          and f.read_text(encoding="utf-8") == base)
    real = AF.lockdown_on
    AF.lockdown_on = lambda: True
    try:
        check("Lockdown: no card", AF.offer_phone_card(gate=yes, **kw) == "later")
    finally:
        AF.lockdown_on = real
    fresh()

    def tighten_then_yes(a, d, p):
        AF.request_tier({"action": "phone_everyday", "ask": True}, here=True,
                        tier_of=lambda x: "ask", write=lambda x, t: None)
        return yes(a, d, p)

    AF.offer_phone_card(gate=tighten_then_yes, **kw)
    text = f.read_text(encoding="utf-8")
    check("Ask me first while the card waits wins for that line",
          "phone_everyday" not in text and 'phone_screen_read = "auto"' in text, text)
    fresh("name = 1\n")
    check("no tiers table: no card", AF.offer_phone_card(gate=yes, **kw) == "set")
    fresh()
    check("an answer that is not a person's writes nothing",
          AF.offer_phone_card(gate=lambda a, d, p: Verdict(True, "auto", "auto"), **kw) == "unanswered"
          and f.read_text(encoding="utf-8") == base)
    AF._reset_for_tests()
    state.unlink(missing_ok=True)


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
