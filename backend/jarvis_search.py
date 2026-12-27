"""jarvis_search.py - web search, with a choice of six providers.

NEW MODULE, shipped whole. jarvis_agent.py offers it to the model as the
tool `web_search` (only when `[tools].enabled` names it), web-search.patch
serves its settings to both apps (GET /api/search, POST /api/search/settings
and /api/search/test), and jarvis_quick.py answers "which search should I
use?" from the words below, without the model.

THE OWNER'S DECISIONS (2026-09-25, CLAUDE.md "Decided 2026-09-25")
  - Six providers, SearXNG the default:
      searxng     a search program on this PC, in Docker, at
                  http://127.0.0.1:8888 unless the owner points it at another
                  of their own machines (this PC, the home network,
                  Tailscale or NordVPN Meshnet - jarvis_local_http's rule);
      duckduckgo  the `ddgs` Python library, DuckDuckGo ONLY
                  (backend="duckduckgo"). ddgs's own default, "auto", asks
                  Bing, Google, Brave, Yandex and others, which is not what
                  the owner chose - and if a future ddgs dropped its
                  DuckDuckGo engine, ddgs itself would quietly fall back to
                  "auto", so this module checks the engine is there first
                  and refuses if it is not;
      exa         POST https://api.exa.ai/search with the owner's key
                  (header x-api-key; body {"query", "numResults", "contents":
                  {"highlights": true}} - read from the official exa-py
                  2.22.2 source, which sends exactly these);
      tavily      https://api.tavily.com/search with the owner's key;
      brave       GET https://api.search.brave.com/res/v1/web/search with
                  the owner's key (header X-Subscription-Token). Removed
                  and added back the same day (the owner, 2026-09-25): it
                  needs a payment card, which Brave charges past the free
                  monthly credit, and its "why" line says so plainly;
      deepseek    POST https://api.deepseek.com/v1/tools/search with the
                  owner's key (Authorization: Bearer <key>; body {"query",
                  "count", "need_content": false}). DeepSeek's own search
                  service, added 2026-10-23 as an OPT-IN sixth provider; the
                  request and answer shapes are from its Search API guide
                  (api-docs.deepseek.com/guides/search). Its `ori_question`
                  and `localization` fields are deliberately not sent: one is
                  conversation context and the other an address.
    Whoogle is left out, and LEFT_OUT says why.
  - Each provider has a short "why use this one" line (WHY), served from the
    PC so both apps show the same words, and used for "which search should I
    use?" (explain()).
  - NO SILENT FALLBACK. If the chosen provider is down - SearXNG not
    running, its JSON output off (403), no key, a key refused, the month's
    allowance used up, rate-limited - the answer says so plainly and offers
    to switch ("SearXNG isn't running on this PC. Switch web search to
    DuckDuckGo?"). A search is never quietly sent to a different provider.
  - When a search asks first: see jarvis_agent.py, WEB_SEARCH_*. By default
    only when private things could slip in; "Ask before every web search"
    (ask_every_time here) makes it ask every time. Turning that ON is
    immediate; turning it OFF is one approval card (ACTION_ASK_LESS), like
    the other settings that loosen something.

THE PERMISSION MODEL (docs/ARCHITECTURE.md section 3)
    plan(query)       works out what would be sent and to whom. Opens NO
                      socket. A plan with a `problem` sends nothing.
    describe(plan)    the card: the EXACT search words, the service they go
                      to, whether a key goes with them, and what saying no
                      costs.
    run(plan, approved=True)   sends it. `approved` has no default of True.

RULE 1 - email, files, credentials and memory stay on this PC. Two guards:
  - a search whose words look like a password or key (jarvis_router's
    looks_like_a_secret, and jarvis_scrub.find_secret, which also knows the
    secrets this PC holds by value) is REFUSED at plan() time, with the
    kind of secret named and never the value;
  - after Jarvis has read email, files, notes or other outside text, when
    the search words repeat a saved fact, or when a sensitive saved fact was
    used, the search waits for a card that shows its exact words
    (jarvis_agent.py; repeated_facts below).

RULE 3 - the Exa, Tavily, Brave and DeepSeek keys. Kept in Windows Credential Manager
(KEY_TARGETS, the same store and format as the pairing token -
jarvis_token_store.WindowsStore), put there on the PC only: the desktop's
Settings -> Web search, or `py -3 jarvis_search.py key tavily` (it asks for
the key without showing it). Never typed into the phone: sending a key over
the link to the PC would send it somewhere other than its one service. A key
is read fresh for each search, handed to jarvis_scrub.register_secret so the
log scrubber hides it by value, sent only to its own service's fixed https
address, never with a redirect (_RefuseRedirect), and never logged, printed,
put in a plan, a card, an error or an answer. Its name is not an environment
variable, so it cannot reach a child program (jarvis_child_env).

WHAT GOES OVER THE NETWORK, AND HOW
  - SearXNG: jarvis_local_http's opener - NO proxy, ever (it is on this PC
    or the owner's own network; a proxy is another machine).
  - Exa, Tavily, Brave and DeepSeek: https only, to a fixed address. The system proxy, if
    the PC has one, is used as for every other https call here
    (jarvis_local_http.opener_for): a proxy sees only scrambled traffic and
    the host name, never the key or the words.
  - DuckDuckGo: ddgs makes its own connections (its `primp` client). Jarvis
    passes it no proxy; ddgs reads DDGS_PROXY by itself if that is set.
    Whether primp also uses the Windows system proxy is NOT checked here.
  - Every response is read up to MAX_BODY bytes; a longer one is refused.
    Every request has a TIMEOUT. Redirects are refused.
  - THE EGRESS GATE (2026-11-16): every keyed search asks
    `jarvis_egress_gate.check_egress` about the exact address it is about to
    open, BEFORE the key is resolved or the socket opens. A refusal sends
    nothing and comes back as the state `egress_blocked` in the gate's own
    words. The standing cloud switch and Lockdown decide, and so does the
    monthly money cap for the service the address belongs to - so a provider
    with no cap on this PC (today Tavily, Exa and Brave; SearXNG is on this PC
    and DeepSeek Search has the DeepSeek API's cap) is refused until it has
    one. The local SearXNG search does not go through the gate.
  - SearXNG gets ONE bounded preflight before the search itself (2026-10-18):
    one request to its own address with PREFLIGHT_TIMEOUT (1 s). A container
    that is not there - or a Docker proxy that accepts the port and then
    says nothing on a cold morning - is reported with the SAME "SearXNG
    isn't running on this PC" words in about a second, not after the
    15-second request timeout, so a dead local search never holds a model
    turn. A healthy SearXNG answers the preflight in milliseconds and the
    real search keeps its full TIMEOUT. `readiness()` still opens no socket:
    its contract is to say what is known without asking, and this is the
    asking step.

RESULTS ARE OUTSIDE TEXT. At most MAX_RESULTS, each {title, url, snippet},
cut to fixed lengths, tags and control characters taken out. jarvis_agent
labels them as data, checks them for planted instructions, and the turn -
and the rest of the conversation - counts as having read outside text, the
same as a web page.

Standard library only; `ddgs` is optional (requirements.txt). Opens nothing
on import.
"""
from __future__ import annotations

import html
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
import uuid as _uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Optional

# --------------------------------------------------------------------------
#   The providers, and the words both apps show
# --------------------------------------------------------------------------

PROVIDERS = ("searxng", "duckduckgo", "exa", "tavily", "brave", "deepseek")
DEFAULT_PROVIDER = "searxng"
DEFAULT_SEARXNG_URL = "http://127.0.0.1:8888"

LABEL = {
    "searxng": "SearXNG (on this PC)",
    "duckduckgo": "DuckDuckGo",
    "exa": "Exa",
    "tavily": "Tavily",
    "brave": "Brave Search",
    "deepseek": "DeepSeek web search (needs a key)",
}

#: How a provider is named INSIDE a sentence, where its list label is too long:
#: "DeepSeek web search (needs a key)" is the words of the choice on screen,
#: and "DeepSeek Search" is how a sentence names it ("No DeepSeek Search key
#: is saved on this PC"). Providers not here use their LABEL unchanged.
NAMES = {"deepseek": "DeepSeek Search"}


def name(provider: Optional[str]) -> str:
    """A provider's name inside a sentence. Never quotes a key."""
    return NAMES.get(provider or "", LABEL.get(provider or "", "no search"))

#: "Why use this one" - one or two plain sentences each. Both apps show
#: these words, read from GET /api/search; test_web_search.py checks the
#: desktop's and the phone's own copies (for an older PC) say the same.
WHY = {
    "searxng": (
        "Free, no key and no account: a search program that runs on this PC in "
        "Docker and asks several search engines for you, without their cookies "
        "or trackers. Those engines still see your internet address, and it "
        "needs Docker plus one setting (JSON) switched on."),
    "duckduckgo": (
        "Free, no key, and only one Python package to install (ddgs). It reads "
        "DuckDuckGo's public pages because there is no official way in, so it "
        "can be slowed down or stop working when DuckDuckGo changes, and "
        "DuckDuckGo still sees your internet address."),
    "exa": (
        "Finds pages by meaning, not just matching words, and returns the useful "
        "passages of each page, with about $10 of free credit a month (roughly "
        "1,400 searches) and no payment card. Needs a free account and a key, and "
        "Exa sees what you search, tied to your key."),
    "tavily": (
        "Made for AI assistants: short, clean results, with 1,000 free credits "
        "a month (a basic search uses one). Needs a free account and a key, and "
        "Tavily sees what you search, tied to your key."),
    "brave": (
        "Brave's own independent index, with about $5 of free credit each month "
        "(roughly 1,000 searches). Needs an account, a payment card that is charged "
        "if you go past the free credit, and a key, and Brave sees what you search, "
        "tied to your key."),
    "deepseek": (
        "DeepSeek's own search service: results written for AI assistants, at $0.75 "
        "for 1,000 searches - a search that finds nothing is not charged. Needs an "
        "account with some credit on it and a key, and DeepSeek sees what you search, "
        "tied to your key."),
}

#: Why SearXNG is the default - for "why SearXNG?".
DEFAULT_WHY = ("SearXNG is the default because it costs nothing, needs no key or "
               "account, and runs on this PC, so no single search company keeps a "
               "record of your searches.")

#: Left out on purpose, with the reason - shown under the six in both apps.
LEFT_OUT = [
    {"id": "whoogle", "label": "Whoogle",
     "why": ("Not offered: its own README says it no longer returns results, since "
             "Google blocked searching without JavaScript in 2025.")},
]

NEEDS_KEY = frozenset({"exa", "tavily", "brave", "deepseek"})

#: Where each provider's words go, for the card. A fixed https address for
#: the two with keys - the key is sent there and nowhere else.
EXA_URL = "https://api.exa.ai/search"
TAVILY_URL = "https://api.tavily.com/search"
BRAVE_URL = "https://api.search.brave.com/res/v1/web/search"
DEEPSEEK_URL = "https://api.deepseek.com/v1/tools/search"
#: DeepSeek's guide gives the query as 1 to 128 Unicode characters; the
#: module's own MAX_QUERY_CHARS (300) is wider, so DeepSeek gets its own bound
#: and a longer search is refused before anything is sent.
DEEPSEEK_QUERY_CHARS = 128
DDG_HOST = "html.duckduckgo.com"

#: The Exa, Tavily, Brave and DeepSeek keys, in Windows Credential Manager. The
#: desktop writes them under the same names (jarvis-desktop/src-tauri/src/
#: token_store.rs, SEARCH_KEY_TARGETS - test_web_search.py checks the text).
KEY_TARGETS = {
    "exa": "Jarvis Backend/Exa key",
    "tavily": "Jarvis Backend/Tavily key",
    "brave": "Jarvis Backend/Brave Search key",
    "deepseek": "Jarvis Backend/DeepSeek Search key",
}

#: Where each key is made - for the apps and backend/README.md.
KEY_WHERE = {
    "exa": "https://dashboard.exa.ai (sign up, then API Keys)",
    "tavily": "https://app.tavily.com (sign in, then API Keys)",
    "brave": "https://api-dashboard.search.brave.com (sign up, add a card, then API Keys)",
    "deepseek": "https://platform.deepseek.com/api_keys (sign in, then API keys)",
}

KEY_ENTRY = ("Keys are entered on the PC only - in the desktop app's Settings, Web "
             "search, or with one line in PowerShell (backend/README.md). The phone "
             "never asks for one: sending a key to the PC would send it somewhere "
             "other than its own service.")

MAX_RESULTS = 5
TITLE_CHARS = 150
SNIPPET_CHARS = 300
URL_CHARS = 500
MAX_QUERY_CHARS = 300
MAX_BODY = 1_000_000          # bytes read from one answer, at most
TIMEOUT = 15.0                # seconds for one request
#: SearXNG only (2026-10-18): the bound on the ONE preflight that asks its
#: address whether anything is there, before the real search is sent. Docker
#: Desktop after a reboot can accept the port and then answer nothing, and
#: without this the wait is TIMEOUT (15 s) inside a model turn. A healthy
#: SearXNG answers in milliseconds, so the search below keeps its own budget.
PREFLIGHT_TIMEOUT = 1.0
DDG_GAP = 1.1                 # seconds between two DuckDuckGo searches, at least

#: The one harmless search "Test search" sends.
TEST_QUERY = "wikipedia"

#: The approval card for turning "Ask before every web search" OFF.
ACTION_ASK_LESS = "stop_asking_before_every_web_search"

#: The gate action a search is asked under, when it asks (jarvis_agent.py).
ACTION_SEARCH = "search_the_web"

#: The gate action for turning web search back ON after the owner switched it
#: off (settings audit 2026-09-30). OFF is instant, like every narrowing.
ACTION_ENABLE = "web_search_enable"

#: The on/off switch itself. Web search ships ON (the owner, 2026-09-25).
ENABLED_LABEL = "Web search"
ENABLED_DETAIL = (
    "On (the default): Jarvis may search the web when it needs to, with the "
    "search you chose below. Off: Jarvis searches nothing and the AI model is not "
    "offered the search at all. Turning it off is immediate; turning it back on "
    "asks you with an approval card.")
OFF_SAID = ("Web search is switched off, so nothing was searched. Turn it on in "
            "Settings, Web search (a card asks you first), or say \"turn on web search\".")

ASK_EVERY_TIME_LABEL = "Ask before every web search"
ASK_EVERY_TIME_DETAIL = (
    "Off (the default): Jarvis asks first only when private things could slip "
    "into a search - after it has read your email, files, notes or other outside "
    "text, when the search words repeat something you told it, or when it used a "
    "sensitive saved fact - and shows you the exact search words. On: it asks "
    "before every search. Turning this on is immediate; turning it off asks you "
    "with an approval card.")

#: The problem codes a search or a test can end in. The apps show `said`;
#: the code is for them to pick an icon or a button.
STATES = ("works", "not_running", "json_off", "key_missing", "key_refused",
          "quota_used", "rate_limited", "not_installed", "no_results", "timeout",
          "not_allowed", "blocked", "failed", "secret", "settings_damaged", "empty",
          "turned_off", "egress_blocked")


