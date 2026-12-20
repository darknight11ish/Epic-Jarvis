"""test_browser_trust.py - "Reading a website you named" (the owner's trust
levels, 2026-12-12: "Build all of them with options and pros and cons clearly
listed").

    python3 backend/test_browser_trust.py

Runs anywhere; no browser, no model and no network. What it proves:

1. The choice ships as "Always ask", and the page offers all three choices,
   each with its pros and cons.
2. "Always ask" is at once from either app; the other two are the PC only,
   one card of the loosening action (Windows Hello), and refused while
   Lockdown is on. "Let me switch it on in the app" writes the settings line;
   "Only while my settings file says so" never does.
3. Turning Lockdown on resets the choice and the line.
4. Only a plan that READS a site the owner named, in a turn nothing outside
   shaped, qualifies - clicks, typing, other sites and sensitive sites never.
5. The agent asks both questions before it skips a card.
"""
from __future__ import annotations

import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_asks_first.py", "jarvis_browser_control.py", "jarvis_agent.py")
sys.path.append(str(HERE / "rebuilt"))
import jarvis_asks_first as AF  # noqa: E402
import jarvis_browser_control as B  # noqa: E402
import jarvis_agent as AG  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="jarvis-browser-trust-"))
AF._config_dir = lambda: TMP
FILE: dict = {}
AF._file_tier = lambda a: FILE.get(a, "ask")
AF.set_tier = lambda a, t, **_k: FILE.__setitem__(a, t) or {"ok": True}

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


class Verdict:
    def __init__(self, allowed, tier, outcome):
        self.allowed, self.tier, self.outcome = allowed, tier, outcome
        self.reason, self.action, self.request_id = outcome, "x", None


def fresh():
    AF._reset_for_tests()
    FILE.clear()
    for f in ("browser_trust.json", "lockdown.json"):
        (TMP / f).unlink(missing_ok=True)


def ask(body, **kw):
    kw.setdefault("tier_of", lambda a: FILE.get(a, "ask"))
    kw.setdefault("armed", lambda: True)
    kw.setdefault("spawn", lambda fn: fn())
    kw.setdefault("write", lambda a, t: FILE.__setitem__(a, t))
    return AF.request_tier(body, **kw)


YES = lambda a, d, p: Verdict(True, "ask", "approved")  # noqa: E731
NO = lambda a, d, p: Verdict(False, "ask", "denied")  # noqa: E731


# ======================================================== 1. the page

def t_it_ships_as_always_ask_with_three_choices():
    fresh()
    st = AF.browser_status()
    check("no file: Always ask", st["mode"] == "ask" and st["on"] is False, repr(st))
    ids = [c["id"] for c in st["choices"]]
    check("three choices, Always ask first", ids == ["ask", "app", "file"], repr(ids))
    check("each has its pros and cons", all(c["pros"] and c["cons"] for c in st["choices"]))
    check("the first says it is the recommended one",
          "recommended" in st["choices"][0]["label"])
    check("the page carries it", AF.view(here=False)["browser"]["mode"] == "ask")
    check("the line it would need is spelled out",
          st["file_line"] == 'browser_read_named = "auto"' and st["file_line"] in st["file_help"])
    (TMP / "browser_trust.json").write_text("{not json", encoding="utf-8")
    st = AF.browser_setting()
    check("a damaged file: Always ask, and says why", st["mode"] == "ask" and st["why"], repr(st))
    FILE["browser_read_named"] = "auto"
    check("... even with the line saying auto", AF.browser_reads_without_card(
        tier_of=lambda a: "auto") is False)


def t_the_line_alone_changes_nothing():
    fresh()
    FILE["browser_read_named"] = "auto"
    check("Always ask ignores the line", AF.browser_reads_without_card(
        tier_of=lambda a: FILE.get(a, "ask")) is False)


# ======================================================== 2. choosing

def t_always_ask_is_instant_from_anywhere():
    fresh()
    AF.set_browser_mode("app")
    FILE["browser_read_named"] = "auto"
    code, out = ask({"action": "browser_read_named", "mode": "ask"}, here=False,
                    gate=lambda *a: (_ for _ in ()).throw(AssertionError("card")))
    check("from the phone, no card", code == 200 and out["ok"], repr(out))
    check("the choice and the line both go back to ask",
          AF.browser_setting()["mode"] == "ask" and FILE["browser_read_named"] == "ask")
    code, out = ask({"action": "browser_read_named", "ask": True}, here=False)
    check("the page's own \"Ask me first\" is the same", code == 200, repr(out))


