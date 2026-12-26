"""jarvis_show_where.py - "show me where to click" (2026-12-13).

"Show me where to click to save" or "highlight the print button" draws an
outline round that control in the program the owner was just using, and the
owner presses it himself. Atlas NEVER clicks here. This is the owner's choice of
2026-12-13, from the competitor list: Copilot Vision highlights the button
instead of pressing it. It is safer than clicking, and it teaches.

NEW MODULE, shipped whole. It reads; it never acts.

WHAT IT READS, AND IN WHAT ORDER
  1. The window the owner was just using: the top window in Windows' own order
     that is not one of Atlas's windows and not the desktop or the taskbar
     (`_behind_snapshot`). Asking in Atlas's chat or in Atlas Live puts Atlas in
     front, so "the window in front" would always be Atlas itself.
  2. The same privacy rules as Look at this, BEFORE a single control is read:
     `jarvis_screen.pause_reason` (the Never look at list, private browser
     windows, a password box in front, capture protection, Protected from
     Jarvis, the lock screen, admin prompts, Atlas's own windows), then the
     desktop hard denylist (`jarvis_ui_control.denied_process_refusal`:
     password managers, terminals, Task Manager, the registry), then the
     secret hand-off's read pause.
  3. That ONE window's accessibility tree: each control's name, kind, whether
     it is greyed out, and where it is on the screen. A password control and
     everything inside it is skipped, never read. At most READ_BUDGET controls.
  4. The best match for the owner's own words, by the words they share.

WHAT IT SENDS, AND WHAT IT KEEPS
  * One event, `show_where`, with four numbers (where on the screen) and how
    many seconds to show the outline - never a word from the screen. The PC
    app draws the outline (jarvis-desktop src-tauri/src/show_where.rs), in a
    window that clicks go straight through, and takes it away by itself.
  * The answer names the control in the OWNER'S words ("the button for
    save"), and the program's name. The control's own label is not repeated:
    a list item in a mail program can be a private subject line.
  * Nothing is written to a file, a log or an audit row. The switch is the
    only thing this module saves.

FROM THE PHONE: refused in one sentence. The outline is on the PC's own screen,
and a phone asking would read what is on a screen nobody may be looking at.

THE SWITCH ("Show me where to click")
ON by default: it only ever runs when the owner asks. Off, the sentences get one
honest line saying so. At once both ways, no card - it only stops or restarts a
read the owner asks for himself. PC Settings, chat and Atlas Live.

Stored in show_where.json in the settings folder. Stdlib only; ASCII only.
"""
from __future__ import annotations

import json
import ntpath
import os
import re
import threading
from pathlib import Path
from typing import Callable, Optional

try:
    import jarvis_framework as fw
except Exception:  # pragma: no cover - shipped beside it on the PC
    fw = None  # type: ignore

PATH = "/api/show-where"
FILE_NAME = "show_where.json"
EVENT_KIND = "show_where"

#: How long the outline stays up, and how far round the control it is drawn.
SHOW_SECONDS = 8
PAD = 4
#: The most controls read from one window, and how deep.
READ_BUDGET = 900
READ_DEPTH = 14
#: The most words of the owner's that are matched.
MAX_WHAT_WORDS = 8
MAX_WHAT_CHARS = 80

#: Kinds of control a person presses. Any named control can be outlined; one of
#: these wins a tie.
PRESSABLE = ("button", "menuitem", "hyperlink", "tabitem", "checkbox", "radiobutton",
             "splitbutton", "listitem", "treeitem", "combobox", "menu", "edit")

#: What each kind is called in the answer.
KIND_WORDS = {
    "button": "button", "splitbutton": "button", "menuitem": "menu item",
    "menu": "menu", "menubar": "menu", "hyperlink": "link", "tabitem": "tab",
    "checkbox": "tick box", "radiobutton": "option", "listitem": "item in the list",
    "treeitem": "item in the list", "combobox": "list box", "edit": "box",
    "text": "label", "image": "picture",
}

#: Words that never decide a match.
_STOP = frozenset({
    "a", "an", "the", "to", "for", "of", "on", "in", "my", "this", "that", "it",
    "is", "i", "me", "and", "or", "button", "buttons", "menu", "tab", "link",
    "option", "icon", "box", "field", "thing", "one", "please", "can", "you",
    "where", "click", "press", "tap", "here", "there", "now",
})

_LOCK = threading.Lock()

OFF_WORDS = ("Show me where to click is off, so I did not look. Turn it on in Settings, "
             "Show me where to click, or say \"turn on show me where to click\".")
PHONE_WORDS = ("Show me where to click outlines a button on your PC's own screen, so ask "
               "from the PC.")