# --------------------------------------------------------------------------
#   Settings: <config folder>/web-search.json
# --------------------------------------------------------------------------

def _config_dir() -> Path:
    """The same folder the rest of the backend uses, found the same way."""
    fw = sys.modules.get("jarvis_framework")
    if fw is None:
        try:
            import jarvis_framework as fw  # type: ignore
        except Exception:
            fw = None
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def settings_path() -> Path:
    return _config_dir() / "web-search.json"


_SETTINGS_LOCK = threading.Lock()

_DAMAGED = ("the web search settings file is damaged, so Jarvis does not know which "
            "search you chose and searches nothing. Choose a search again in Settings, "
            "Web search, to rewrite it")


def settings() -> dict:
    """{"provider", "searxng_url", "ask_every_time", "enabled", "why"}.

    No file: the owner's defaults (SearXNG on this PC, asking only when
    private things could slip in). A damaged file fails CLOSED, both ways:
    no provider at all (a search is never sent to one the owner did not
    choose) and "ask every time" on."""
    try:
        raw = settings_path().read_text(encoding="utf-8")
    except FileNotFoundError:
        return {"provider": DEFAULT_PROVIDER, "searxng_url": DEFAULT_SEARXNG_URL,
                "ask_every_time": False, "enabled": True, "archive": True,
                "read_pages": True, "town": _town(), "near_me": False, "why": ""}
    except OSError as exc:
        return {"provider": None, "searxng_url": DEFAULT_SEARXNG_URL,
                "ask_every_time": True, "enabled": True, "archive": False, "read_pages": False,
                "town": _town(), "near_me": False, "why": f"the web search settings file could not be read "
                       f"({type(exc).__name__}), so Jarvis searches nothing"}
    try:
        doc = json.loads(raw)
        if not isinstance(doc, dict):
            raise ValueError
    except Exception:
        return {"provider": None, "searxng_url": DEFAULT_SEARXNG_URL,
                "ask_every_time": True, "enabled": True, "archive": False, "read_pages": False,
                "town": _town(), "near_me": False, "why": _DAMAGED}
    provider = doc.get("provider", DEFAULT_PROVIDER)
    url = doc.get("searxng_url", DEFAULT_SEARXNG_URL)
    ask = doc.get("ask_every_time", False)
    enabled = doc.get("enabled", True)
    why = ""
    if provider not in PROVIDERS:
        provider, why = None, _DAMAGED
    if not isinstance(url, str) or searxng_url_problem(url):
        url, why = DEFAULT_SEARXNG_URL, why or _DAMAGED
        if provider == "searxng":
            provider = None
    if not isinstance(ask, bool):
        ask, why = True, why or _DAMAGED
    if not isinstance(enabled, bool):
        # Fails closed: a switch nobody can read is treated as off.
        enabled, why = False, why or _DAMAGED
    # The web-archive switch (jarvis_webarchive.py) lives in the same file.
    archive = doc.get("archive", True)
    if not isinstance(archive, bool):
        archive, why = False, why or _DAMAGED
    # Opening the top result pages (read_top below) has its own switch here.
    read_pages = doc.get("read_pages", True)
    if not isinstance(read_pages, bool):
        read_pages, why = False, why or _DAMAGED
    # Whether "near me" searches use the town. A file from before 2026-12-27
    # kept a town of its own instead, and having one meant yes.
    near_me = doc.get("near_me")
    if not isinstance(near_me, bool):
        near_me = bool(clean_town(doc.get("town", ""))[0])
    return {"provider": provider, "searxng_url": url, "ask_every_time": ask,
            "enabled": enabled, "archive": archive, "read_pages": read_pages,
            "town": _town(), "near_me": near_me, "why": why}


def _town() -> str:
    """The one town Atlas has, "" for none (jarvis_sky.py keeps it)."""
    try:
        import jarvis_sky
        return str(jarvis_sky.load().get("town") or "")
    except Exception:
        return ""


def old_town() -> str:
    """The town this file kept for itself before 2026-12-27, or ""."""
    try:
        doc = json.loads(settings_path().read_text(encoding="utf-8"))
        return clean_town(doc.get("town", ""))[0]
    except Exception:
        return ""


def drop_old_town(*, forgotten: bool = False) -> None:
    """The town was changed: take the old copy out of this file. `forgotten`
    also turns "near me" off. Writes nothing when there is nothing to change."""
    if old_town() or (forgotten and settings()["near_me"]):
        _save(**({"near_me": False} if forgotten else {}))


def _save(**changes) -> dict:
    # The old copy of the town goes only once jarvis_sky.py holds it.
    old = old_town()
    if old:
        try:
            import jarvis_sky
            if jarvis_sky.adopt_town():
                old = ""
        except Exception:
            pass
    with _SETTINGS_LOCK:
        cur = settings()
        # A damaged file's provider stays unknown (null) until the owner
        # chooses one: changing another setting must not quietly pick one.
        new = {"provider": cur["provider"],
               "searxng_url": cur["searxng_url"],
               "ask_every_time": cur["ask_every_time"],
               "enabled": cur["enabled"],
               "archive": cur["archive"],
               "read_pages": cur["read_pages"],
               "near_me": cur["near_me"]}
        if old:
            new["town"] = old
        new.update(changes)
        new["changed"] = time.time()
        p = settings_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(new), encoding="utf-8")
        os.replace(tmp, p)
    return settings()


def searxng_url_problem(url: str) -> str:
    """"" when `url` is an address SearXNG may be reached at, else why not.

    Only this PC or the owner's own networks (jarvis_local_http's rule for
    plain http://, applied here to https:// too): SearXNG is the owner's own
    program, and a search program somewhere on the internet is not the
    choice the owner made. Judged by spelling alone - nothing is looked up.
    No user name or password in it, no query and no fragment."""
    url = str(url or "").strip()
    if not url:
        return "the address is empty"
    if len(url) > 200:
        return "the address is too long"
    if any(ord(c) < 33 or c in "\"'<>\\`" for c in url):
        return "the address has a space or a character an address cannot have"
    try:
        parts = urllib.parse.urlsplit(url)
        port = parts.port   # raises ValueError for a bad port
    except ValueError:
        return "the address cannot be read"
    if parts.scheme.lower() not in ("http", "https"):
        return "the address must start with http:// or https://"
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        return "the address must not hold a user name or password"
    if parts.query or parts.fragment:
        return "the address must not have a ? or # part"
    del port
    try:
        import jarvis_local_http as LH
    except Exception:
        return "jarvis_local_http.py is missing, so the address cannot be checked"
    host = parts.hostname or ""
    if not (LH._own_network(host) and LH._own_network(LH._dialled_host(url))):
        return (f"{host or 'that address'} is not this PC or one of your own networks "
                f"(your home network, Tailscale or NordVPN Meshnet). SearXNG runs on your "
                f"own machine; Jarvis does not send searches to a SearXNG on the internet")
    return ""


# --------------------------------------------------------------------------
#   The keys (rule 3) - Windows Credential Manager only
# --------------------------------------------------------------------------

#: Tests replace this with a factory of fake stores: target -> store with
#: read() / write(value) / delete().
_STORE_FACTORY: Optional[Callable[[str], object]] = None


def _store(provider: str):
    target = KEY_TARGETS[provider]
    if _STORE_FACTORY is not None:
        return _STORE_FACTORY(target)
    import jarvis_token_store as T
    return T.WindowsStore(target)


_KEY_RE = re.compile(r"^[\x21-\x7e]{8,200}$")


def key_problem(value) -> str:
    """"" for something that can be a key, else why not. Never quotes it."""
    if not isinstance(value, str):
        return "the key must be text"
    v = value.strip()
    if not v:
        return "the key is empty"
    if not _KEY_RE.match(v):
        return ("the key must be 8 to 200 plain characters with no spaces - check that "
                "the whole key was copied, and nothing else")
    return ""


def _key(provider: str) -> str:
    """The saved key, or "". Registered with the log scrubber so it is hidden
    by value wherever it might appear. Never logged or returned to an app."""
    if provider not in KEY_TARGETS:
        return ""
    try:
        value = (_store(provider).read() or "").strip()
    except Exception:
        return ""
    if key_problem(value):
        return ""
    try:
        import jarvis_scrub
        jarvis_scrub.register_secret(value)
    except Exception:
        pass
    return value


def key_saved(provider: str) -> Optional[bool]:
    """True / False, or None when Credential Manager cannot be asked."""
    if provider not in KEY_TARGETS:
        return None
    try:
        value = (_store(provider).read() or "").strip()
    except Exception:
        return None
    return bool(value) and not key_problem(value)


def save_key(provider: str, value: str) -> dict:
    """Save a key in Credential Manager. For the owner's own command line
    (`py -3 jarvis_search.py key tavily`); there is NO route for it - the
    desktop writes Credential Manager itself, and the phone never sends one."""
    if provider not in KEY_TARGETS:
        return {"ok": False, "error": "only Exa, Tavily, Brave Search and DeepSeek use a key"}
    why = key_problem(value)
    if why:
        return {"ok": False, "error": why}
    try:
        store = _store(provider)
        store.write(value.strip())
        back = (store.read() or "").strip()
    except Exception as exc:
        # The exception's name only: some carry the value they were given.
        return {"ok": False, "error": f"Credential Manager refused ({type(exc).__name__})"}
    if back != value.strip():
        return {"ok": False, "error": "the key read back from Credential Manager did not match"}
    return {"ok": True, "said": f"Saved your {name(provider)} key in Windows Credential "
                                f"Manager, as \"{KEY_TARGETS[provider]}\"."}


def forget_key(provider: str) -> dict:
    if provider not in KEY_TARGETS:
        return {"ok": False, "error": "only Exa, Tavily, Brave Search and DeepSeek use a key"}
    try:
        _store(provider).delete()
    except Exception as exc:
        return {"ok": False, "error": f"Credential Manager refused ({type(exc).__name__})"}
    return {"ok": True, "said": f"Removed your {name(provider)} key from this PC."}


# --------------------------------------------------------------------------
#   Is the provider ready? (no socket)
# --------------------------------------------------------------------------

def _ddgs_installed() -> bool:
    try:
        import importlib.util
        return importlib.util.find_spec("ddgs") is not None
    except Exception:
        return False


PIP_LINE = "py -3 -m pip install ddgs"

#: Which other provider to OFFER when one is down - offered, never used.
_OFFER = {"searxng": "duckduckgo", "duckduckgo": "searxng",
          "exa": "searxng", "tavily": "searxng", "brave": "searxng",
          "deepseek": "searxng"}


def offer_line(provider: Optional[str]) -> str:
    if provider is None:
        # No provider in use (asked for one that is left out): the two that
        # need no key, and no account.
        return (f"Switch web search to {LABEL['searxng']} or {LABEL['duckduckgo']}? Say "
                f"\"use SearXNG for web search\" or \"use DuckDuckGo for web search\", or "
                f"choose one in Settings, Web search.")
    other = _OFFER.get(provider or "", DEFAULT_PROVIDER)
    return (f"Switch web search to {LABEL[other]}? Say \"use {_SAY[other]} for web "
            f"search\", or choose it in Settings, Web search.")


_SAY = {"searxng": "SearXNG", "duckduckgo": "DuckDuckGo", "exa": "Exa", "tavily": "Tavily",
        "brave": "Brave", "deepseek": "DeepSeek Search"}


def readiness(provider: Optional[str], s: Optional[dict] = None) -> tuple:
    """(state, said) worked out WITHOUT a socket: ("", "") when nothing
    stands in the way yet (SearXNG running or not is only known by asking)."""
    s = s or settings()
    if provider is None:
        return "settings_damaged", s.get("why") or _DAMAGED
    if provider == "searxng":
        why = searxng_url_problem(s.get("searxng_url") or "")
        if why:
            return "not_allowed", f"The SearXNG address cannot be used: {why}."
        return "", ""
    if provider == "duckduckgo":
        if not _ddgs_installed():
            return "not_installed", (
                "The DuckDuckGo search needs the ddgs package, which is not installed "
                f"on this PC. Install it with one line in PowerShell: {PIP_LINE}")
        return "", ""
    if not _key(provider):
        return "key_missing", (
            f"No {name(provider)} key is saved on this PC. Add it in the desktop app's "
            f"Settings, Web search (get one at {KEY_WHERE[provider]}).")
    return "", ""


# --------------------------------------------------------------------------
#   The last LIVE test of a provider (D8, the live campaign of 2026-10-25)
# --------------------------------------------------------------------------
#
# D8's evidence: GET /api/search said DuckDuckGo was ready - because the
# `ddgs` package imports - and the owner switched to it. The test search then
# came back `no_results`, and the Settings picture STILL said ready, so the
# only way to learn that it did not work was to lose a search.
#
# "Ready" was standing for "installed". It now also stands for what the last
# real test said, and the record carries WHEN it said it, so the picture can
# say "ready" about something that answered and "the last test sent back no
# results (20:16 today)" about something that did not.
#
# `readiness()` ITSELF IS UNCHANGED, and stays socket-free, because `plan()`
# uses it to decide whether anything may be SENT: an old failed test must not
# stop the owner searching with a provider they chose. This record is for the
# Settings picture (`display_readiness` below) and for the switch (`handle_
# settings` tests the new provider before making it the one in use).
#
# THE FILE holds no search words and no key: a provider id, whether it worked,
# its state word, how many results came back, and a timestamp.

def last_test_path() -> Path:
    """Where the last live test of each provider is kept: beside the
    settings file, and small enough to read on every /api/search."""
    return _config_dir() / "web-search-tests.json"


_TESTS_LOCK = threading.Lock()
_LAST_TEST: dict = {}
_LAST_TEST_LOADED = [False]

#: A test older than this is still shown, but says its age ("at 20:16 today").
#: Nothing is thrown away: an old answer is evidence, and the words carry it.
_TEST_STATES = {
    "works": "it worked",
    "no_results": "it sent back no results",
    "rate_limited": "it was limiting searches from this PC",
    "timeout": "it did not answer in time",
    "failed": "it failed",
    "not_installed": "the ddgs package is not installed",
    "key_missing": "no key is saved on this PC",
    "turned_off": "web search is switched off",
    "egress_blocked": "the egress gate refused it, so nothing was sent",
}


def _load_last_tests() -> dict:
    with _TESTS_LOCK:
        if _LAST_TEST_LOADED[0]:
            return dict(_LAST_TEST)
        _LAST_TEST_LOADED[0] = True
        try:
            doc = json.loads(last_test_path().read_text(encoding="utf-8"))
        except Exception:
            doc = {}
        if isinstance(doc, dict):
            for pid, rec in doc.items():
                if pid in PROVIDERS and isinstance(rec, dict) and isinstance(rec.get("at"), (int, float)):
                    _LAST_TEST[pid] = {"ok": bool(rec.get("ok")), "state": str(rec.get("state") or ""),
                                       "results": rec.get("results"), "at": float(rec["at"])}
        return dict(_LAST_TEST)


def _save_last_tests() -> None:
    with _TESTS_LOCK:
        out = {pid: dict(rec) for pid, rec in _LAST_TEST.items()}
    try:
        p = last_test_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(out), encoding="utf-8")
        os.replace(tmp, p)
    except Exception:
        pass


