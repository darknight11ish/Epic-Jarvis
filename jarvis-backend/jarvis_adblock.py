"""jarvis_adblock.py - ads and trackers blocked in Atlas's visible browser
(2026-12-27, the owner's pick "Block, with a switch", and "can atlas determine
if a site is broken on its own and adjust on its own?").

WHAT IT DOES
The browser jarvis_browser_control.py drives is told (through Chrome's own
"block these addresses" command) not to load anything from the list below. It
is ON unless the owner turns it off, and one site can be switched off alone.

WHEN A SITE BREAKS
After a page loads, if something was blocked AND the page came up blank, asks
for the ad blocker to be turned off, lacks a button the plan needs, or did not
load at all, Atlas reloads it once with blocking off for that site. It keeps
that only if the reload fixed the problem, remembers it, and says so. A site
the owner has switched back on is never switched off again by itself.

WHAT IT MUST NOT DO
  * It only ever removes requests. It cannot widen the site fence, answer a
    card or change anything else.
  * A page can, at most, get blocking switched off for ITS OWN site (by being
    broken). No page text reaches any setting: the list, the switch and other
    sites are only ever changed by the owner's own words or the app.
  * The page's own site is never blocked, only other companies' servers.

THE LIST
`BLOCKED_HOSTS` is a short list written for this project from common knowledge
of who runs adverts and trackers. It is not copied from EasyList or any other
list, is never downloaded, and adds no dependency. Sign-in, payment and
"are you human" servers are left off on purpose.

The windowless browser (Obscura) is a different program and is not affected.
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Iterable, Optional
from urllib.parse import urlparse

# Each entry is a host (it and everything under it), or host/path-pattern where
# only part of a host is a tracker. `*` means "anything".
BLOCKED_HOSTS = (
    # advert exchanges and networks
    "doubleclick.net", "googlesyndication.com", "googleadservices.com",
    "googletagservices.com", "adservice.google.com", "amazon-adsystem.com",
    "adnxs.com", "adsrvr.org", "criteo.com", "criteo.net", "taboola.com",
    "outbrain.com", "rubiconproject.com", "pubmatic.com", "openx.net",
    "casalemedia.com", "indexww.com", "sharethrough.com", "triplelift.com",
    "3lift.com", "smartadserver.com", "yieldmo.com", "teads.tv", "media.net",
    "serving-sys.com", "bidswitch.net", "zedo.com", "revcontent.com",
    "mgid.com", "popads.net", "propellerads.com", "onclickads.net",
    # who-saw-what measurement and ad checking
    "moatads.com", "adsafeprotected.com", "doubleverify.com",
    "scorecardresearch.com", "quantserve.com",
    # analytics and session recording
    "google-analytics.com", "googletagmanager.com", "chartbeat.com",
    "chartbeat.net", "hotjar.com", "mixpanel.com", "api.segment.io",
    "cdn.segment.com", "fullstory.com", "mouseflow.com", "crazyegg.com",
    "omtrdc.net",
    # social and data-broker tracking pixels
    "connect.facebook.net/*/fbevents.js", "bat.bing.com", "ads-twitter.com",
    "analytics.twitter.com", "snap.licdn.com", "px.ads.linkedin.com",
    "analytics.tiktok.com", "ct.pinterest.com", "sc-static.net",
    "tr.snapchat.com", "adroll.com", "bluekai.com", "demdex.net",
    "everesttech.net", "krxd.net", "exelator.com", "tapad.com",
    "mathtag.com", "rlcdn.com",
)

STATE_FILE = "ad-blocking.json"
MAX_SITES = 300
_SECOND_LEVEL = frozenset({"co", "com", "org", "net", "ac", "gov", "edu"})
_LOCK = threading.RLock()

# -- the fixed words both apps show ------------------------------------------

TITLE = "Ads and trackers"
DETAIL = ("Atlas's browser window does not load adverts or trackers. If a site breaks "
          "because of that, Atlas reloads it with blocking off for that one site, "
          "remembers it and tells you. You can switch any site yourself. The "
          "windowless browser (Obscura) is not affected.")
SWITCH = "Block ads and trackers"

_WALL = re.compile(
    r"(?:disable|turn off|switch off|deactivate|pause|remove) (?:your |the |any )?ad[- ]?block"
    r"|ad[- ]?block(?:er|ing)? (?:has been |is |was )?(?:detected|enabled)"
    r"|(?:you(?:'|\u2019)?re|you are) (?:using|running) an? ad[- ]?block"
    r"|(?:whitelist|allowlist) (?:us|our (?:site|website)|this (?:site|website))"
    r"|please (?:allow|enable) ads",
    re.IGNORECASE)


# -- sites -------------------------------------------------------------------

def site_of(value) -> str:
    """The site a page or a typed name belongs to: "https://www.bbc.co.uk/x"
    and "bbc.co.uk" are both "bbc.co.uk". "" when it is not one."""
    text = str(value or "").strip().lower()
    if not text:
        return ""
    try:
        host = urlparse(text if "://" in text else "http://" + text).hostname or ""
    except ValueError:
        return ""
    host = host.strip(".")
    if not host or not re.fullmatch(r"[a-z0-9.\-]+", host):
        return ""
    if re.fullmatch(r"[0-9.]+", host) or host == "localhost":
        return host
    parts = host.split(".")
    if len(parts) < 2:
        return ""
    keep = 3 if len(parts) > 2 and len(parts[-1]) == 2 and parts[-2] in _SECOND_LEVEL else 2
    return ".".join(parts[-keep:])


# -- what is remembered -------------------------------------------------------

def _config_dir() -> Path:
    try:
        import jarvis_framework as fw
        return Path(fw.CONFIG_DIR)
    except Exception:
        return Path(os.environ.get("OPENJARVIS_CONFIG_DIR")
                    or os.environ.get("JARVIS_CONFIG_DIR")
                    or (Path.home() / ".openjarvis"))


def _load() -> dict:
    try:
        doc = json.loads((_config_dir() / STATE_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        doc = {}
    if not isinstance(doc, dict):
        doc = {}
    sites = doc.get("sites")
    return {"on": doc.get("on") is not False,
            "sites": {k: v for k, v in sites.items()
                      if isinstance(k, str) and isinstance(v, dict)}
            if isinstance(sites, dict) else {}}


def _save(doc: dict) -> None:
    folder = _config_dir()
    folder.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(folder), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=1, sort_keys=True)
        os.replace(tmp, folder / STATE_FILE)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _audit(event: str, detail: dict) -> None:
    try:
        mod = sys.modules.get("jarvis_framework")
        if mod is None:
            import jarvis_framework as mod  # type: ignore
        mod.audit_log(event, detail)
    except Exception:
        pass


def is_on() -> bool:
    return _load()["on"]


def set_on(on: bool) -> None:
    with _LOCK:
        doc = _load()
        doc["on"] = bool(on)
        _save(doc)
    _audit("adblock.on" if on else "adblock.off", {})


def set_site(site, block: bool, *, by: str = "owner", why: str = "") -> str:
    """Remember one site's switch. Returns the site, or "" if it is not one."""
    name = site_of(site)
    if not name:
        return ""
    with _LOCK:
        doc = _load()
        if name not in doc["sites"] and len(doc["sites"]) >= MAX_SITES:
            doc["sites"].pop(min(doc["sites"], key=lambda s: str(doc["sites"][s].get("at"))))
        doc["sites"][name] = {"block": bool(block), "by": by, "why": why,
                              "at": time.strftime("%Y-%m-%d %H:%M")}
        _save(doc)
    _audit("adblock.site", {"site": name, "block": bool(block), "by": by})
    return name