EMPTY_WORDS = "Say what to look for, like \"show me where to click to save\"."
PLATFORM_WORDS = ("Show me where to click needs Windows' accessibility reader, which this "
                  "PC cannot use right now, so nothing was outlined.")
NO_WINDOW_WORDS = ("I could not find another program's window to look in. Click into the "
                   "program first, then ask again.")
NEVER_CLICKS = "Press it yourself when you're ready. I won't click it."


class Refused(Exception):
    """A change that was not made, in words."""


# --------------------------------------------------------------------------
#   The switch
# --------------------------------------------------------------------------

def _config_dir() -> Path:
    if fw is not None:
        try:
            return Path(fw.CONFIG_DIR)
        except Exception:
            pass
    for name in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR"):
        raw = os.environ.get(name)
        if raw:
            return Path(os.path.expanduser(raw))
    return Path(os.path.expanduser("~")) / ".openjarvis"


def file_path() -> Path:
    return _config_dir() / FILE_NAME


def enabled() -> bool:
    """ON unless the file says false. A missing or damaged file reads as ON."""
    try:
        doc = json.loads(file_path().read_text(encoding="utf-8"))
    except Exception:
        return True
    return not (isinstance(doc, dict) and doc.get("enabled") is False)


def set_enabled(on: bool) -> dict:
    p = file_path()
    with _LOCK:
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_name(p.name + ".tmp")
            tmp.write_text(json.dumps({"enabled": bool(on)}), encoding="utf-8")
            os.replace(tmp, p)
        except OSError as exc:
            raise Refused("The Show me where to click setting could not be saved (%s)."
                          % type(exc).__name__)
    return view(said=switch_words(bool(on)))


def switch_words(on: bool) -> str:
    if on:
        return ("Show me where to click is on: ask \"show me where to click to save\" and "
                "I'll outline it. I never click it for you.")
    return "Show me where to click is off: I won't outline buttons in other programs."


def view(said: str = "") -> dict:
    out = {"ok": True, "enabled": enabled(), "seconds": SHOW_SECONDS}
    if said:
        out["said"] = said
    return out


# --------------------------------------------------------------------------
#   Matching the owner's words to a control (pure; tested)
# --------------------------------------------------------------------------

def _stem(word: str) -> str:
    w = word.lower()
    for end in ("ing", "es", "s"):
        if len(w) > len(end) + 2 and w.endswith(end):
            w = w[: -len(end)]
            break
    if len(w) > 3 and w.endswith("e"):
        w = w[:-1]
    return w


def words_of(text) -> list:
    """The deciding words of `text`, in order, stemmed, with no repeats."""
    out = []
    for w in re.findall(r"[a-z0-9]+", str(text or "").lower().replace("&", " ")):
        if w in _STOP:
            continue
        s = _stem(w)
        if s and s not in out:
            out.append(s)
    return out


def clean_what(what) -> str:
    """The owner's words, cut to size, with edge punctuation and quotes off."""
    s = re.sub(r"\s+", " ", str(what or "")).strip(" \t.,!?;:\"'")
    s = s.replace("\u201c", "").replace("\u201d", "").replace("\u2019", "'")
    return s[:MAX_WHAT_CHARS]


def _kind(control: dict) -> str:
    return re.sub(r"[^a-z]", "", str(control.get("control_type") or "").lower()
                  .replace("control", ""))


def _usable(control: dict) -> bool:
    if not isinstance(control, dict) or control.get("password"):
        return False
    if control.get("offscreen") is True:
        return False
    r = control.get("rect")
    if not (isinstance(r, (list, tuple)) and len(r) == 4):
        return False
    try:
        left, top, right, bottom = (int(v) for v in r)
    except (TypeError, ValueError):
        return False
    return right - left >= 2 and bottom - top >= 2 and bool(str(control.get("name") or "").strip())


def score(what_words: list, control: dict) -> float:
    """0 when the control does not match; higher is better. Every one of the
    owner's words found in the control's name counts; a name that is exactly
    the owner's words wins; a pressable kind breaks a tie."""
    if not what_words or not _usable(control):
        return 0.0
    name_words = words_of(control.get("name"))
    if not name_words:
        return 0.0
    hit = sum(1 for w in what_words if w in name_words)
    if hit == 0:
        return 0.0
    share = hit / len(what_words)
    if share < 0.5:
        return 0.0
    out = share + 0.25 * (hit / len(name_words))
    if name_words == what_words:
        out += 1.0
    if _kind(control) in PRESSABLE:
        out += 0.1
    if control.get("enabled") is False:
        out -= 0.05
    return out


