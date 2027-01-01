"""jarvis_default_apps.py - the apps this device already uses, and directions.

    READ  GET  /api/default-apps   the setting, the list, the owner's exceptions
    WRITE POST /api/default-apps   one change: {"do": ...}

THE OWNER'S REQUEST (2026-12-31)
Atlas uses the system's default apps on Android and Windows unless told
otherwise, optionally looks them up ahead of time (with permission) and keeps
that, and handles "open up my default maps app and take me to <A> and then to
<B>" with both stops.

THE TWO WAYS, ONE SETTING
  ask   ask the system each time an app is needed (the default shipped: the
        owner has not picked one).
  scan  look the default apps up once, keep the list, and use it. Off until the
        owner says yes to ONE approval card.
The list is kept on the device it describes - this file keeps the PC's, the
phone keeps its own (Kotlin) - and is never sent to a model or anywhere else.
It can be viewed, refreshed and deleted, here and by chat.

EXCEPTIONS
"Use Waze for driving" is a preference the owner states. It is kept here,
cardless: it only changes which of the owner's own apps is opened.

DIRECTIONS
Only the owner's own typed or spoken sentence reaches `parse_trip`
(jarvis_quick.py's fast path), the rule music control and "open Notion" already
follow: the model gets no tool for it, so no web page, email or note can set a
destination. Several stops need Google Maps' web link
(developers.google.com/maps/documentation/urls: `waypoints`, `|`-separated, at
most 9, 3 in a mobile web browser). A `geo:` link, `google.navigation:` and a
Waze link each carry one place. The place names do go to Google when that link
is opened, and the answer says so.

Nothing is opened from inside this file. Standard library only.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import quote, urlsplit

ROUTE = "/api/default-apps"

CATEGORIES = ("maps", "browser", "email", "music", "texting", "calendar")
TITLES = {"maps": "Maps", "browser": "Web browser", "email": "Email",
          "music": "Music", "texting": "Text messages", "calendar": "Calendar"}

ASK = "ask"
SCAN = "scan"
#: The owner has not picked a default between the two (2026-12-31). This one
#: line is the setting's default.
DEFAULT_MODE = ASK

#: The most places one trip may carry: a destination and 9 waypoints, which is
#: what Google's web link documents outside a mobile browser.
MAX_STOPS = 10
MAPS_HOME = "https://www.google.com/maps"
MAPS_PREFIX = MAPS_HOME + "/dir/?api=1"

_LOCK = threading.RLock()


# --------------------------------------------------------------------------
#   The one file: mode, list, exceptions
# --------------------------------------------------------------------------

def _path() -> Path:
    base = (os.environ.get("OPENJARVIS_CONFIG_DIR") or os.environ.get("JARVIS_CONFIG_DIR")
            or "")
    if not base:
        try:
            import jarvis_framework as FW
            base = str(getattr(FW, "CONFIG_DIR", "") or "")
        except Exception:                                   # noqa: BLE001
            base = ""
    return Path(base or (Path.home() / ".openjarvis")) / "default-apps.json"


def load() -> dict:
    """{"mode", "list", "scanned_at", "exceptions"}. Anything unreadable reads
    as the safe start: ask the system, no list, no exceptions."""
    try:
        doc = json.loads(_path().read_text(encoding="utf-8"))
    except Exception:                                       # noqa: BLE001
        doc = {}
    if not isinstance(doc, dict):
        doc = {}

    def _table(key):
        got = doc.get(key)
        if not isinstance(got, dict):
            return {}
        return {k: v for k, v in got.items()
                if k in CATEGORIES and isinstance(v, str) and v.strip()}

    mode = doc.get("mode")
    at = doc.get("scanned_at")
    return {"mode": mode if mode in (ASK, SCAN) else DEFAULT_MODE,
            "list": _table("list"), "exceptions": _table("exceptions"),
            "scanned_at": at if isinstance(at, (int, float)) else None}


def _save(doc: dict) -> None:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(doc, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


# --------------------------------------------------------------------------
#   What Windows itself says the defaults are
# --------------------------------------------------------------------------

#: category -> (where Windows records the owner's choice), first hit wins.
_CHOICES = {
    "browser": (r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https",),
    "email": (r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\mailto",),
    "music": (r"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.mp3",),
    "calendar": (r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\webcal",
                 r"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.ics"),
    "texting": (r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\sms",),
    "maps": (r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\bingmaps",),
}

#: Program names people know, for ids and exe names that are not words.
_KNOWN_NAMES = {
    "chrome": "Google Chrome", "msedge": "Microsoft Edge", "firefox": "Firefox",
    "brave": "Brave", "opera": "Opera", "vivaldi": "Vivaldi", "outlook": "Outlook",
    "olk": "Outlook", "thunderbird": "Thunderbird", "vlc": "VLC media player",
    "spotify": "Spotify", "itunes": "iTunes", "wmplayer": "Windows Media Player",
    "foobar2000": "foobar2000", "musicbee": "MusicBee",
}


def _read_registry(key: str, value: str, root: str = "HKCU") -> str:
    """One registry string, or "". Windows only; never raises."""
    try:
        import winreg
        hive = winreg.HKEY_CURRENT_USER if root == "HKCU" else winreg.HKEY_CLASSES_ROOT
        with winreg.OpenKey(hive, key) as handle:
            got, _kind = winreg.QueryValueEx(handle, value)
        return got if isinstance(got, str) else ""
    except Exception:                                       # noqa: BLE001
        return ""


def _program_name(prog_id: str, read: Callable) -> str:
    """A plain program name for a Windows ProgId, or ""."""
    if not prog_id:
        return ""
    named = read(prog_id + r"\Application", "ApplicationName", "HKCR")
    if named and not named.startswith("@"):
        return named.strip()
    command = read(prog_id + r"\shell\open\command", "", "HKCR")
    found = re.match(r'\s*"([^"]+\.exe)"|\s*([^\s"]+\.exe)', command or "", re.I)
    if found:
        exe = (found.group(1) or found.group(2)).replace("/", "\\").split("\\")[-1]
        stem = exe[:-4].lower()
        if stem not in ("rundll32", "explorer", "openwith", "launchwinapp"):
            return _KNOWN_NAMES.get(stem, exe[:-4])
    low = prog_id.lower()
    for key, name in _KNOWN_NAMES.items():
        if key in low:
            return name
    return ""


def system_defaults(read: Optional[Callable] = None) -> dict:
    """{category: program name} as Windows has it now. A category Windows
    records nothing for (or records as something with no readable name) is
    left out, never guessed."""
    read = read or _read_registry
    out = {}
    for category, keys in _CHOICES.items():
        for key in keys:
            name = _program_name(read(key + r"\UserChoice", "ProgId", "HKCU"), read)
            if name:
                out[category] = name
                break
    return out


def app_for(category: str, read: Optional[Callable] = None) -> tuple:
    """(name, source) for one category. source is "yours" (an exception the
    owner stated), "list" (the kept list), "system" (asked just now) or ""
    (nothing known)."""
    doc = load()
    name = doc["exceptions"].get(category)
    if name:
        return name, "yours"
    if doc["mode"] == SCAN and doc["list"].get(category):
        return doc["list"][category], "list"
    name = system_defaults(read).get(category, "")
    return name, "system" if name else ""


# --------------------------------------------------------------------------
#   Changes
# --------------------------------------------------------------------------

def set_exception(category: str, name: str) -> None:
    with _LOCK:
        doc = load()
        doc["exceptions"][category] = name
        _save(doc)


def clear_exception(category: str) -> bool:
    with _LOCK:
        doc = load()
        had = doc["exceptions"].pop(category, None) is not None
        if had:
            _save(doc)
        return had


def refresh(read: Optional[Callable] = None) -> dict:
    """Look again and keep what is found. Only when "keep a list" is on."""
    with _LOCK:
        doc = load()
        if doc["mode"] != SCAN:
            return {"ok": False, "error": "Keeping a list is off, so nothing was "
                                          "looked up or saved."}
        doc["list"] = system_defaults(read)
        doc["scanned_at"] = time.time()
        _save(doc)
        return {"ok": True, "list": doc["list"]}


def use_ask() -> None:
    """Back to asking the system each time. The kept list is deleted with it."""
    with _LOCK:
        doc = load()
        doc.update(mode=ASK, list={}, scanned_at=None)
        _save(doc)


def delete_list() -> None:
    """Deleting the list also stops keeping one, or it would come back."""
    use_ask()


CARD_TEXT = ("Keep a list of this PC's default apps (web browser, email, music and so "
             "on). Atlas reads which program Windows uses for each and saves the names "
             "on this PC only. Nothing is sent anywhere. You can see, refresh or delete "
             "the list at any time.")


def _gate(detail: dict, prompt: str):
    import jarvis_gate
    return jarvis_gate.check("change_own_config", detail, prompt=prompt)


def start_keeping(gate: Optional[Callable] = None, read: Optional[Callable] = None) -> dict:
    """ONE card, and nothing looked up before a person says yes to it."""
    if load()["mode"] == SCAN:
        return refresh(read)
    try:
        verdict = (gate or _gate)({"text": CARD_TEXT, "leaves_this_pc": False}, CARD_TEXT)
    except Exception:                                       # noqa: BLE001
        return {"ok": False, "error": "Atlas could not put that card to you, so nothing "
                                      "was changed."}
    # A person answered THIS card with a yes; anything else is not one.
    if not (getattr(verdict, "allowed", False) is True
            and getattr(verdict, "outcome", "") == "approved"
            and getattr(verdict, "tier", "ask") == "ask"):
        return {"ok": False, "error": "That was not approved, so nothing was looked up."}
    with _LOCK:
        doc = load()
        doc["mode"] = SCAN
        _save(doc)
    return refresh(read)


def start_keeping_later(run: Optional[Callable] = None) -> None:
    """The chat door: the card waits in the background, not in the answer."""
    threading.Thread(target=run or start_keeping, daemon=True,
                     name="jarvis-default-apps").start()


def view() -> dict:
    doc = load()
    return {"available": True, "mode": doc["mode"], "scanned_at": doc["scanned_at"],
            "categories": [{"id": c, "title": TITLES[c],
                            "kept": doc["list"].get(c, ""),
                            "yours": doc["exceptions"].get(c, "")}
                           for c in CATEGORIES]}


def words() -> str:
    """The list in words, for "what are my default apps?" on the PC."""
    doc = load()
    current = doc["list"] if doc["mode"] == SCAN else system_defaults()
    lines = []
    for c in CATEGORIES:
        if doc["exceptions"].get(c):
            lines.append(f"{TITLES[c]}: {doc['exceptions'][c]} (you told me to use it)")
        elif current.get(c):
            lines.append(f"{TITLES[c]}: {current[c]}")
        else:
            lines.append(f"{TITLES[c]}: Windows names none I can read")
    head = ("From the list I keep on this PC" if doc["mode"] == SCAN
            else "Asked Windows just now (I keep no list)")
    return head + ":\n" + "\n".join(lines)


# --------------------------------------------------------------------------
#   The sentences
# --------------------------------------------------------------------------

_CATEGORY_WORDS = {
    "driving": "maps", "directions": "maps", "navigation": "maps", "navigating": "maps",
    "maps": "maps", "the map": "maps",
    "browsing": "browser", "the web": "browser", "web pages": "browser", "links": "browser",
    "email": "email", "emails": "email", "e-mail": "email", "mail": "email",
    "music": "music", "songs": "music",
    "texting": "texting", "texts": "texting", "text messages": "texting", "sms": "texting",
    "calendar": "calendar", "my calendar": "calendar",
}
_FOR = "|".join(sorted((re.escape(w) for w in _CATEGORY_WORDS), key=len, reverse=True))
_POLITE = r"(?:(?:please|atlas[,\s])\s*)*(?:(?:can|could|would) you (?:please )?)?"

_USE = re.compile(_POLITE + r"(?:from now on,? )?(?:always )?use (?P<app>[a-z0-9][a-z0-9 .+'-]{0,30}?)"
                  r" for (?:my )?(?P<what>" + _FOR + r")(?: from now on)?")
_USE_DEFAULT = re.compile(
    _POLITE + r"(?:use|go back to) (?:my |the )?(?:default|usual|system) "
    r"(?:(?:app )?for (?:my )?(?P<what>" + _FOR + r")|"
    r"(?P<kind>maps?|browser|web browser|email|mail|music|texting|calendar) app)(?: again)?")
#: "use the local model for email" is about Atlas, not about an app.
_NOT_AN_APP = re.compile(r"\b(?:model|cloud|local|voice|theme|atlas|jarvis|default|it|this|that|"
                         r"them|same)\b|^(?:a|an|the|my|your|some)\b")

_OPEN = re.compile(
    _POLITE + r"(?:open|launch|start|bring up|pull up)(?: up)? "
    r"(?P<my>my |the )?(?P<def>default )?"
    r"(?P<what>maps?|web browser|browser|email|e-mail|mail|music player|music|texting|"
    r"text message|text messaging|sms|messaging|messages|calendar)(?P<app> app)?"
    r"(?: please)?")

_LIST_WORDS = r"(?:list of )?(?:my |the )?default apps?(?: list)?"
_SHOW = re.compile(_POLITE + r"(?:what(?:'s| is| are) (?:my |the )?default apps?|"
                   r"(?:show|list|tell me)(?: me)? " + _LIST_WORDS + r")")
_KEEP = re.compile(_POLITE + r"(?:(?:scan(?: and)? )?keep a list of (?:my |the )?default apps|"
                   r"scan (?:my |the )?default apps and keep (?:a|the) list)")
_REFRESH = re.compile(_POLITE + r"(?:scan|rescan|refresh|update|check again) " + _LIST_WORDS)
_DELETE = re.compile(_POLITE + r"(?:delete|forget|clear|remove|erase) " + _LIST_WORDS)
_ASK_EACH = re.compile(
    _POLITE + r"(?:stop keeping (?:a |the )?list of (?:my |the )?default apps|"
    r"ask (?:the system|windows|android|my phone|my pc) for (?:my )?default apps each time|"
    r"ask each time for (?:my )?default apps)")


def _clean(text: str) -> str:
    s = " ".join(str(text or "").split())
    return s.strip().rstrip("?.!").strip()


def parse(text: str) -> Optional[dict]:
    """What a default-apps sentence asks: {"do": ...}, or None. Whole
    sentences only."""
    said = _clean(text).replace("\u2019", "'")
    s = said.lower()
    if not s or len(s) > 120:
        return None
    for pattern, do in ((_SHOW, "show"), (_KEEP, "keep"), (_REFRESH, "refresh"),
                        (_DELETE, "delete"), (_ASK_EACH, "ask")):
        if pattern.fullmatch(s):
            return {"do": do}
    m = _USE_DEFAULT.fullmatch(s)
    if m:
        what = m.group("what") or m.group("kind")
        return {"do": "forget_exception", "category": _kind(what)}
    m = _USE.fullmatch(s)
    if m:
        app = m.group("app").strip()
        if _NOT_AN_APP.search(app) or len(app.split()) > 4:
            return None
        app = said[m.start("app"):m.end("app")].strip()
        return {"do": "use", "category": _CATEGORY_WORDS[m.group("what")],
                "app": app.title() if app.islower() else app}
    m = _OPEN.fullmatch(s)
    if m:
        what = m.group("what")
        said_which = bool(m.group("def") or m.group("app"))
        # "open my calendar" is Atlas's own calendar, and "open messages" or
        # "open music" may be a program's own name: those need "default" or
        # "app" to mean the system's.
        if not said_which and what in ("calendar", "music", "messages", "messaging",
                                       "texting", "text message", "text messaging", "sms"):
            return None
        return {"do": "open", "category": _kind(what)}
    return None


def _kind(word: str) -> str:
    word = str(word or "")
    if word in _CATEGORY_WORDS:
        return _CATEGORY_WORDS[word]
    if "browser" in word:
        return "browser"
    if word.startswith("map"):
        return "maps"
    if word.startswith(("music",)):
        return "music"
    if word.startswith(("text", "sms", "messag")):
        return "texting"
    return "email" if "mail" in word else "calendar"


# --------------------------------------------------------------------------
#   A trip
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Trip:
    stops: tuple                 # places in order; the last is the destination
    mode: str = "driving"        # driving | walking | bicycling | transit
    app: str = ""                # a maps app named in this sentence, or ""
    problem: str = ""            # set: say this and open nothing


_MAPS_APPS = ("google maps", "waze", "apple maps", "organic maps", "osmand", "sygic",
              "here wego", "mapy", "magic earth")
_MAPS_APP_RE = "|".join(re.escape(a) for a in _MAPS_APPS)

_OPEN_MAPS = (r"(?:(?:open|launch|start|bring up|pull up)(?: up)? (?:my |the )?(?:default )?"
              r"(?:(?:maps?|navigation)(?: app)?|(?P<open_app>" + _MAPS_APP_RE + r"))"
              r",? (?:and |then |and then )?)")
_TRIP = re.compile(
    _POLITE + r"(?P<open>" + _OPEN_MAPS + r")?"
    r"(?:(?P<verb>take me|drive me|walk me|navigate(?: me)?|get me)|"
    r"(?:(?:get|give|show)(?: me)? )?(?:(?P<way>driving|walking|cycling|transit) )?"
    r"(?P<directions>directions))"
    r" (?:first )?to (?P<rest>.+)", re.I)
_NEXT = re.compile(
    r"\s*[,;]?\s+(?:(?:and\s+)?(?:then|after that|afterwards|from there)(?:\s+on)?"
    r"(?:\s+to)?|and\s+(?:on\s+)?to)\s+|\s*[,;]\s*(?:then\s+)?to\s+", re.I)
_WITH_APP = re.compile(r"[\s,]+(?:using|with|in|on|via)\s+(?P<app>" + _MAPS_APP_RE + r")$", re.I)
_ON_DEVICE = re.compile(r"[\s,]+on (?:my|the|this) (?:phone|pc|computer)$", re.I)
_BY = re.compile(r"[\s,]+(?:by\s+(?P<by>car|bike|bicycle|bus|train|transit|foot)|"
                 r"(?P<foot>on foot))$", re.I)
_TAIL = re.compile(r"[\s,]+(?:please|thanks|thank you|now|for me)$", re.I)
_MODES = {"car": "driving", "bike": "bicycling", "bicycle": "bicycling", "bus": "transit",
          "train": "transit", "transit": "transit", "foot": "walking",
          "walking": "walking", "cycling": "bicycling", "driving": "driving"}
_POINTING = re.compile(r"(?:there|here|it|this|that|these|those|them|him|her|"
                       r"(?:this|that|the same) (?:place|address|one))", re.I)
#: "take me to settings" is Atlas's own screen, never a place on a map.
_ATLAS_PLACE = re.compile(
    r"(?:(?:the|my|atlas)\s+)?(?:.*\bsettings\b.*|brain|second brain|history|chat history|"
    r"tutorials?|help|privacy|projects?|tasks?|reminders|notes|home screen|memory(?: map)?|"
    r"approvals?|story desk|stories|what asks first|.*\b(?:page|screen|tab|menu)\b.*)", re.I)
#: "navigate to example.com and click Sign in" is a web job for the model, and
#: "directions to make bread" is a question, not a place.
_NOT_A_PLACE = re.compile(
    r"://|\bwww\.|\b[a-z0-9-]+\.(?:com|org|net|io|dev|app|gov|edu|co)\b"
    r"|\b(?:website|web site|webpage|url|folder|file|directory)\b"
    r"|\band (?:click|open|search|find|log|sign|download|read|check|tell|type|press|buy|order|book)\b",
    re.I)
_HOW_TO = re.compile(r"(?:make|making|cook|cooking|bake|baking|build|building|set up|setting up|"
                     r"install|installing|fix|fixing|assemble|assembling|tie|fold|become)\b", re.I)

SAY_PLACES = ("Tell me the places by name (a name or an address), like \"take me to the "
              "library and then to the station\". Nothing was opened.")


def parse_trip(text: str) -> Optional[Trip]:
    """A "take me to A then B" sentence, or None. The places are the owner's
    own words, unchanged apart from their edges."""
    s = _clean(text)
    if not s or len(s) > 500 or "\n" in s:
        return None
    m = _TRIP.fullmatch(s)
    if not m:
        return None
    rest = m.group("rest")
    mode, app = "driving", (m.group("open_app") or "").lower()
    verb = (m.group("verb") or "").lower()
    if verb == "walk me" or m.group("way"):
        mode = _MODES.get((m.group("way") or "walking").lower(), "driving")
    for _ in range(4):
        before = rest
        rest = _TAIL.sub("", rest).strip()
        rest = _ON_DEVICE.sub("", rest).strip()
        found = _WITH_APP.search(rest)
        if found:
            app, rest = found.group("app").lower(), rest[:found.start()].strip()
        found = _BY.search(rest)
        if found:
            mode = _MODES["foot" if found.group("foot") else found.group("by").lower()]
            rest = rest[:found.start()].strip()
        if rest == before:
            break
    stops = tuple(p.strip(" ,;.") for p in _NEXT.split(rest))
    stops = tuple(p for p in stops if p)
    if not stops:
        return None
    said_maps = bool(m.group("open") or m.group("directions") or app)
    # "take me to bed" and "get me to sleep" are not trips: one place after
    # those two verbs counts only when maps or directions were named.
    if len(stops) == 1 and verb in ("take me", "get me") and not said_maps:
        return None
    if any(_ATLAS_PLACE.fullmatch(p) or _NOT_A_PLACE.search(p) for p in stops):
        return None
    if m.group("directions") and _HOW_TO.match(stops[0]):
        return None
    if any(_POINTING.fullmatch(p) for p in stops):
        return Trip((), mode, app, SAY_PLACES)
    if len(stops) > MAX_STOPS:
        return Trip((), mode, app, f"That is {len(stops)} places, and a maps link takes "
                                   f"{MAX_STOPS} at most. Nothing was opened.")
    if any(len(p) > 120 for p in stops):
        return None
    return Trip(stops, mode, app)


def maps_url(trip: Trip) -> str:
    """Google Maps' documented directions link, every place encoded."""
    url = (MAPS_PREFIX + "&destination=" + quote(trip.stops[-1], safe="")
           + "&travelmode=" + trip.mode)
    if len(trip.stops) > 1:
        url += "&waypoints=" + "%7C".join(quote(p, safe="") for p in trip.stops[:-1])
    return url