def forget_site(site) -> bool:
    """Back to the default (blocked, and Atlas may switch it off if it breaks)."""
    name = site_of(site)
    with _LOCK:
        doc = _load()
        if doc["sites"].pop(name, None) is None:
            return False
        _save(doc)
    _audit("adblock.site_forgotten", {"site": name})
    return True


def blocking_for(url) -> bool:
    doc = _load()
    if not doc["on"]:
        return False
    row = doc["sites"].get(site_of(url))
    return not (row and row.get("block") is False)


def may_turn_off(url) -> bool:
    """May Atlas switch this site off by itself? Not if it is already off, or
    the owner switched it on himself."""
    doc = _load()
    name = site_of(url)
    if not doc["on"] or not name:
        return False
    row = doc["sites"].get(name)
    return row is None or (row.get("by") != "owner" and row.get("block") is not False)


def turn_off_by_atlas(url, why: str) -> str:
    """The words to tell the owner, or "" if nothing was changed."""
    with _LOCK:
        if not may_turn_off(url):
            return ""
        name = set_site(url, False, by="atlas", why=why)
    if not name:
        return ""
    return (f"Atlas turned ad blocking off for {name} only, because {why}, and reloading "
            f'without it fixed that. To block there again, say "block ads on {name}" or use '
            "Settings.")


