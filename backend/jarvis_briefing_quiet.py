"""jarvis_briefing_quiet.py - "Less of this" on a morning briefing section
(the owner's 2026-12-12 pick 2 from the noticing-gaps review).

NEW MODULE, shipped whole. Its route, /api/briefing/quiet, is added by the
ready plug-in `briefing-quiet` (plugins/ready/briefing-quiet/plugin.json), so
no patch is needed. jarvis_briefing.py asks it, through an optional import,
which sections to leave out.

WHAT IT IS, IN PLAIN WORDS
A section of the morning briefing (the news, the weather, "Calendar clashes",
the to-do list...) can be hidden for 1 day, 7 days or 30 days. While it is
hidden it is left out of every briefing - the one already on screen too - and
the briefing lists it at the end as "Hidden for now", with a way to show it
again at once. When the time runs out it comes back by itself.

WHAT IT NEVER DOES
* It never hides the approval cards that are waiting for you (key
  "approvals"): a card you never hear about is a card you cannot answer, and
  the project never makes a decision on your behalf (CLAUDE.md rule 4).
* It never deletes anything and never changes what Jarvis reads. Hiding is
  a view choice: the sources are read exactly as before.
* It needs no approval card either way. Hiding shows you LESS, and showing
  again puts back what was there - the same rule "turning it off is
  immediate" follows everywhere else in the app.

THE ANSWER
Every change answers {"ok", "said", "message", "quiet"}: "said" and "message"
are the same sentence ("message" is the field the phone's DesktopWrite reads
for any write), and "quiet" is the list as it stands now.

THE FILE
`briefing-quiet.json` in the Jarvis settings folder:
{"version": 1, "quiet": {"<key>": {"until": <unix time>, "title": "..."}}}.
A section key and its title, nothing from inside the section. An unreadable
or damaged file hides nothing (everything is shown), and says why.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Optional

try:
    import jarvis_framework as fw  # type: ignore
except Exception:  # noqa: BLE001
    fw = None

ROUTE = "/api/briefing/quiet"
FILE_NAME = "briefing-quiet.json"

#: The only lengths offered. Matches both apps' buttons.
DAYS = (1, 7, 30)

#: Sections that are always shown, and why (the apps show the sentence when
#: someone tries).
NEVER = {
    "approvals": "Approval cards waiting for you are always shown, so none is missed.",
}

_KEY = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
_TITLE_MAX = 60
_LOCK = threading.Lock()

SAID_HIDDEN = "{title} is hidden from your briefing until {when}."
SAID_SHOWN = "{title} is back in your briefing."
SAID_NOT_HIDDEN = "{title} was not hidden."
SAID_DAMAGED = ("The list of hidden briefing sections could not be read, so every "
                "section is shown.")
HIDDEN_LABEL = "Hidden for now"


def _config_dir() -> Path:
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:  # noqa: BLE001
            pass
    env = os.environ.get("OPENJARVIS_CONFIG_DIR")
    if env:
        return Path(os.path.expanduser(env))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def path() -> Path:
    env = os.environ.get("JARVIS_BRIEFING_QUIET_FILE")
    return Path(env) if env else _config_dir() / FILE_NAME


def _clean_title(title, key: str) -> str:
    t = " ".join(str(title or "").split())[:_TITLE_MAX]
    return t or key.replace("_", " ").capitalize()


def _read() -> tuple:
    """(entries, why). No file: ({}, ""). Damaged: ({}, SAID_DAMAGED)."""
    try:
        raw = path().read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}, ""
    except OSError:
        return {}, SAID_DAMAGED
    try:
        doc = json.loads(raw)
        quiet = doc.get("quiet") if isinstance(doc, dict) else None
        if not isinstance(quiet, dict):
            raise ValueError
    except Exception:  # noqa: BLE001
        return {}, SAID_DAMAGED
    out = {}
    for key, entry in quiet.items():
        if not isinstance(key, str) or not _KEY.match(key) or key in NEVER:
            continue
        if not isinstance(entry, dict):
            continue
        until = entry.get("until")
        if isinstance(until, bool) or not isinstance(until, (int, float)):
            continue
        out[key] = {"until": float(until), "title": _clean_title(entry.get("title"), key)}
    return out, ""


def _write(entries: dict) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps({"version": 1, "quiet": entries}, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def _when_words(until: float, now: float) -> str:
    """'tomorrow at 07:00', 'Saturday 19 December'. Plain, local time."""
    a, b = time.localtime(now), time.localtime(until)
    if (a.tm_year, a.tm_mon, a.tm_mday) == (b.tm_year, b.tm_mon, b.tm_mday):
        return time.strftime("%H:%M today", b)
    nxt = time.localtime(now + 86400)
    if (nxt.tm_year, nxt.tm_mon, nxt.tm_mday) == (b.tm_year, b.tm_mon, b.tm_mday):
        return time.strftime("tomorrow at %H:%M", b)
    return f"{time.strftime('%A', b)} {b.tm_mday} {time.strftime('%B', b)}"


def hidden(now: Optional[float] = None) -> dict:
    """{key: {"until", "title"}} for the sections hidden right now. Time that
    has run out is dropped here, so a section comes back by itself."""
    now = time.time() if now is None else float(now)
    entries, _ = _read()
    return {k: v for k, v in entries.items() if v["until"] > now}


def listing(now: Optional[float] = None) -> list:
    """The hidden sections as the apps draw them, soonest back first."""
    now = time.time() if now is None else float(now)
    rows = [{"key": k, "title": v["title"], "until": v["until"],
             "until_words": _when_words(v["until"], now)}
            for k, v in hidden(now).items()]
    rows.sort(key=lambda r: (r["until"], r["key"]))
    return rows


def hide(key, days, title=None, now: Optional[float] = None) -> tuple:
    """Hide one section for `days` (1, 7 or 30). Returns (code, body)."""
    now = time.time() if now is None else float(now)
    if not isinstance(key, str) or not _KEY.match(key):
        return 400, {"ok": False, "error": "send the section's key"}
    if key in NEVER:
        return 200, {"ok": False, "said": NEVER[key], "message": NEVER[key], "quiet": listing(now)}
    if isinstance(days, bool) or days not in DAYS:
        return 400, {"ok": False, "error": "days must be 1, 7 or 30"}
    t = _clean_title(title, key)
    until = now + days * 86400
    with _LOCK:
        entries, _ = _read()
        entries = {k: v for k, v in entries.items() if v["until"] > now}
        entries[key] = {"until": until, "title": t}
        _write(entries)
    said = SAID_HIDDEN.format(title=t, when=_when_words(until, now))
    return 200, {"ok": True, "said": said, "message": said, "quiet": listing(now)}


def show(key, now: Optional[float] = None) -> tuple:
    """Show one section again at once. Returns (code, body)."""
    now = time.time() if now is None else float(now)
    if not isinstance(key, str) or not _KEY.match(key):
        return 400, {"ok": False, "error": "send the section's key"}
    with _LOCK:
        entries, _ = _read()
        gone = entries.pop(key, None)
        entries = {k: v for k, v in entries.items() if v["until"] > now}
        _write(entries)
    title = gone["title"] if gone else _clean_title(None, key)
    said = (SAID_SHOWN if gone and gone["until"] > now else SAID_NOT_HIDDEN).format(title=title)
    return 200, {"ok": True, "said": said, "message": said, "quiet": listing(now)}


def apply(b, now: Optional[float] = None, render=None):
    """A briefing with its hidden sections left out and listed under "quiet".
    Never hides the approvals section. `render` rebuilds the plain text when
    something was left out. With nothing hidden the briefing comes back
    exactly as it was (no "quiet" key). Anything that goes wrong shows
    everything."""
    if not isinstance(b, dict):
        return b
    now = time.time() if now is None else float(now)
    try:
        off = hidden(now)
    except Exception:  # noqa: BLE001
        off = {}
    if not off:
        return b
    out = dict(b)
    sections = list(b.get("sections") or [])
    kept = [s for s in sections
            if not (isinstance(s, dict) and s.get("key") in off and s.get("key") not in NEVER)]
    out["sections"] = kept
    out["quiet"] = [{"key": k, "title": v["title"], "until": v["until"],
                     "until_words": _when_words(v["until"], now)}
                    for k, v in sorted(off.items(), key=lambda kv: (kv[1]["until"], kv[0]))]
    if len(kept) != len(sections) and callable(render):
        try:
            out["text"] = render(out)
            if out["quiet"]:
                out["text"] += "\n" + HIDDEN_LABEL + ": " + ", ".join(
                    f"{q['title']} (until {q['until_words']})" for q in out["quiet"])
        except Exception:  # noqa: BLE001
            pass
    return out


def handle_get() -> tuple:
    _, why = _read()
    body = {"ok": True, "quiet": listing(), "days": list(DAYS),
            "never": sorted(NEVER)}
    if why:
        body["why"] = why
    return 200, body


def handle_post(body) -> tuple:
    if not isinstance(body, dict):
        return 400, {"ok": False, "error": "send a JSON object"}
    key = body.get("key")
    if body.get("show") is True:
        return show(key)
    return hide(key, body.get("days"), body.get("title"))


def install(handler_cls, *, origin_ok, token_ok, read_body) -> str:
    """Wrap do_GET/do_POST so this module answers /api/briefing/quiet. The
    shape jarvis_task_board.install uses; the ready plug-in briefing-quiet
    names this module, so no patch is needed."""
    from urllib.parse import urlsplit
    get0, post0 = handler_cls.do_GET, handler_cls.do_POST
    if getattr(get0, "_jarvis_briefing_quiet", False):
        return "briefing-quiet  hide a briefing section for a while (already on)"

    def _allowed(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:  # noqa: BLE001
            self._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False
        return True

    def do_GET(self):
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        if route != ROUTE:
            return get0(self)
        if not _allowed(self):
            return None
        try:
            code, out = handle_get()
        except Exception as exc:  # noqa: BLE001
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    def do_POST(self):
        route = urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")
        if route != ROUTE:
            return post0(self)
        if not _allowed(self):
            return None
        try:
            body = json.loads(read_body(self) or b"{}")
        except Exception:  # noqa: BLE001
            body = None
        try:
            code, out = handle_post(body)
        except Exception as exc:  # noqa: BLE001
            code, out = 503, {"ok": False, "error": type(exc).__name__}
        return self._send(code, out)

    do_GET._jarvis_briefing_quiet = True   # type: ignore[attr-defined]
    do_POST._jarvis_briefing_quiet = True  # type: ignore[attr-defined]
    handler_cls.do_GET, handler_cls.do_POST = do_GET, do_POST
    return "briefing-quiet  hide a briefing section for a while (GET/POST /api/briefing/quiet)"