def listed(stops) -> str:
    return stops[0] if len(stops) == 1 else ", then ".join(stops)


def trip_app(trip: Trip) -> str:
    """The maps app for this trip: the one named now, else the owner's stated
    exception, else "" (the device's default)."""
    return trip.app or load()["exceptions"].get("maps", "").lower()


def pc_trip_words(trip: Trip) -> str:
    said = (f"Opening Google Maps in your web browser on this PC, with directions to "
            f"{listed(trip.stops)}. The place names go to Google.")
    app = trip_app(trip)
    if app and app != "google maps":
        said += (f" I can't hand {app.title()} a route on this PC, so I used Google Maps.")
    return said


def phone_trip_words(trip: Trip) -> str:
    app = trip_app(trip)
    name = app.title() if app else "your maps app"
    said = f"Asking your phone to open {name} for {listed(trip.stops)}."
    if len(trip.stops) > 1:
        if app and app != "google maps":
            said += (f" Atlas can only give {name} one place, so it opens {trip.stops[0]} "
                     f"first. Still to go after that: {listed(trip.stops[1:])}.")
        elif not app:
            said += (" If that app can't take several stops, your phone opens the first "
                     "one and tells you.")
    return said


# --------------------------------------------------------------------------
#   The routes (GET/POST /api/default-apps), installed by jarvis_answer_style
# --------------------------------------------------------------------------