def last_test(provider: Optional[str]) -> Optional[dict]:
    """What the last LIVE test of `provider` said, or None (never tested)."""
    if provider not in PROVIDERS:
        return None
    rec = _load_last_tests().get(provider)
    return dict(rec) if rec else None


def record_test(provider: Optional[str], ok: bool, state: str = "",
                results: Optional[int] = None, *, at: Optional[float] = None) -> dict:
    """Keep what a live test of `provider` said, and when. Never a word of a
    search, never a key: a state and a time."""
    if provider not in PROVIDERS:
        return {}
    rec = {"ok": bool(ok), "state": str(state or ("works" if ok else "failed")),
           "results": results, "at": float(at if at is not None else time.time())}
    with _TESTS_LOCK:
        _LAST_TEST_LOADED[0] = True
        _LAST_TEST[str(provider)] = rec
    _save_last_tests()
    return dict(rec)


def forget_last_tests(provider: Optional[str] = None) -> None:
    """Drop the record for one provider, or for all of them."""
    with _TESTS_LOCK:
        _LAST_TEST_LOADED[0] = True
        if provider is None:
            _LAST_TEST.clear()
        else:
            _LAST_TEST.pop(str(provider), None)
    _save_last_tests()


def _tested_when(at: float, now: Optional[float] = None) -> str:
    """When a test ran, in plain words: "a moment ago", "at 20:16 today",
    "at 20:16 yesterday", "on Friday 24 October"."""
    now = time.time() if now is None else now
    age = max(0.0, now - at)
    if age < 90:
        return "a moment ago"
    lt, nt = time.localtime(at), time.localtime(now)
    clock = f"{lt.tm_hour:02d}:{lt.tm_min:02d}"
    if (lt.tm_year, lt.tm_yday) == (nt.tm_year, nt.tm_yday):
        return f"at {clock} today"
    if (lt.tm_year, lt.tm_yday) == (nt.tm_year, nt.tm_yday - 1):
        return f"at {clock} yesterday"
    days = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
    months = ("January", "February", "March", "April", "May", "June", "July", "August",
              "September", "October", "November", "December")
    return f"on {days[lt.tm_wday]} {lt.tm_mday} {months[lt.tm_mon - 1]}"


def display_readiness(provider: Optional[str], s: Optional[dict] = None) -> tuple:
    """(state, said) for the SETTINGS picture: `readiness()` plus what the last
    LIVE test said. `ready` in GET /api/search is `not state`, so this is what
    makes "ready" mean "it answered" rather than "the package is installed".

    Three cases, and only the first two change anything:
      * a real blocker (not installed, no key, a bad SearXNG address) - as it
        always was;
      * DuckDuckGo with NO live test - "untested", said plainly: it is the one
        provider whose readiness was purely "the package imports", and D8 is
        what that cost;
      * a last test that FAILED - "at_risk", with the state and the time, and
        the same offer to switch back.
    A provider whose last test worked, or a keyed provider never tested (its
    key check is a real check), keeps the old empty answer: ready.
    """
    state, said = readiness(provider, s)
    if state:
        return state, said
    rec = last_test(provider)
    if rec is None:
        if provider == "duckduckgo":
            return "untested", (
                "Installed, but not tested on this PC yet, and DuckDuckGo sometimes sends "
                f"back nothing at all. Press Test to check it before choosing it.")
        return "", ""
    if rec.get("ok"):
        return "", ""
    why = _TEST_STATES.get(str(rec.get("state") or ""), "it did not work")
    offer = offer_line(provider)
    return "at_risk", (
        f"The last test of {name(provider)} {_tested_when(rec['at'])} did not work: {why}. "
        f"{offer}")



    query: str
    provider: Optional[str]
    label: str
    host: str
    keyed: bool
    problem: str = ""        # non-empty: nothing will be sent, and this says why
    state: str = ""          # the problem's code (STATES)
    offer: str = ""
    searxng_url: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


# --------------------------------------------------------------------------
#   The plan - built locally, read by a person, sends nothing
# --------------------------------------------------------------------------

# --------------------------------------------------------------------------
#   Does this question need the live web? (no model, no socket)
# --------------------------------------------------------------------------
#
# The field test of 2026-12-22: "what time does costco close on Christmas eve"
# was guessed, "find me a good deal on a 1tb ssd" looked in the owner's files,
# and "whats new with android this week" read the calendar - because web search
# was only offered when the words "web", "online", "latest" or "news" appeared.
# jarvis_agent now offers the tool on every question; this says which questions
# should also be told, in so many words, to use it.

#: The owner's own things: a question about these is not a web question.
_OWN_THINGS = re.compile(
    r"\b(?:my|our)\s+(?:\w+\s+){0,2}(?:calendar|schedule|meetings?|appointments?|"
    r"reminders?|timers?|alarms?|to-?do|list|notes?|files?|documents?|folders?|"
    r"e-?mails?|inbox|messages?|memory|goals?|projects?|repo\w*|code|settings)\b"
    r"|\bdid i\b|\bwhat did i\b|\bremind me\b|\bremember\b", re.I)

_FRESH = tuple(re.compile(rx, re.I) for rx in (
    # opening hours, open or closed on a day
    r"\bwhat time (?:does|do|is|will)\b.*\b(?:open|close|closing|start|kick ?off|air)",
    r"\b(?:opening|closing|store|holiday|business) hours\b",
    r"\b(?:is|are|will)\b.{0,40}\b(?:open|closed)\b.{0,30}\b(?:today|tonight|tomorrow|"
    r"christmas|thanksgiving|easter|new year|sunday|monday|holiday|now|late)\b",
    # shopping and prices
    r"\b(?:deals?|discounts?|on sale|sale on|cheapest|in stock)\b",
    r"\bhow much (?:is|are|does|do|would|will)\b(?!.*\b(?:i|we) (?:owe|have|spent|paid)\b)",
    r"\b(?:price|prices|cost) (?:of|for)\b|\b(?:best|good|top)\b.{0,30}\b(?:buy|for the money|under \$?\d)",
    r"\bwhere (?:can|do) (?:i|we) (?:buy|get|order)\b",
    r"\b(?:near me|nearby|closest|nearest)\b",
    # news, scores, releases, what is current
    r"\b(?:news|headlines|latest|newest|recent(?:ly)?|breaking)\b",
    r"\bwhat(?:'?s| is| has)? (?:new|happening|going on)\b",
    r"\bwho (?:won|is winning|leads)\b|\b(?:score|standings|box office)\b",
    r"\bwhen (?:is|does|will|did)\b.{0,60}\b(?:come out|release|released|launch|start|air|drop)\b",
    r"\b(?:is|are|has|have)\b.{0,40}\b(?:out yet|come out|been released|still alive)\b",
    r"\b(?:release|announce[ds]?|launched?)\b.{0,20}\b(?:new|anything|yet)\b|\bdid\b.{0,30}\brelease\b",
    r"\bweather\b|\bforecast\b|\b(?:will|is) it (?:rain|snow)\b",
    r"\b(?:right now|these days|this (?:week|month|year)|today'?s)\b.{0,40}\b(?:price|rate|news|score|deal)",
    r"\b(?:stock price|exchange rate|gas price|price of gas)\b",
    # asked to look
    r"\b(?:search|google|look (?:it |that |this )?up|look online|check online|find out online)\b",
))


#: A request to find something to buy. Field test of 2026-12-23: "find me a
#: well reviewed charger on Amazon" searched the owner's files and then asked
#: them to search Amazon themselves.
_SHOPPING = tuple(re.compile(rx, re.I) for rx in (
    r"\b(?:find|get|want|need|recommend|suggest|looking for|shop(?:ping)? for|search for|compare)\b"
    r".{0,100}\b(?:on|from|at) (?:amazon|ebay|walmart|best ?buy|newegg|aliexpress)\b",
    r"\b(?:well|highly|best|top)[- ](?:reviewed|rated)\b",
    r"\bwhich\b.{0,60}\b(?:best|good) reviews\b",
    r"\b(?:recommend|suggest)\b.{0,60}\b\d+(?:\.\d+)? ?(?:w|gb|tb|mah|hz|inch(?:es)?)\b",
    r"\b(?:recommend|suggest|find)\b.{0,60}\bto buy\b",
))


def wants_shopping(text) -> bool:
    """True when the owner is asking for something to buy. Never about their
    own files, orders in their mail or memory."""
    t = " ".join(str(text or "").replace("\u2019", "'").split())
    if not t or _OWN_THINGS.search(t):
        return False
    return any(rx.search(t) for rx in _SHOPPING)


#: A sum is for the calculator, though it may open with "how much is".
_SUM = re.compile(r"\d\s*(?:divided by|times|plus|minus|multiplied by|percent of|"
                  r"% of|[x*/+]\s*\d)", re.I)


def wants_fresh(text) -> bool:
    """True when the owner's words plainly need current information from the
    web. Deliberately says False about their own calendar, notes, files, mail
    and memory. Used only to nudge the model and to keep look-alike tools out
    of the way; web search is offered either way, so a miss costs nothing more
    than before."""
    t = " ".join(str(text or "").replace("\u2019", "'").split())
    if not t or _OWN_THINGS.search(t) or _SUM.search(t):
        return False
    return any(rx.search(t) for rx in _FRESH) or wants_shopping(t)


_NEWSY = re.compile(
    r"\b(?:news|headlines|latest|breaking|today|tonight|yesterday|last night|this week|"
    r"who won|score|happening|announce[ds]?|released?)\b", re.I)


def for_chat(p: "Plan", asked: str = "") -> "Plan":
    """Mark a plan as one search for a chat answer. `asked` is the owner's own
    question, so "latest" still counts when the model dropped it from the words."""
    p.chat = True
    p.news = bool(_NEWSY.search(p.query or "") or _NEWSY.search(asked or ""))
    return p


@dataclass
class Plan:
    query: str
    provider: Optional[str]
    label: str
    host: str
    keyed: bool
    problem: str = ""        # non-empty: nothing will be sent, and this says why
    state: str = ""          # the problem's code (STATES)
    offer: str = ""
    searxng_url: str = ""
    #: A search made for a chat answer (not a watch or a report): the results
    #: carry their site and date, no site takes more than two places, and a
    #: question about something recent asks SearXNG's news search first.
    chat: bool = False
    news: bool = False
    #: Filled in by the search itself (SearXNG only): short answers it offered,
    #: and a sentence when engines failed and little came back.
    facts: Optional[list] = None
    thin: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


def clean_query(query) -> str:
    q = str(query or "")
    q = "".join(ch if ch.isprintable() else " " for ch in q)
    return " ".join(q.split())


def _secret_in(text: str) -> str:
    """The KIND of secret in `text`, or "". Never the value. Both detectors
    this project has: jarvis_router's shapes, and jarvis_scrub's (which also
    knows the secrets this PC holds by value - the pairing token, a saved
    key). When neither can be loaded, that is said as a refusal: the words
    cannot be checked, so they are not sent."""
    found, checked = "", False
    try:
        import jarvis_router
        checked = True
        hit = jarvis_router.looks_like_a_secret(text)
        if hit:
            # The kind only - its masked excerpt is still part of the value.
            found = str(hit).split(" (", 1)[0]
    except Exception:
        pass
    if not found:
        try:
            import jarvis_scrub
            checked = True
            hit = jarvis_scrub.find_secret(text)
            if hit:
                found = str(hit)
        except Exception:
            pass
    if not checked:
        return "unchecked"
    return found


def plan(query, *, s: Optional[dict] = None) -> Plan:
    """What would be sent, and to whom. Opens no socket."""
    s = s or settings()
    provider = s.get("provider")
    q = clean_query(query)
    host = ""
    if provider == "searxng":
        host = urllib.parse.urlsplit(s.get("searxng_url") or DEFAULT_SEARXNG_URL).netloc
    elif provider == "duckduckgo":
        host = DDG_HOST
    elif provider == "exa":
        host = urllib.parse.urlsplit(EXA_URL).netloc
    elif provider == "tavily":
        host = urllib.parse.urlsplit(TAVILY_URL).netloc
    elif provider == "brave":
        host = urllib.parse.urlsplit(BRAVE_URL).netloc
    elif provider == "deepseek":
        host = urllib.parse.urlsplit(DEEPSEEK_URL).netloc
    p = Plan(query=q, provider=provider, label=LABEL.get(provider or "", "no search"),
             host=host, keyed=provider in NEEDS_KEY,
             searxng_url=(s.get("searxng_url") or "") if provider == "searxng" else "")
    if s.get("enabled", True) is not True:
        # Read at use time, from the file: every path that searches (the chat
        # tool, "tell me when", the tests' direct calls) plans here first.
        p.state, p.problem = "turned_off", OFF_SAID
        return p
    if not q:
        p.state, p.problem = "empty", "There were no search words, so nothing was searched."
        return p
    if len(q) > MAX_QUERY_CHARS:
        p.state, p.problem = "empty", (
            f"Those search words are longer than {MAX_QUERY_CHARS} characters. Search with "
            f"fewer, shorter words. Nothing was sent.")
        return p
    if provider == "deepseek" and len(q) > DEEPSEEK_QUERY_CHARS:
        p.state, p.problem = "empty", (
            f"DeepSeek takes search words up to {DEEPSEEK_QUERY_CHARS} characters, and those "
            f"are longer. Search with fewer, shorter words. Nothing was sent.")
        return p
    kind = _secret_in(q)
    if kind == "unchecked":
        p.state, p.problem = "secret", (
            "Refused: Jarvis could not check the search words for passwords or keys on "
            "this PC (jarvis_router.py and jarvis_scrub.py are both missing), and a search "
            "sends its words to the internet. Nothing was sent.")
        return p
    if kind:
        p.state, p.problem = "secret", (
            f"Refused: the search words look like they hold {kind}, and a search sends its "
            f"words to the internet. Passwords and keys stay on this PC. Nothing was sent. "
            f"Search again without it.")
        return p
    state, said = readiness(provider, s)
    if state:
        p.state, p.problem = state, said
        p.offer = offer_line(provider) if state not in ("settings_damaged",) else ""
    return p


def describe(p: Plan) -> str:
    """The card text. The search words in full - never summarised."""
    if p.problem:
        return p.problem
    lines = [f"Search the web with {name(p.provider)} for:", "", f"    “{p.query}”", ""]
    if p.provider == "searxng":
        lines.append(f"What leaves this PC: these search words, and nothing else, to your "
                     f"SearXNG at {p.searxng_url}, which asks several search engines for "
                     f"you. Those engines see the words and your internet address.")
    elif p.provider == "duckduckgo":
        lines.append(f"What leaves this PC: these search words, and nothing else, to "
                     f"DuckDuckGo ({p.host}). DuckDuckGo sees them and your internet address.")
    else:
        lines.append(f"What leaves this PC: these search words, to {name(p.provider)} "
                     f"({p.host}), with your {name(p.provider)} key - so "
                     f"{name(p.provider)} knows the search is yours. The key goes to "
                     f"{p.host} only.")
    lines += ["", f"What comes back - up to {MAX_RESULTS} results, each a title, a link and "
                  f"a short snippet - is read as outside text, like a web page.",
              "", "If you say no: nothing is searched, and Jarvis answers from what it "
                  "already knows."]
    return "\n".join(lines)