def best(what: str, controls: list) -> tuple:
    """(the best control or None, how many controls share its score)."""
    want = words_of(what)[:MAX_WHAT_WORDS]
    top, n, top_score = None, 0, 0.0
    for c in controls or []:
        s = score(want, c)
        if s <= 0:
            continue
        if s > top_score + 1e-9:
            top, n, top_score = c, 1, s
        elif abs(s - top_score) <= 1e-9:
            n += 1
    return top, n


def outline_of(control: dict, pad: int = PAD) -> dict:
    """Where to draw: {"x", "y", "w", "h"} in screen pixels, a few pixels
    round the control so the outline does not cover it."""
    left, top, right, bottom = (int(v) for v in control["rect"])
    return {"x": left - pad, "y": top - pad, "w": (right - left) + 2 * pad,
            "h": (bottom - top) + 2 * pad}


def kind_words(control: dict) -> str:
    return KIND_WORDS.get(_kind(control), "control")


# --------------------------------------------------------------------------
#   The real world (Windows; injectable everywhere)
# --------------------------------------------------------------------------

def _behind_snapshot() -> Optional[dict]:  # pragma: no cover - needs a desktop
    """The window the owner was just using, in `jarvis_screen.pause_reason`'s
    shape plus "pid": the top window in Windows' own order that is visible, not
    minimised, not hidden by Windows, not a tool window, and not Atlas's own or
    the desktop's. None when there is none or nothing can be read."""
    import ctypes
    from ctypes import wintypes
    import jarvis_front as front
    import jarvis_screen_win as SW

    locked = SW._locked_now()
    if locked is True:
        return {"exe": "", "title": "", "cls": "", "host": "", "hwnd": None, "locked": True}
    if locked is None:
        return None
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    dwm = ctypes.WinDLL("dwmapi")
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.IsWindowVisible.argtypes = (wintypes.HWND,)
    user32.IsIconic.argtypes = (wintypes.HWND,)
    user32.GetWindowLongW.argtypes = (wintypes.HWND, ctypes.c_int)
    user32.GetClassNameW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    user32.GetWindowTextLengthW.argtypes = (wintypes.HWND,)
    user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
    user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.QueryFullProcessImageNameW.argtypes = (
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)

    def exe_of_pid(pid: int) -> str:
        h = kernel32.OpenProcess(0x1000, False, pid)
        if not h:
            return ""
        try:
            size = wintypes.DWORD(1024)
            buf = ctypes.create_unicode_buffer(1024)
            if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                return buf.value
            return ""
        finally:
            kernel32.CloseHandle(h)

    def cloaked(hwnd) -> bool:
        val = ctypes.c_int(0)
        try:
            dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(val), ctypes.sizeof(val))
        except Exception:
            return False
        return val.value != 0

    found = []
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def each(hwnd, _l):
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd) or cloaked(hwnd):
            return True
        if user32.GetWindowLongW(hwnd, -20) & 0x80:        # WS_EX_TOOLWINDOW
            return True
        n = int(user32.GetWindowTextLengthW(hwnd))
        if n <= 0:
            return True
        cbuf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, cbuf, 256)
        if cbuf.value in front.NEUTRAL_CLASSES:
            return True
        tbuf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, tbuf, n + 1)
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        exe = exe_of_pid(pid.value)
        base = ntpath.basename(exe).lower()
        if (base in front.JARVIS_EXES or base in front.NEUTRAL_EXES
                or front._is_jarvis_title(tbuf.value)):
            return True
        found.append({"exe": exe, "title": tbuf.value, "cls": cbuf.value,
                      "hwnd": int(hwnd), "pid": int(pid.value)})
        return False

    user32.EnumWindows(proc(each), 0)
    if not found:
        return None
    got = found[0]
    base = ntpath.basename(str(got["exe"] or "")).lower()
    host = ""
    if base in front.BROWSERS:
        try:
            with front._thread_context():
                host = front.host_of(front._address_box_value(got["hwnd"], front.BROWSERS[base]))
        except Exception:
            host = ""
    fg = user32.GetForegroundWindow()
    # The window is behind Atlas, so its focused control is not where the
    # owner is typing; when it IS in front (Atlas Live leaves focus alone), the
    # password-box rule is asked of it exactly as Look at this asks it.
    password = SW._password_focused() if fg and int(fg) == got["hwnd"] else False
    return {**got, "host": host, "locked": False,
            "capture_protected": SW._capture_protected(got["hwnd"]),
            "password_focused": password}


