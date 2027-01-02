"""jarvis_web_tasks.py - doing a job on a website from start to finish
(2026-12-20, the owner's request: "please book a haircut at the evergreen
beauty school in everett wa for next wednesday", asked once, on the General
preset, should be able to work).

This module holds the RULES for that kind of job, each behind its own switch
in `[web_tasks]` of jarvis-framework.toml. Each switch is a Limits row
(jarvis_limits.LIMITS), so both apps draw it in Settings, Limits, and chat and
Atlas Live change it by asking. Every switch is OFF on a fresh install.

Part 1, "search, then book" (`[web_tasks] book_after_search`).

Before: a browser plan that ends in the click that sends a form was refused
outright when ANY other tool had read outside text in the same turn
(jarvis_agent.FORM_REVIEW_OUTSIDE). A web search counts, so "find the school
and book me in" could never work in one request. The rule exists for a real
reason: the words the form sends could be someone else's (a page or a mail
telling the model what to type), and a private read (a mail, a file, a note)
could end up typed into a stranger's website.

After, with the switch on, the final click may follow a read ONLY when every
condition below holds. Any one missing keeps the old refusal:

  1. The newest message is the owner's own, typed or said - not pasted, not
     shared, not added by the app - and no EARLIER turn of the conversation
     read outside text. (Unchanged from before.)
  2. Every other tool that read in this turn is a PUBLIC web read
     (`PUBLIC_WEB_READS`): a web search or a web page. A mail, a file, a note,
     the calendar, memory - anything private - still refuses, so nothing
     private can be typed into the form.
  3. The form's website is one whose address came from the owner's own words
     or from this turn's web search results (`site_origin`). A site that only
     a web page mentioned is refused: a page cannot send Atlas somewhere new.
     Since 2026-12-24 this one is checked for EVERY plan that types, chooses
     or sends, search or no search (`form_site_check`), before the first
     card: typing alone already gives a site the words.
  4. The final Submit card (jarvis_form_review.py, "ask" only, never "always
     allow") still shows the site, every word typed and a picture of the page.
     It now ALSO says how Atlas found the site and that it read web search
     results first, so the owner checks every word with that in mind.

So the safeguard is not removed, it is moved: from "never after any read" to
"only after public reads, only on a site the owner or the search named, and
only with a card that says so". Paying is not part of this: a form that
charges money is still left to the owner (docs/USER-GUIDE.md, "Booking and
buying").

Nothing here imports jarvis_agent: the agent calls these pure functions, and
tests call them directly.
"""
from __future__ import annotations

from typing import Callable, Iterable, Optional
from urllib.parse import urlparse

#: The table in jarvis-framework.toml that holds every switch of this module.
SECTION = "web_tasks"

#: Part 1's switch: `[web_tasks] book_after_search`. Off by default.
BOOK_AFTER_SEARCH_KEY = "book_after_search"
BOOK_AFTER_SEARCH_LIMIT = "web_book_after_search"

#: Tools whose reads are of the PUBLIC web and nothing of the owner's: a search
#: engine's results and pages the owner (or the search) named. A form may follow
#: them when the switch is on. Every other reading tool keeps the old refusal.
PUBLIC_WEB_READS = frozenset({"web_search", "read_web_page", "read_web_pages"})

#: The browser itself: its own reads of the form's site are already allowed
#: (the owner's rule of 2026-09-30) and are checked for "same site" elsewhere.
BROWSER_TOOL = "browser_control"

# -- words -------------------------------------------------------------------

#: The plan was refused because the switch is off, though every read was public.
REFUSED_SWITCH_OFF = (
    "refused: this plan ends in a click that sends a form, and Atlas searched the "
    "web earlier in this request. Nothing was opened and nobody was asked. To let "
    "Atlas search and then fill in a form in one request, turn on \"Fill in a form "
    "after a web search\" in Settings, Limits, or say \"turn on forms after a web "
    "search\". The form would still wait for your yes on its own card.")

#: The plan was refused because the site's address came from nowhere the owner
#: can vouch for.
REFUSED_SITE_UNKNOWN = (
    "refused: the form is on {site}, and that address did not come from your own "
    "words or from this request's web search results, so it may have come from a "
    "page Atlas read. Nothing was typed. Nothing was sent and nobody was asked. Ask "
    "again and name the website, or ask Atlas to search for it first.")

#: The first line of the Submit card when a public read came before it.
CARD_AFTER_SEARCH = (
    "Before this, Atlas read web search results in this request. Those are other "
    "people's words, so check that every word typed below is yours.")

FOUND_TYPED = "How Atlas found this site: you named it yourself."
FOUND_SEARCH = "How Atlas found this site: a web search result{title}."

#: On the FIRST card, for a site a search found and the owner did not name.
FIRST_CARD_SEARCH = ("A web search found this website; you did not name it. Check the "
                     "address before you say yes: {address}{title}")


# -- the switch ----------------------------------------------------------------

def _framework() -> dict:
    try:
        import jarvis_framework as fw
        return dict(fw.load_framework() or {})
    except Exception:
        return {}


def _switch(key: str, cfg: Optional[dict] = None) -> bool:
    """A `[web_tasks]` switch: True only for a real true. A missing file, a
    missing key or anything odd reads as OFF - the safe direction."""
    table = (cfg if cfg is not None else _framework()).get(SECTION)
    if not isinstance(table, dict):
        return False
    raw = table.get(key, False)
    return raw is True or str(raw).strip().lower() in ("true", "1", "on", "yes")


def book_after_search_on(cfg: Optional[dict] = None) -> bool:
    """Is "fill in a form after a web search" switched on?"""
    return _switch(BOOK_AFTER_SEARCH_KEY, cfg)


# -- what was read ---------------------------------------------------------------

def other_reads(read: Iterable[str]) -> list:
    """The reading tools of this turn other than the browser itself."""
    return [n for n in (read or ()) if n != BROWSER_TOOL]


def public_reads_only(read: Iterable[str]) -> bool:
    """True when there was at least one other read and EVERY one of them is a
    public web read. False for no reads at all (nothing to allow) and for any
    private read."""
    others = other_reads(read)
    return bool(others) and all(n in PUBLIC_WEB_READS for n in others)


# -- where the site came from ----------------------------------------------------

def _host(value) -> str:
    try:
        text = str(value or "").strip()
        if "://" not in text:
            text = "https://" + text
        return (urlparse(text).hostname or "").lower().strip(".")
    except Exception:
        return ""


def _bare(host: str) -> str:
    return host[4:] if host.startswith("www.") else host


def same_site(form_host: str, named_host: str) -> bool:
    """True when the form's host IS the named host, ignoring a leading "www.",
    or is a part of it ("book.school.edu" under "school.edu"). The other way
    round is NOT the same site: "school.edu" is not vouched for by a search
    result on "pages.school.edu.example.com"."""
    a, b = _bare(form_host), _bare(named_host)
    if not a or not b:
        return False
    return a == b or a.endswith("." + b)


def _hosts_in_words(words: str) -> list:
    """Host names the owner wrote: any word with a dot and a letter after it,
    or an address on their own network ("192.168.1.10", "localhost:8000")."""
    out = []
    for raw in (words or "").replace(",", " ").split():
        token = raw.strip("()[]<>\"'.!?;:")
        h = _host(token)
        if h == "localhost" or _IPV4.match(h):
            out.append(h)
            continue
        if "." not in token or not any(c.isalpha() for c in token.rsplit(".", 1)[-1]):
            continue
        if h and "." in h:
            out.append(h)
    return out


def site_origin(form_hosts: Iterable[str], *, owner_words: str = "",
                sources: Iterable[dict] = ()) -> tuple:
    """(ok, line) for the hosts a form plan works on.

    `owner_words` is the newest message's own words (typed or said by the owner
    only - jarvis_agent's `newest_own_words`), `sources` this turn's
    "where this came from" rows (jarvis_sources.py; a web search's results are
    rows of kind "web" with a "url"). Every host must be vouched for by one of
    the two; the line names how, for the card. Built only from those two inputs,
    never from a model's words or a page's."""
    hosts = [h for h in (_host(x) for x in (form_hosts or ())) if h]
    if not hosts:
        return False, ""
    typed = _hosts_in_words(owner_words)
    web = [(s.get("url"), s.get("title")) for s in (sources or ())
           if isinstance(s, dict) and s.get("kind") == "web" and s.get("url")]
    lines = []
    for h in hosts:
        if any(same_site(h, t) for t in typed):
            lines.append(FOUND_TYPED)
            continue
        hit = next(((u, t) for u, t in web if same_site(h, _host(u))), None)
        if hit is None:
            return False, h
        title = str(hit[1] or "").strip()
        lines.append(FOUND_SEARCH.format(title=(f', "{title[:80]}"' if title else "")))
    return True, lines[0] if len(set(lines)) == 1 else " ".join(dict.fromkeys(lines))


def refused_site_unknown(host: str) -> str:
    return REFUSED_SITE_UNKNOWN.format(site=host or "a website")