# --------------------------------------------------------------------------
#   Do the search words repeat a saved fact? (no model, no socket)
# --------------------------------------------------------------------------
#
# The owner's decision of 2026-09-25, after the creativity audit: a search
# asks first because of saved memories only when the search words would
# REPEAT a saved fact, or a sensitive fact was used - no longer whenever any
# fact (a pinned one, a recalled one) was part of the question. jarvis_agent
# decides the card; the comparison lives here, beside the search it is about.
#
# How, in plain words: every fact that was in this turn's context is cut
# into its distinctive pieces - words that are not everyday words, numbers
# of three digits or more (not years), and the names and nicknames the
# names layer has for the people and things it mentions. A piece counts only
# when the owner has NOT said it themselves in this conversation: "vegan
# restaurants in Leeds" typed by the owner is their own words, while "Leeds"
# appearing in the search after "any good vegan places near me?" came from
# the saved fact. Any such piece in the search words, and the search asks.
#
# The honest limit: a REWORDED fact is not caught ("vegetarian" in a fact,
# "meat-free" in a search). Sensitive facts ask whatever the words say, so
# health, money, other people and the rest are covered by that.

#: Everyday words, never a sign that a fact is being repeated. Checked on the
#: word as written and on its simple singular (_stem).
_EVERYDAY = frozenset("""
a about above after again against all almost also always am among an and any are
aren around as at away back be because been before being below best better between
big both but by came can cannot come could couldn did didn do does doesn doing don
done down during each early either else even ever every few for from full further
get gets getting give go goes going gone good got great had has hasn have having he
her here hers herself him himself his how however i if in into is isn it its itself
just keep kind last late later least less let like liked likes little ll long lot
lots made make makes many may me might more most much must my myself near need
needs never new next no nor not now of off often old on once one only onto or other
others our ours out over own per quite rather re really right same see seen shall
she should shouldn since so some something sometimes soon still such sure take than
that the their theirs them then there these they thing things think this those
though through to today together tomorrow too top toward under until up upon us use
used uses using usually ve very via want wanted wants was wasn way we well went were
weren what when where whether which while who whom whose why will with within
without won would wouldn yes yet yesterday you your yours yourself
owner owners user users jarvis told tell said says say know knows known remember
called named name names call lives live living lived works work working worked job
love loves loved prefer prefers preferred favourite favorite enjoy enjoys hate hates
currently recently sometimes day days week weeks weekend month months year years time
times morning evening night tonight am pm first second third two three four five six
seven eight nine ten hundred thousand
find search look looking show list info information about guide help how tips ideas
review reviews price prices cheap buy online open opening hours near nearby latest
news weather local best top free
""".split())

_TOKEN = re.compile(r"[^\W_]+", re.UNICODE)
_NUMBER_RUN = re.compile(r"\d(?:[\d \t().\-/]*\d)?")
_YEAR = re.compile(r"^(?:19|20)\d\d$")

#: At most this many names or nicknames are taken from the names layer for
#: one fact; at most this many facts are looked at. Bounded, like every read.
_NAMES_PER_FACT = 40
_MAX_FACTS_CHECKED = 60


def _fold(text) -> str:
    """Lower case, accents off: "Zoë" and "zoe" are the same word here."""
    import unicodedata
    t = unicodedata.normalize("NFKD", str(text or "")).casefold()
    return "".join(c for c in t if not unicodedata.combining(c))