def _default_tree(snap: dict) -> list:  # pragma: no cover - needs a desktop
    """Every named control of ONE window, flat, in reading order:
    {"name", "control_type", "enabled", "offscreen", "rect", "password"}.
    A password control and all that is inside it are skipped unread."""
    import ctypes
    import jarvis_ui_control as UI
    auto = UI._uia_lib()
    UI.ensure_uia_com_on_this_thread(auto)
    user32 = ctypes.WinDLL("user32")
    old = None
    try:   # per-monitor DPI, so the rectangles are the screen's real pixels
        user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        old = user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        old = None
    out = []
    try:
        top = auto.ControlFromHandle(int(snap["hwnd"]))
        if top is None:
            return []
        stack = [(top, 0)]
        while stack and len(out) < READ_BUDGET:
            ctrl, depth = stack.pop()
            try:
                if bool(ctrl.IsPassword):
                    continue
            except Exception:
                pass
            if depth > 0:
                row = {"name": "", "control_type": "", "enabled": True, "offscreen": False,
                       "rect": None, "password": False}
                try:
                    row["name"] = ctrl.Name or ""
                    row["control_type"] = ctrl.ControlTypeName or ""
                    row["enabled"] = bool(ctrl.IsEnabled)
                    row["offscreen"] = bool(ctrl.IsOffscreen)
                    r = ctrl.BoundingRectangle
                    row["rect"] = (int(r.left), int(r.top), int(r.right), int(r.bottom))
                except Exception:
                    pass
                out.append(row)
            if depth < READ_DEPTH:
                try:
                    kids = ctrl.GetChildren()
                except Exception:
                    kids = []
                for k in reversed(kids):
                    stack.append((k, depth + 1))
    finally:
        if old is not None:
            try:
                user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(old))
            except Exception:
                pass
    return out


def _default_publish(kind: str, data: dict) -> bool:
    try:
        import jarvis_events
        jarvis_events.BUS.publish(kind, data)
        return True
    except Exception:
        return False


def _default_never():
    import jarvis_screen
    return jarvis_screen.NeverLook()


def _refusal_for(snap: dict, never) -> Optional[str]:
    """The pause rules, the hard denylist and the secret hand-off pause, in that
    order, or None when the window may be read."""
    import jarvis_screen
    try:
        reason = jarvis_screen.pause_reason(snap, never)
    except Exception:
        reason = "cannot_check"
    if reason:
        said = jarvis_screen.PAUSE_SAID.get(reason)
        if not said:
            said = ("That window is not one Atlas looks at ("
                    + str(jarvis_screen.PAUSE_WORDS.get(reason) or reason) + "), so I'm not looking.")
        return said
    try:
        import jarvis_ui_control as UI
    except Exception:
        return PLATFORM_WORDS
    exe = ntpath.basename(str(snap.get("exe") or ""))
    denial = UI.denied_process_refusal(str(snap.get("title") or ""), exe)
    if denial:
        return denial
    try:
        held = UI._secret_read_guard(snap.get("pid") or 0, snap.get("hwnd") or 0,
                                     snap.get("cls") or "")
    except Exception:
        held = None
    return held or None


# --------------------------------------------------------------------------
#   Asking
# --------------------------------------------------------------------------

