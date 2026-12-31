"""test_reach.py - "What Atlas can reach", written by code from the PC's
settings, never by the model (the Muse audit, idea 1).

    python3 backend/test_reach.py

What it proves:
  - every way out is a row, in KINDS order, each with on/off, where it goes
    (a host only), whether it asks first and one plain line;
  - NO SECRET reaches the list, the spoken answer or the route: fake
    passwords, keys, tokens, a private calendar link and an ntfy topic
    (built by concatenation) are set, and none of them appears;
  - "asks first" follows the real rules: the six tools that only run on a
    person's yes say "every time" whatever the tier; "never" is "blocked";
    note writes say they ask after outside text; web search says when it
    asks;
  - the tools offered are jarvis_agent.offered_tools()'s list;
  - it only reads: no socket, no file written, the second card is not
    woken or probed;
  - sending email is a row of its own ("not set up"), one KINDS entry;
  - "what can you reach?" and close phrasings are answered by
    jarvis_quick.py from the same list, without the model; near misses and
    pasted text go to the model;
  - reach.patch applies to what the earlier patches wrote, reverses, checks
    the origin and the token, and its block runs;
  - both apps carry the PC's words for the parts of the screen.
No network, no model.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import traceback
import types
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-reach-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
(_TMP / "config").mkdir(parents=True, exist_ok=True)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import REPO, require_shipped  # noqa: E402

require_shipped("jarvis_reach.py", "jarvis_quick.py", "jarvis_agent.py", "jarvis_search.py",
                "jarvis_second_card.py", "jarvis_big_model.py")
if str(HERE / "rebuilt") not in sys.path:
    sys.path.append(str(HERE / "rebuilt"))

import jarvis_reach as R  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_agent as AG  # noqa: E402
import _stack  # noqa: E402

PASSED, FAILED = [], []
SKIPPED = []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def skip(why):
    """A check this machine cannot run: printed as `skip`, counted on its own,
    never as a pass. (It used to be check("SKIP - ...", True) - a condition of
    the constant True, so it printed as a pass and was counted as one.)"""
    SKIPPED.append(why)
    print(f"skip  {why}")


# Fake secrets, built by concatenation so nothing here is shaped like a real one.
FAKE_PASSWORD = "hunter" + "2-" + "fake-mail-pw"
FAKE_ICS = ("https://calendar.google.com/calendar/ical/me%40example.com/private-"
            + "0123abcd" + "4567ef89" + "0123abcd" + "4567ef89" + "/basic.ics")
FAKE_CALDAV = "https://owner:" + "caldav-" + "fake-pw" + "@dav.example.org/cal/me/"
FAKE_TOPIC = "jarvis-" + "topic-" + "q8w7e6r5"
FAKE_HOME = "eyJ" + "hbGciOi" + "fakehometoken0123"
FAKE_GITHUB = "gh" + "p_" + "fake" + "0123456789abcdef0123456789abcd"
FAKE_JOPLIN = "jop" + "lin" + "fake0123456789"
FAKE_OBSIDIAN = "obs" + "idian-" + "fake-key-0123"
FAKE_TAVILY = "tv" + "ly-" + "fake" + "0123456789ab"
SECRETS = (FAKE_PASSWORD, "private-0123abcd", "0123abcd4567ef89", FAKE_TOPIC, FAKE_HOME,
           FAKE_GITHUB, FAKE_JOPLIN, FAKE_OBSIDIAN, FAKE_TAVILY, "caldav-fake-pw", "owner:")

ENV = {
    "JARVIS_IMAP_HOST": "imap.example.com", "JARVIS_IMAP_USER": "me@example.com",
    "JARVIS_IMAP_PASSWORD": FAKE_PASSWORD,
    "JARVIS_CALENDAR_ICS_SECRET_URL": FAKE_ICS, "JARVIS_CALDAV_URL": FAKE_CALDAV,
    "JARVIS_CALDAV_PASSWORD": FAKE_PASSWORD,
    "JARVIS_HOME_URL": "http://homeassistant.local:8123/api", "JARVIS_HOME_TOKEN": FAKE_HOME,
    "JARVIS_NTFY_TOPIC": FAKE_TOPIC, "JARVIS_GITHUB_TOKEN": FAKE_GITHUB,
    "JARVIS_JOPLIN_TOKEN": FAKE_JOPLIN, "JARVIS_OBSIDIAN_API_KEY": FAKE_OBSIDIAN,
}


class Env:
    def __init__(self, values):
        self.values, self.saved = values, {}

    def __enter__(self):
        for k, v in self.values.items():
            self.saved[k] = os.environ.get(k)
            os.environ[k] = v
        return self

    def __exit__(self, *a):
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def ctx(enabled=(), tiers=None, **kw):
    tiers = tiers or {}
    base = dict(tier=lambda a: tiers.get(a, "auto"),
                env=lambda n: str(os.environ.get(n, "") or "").strip(),
                lanes=[], providers=[],
                search={"provider": "searxng", "searxng_url": "http://127.0.0.1:8888",
                        "ask_every_time": False, "why": ""},
                key_saved=lambda p: None, second_card={"master": False, "features": {}},
                big_model={"master": False}, gate_action=lambda lookup: None,
                youtube={"ready": None})
    # `ctx(None)`: leave `enabled` to Ctx's own default - the real
    # `jarvis_reach._tools_enabled()`, reading the two settings files. Every
    # other call passes a set, which is what the row checks want.
    if enabled is not None:
        base["enabled"] = set(enabled)
    base.update(kw)
    return R.Ctx(**base)


ALL = set(R.TOOL_NAMES)


def row(v, id_):
    return next(r for r in v["rows"] if r["id"] == id_)


def t_youtube_row():
    r = row(R.view(ctx(youtube={"ready": True})), "youtube")
    check("YouTube captions: on, youtube.com, asks every time, says it breaks the terms",
          r["state"] == "on" and r["where"] == "youtube.com" and r["asks"] == R.ASK_EVERY
          and "breaks YouTube's terms" in r["line"] and "outside text" in r["line"], repr(r))
    r = row(R.view(ctx(youtube={"ready": None})), "youtube")
    check("YouTube captions: not set up when the module is not on this PC",
          r["state"] == "not_set_up" and "apply-patches.ps1" in r["line"], repr(r))
    r = row(R.view(ctx(youtube={"ready": False})), "youtube")
    check("YouTube captions: not set up when the caption reader is not installed",
          r["state"] == "not_set_up" and "youtube-transcript-api" in r["line"], repr(r))
    r = row(R.view(ctx(youtube={"ready": True}, tiers={"youtube_captions_read": "never"})),
            "youtube")
    check("YouTube captions: blocked when the settings say never",
          r["state"] == "blocked" and r["asks"] == R.ASK_NEVER, repr(r))


def t_rows_and_order():
    v = R.view(ctx())
    check("one row per way out, in KINDS order", [r["id"] for r in v["rows"]]
          == [k for k, _ in R.KINDS])
    need = {"id", "name", "state", "on", "state_words", "where", "asks", "line"}
    check("every row has on/off, where, asks and a line",
          all(need <= set(r) and r["line"] and r["state"] in R.STATE_WORDS for r in v["rows"]))
    ids = {k for k, _ in R.KINDS}
    for want in ("cloud_model", "web_search", "calendar", "email_read", "email_send",
                 "home_read", "home_control", "notes_read", "notes_write", "github",
                 "phone_push", "computer", "browser", "phone_control", "second_card",
                 "big_model", "screen_picture"):
        check(f"there is a row for {want}", want in ids)
    check("with nothing set up, nothing is on", v["on"] == 0 and v["tools"] == [], v["on"])
    check("the view says it was written by code", v["written_by"] == "code"
          and v["title"] == R.TITLE and v["detail"] == R.DETAIL)


def t_chatbot_row():
    """Chatbot conversations (jarvis_chatbot.py + jarvis_chatbot_gemini.py):
    never "on" while no route exists; says plainly why when not set up."""
    note = "Atlas's Gemini window has never been signed in."

    def bot(ready, routed=False):
        return {"routed": routed, "chatbots": [{"id": "gemini_web", "name": "Gemini",
                                                "host": "gemini.google.com", "built": True,
                                                "ready": ready,
                                                "note": "" if ready else note}]}
    r = row(R.view(ctx(chatbot=bot(False))), "chatbot")
    check("chatbot: not signed in reads 'not set up', with the reason",
          r["state"] == "not_set_up" and note in r["line"] and not r["on"], r)
    r = row(R.view(ctx(chatbot=bot(True))), "chatbot")
    check("chatbot: ready but no route yet is 'off' and says neither app can start one",
          r["state"] == "off" and "neither app" in r["line"] and r["where"] == "", r)
    r = row(R.view(ctx(chatbot=bot(True, routed=True))), "chatbot")
    check("chatbot: once routed it is on, goes to gemini.google.com, asks every time",
          r["on"] and r["where"].startswith("gemini.google.com")
          and r["asks"] == R.ASK_EVERY, r)
    r = row(R.view(ctx(chatbot=bot(True, routed=True), tiers={"chatbot_session": "never"})),
            "chatbot")
    check("chatbot: tier never is blocked", r["state"] == "blocked", r)
    r = row(R.view(ctx()), "chatbot")
    check("chatbot: the real reading (this machine) is never 'on' - there is no route",
          r["state"] in ("off", "not_set_up"), r)
    two = {"routed": False, "chatbots": [
        {"id": "gemini_web", "name": "Gemini", "host": "gemini.google.com", "built": True,
         "ready": False, "note": note},
        {"id": "chatgpt_web", "name": "ChatGPT", "host": "chatgpt.com", "built": True,
         "ready": False, "note": "Atlas's ChatGPT window has never been signed in."}]}
    r = row(R.view(ctx(chatbot=two)), "chatbot")
    check("chatbot: several websites, none signed in: each is signed in on its own, and "
          "one site's words do not speak for all", r["state"] == "not_set_up"
          and "Gemini, ChatGPT" in r["line"].replace(" and ", ", ")
          and "each is signed in on its own" in r["line"] and "Gemini: " + note in r["line"],
          r)
    two["chatbots"][1]["ready"] = True
    two["routed"] = True
    r = row(R.view(ctx(chatbot=two)), "chatbot")
    check("chatbot: once routed, 'where' names only the websites that are set up",
          r["on"] and r["where"].startswith("chatgpt.com")
          and "gemini.google.com" not in r["where"], r)


def t_chatbot_api_row():
    """Chatbot conversations through an API key (jarvis_chatbot_api.py): its
    own row, one host per service with a saved key; "a second AI on this PC"
    (jarvis_chatbot_local.py) adds no row and never shows in either chatbot
    row; the website row lists websites only."""
    note = "No OpenAI API key is saved on this PC."

    def bots(openai_ready, routed=False, local_ready=True):
        return {"routed": routed, "chatbots": [
            {"id": "gemini_web", "name": "Gemini", "host": "gemini.google.com",
             "built": True, "ready": False, "note": "never signed in", "kind": "website"},
            {"id": "openai_api", "name": "ChatGPT (OpenAI API)", "host": "api.openai.com",
             "built": True, "ready": openai_ready, "note": "" if openai_ready else note,
             "kind": "api"},
            {"id": "groq_api", "name": "Groq (API)", "host": "api.groq.com", "built": True,
             "ready": False, "note": "No Groq API key", "kind": "api"},
            {"id": "local_ai", "name": "A second AI on this PC", "host": "this PC",
             "built": True, "ready": local_ready, "note": "", "kind": "local"}]}
    r = row(R.view(ctx(chatbot=bots(False))), "chatbot_api")
    check("chatbot_api: no key saved reads 'not set up' and names the services",
          r["state"] == "not_set_up" and "ChatGPT (OpenAI API)" in r["line"]
          and "Groq" in r["line"] and "PC only" in r["line"], r)
    check("chatbot_api: ... and when every service lacks a key, only that is said",
          r["line"] == "Not set up: no key is saved on this PC for ChatGPT (OpenAI API) and "
                       "Groq (API). Keys are added on the PC only.", r["line"])
    # The TRUE reason when it is not a missing key (audit, 2026-09-28): a bad
    # model line, or Credential Manager that cannot be read, is never
    # reported as "no key is saved".
    import jarvis_chatbot_api as A
    bad_model = bots(False)
    bad_model["chatbots"][1]["note"] = A.PRESETS["openai_api"].name \
        + " cannot be used: the openai_api_model line under [chatbot] in " \
          "jarvis-framework.toml is not a model name."
    r = row(R.view(ctx(chatbot=bad_model)), "chatbot_api")
    check("chatbot_api: a bad model line is said as such, not as 'no key is saved'",
          r["state"] == "not_set_up" and "is not a model name" in r["line"]
          and "no key is saved on this PC for ChatGPT" not in r["line"].replace("No key", "no key")
          and "No key is saved on this PC for Groq (API)" in r["line"], r["line"])
    no_store = bots(False)
    for b in no_store["chatbots"][1:3]:
        b["note"] = A.CANNOT_READ.format(name="OpenAI" if b["id"] == "openai_api" else "Groq")
    r = row(R.view(ctx(chatbot=no_store)), "chatbot_api")
    check("chatbot_api: Credential Manager that cannot be read is said in plain words, "
          "once, not as 'no key is saved'",
          r["state"] == "not_set_up" and "no key" not in r["line"].lower()
          and r["line"].count("Credential Manager") == 1 and "password store" in r["line"]
          and "ChatGPT (OpenAI API) and Groq (API)" in r["line"], r["line"])
    # A key but no monthly money limit (the owner's decision of 2026-09-28:
    # a limit comes first): said as such, once, with every such service.
    no_limit = bots(False)
    no_limit["chatbots"][1]["note"] = A.no_limit_words(A.PRESETS["openai_api"])
    r = row(R.view(ctx(chatbot=no_limit)), "chatbot_api")
    check("chatbot_api: no monthly money limit is said as such, not as 'no key is saved'",
          r["state"] == "not_set_up"
          and r["line"].startswith("Not set up: no monthly money limit is set on this PC for "
                                   "ChatGPT (OpenAI API)")
          and "A limit comes first, and is set on the PC only." in r["line"]
          and "No key is saved on this PC for Groq (API)" in r["line"]
          and "py -3" not in r["line"], r["line"])
    reached = bots(False)
    reached["chatbots"][1]["note"] = A.reached_words(A.PRESETS["openai_api"], 5.0, 5.02)
    r = row(R.view(ctx(chatbot=reached)), "chatbot_api")
    check("chatbot_api: a limit reached is said in the service's own words",
          "You set $5.00 a month for OpenAI; about $5.02 is used this month" in r["line"],
          r["line"])
    r = row(R.view(ctx(chatbot=bots(True))), "chatbot_api")
    check("chatbot_api: a key saved but no route yet is 'off'",
          r["state"] == "off" and "neither app" in r["line"] and r["where"] == "", r)
    r = row(R.view(ctx(chatbot=bots(True, routed=True))), "chatbot_api")
    check("chatbot_api: once routed it is on, goes to api.openai.com only (the service with "
          "a key), asks every time",
          r["on"] and r["where"] == "api.openai.com" and r["asks"] == R.ASK_EVERY, r)
    check("chatbot_api: ... and says it stops at the monthly money limit set on the PC",
          "monthly limit you set on the PC is reached" in r["line"], r["line"])
    r = row(R.view(ctx(chatbot=bots(True, routed=True),
                       tiers={"chatbot_session": "never"})), "chatbot_api")
    check("chatbot_api: tier never is blocked", r["state"] == "blocked", r)
    web = row(R.view(ctx(chatbot=bots(True, routed=True))), "chatbot")
    check("the website row lists websites only - not the API services or the local AI",
          web["state"] == "not_set_up" and "this PC" not in web["where"]
          and "OpenAI" not in web["line"] and "second AI" not in web["line"], web)
    v = R.view(ctx(chatbot=bots(True, routed=True)))
    check("'a second AI on this PC' adds no row and is named in no row",
          not any("second AI" in r["line"] or r["id"] == "local_ai" for r in v["rows"]))
    r = row(R.view(ctx()), "chatbot_api")
    check("chatbot_api: the real reading (this machine) is never 'on' - there is no route",
          r["state"] in ("off", "not_set_up"), r)


def t_no_secret_anywhere():
    with Env(ENV):
        c = ctx(ALL, lanes=["jarvis-escalate"], providers=["openrouter"],
                search={"provider": "tavily", "searxng_url": "http://127.0.0.1:8888",
                        "ask_every_time": False, "why": ""}, key_saved=lambda p: True)
        v = R.view(c)
        text = json.dumps(v) + R.sentence(v)
        leaked = [s for s in SECRETS if s in text]
        check("no password, key, token, private link or topic in the list or the answer",
              not leaked, leaked)
        check("the calendar's private link: its host only",
              row(v, "calendar")["where"] == "calendar.google.com", row(v, "calendar"))
        check("the email: host and user only", row(v, "email_read")["where"]
              == "imap.example.com (as me@example.com)")
        check("a key: saved yes/no only", "A key is saved on this PC." in row(v, "web_search")["line"])
        check("ntfy: with no server set, the row says nothing is pushed anywhere",
              row(v, "phone_push")["state"] == "not_set_up"
              and row(v, "phone_push")["where"] == ""
              and "default is" in row(v, "phone_push")["line"],
              row(v, "phone_push"))
        check("... and it never names the public broker it used to fall back to",
              "ntfy.sh" not in json.dumps(row(v, "phone_push")), row(v, "phone_push"))
        check("Home Assistant: host only", row(v, "home_read")["where"] == "homeassistant.local")
        check("GitHub: a token is 'saved', never shown", "token is saved" in row(v, "github")["line"])
    with Env(dict(ENV, JARVIS_CALENDAR_ICS_SECRET_URL="")):
        v = R.view(ctx(ALL))
        check("a CalDAV address with a password in it: host only",
              row(v, "calendar")["where"] == "dav.example.org", row(v, "calendar"))
        check("... nothing of the password", "caldav-fake-pw" not in json.dumps(v))
    # The real jarvis_search key check, with a fake Credential Manager.
    import jarvis_search as WS

    class Store:
        def __init__(self, target):
            self.target = target

        def read(self):
            return FAKE_TAVILY
    saved = WS._STORE_FACTORY
    WS._STORE_FACTORY = Store
    try:
        v = R.view(ctx({"web_search"}, key_saved=None, search={
            "provider": "tavily", "searxng_url": "http://127.0.0.1:8888",
            "ask_every_time": False, "why": ""}))
    finally:
        WS._STORE_FACTORY = saved
    check("with a real key check: 'saved', and the key nowhere",
          FAKE_TAVILY not in json.dumps(v) and "A key is saved" in row(v, "web_search")["line"])


def t_asks_follows_the_rules():
    with Env(ENV):
        v = R.view(ctx(ALL, second_card={"master": True, "features": {
            "long_context": True, "browser_control": True}}))
    for id_ in ("computer", "phone_control", "shell", "home_control", "browser"):
        check(f"{id_}: every time, even at tier auto (a person's yes only)",
              row(v, id_)["asks"] == R.ASK_EVERY, row(v, id_))
    check("github at tier auto does not ask", row(v, "github")["asks"] == R.ASK_NO)
    check("a read at tier auto does not ask", row(v, "email_read")["asks"] == R.ASK_NO)
    check("note writes: no, but yes after outside text",
          row(v, "notes_write")["asks"].startswith("No - but yes after"))
    with Env(ENV):
        v = R.view(ctx(ALL, tiers={"email_read": "never", "calendar_read": "notify",
                                   "control_computer": "never"}))
    check("a tier of never: blocked, and says so", row(v, "email_read")["state"] == "blocked"
          and not row(v, "email_read")["on"])
    check("... also for a tool that needs a person", row(v, "computer")["state"] == "blocked")
    check("notify: told afterwards", row(v, "calendar")["asks"] == R.ASK_TOLD)
    s = ctx({"web_search"}, search={"provider": "searxng", "searxng_url": "http://127.0.0.1:8888",
                                    "ask_every_time": True, "why": ""})
    check("web search with 'Ask before every web search': every search",
          row(R.view(s), "web_search")["asks"].startswith("Yes, every search"))
    check("web search by default: only when private things could slip in",
          row(R.view(ctx({"web_search"})), "web_search")["asks"].startswith("Only when private"))
    check("SearXNG on this PC says so", row(R.view(ctx({"web_search"})), "web_search")["where"]
          .startswith("this PC (SearXNG"))
    v = R.view(ctx({"web_search"}, search={"provider": None, "searxng_url": "x",
                                           "ask_every_time": True, "why": "damaged"}))
    check("a damaged search settings file: blocked", row(v, "web_search")["state"] == "blocked")
    check("the cloud lane, when there is one, asks every question",
          row(R.view(ctx(lanes=["jarvis-escalate"])), "cloud_model")["asks"]
          == "Yes, every question")
    check("the gate's own action table is used when it is there",
          R.action_of("email_check", ctx(gate_action=lambda lk: "mine")) == "mine"
          and R.action_of("email_check", ctx()) == "email_read")


def t_tools_are_the_tool_loops_own_list():
    for enabled in (set(), {"calculator", "web_search"}, ALL - {"browser_control"},
                    {"not_a_tool", "email_check"}):
        got = [t["id"] for t in R.view(ctx(enabled))["tools"]]
        check(f"tools offered = jarvis_agent.offered_tools({sorted(enabled)[:3]}...)",
              got == AG.offered_tools(enabled), got)
    got = [t["id"] for t in R.view(ctx({"browser_control"}))["tools"]]
    check("browser control is not listed while the second card's switch is off", got == [])
    got = [t["id"] for t in R.view(ctx({"browser_control"}, second_card={
        "master": True, "features": {"long_context": True, "browser_control": True}}))["tools"]]
    check("... and is, when it is on", got == ["browser_control"])
    check("every tool has a plain name", all(n in R.TOOL_NAMES for n in AG.TOOLS),
          [n for n in AG.TOOLS if n not in R.TOOL_NAMES])


def t_the_tool_list_reads_the_same_fallback_the_turn_does():
    """A settings file with no `[tools]` section must not read as "no tools".

    `jarvis_agent.enabled_tools_for_turn()` falls back to the inherited
    `config.toml` list when `jarvis-framework.toml` names nothing, and the turn
    is offered those tools. This page read only the settings file until
    2026-10-08, so on a PC in exactly that state - the owner's PC - it said
    "None: the AI model is offered no tools, so it can only write answers"
    while a turn really offered web search, the calculator and memory search.
    The preflight read the same list and skipped its web-search check with
    "web search is not switched on" for the same wrong reason. This is the
    check that keeps the two readings equal."""
    cfg_dir = Path(os.environ["OPENJARVIS_CONFIG_DIR"])
    toml = cfg_dir / "config.toml"
    # The settings file the framework will really read: jarvis_framework prefers
    # JARVIS_FRAMEWORK_TOML when it is set - and run_suites.py sets it - so a
    # test that wrote only the config folder's copy would measure the runner's
    # template instead of its own.
    fw_toml = Path(os.environ.get("JARVIS_FRAMEWORK_TOML") or (cfg_dir / "jarvis-framework.toml"))
    had = toml.read_text(encoding="utf-8") if toml.exists() else None
    had_fw = fw_toml.read_text(encoding="utf-8") if fw_toml.exists() else None
    saved_fw = R._fw
    import jarvis_framework as FW

    class NoToolsSection:
        """`jarvis-framework.toml` with no `[tools]` section - what the owner's
        PC had, because the switch that writes it had never been used."""

        def load_framework(self):
            return {}

    try:
        # A settings file with no `[tools]` section, found where the modules
        # would find the owner's: in the config folder. Without this the suite's
        # own environment would answer from the repository's shipped template.
        fw_toml.write_text('[meta]\nversion = "1.0"\n', encoding="utf-8")
        FW.reload_framework()
        R._fw = lambda: NoToolsSection()

        # (a) Neither file names a tool. Nothing offered, and the page says so:
        # this empty answer is correct, and it is not the bug.
        if toml.exists():
            toml.unlink()
        got = [t["id"] for t in R.view(ctx(None))["tools"]]
        check("neither file names a tool: the page lists none", got == [], got)

        # (b) The settings file still names nothing, and the inherited
        # config.toml does - the state the owner's PC was in.
        names = ["web_search", "calculator", "not_a_tool"]
        toml.write_text('[tools]\nenabled = ["web_search", "calculator", "not_a_tool"]\n',
                        encoding="utf-8")
        want = AG.offered_tools(AG.enabled_tools_for_turn({"tools": {"enabled": names}}))
        got = [t["id"] for t in R.view(ctx(None))["tools"]]
        check("the settings file names nothing: the inherited list is read, as the turn reads it",
              got == want, (got, want))
        check("...and the answer is not empty, which is what the page used to say "
              "(the grant ask and its stop ride with web search since 2026-11-02)",
              got == ["calculator", "web_search",
                      "approve_web_search_for_conversation",
                      "stop_web_search_approval"], got)

        # (c) A settings file that names tools still wins, and names nothing
        # else: the fallback is a fallback.
        class Names:
            def load_framework(self):
                return {"tools": {"enabled": ["email_check"]}}

        R._fw = lambda: Names()
        got = [t["id"] for t in R.view(ctx(None))["tools"]]
        check("the settings file's own list wins when it names one", got == ["email_check"], got)
    finally:
        R._fw = saved_fw
        if had is None:
            if toml.exists():
                toml.unlink()
        else:
            toml.write_text(had, encoding="utf-8")
        if had_fw is None:
            if fw_toml.exists():
                fw_toml.unlink()
        else:
            fw_toml.write_text(had_fw, encoding="utf-8")
        FW.reload_framework()


class NoSockets:
    def __enter__(self):
        self.tried = []
        self.saved = socket.socket.connect

        def refuse(sock, addr):
            self.tried.append(addr)
            raise OSError("no sockets in this test")
        socket.socket.connect = refuse
        return self

    def __exit__(self, *a):
        socket.socket.connect = self.saved


def t_it_only_reads():
    import jarvis_second_card as SC
    import jarvis_big_model as BM
    called = []
    saved = (SC.lane_for, SC.wake, SC.detect, BM.detect)
    SC.lane_for = lambda *a, **k: called.append("lane_for")
    SC.wake = lambda *a, **k: called.append("wake")
    SC.detect = lambda *a, **k: called.append("detect") or {}
    BM.detect = lambda *a, **k: called.append("bm.detect") or {}
    before = sorted(p.name for p in (_TMP / "config").rglob("*"))
    try:
        with Env(ENV), NoSockets() as ns:
            v = R.view(R.Ctx(enabled=ALL))
            s = R.sentence(v)
    finally:
        SC.lane_for, SC.wake, SC.detect, BM.detect = saved
    after = sorted(p.name for p in (_TMP / "config").rglob("*"))
    check("no socket is opened", not ns.tried, ns.tried)
    check("the second card and the big model are not woken or probed", not called, called)
    check("no file is written", before == after, (before, after))
    check("the default reading (the real settings) works", len(v["rows"]) == len(R.KINDS) and s)


def t_sending_email_is_one_entry():
    r = row(R.view(ctx()), "email_send")
    check("sending email: its own row, not set up without an email account",
          r["state"] == "not_set_up" and "sending" in r["line"])
    env = {"JARVIS_IMAP_HOST": "imap.example.com", "JARVIS_IMAP_USER": "me@example.com",
           "JARVIS_IMAP_PASSWORD": "pw" + "-for-the-test"}
    on = row(R.view(ctx({"send_email"}, env=lambda n: env.get(n, ""))), "email_send")
    check("... and on, through smtp.example.com, when the account is set up and "
          "send_email is offered", on["state"] == "on" and "smtp.example.com" in on["where"]
          and ("pw" + "-for-the-test") not in json.dumps(on), on)
    saved = R.KINDS
    try:
        R.KINDS = tuple((k, (lambda c: R._row("email_send", "Email (sending)", "on",
                                              "smtp.example.com", R.ASK_EVERY, "Sends.")))
                        if k == "email_send" else (k, f) for k, f in saved)
        check("replacing one entry changes that row only",
              row(R.view(ctx()), "email_send")["where"] == "smtp.example.com")
    finally:
        R.KINDS = saved


def t_never_raises():
    saved = R.KINDS
    try:
        R.KINDS = saved + (("broken", lambda c: 1 / 0),)
        v = R.view(ctx())
        check("a row that cannot be read says so, and the rest still show",
              row(v, "broken")["line"].startswith("Could not be read")
              and len(v["rows"]) == len(saved) + 1)
    finally:
        R.KINDS = saved


def t_cloud_lanes_are_the_modules_own():
    """The cloud escalation lane's real state, from the module that owns it.

    This used to read `litellm-proxy.yaml` - the config of a proxy that is not
    installed - and to trust the server's own `_lane_names()`. Since
    2026-10-06 (docs/ACCOUNT-KEYS-DESIGN.md section 5 and part C) a lane is a
    service and a model in jarvis_chatbot_api, so that is what the row asks.
    """
    import jarvis_chatbot_api as A

    saved = R._cloud_lane_status
    try:
        R._cloud_lane_status = lambda: {
            "available": True,
            "lanes": [{"lane": "jarvis-escalate", "pid": "deepseek_api",
                       "model": "deepseek-flash", "host": "api.deepseek.com",
                       "company": "DeepSeek", "ready": True, "why": "", "money": None},
                      {"lane": "jarvis-critic", "pid": "deepseek_api",
                       "model": "deepseek-v4-pro", "host": "api.deepseek.com",
                       "company": "DeepSeek", "ready": True, "why": "", "money": None}],
            "ready": ["jarvis-escalate", "jarvis-critic"]}
        r = row(R.view(ctx(lanes=None)), "cloud_model")
        check("a ready cloud lane names the service it really reaches, and the model",
              r["on"] and r["where"] == "api.deepseek.com"
              and "jarvis-escalate" in r["line"] and "deepseek-flash" in r["line"]
              and "jarvis-critic" in r["line"] and "deepseek-v4-pro" in r["line"], r)
        check("... and says a lane whose limit is reached is not offered at all",
              "is not offered at all" in r["line"], r["line"])
        check("... and never names the proxy file it used to read",
              "litellm" not in json.dumps(r).lower(), r)

        R._cloud_lane_status = lambda: {
            "available": True,
            "lanes": [{"lane": "jarvis-escalate", "pid": "deepseek_api",
                       "model": "deepseek-flash", "host": "api.deepseek.com",
                       "company": "DeepSeek", "ready": False,
                       "why": A.no_limit_words(A.PRESETS["deepseek_api"]), "money": None}],
            "ready": []}
        r = row(R.view(ctx(lanes=None)), "cloud_model")
        check("no lane can be used: not set up, in the module's own words, once",
              r["state"] == "not_set_up" and "No monthly money limit is set for DeepSeek"
              in r["line"] and r["line"].count("No monthly money limit") == 1, r)

        R._cloud_lane_status = lambda: {"available": True, "lanes": [], "ready": []}
        r = row(R.view(ctx(lanes=None)), "cloud_model")
        check("no lane at all: every answer is written on this PC",
              r["state"] == "not_set_up"
              and "every answer is written on this PC" in r["line"], r)

        R._cloud_lane_status = lambda: {"available": False, "lanes": [], "ready": []}
        r = row(R.view(ctx(lanes=None)), "cloud_model")
        check("the module is not on this PC: the same plain 'not set up' line",
              r["state"] == "not_set_up", r)
    finally:
        R._cloud_lane_status = saved
    # A caller that hands in its own lanes still gets exactly what it passed -
    # the seam most of this suite and the contract generator use.
    r = row(R.view(ctx(lanes=["jarvis-escalate"], providers=["deepseek"])), "cloud_model")
    check("a caller's own lanes are still used as given",
          r["on"] and "jarvis-escalate" in r["line"] and r["where"] == "deepseek", r)


class _Sched:
    def mark_command(self, text):
        pass


def t_the_quick_answer():
    said = ("What can you reach?", "what can Atlas access", "Atlas, what do you have access to right now?",
            "what are you connected to", "which services can you access", "show me what you can reach",
            "what has Atlas got access to", "what can you access right now",
            "what can you reach outside this pc", "list what atlas has access to")
    for s in said:
        i = Q.match(s)
        check(f"{s!r} is answered without the model", i is not None and i.name == "reach_list")
    for s in ("what can you reach on the top shelf", "can you reach the shelf", "what can I access",
              "what is access control", "how do I access my email", "what do I have access to",
              "what can you do"):
        i = Q.match(s)
        check(f"{s!r} goes to the model", i is None or i.name != "reach_list")
    with Env(ENV):
        r = Q.answer("what can you reach?", sched=_Sched())
        want = R.sentence()
    check("the answer is the list's own sentence", r is not None and r.reply == want, r and r.reply)
    check("... with no secret in it", not [s for s in SECRETS if s in r.reply])
    check("... and no account name (host names only)", "me@example.com" not in r.reply)
    body = {"messages": [{"role": "user", "content": "what can you reach?",
                          "provenance": "pasted"}]}
    check("pasted text goes to the model", Q.answer_turn(body, sched=_Sched()) is None)
    saved = sys.modules.get("jarvis_reach")
    sys.modules["jarvis_reach"] = None
    try:
        r = Q.answer("what can you reach?", sched=_Sched())
    finally:
        sys.modules["jarvis_reach"] = saved
    check("without jarvis_reach.py it says to run apply-patches.ps1",
          r is not None and r.reply == Q.REACH_MISSING)


def _rehearse():
    order = _stack.order()
    if "reach.patch" not in order:
        return False, "reach.patch is not in apply-patches.ps1's list", ""
    before = order[:order.index("reach.patch")]
    patch = (HERE / "reach.patch").read_text(encoding="utf-8")
    text, log = _stack.stand_in("jarvis_hud.py", before)
    if text is None:
        return False, "; ".join(log), ""
    git = shutil.which("git")
    d = Path(tempfile.mkdtemp(prefix="jarvis-reach-patch-"))
    try:
        (d / "jarvis_hud.py").write_text(text, encoding="utf-8", newline="\n")
        (d / "p.patch").write_text(patch, encoding="utf-8", newline="\n")
        r = subprocess.run([git, "apply", "p.patch"], cwd=d, capture_output=True, text=True)
        if r.returncode != 0:
            return False, r.stderr, ""
        after = (d / "jarvis_hud.py").read_text(encoding="utf-8")
        r = subprocess.run([git, "apply", "-R", "p.patch"], cwd=d, capture_output=True, text=True)
        if r.returncode != 0 or (d / "jarvis_hud.py").read_text(encoding="utf-8") != text:
            return False, "does not reverse cleanly: " + r.stderr, ""
        return True, "", after
    finally:
        shutil.rmtree(d, ignore_errors=True)


class _Handler:
    def __init__(self):
        self.sent = None

    def _send(self, code, out):
        self.sent = (code, out)
        return self.sent


def t_the_patch():
    if not shutil.which("git"):
        return skip("git is not installed")
    ok, why, hud = _rehearse()
    check("reach.patch applies to what the earlier patches wrote, and reverses", ok, why)
    if not ok:
        return
    i = hud.index('        if path == "/api/reach":')
    blk = hud[i:hud.index('        if path == "/api/schedule":', i)]
    check("GET /api/reach checks origin and token", "_origin_ok(self)" in blk
          and "_token_ok(self)" in blk)
    check("... and touches nothing else (the only file it patches is jarvis_hud.py)",
          (HERE / "reach.patch").read_text(encoding="utf-8").count("+++ b/") == 1)
    ns = {}
    exec(compile("def f(self, path, _origin_ok, _token_ok):\n" + blk, "<GET>", "exec"), ns)
    h = _Handler()
    with Env(ENV):
        ns["f"](h, "/api/reach", lambda s: True, lambda s: True)
    check("GET runs and answers the list", h.sent[0] == 200
          and [r["id"] for r in h.sent[1]["rows"]] == [k for k, _ in R.KINDS], h.sent)
    check("... with no secret in it", not [s for s in SECRETS if s in json.dumps(h.sent[1])])
    ns["f"](h, "/api/reach", lambda s: True, lambda s: False)
    check("... 401 without the token", h.sent[0] == 401)
    ns["f"](h, "/api/reach", lambda s: False, lambda s: True)
    check("... 403 from another origin", h.sent[0] == 403)
    saved = sys.modules.get("jarvis_reach")
    sys.modules["jarvis_reach"] = None
    try:
        ns["f"](h, "/api/reach", lambda s: True, lambda s: True)
    finally:
        sys.modules["jarvis_reach"] = saved
    check("... 503 available:false without jarvis_reach.py", h.sent[0] == 503
          and h.sent[1]["available"] is False)
    ps1 = (REPO / "scripts" / "apply-patches.ps1").read_text(encoding="utf-8")
    start = ps1.index("$PATCHES = @(")
    names = [l.strip().strip("'") for l in ps1[start:ps1.index("\n)", start)].splitlines()
             if l.strip().startswith("'")]
    # The one real dependency: its context is web-search's GET block.
    check("apply-patches.ps1 applies reach.patch after web-search.patch",
          names.index("web-search.patch") < names.index("reach.patch"))


def _const(src: str, name: str) -> str:
    """A string constant from JavaScript or Kotlin source, with `+`-joined
    pieces put together."""
    m = re.search(name + r"\s*=\s*((?:\"(?:[^\"\\]|\\.)*\"\s*\+?\s*)+)", src)
    if not m:
        return ""
    return "".join(json.loads(f'"{p}"') for p in re.findall(r"\"((?:[^\"\\]|\\.)*)\"",
                                                             m.group(1))).replace("\\$", "$")


def t_account_secrets_from_credential_manager_show_too():
    """Ease-of-use audit row 15: the IMAP username/password, the private
    calendar link and the Home Assistant token can also live in Windows
    Credential Manager instead of an environment variable. `_env`'s
    DEFAULT (not a test's own override, which every other test here passes)
    must read that fallback too, or "What Atlas can reach" would wrongly
    say "not set up" for an account configured that way. Exercised through
    `jarvis_token_store._STORE_FACTORY`, off Windows, never a real store."""
    import jarvis_token_store as TS

    class _FakeStore:
        def __init__(self, value):
            self.value = value

        def read(self):
            return self.value

    for env_name, cred_target in (
        ("JARVIS_IMAP_USER", "Jarvis Backend/IMAP username"),
        ("JARVIS_IMAP_PASSWORD", "Jarvis Backend/IMAP password"),
        ("JARVIS_CALENDAR_ICS_SECRET_URL", "Jarvis Backend/Calendar iCal link"),
        ("JARVIS_HOME_TOKEN", "Jarvis Backend/Home Assistant token"),
    ):
        saved = os.environ.get(env_name)
        try:
            os.environ.pop(env_name, None)
            # A store for any OTHER target reads empty - proves the target
            # name is the right one, not just "something is set anywhere".
            TS._STORE_FACTORY = lambda target, _want=cred_target: _FakeStore(
                "from-credential-manager" if target == _want else None)
            got = R._env(env_name)
            check(f"{env_name}: R._env falls back to Credential Manager, under its own name",
                  got == "from-credential-manager", got)
        finally:
            TS._STORE_FACTORY = None
            if saved is None:
                os.environ.pop(env_name, None)
            else:
                os.environ[env_name] = saved
    # An unrelated environment variable is never routed through a module -
    # `_env` must still be a plain, direct read for everything else.
    with Env({"JARVIS_CALDAV_URL": FAKE_CALDAV}):
        check("an unrelated variable is read directly, not through a module",
              R._env("JARVIS_CALDAV_URL") == FAKE_CALDAV)


def t_phone_push_needs_an_owner_chosen_destination():
    """Phone notifications go NOWHERE unless the owner chose a place.

    The row used to fall back to `https://ntfy.sh`, a public broker, so an
    owner who set the topic alone - which is all the setup notes ever asked
    for - had every card title posted to a destination he never picked. Rule 1
    says private things stay on this PC, and a place nobody chose is not one
    anybody agreed to. Both settings must now be there, and the row says the
    default is nowhere (2026-10-05, backend/gate-push.patch puts the same
    guard in the gate itself).
    """
    # 1. Neither setting: not set up, and it says why.
    with Env(dict(ENV, JARVIS_NTFY_TOPIC="", JARVIS_NTFY_SERVER="")):
        r = row(R.view(ctx(ALL)), "phone_push")
        check("ntfy: with neither setting the row says nothing is pushed anywhere",
              r["state"] == "not_set_up" and r["where"] == "", r)
        check("... in those words: the default is nowhere",
              "default is NOWHERE" in r["line"], r["line"])
    # 2. A topic alone - the exact case the old default silently completed.
    with Env(dict(ENV, JARVIS_NTFY_TOPIC=FAKE_TOPIC, JARVIS_NTFY_SERVER="")):
        v = R.view(ctx(ALL))
        r = row(v, "phone_push")
        check("CONTROL: a topic on its own is still nowhere (the old fallback "
              "would have made this 'on' at ntfy.sh)",
              r["state"] == "not_set_up" and r["where"] == "", r)
        check("... and the topic itself is still never shown", FAKE_TOPIC not in json.dumps(v))
    # 3. A server alone is the same: nothing is sent without a channel.
    with Env(dict(ENV, JARVIS_NTFY_TOPIC="", JARVIS_NTFY_SERVER="https://ntfy.example")):
        check("a server on its own is nowhere as well: a server is not a channel",
              row(R.view(ctx(ALL)), "phone_push")["state"] == "not_set_up")
    # 4. Both, set by the owner: on, the host only, never the topic.
    with Env(dict(ENV, JARVIS_NTFY_TOPIC=FAKE_TOPIC,
                  JARVIS_NTFY_SERVER="https://ntfy.example")):
        r = row(R.view(ctx(ALL)), "phone_push")
        check("both set: the row is on and names the server's host only",
              r["state"] == "on" and r["where"] == "ntfy.example", r)
        check("... still never the topic", FAKE_TOPIC not in json.dumps(r))
    # 5. CONTROL ON THE CODE: the old public fallback cannot come back. The
    #    expression, not the words - the docstring above names the broker on
    #    purpose, so that a reader learns what the default used to be.
    src = (REPO / "backend" / "jarvis_reach.py").read_text(encoding="utf-8")
    check("REJECTED: the old `or \"https://ntfy.sh\"` fallback is gone from the code",
          'or "https://ntfy.sh"' not in src,
          [ln.strip() for ln in src.splitlines() if 'or "https://ntfy.sh"' in ln])


def t_the_enforcement_pair_is_honest():
    """F2 (security audit, 18 October): "available" must never read as "on".

    The answer carries BOTH flags, from the same file the gate reads, and the
    one sentence is chosen from the pair: available+wired says on, available
    alone says NOT WIRED, off says off. A caller may hand the pair
    (`Ctx.enforcement`) so this is proved without touching the owner's file."""
    def ctx(flags):
        return R.Ctx(
            enabled=set(), tier=lambda a: "ask", env=lambda n: "",
            lanes=[], providers=[], search={"provider": None, "searxng_url": "",
                                            "ask_every_time": False, "why": ""},
            key_saved=lambda p: False, enforcement=flags)

    on = R.view(ctx({"available": True, "wired": True}))["enforcement"]
    check("available AND wired reads as ON, and says so",
          on["available"] is True and on["wired"] is True and "ON:" in on["line"], on)
    half = R.view(ctx({"available": True, "wired": False}))["enforcement"]
    check("available WITHOUT the wiring is NOT on: the sentence says NOT WIRED",
          half["available"] is True and half["wired"] is False
          and "AVAILABLE but NOT WIRED" in half["line"], half)
    check("... and it never claims tool calls are being checked",
          "tool calls go through" not in half["line"], half["line"])
    off = R.view(ctx({"available": False, "wired": True}))["enforcement"]
    check("available false reads as OFF, whatever the wiring says",
          off["available"] is False and "OFF" in off["line"], off)
    check("the pair is on every real answer, not only this test's",
          all(isinstance(v.get("enforcement"), dict)
              and "line" in v["enforcement"] for v in
              (R.view(ctx({"available": True, "wired": True})),
               R.view(ctx({"available": False, "wired": False})))))
    check("... and it carries booleans, never the file's contents",
          set(half) == {"available", "wired", "line"}
          and isinstance(half["available"], bool) and isinstance(half["wired"], bool), half)


def t_what_can_go_out():
    o = R.view(ctx())["outbound"]
    rows = [r for g in o["groups"] for r in g["rows"]]
    keys = {"name", "to", "sends", "why", "asks", "offline", "lockdown"}
    check("what can go out: every way out has every line filled in",
          len(rows) > 20 and all(set(r) == keys and all(r.values()) for r in rows))
    check("... and each has its own name", len({r["name"] for r in rows}) == len(rows))
    said = json.dumps(o).lower()
    check("... and it never promises that nothing else leaves",
          "stays on this pc" not in said and "nothing leaves" not in said)
    check("... and it says no exact words are kept",
          any("no list of the exact words" in n for n in o["notes"]))
    by = {r["name"]: r for r in rows}
    find = by['"Find me an app"']
    check("... Find me an app: the line says it asks on a card, under Lockdown too",
          "card" in find["asks"] and find["lockdown"] == "Asks", find)
    for name in ("Google Calendar and Tasks, reading",
                 "First download of a missing memory-search or voice-check model"):
        check(f"... {name}: the line says Lockdown stops it",
              by[name]["lockdown"] == "Stops it", by[name])
    free = by["Free cloud when the PC is off (off as shipped)"]
    check("... the phone's free cloud: the card shows it all and names every company",
          "every word sent" in free["sends"] and "every company" in free["sends"]
          and "160" not in free["sends"], free)
    check("... OpenRouter: the note says every request asks it to keep nothing",
          any("Every OpenRouter request" in n for n in o["notes"])
          and "without asking openrouter" not in said)


def t_both_apps_say_the_same_words():
    js = (REPO / "jarvis-desktop" / "src" / "reach.js").read_text(encoding="utf-8")
    kt = (REPO / "jarvis-client" / "app" / "src" / "main" / "java" / "com" / "jarvis" /
          "client" / "net" / "Reach.kt").read_text(encoding="utf-8")
    for name, want in (("TITLE", R.TITLE), ("DETAIL", R.DETAIL), ("MISSING", R.MISSING),
                       ("TOOLS_TITLE", R.TOOLS_TITLE), ("TOOLS_NONE", R.TOOLS_NONE),
                       ("EVERYTHING_ELSE", R.EVERYTHING_ELSE)):
        check(f"desktop {name} is the PC's words", _const(js, name) == want, _const(js, name))
        check(f"phone {name} is the PC's words", _const(kt, name) == want, _const(kt, name))


def t_both_apps_read_the_current_contract():
    # The same shape as test_asks_first.py's: nothing else ran this
    # producer's --check automatically (quality audit 2026-09-27).
    r = subprocess.run([sys.executable, str(REPO / "tools" / "gen_reach_cases.py"),
                        "--check"], capture_output=True, text=True, timeout=120,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    check("reach-cases.json (desktop and phone) is what the backend says today "
          "(python3 tools/gen_reach_cases.py)", r.returncode == 0, r.stdout + r.stderr)


def t_read_web_page_row():
    """The owner's request of 2026-10-05: a page he hands over, read out loud
    (jarvis_readpage.py, JARVIS-API section 115). A new way out of this PC, so
    the project's own rule - "a new way out is ONE entry here" - holds it to a
    row, and the row has to be honest about the one step that is his."""
    r = row(R.view(ctx(enabled=("read_web_page",), tiers={"read_web_page": "ask"})),
            "read_web_page")
    check("Read one web page: on, asks every time, and says only the address is sent",
          r["state"] == "on" and r["asks"] == R.ASK_EVERY
          and "Only the address is sent" in r["line"]
          and "outside text" in r["line"], repr(r))
    r = row(R.view(ctx(enabled=("read_web_page",), tiers={"read_web_page": "never"})),
            "read_web_page")
    check("Read one web page: blocked when the settings say never",
          r["state"] == "blocked" and r["asks"] == R.ASK_NEVER, repr(r))
    # The state the owner is actually in today: the tool is off until he
    # switches it on. Since 2026-11-04 an app may switch it on, so the row
    # names that switch - and never the old "add it to [tools].enabled by
    # hand", which is no longer the door.
    r = row(R.view(ctx()), "read_web_page")
    check("Read one web page: off, and the row names the app switch that turns it on",
          r["state"] == "off"
          and "What asks first" in r["line"] and "approval card" in r["line"]
          and "add " not in r["line"].lower(), repr(r))
    row(R.view(ctx(enabled=("read_web_page",))), "read_web_page")
    check("Read one web page: since 2026-11-04 an app MAY switch it on",
          R._tool_switchable("read_web_page"))
    # The one Tier C tool whose own switch decides it still says so.
    check("run_data_script: no switch in this page, and the row names its own switch",
          not R._tool_switchable("run_data_script")
          and "Data sandbox" in R._off_line("run_data_script"),
          R._off_line("run_data_script"))
    check("an unknown name has no switch and says adding it would offer nothing",
          not R._tool_switchable("plugin_scan")
          and "would not offer anything" in R._off_line("plugin_scan"),
          R._off_line("plugin_scan"))


def t_the_spoken_answer_names_the_tools_the_api_holds():
    """THE REACH ANSWER SAYS THE TOOL BLOCK ITS API HOLDS (2026-11-04).

    `view()` has always carried "Tools the AI model is offered"; `sentence()`
    dropped it, so the one place that knows which tools are on could not be
    asked about them (self-awareness audit gap 10). This holds the two forms
    together: every tool name the API holds is in the spoken answer, the count
    agrees, the empty case says so, and the chat door says the same sentence.
    """
    v = R.view(ctx(ALL))
    s = R.sentence(v)
    names = [t["name"] for t in v["tools"]]
    check("the API holds the tool block", len(names) > 0, str(len(names)))
    check("the spoken answer names every tool the API holds",
          all(n in s for n in names), str([n for n in names if n not in s]))
    check("the spoken answer names the same COUNT the API holds",
          f"({len(names)})" in s, s)
    check("the block's own title is used", R.TOOLS_TITLE in s)
    empty = dict(v, tools=[])
    check("with no tools, the spoken answer says so in the API's own words",
          R.TOOLS_NONE in R.sentence(empty)
          and R.TOOLS_TITLE not in R.sentence(empty))
    # THE CHAT DOOR AND THE API AGREE: "what can you reach" answers this very
    # sentence, tool names included. The default read is the live settings, so
    # its own tool block is what the chat answer must carry.
    with Env(ENV):
        r = Q.answer("what can you reach?", sched=_Sched())
        live_names = [t["name"] for t in R.view()["tools"]]
    check("the chat answer is the same sentence as the API's spoken form",
          r is not None and r.reply == R.sentence(), r and r.reply)
    check("... and it carries the live tool names too",
          bool(live_names) and r is not None
          and all(n in r.reply for n in live_names),
          str([n for n in live_names if r is None or n not in r.reply]))


if __name__ == "__main__":
    for fn in (t_rows_and_order, t_read_web_page_row, t_youtube_row, t_chatbot_row,
               t_chatbot_api_row, t_no_secret_anywhere,
               t_phone_push_needs_an_owner_chosen_destination,
               t_asks_follows_the_rules,
               t_tools_are_the_tool_loops_own_list,
               t_the_tool_list_reads_the_same_fallback_the_turn_does,
               t_it_only_reads, t_sending_email_is_one_entry,
               t_what_can_go_out, t_never_raises, t_cloud_lanes_are_the_modules_own, t_the_quick_answer,
               t_the_patch, t_account_secrets_from_credential_manager_show_too,
               t_both_apps_say_the_same_words, t_both_apps_read_the_current_contract,
               t_the_enforcement_pair_is_honest,
               t_the_spoken_answer_names_the_tools_the_api_holds):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