def off_sites_among(hosts: Iterable[str]) -> list:
    """Which of these hosts have blocking switched off on their own."""
    doc = _load()
    if not doc["on"]:
        return []
    names = sorted({site_of(h) for h in hosts} - {""})
    return [n for n in names if doc["sites"].get(n, {}).get("block") is False]


# -- what to block -------------------------------------------------------------

def patterns_for(url) -> list:
    """The wildcard addresses to block while on this page; [] for none. The
    page's own site is never in them."""
    if not blocking_for(url):
        return []
    own = site_of(url)
    out = []
    for entry in BLOCKED_HOSTS:
        host, _, path = entry.partition("/")
        if own and site_of(host) == own:
            continue
        tail = path + "*" if path else "*"
        out.append(f"*://{host}/{tail}")
        out.append(f"*://*.{host}/{tail}")
    return out


# -- is the page broken? -------------------------------------------------------

def broken_reason(blocked: int, text: str, controls: int) -> Optional[str]:
    """Why a loaded page looks broken BY the blocking, or None. With nothing
    blocked, blocking cannot be the cause."""
    if blocked <= 0:
        return None
    words = str(text or "")
    if _WALL.search(words):
        return "the page asked for the ad blocker to be turned off"
    if controls <= 0 and len(words.strip()) < 40:
        return "the page came up blank"
    return None


# -- for the apps and for chat --------------------------------------------------

def view() -> dict:
    doc = _load()
    rows = [{"site": name, "block": row.get("block") is not False,
             "by": str(row.get("by") or "owner"), "why": str(row.get("why") or ""),
             "at": str(row.get("at") or "")}
            for name, row in sorted(doc["sites"].items())]
    off = sum(1 for r in rows if not r["block"])
    if not doc["on"]:
        line = "Off. Nothing is blocked."
    elif off:
        line = f"On, except for {off} site{'s' if off != 1 else ''}."
    else:
        line = "On."
    return {"on": doc["on"], "sites": rows, "line": line, "title": TITLE,
            "detail": DETAIL, "switch": SWITCH}


def handle_change(body) -> tuple:
    """(code, answer) for the app's `{"on": bool}` or `{"site": x, "block":
    bool}` (`"block": null` forgets the site). At once, no card: it changes
    only what the browser loads, never what Atlas may do."""
    if not isinstance(body, dict):
        return 400, {"error": "need {\"on\": true|false} or {\"site\": ..., \"block\": ...}"}
    if "site" in body:
        block = body.get("block")
        if block is None:
            forget_site(body.get("site"))
        elif not isinstance(block, bool):
            return 400, {"error": '"block" must be true, false or left empty'}
        elif not set_site(body.get("site"), block):
            return 400, {"error": "that is not a website address"}
    elif isinstance(body.get("on"), bool):
        set_on(body["on"])
    else:
        return 400, {"error": "nothing to change"}
    return 200, {"ok": True, "message": "Saved.", "adblock": view()}