def find(what, *, window: Optional[Callable] = None, tree: Optional[Callable] = None,
         never=None, publish: Optional[Callable] = None, refusal: Optional[Callable] = None,
         on: Optional[bool] = None) -> dict:
    """Outline the control the owner named. Never raises; never clicks.

    Returns {"ok", "words", "outlined"} and, when one was outlined, "app",
    "kind" and "outline" (the four numbers that were sent). `window`, `tree`,
    `never`, `publish` and `refusal` inject the real world for the tests."""
    is_on = enabled() if on is None else bool(on)
    if not is_on:
        return {"ok": False, "words": OFF_WORDS, "outlined": False, "why": "off"}
    wanted = clean_what(what)
    if not words_of(wanted):
        return {"ok": False, "words": EMPTY_WORDS, "outlined": False, "why": "empty"}
    try:
        snap = (window or _behind_snapshot)()
    except Exception:
        return {"ok": False, "words": PLATFORM_WORDS, "outlined": False, "why": "platform"}
    if not isinstance(snap, dict) or (not snap.get("hwnd") and not snap.get("locked")):
        return {"ok": False, "words": NO_WINDOW_WORDS, "outlined": False, "why": "no_window"}
    try:
        import jarvis_screen
        app = jarvis_screen.program_name(snap.get("exe"))
    except Exception:
        e = ntpath.basename(str(snap.get("exe") or ""))
        app = (e[:-4] if e.lower().endswith(".exe") else e) or "that program"
    if refusal is None:
        try:
            lst = never if never is not None else _default_never()
        except Exception:
            lst = None
        if lst is None:
            return {"ok": False, "outlined": False, "why": "list_unreadable",
                    "words": "I can't read your Never look at list, so I'm not looking."}
        said = _refusal_for(snap, lst)
    else:
        said = refusal(snap)
    if said:
        return {"ok": False, "words": said, "outlined": False, "why": "look_paused"}
    try:
        controls = list((tree or _default_tree)(snap) or [])
    except Exception:
        return {"ok": False, "words": PLATFORM_WORDS, "outlined": False, "why": "platform"}
    if not any(_usable(c) for c in controls):
        return {"ok": False, "outlined": False, "why": "no_names",
                "words": ("%s does not tell Windows the names of its buttons, so I can't "
                          "point at one there." % app)}
    got, n = best(wanted, controls)
    if got is None:
        return {"ok": False, "outlined": False, "why": "not_found", "app": app,
                "words": ("I couldn't find \"%s\" in %s. If it's inside a menu, open the menu "
                          "first and ask again." % (wanted, app))}
    box = outline_of(got)
    sent = (publish or _default_publish)(EVENT_KIND, {"state": "show", **box,
                                                      "seconds": SHOW_SECONDS})
    kind = kind_words(got)
    if sent is False:
        return {"ok": False, "outlined": False, "why": "not_drawn", "app": app, "kind": kind,
                "words": "I found it in %s, but the outline could not be drawn just now." % app}
    words = "I outlined the %s for \"%s\" in %s. %s" % (kind, wanted, app, NEVER_CLICKS)
    if got.get("enabled") is False:
        words += " It looks greyed out right now, so it may not do anything yet."
    if n > 1:
        words += " %d things match; I outlined the first one." % n
    return {"ok": True, "outlined": True, "words": words, "app": app, "kind": kind,
            "outline": box}


def clear(*, publish: Optional[Callable] = None) -> dict:
    """Take the outline away now (it also goes by itself)."""
    (publish or _default_publish)(EVENT_KIND, {"state": "clear"})
    return {"ok": True, "words": "The outline is gone."}


# --------------------------------------------------------------------------
#   Routes: the switch only. Finding is asked in chat or Atlas Live.
# --------------------------------------------------------------------------

def handle_get(route: str) -> tuple:
    if route != PATH:
        return 404, {"error": "that address is not an Atlas route"}
    return 200, view()


def handle_post(route: str, body) -> tuple:
    if route != PATH:
        return 404, {"error": "that address is not an Atlas route"}
    if not isinstance(body, dict) or not isinstance(body.get("enabled"), bool):
        return 400, {"ok": False, "why": "Send {\"enabled\": true or false}."}
    try:
        return 200, set_enabled(body["enabled"])
    except Refused as exc:
        return 400, {"ok": False, "why": str(exc)}


def install(handler_cls, *, origin_ok, token_ok, read_body=None) -> str:
    """Answer GET and POST /api/show-where after the server's own origin and
    token checks; every other request goes to the original handler."""
    if handler_cls.__dict__.get("_jarvis_show_where_on"):
        return "  showwhere  Show me where to click (already on)"
    get0 = handler_cls.do_GET
    post0 = getattr(handler_cls, "do_POST", None)

    def _allowed(self) -> bool:
        try:
            if not origin_ok(self):
                self._send(403, {"error": "cross-origin request refused"})
                return False
            if not token_ok(self):
                self._send(401, {"error": "bad or missing X-Jarvis-Token"})
                return False
        except Exception:
            self._send(401, {"error": "bad or missing X-Jarvis-Token"})
            return False
        return True

    def _route(self) -> str:
        from urllib.parse import urlsplit
        return urlsplit(str(getattr(self, "path", "") or "")).path.rstrip("/")

    def do_GET(self):
        if _route(self) != PATH:
            return get0(self)
        if not _allowed(self):
            return None
        code, out = handle_get(PATH)
        return self._send(code, out)

    def do_POST(self):
        if _route(self) != PATH:
            if post0 is None:
                return self._send(404, {"error": "that address is not an Atlas route"})
            return post0(self)
        if not _allowed(self):
            return None
        if read_body is None:
            return self._send(501, {"ok": False, "why": "This PC cannot read the change."})
        try:
            raw = read_body(self) or b"{}"
            if len(raw) > 1024:
                return self._send(413, {"ok": False, "why": "That request is too big."})
            body = json.loads(raw)
        except Exception:
            body = None
        code, out = handle_post(PATH, body)
        return self._send(code, out)

    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    handler_cls._jarvis_show_where_on = True
    return "  showwhere  Show me where to click: on"