def handle_get() -> tuple:
    return 200, view()


def handle_post(body, *, gate: Optional[Callable] = None,
                read: Optional[Callable] = None) -> tuple:
    do = str((body or {}).get("do") or "") if isinstance(body, dict) else ""
    if do == "keep":
        out = start_keeping(gate, read)
    elif do == "refresh":
        out = refresh(read)
    elif do in ("ask", "delete"):
        use_ask()
        out = {"ok": True}
    elif do == "forget_exception" and body.get("category") in CATEGORIES:
        clear_exception(body["category"])
        out = {"ok": True}
    else:
        return 400, {"ok": False, "error": "Say what to change: keep, refresh, ask, "
                                           "delete or forget_exception."}
    return (200 if out.get("ok") else 409), dict(view(), **out)


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap `handler_cls.do_GET`/`do_POST` so this module answers its own
    route, behind the server's own origin and token checks."""
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(get0, "_jarvis_default_apps", False):
        return "default-apps   (already on)"

    def _mine(self) -> bool:
        return urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/") == ROUTE

    def _allowed(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:                                   # noqa: BLE001
            self._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False
        return True

    def do_GET(self):
        if not _mine(self):
            return get0(self)
        if not _allowed(self):
            return None
        try:
            code, out = handle_get()
        except Exception as exc:                            # noqa: BLE001
            code, out = 503, {"available": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        if not _mine(self):
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception:                                   # noqa: BLE001
            body = None
        try:
            code, out = handle_post(body)
        except Exception as exc:                            # noqa: BLE001
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_default_apps = True
    do_POST._jarvis_default_apps = True
    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    return "default-apps   this PC's default apps (GET/POST /api/default-apps)"