def t_the_other_two_are_one_card_from_either_app():
    """The owner's pick, 2026-12-20: the phone may ask for the looser choices
    too, with the same one always-checked card (the 2026-12-13 change for
    tier lines)."""
    for mode in ("app", "file"):
        fresh()
        asked = []
        code, out = ask({"action": "browser_read_named", "mode": mode}, here=False,
                        gate=lambda a, d, p: (asked.append((a, p)), NO(a, d, p))[1])
        check(f"{mode}: from the phone, one card of the loosening action",
              code == 202 and out.get("waiting") and len(asked) == 1
              and asked[0][0] == AF.LOOSEN_ACTION, repr((code, out, asked)))
        check(f"{mode}: ... the phone is told to approve it with its fingerprint",
              AF.PHONE_APPROVES in out.get("message", ""), repr(out))
        check(f"{mode}: ... and a no changes nothing", AF.browser_setting()["mode"] == "ask")
        asked = []
        code, out = ask({"action": "browser_read_named", "mode": mode}, here=True,
                        gate=lambda a, d, p: (asked.append((a, p)), YES(a, d, p))[1])
        check(f"{mode}: one card of the loosening action (Windows Hello)",
              code == 202 and len(asked) == 1 and asked[0][0] == AF.LOOSEN_ACTION, repr(asked))
        check(f"{mode}: the card shows the pros and cons",
              "Good:" in asked[0][1] and "Watch out:" in asked[0][1])
        check(f"{mode}: approved, the choice is saved", AF.browser_setting()["mode"] == mode)
    fresh()
    ask({"action": "browser_read_named", "mode": "app"}, here=True, gate=YES)
    check("app: the line is written as auto, and it is on",
          FILE.get("browser_read_named") == "auto"
          and AF.browser_reads_without_card(tier_of=lambda a: FILE.get(a, "ask")))
    fresh()
    ask({"action": "browser_read_named", "mode": "file"}, here=True, gate=YES)
    check("file: the app never writes the line, so it is still off",
          "browser_read_named" not in FILE
          and not AF.browser_reads_without_card(tier_of=lambda a: FILE.get(a, "ask")))
    FILE["browser_read_named"] = "auto"
    check("file: once you add the line yourself, it is on",
          AF.browser_reads_without_card(tier_of=lambda a: FILE.get(a, "ask")))


def t_a_no_or_no_answer_changes_nothing():
    for outcome in ("denied", "timed_out"):
        fresh()
        ask({"action": "browser_read_named", "mode": "app"}, here=True,
            gate=lambda a, d, p, o=outcome: Verdict(False, "ask", o))
        check(f"{outcome}: still Always ask", AF.browser_setting()["mode"] == "ask"
              and "browser_read_named" not in FILE)
        check(f"{outcome}: the page says so",
              AF.browser_status()["last"]["outcome"] == outcome)
    fresh()
    ask({"action": "browser_read_named", "mode": "app"}, here=True,
        gate=lambda a, d, p: Verdict(True, "auto", "auto"))
    check("a gate that let it through with nobody asked: refused",
          AF.browser_setting()["mode"] == "ask", repr(AF.browser_status()["last"]))


def t_no_windows_hello_or_lockdown_refuses():
    fresh()
    code, out = ask({"action": "browser_read_named", "mode": "app"}, here=True,
                    armed=lambda: False)
    check("no Windows Hello check on this PC: refused", code == 503, repr(out))
    AF.set_lockdown(True)
    code, out = ask({"action": "browser_read_named", "mode": "app"}, here=True, gate=YES)
    check("Lockdown on: refused", code == 409 and out.get("lockdown"), repr(out))
    code, out = ask({"action": "browser_read_named", "mode": "ask"}, here=False)
    check("Lockdown on: Always ask still works", code == 200, repr(out))


def t_a_bad_body_is_refused():
    fresh()
    for body in ({"action": "browser_read_named"}, {"action": "browser_read_named",
                                                     "mode": "always"},
                 {"action": "browser_read_named", "ask": False}):
        code, out = ask(body, here=True, gate=YES)
        check(f"{body}: 400", code == 400, repr(out))


# ======================================================== 3. Lockdown resets it