def form_site_check(addresses: Iterable[str], *, owner_words: str = "",
                    sources: Iterable[dict] = ()) -> tuple:
    """(refusal, lines for the FIRST card) for a plan that types, chooses or
    sends. `addresses` is every address the plan may do that on: the pages it
    names and the sites it allows. Every one must pass `site_origin`; one the
    owner did not name, found by this turn's search, is allowed and gets a
    line showing its address. No address at all is refused."""
    rows = list(sources or ())
    lines, hosts = [], []
    for address in addresses or ():
        host = _host(address)
        if not host or host in hosts:
            continue
        hosts.append(host)
        ok, found = site_origin([host], owner_words=owner_words, sources=rows)
        if not ok:
            return refused_site_unknown(host), []
        if found == FOUND_TYPED:
            continue
        title = next((str(r.get("title") or "").strip() for r in rows
                      if isinstance(r, dict) and r.get("kind") == "web"
                      and same_site(host, _host(r.get("url")))), "")
        lines.append(FIRST_CARD_SEARCH.format(
            address=str(address),
            title=f' (search result "{title[:80]}")' if title else ""))
    if not hosts:
        return refused_site_unknown(""), []
    return "", lines


# ============================================================================
#   Part 2: logins for named websites (`[web_tasks] site_logins`)
# ============================================================================
#
# The owner can give Atlas a login for a SPECIFIC website only. What that means:
#
#   * The username and password go into Windows Credential Manager (the desktop
#     keyring on Linux), one entry each, through jarvis_token_store - the same
#     store and the same no-plain-text rule as every other key (CLAUDE.md rule
#     3). They are typed by the owner on the PC's own card (the connect-account
#     card, kind "site_login"), never in the chat.
#   * The model never sees either value. It writes `<secret>site_username</secret>`
#     and `<secret>site_password</secret>` in a browser plan, and the browser
#     puts the real value in at the moment it types, only when the page it is ON
#     at that moment is that exact website (`login_for_host`: the host, with or
#     without "www.", and nothing else - not a subdomain, not a look-alike),
#     and only over https: nothing saved is ever typed on an http page. The
#     site's own sign-in page (/login, /signin...) does not stop the run while
#     the step is typing that login or sending it (2026-12-24).
#     jarvis_browser_control already keeps the value out of every result, log
#     and card (`_redact`, "saved secret ... typed and shown as dots").
#   * The FIRST time each saved login is used, a card asks (USE_ACTION); a yes
#     is remembered for that site only. Removing the login forgets the yes.
#   * When a page needs a login that is not saved, the same card that saves one
#     appears on the PC (`ask_for_login`), and the plan waits for it instead of
#     stopping; a "Cancel" or no answer stops it with nothing typed.
#   * The owner sees the list and removes one by asking, in chat or Atlas Live
#     ("what website logins have you saved", "forget my login for example.com").
#     Removing is at once: it only lets Atlas do less.
#   * ACCOUNT BY ACCOUNT (2026-12-26): "stop signing in to example.com" turns
#     one site off and keeps its login; "let Atlas sign in to example.com"
#     turns it back on, and the first-use card asks again before it is used.
#   * THE WARNING (2026-12-26): the first-use card and the save-a-login card say
#     that some sites forbid automated sign-in. `[web_tasks] sign_in_warning`
#     is ON unless the owner turns it off ("turn off the sign-in warning"),
#     which asks one card. It hides the sentence only; every card stays.
#   * STAYING SIGNED IN (2026-12-26), account by account and off until asked:
#     "stay signed in to example.com". Its first-use card asks again and says
#     what that means. After a sign-in that worked, that site's cookies (and no
#     other site's) are kept in `signed-in/<site>.bin`, scrambled with a key in
#     Credential Manager, and put back when Atlas next goes to the site. They go
#     when the site is turned off, forgotten, fails a sign-in, is signed out of,
#     or after STAY_DAYS unused. While one is kept, reading that site needs a
#     card, and the plan card says the steps run inside the account.
#   * ONE TRY, THEN STOP (2026-12-26): when a site does not accept a saved
#     password, that site is paused - nothing more is typed there until the
#     owner says to try again or saves a new password - so Atlas can never
#     keep guessing and lock the account. The same pause follows
#     MAX_UNCONFIRMED_TRIES passwords typed with no sign-in seen to work.
#
# The one plain-text file is `site-logins.json` in the settings folder: which
# sites have a login and whether their first use was approved. NEVER a username
# or a password.

SITE_LOGINS_KEY = "site_logins"
SITE_LOGINS_LIMIT = "web_site_logins"

#: The warning on the two cards that switch an account on, and its switch.
SIGNIN_WARNING_KEY = "sign_in_warning"
SIGNIN_WARNING_LIMIT = "web_sign_in_warning"
SIGNIN_WARNING = "Some sites forbid automated sign-in and can lock an account."

#: The two names a browser plan may use for a saved site login.
LOGIN_USER = "site_username"
LOGIN_PASS = "site_password"
LOGIN_NAMES = (LOGIN_USER, LOGIN_PASS)
_FIELD_OF = {LOGIN_USER: "username", LOGIN_PASS: "password"}

#: The gate action of the first-use card. Not in the gate's table on purpose:
#: an unknown action asks (unknown-risk-approvable.patch), which is what this
#: card must always do.
USE_ACTION = "use_site_login"

INDEX_NAME = "site-logins.json"
TARGET_PREFIX = "Jarvis/site-login/"
MAX_SITES = 50

#: Passwords typed at one site with no sign-in seen to work before it is paused.
MAX_UNCONFIRMED_TRIES = 3

#: Staying signed in: where the kept cookies live, their key, how long unused.
STAY_DIR = "signed-in"
STAY_KEY_TARGET = "Jarvis Backend/saved sign-ins key"
STAY_DAYS = 30
_STAY_MAGIC = b"JSIGN1\n"
_COOKIE_KEYS = ("name", "value", "domain", "path", "expires", "httpOnly", "secure",
                "sameSite")

#: How long a plan waits for the owner to type a missing login on the PC's card.
SIGNIN_WAIT_S = 300.0

import json as _json
import os as _os
import re as _re
import threading as _threading
import time as _time
from pathlib import Path as _Path