def _stem(word: str) -> str:
    """A very simple singular: "cafes" -> "cafe", "parties" -> "party"."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _everyday(word: str) -> bool:
    return word in _EVERYDAY or _stem(word) in _EVERYDAY


def _numbers(text: str) -> list:
    """(as written, digits only) for each number of 3+ digits that is not a
    year. "07700 900123" is one number; "14 Elm Street" has none."""
    out = []
    for m in _NUMBER_RUN.finditer(str(text or "")):
        digits = re.sub(r"\D", "", m.group(0))
        if len(digits) >= 3 and not _YEAR.match(digits):
            out.append((m.group(0).strip(), digits))
    return out


def _fact_words(fact: str) -> set:
    """The distinctive words of one fact, as simple singulars."""
    out = set()
    for m in _TOKEN.finditer(str(fact or "")):
        raw = m.group(0)
        w = _fold(raw)
        if w.isdigit() or _everyday(w):
            continue            # numbers are compared whole (_numbers)
        # Three letters or more; two only for a name written with a capital
        # ("Jo", "Ed") - never a shouted word ("UK", "OK").
        if len(w) >= 3 or (len(w) == 2 and raw[:1].isupper() and raw[1:].islower()):
            out.add(_stem(w))
    return out


def _same_word(a: str, b: str) -> bool:
    """Two simple singulars that are the same word: equal, or one a longer
    form of the other when both are five letters or more ("vegetarian",
    "vegetarianism")."""
    if a == b:
        return True
    return min(len(a), len(b)) >= 5 and (a.startswith(b) or b.startswith(a))


def _phrase_in(folded_text: str, folded_phrase: str) -> bool:
    return bool(folded_phrase) and re.search(
        r"(?<!\w)" + re.escape(folded_phrase) + r"(?!\w)", folded_text) is not None


def repeated_facts(query, facts, *, owner_words: str = "", names=None) -> list:
    """Which saved facts the search words repeat: [{"index", "fact", "words"}],
    `words` the pieces of the SEARCH WORDS that match (never more of the
    fact than the search itself holds). `facts` are the facts in this turn's
    context, `owner_words` everything the owner typed or said in this
    conversation, `names` {fact index: [names and nicknames]} from the names
    layer (names_for_facts). No model, no socket."""
    q = str(query or "")
    q_fold = _fold(q)
    q_tokens = [(m.group(0), _stem(_fold(m.group(0)))) for m in _TOKEN.finditer(q)]
    q_numbers = _numbers(q)
    own_fold = _fold(owner_words)
    own_words = {_stem(_fold(m.group(0))) for m in _TOKEN.finditer(owner_words or "")}
    own_digits = [d for _, d in _numbers(owner_words)]
    out = []
    for i, fact in enumerate(list(facts or [])[:_MAX_FACTS_CHECKED]):
        found: list = []

        def add(piece: str) -> None:
            if piece and piece.lower() not in (f.lower() for f in found):
                found.append(piece)

        # A fact word the owner used themselves (or a longer or shorter form
        # of it) is their own words, not the fact's.
        words = {w for w in _fact_words(fact)
                 if not any(_same_word(w, o) for o in own_words)}
        for surface, qs in q_tokens:
            if qs.isdigit() or _everyday(qs):
                continue
            if any(_same_word(qs, fw) for fw in words):
                add(surface)
        for surface, qd in q_numbers:
            for _, fd in _numbers(fact):
                if any(fd in od for od in own_digits):
                    continue        # the owner said this whole number themselves
                if fd in qd or (len(qd) >= 4 and qd in fd):
                    add(surface)
                    break
        for phrase in list((names or {}).get(i) or [])[:_NAMES_PER_FACT]:
            p = _fold(phrase).strip()
            if not p or all(_everyday(t) for t in _TOKEN.findall(p)):
                continue
            if _phrase_in(own_fold, p):
                continue            # the owner used this name themselves
            if _phrase_in(q_fold, p):
                add(str(phrase).strip())
        if found:
            out.append({"index": i, "fact": str(fact), "words": found})
    return out


def names_for_facts(facts) -> dict:
    """{fact index: [names, other names and nicknames]} from the names layer
    (jarvis_memory's entities: "Priya", also "Pri", alias "sister"), for each
    fact that mentions one of the entity's names. Read on this PC only;
    anything that goes wrong gives {} - the fact's own words are still
    checked."""
    try:
        import jarvis_memory
        st = jarvis_memory.store()
        try:
            # topics="all": only compares names, never shown to a model.
            view = st.entities_view(limit=500, topics="all")
        except TypeError:                # a memory from before topic controls
            view = st.entities_view(limit=500)
        ents = view.get("entities") if isinstance(view, dict) else None
    except Exception:
        return {}
    folded = [_fold(f) for f in list(facts or [])[:_MAX_FACTS_CHECKED]]
    out: dict = {}
    for e in ents or []:
        if not isinstance(e, dict):
            continue
        own = [n for n in [e.get("name")] + list(e.get("also") or [])
               if isinstance(n, str) and n.strip()]
        extra = [a for a in e.get("aliases") or [] if isinstance(a, str) and a.strip()]
        for i, ff in enumerate(folded):
            if any(_phrase_in(ff, _fold(n).strip()) for n in own):
                bucket = out.setdefault(i, [])
                for n in own + extra:
                    if n not in bucket and len(bucket) < _NAMES_PER_FACT:
                        bucket.append(n)
    return out


def fact_topic(text) -> str:
    """"" or the sensitive topic of one saved fact in plain words ("health",
    "another person") - jarvis_sensitive's patterns, no model. Fails closed:
    when the check cannot run, the fact counts as sensitive."""
    try:
        import jarvis_sensitive
        # fact_topic: the patterns, and - when they find nothing - the topic
        # the fact was SAVED with (the memory review of 2026-09-27, B13).
        check = getattr(jarvis_sensitive, "fact_topic", jarvis_sensitive.topic)
        return str(check(str(text or "")) or "")
    except Exception:
        return "a topic Jarvis could not check"


# --------------------------------------------------------------------------
#   Sending - only with a plan a person (or the owner's own question) allowed
# --------------------------------------------------------------------------

class _RefuseRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect is refused, never followed: urllib copies every header -
    the key included - onto the redirect target, cross-host too, and a
    search answer has no business redirecting (jarvis_research's reason)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code,
                                     "refused to follow a redirect", headers, fp)


class SearchError(Exception):
    def __init__(self, state: str, said: str):
        super().__init__(said)
        self.state = state
        self.said = said


def _read_capped(resp) -> bytes:
    body = resp.read(MAX_BODY + 1)
    if len(body) > MAX_BODY:
        raise SearchError("failed", "The search answer was larger than Jarvis reads "
                                    f"({MAX_BODY // 1000} KB), so it was not used.")
    return body


def _http(req: urllib.request.Request, *, local: bool) -> tuple:
    """(status, body bytes). HTTP errors come back as their status, with
    their body (capped); a connection that fails raises."""
    import jarvis_local_http as LH
    op = (LH.opener(_RefuseRedirect) if local
          else LH.opener_for(req.full_url, _RefuseRedirect))
    try:
        with op.open(req, timeout=TIMEOUT) as r:
            return r.status, _read_capped(r)
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read(4096) if exc.fp is not None else b""
        except Exception:
            body = b""
        return exc.code, body


#: Tests replace this: (Request, local) -> (status, body bytes).
_HTTP: Optional[Callable] = None

#: The vault handle for each keyed provider (jarvis_vault.py, the owner's brief
#: feat/blind-credential-vault). The header is BUILT with this handle - one
#: fixed name per provider, mapped to the ONE host that provider's key
#: authenticates against - and `_send` puts the real value in exactly once, at
#: the moment of use, for that host only. So the key is not in the header dict
#: while the request is being assembled, not in the plan, not in the card, not
#: in the audit line and not in an error: the name is.
VAULT_HANDLES = {
    "exa": ("exa", "api.exa.ai"),
    "tavily": ("tavily", "api.tavily.com"),
    "brave": ("brave", "api.search.brave.com"),
    "deepseek": ("deepseek", "api.deepseek.com"),
}


def _host_of(req) -> str:
    try:
        return (urllib.parse.urlsplit(req.full_url).hostname or "").lower()
    except Exception:
        return ""


def _vault():
    """The vault module, or None - an older backend without it searches exactly
    as it did before."""
    try:
        import jarvis_vault
        return jarvis_vault
    except Exception:
        return None


def _vault_handle(provider: str, key: str) -> str:
    """What goes in the header: the vault's handle when the vault holds a value
    for this provider, else the key itself, unchanged.

    Falling back to the plain key is deliberate. A vault that is empty (every
    installation today) must not break web search, and the key is still read
    from the same Credential Manager entry it always was. What changes is only
    the case where the owner put the key in the vault: then the header carries
    a name and `_send` substitutes the value at the point of use."""
    pair = VAULT_HANDLES.get(provider)
    if not pair or not key:
        return key
    name, _host = pair
    try:
        import jarvis_vault
        if jarvis_vault.get(name):
            return jarvis_vault.handle(name)
    except Exception:
        pass
    return key


def _egress_refusal(req) -> str:
    """The egress gate's sentence when this request must not leave, else "".

    THE ONE QUESTION BEFORE THE SOCKET OPENS (2026-11-16): may these words
    leave this PC? `jarvis_egress_gate.check_egress` answers with a Decision,
    asked about the exact address the socket is about to open. `local_only` is
    not passed (so it stays False): a web search is not email, files,
    credentials or stored memory, and rule 1 does not apply to it. The standing
    cloud switch and Lockdown still decide, and so does the monthly cap for the
    service the address belongs to - a keyed provider with no cap on this PC is
    refused, exactly like any other address whose cost cannot be read. A gate
    that cannot even be loaded is itself a refusal: nothing is sent when the
    check cannot run.
    """
    try:
        import jarvis_egress_gate as gate
        decision = gate.check_egress("jarvis_search", req.full_url, req.data or b"",
                                     "web_search")
    except Exception:
        return ("Nothing was sent: Jarvis could not check whether this search may leave "
                "this PC, so it kept it on this PC.")
    return "" if decision.allowed else decision.words


def _send(req, *, local: bool, service_host: str = ""):
    """The ONE line that sends. The real value of any vault handle in the
    request's headers is put in here and nowhere else, and only for the host
    the request is going to (jarvis_vault.resolve's own rule).

    `service_host` is the host the PROVIDER's key belongs to, and it is what a
    request is checked against. For all three keyed providers it is the same as
    the address actually dialled - the test suite is the only caller that
    points those addresses at a local server on 127.0.0.1, and passing the
    provider's own host there keeps the check about the provider rather than
    about where the suite put its server.

    Read and written through jarvis_vault's own header view, because urllib
    keeps its headers in TWO dicts and `Request.add_unredirected_header` writes
    to the one `Request.headers` does not show - so a substitution done any
    other way can read back the handle and look as if it worked.

    The egress gate is asked FIRST, before any credential is resolved or any
    socket opens: a refused search raises `SearchError("egress_blocked", ...)`
    carrying the gate's own sentence, and the key is never even put into the
    header. `local=True` is the SearXNG search on this PC, which the gate never
    needs to see.
    """
    if not local:
        why = _egress_refusal(req)
        if why:
            raise SearchError("egress_blocked", why)
    v = _vault()
    if v is not None:
        try:
            host = service_host or _host_of(req)
            view = v.headers_of(req)
            for field, value in list(view.items()):
                if isinstance(value, str) and "{{vault:" in value:
                    real = v.resolve(value, host=host)
                    if real != value:
                        view.set(field, real)
        except Exception:
            # Nothing substituted is better than a half-substituted request: the
            # handle travels and the service refuses it, which the caller already
            # reports as a key problem.
            pass
    return (_HTTP or _http)(req, local=local)


def _json(body: bytes, who: str):
    try:
        return json.loads(body.decode("utf-8", "replace"))
    except ValueError:
        raise SearchError("failed", f"{who} answered, but not with search results Jarvis "
                                    f"can read.") from None


_TAG = re.compile(r"<[^>]{0,200}>")

def _clean_return(body) -> bytes:
    """Bytes on the way back from a provider that was sent a key.

    A service that echoes the credential it was given - an error page, a
    debug dump, a "your key is ..." line - must not have that credential
    travel on into a tool result, an event payload or a log line. Two layers,
    in this order: jarvis_vault.redact puts the values THIS turn handed out
    back behind their handles, then the project's own scrubber
    (jarvis_scrub, ARCHITECTURE.md section 3's one log-scrubber) catches
    anything else that looks like a credential. Falls back to the body
    unchanged when the vault is not here, which is the state every
    installation was in before it.

    THE WHOLE BODY, and this is what the caller PARSES. It used to stop at a
    `_SCRUB_CHARS` (100,000) cap, and the caller then parsed that shortened
    text: a valid answer only a little larger than the cap was cut mid-JSON and
    came back to the owner as "Exa answered, but not with search results Jarvis
    can read". Measured 2026-10-15: a 101,656-byte answer with its results last
    raised; the whole body parses to them. A cap can never redact the part it
    did not read either, so the cost of covering every byte that is parsed is
    one pass of the scrubber over one reply - a bounded, one-off cost on the
    request in front of the owner, against a credential reaching a tool result
    through the part that was skipped."""
    if not body:
        return body
    v = _vault()
    if v is None:
        return body
    try:
        text = body if isinstance(body, str) else body.decode("utf-8", "replace")
        cleaned = v.redact(text)
        return cleaned.encode("utf-8") if isinstance(body, bytes) else cleaned
    except Exception:
        return body


def _clean(text, limit: int) -> str:
    t = html.unescape(_TAG.sub("", str(text or "")))
    t = "".join(ch if ch.isprintable() else " " for ch in t)
    t = " ".join(t.split())
    return t if len(t) <= limit else t[:limit - 1].rstrip() + "…"


_DATE = re.compile(r"^(\d{4}-\d{2}-\d{2})")


def site_of(url: str) -> str:
    """"https://www.example.com/a" -> "example.com": what a person calls it."""
    try:
        host = (urllib.parse.urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""
    return host[4:] if host.startswith("www.") else host


def per_site(results: list, keep: int = 2) -> list:
    """At most `keep` results from one site, in order, and never the same page
    twice: five links to one site are one source, not five."""
    out, seen, count = [], set(), {}
    for r in results:
        key = r["url"].split("#")[0].rstrip("/").lower()
        site = site_of(r["url"])
        if key in seen or count.get(site, 0) >= keep:
            continue
        seen.add(key)
        count[site] = count.get(site, 0) + 1
        out.append(r)
    return out


def normalise(rows, limit: int = MAX_RESULTS) -> list:
    """At most MAX_RESULTS {title, url, snippet}; a row without an http(s)
    link is dropped (a javascript: or data: link is not a result)."""
    out = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        url = str(r.get("url") or r.get("href") or "").strip()
        if not re.match(r"^https?://", url, re.I) or len(url) > URL_CHARS:
            continue
        if any(ord(c) < 33 for c in url):
            continue
        title = _clean(r.get("title"), TITLE_CHARS) or url
        hl = r.get("highlights")
        # Exa: the useful passages of the page ("highlights"), joined; else
        # the start of the page's text. Page content either way - outside
        # text, cut to the same length as every other snippet.
        hl = " ... ".join(str(h) for h in hl if isinstance(h, str)) if isinstance(hl, list) else ""
        snippet = _clean(hl or r.get("content") or r.get("description") or r.get("body")
                         or r.get("snippet") or (str(r.get("text") or "")[:SNIPPET_CHARS * 4]),
                         SNIPPET_CHARS)
        row = {"title": title, "url": url, "snippet": snippet}
        when = _DATE.match(str(r.get("publishedDate") or r.get("date") or ""))
        if when:
            row["date"] = when.group(1)
        out.append(row)
        if len(out) >= limit:
            break
    return out


def _searxng_down_said(where: str) -> str:
    """The ONE honest sentence for "nothing is answering at the SearXNG
    address". Shared with _connection_failed so a dead port, a dead
    container and a stalled Docker proxy cannot word the same fact two ways.
    """
    return (f"SearXNG isn't running on this PC - nothing answered at {where}. Start it in "
            f"Docker Desktop (backend/README.md, \"Web search\"), or switch web search "
            f"to another provider.")


def _searxng_preflight(base: str) -> None:
    """Bounded: is ANYTHING answering at the SearXNG address at all?

    ONE request to `base/` with PREFLIGHT_TIMEOUT. Returns None when something
    answered - even an HTTP error, which means the port is alive and the
    search below is worth sending. Raises SearchError("not_running", the
    shared honest sentence) when nothing answered in time or the address
    refused: about a second, against the 15-second request timeout.

    The tests' `_HTTP` stands in for the request like everywhere else, so a
    suite drives a refused or a stalled answer without opening a port.
    `readiness()` deliberately does NOT do this: its contract is no socket.
    """
    url = f"{str(base).rstrip('/')}/"
    req = urllib.request.Request(url, headers={"Accept": "*/*",
                                               "User-Agent": "atlas-search"})
    try:
        if _HTTP is not None:
            _HTTP(req, local=True)
            return
        import jarvis_local_http as LH
        with LH.opener(_RefuseRedirect).open(req, timeout=PREFLIGHT_TIMEOUT):
            pass
    except SearchError:
        raise
    except urllib.error.HTTPError:
        return              # a 403/404/whatever: the port answered
    except Exception:
        raise SearchError("not_running", _searxng_down_said(base)) from None


#: How long to wait for a container Jarvis just started to answer.
AUTO_START_WAIT = 30.0


def _auto_start_searxng(base: str) -> bool:
    try:
        import jarvis_docker
        return jarvis_docker.auto_start(base) is True
    except Exception:
        return False


def _wait_for_searxng(base: str) -> None:
    """A just-started container takes a few seconds: ask again until it
    answers, and give the same honest sentence if it never does."""
    deadline = time.monotonic() + AUTO_START_WAIT
    while True:
        try:
            _searxng_preflight(base)
            return
        except SearchError:
            if time.monotonic() >= deadline:
                raise
        time.sleep(1.0)


def _connection_failed(provider: str, exc: BaseException, where: str) -> SearchError:
    reason = getattr(exc, "reason", exc)
    if isinstance(reason, (TimeoutError,)) or "timed out" in str(reason).lower():
        return SearchError("timeout", f"{name(provider)} did not answer in time.")
    if provider == "searxng":
        return SearchError("not_running", _searxng_down_said(where))
    return SearchError("failed", (
        f"Jarvis could not reach {name(provider)} ({type(reason).__name__}). Check the "
        f"PC's internet connection."))


def _engines_that_failed(doc: dict) -> list:
    """SearXNG's own report of the engines that did not answer.

    It sends `unresponsive_engines` as [["wikipedia", "timeout"],
    ["brave", "too many requests"], ...]. Returns [] when it sent none -
    which is what makes a genuinely empty result distinguishable from a
    broken one (see _searxng)."""
    out = []
    rows = doc.get("unresponsive_engines")
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, (list, tuple)) and len(row) >= 2:
            out.append(f"{row[0]} ({row[1]})")
        elif row:
            out.append(str(row))
    return out


def _engines_down_said(failed: list) -> str:
    """The words for "SearXNG answered, but its engines did not"."""
    shown = ", ".join(failed[:4])
    if len(failed) > 4:
        shown += f", and {len(failed) - 4} more"
    return (f"SearXNG is running on this PC, but every search engine behind it failed, so "
            f"this search found nothing. SearXNG's own report: {shown}. That is almost "
            f"always the container's own network access giving out - most often its DNS - "
            f"not the search words. backend/README.md, \"Web search\", step 3a, has the "
            f"checks. Nothing was sent to another provider.")


def _searxng_ask(p: Plan, base: str, category: str) -> dict:
    params = {"q": p.query, "format": "json"}
    if category:
        params["categories"] = category
    url = f"{base}/search?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Accept": "application/json",
                                               "User-Agent": "atlas-search"})
    try:
        status, body = _send(req, local=True)      # no key: nothing to substitute
    except SearchError:
        raise
    except Exception as exc:
        raise _connection_failed("searxng", exc, base) from None
    if status == 403:
        raise SearchError("json_off", (
            "SearXNG is running, but its JSON output is switched off (it answered 403 "
            "Forbidden). Add json to the formats list in its settings.yml and restart it "
            "- backend/README.md, \"Web search\", has the exact steps."))
    if status == 429:
        raise SearchError("rate_limited", (
            "SearXNG refused: too many searches (its limiter is on). Set limiter: false in "
            "its settings.yml and restart it, or wait a minute."))
    if status in (301, 302, 303, 307, 308):
        raise SearchError("failed", "SearXNG answered with a redirect, which Jarvis does not "
                                    "follow. Check the SearXNG address in Settings.")
    if status != 200:
        raise SearchError("failed", f"SearXNG answered with an error (HTTP {status}).")
    doc = _json(body, "SearXNG")
    if not isinstance(doc, dict):
        raise SearchError("failed", "SearXNG answered, but not with search results.")
    return doc


def _quick_facts(doc: dict) -> list:
    """SearXNG's own short answers and info box, when it has one."""
    out = []
    for a in doc.get("answers") or []:
        a = a.get("answer") if isinstance(a, dict) else a
        if a:
            out.append(_clean(a, SNIPPET_CHARS))
    for box in doc.get("infoboxes") or []:
        if isinstance(box, dict) and box.get("content"):
            out.append(_clean(f"{box.get('infobox') or ''}: {box['content']}", SNIPPET_CHARS))
    return out[:2]


def _searxng(p: Plan) -> list:
    base = (p.searxng_url or DEFAULT_SEARXNG_URL).rstrip("/")
    # FIRST: is anything answering at that address? One request, one second.
    # A cold Docker Desktop can accept the port and then say nothing; asking
    # here turns that 15-second hang into the same honest sentence in about a
    # second. A healthy SearXNG answers at once and the search is unchanged.
    try:
        _searxng_preflight(base)
    except SearchError:
        # "Start web search by itself" (the owner's choice of 2026-12-23):
        # only if it is on, and only the container that answers this address.
        if not _auto_start_searxng(base):
            raise
        _wait_for_searxng(base)
    limit = MAX_RESULTS * 3 if p.chat else MAX_RESULTS
    doc, results = {}, []
    if p.news:
        try:
            doc = _searxng_ask(p, base, "news")
            results = normalise(doc.get("results"), limit)
        except SearchError:
            results = []        # the ordinary search below says what is wrong
    if len(results) < 3:
        doc = _searxng_ask(p, base, "")
        results = results + normalise(doc.get("results"), limit)
    if p.chat:
        results = per_site(results)
    results = results[:MAX_RESULTS]
    failed = _engines_that_failed(doc)
    if not results and failed:
        # SearXNG ITSELF answered - and every search engine behind it failed.
        # Returning the empty list here is the silent failure the owner
        # actually hits: the answer reads as "nothing was found", when the
        # truth is that nothing was successfully asked. Say which engines
        # failed, so "the engines are configured" is never mistaken for
        # "a search returns results".
        raise SearchError("engines_down", _engines_down_said(failed))
    p.facts = _quick_facts(doc) if p.chat else []
    p.thin = (f"Some search engines did not answer ({', '.join(failed[:3])}), so these "
              f"results may be thin.") if p.chat and failed and len(results) < 3 else ""
    return results


def _tavily(p: Plan) -> list:
    key = _key("tavily")
    if not key:
        raise SearchError("key_missing", readiness("tavily")[1])
    data = json.dumps({"query": p.query, "max_results": MAX_RESULTS, "search_depth": "basic",
                       "include_answer": False, "include_raw_content": False,
                       "include_images": False}).encode("utf-8")
    req = urllib.request.Request(TAVILY_URL, data=data, method="POST", headers={
        "Content-Type": "application/json", "Accept": "application/json",
        "User-Agent": "atlas-search",
        "Authorization": f"Bearer {_vault_handle('tavily', key)}"})
    try:
        status, body = _send(req, local=False, service_host="api.tavily.com")
    except SearchError:
        raise
    except Exception as exc:
        raise _connection_failed("tavily", exc, TAVILY_URL) from None
    body = _clean_return(body)
    if status in (401, 403):
        raise SearchError("key_refused", (
            "Tavily refused your key (it may be wrong or cancelled). Check it at "
            f"{KEY_WHERE['tavily']} and save it again in the desktop app's Settings, "
            "Web search."))
    if status in (432, 433):
        raise SearchError("quota_used", (
            "Your Tavily credits for this month are used up. They come back next month, "
            "or switch web search to another provider."))
    if status == 429:
        raise SearchError("rate_limited", "Tavily says too many searches just now. Wait a "
                                          "minute and try again.")
    if status != 200:
        raise SearchError("failed", f"Tavily answered with an error (HTTP {status}).")
    doc = _json(body, "Tavily")
    return normalise(doc.get("results") if isinstance(doc, dict) else None)


def _exa(p: Plan) -> list:
    """Exa's search API, directly (no exa-py). What was checked against the
    official exa-py 2.22.2 source (exa_py/api.py): base URL
    https://api.exa.ai, POST /search, the key in the `x-api-key` header, and
    the body fields numResults (num_results, camel-cased) and
    contents.highlights. Its answer's `results` carry `url`, `title`,
    `text` and `highlights` (a list of passages). NOT checked (exa-py only
    raises on any status of 400 or more): which status means what - 401/403
    read as a key problem, 402 as credits used up, 429 as too many searches
    or credits used up."""
    key = _key("exa")
    if not key:
        raise SearchError("key_missing", readiness("exa")[1])
    data = json.dumps({"query": p.query, "numResults": MAX_RESULTS,
                       "contents": {"highlights": True}}).encode("utf-8")
    req = urllib.request.Request(EXA_URL, data=data, method="POST", headers={
        "Content-Type": "application/json", "Accept": "application/json",
        "User-Agent": "atlas-search", "x-api-key": _vault_handle("exa", key)})
    try:
        status, body = _send(req, local=False, service_host="api.exa.ai")
    except SearchError:
        raise
    except Exception as exc:
        raise _connection_failed("exa", exc, EXA_URL) from None
    body = _clean_return(body)
    if status in (401, 403):
        raise SearchError("key_refused", (
            "Exa refused your key (it may be wrong or cancelled). Check it at "
            f"{KEY_WHERE['exa']} and save it again in the desktop app's Settings, "
            "Web search."))
    if status == 402:
        raise SearchError("quota_used", (
            "Your Exa credit for this month is used up. It comes back next month, "
            "or switch web search to another provider."))
    if status == 429:
        raise SearchError("rate_limited", (
            "Exa says too many searches - either too fast, or this month's free credit "
            "is used up. Wait a minute and try again."))
    if status != 200:
        raise SearchError("failed", f"Exa answered with an error (HTTP {status}).")
    doc = _json(body, "Exa")
    return normalise(doc.get("results") if isinstance(doc, dict) else None)


def _brave(p: Plan) -> list:
    """Brave's search API. It can cost money: past the free monthly credit
    Brave charges the owner's card and answers as usual, so nothing here can
    tell a free search from a paid one - there is no guard against that,
    only the owner's own spending limit in Brave's dashboard."""
    key = _key("brave")
    if not key:
        raise SearchError("key_missing", readiness("brave")[1])
    url = BRAVE_URL + "?" + urllib.parse.urlencode({"q": p.query, "count": MAX_RESULTS})
    req = urllib.request.Request(url, headers={
        "Accept": "application/json", "User-Agent": "atlas-search",
        "X-Subscription-Token": _vault_handle("brave", key)})
    try:
        status, body = _send(req, local=False, service_host="api.search.brave.com")
    except SearchError:
        raise
    except Exception as exc:
        raise _connection_failed("brave", exc, BRAVE_URL) from None
    body = _clean_return(body)
    if status in (401, 403, 422):
        raise SearchError("key_refused", (
            "Brave Search refused your key (it may be wrong or cancelled). Check it at "
            f"{KEY_WHERE['brave']} and save it again in the desktop app's Settings, "
            "Web search."))
    if status == 402:
        raise SearchError("quota_used", (
            "Brave Search refused: your free credit for this month is used up, or your "
            "payment card was not accepted. More searches would be charged to your card "
            "once it works. Switch web search to another provider, or check your Brave "
            "account."))
    if status == 429:
        raise SearchError("rate_limited", (
            "Brave Search says too many searches - either too fast, or your plan's limit "
            "is reached. Wait a minute and try again. Note that Brave charges your card "
            "for searches past the free credit rather than refusing them."))
    if status != 200:
        raise SearchError("failed", f"Brave Search answered with an error (HTTP {status}).")
    doc = _json(body, "Brave Search")
    web = doc.get("web") if isinstance(doc, dict) else None
    return normalise(web.get("results") if isinstance(web, dict) else None)


def _deepseek(p: Plan) -> list:
    """DeepSeek's Search API (2026-10-23, the owner's opt-in sixth provider).

    The request and answer shapes are from its own guide,
    https://api-docs.deepseek.com/guides/search - read as data, and the only
    parts used are POST /v1/tools/search, `Authorization: Bearer <key>`, and
    the body's `query`, `count` and `need_content`. `need_content` is false:
    results carry a short `snippet` (for a screen) and a long `summary` (for a
    model), and the summary is what the model gets, cut to SNIPPET_CHARS like
    every other provider's page text. `content` stays empty and `date`,
    `site_name`, `site_icon`, `authority` and `rerank_score` are not used. The
    guide's optional `ori_question` and `localization` are NOT sent: one is
    conversation context and the other an address, and neither is needed for a
    search Jarvis was asked to make.

    Billing (its guide): $0.75 per 1,000 successful searches; failed requests
    and a search with no results are not billed. `count` does not change the
    price.
    """
    if not p.query or len(p.query) > DEEPSEEK_QUERY_CHARS:
        raise SearchError("empty", (
            f"DeepSeek takes search words up to {DEEPSEEK_QUERY_CHARS} characters. Nothing "
            f"was sent. Search with fewer, shorter words."))
    key = _key("deepseek")
    if not key:
        raise SearchError("key_missing", readiness("deepseek")[1])
    data = json.dumps({"query": p.query, "count": MAX_RESULTS,
                       "need_content": False}).encode("utf-8")
    req = urllib.request.Request(DEEPSEEK_URL, data=data, method="POST", headers={
        "Content-Type": "application/json", "Accept": "application/json",
        "User-Agent": "atlas-search",
        "Authorization": f"Bearer {_vault_handle('deepseek', key)}"})
    try:
        status, body = _send(req, local=False, service_host="api.deepseek.com")
    except SearchError:
        raise
    except Exception as exc:
        raise _connection_failed("deepseek", exc, DEEPSEEK_URL) from None
    body = _clean_return(body)
    if status in (401, 403):
        raise SearchError("key_refused", (
            "DeepSeek refused your key - it is wrong or has been cancelled. Check it at "
            f"{KEY_WHERE['deepseek']} and save it again in the desktop app's Settings, "
            "Web search."))
    if status == 402:
        raise SearchError("quota_used", (
            "Your DeepSeek account is out of balance, so it will not run searches. Add "
            "credit to your DeepSeek account at https://platform.deepseek.com, or switch "
            "web search to another provider."))
    if status == 429:
        raise SearchError("rate_limited", (
            "DeepSeek says too many searches just now. Wait a minute and try again."))
    if status in (408, 504):
        raise SearchError("timeout", "DeepSeek did not answer in time.")
    if status == 400:
        raise SearchError("failed", (
            "DeepSeek would not accept those search words. Try different words, or fewer "
            "of them - a failed search is not charged."))
    if status >= 500:
        raise SearchError("failed", (
            "DeepSeek had a problem on its side, so the search did not finish. Wait a "
            "minute and try again."))
    if status != 200:
        raise SearchError("failed", (
            "DeepSeek answered with an error Jarvis cannot use. Wait a minute and try "
            "again."))
    doc = _json(body, "DeepSeek")
    rows = doc.get("results") if isinstance(doc, dict) else None
    # The summary first (its guide: "intended to be read by a model"), the
    # short snippet next, and no `content` field, so `normalise` does not
    # prefer page content this module never asked for.
    mapped = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        text = r.get("summary") or r.get("snippet") or r.get("content") or ""
        mapped.append({"title": r.get("title"), "url": r.get("url"), "snippet": text})
    return normalise(mapped)


_DDG_LOCK = threading.Lock()
_DDG_LAST = [0.0]

#: Tests replace this: a module with DDGS and engines.ENGINES, like ddgs.
_DDGS_MODULE = None


def _ddgs():
    if _DDGS_MODULE is not None:
        return _DDGS_MODULE
    import ddgs
    return ddgs


def _ddg_engines(mod) -> dict:
    eng = getattr(mod, "engines", None)
    if eng is None:
        import importlib
        eng = importlib.import_module(mod.__name__ + ".engines")
    return dict((getattr(eng, "ENGINES", {}) or {}).get("text") or {})


def _duckduckgo(p: Plan) -> list:
    try:
        mod = _ddgs()
    except ImportError:
        raise SearchError("not_installed", readiness("duckduckgo")[1]) from None
    except Exception as exc:
        raise SearchError("failed", f"The ddgs package could not be loaded "
                                    f"({type(exc).__name__}).") from None
    try:
        engines = _ddg_engines(mod)
    except Exception:
        engines = {}
    if "duckduckgo" not in engines:
        # ddgs falls back to asking every engine it has when the one named is
        # not there - a search the owner did not choose. Refused instead.
        raise SearchError("failed", (
            "This version of the ddgs package has no DuckDuckGo search, so nothing was "
            "sent (it would have asked other search engines instead). Update it with: "
            "py -3 -m pip install -U ddgs"))
    with _DDG_LOCK:
        # Paced: DuckDuckGo has no official way in and limits fast callers.
        wait = _DDG_LAST[0] + DDG_GAP - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        try:
            rows = mod.DDGS(timeout=int(TIMEOUT)).text(
                p.query, backend="duckduckgo", max_results=MAX_RESULTS)
        except Exception as exc:
            name = type(exc).__name__
            text = str(exc).lower()
            if "ratelimit" in name.lower() or "202" in text or "ratelimit" in text:
                raise SearchError("rate_limited", (
                    "DuckDuckGo is limiting searches from this PC for a while. Try again "
                    "in a few minutes, or switch web search to another provider.")) from None
            if "timeout" in name.lower() or "timed out" in text:
                raise SearchError("timeout", "DuckDuckGo did not answer in time.") from None
            if any(w in text for w in ("connecterror", "connection", "dns", "resolve",
                                       "unreachable", "error sending request")):
                raise SearchError("failed", (
                    "Jarvis could not reach DuckDuckGo. Check the PC's internet "
                    "connection.")) from None
            if "no results" in text:
                raise SearchError("no_results", (
                    "DuckDuckGo sent back no results. There may be none, this PC may have no "
                    "internet, or DuckDuckGo may be limiting searches from this PC for a "
                    "while (it does not say which)."
                )) from None
            raise SearchError("failed", f"The DuckDuckGo search failed ({name}). It can "
                                        f"break when DuckDuckGo changes its pages; "
                                        f"py -3 -m pip install -U ddgs may fix it.") from None
        finally:
            _DDG_LAST[0] = time.monotonic()
    return normalise(rows)


_PROVIDER_CALL = {"searxng": _searxng, "duckduckgo": _duckduckgo,
                  "exa": _exa, "tavily": _tavily, "brave": _brave,
                  "deepseek": _deepseek}


def _offline_mode() -> bool:
    try:
        import jarvis_offline
    except Exception:
        return False
    return jarvis_offline.on()


def run(p: Plan, *, approved: bool = False) -> dict:
    """Send an allowed plan. Returns {"ok": True, "provider", "query",
    "results": [...]} or {"ok": False, "state", "error", "offer"} - and
    never tries another provider."""
    if not approved:
        return {"ok": False, "state": "failed", "error": "not approved; nothing was sent"}
    if p.problem:
        out = {"ok": False, "state": p.state, "error": p.problem}
        if p.offer:
            out["offer"] = p.offer
        return out
    # The card said whether a key goes with the words; the provider and the
    # SearXNG address are the ones the card named. If settings changed in
    # between, this is not the plan that was allowed.
    if _offline_mode():
        # Before any provider: SearXNG on this PC would go out for us.
        return {"ok": False, "state": "offline",
                "error": "Offline mode is on, so Atlas did not search the web."}
    now = settings()
    if now.get("enabled", True) is not True:
        return {"ok": False, "state": "turned_off", "error": OFF_SAID}
    if now.get("provider") != p.provider or (
            p.provider == "searxng" and now.get("searxng_url") != p.searxng_url):
        return {"ok": False, "state": "failed",
                "error": ("refused: the web search settings changed since this search was "
                          "planned, so it no longer matches what was shown. Nothing was "
                          "sent. Ask again.")}
    call = _PROVIDER_CALL.get(p.provider or "")
    if call is None:
        return {"ok": False, "state": "settings_damaged", "error": _DAMAGED}
    try:
        results = call(p)
    except SearchError as exc:
        # A real search is a live test too (D8): what it said, and when, is
        # what makes "ready" mean "it answered" in the Settings picture.
        record_test(p.provider, False, exc.state)
        out = {"ok": False, "state": exc.state, "error": exc.said}
        if exc.state not in ("no_results",):
            out["offer"] = offer_line(p.provider)
        return out
    except Exception as exc:
        record_test(p.provider, False, "failed")
        return {"ok": False, "state": "failed", "offer": offer_line(p.provider),
                "error": f"The search failed ({type(exc).__name__}). Nothing else was tried."}
    record_test(p.provider, True, "works", len(results))
    out = {"ok": True, "provider": p.provider, "provider_label": p.label,
           "query": p.query, "results": results}
    if p.chat:
        for r in results:
            r["site"] = site_of(r["url"])
        out["today"] = time.strftime("%Y-%m-%d")
        if p.facts:
            out["quick_facts"] = p.facts
        out["how_to_answer"] = HOW_TO_ANSWER
        if p.thin:
            out["note"] = p.thin
    if not results:
        out["note"] = f"{p.label} found nothing for those words."
    return out


#: Sent with a chat search's results, beside them (not part of the outside
#: text they carry).
HOW_TO_ANSWER = ("Answer in one or two sentences first. Then list the sources you used, each "
                 "as a markdown link [site](url) with its date if it has one. Say how sure you "
                 "are: whether two or more sites agree, and if a result looks old. These are "
                 "short snippets, not whole pages, so do not claim more than they say.")


def tool_result(out: dict) -> dict:
    """What the model reads. A failure carries the words to pass on, and
    says plainly not to search some other way (no silent fallback)."""
    if out.get("ok"):
        return out
    said = str(out.get("error") or "The search did not work.")
    if out.get("offer"):
        said = f"{said} {out['offer']}"
    return {"ok": False, "error": said,
            "tell_the_owner": ("Say this to the owner in plain words. Do not try to search "
                               "another way, and do not guess the results.")}


# --------------------------------------------------------------------------
#   Reading the top result pages (the owner, 2026-12-22: "Yes, by itself")
# --------------------------------------------------------------------------
# A snippet is rarely enough to answer. After a chat search the PC opens the
# first READ_PAGES results, from different sites, with no card of their own.
# Only addresses the search itself returned - never one the model wrote, never
# a link found on a page. Same guards as "read me this page" (jarvis_readpage:
# no private addresses, no sign-in, no cookies, nothing sent but the address),
# plus the site's robots.txt. The words are outside text, like the snippets;
# nothing is written to disk.

READ_PAGES = 2
READ_CHARS = 1500           # of each page
READ_SECONDS = 8.0          # for both together; a slow page is left out

#: Added to a search's card, when it has one.
READ_CARD_LINE = (f"Atlas will also open up to {READ_PAGES} of the pages it finds, to "
                  f"read them. Those websites will see this PC's address. Only the "
                  f"page's address is sent to them.")


def will_read_pages(s: Optional[dict] = None) -> bool:
    """The owner's switch. Offline mode needs nothing here: it refuses the
    search itself, so there are no results to open."""
    s = s if s is not None else settings()
    return s.get("read_pages") is True


def _robots_allows(url: str, fetch) -> bool:
    """The site's robots.txt. None there: allowed. The site refuses us the
    file itself (401, 403): not allowed."""
    parts = urllib.parse.urlsplit(url)
    try:
        body, _ = fetch(f"{parts.scheme}://{parts.netloc}/robots.txt")
    except urllib.error.HTTPError as exc:
        return exc.code not in (401, 403)
    except Exception:
        return True
    rules = urllib.robotparser.RobotFileParser()
    rules.parse(body.decode("utf-8", "replace").splitlines())
    return rules.can_fetch("Atlas", url)


def read_top(results, *, seconds: float = READ_SECONDS) -> list:
    """[{title, url, text}] for the first READ_PAGES results from different
    sites; a page that is refused, slow or empty is simply left out. Never
    raises."""
    try:
        import jarvis_readpage as RP
    except Exception:
        return []
    fetch = RP.DEPS.fetch or RP._default_fetch
    chosen, hosts = [], set()
    for r in results if isinstance(results, list) else []:
        url = str(r.get("url") or "") if isinstance(r, dict) else ""
        host = (urllib.parse.urlsplit(url).hostname or "").removeprefix("www.")
        if not host or host in hosts:
            continue
        hosts.add(host)
        chosen.append((url, str(r.get("title") or "")))
        if len(chosen) == READ_PAGES:
            break
    got: dict = {}
    until = time.monotonic() + seconds

    def one(i: int, url: str, title: str) -> None:
        try:
            page = RP.prepare(url)
            # Past the time allowed, nothing more is asked of the site.
            if not _robots_allows(page.url, fetch) or time.monotonic() > until:
                return
            out = RP.run(page, chars=READ_CHARS)
            if out.get("ok") and out.get("text"):
                got[i] = {"title": title, "url": url, "text": out["text"]}
        except Exception:
            return

    threads = [threading.Thread(target=one, args=(i, u, t), daemon=True)
               for i, (u, t) in enumerate(chosen)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(max(0.0, until - time.monotonic()))
    return [got[i] for i in sorted(got)]


# --------------------------------------------------------------------------
#   "Near me" (the owner, 2026-12-22: "Type it once")
# --------------------------------------------------------------------------
# The owner types a town once; jarvis_sky.py keeps it, for the sun and moon
# too (one town since 2026-12-27). It is added to a chat search only while
# `near_me` here is on, and only when their own newest message asks for
# something near them. Typing a town in Web search or by chat turns it on, as
# saving one here always did; a town typed for the sky does not. The search service sees it in those searches, and only those. Never in
# a temporary (Incognito) chat. Never guessed from anything.

TOWN_LABEL = "Your town"
TOWN_DETAIL = ("The same town the sun and moon use, so changing it here changes both. Saving it "
               "here turns on \"near me\" below. Leave it empty to forget it in both places.")
NEAR_ME_LABEL = "Use my town in \"near me\" searches"
NEAR_ME_DETAIL = ("The search service you chose sees your town in those searches. Never added to "
                  "other searches or in a temporary chat.")
TOWN_MAX = 60
_TOWN_OK = re.compile(r"(?:[^\W_]|[ ,.'\u2019-])+\Z")

_NEAR_ME = re.compile(
    r"\b(?:near\s?by|near\s+(?:me|us|here|my\s+(?:house|home|place))|around\s+(?:me|us|here)"
    r"|close\s+(?:to\s+(?:me|us|here)|by)|in\s+my\s+(?:area|town|city|neighbou?rhood)"
    r"|(?:nearest|closest)(?!\s+(?:to\s+(?!me\b|us\b|here\b)|match|thing|equivalent|relative"
    r"|star|planet|galaxy)))\b", re.I)


def clean_town(text) -> tuple:
    """(town, "") or ("", why not). "" in is "" out: no town."""
    if not isinstance(text, str):
        return "", "the town must be text"
    town = " ".join(text.split()).strip(" ,.")
    if not town:
        return "", ""
    if len(town) > TOWN_MAX:
        return "", f"that is longer than {TOWN_MAX} letters - just the town and state is enough"
    if not _TOWN_OK.match(town):
        return "", "use only letters, numbers, spaces, commas, full stops and hyphens"
    return town, ""


def set_town(text) -> tuple:
    """Save, change or ("" ) remove the one town. Immediate: the owner typed
    it. Saving one here also turns "near me" on."""
    town, why = clean_town(text)
    if why:
        return 400, {"ok": False, "error": f"That town was not saved: {why}."}
    try:
        import jarvis_sky
        if town:
            sky = jarvis_sky.set_town(town)
            _save(near_me=True)
        else:
            code, out = jarvis_sky.forget_place(here=True)
            if code != 200:
                return code, {"ok": False, "error": out["error"]}
            jarvis_sky.publish("sky", {"changed": True})
    except Exception as exc:
        return 500, {"ok": False, "error": f"could not save ({type(exc).__name__})"}
    _audit("web_search.town", {"set": bool(town)})
    said = (f"Saved. \"Near me\" searches will add {town}, so the search service will see it "
            f"in those searches. {sky}" if town else out["said"])
    return 200, {"ok": True, "waiting": False, "said": said, **view()}


def set_near_me(on: bool) -> tuple:
    """Whether "near me" searches use the town. At once either way: it is the
    owner's own switch, and its words say who sees the town."""
    if on and not _town():
        return 409, {"ok": False, "error": "Type your town first."}
    try:
        _save(near_me=on)
    except Exception as exc:
        return 500, {"ok": False, "error": f"could not save ({type(exc).__name__})"}
    _audit("web_search.near_me", {"on": on})
    said = (f"\"Near me\" searches will add {_town()}, so the search service will see it in "
            f"those searches." if on else
            "\"Near me\" searches no longer add your town. The sun and moon still use it.")
    return 200, {"ok": True, "waiting": False, "said": said, **view()}


def with_town(query, own_words: str, temporary: bool, s: Optional[dict] = None):
    """`query` with the town in it, when the owner's own newest message
    (`own_words`, "" for pasted or shared text) asks for something near them.
    Otherwise `query` unchanged."""
    if temporary or not isinstance(query, str) or not query.strip():
        return query
    if not own_words or not _NEAR_ME.search(own_words):
        return query
    s = s if s is not None else settings()
    town = (s.get("town") or "") if s.get("near_me") is True else ""
    first = town.split(",")[0].strip().lower()
    if not first or re.search(rf"\b{re.escape(first)}\b", query.lower()):
        return query
    def put(m):
        word = m.group(0)
        if word.lower() in ("nearest", "closest"):
            return word            # "nearest pharmacy": the town goes on the end
        return "near " + town

    said = _NEAR_ME.sub(put, query, count=1)
    if said == query:
        return f"{query.rstrip(' ?.!')} near {town}"
    return said


# --------------------------------------------------------------------------
#   The apps: GET /api/search, POST /api/search/settings, /api/search/test
# --------------------------------------------------------------------------

def _archive_words() -> tuple:
    import jarvis_webarchive as WA
    return WA.SWITCH_LABEL, WA.SWITCH_DETAIL


def set_archive(on: bool) -> tuple:
    """The web-archive switch. Immediate both ways, no card: on only lets
    jarvis_webarchive raise its own card before every single lookup."""
    try:
        _save(archive=bool(on))
    except Exception as exc:
        return 500, {"ok": False, "error": f"could not save ({type(exc).__name__})"}
    _audit("web_search.archive", {"on": bool(on)})
    said = ("Looking up old pages in the web archive is on. Every lookup still asks you."
            if on else "Looking up old pages in the web archive is off.")
    return 200, {"ok": True, "waiting": False, "said": said, **view()}


def view() -> dict:
    s = settings()
    providers = []
    for pid in PROVIDERS:
        # D8 (2026-10-25): the picture reads the last LIVE test, not just
        # "the package is installed" - see display_readiness above.
        state, said = display_readiness(pid, s)
        rec = last_test(pid)
        providers.append({
            "id": pid, "label": LABEL[pid], "why": WHY[pid],
            "needs_key": pid in NEEDS_KEY,
            "key_saved": key_saved(pid) if pid in NEEDS_KEY else None,
            "key_where": KEY_WHERE.get(pid, ""),
            "needs_docker": pid == "searxng",
            "ready": not state, "state": state, "said": said,
            # Additive, so a client that does not know them loses nothing:
            # `at_risk` says the provider is installed but its last live test
            # did not work (or, for DuckDuckGo, that it has never been tested),
            # and `last_test` carries only a result word and a time - never a
            # search's words.
            "at_risk": state in ("at_risk", "untested"),
            "last_test": ({"ok": bool(rec.get("ok")), "state": str(rec.get("state") or ""),
                           "results": rec.get("results"), "at": int(rec["at"]),
                           "when": _tested_when(rec["at"])} if rec else None),
        })
    return {
        "available": True,
        "provider": s["provider"],
        "why": s["why"],
        "default": DEFAULT_PROVIDER,
        "default_why": DEFAULT_WHY,
        "providers": providers,
        "left_out": [dict(x) for x in LEFT_OUT],
        "searxng_url": s["searxng_url"],
        "searxng_default": DEFAULT_SEARXNG_URL,
        "enabled": s["enabled"],
        "enabled_label": ENABLED_LABEL,
        "enabled_detail": ENABLED_DETAIL,
        **enable_card_state(),
        "archive": s["archive"],
        "archive_label": _archive_words()[0],
        "archive_detail": _archive_words()[1],
        "ask_every_time": s["ask_every_time"],
        "ask_every_time_label": ASK_EVERY_TIME_LABEL,
        "ask_every_time_detail": ASK_EVERY_TIME_DETAIL,
        "town": s["town"],
        "town_label": TOWN_LABEL,
        "town_detail": TOWN_DETAIL,
        "near_me": s["near_me"],
        "near_me_label": NEAR_ME_LABEL,
        "near_me_detail": NEAR_ME_DETAIL,
        "key_entry": KEY_ENTRY,
        "test_query": TEST_QUERY,
        **card_state(),
    }


def handle_get() -> tuple:
    return 200, view()


def handle_settings(body) -> tuple:
    """POST /api/search/settings - ONE change per request:
       {"provider": id}            immediate
       {"searxng_url": address}    immediate; "" puts the default back
       {"ask_every_time": true}    immediate (stricter)
       {"ask_every_time": false}   202, ONE approval card (ACTION_ASK_LESS)
       {"enabled": false}          immediate (web search off)
       {"enabled": true}           202, ONE approval card (ACTION_ENABLE)
       {"archive": true|false}     immediate (the web-archive switch)
       {"town": "name"}            immediate; "" forgets it (the sky's too)
       {"near_me": true|false}     immediate ("near me" searches use the town)"""
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "the request must be a JSON object"}
    keys = [k for k in ("provider", "searxng_url", "ask_every_time", "enabled", "archive",
                        "town", "near_me")
            if k in body]
    if len(keys) != 1:
        return 400, {"ok": False, "error": ('send exactly one of {"provider": ...}, '
                                            '{"searxng_url": ...}, {"ask_every_time": ...} '
                                            '{"enabled": ...}, {"archive": ...}, {"town": ...} or '
                                            '{"near_me": ...}')}
    k = keys[0]
    if k == "town":
        return set_town(body["town"])
    if k == "near_me":
        if not isinstance(body["near_me"], bool):
            return 400, {"ok": False, "error": "near_me must be true or false"}
        return set_near_me(body["near_me"])
    if k == "archive":
        if not isinstance(body["archive"], bool):
            return 400, {"ok": False, "error": "archive must be true or false"}
        return set_archive(body["archive"])
    if k == "enabled":
        if not isinstance(body["enabled"], bool):
            return 400, {"ok": False, "error": "enabled must be true or false"}
        return request_enabled(body["enabled"])
    if k == "provider":
        pid = body["provider"]
        if pid not in PROVIDERS:
            return 400, {"ok": False, "error": f"provider must be one of {', '.join(PROVIDERS)}"}
        old = settings()
        was = old.get("provider")
        # D8 (the live campaign of 2026-10-25, architect ruling Q1): TEST the
        # provider being chosen, and leave the switch where it was if the test
        # fails. Before this, choosing DuckDuckGo said "Web search now uses
        # DuckDuckGo." and only the first real question found out that it sent
        # nothing back. Only tested when the provider could work at all (a
        # missing key is a fact `readiness` already knows, and choosing it
        # first and pasting the key after is what the Settings card is for).
        if pid != was:
            state, why = readiness(pid, old)
            if not state:
                got = live_test(pid, s=old)
                if not got.get("ok"):
                    keep = f" Web search still uses {name(was)}." if was in PROVIDERS else ""
                    said = str(got.get("error") or got.get("said")
                               or "The test search did not work.") + keep
                    return 200, {"ok": False, "state": got.get("state") or "failed",
                                 "provider": was, "said": said,
                                 "offer": str(got.get("offer") or ""), **view()}
        s = _save(provider=pid)
        said = f"Web search now uses {name(pid)}."
        state, why = display_readiness(pid, s)
        if state:
            said = f"{said} {why}"
        return 200, {"ok": True, "said": said, **view()}
    if k == "searxng_url":
        url = body["searxng_url"]
        if not isinstance(url, str):
            return 400, {"ok": False, "error": "searxng_url must be text"}
        url = url.strip().rstrip("/") or DEFAULT_SEARXNG_URL
        why = searxng_url_problem(url)
        if why:
            return 400, {"ok": False, "error": f"That SearXNG address cannot be used: {why}."}
        _save(searxng_url=url)
        return 200, {"ok": True, "said": f"SearXNG address set to {url}.", **view()}
    on = body["ask_every_time"]
    if not isinstance(on, bool):
        return 400, {"ok": False, "error": "ask_every_time must be true or false"}
    return request_ask_every_time(on)


def live_test(provider: Optional[str], *, s: Optional[dict] = None) -> dict:
    """One REAL search through `provider` for the fixed TEST_QUERY word, and
    what happened - and the result is kept (record_test) as the last live test.

    The same fixed word the Test button already sends, so nothing from a
    conversation is ever used, and it uses one credit on the metered services
    exactly as the button does. Called by handle_test (the button) and by
    handle_settings (before a provider is made the one in use, D8).
    """
    s = dict(s or settings(), provider=provider)
    p = plan(TEST_QUERY, s=s)
    if p.problem:
        # Nothing was sent, so this is not evidence about the service: it is a
        # known blocker (no key, a bad address) and readiness already says so.
        return {"ok": False, "state": p.state, "error": p.problem, "offer": p.offer,
                "provider": p.provider, "tested": False}
    out = run(p, approved=True)
    record_test(provider, bool(out.get("ok")),
                "works" if out.get("ok") else str(out.get("state") or "failed"),
                len(out.get("results") or []) if out.get("ok") else None)
    out["tested"] = True
    return out


def handle_test(body=None) -> tuple:
    """POST /api/search/test - one search for the fixed word TEST_QUERY
    through the chosen provider, and what happened in plain words. The
    owner pressed the button, and the words are fixed, never from a
    conversation, so no card. It is a real search: it uses one credit on
    Tavily, a little of Exa's or Brave's free credit (or money, past Brave's), and
    counts toward DuckDuckGo's limit."""
    p = plan(TEST_QUERY)
    if p.problem:
        return 200, {"ok": False, "state": p.state, "said": p.problem,
                     "provider": p.provider, "offer": p.offer}
    out = live_test(p.provider)
    if out.get("ok"):
        n = len(out.get("results") or [])
        return 200, {"ok": True, "state": "works", "provider": p.provider,
                     "said": (f"{name(p.provider)} works: a test search for \"{TEST_QUERY}\" "
                              f"found {n} result{'s' if n != 1 else ''}."),
                     "results": n}
    return 200, {"ok": False, "state": out.get("state") or "failed", "provider": p.provider,
                 "said": out.get("error") or "It did not work.", "offer": out.get("offer", "")}


# --------------------------------------------------------------------------
#   "Ask before every web search": ON immediate, OFF one card
#   (the shape of jarvis_learning_switch.py)
# --------------------------------------------------------------------------

CARD_TEXT = "\n".join([
    "Stop asking before every web search.",
    "",
    "Jarvis goes back to the default: a search that comes straight from your own "
    "question runs without a card. A search still shows you its exact words on a "
    "card first after Jarvis has read your email, files, notes or other outside "
    "text in this conversation, when the search words repeat something you told "
    "Jarvis, or when it used a sensitive saved fact.",
    "",
    "Nothing is searched by this change, and nothing leaves this PC. You can turn "
    "\"Ask before every web search\" back on at any time, and that is instant.",
    "",
    "If you say no: Jarvis keeps asking before every web search.",
])

LAST_WORDS = {
    "changed": "You approved the card, so Jarvis asks first only when private things could "
               "slip into a search.",
    "denied": "The card was turned down, so Jarvis still asks before every web search.",
    "timed_out": "Nobody answered the card in time, so Jarvis still asks before every web "
                 "search.",
    "refused": "Your PC's settings do not let this be approved, so Jarvis still asks before "
               "every web search.",
    "withdrawn": "You turned \"Ask before every web search\" on again while the card waited, "
                 "so approving it changed nothing.",
    "failed": "It was approved, but the setting could not be saved, so Jarvis still asks "
              "before every web search.",
}

_LOCK = threading.Lock()
_SWITCH = threading.Lock()
_PENDING: dict = {}
_WITHDRAWN: set = set()
_LAST: dict = {}
_LATEST: dict = {}


def _gate(action: str, detail: dict, prompt: str):
    import jarvis_gate
    return jarvis_gate.check(action, detail, prompt=prompt)


def _tier(action: str) -> str:
    try:
        import jarvis_framework as fw
        return str(fw.action_tier(action))
    except Exception as exc:
        return f"unreadable ({type(exc).__name__})"


def _spawn(fn: Callable[[], None]) -> None:
    threading.Thread(target=fn, name="jarvis-search-card", daemon=True).start()


def _audit(event: str, detail: dict) -> None:
    try:
        import jarvis_framework as fw
        fw.audit_log(event, detail)
    except Exception:
        pass


def card_state() -> dict:
    with _LOCK:
        return {"waiting": bool(_PENDING), "last": dict(_LAST) or None}


def _finish(pid: str, outcome: str, why: str = "") -> None:
    with _LOCK:
        if _PENDING.get("id") == pid:
            _PENDING.clear()
        _WITHDRAWN.discard(pid)
        if _LATEST.get("id") not in (None, pid):
            return
        _LAST.clear()
        _LAST.update(outcome=outcome, why=why, at=time.time(),
                     message=LAST_WORDS.get(outcome, ""))
    _audit("web_search.card", {"outcome": outcome})


def _decide(pid: str, gate: Callable, tier_of: Callable[[str], str]) -> None:
    try:
        v = gate(ACTION_ASK_LESS, {"text": CARD_TEXT, "what": "stop asking before every web search",
                                   "leaves_this_pc": False}, CARD_TEXT)
    except Exception as exc:
        return _finish(pid, "refused", f"the approval gate failed ({type(exc).__name__})")
    vtier = getattr(v, "tier", "unknown")
    allowed = getattr(v, "allowed", False) is True
    outcome = getattr(v, "outcome", None)
    if outcome is None:
        outcome = "approved" if (allowed and vtier == "ask") else "refused"
    if vtier != "ask" or tier_of(ACTION_ASK_LESS) != "ask":
        return _finish(pid, "refused",
                       f"the gate answered at tier {vtier!r}, which is not a person saying yes")
    if not (allowed and outcome == "approved"):
        if outcome in ("denied", "timed_out"):
            return _finish(pid, outcome)
        return _finish(pid, "refused", str(getattr(v, "reason", "refused")))
    with _SWITCH:
        with _LOCK:
            withdrawn = pid in _WITHDRAWN
        if withdrawn:
            return _finish(pid, "withdrawn")
        try:
            _save(ask_every_time=False)
        except Exception as exc:
            return _finish(pid, "failed", type(exc).__name__)
        _finish(pid, "changed")


def request_ask_every_time(on: bool, *, gate: Optional[Callable] = None,
                           tier_of: Optional[Callable[[str], str]] = None,
                           spawn: Optional[Callable] = None) -> tuple:
    gate = gate or _gate
    tier_of = tier_of or _tier
    spawn = spawn or _spawn
    if on:
        with _SWITCH:
            with _LOCK:
                if _PENDING:
                    _WITHDRAWN.add(_PENDING["id"])
                    _PENDING.clear()
            try:
                _save(ask_every_time=True)
            except Exception as exc:
                return 500, {"ok": False, "error": f"could not save ({type(exc).__name__})"}
        _audit("web_search.ask_every_time", {"on": True})
        return 200, {"ok": True, "waiting": False,
                     "said": "Jarvis now asks before every web search.", **view()}
    if settings()["ask_every_time"] is False:
        return 200, {"ok": True, "waiting": False,
                     "said": "Jarvis already asks only when private things could slip in.",
                     **view()}
    tier = tier_of(ACTION_ASK_LESS)
    if tier != "ask":
        return 503, {"ok": False, "error": (
            f"{ACTION_ASK_LESS} is tier {tier!r} in jarvis-framework.toml; turning \"Ask "
            f"before every web search\" off needs a person to say yes, so it must be 'ask'")}
    with _LOCK:
        if _PENDING:
            return 202, {"ok": True, "waiting": True,
                         "said": "A card to stop asking before every search is already "
                                 "waiting for your approval."}
        pid = _uuid.uuid4().hex
        _PENDING.update(id=pid, since=time.time())
        _LATEST["id"] = pid
    try:
        spawn(lambda: _decide(pid, gate, tier_of))
    except Exception:
        with _LOCK:
            _PENDING.clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, {"ok": True, "waiting": True,
                 "said": "Waiting for your approval. Jarvis keeps asking before every web "
                         "search until you approve the card, on your PC or phone."}


# --------------------------------------------------------------------------
#   The on/off switch. OFF at once; back ON is ONE approval card.
# --------------------------------------------------------------------------

ENABLE_CARD_TEXT = "\n".join([
    "Turn web search back on?",
    "",
    "Jarvis may search the web again, with the search you chose in Settings, Web "
    "search. The rules for when a search asks first are unchanged: a search shows "
    "its exact words on a card after Jarvis has read your email, files, notes or "
    "other outside text, when the words repeat something you told it, or when a "
    "sensitive saved fact was used - and always, if \"Ask before every web "
    "search\" is on.",
    "",
    "Nothing is searched by this change. You can turn web search off again at any "
    "time, from either app, and that is instant.",
    "",
    "If you say no: web search stays off.",
])

ENABLE_LAST_WORDS = {
    "changed": "You approved the card, so web search is on again.",
    "denied": "The card was turned down, so web search stays off.",
    "timed_out": "Nobody answered the card in time, so web search stays off.",
    "refused": "Your PC's settings do not let this be approved, so web search stays off.",
    "withdrawn": "You turned web search off again while the card waited, so approving it "
                 "changed nothing.",
    "failed": "It was approved, but the setting could not be saved, so web search stays off.",
}

_E_PENDING: dict = {}
_E_WITHDRAWN: set = set()
_E_LAST: dict = {}
_E_LATEST: dict = {}


def enable_card_state() -> dict:
    with _LOCK:
        return {"enable_waiting": bool(_E_PENDING), "enable_last": dict(_E_LAST) or None}


def _e_finish(pid: str, outcome: str, why: str = "") -> None:
    with _LOCK:
        if _E_PENDING.get("id") == pid:
            _E_PENDING.clear()
        _E_WITHDRAWN.discard(pid)
        if _E_LATEST.get("id") not in (None, pid):
            return
        _E_LAST.clear()
        _E_LAST.update(outcome=outcome, why=why, at=time.time(),
                       message=ENABLE_LAST_WORDS.get(outcome, ""))
    _audit("web_search.enable_card", {"outcome": outcome})


def _e_decide(pid: str, gate: Callable, tier_of: Callable[[str], str]) -> None:
    try:
        v = gate(ACTION_ENABLE, {"text": ENABLE_CARD_TEXT, "what": "turn web search back on",
                                 "leaves_this_pc": False}, ENABLE_CARD_TEXT)
    except Exception as exc:
        return _e_finish(pid, "refused", f"the approval gate failed ({type(exc).__name__})")
    vtier = getattr(v, "tier", "unknown")
    allowed = getattr(v, "allowed", False) is True
    outcome = getattr(v, "outcome", None)
    if outcome is None:
        outcome = "approved" if (allowed and vtier == "ask") else "refused"
    if vtier != "ask" or tier_of(ACTION_ENABLE) != "ask":
        return _e_finish(pid, "refused",
                         f"the gate answered at tier {vtier!r}, which is not a person saying yes")
    if not (allowed and outcome == "approved"):
        if outcome in ("denied", "timed_out"):
            return _e_finish(pid, outcome)
        return _e_finish(pid, "refused", str(getattr(v, "reason", "refused")))
    with _SWITCH:
        with _LOCK:
            withdrawn = pid in _E_WITHDRAWN
        if withdrawn:
            return _e_finish(pid, "withdrawn")
        try:
            _save(enabled=True)
        except Exception as exc:
            return _e_finish(pid, "failed", type(exc).__name__)
        _e_finish(pid, "changed")


def request_enabled(on: bool, *, gate: Optional[Callable] = None,
                    tier_of: Optional[Callable[[str], str]] = None,
                    spawn: Optional[Callable] = None) -> tuple:
    """OFF: at once, from either app, never a card (it only narrows what Jarvis
    does), and a waiting ON card is withdrawn. ON: ONE approval card, and only a
    person's yes writes it."""
    gate = gate or _gate
    tier_of = tier_of or _tier
    spawn = spawn or _spawn
    if not on:
        with _SWITCH:
            with _LOCK:
                if _E_PENDING:
                    _E_WITHDRAWN.add(_E_PENDING["id"])
                    _E_PENDING.clear()
            if settings()["enabled"] is False:
                return 200, {"ok": True, "waiting": False,
                             "said": "Web search is already off.", **view()}
            try:
                _save(enabled=False)
            except Exception as exc:
                return 500, {"ok": False, "error": f"could not save ({type(exc).__name__})"}
        _audit("web_search.enabled", {"on": False})
        return 200, {"ok": True, "waiting": False,
                     "said": "Web search is off. Jarvis searches nothing.", **view()}
    if settings()["enabled"] is True:
        return 200, {"ok": True, "waiting": False, "said": "Web search is already on.",
                     **view()}
    tier = tier_of(ACTION_ENABLE)
    if tier != "ask":
        return 503, {"ok": False, "error": (
            f"{ACTION_ENABLE} is tier {tier!r} in jarvis-framework.toml; turning web search "
            f"back on needs a person to say yes, so it must be 'ask'")}
    with _LOCK:
        if _E_PENDING:
            return 202, {"ok": True, "waiting": True,
                         "said": "A card to turn web search back on is already waiting for "
                                 "your approval."}
        pid = _uuid.uuid4().hex
        _E_PENDING.update(id=pid, since=time.time())
        _E_LATEST["id"] = pid
    try:
        spawn(lambda: _e_decide(pid, gate, tier_of))
    except Exception:
        with _LOCK:
            _E_PENDING.clear()
        return 503, {"ok": False, "error": "could not raise the approval card"}
    return 202, {"ok": True, "waiting": True,
                 "said": "Waiting for your approval. Web search stays off until you approve "
                         "the card, on your PC or phone."}


def _reset_for_tests() -> None:
    with _LOCK:
        _PENDING.clear()
        _WITHDRAWN.clear()
        _LAST.clear()
        _LATEST.clear()
        _E_PENDING.clear()
        _E_WITHDRAWN.clear()
        _E_LAST.clear()
        _E_LATEST.clear()
    _DDG_LAST[0] = 0.0
    # The last-live-test record (D8) is state on disk as well as in memory: a
    # suite that leaves it behind would make the next test read a stale result.
    forget_last_tests()


# --------------------------------------------------------------------------
#   "Which search should I use?" - from the same words, without the model
# --------------------------------------------------------------------------

def explain(which: Optional[str] = None) -> str:
    """The answer to "which search should I use?" (which=None) or "why
    SearXNG?" / "what about Exa?" (which=an id, or one LEFT_OUT names)."""
    s = settings()
    now = s.get("provider")
    for x in LEFT_OUT:
        if which == x["id"]:
            return f"{x['label']}: {x['why']}"
    if which in PROVIDERS:
        out = f"{name(which)}: {WHY[which]}"
        if which == DEFAULT_PROVIDER:
            out += f" {DEFAULT_WHY}"
        if now == which:
            out += " It is the one Jarvis uses now."
        return out
    lines = [f"Jarvis can search the web six ways. Now it uses "
             f"{LABEL[now] if now else 'none'}."]
    if not now and s.get("why"):
        lines[0] += f" ({s['why']})"
    for pid in PROVIDERS:
        lines.append(f"- {LABEL[pid]}{' (the default)' if pid == DEFAULT_PROVIDER else ''}: "
                     f"{WHY[pid]}")
    for x in LEFT_OUT:
        lines.append(f"- {x['label']}: {x['why']}")
    lines.append(DEFAULT_WHY + " Change it in Settings, Web search, in either app, or say "
                 "\"use DuckDuckGo for web search\".")
    return "\n".join(lines)


def use(provider: str) -> str:
    """For "use DuckDuckGo for web search": the provider changed, in words.
    One that is left out is not chosen: its reason is said instead."""
    for x in LEFT_OUT:
        if provider == x["id"]:
            return f"{x['label']}: {x['why']} {offer_line(None)}"
    code, out = handle_settings({"provider": provider})
    return str(out.get("said") or out.get("error") or "")


# --------------------------------------------------------------------------
#   For the owner, in the backend folder
# --------------------------------------------------------------------------

USAGE = """\
py -3 jarvis_search.py key exa           save your Exa key (it is asked for, not shown)
py -3 jarvis_search.py key tavily        save your Tavily key
py -3 jarvis_search.py key brave         save your Brave Search key
py -3 jarvis_search.py key deepseek      save your DeepSeek key
py -3 jarvis_search.py forget-key exa    remove it from this PC (also: tavily, brave, deepseek)
py -3 jarvis_search.py status            which search is chosen, and which keys are saved
py -3 jarvis_search.py test              one test search for "wikipedia" with the chosen search
"""


def _main(argv, *, ask_secret=None, out=print) -> int:
    if not argv:
        out(USAGE)
        return 2
    cmd = argv[0]
    if cmd in ("key", "forget-key"):
        if len(argv) != 2 or argv[1] not in KEY_TARGETS:
            out("Say which: exa, tavily, brave or deepseek.")
            return 2
        prov = argv[1]
        if cmd == "forget-key":
            r = forget_key(prov)
        else:
            if ask_secret is None:
                import getpass
                ask_secret = getpass.getpass
            value = ask_secret(f"Paste your {name(prov)} key (it will not show), then "
                               f"press Enter: ")
            r = save_key(prov, value or "")
        out(r.get("said") or f"Not saved: {r.get('error')}.")
        return 0 if r.get("ok") else 1
    if cmd == "status":
        s = settings()
        out(f"Web search uses: {LABEL.get(s['provider'] or '', 'nothing')}"
            + (f" ({s['why']})" if s["why"] else ""))
        out(f"SearXNG address: {s['searxng_url']}")
        out(f"Ask before every web search: {'on' if s['ask_every_time'] else 'off'}")
        for prov in KEY_TARGETS:
            k = key_saved(prov)
            out(f"{name(prov)} key: "
                + ("saved" if k else "not saved" if k is False else "cannot be checked here"))
        return 0
    if cmd == "test":
        code, r = handle_test({})
        out(r.get("said", ""))
        return 0 if r.get("ok") else 1
    out(USAGE)
    return 2


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