def t_lockdown_resets_it():
    fresh()
    ask({"action": "browser_read_named", "mode": "app"}, here=True, gate=YES)
    check("CONTROL: on", AF.browser_reads_without_card(tier_of=lambda a: FILE.get(a, "ask")))
    code, out = AF.request_lockdown(True, here=False)
    check("Lockdown on", code == 200, repr(out))
    check("the choice and the line are back to ask",
          AF.browser_setting()["mode"] == "ask" and FILE.get("browser_read_named") == "ask")
    AF.set_lockdown(False)
    check("turning Lockdown off does not bring it back",
          not AF.browser_reads_without_card(tier_of=lambda a: FILE.get(a, "ask")))


# ======================================================== 4. which plans qualify

def plan_of(*steps):
    p = B.Plan(goal="read", session="s")
    for action, url, value in steps:
        p.steps.append(B.Step(session="s", url=url, role="", name="", action=action,
                              value=value))
    return p


def t_only_reading_a_named_site_qualifies():
    words = "read the wikipedia page on sea otters"
    nav = plan_of(("navigate", "https://en.wikipedia.org/", "https://en.wikipedia.org/wiki/X"),
                  ("read_page", "https://en.wikipedia.org/wiki/X", None),
                  ("scroll", "https://en.wikipedia.org/wiki/X", None))
    check("navigate, read and scroll on the site you named: no card",
          B.read_named_problem(nav, words, shaped="") == "",
          B.read_named_problem(nav, words, shaped=""))
    fresh_tab = plan_of(("navigate", "about:blank", "https://en.wikipedia.org/wiki/X"),
                        ("read_page", "about:blank", None))
    check("from a blank tab: the read runs on the page it went to, so no card",
          B.read_named_problem(fresh_tab, words, shaped="") == "",
          B.read_named_problem(fresh_tab, words, shaped=""))
    other = plan_of(("navigate", "https://example.com/", "https://en.wikipedia.org/wiki/X"))
    check("leaving a page you did not name to go to one you did: no card",
          B.read_named_problem(other, words, shaped="") == "")
    check("reading the page already open, when you did not name it: a card",
          B.read_named_problem(plan_of(("read_page", "https://example.com/", None)), words,
                               shaped="") != "")
    hop = plan_of(("navigate", "about:blank", "https://en.wikipedia.org/"),
                  ("navigate", "about:blank", "https://elsewhere.example/"),
                  ("read_page", "about:blank", None))
    check("a second destination you did not name: a card",
          B.read_named_problem(hop, words, shaped="") != "")
    bbc = plan_of(("read_page", "https://www.bbc.co.uk/news", None))
    check("\"the bbc\" names www.bbc.co.uk",
          B.read_named_problem(bbc, "what's on the bbc news front page", shaped="") == "")
    for why, p, w, shaped in (
            ("outside text shaped the turn", nav, words, "an email"),
            ("no words of yours", nav, "", ""),
            ("a site you did not name", nav, "read about sea otters", ""),
            ("a look-alike address", plan_of(("read_page",
                                              "https://wikipedia.evil.example/x", None)),
             words, ""),
            ("a click", plan_of(("click", "https://en.wikipedia.org/", None)), words, ""),
            ("typing", plan_of(("type", "https://en.wikipedia.org/", "otters")), words, ""),
            ("a bank you named", plan_of(("read_page", "https://www.chase.com/", None)),
             "read the chase home page", ""),
            ("webmail you named", plan_of(("read_page", "https://mail.google.com/", None)),
             "read mail.google.com", ""),
            ("too many steps", plan_of(*[("scroll", "https://en.wikipedia.org/", None)] *
                                       (B.MAX_READ_NAMED_STEPS + 1)), words, ""),
            ("no steps", plan_of(), words, "")):
        check(f"{why}: a card", B.read_named_problem(p, w, shaped=shaped) != "")
    heavy = plan_of(("read_page", "https://en.wikipedia.org/", None))
    heavy.steps[0].heavy = True
    check("a heavy step: a card", B.read_named_problem(heavy, words, shaped="") != "")
    refused = plan_of(("read_page", "https://en.wikipedia.org/", None))
    refused.unmatched = [{"why": "x"}]
    check("something the page did not have: a card",
          B.read_named_problem(refused, words, shaped="") != "")