_INDEX_LOCK = _threading.RLock()
_IPV4 = _re.compile(r"^(?:\d{1,3}\.){3}\d{1,3}$")
_DOMAIN_OK = _re.compile(r"^(?=.{4,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


def site_logins_on(cfg: Optional[dict] = None) -> bool:
    """Is "logins for named websites" switched on?"""
    return _switch(SITE_LOGINS_KEY, cfg)


def sign_in_warning_on(cfg: Optional[dict] = None) -> bool:
    """Is the warning shown? Off only for a real "off": a missing file, a
    missing key or anything odd reads as ON - the safe direction."""
    table = (cfg if cfg is not None else _framework()).get(SECTION)
    raw = table.get(SIGNIN_WARNING_KEY, True) if isinstance(table, dict) else True
    return not (raw is False or str(raw).strip().lower() in ("false", "0", "off", "no"))


def normal_domain(text) -> str:
    """The site a login belongs to: the host name, lower case, without a
    leading "www.". "" for anything that is not a plain public host name (an
    address with a password in it, an IP address, a single word)."""
    raw = str(text or "").strip()
    if not raw or "@" in raw.split("/", 3)[2 if "://" in raw else 0]:
        return ""
    host = _bare(_host(raw))
    return host if _DOMAIN_OK.match(host) else ""


def target(domain: str, field: str) -> str:
    """The Credential Manager entry for one half of one site's login."""
    return f"{TARGET_PREFIX}{domain}/{field}"


def _config_dir() -> _Path:
    for name in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
        raw = _os.environ.get(name)
        if raw:
            return _Path(raw)
    try:
        import jarvis_framework
        return _Path(jarvis_framework.CONFIG_DIR)
    except Exception:
        return _Path.home() / ".openjarvis"


def _index_path() -> _Path:
    return _config_dir() / INDEX_NAME


def _load_index() -> dict:
    try:
        doc = _json.loads(_index_path().read_text(encoding="utf-8"))
    except Exception:
        return {}
    sites = doc.get("sites") if isinstance(doc, dict) else None
    out = {}
    for dom, row in (sites or {}).items():
        d = normal_domain(dom)
        if d and isinstance(row, dict):
            out[d] = {"added": float(row.get("added") or 0),
                      "first_use_ok": row.get("first_use_ok") is True,
                      "off": row.get("off") is True,
                      "stay": row.get("stay") is True,
                      "failed_at": float(row.get("failed_at") or 0),
                      "tries": int(row.get("tries") or 0),
                      "page": str(row.get("page") or "")}
    return out


def _save_index(sites: dict) -> None:
    path = _index_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(_json.dumps({"sites": sites}, indent=1, sort_keys=True),
                   encoding="utf-8")
    _os.replace(tmp, path)


def saved_sites() -> list:
    """The websites with a saved login, sorted, with whether their first use was
    approved, whether the owner turned one off, and when a sign-in last failed
    (0 = not paused). Names only: no username, no password, no store read."""
    with _INDEX_LOCK:
        sites = _load_index()
    return [{"site": d, "first_use_ok": r["first_use_ok"], "added": r["added"],
             "off": r["off"], "failed_at": r["failed_at"], "stay": r["stay"]}
            for d, r in sorted(sites.items())]


def has_login(domain: str) -> bool:
    d = normal_domain(domain)
    with _INDEX_LOCK:
        return bool(d) and d in _load_index()


def login_for_host(host: str) -> str:
    """The saved site this page is EXACTLY on, or "". "www." is ignored; a
    subdomain is a different site."""
    d = normal_domain(host)
    return d if d and has_login(d) else ""


def _store(target_name: str, store_factory=None):
    import jarvis_token_store as TS
    if store_factory is not None:
        return store_factory(target_name)
    return TS.default_store(target_name)


def store_login(domain: str, username: str, password: str, *, store_factory=None) -> dict:
    """Save one site's login: both halves into the store, then the site's name
    into the index. Raises ValueError (plain words) when the site or a value is
    not usable, and the store's own error when it refuses - nothing is then
    kept anywhere. Returns {"site", "saved_to"} - names, never a value."""
    d = normal_domain(domain)
    if not d:
        raise ValueError("That is not a website address Atlas can keep a login for.")
    if not str(username or "").strip() or not str(password or "").strip():
        raise ValueError("Both the username and the password are needed; nothing was saved.")
    with _INDEX_LOCK:
        sites = _load_index()
        if d not in sites and len(sites) >= MAX_SITES:
            raise ValueError(f"Atlas keeps logins for at most {MAX_SITES} websites; "
                             "forget one first. Nothing was saved.")
    import jarvis_token_store as TS
    saved = []
    for field, value in (("username", username), ("password", password)):
        name = target(d, field)
        st = _store(name, store_factory)
        TS.store_secret(name, str(value), store=st)
        saved.append(name)
    with _INDEX_LOCK:
        sites = _load_index()
        page = (sites.get(d) or {}).get("page") or ""
        sites[d] = {"added": _time.time(), "first_use_ok": False, "page": page}
        _save_index(sites)
    _end_sign_in(d)                 # a new password starts from a clean sign-in
    return {"site": d, "saved_to": saved}


def forget_login(domain: str, *, store_factory=None) -> bool:
    """Delete one site's login from the store and the index, and with it the
    first-use yes. True when there was one. Removing only lets Atlas do less,
    so it never asks."""
    d = normal_domain(domain)
    if not d:
        return False
    had = False
    for field in ("username", "password"):
        try:
            st = _store(target(d, field), store_factory)
            if not isinstance(st, Exception) and st.delete():
                had = True
        except Exception:
            pass
    with _INDEX_LOCK:
        sites = _load_index()
        if d in sites:
            had = True
            sites.pop(d)
            _save_index(sites)
    _end_sign_in(d)
    return had


def _mark_first_use(domain: str) -> None:
    with _INDEX_LOCK:
        sites = _load_index()
        if domain in sites:
            sites[domain]["first_use_ok"] = True
            _save_index(sites)


def _change(domain: str, change: Callable[[dict], None]) -> bool:
    """Apply `change` to one saved site's row. False when there is no such site."""
    with _INDEX_LOCK:
        sites = _load_index()
        if domain not in sites:
            return False
        change(sites[domain])
        _save_index(sites)
        return True


def stop_site(domain: str) -> bool:
    """Turn one account off and keep its login. Turning it back on asks the
    first-use card again. Only lets Atlas do less, so it never asks."""
    d = normal_domain(domain)
    done = _change(d, lambda r: r.update(off=True, stay=False, first_use_ok=False))
    if done:
        _end_sign_in(d)
    return done


def allow_site(domain: str) -> bool:
    """Undo stop_site() and clear a failed-sign-in pause. It approves nothing:
    a site that was off asks its first-use card again before anything is typed."""
    return _change(normal_domain(domain),
                   lambda r: r.update(off=False, failed_at=0.0, tries=0))


def _count_try(domain: str) -> None:
    _change(domain, lambda r: r.update(tries=r["tries"] + 1))


def sign_in_result(domain: str, outcome: str) -> None:
    """What the browser saw after it sent a saved password: "ok" (signed in, or
    the site went on to a second step only the owner can pass) or "failed"."""
    d = normal_domain(domain)
    if outcome == "ok":
        _change(d, lambda r: r.update(failed_at=0.0, tries=0))
    elif outcome == "failed":
        _change(d, lambda r: r.update(failed_at=_time.time()))
        _end_sign_in(d)


def _blocked_words(domain: str, row: dict, field: str) -> str:
    """Why nothing may be typed for this account just now, or ""."""
    if row.get("off"):
        return (f"You turned off signing in to {domain}, so nothing was typed. Say "
                f"\"let Atlas sign in to {domain}\" to turn it back on.")
    if row.get("failed_at") or (field == "password"
                                and row.get("tries", 0) >= MAX_UNCONFIRMED_TRIES):
        return (f"Signing in to {domain} did not work last time, so Atlas has stopped "
                "trying, to avoid locking your account. Check the password on the site, "
                f"then say \"save a login for {domain}\" or \"let Atlas sign in to "
                f"{domain}\".")
    return ""


# -- staying signed in ----------------------------------------------------------

def stay_site(domain: str) -> bool:
    """Ask to stay signed in to one saved site. It approves nothing: the
    first-use card asks again, and says so, before anything is kept."""
    return _change(normal_domain(domain),
                   lambda r: r.update(stay=True, first_use_ok=False))


def unstay_site(domain: str) -> bool:
    """Stop staying signed in and throw the kept sign-in away. At once."""
    d = normal_domain(domain)
    done = _change(d, lambda r: r.update(stay=False))
    if done:
        _end_sign_in(d)
    return done


def stays_signed_in(domain: str) -> bool:
    """May this site's sign-in be kept and put back just now?"""
    d = normal_domain(domain)
    with _INDEX_LOCK:
        row = _load_index().get(d)
    return bool(row and row["stay"] and row["first_use_ok"] and not row["off"]
                and not row["failed_at"] and site_logins_on())


def stay_site_for_host(host: str) -> str:
    """The stay-signed-in site `host` belongs to (itself or a subdomain), or ""."""
    h = str(host or "").strip().lower().rstrip(".")
    with _INDEX_LOCK:
        names = [d for d, r in _load_index().items() if r["stay"]]
    return next((d for d in names if (h == d or h.endswith("." + d))
                 and stays_signed_in(d)), "")


def _session_path(domain: str) -> _Path:
    return _config_dir() / STAY_DIR / f"{domain}.bin"


def _session_key(create: bool, store_factory=None) -> Optional[bytes]:
    """The 32-byte key, or None. Never logged; lives only in the key store."""
    import base64
    import secrets
    try:
        import jarvis_token_store as TS
        st = _store(STAY_KEY_TARGET, store_factory)
        if isinstance(st, Exception):
            return None
        text = TS.resolve_secret("", STAY_KEY_TARGET, environ={}, store=st)
        if not text and create:
            text = base64.b64encode(secrets.token_bytes(32)).decode("ascii")
            TS.store_secret(STAY_KEY_TARGET, text, store=st)
        key = base64.b64decode(text or "", validate=True)
        return key if len(key) == 32 else None
    except Exception:                               # noqa: BLE001 - absent means absent
        return None


def _belongs(cookie: dict, domain: str) -> bool:
    bare = str(cookie.get("domain") or "").lstrip(".").lower()
    return bare == domain or bare.endswith("." + domain)


def save_sign_in(domain: str, cookies: Iterable[dict], *, store_factory=None) -> bool:
    """Keep this site's cookies, scrambled. Only this site's (and its
    subdomains'); nothing at all unless it may stay signed in; never in plain
    text - without a key or the encryption library nothing is written."""
    d = normal_domain(domain)
    if not d or not stays_signed_in(d):
        return False
    mine = [{k: c[k] for k in _COOKIE_KEYS if k in c}
            for c in (cookies or ()) if isinstance(c, dict) and _belongs(c, d)]
    if not mine:
        return False
    key = _session_key(True, store_factory)
    if key is None:
        return False
    try:
        import secrets
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        nonce = secrets.token_bytes(12)
        plain = _json.dumps({"saved": _time.time(), "cookies": mine}).encode("utf-8")
        blob = _STAY_MAGIC + nonce + AESGCM(key).encrypt(nonce, plain,
                                                         b"signin|" + d.encode("utf-8"))
        path = _session_path(d)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(blob)
        _os.replace(tmp, path)
        return True
    except Exception:                               # noqa: BLE001 - sign in again next time
        return False


def load_sign_in(domain: str, *, store_factory=None) -> list:
    """The kept cookies for a site that may stay signed in, or []."""
    d = normal_domain(domain)
    if not d or not stays_signed_in(d):
        return []
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        raw = _session_path(d).read_bytes()
        key = _session_key(False, store_factory)
        if key is None or not raw.startswith(_STAY_MAGIC):
            return []
        body = raw[len(_STAY_MAGIC):]
        doc = _json.loads(AESGCM(key).decrypt(body[:12], body[12:],
                                              b"signin|" + d.encode("utf-8")))
        if _time.time() - float(doc.get("saved") or 0) > STAY_DAYS * 86400:
            _end_sign_in(d)
            return []
        return [c for c in doc.get("cookies") or [] if _belongs(c, d)]
    except Exception:                               # noqa: BLE001 - missing or damaged
        return []


def _end_sign_in(domain: str) -> None:
    """Delete one site's kept sign-in, and drop cookies from open task tabs."""
    if not domain:
        return
    try:
        _session_path(domain).unlink()
    except OSError:
        pass
    drop_open_sign_ins()


def drop_open_sign_ins() -> None:
    try:
        import jarvis_browser_control as B
        B.drop_sign_ins()
    except Exception:                               # noqa: BLE001 - no browser here
        pass


def stay_hook(store_factory=None):
    """The `stay` hook for jarvis_browser_control.run(), or None when no saved
    site is set to stay signed in."""
    with _INDEX_LOCK:
        if not any(r["stay"] for r in _load_index().values()):
            return None
    import types
    return types.SimpleNamespace(
        site=stay_site_for_host,
        restore=lambda d: load_sign_in(d, store_factory=store_factory),
        keep=lambda d, cookies: save_sign_in(d, cookies, store_factory=store_factory))


def _read_value(domain: str, field: str, store_factory=None) -> str:
    import jarvis_token_store as TS
    name = target(domain, field)
    st = _store(name, store_factory)
    if isinstance(st, Exception):
        return ""
    return TS.resolve_secret("", name, environ={}, store=st)


def _said_yes(verdict) -> bool:
    if getattr(verdict, "allowed", False) is not True:
        return False
    outcome = getattr(verdict, "outcome", None)
    if outcome is not None:
        return outcome == "approved"
    return getattr(verdict, "tier", None) == "ask"


def first_use_prompt(domain: str) -> str:
    with _INDEX_LOCK:
        stay = (_load_index().get(domain) or {}).get("stay")
    kept = (f"Atlas will also stay signed in to {domain}: the sign-in is kept on this PC, "
            "scrambled, and a program running under your Windows user could use it. "
            if stay else "")
    return (kept and f"Use your saved login for {domain} and stay signed in? " + kept
            + (SIGNIN_WARNING if sign_in_warning_on() else "")) or (f"Use your saved login for {domain}? Atlas types it only on {domain} itself, "
            "and never sees the password. "
            + (SIGNIN_WARNING + " " if sign_in_warning_on() else "")
            + "You are asked this once for this website.")


def make_secrets(checker: Optional[Callable] = None, *,
                 ask_for_login: Optional[Callable[[str], bool]] = None,
                 store_factory=None, notes: Optional[list] = None) -> Callable:
    """The `secrets(name, host)` hook for jarvis_browser_control.run().

    Answers only LOGIN_NAMES, only while the switch is on, only for the exact
    site the page is on now. A missing login asks the owner on the PC's card
    (`ask_for_login(domain) -> saved?`). The first use of each saved login
    asks `checker(USE_ACTION, detail, prompt)` once. Any refusal returns None,
    which stops the run with nothing typed; `notes` collects the plain reason
    for the owner (never a value)."""
    said = notes if notes is not None else []
    approved_now: set = set()

    def note(words: str):
        if words not in said:
            said.append(words)

    def secrets(name: str, host: str):
        field = _FIELD_OF.get(name)
        if field is None:
            return None
        if not site_logins_on():
            note("Logins for websites are switched off, so nothing was typed. Turn on "
                 "\"Logins for websites\" in Settings, Limits, or say \"turn on website "
                 "logins\".")
            return None
        domain = normal_domain(host)
        if not domain:
            return None
        if not has_login(domain):
            got = False
            if ask_for_login is not None:
                try:
                    got = bool(ask_for_login(domain))
                except Exception:
                    got = False
            if not got or not has_login(domain):
                note(f"There is no saved login for {domain}, so nothing was typed. Say "
                     f"\"save a login for {domain}\" and type it on the card on your PC.")
                return None
            approved_now.add(domain)        # typed on the PC's card just now: that IS the yes
            _mark_first_use(domain)
        with _INDEX_LOCK:
            row = _load_index().get(domain) or {}
        blocked = _blocked_words(domain, row, field)
        if blocked:
            note(blocked)
            return None
        if not row.get("first_use_ok") and domain not in approved_now:
            if checker is None:
                note(f"Atlas could not ask you about your saved login for {domain}, so "
                     "nothing was typed.")
                return None
            try:
                verdict = checker(USE_ACTION,
                                  {"text": first_use_prompt(domain), "site": domain,
                                   "leaves_this_pc": True},
                                  f"use your saved login for {domain}")
            except Exception:
                verdict = None
            if not _said_yes(verdict):
                note(f"You did not say yes to using your saved login for {domain}, so "
                     "nothing was typed.")
                return None
            approved_now.add(domain)
            _mark_first_use(domain)
        value = _read_value(domain, field, store_factory)
        if not value:
            note(f"Your saved login for {domain} could not be read from this PC's "
                 "keyring, so nothing was typed.")
            return None
        if field == "password":
            _count_try(domain)      # before the value leaves, so a crash still counts
        return value

    def may_sign_in(host: str, names: list) -> bool:
        """May the browser go on at a sign-in page of `host` to type `names`
        (jarvis_browser_control._may_sign_in)? Only the two site-login names,
        with the switch on, and a login saved or a card that can save one. It
        reads no value and asks nothing."""
        domain = normal_domain(host)
        return bool(domain) and all(n in _FIELD_OF for n in names) and site_logins_on() \
            and (has_login(domain) or ask_for_login is not None)

    def result(host: str, outcome: str) -> None:
        domain = normal_domain(host)
        sign_in_result(domain, outcome)
        if outcome == "failed":
            note(_blocked_words(domain, {"failed_at": 1}, "password"))

    secrets.may_sign_in = may_sign_in
    secrets.sign_in_result = result
    return secrets


def wait_for_login(domain: str, *, raise_card: Callable[[str], str],
                   still_waiting: Callable[[str], bool],
                   timeout: float = SIGNIN_WAIT_S, poll: float = 1.0,
                   sleep=_time.sleep, clock=_time.monotonic) -> bool:
    """Raise the PC's "save a login" card for `domain` and wait until it is
    saved (True), or the card is gone - cancelled, expired - or the wait runs
    out (False). `raise_card(domain) -> card_id`, `still_waiting(card_id)`."""
    try:
        card_id = raise_card(domain)
    except Exception:
        return False
    end = clock() + max(0.0, float(timeout))
    while clock() < end:
        if has_login(domain):
            return True
        if not still_waiting(card_id):
            return has_login(domain)
        sleep(poll)
    return has_login(domain)


# -- "sign me in": one step, one card, fixed code --------------------------------
#
# No model plans anything here. One card, then: open the site's sign-in page in
# the visible window, check the address is that very site, type the saved login
# once, press the sign-in button, look at what happened. Every click goes
# through jarvis_browser_control.run(), so its stops (captcha, second step,
# another site, one try) are the same ones.

SIGNIN_SESSION = "signin"
_SIGNIN_LOCK = _threading.Lock()
_USER_BOX = _re.compile(r"e-?mail|user ?name|user ?id|log ?in|sign[- ]?in|account|phone|"
                        r"mobile|member", _re.I)
#: The button that sends it: a "sign in" name wins over a "continue" one.
_GO_BUTTONS = (_re.compile(r"^(?:sign ?in|log ?in|log ?on|sign ?on)(?: now| securely)?$", _re.I),
               _re.compile(r"^(?:continue|next|submit)$", _re.I))


def sign_in_page(domain: str) -> str:
    """Where this site's sign-in page is: the address the owner gave, else /login."""
    d = normal_domain(domain)
    with _INDEX_LOCK:
        row = _load_index().get(d) or {}
    page = row.get("page") or ""
    return page if normal_domain(page) == d and page.startswith("https://") else (
        f"https://{d}/login")


def set_sign_in_page(domain: str, address: str) -> bool:
    """Remember a sign-in page address. It must be https on that very site; a
    "?..." or "#..." tail is dropped (it can carry a token). False otherwise."""
    d = normal_domain(domain)
    address = str(address or "").strip()
    if not d or not address.lower().startswith("https://") or normal_domain(address) != d:
        return False
    address = address.split("#", 1)[0].split("?", 1)[0]
    return _change(d, lambda r: r.update(page=address))


def _browser_tool_on() -> bool:
    table = _framework().get("tools")
    enabled = table.get("enabled") if isinstance(table, dict) else None
    return "browser_control" in (enabled or [])


def _sign_in_card(domain: str, page: str) -> str:
    with _INDEX_LOCK:
        stay = (_load_index().get(domain) or {}).get("stay")
    return (f"Sign in to {domain} now? Atlas opens {page} in its own window on this PC, "
            "types your saved login there once and presses the sign-in button. It stops "
            "at a captcha or a code and leaves the window to you."
            + (f" It will stay signed in to {domain}: the sign-in is kept on this PC, "
               "scrambled, and a program running under your Windows user could use it."
               if stay else "")
            + (" " + SIGNIN_WARNING if sign_in_warning_on() else ""))


def _sign_in_boxes(look: dict) -> tuple:
    """(user boxes, password boxes, the buttons that could send them)."""
    usable = [e for e in (look.get("elements") or []) if e.get("enabled", True)]
    pw = [e for e in usable if e.get("password")]
    users = [e for e in usable if not e.get("password")
             and str(e.get("role")) in ("textbox", "combobox")
             and _USER_BOX.search(str(e.get("name") or ""))
             and "search" not in str(e.get("name") or "").lower()]
    go: list = []
    for rx in _GO_BUTTONS:
        go = [e for e in usable if str(e.get("role")) == "button"
              and rx.match(" ".join(str(e.get("name") or "").split()))]
        if go:
            break
    return users, pw, go


def sign_in_now(domain: str, *, checker: Optional[Callable] = None,
                raise_card: Optional[Callable] = None, store_factory=None,
                hooks: Optional[dict] = None) -> str:
    """Sign in to one saved site after one card. Returns the plain words for the
    owner. `hooks` (read / act / observe) are for tests; real use passes none."""
    d = normal_domain(domain)
    if not d:
        return (f"\"{str(domain)[:80]}\" is not a website address. Say it like "
                "example.com. Nothing was done.")
    if not site_logins_on():
        return ("Logins for websites are switched off. Say \"turn on website logins\" "
                "first. Nothing was done.")
    if not has_login(d):
        said = handle_login_words(f"save a login for {d}", raise_card=raise_card)
        return f"There is no saved login for {d} yet. {said} Then say \"sign me in to {d}\"."
    with _INDEX_LOCK:
        row = _load_index().get(d) or {}
    if row.get("off"):
        return (f"Signing in to {d} is turned off. Say \"let Atlas sign in to {d}\" "
                "first. Nothing was done.")
    if row.get("failed_at") or row.get("tries", 0) >= MAX_UNCONFIRMED_TRIES:
        return _blocked_words(d, row, "password") + " Nothing was done."
    if not _browser_tool_on():
        return ("Browser control is switched off, so Atlas has no window to sign in with. "
                "Turn it on in Settings, Tools, then ask again. Nothing was done.")
    if not _SIGNIN_LOCK.acquire(blocking=False):
        return "Atlas is already signing in somewhere. Ask again when that is done."
    try:
        page = sign_in_page(d)
        if checker is None:
            import jarvis_gate
            checker = lambda a, detail, prompt: jarvis_gate.check(a, detail, prompt=prompt)
        try:
            verdict = checker(USE_ACTION, {"text": _sign_in_card(d, page), "site": d,
                                           "leaves_this_pc": True}, f"sign in to {d}")
        except Exception:
            return "Atlas could not ask you just now, so nothing was done."
        if not _said_yes(verdict) or getattr(verdict, "tier", "ask") != "ask":
            return f"You did not say yes, so Atlas did not sign in to {d}."
        _mark_first_use(d)                  # this card IS the first-use yes
        return _do_sign_in(d, page, store_factory=store_factory, hooks=hooks or {})
    except Exception as exc:
        return (f"Signing in to {d} stopped on a problem ({type(exc).__name__}). "
                "Check the window on your PC.")
    finally:
        _SIGNIN_LOCK.release()


def _do_sign_in(d: str, page: str, *, store_factory, hooks: dict) -> str:
    import jarvis_browser_control as B
    notes: list = []
    secrets = make_secrets(None, store_factory=store_factory, notes=notes)
    stay = stay_hook(store_factory)
    read = hooks.get("read") or B._default_read
    goal = f"sign in to {d}"
    finish = "The window on your PC is yours to finish in."

    def go(requests: list) -> dict:
        p = B.plan(goal, SIGNIN_SESSION, requests, allowed_domains=[d], read=hooks.get("read"))
        if p.refusal:
            return {"ok": False, "reason": p.refusal["why"], "done": []}
        if p.unmatched:
            return {"ok": False, "reason": "the page's boxes could not be told apart",
                    "done": []}
        return B.run(p, approved=True, secrets=secrets, stay=stay, expect_login=True,
                     **hooks)

    def req(action: str, element: Optional[dict] = None, value: Optional[str] = None) -> dict:
        out = {"action": action, "why": goal}
        if element:
            out.update(role=element["role"], name=element["name"])
        if value is not None:
            out["value"] = value
        return out

    out = go([req("navigate", value=page)])
    if not out.get("ok"):
        return f"Atlas could not open the sign-in page: {out.get('reason')}. Nothing was typed."
    typed_user = False
    for _turn in range(2):                  # some sites ask for the name first
        look = read(SIGNIN_SESSION) or {}
        url = str(look.get("url") or "")
        if not url.startswith("https://") or normal_domain(url) != d:
            return (f"The sign-in page is not on {d} itself, so nothing was typed there. "
                    + finish)
        if B._owner_challenge(look) in ("captcha", "unusual"):
            B._mark_waiting(SIGNIN_SESSION, B._owner_challenge(look), url, look)
            return f"{d} is asking for a check only you can pass. " + finish
        users, pw, buttons = _sign_in_boxes(look)
        if not users and not pw:
            return (f"I found no sign-in boxes, so nothing was typed. You may already be "
                    f"signed in to {d}. If its sign-in page is somewhere else, say \"the "
                    f"sign-in page for {d} is\" and the address.")
        if len(users) > 1 or len(pw) > 1 or len(buttons) != 1 or (typed_user and not pw):
            return ("I could not tell for sure which boxes and button are the sign-in ones, "
                    "so I stopped rather than guess. " + finish)
        requests = []
        if users:
            requests.append(req("type", users[0], "<secret>site_username</secret>"))
        if pw:
            requests.append(req("type", pw[0], "<secret>site_password</secret>"))
        out = go(requests + [req("click", buttons[0])])
        clicked = any(s.get("action") == "click" for s in out.get("done") or [])
        if not clicked:
            why = " ".join(notes) or str(out.get("reason") or "")
            return f"Atlas stopped before the sign-in button: {why} " + finish
        if pw:
            look = read(SIGNIN_SESSION) or {}
            seen = B._signin_outcome(look, url)
            if seen == "failed":
                return (f"{d} did not accept the sign-in. Atlas tried once and will not try "
                        f"again until you say \"try signing in to {d} again\". " + finish)
            if B._owner_challenge(look) == "unusual":
                return (f"{d} took your password and now wants a code or a second step "
                        "that only you can do. " + finish)
            if seen == "ok":
                kept = " Atlas stays signed in there." if stays_signed_in(d) else ""
                return f"Signed in to {d}.{kept}"
            return ("I typed your login once and pressed the button, but I cannot tell "
                    "whether it worked. Check the window on your PC.")
        typed_user = True
    return "The site did not ask for a password, so I stopped. " + finish


# -- chat words for the list ----------------------------------------------------

def list_words() -> str:
    sites = saved_sites()
    state = "on" if site_logins_on() else "off"
    if not sites:
        return (f"No website logins are saved. Logins for websites are switched {state}. "
                "To add one, say \"save a login for\" and the website, then type it on the "
                "card on your PC.")
    names = ", ".join(s["site"] for s in sites)
    off = [s["site"] for s in sites if s["off"]]
    failed = [s["site"] for s in sites if s["failed_at"] and not s["off"]]
    waiting = [s["site"] for s in sites
               if not s["first_use_ok"] and not s["off"] and not s["failed_at"]]
    tail = (" Atlas will ask you before it uses " + ", ".join(waiting) + " the first time."
            if waiting else "")
    if off:
        tail += " Turned off: " + ", ".join(off) + "."
    if failed:
        tail += (" Stopped after a sign-in that did not work: " + ", ".join(failed) + ".")
    stay = [s["site"] for s in sites if s["stay"]]
    if stay:
        tail += " Stays signed in: " + ", ".join(stay) + "."
    return (f"Saved website logins ({len(sites)}): {names}. Logins for websites are switched "
            f"{state}.{tail} Say \"forget my login for\" and the website to remove one.")


# -- the sentences: list, forget, save (chat and Atlas Live) ------------------

_SITE_WORDS = r"(?:website |web site |site |web )?"
_LIST_RX = _re.compile(
    r"^(?:what|which) " + _SITE_WORDS + r"logins (?:have you|do you have|did you) "
    r"(?:got )?saved\??$|^(?:list|show)(?: me)? (?:my |the )?(?:saved )?" + _SITE_WORDS +
    r"logins\??$|^(?:what|which) " + _SITE_WORDS + r"logins do you (?:know|keep|have)\??$")
_FORGET_RX = _re.compile(
    r"^(?:forget|remove|delete|drop) (?:my |the )?(?:saved )?(?:login|sign[- ]?in|password) "
    r"(?:for|on|to) (?P<site>\S+?)[.!]?$")
_STOP_RX = _re.compile(
    r"^(?:stop signing (?:in|into)|(?:do not|don't|never) sign (?:in|into)|"
    r"turn off (?:signing in|sign[- ]?in) (?:for|on))(?: to)? (?P<site>\S+\.\S+?)[.!]?$")
_ALLOW_RX = _re.compile(
    r"^(?:(?:let|allow) (?:atlas|you) (?:to )?sign (?:in|into)|"
    r"turn on (?:signing in|sign[- ]?in) (?:for|on)|try signing (?:in|into))"
    r"(?: to)? (?P<site>\S+\.\S+?)(?: again)?[.!]?$")
_STAY_RX = _re.compile(
    r"^(?:stay (?:signed|logged) in (?:to|on)|"
    r"keep (?:me|atlas|yourself) (?:signed|logged) in (?:to|on)) "
    r"(?P<site>\S+\.\S+?)[.!]?$")
_UNSTAY_RX = _re.compile(
    r"^(?:stop staying (?:signed|logged) in (?:to|on)|"
    r"(?:do not|don't) stay (?:signed|logged) in (?:to|on)|(?:sign|log) out of) "
    r"(?P<site>\S+\.\S+?)[.!]?$")
_WARNING = r"(?:the |my )?(?:automated )?(?:sign[- ]?in|login) warnings?"
_WARNING_RX = _re.compile(
    r"^(?:turn (?P<a>off|on) " + _WARNING + r"|turn " + _WARNING + r" (?P<b>off|on))[.!]?$")
_NOW_RX = _re.compile(
    r"^(?:sign|log) (?:me )?(?:in to|into|in on|in at|in)(?: to)? "
    r"(?P<site>[a-z0-9-]+(?:\.[a-z0-9-]+)+)(?: now)?[.!]?$")
_PAGE_RX = _re.compile(
    r"^(?:the )?(?:sign[- ]?in|log[- ]?in) page (?:for|of|on) (?P<site>\S+) is "
    r"(?P<page>https://\S+?)[.!]?$")
_SAVE_RX = _re.compile(
    r"^(?:save|add|keep|remember|store) (?:a |my |the )?(?:login|sign[- ]?in) "
    r"(?:for|on|to) (?P<site>\S+?)[.!]?$")


def parse_login_words(text) -> Optional[tuple]:
    """("list", "") / ("forget" | "save" | "stop" | "allow" | "stay" | "unstay" |
    "now", site) / ("page", site, address) / ("warning", "on" | "off"), or None.
    Whole sentences only; anything else is not ours."""
    t = " ".join(str(text or "").lower().replace("\u2019", "'").split()).strip()
    t = _re.sub(r"^(?:hey )?(?:atlas)[, ]+", "", t)
    t = _re.sub(r"^(?:please |can you |could you )", "", t).rstrip("?. ")
    if _LIST_RX.match(t) or _LIST_RX.match(t + "?"):
        return ("list", "")
    m = _FORGET_RX.match(t)
    if m:
        return ("forget", m.group("site"))
    m = _PAGE_RX.match(t)
    if m:
        # The address keeps its own capitals: take it from the words as typed.
        whole = " ".join(str(text or "").split())
        at = whole.lower().rfind("https://")
        return ("page", m.group("site"), whole[at:].rstrip(".!? "))
    m = _NOW_RX.match(t)
    if m:
        # Only while logins are on; off, the sentence goes where it always did.
        return ("now", m.group("site")) if site_logins_on() else None
    m = _WARNING_RX.match(t)
    if m:
        return ("warning", m.group("a") or m.group("b"))
    for kind, rx in (("stay", _STAY_RX), ("unstay", _UNSTAY_RX), ("save", _SAVE_RX), ("stop", _STOP_RX), ("allow", _ALLOW_RX)):
        m = rx.match(t)
        if m:
            return (kind, m.group("site"))
    return None


def _set_warning(on: bool) -> str:
    """Through jarvis_limits, the same door as the apps' Limits screens: off
    asks one card, on is at once."""
    try:
        import jarvis_limits as LIM
        _code, out = LIM.change({"key": SIGNIN_WARNING_LIMIT, "value": on})
    except Exception:
        return "I could not change the sign-in warning just now. Nothing was changed."
    if not out.get("ok"):
        return str(out.get("error") or "Nothing was changed.")
    return ("Done. Atlas warns you again before it signs in to a new account." if on else
            "Done. The sign-in warning is off. Atlas still asks before it uses a login.")


def handle_login_words(text, *, raise_card: Optional[Callable] = None) -> Optional[str]:
    """The plain answer to one of these sentences, or None (not ours)."""
    got = parse_login_words(text)
    if got is None:
        return None
    kind, site = got[0], got[1]
    if kind == "list":
        return list_words()
    if kind == "warning":
        return _set_warning(site == "on")
    dom = normal_domain(site)
    if not dom:
        return (f"\"{site[:80]}\" is not a website address Atlas can keep a login for. "
                "Say it like example.com. Nothing was changed.")
    if kind == "now":
        return sign_in_now(dom, raise_card=raise_card)
    if kind == "page":
        if set_sign_in_page(dom, got[2]):
            return (f"Done. Atlas will use {sign_in_page(dom)} to sign in to {dom}. The card "
                    "shows the address before anything is typed.")
        return (f"That needs a saved login for {dom} and an https address on {dom} itself. "
                "Nothing was changed.")
    if kind == "forget":
        if forget_login(dom):
            return (f"Done. Your login for {dom} is deleted from this PC, and Atlas will "
                    "ask again before it uses a new one.")
        return f"There is no saved login for {dom}, so nothing was changed."
    if kind == "stop":
        if stop_site(dom):
            return (f"Done. Atlas will not sign in to {dom} until you turn it back on. "
                    "Your login is still saved.")
        return f"There is no saved login for {dom}, so there was nothing to turn off."
    if kind == "allow" and allow_site(dom):
        return (f"Atlas may try {dom} again. If it was off, a card asks you before the "
                "login is used.")
    if kind == "allow":
        return (f"There is no saved login for {dom} yet. Say \"save a login for {dom}\" "
                "first. Nothing was changed.")
    if kind == "unstay":
        if unstay_site(dom):
            return (f"Done. Atlas threw away its saved sign-in for {dom} and will sign in "
                    "fresh from now on.")
        return f"There is no saved login for {dom}, so nothing was changed."
    if kind == "stay":
        with _INDEX_LOCK:
            row = _load_index().get(dom)
        if row is None:
            return (f"There is no saved login for {dom} yet. Say \"save a login for {dom}\" "
                    "first. Nothing was changed.")
        if row["off"]:
            return (f"Signing in to {dom} is turned off. Say \"let Atlas sign in to {dom}\" "
                    "first. Nothing was changed.")
        stay_site(dom)
        return (f"A card will ask you the next time Atlas signs in to {dom}. After your yes "
                "it stays signed in there.")
    if not site_logins_on():
        return ("Logins for websites are switched off. Turn them on in Settings, Limits, or "
                "say \"turn on website logins\", then ask again. Nothing was changed.")
    if raise_card is None:
        try:
            import jarvis_connect_account as CA
            raise_card = CA.raise_site_login_card
        except Exception:
            return "This PC cannot show the login card yet. Nothing was changed."
    try:
        raise_card(dom, "You asked to save a login for this website.")
    except Exception as exc:
        words = str(exc).strip()
        return words if words else "The login card could not be shown. Nothing was changed."
    return (f"A card for your {dom} login is waiting on your PC. Type it there: it never "
            "goes through the chat, and Atlas asks you once before it first uses it.")


# ============================================================================
#   Part 3: tools that turn on by themselves for the task (`[web_tasks] auto_tools`)
# ============================================================================
#
# Before: a request that needed a tool that was switched off got the sentence
# "it is switched off, Settings, Tools turns it on", and the owner had to go and
# do that, then ask again.
#
# Since 2026-12-29 (the owner: "make it a setting", default "ask me first"):
# with the switch OFF every needed tool, low-risk ones too, gets the Tools
# page's own card; with it ON the low-risk ones switch on by themselves for one
# request, as described below. The owner's OWN newest words (typed or said - never
# pasted text, a page or a mail) are matched against `TASK_TOOLS`:
#
#   * a LOW-RISK tool the task needs (`LOW_RISK_TOOLS`: searching or reading the
#     public web, the calculator, Atlas's own feature list...) is turned on for
#     THIS request only. Nothing is written; the next request starts as before.
#     Each of these still raises its own card where it always did (a web page
#     read asks per address).
#   * a tool that touches privacy (`ASK_FIRST_TOOLS`: working a website with your
#     sign-ins, your mail, calendar, files, home, phone, messages, money) is
#     never turned on silently: Atlas shows the Tools page's own card for that
#     tool (enable_reading_tool, Windows Hello or the phone's fingerprint) with
#     one line on top saying which request needs it. A yes is remembered - the
#     tool stays on, exactly as if the owner had switched it on in Settings,
#     Tools - and a no is remembered for the rest of that chat.
#
# At most MAX_ASKS_PER_MESSAGE such cards per message. Nothing here approves a
# USE of any tool: each use is still decided by "Ask me first".

AUTO_TOOLS_KEY = "auto_tools"
AUTO_TOOLS_LIMIT = "web_auto_tools"
MAX_ASKS_PER_MESSAGE = 2

LOW_RISK_TOOLS = frozenset({
    "web_search", "read_web_page", "read_web_pages", "calculator", "feature_guide",
    "coming_up", "github_search", "quiz_me",
})

#: Tools that touch privacy, with the plain words the card's first line uses.
ASK_FIRST_TOOLS = {
    "browser_control": "work a website for you in a browser, including signing in",
    "email_check": "read your email",
    "draft_email": "save an email draft for you",
    "send_email": "send an email for you",
    "calendar_read": "read your calendar",
    "my_files": "search and read your files",
    "file_read": "read one of your files",
    "home_read": "read your home devices",
    "home_control": "switch your home devices",
    "control_phone": "work an app on your phone",
    "control_computer": "click and type in a program on this PC",
    "send_text_message": "text one of your contacts",
    "send_message": "write a message in Slack or a phone app",
    "my_spending": "read your bank spending",
}

#: The same plain words for the low-risk tools, for the "ask me first" card.
LOW_RISK_WORDS = {
    "web_search": "search the web",
    "read_web_page": "read a web page",
    "read_web_pages": "read web pages",
    "calculator": "work out a sum",
    "github_search": "search GitHub",
}

#: What a task's words say it needs. Whole words, plain patterns; the first
#: tool of each row is the one the task cannot do without.
TASK_TOOLS = (
    (_re.compile(r"\b(?:book|booking|reserve|reservation|make an appointment|"
                 r"schedule (?:a|an|my) (?:haircut|appointment|visit|table)|sign me up|"
                 r"register (?:me )?for|fill (?:in|out) (?:the|a|this) form|check in online)\b",
                 _re.I),
     ("browser_control", "web_search")),
    (_re.compile(r"\b(?:on|at) (?:the )?(?:website|site|web page)\b|\blog ?in to\b|"
                 r"\bsign ?in to\b", _re.I),
     ("browser_control",)),
    (_re.compile(r"\b(?:read|open|summari[sz]e|what does) (?:this|that|the) "
                 r"(?:page|link|article|web ?page)\b|https?://\S+", _re.I),
     ("read_web_page",)),
    (_re.compile(r"\b(?:search|look up|google|find out|latest|news about)\b", _re.I),
     ("web_search",)),
    (_re.compile(r"\b(?:my|the) (?:inbox|e-?mails?|mail)\b|\bany (?:new )?e-?mails?\b", _re.I),
     ("email_check",)),
    (_re.compile(r"\b(?:send|reply to)\b[^.?!]{0,60}\be-?mail\b", _re.I),
     ("send_email",)),
    (_re.compile(r"\b(?:my calendar|am i free|what'?s on (?:my|the) (?:calendar|schedule)|"
                 r"my schedule)\b", _re.I),
     ("calendar_read",)),
    (_re.compile(r"\b(?:the|my) (?:lights?|thermostat|heating|plugs?)\b", _re.I),
     ("home_read",)),
    (_re.compile(r"\bhow much\b[^.?!]{0,40}\b(?:is|are|cost|costs)\b|\bcalculate\b", _re.I),
     ("calculator",)),
)


def auto_tools_on(cfg: Optional[dict] = None) -> bool:
    """Is "turn on tools for the task" switched on?"""
    return _switch(AUTO_TOOLS_KEY, cfg)


#: "Ask me first" is stricter about what counts, because every match is a card:
#: "search my notes" is not a web search, and an address in "add the pack at
#: https://..." is not a request to read it.
_WEB_WORDS = _re.compile(
    r"\b(?:web|online|internet|google|latest|news about)\b", _re.I)
#: "Turn off the lights" switches them; it does not ask to read them.
_HOME_COMMAND = _re.compile(
    r"\b(?:turn|switch|set|lock|unlock|open|close|dim|brighten)\b", _re.I)
#: ...but "what is the thermostat set to?" is a question, and does read them.
_HOME_QUESTION = _re.compile(
    r"^\W*(?:what|which|how|is|are|was|were|did|does|do|has|have)\b", _re.I)


#: "Book" and "booking" as THINGS, taken out before asking whether the words want
#: a booking: "recommend me a good book" must not raise the card for working
#: websites. Only these noun shapes are removed, so "book it", "book me in" and
#: "book dinner for Friday" still ask.
_BOOK_THING = _re.compile(
    r"\b(?:a|an|the|my|your|his|her|their|this|that|good|great|new|next|favou?rite)\s+book\b|"
    r"\b(?:my|your|the|that) booking (?:number|reference|confirmation)\b|"
    r"\breserve judg(?:e)?ment\b", _re.I)
#: A sum has a number in it, written as digits or as words.
_SUM_WORDS = _re.compile(
    r"\d|\b(?:calculate|half|percent|twice|times|plus|minus|divided|two|three|four|five|"
    r"six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|forty|fifty|sixty|seventy|"
    r"eighty|ninety|hundred|thousand|million|dozen)\b", _re.I)


#: Asking how to do something, why something happens, or for help with the
#: words is not asking Atlas to do it: no card for these (ask-me-first only).
_HOW_OR_WORDS = (
    r"how\s+(?:do|can|should|would)\s+(?:i|you|we)|how\s+to|"
    r"(?:can|could|will|would)\s+you\s+help\s+me\s+(?:to\s+)?(?:write|reply|respond|draft|word|phrase)|"
    r"help\s+me\s+(?:to\s+)?(?:write|reply|respond|draft|word|phrase)")
#: "Why don't you send ..." is a request, and "... and send it" still sends.
_NO_SEND = _re.compile(
    r"^(?!.*\band\s+send\b)\W*(?:why(?!\s+(?:don'?t|not|can'?t|won'?t)\b)|" + _HOW_OR_WORDS
    + r")\b", _re.I)
#: "Why are the lights still on?" is answered by reading the home; "why do the
#: lights flicker?" is about how things work.
_NO_HOME = _re.compile(r"^\W*(?:why\s+(?:do|does)\b|(?:" + _HOW_OR_WORDS + r")\b)", _re.I)


def tools_for_task(words, *, strict: bool = False) -> list:
    """The tools the owner's words say the task needs, in order, once each."""
    text = str(words or "")
    if strict:
        text = _re.sub(r"https?://\S+", " ", text)
    out: list = []
    for rx, tools in TASK_TOOLS:
        if rx.search(text):
            for t in tools:
                if t not in out:
                    out.append(t)
    if strict and "browser_control" in out:
        said = _BOOK_THING.sub(" ", text)
        if not any(rx.search(said) for rx, tools in TASK_TOOLS if "browser_control" in tools):
            out.remove("browser_control")
    if strict and "web_search" in out and not _WEB_WORDS.search(text):
        out.remove("web_search")
    # "How much is too much coffee" is no sum.
    if strict and "calculator" in out and not _SUM_WORDS.search(text):
        out.remove("calculator")
    if (_HOME_COMMAND.search(text) and not _HOME_QUESTION.match(text)
            and "home_read" in out):
        out.remove("home_read")
    if strict and _NO_SEND.match(text) and "send_email" in out:
        out.remove("send_email")
    if strict and _NO_HOME.match(text) and "home_read" in out:
        out.remove("home_read")
    return out


def plan_auto_tools(words, enabled, known, *, ask_all: bool = False) -> tuple:
    """(low-risk tools to turn on for this request, tools to ask about).
    Only real tools (`known`) that are not on already (`enabled`). A tool in
    neither list - anything that changes the PC or the outside world in a way
    not listed above - is never turned on here. `ask_all` (the default
    setting, "ask me first"): nothing turns on by itself; the low-risk ones are
    asked about too."""
    on, there = set(enabled or ()), set(known or ())
    low, ask = [], []
    for t in tools_for_task(words, strict=ask_all):
        if t in on or t not in there:
            continue
        if t in LOW_RISK_TOOLS and not ask_all:
            low.append(t)
        elif t in LOW_RISK_TOOLS:
            ask.append(t)
        elif t in ASK_FIRST_TOOLS:
            ask.append(t)
    return low, ask[:MAX_ASKS_PER_MESSAGE]


def auto_card_intro(tool: str, words: str) -> str:
    """The line on top of the Tools page's own card, built from the owner's
    own words and this table - never a model's."""
    what = ASK_FIRST_TOOLS.get(tool) or LOW_RISK_WORDS.get(tool, "use this tool")
    quoted = " ".join(str(words or "").split())[:160]
    return (f"Your request \"{quoted}\" needs Atlas to {what}, and that is switched off. "
            "Turn it on? A yes keeps it on, as if you switched it on in Settings, Tools.")


_DECLINED: dict = {}
_DECLINED_LOCK = _threading.Lock()


def declined(conversation_id, tool: str) -> bool:
    with _DECLINED_LOCK:
        return tool in _DECLINED.get(str(conversation_id or ""), set())


def note_declined(conversation_id, tool: str) -> None:
    cid = str(conversation_id or "")
    if not cid:
        return
    with _DECLINED_LOCK:
        if len(_DECLINED) > 200:
            _DECLINED.clear()
        _DECLINED.setdefault(cid, set()).add(tool)


def low_risk_line(labels) -> str:
    names = ", ".join(labels)
    return f"Turned on for this request only: {names}."


# ============================================================================
#   Part 4: watching a website job, and running it in the background
#   (`[web_tasks] live_view`, `[web_tasks] background`)
# ============================================================================
#
# LIVE VIEW. While a browser plan runs in the visible browser, the agent hands
# this module ONE picture of that tab after every step (`take_frame`, called on
# the agent's own thread - Playwright's sync API may only be used there). The
# newest picture is held in memory, for the owner's own two apps only, served
# by GET /api/browser/live (installed beside the Submit card's picture route,
# jarvis_form_review.install - no new patch) behind the server's origin and
# token checks. It is never given to a model, never written to disk, and
# dropped the moment the plan ends. Off by default; turning it on asks one card,
# because a page can show the owner's own details.
#
# The apps poll it only while their "Watch" view is open; with the view closed
# they read only the one-line status ("working on <site>, step 2 of 5"), which
# carries no picture. Ignoring it changes nothing about the job.
#
# BACKGROUND. With `[web_tasks] background` on, the visible browser starts
# minimized, so a job does not take over the PC's screen; the owner can watch it
# in the live view or open the window from the taskbar. Off by default. Only
# makes Atlas show less, so it asks nothing. It applies the next time the
# browser starts.

LIVE_VIEW_KEY = "live_view"
LIVE_VIEW_LIMIT = "web_live_view"
BACKGROUND_KEY = "background"
BACKGROUND_LIMIT = "web_background"
LIVE_ROUTE = "/api/browser/live"

#: How long a picture may be old before the status says it is stale (a step
#: can wait on a card for minutes; the page does not change meanwhile).
FRAME_JPEG_QUALITY = 55
LIVE_OFF = ("Watching a website job is switched off. Turn on \"Let me watch website jobs\" "
            "in Settings, Limits, or say \"turn on the live view\".")
LIVE_HEADLESS = "This job runs in a browser with no window, so there is no picture to show."
LIVE_IDLE = "Atlas is not working on a website right now."

_LIVE_LOCK = _threading.Lock()
_LIVE: dict = {"running": False, "site": "", "step": 0, "total": 0, "engine": "",
               "started": 0.0, "frame": None, "frame_at": 0.0, "waiting": False}


def live_view_on(cfg: Optional[dict] = None) -> bool:
    return _switch(LIVE_VIEW_KEY, cfg)


def background_on(cfg: Optional[dict] = None) -> bool:
    return _switch(BACKGROUND_KEY, cfg)


def launch_args() -> list:
    """Extra Chromium start-up flags for the visible browser."""
    return ["--start-minimized"] if background_on() else []


def note_running(site: str, total: int, engine: str) -> None:
    with _LIVE_LOCK:
        _LIVE.update(running=True, site=_bare(_host(site)) if site else "", step=0,
                     total=int(total or 0), engine=str(engine or ""), started=_time.time(),
                     frame=None, frame_at=0.0, waiting=False)


def note_step(index: int) -> None:
    with _LIVE_LOCK:
        if _LIVE["running"]:
            _LIVE["step"] = int(index)
            _LIVE["waiting"] = False


def note_waiting(on: bool = True) -> None:
    with _LIVE_LOCK:
        if _LIVE["running"]:
            _LIVE["waiting"] = bool(on)


def note_done() -> None:
    """The plan ended: the picture is dropped at once."""
    with _LIVE_LOCK:
        _LIVE.update(running=False, frame=None, frame_at=0.0, waiting=False, step=0,
                     total=0, site="", engine="")


def take_frame(page) -> bool:
    """ONE picture of `page` (the visible tab), held as the newest frame. Call
    on the thread that runs the browser. Does nothing while the switch is off
    or no plan is running. Never raises."""
    if page is None or not live_view_on():
        return False
    with _LIVE_LOCK:
        if not _LIVE["running"]:
            return False
    try:
        data = page.screenshot(type="jpeg", quality=FRAME_JPEG_QUALITY, full_page=False,
                               scale="css", timeout=5000)
        try:
            import jarvis_form_review as FR
            pic = FR.fit(data)
        except Exception:
            return False
        host = ""
        try:
            host = _bare(_host(page.url))
        except Exception:
            pass
    except Exception:
        return False
    with _LIVE_LOCK:
        if not _LIVE["running"]:
            return False
        _LIVE["frame"] = pic
        _LIVE["frame_at"] = _time.time()
        if host:
            _LIVE["site"] = host
    return True


def live_status(*, picture: bool = False) -> dict:
    """What both apps read. Without `picture`, never a picture: one line."""
    on = live_view_on()
    with _LIVE_LOCK:
        snap = dict(_LIVE)
    out = {"ok": True, "live_view": on, "background": background_on(),
           "running": bool(snap["running"]), "site": snap["site"] or "",
           "step": snap["step"], "total": snap["total"], "waiting": bool(snap["waiting"]),
           "headless": snap["engine"] == "headless"}
    if not snap["running"]:
        out["words"] = LIVE_IDLE
        return out
    where = f"Atlas is working on {snap['site']}" if snap["site"] else "Atlas is working on a website"
    if snap["waiting"]:
        where += ", and is waiting for your yes on a card"
    elif snap["total"]:
        where += f", step {max(1, snap['step'])} of {snap['total']}"
    out["words"] = where + "."
    if not picture:
        return out
    if not on:
        out["picture_words"] = LIVE_OFF
    elif out["headless"]:
        out["picture_words"] = LIVE_HEADLESS
    elif not snap["frame"]:
        out["picture_words"] = "The first picture comes after the first step."
    else:
        import base64
        pic = snap["frame"]
        out.update(jpeg=base64.b64encode(pic["jpeg"]).decode("ascii"),
                   width=pic.get("width", 0), height=pic.get("height", 0),
                   age_s=round(max(0.0, _time.time() - snap["frame_at"]), 1))
    return out


def handle_live_get(query: str = "") -> tuple:
    """GET /api/browser/live[?picture=1]."""
    from urllib.parse import parse_qs
    want = (parse_qs(str(query or "")).get("picture") or [""])[0] in ("1", "true", "yes")
    return 200, live_status(picture=want)


# ============================================================================
#   Part 5: paying with a card the website already saved
#   (`[web_tasks] pay_saved_card`, the owner's pick of 2026-12-20: "3B")
# ============================================================================
#
# Boss chose: at a payment page, Atlas shows the total on a card and, only after
# his yes, pays with a card the website already has saved. Atlas never sees or
# types a card number (jarvis_browser_control refuses typing into any card box,
# switch or no switch).
#
# How a payment is told apart: the plan's final click is named like a payment
# (`is_payment_click`: Pay, Place order, Buy now, Complete purchase...). Then:
#
#   * switch OFF (the default): Atlas fills in everything else, stops before the
#     click and hands the page back - the filled form stays open in the browser
#     for the owner to pay. Nothing is paid.
#   * switch ON: the final card becomes the PAY card (PAY_ACTION, "ask" only,
#     never "always allow", never loosened from an app). It names the website,
#     the total as the page shows it (`find_total`, read from the page on the
#     browser's own thread), the card the page shows ("Visa ending 1234") when
#     it shows one, the picture and every word typed. No total found: no card
#     is raised and nothing is paid.

PAY_KEY = "pay_saved_card"
PAY_LIMIT = "web_pay_saved_card"
PAY_ACTION = "browser_pay_saved_card"

_PAY_CLICK = _re.compile(
    r"\b(?:pay(?: now)?|place (?:my |your |the )?order|buy(?: it)? now|purchase|"
    r"complete (?:purchase|order|payment|checkout|booking and pay)|"
    r"confirm (?:and pay|purchase|payment|order)|submit (?:order|payment)|"
    r"checkout|check out|pay \$?[\d.,]+|order now|buy with|buy (?:tickets?|1-click)|"
    r"start (?:my |your )?(?:free )?trial|donate|"
    r"make (?:a )?payment|place (?:a |your )?bid|pay with|paypal|"
    r"send (?:payment|money))\b|^\W*buy\W*$", _re.I)
#: Words that often only move to another page ("Checkout", "Check out" on a hotel
#: date, "Purchase history"). They do not force the payment card by themselves.
_MAYBE_ONLY = _re.compile(r"(?<!complete )\bcheck[ -]?out\b|\bpurchases?\b(?=\W+\w)", _re.I)
_TOTAL = _re.compile(
    r"(?:order total|grand total|total due|amount due|total to pay|you pay|total)"
    r"[^\d$£€¥\n]{0,30}((?:[$£€¥]|USD|CAD|EUR|GBP)\s?\d{1,3}(?:[,.]\d{3})*(?:[.,]\d{2})?"
    r"|\d{1,3}(?:[,.]\d{3})*[.,]\d{2}\s?(?:USD|CAD|EUR|GBP|[$£€]))", _re.I)
_SAVED_CARD = _re.compile(
    r"\b(visa|mastercard|master card|amex|american express|discover|card)\b[^\n]{0,20}?"
    r"(?:ending(?: in)?|\*{2,}|x{2,}|•+)\s*(\d{4})\b", _re.I)

PAY_HAND_BACK = (
    "this last click pays, and paying is switched off for Atlas - the page is filled in and "
    "left open in the browser for you to pay yourself. Nothing was paid. To let Atlas pay "
    "with a card the website already saved, after a card showing the total, turn on \"Pay "
    "with a card the website saved\" in Settings, Limits, or say \"turn on paying with a "
    "saved card\".")
PAY_NO_TOTAL = (
    "this last click pays, but Atlas could not find the total on the page, so it did not ask "
    "you and did not pay. The page is left open in the browser for you.")


def pay_on(cfg: Optional[dict] = None) -> bool:
    return _switch(PAY_KEY, cfg)


def is_payment_click(name) -> bool:
    return bool(_PAY_CLICK.search(str(name or "")))


def surely_pays(name) -> bool:
    """A name that pays for certain enough to force the payment card whatever
    the model marked."""
    return is_payment_click(_MAYBE_ONLY.sub(" ", str(name or "")))


def find_total(text) -> str:
    """The total as the page writes it ("$42.00"), or "". The LAST total on the
    page wins, because a summary's subtotal comes before its total."""
    hits = _TOTAL.findall(str(text or "")[:50000])
    return " ".join(hits[-1].split())[:40] if hits else ""


def saved_card_words(text) -> str:
    """"Visa ending 1234" when the page shows a saved card that way, else ""."""
    m = _SAVED_CARD.search(str(text or "")[:50000])
    if not m:
        return ""
    brand = m.group(1).strip().title()
    return f"{brand} ending {m.group(2)}"


def payment_info(page_text: str) -> dict:
    """What the PAY card needs from the page: {"total", "card"}."""
    return {"total": find_total(page_text), "card": saved_card_words(page_text)}