_SITE = r"(?P<site>(?:https?://)?[a-z0-9\-]+(?:\.[a-z0-9\-]+)+(?:/\S*)?)"
_ADS = r"(?:ads?(?: and trackers)?|trackers|adverts?)"
_BLOCKING = r"(?:ad|ads|tracker)[- ]?block(?:ing|er)"
_ASKS = (
    ("site_off", re.compile(
        rf"(?:turn|switch) off (?:the )?{_BLOCKING} (?:on|for) {_SITE}"
        rf"|(?:turn|switch) (?:the )?{_BLOCKING} off (?:on|for) {_SITE.replace('<site>', '<site2>')}"
        rf"|(?:stop blocking|allow|unblock) {_ADS} (?:on|for) {_SITE.replace('<site>', '<site3>')}")),
    ("site_on", re.compile(
        rf"(?:turn|switch) on (?:the )?{_BLOCKING} (?:on|for) {_SITE}"
        rf"|(?:turn|switch) (?:the )?{_BLOCKING} (?:back )?on (?:on|for) {_SITE.replace('<site>', '<site2>')}"
        rf"|block {_ADS} (?:again )?(?:on|for) {_SITE.replace('<site>', '<site3>')}")),
    ("off", re.compile(
        rf"(?:turn|switch) off (?:the )?{_BLOCKING}|(?:turn|switch) (?:the )?{_BLOCKING} off"
        rf"|stop blocking {_ADS}")),
    ("on", re.compile(
        rf"(?:turn|switch) on (?:the )?{_BLOCKING}|(?:turn|switch) (?:the )?{_BLOCKING} (?:back )?on"
        rf"|(?:start blocking|block) {_ADS}(?: again)?")),
    ("list", re.compile(
        rf"(?:which|what) (?:web)?sites (?:have|has) {_BLOCKING} (?:turned |switched )?off"
        rf"|is {_BLOCKING} (?:turned |switched )?(?:on|off)"
        rf"|are you blocking {_ADS}")),
)


def parse_words(text) -> Optional[tuple]:
    """(what, site) for a whole sentence about ad blocking, else None."""
    s = " ".join(str(text or "").strip().lower().split())
    s = s.rstrip(" .!?")
    s = re.sub(r"^(?:please |can you |could you |atlas,? )+", "", s)
    s = re.sub(r"(?: please)$", "", s)
    for what, rx in _ASKS:
        m = rx.fullmatch(s)
        if m:
            found = [v for v in m.groupdict().values() if v]
            return what, (found[0] if found else "")
    return None


def handle_words(text) -> Optional[str]:
    """What to say after the owner's own sentence, or None if it is not ours."""
    got = parse_words(text)
    if got is None:
        return None
    what, site = got
    if what in ("on", "off"):
        set_on(what == "on")
        return ("Done. Atlas's browser now blocks ads and trackers." if what == "on" else
                "Done. Atlas's browser no longer blocks ads and trackers.")
    if what in ("site_on", "site_off"):
        name = set_site(site, what == "site_on")
        if not name:
            return "That is not a website address, so nothing changed."
        if what == "site_off":
            return f"Done. Ads and trackers are no longer blocked on {name}."
        return (f"Done. Ads and trackers are blocked on {name} again, and Atlas won't switch "
                "it off by itself." + ("" if is_on() else
                                       " Blocking is off everywhere right now, though."))
    seen = view()
    if not seen["on"]:
        return "Ad and tracker blocking is off."
    off = [r for r in seen["sites"] if not r["block"]]
    if not off:
        return "Ad and tracker blocking is on for every site."
    listed = "; ".join(r["site"] + (f" (Atlas: {r['why']})" if r["by"] == "atlas" else " (you)")
                       for r in off)
    return f"Ad and tracker blocking is on, except for: {listed}."