def t_a_name_must_be_whole():
    check("the whole host counts", B.site_named("https://docs.python.org/3/", "open docs.python.org"))
    check("the site's own name counts", B.site_named("https://docs.python.org/3/", "the python docs"))
    check("part of a word does not", not B.site_named("https://docs.python.org/",
                                                      "the pythonista docs"))
    check("a name deeper in the address does not",
          not B.site_named("https://python.org.evil.example/", "python"))
    check("a short name does not count on its own",
          not B.site_named("https://x.ai/", "x"))
    check("not http(s): never", not B.site_named("file:///C:/x", "file"))


# ======================================================== 5. the agent

class Watch:
    def __init__(self, words, shaped=""):
        self.newest_own_words, self._shaped = words, shaped

    def note_needs_a_person(self):
        return self._shaped


def t_the_agent_asks_both_questions():
    p = plan_of(("read_page", "https://en.wikipedia.org/wiki/X", None))
    words = "read wikipedia's page"
    real = AF.browser_reads_without_card
    try:
        AF.browser_reads_without_card = lambda **k: False
        check("choice off: a card", AG._browser_without_card(p, Watch(words)) is False)
        AF.browser_reads_without_card = lambda **k: True
        check("choice on, a named read: no card", AG._browser_without_card(p, Watch(words)))
        check("choice on, shaped turn: a card",
              AG._browser_without_card(p, Watch(words, "a web page")) is False)
        check("choice on, a click: a card", AG._browser_without_card(
            plan_of(("click", "https://en.wikipedia.org/", None)), Watch(words)) is False)
        AF.browser_reads_without_card = lambda **k: 1 / 0
        check("any error: a card", AG._browser_without_card(p, Watch(words)) is False)
    finally:
        AF.browser_reads_without_card = real
    src = (HERE / "jarvis_agent.py").read_text(encoding="utf-8")
    check("the agent skips it only with no address card line",
          'browser_ok = (name == "browser_control" and not url_why' in src)
    check("... and it is a no-card verdict, never an approval",
          "verdict = _BrowserNoCard()" in src and AG._BrowserNoCard.request_id is None)


def t_asking_in_chat_uses_the_same_route():
    """"Ask me first before reading websites I name" is Always ask; "stop
    asking" is the in-app choice, which is still the PC's card and Hello."""
    import jarvis_settings_registry as R
    import jarvis_quick as Q
    check("the spoken names reach the browser box",
          R.find_asks_first_target("reading websites i name") == AF.BROWSER_ACTION)
    for phrase, ask in (("ask me first before reading websites i name", True),
                        ("stop asking before reading websites i name", False)):
        got = Q.match(phrase)
        check(f"{phrase!r} is the asks-first setting",
              got is not None and got.name == "settings_asks_first"
              and got.f.get("action") == AF.BROWSER_ACTION and got.f.get("ask") is ask, got)
    seen = []
    real = AF.handle_tier
    AF.handle_tier = lambda body, peer=None, local=None: (seen.append(body) or (200, {"ok": True}))
    try:
        R.set_asks_first(AF.BROWSER_ACTION, True)
        R.set_asks_first(AF.BROWSER_ACTION, False)
        R.set_asks_first("calendar_read", False)
    finally:
        AF.handle_tier = real
    check("ask me first sends Always ask", seen[0] == {"action": AF.BROWSER_ACTION, "mode": "ask"}, seen)
    check("stop asking sends the in-app choice, never the file one",
          seen[1] == {"action": AF.BROWSER_ACTION, "mode": "app"}, seen)
    check("other rows keep their yes/no body", seen[2] == {"action": "calendar_read", "ask": False}, seen)
    code, out = AF.request_browser({"action": AF.BROWSER_ACTION, "mode": "app"}, here=False,
                                   gate=NO, spawn=lambda fn: fn(), armed=lambda: True,
                                   tier_of=lambda a: "ask")
    check("from the phone, stop asking raises the one card and a no changes nothing",
          code == 202 and AF.browser_setting()["mode"] == "ask", (code, out))
    check("the chat reads it as asking first while it is Always ask",
          R.asks_first_now(AF.BROWSER_ACTION) is True)


RUN = [v for k, v in list(globals().items()) if k.startswith("t_") and callable(v)]


def main() -> int:
    for t in RUN:
        try:
            t()
        except Exception:
            FAILED.append(t.__name__)
            print(f"FAIL  {t.__name__} raised\n{traceback.format_exc()}")
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
