"""jarvis_hands_off.py - "Hands off: you take over" (2026-12-19).

While Atlas is clicking and typing in another program for the owner (the
`control_computer` tool, jarvis_ui_control.run), the owner can take the PC back
at once:

  * TOUCH THE MOUSE OR A KEY and Atlas stops before its next step. Then either
    it asks first ("Paused: you took over. Say continue to carry on.") - the
    default - or, if the owner chose it, it carries on by itself once the mouse
    and keyboard have been still for a few seconds.
  * PRESS ESC TWICE QUICKLY and the job ends completely. Saying "stop" (Stop
    everything) already ends it the same way, through the job's own checkpoint.

The owner's pick of 2026-12-19, from OpenAI's Skydive for the ChatGPT Mac app:
"any mouse move or keypress by Mario pauses it at once; double Esc or saying
stop ends it entirely." Off by default, like every option of that batch: the
owner switches it on in Settings, or by chat ("turn on hands off").

NEW MODULE, shipped whole. Stdlib only; ASCII only.

HOW IT TELLS THE OWNER'S HAND FROM ATLAS'S OWN CLICKS
Windows marks every click and key that a program sends (as Atlas's clicks are)
as "injected". This module listens to the mouse and keyboard ONLY while an
approved job is running - two low-level hooks, put in when the job starts and
taken out when it ends - and ignores every injected event. What is left is a
real hand on a real mouse or keyboard. Two more guards:
  * a mouse that drifts fewer than MOVE_PX pixels (a bumped desk) is not a
    takeover;
  * while Atlas's own step is running, a plain mouse MOVE is not counted
    (Windows moves the pointer for a click and may not mark that move), but a
    real click or key press still is.

WHAT IS KEPT: nothing. The hooks see each key only to ask two questions - "was
it a person?" and "was it Esc?" - and keep the time of the last one. No key, no
text and no position is stored, logged, sent or put in an event. The hooks do
not exist outside a running job, so nothing is listened to the rest of the time.

WHAT IT DOES NOT DO
  * It does not stop a single step half way: a step (one click, or typing one
    box's text) is short, and the check is before each step. A step already
    running finishes.
  * It does not swallow the owner's keys: an Esc also reaches the program in
    front, as it always would.
  * Carrying on after a takeover re-reads the program's window before the next
    step, as every step does (jarvis_ui_control.run): if the owner changed
    what was on screen, the job stops rather than guess.

The switch and the after-takeover choice are stored in hands_off.json in the
settings folder.
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Callable, Optional

try:
    import jarvis_framework as fw
except Exception:  # pragma: no cover - shipped beside it on the PC
    fw = None  # type: ignore

PATH = "/api/hands-off"
FILE_NAME = "hands_off.json"

#: What happens after the owner takes over: ask first (the default, nothing
#: carries on by itself), or carry on once the mouse and keys are still.
AFTER_ASK = "ask"
AFTER_RESUME = "resume"
AFTER_CHOICES = (AFTER_ASK, AFTER_RESUME)

#: Seconds of stillness before "carry on by itself" carries on.
RESUME_AFTER_S = 3.0
#: The longest Atlas waits for stillness before it gives up and asks instead.
MAX_WAIT_S = 120.0
#: Two Esc presses this close together end the job.
DOUBLE_ESC_S = 0.8
#: A mouse that moves less than this many pixels in all is not a takeover.
MOVE_PX = 6
#: How often the waiting loop looks again.
POLL_S = 0.1

VK_ESCAPE = 0x1B

_LOCK = threading.Lock()

TOOK_OVER_ASK_WORDS = ("Paused: you used the mouse or keyboard, so I stopped before the "
                       "next step. Say \"continue\" when you want me to carry on.")
TOOK_OVER_WAITED_WORDS = ("Paused: you used the mouse or keyboard and didn't stop for "
                          "two minutes, so I stopped. Say \"continue\" when you want me "
                          "to carry on.")
HARD_STOP_WORDS = "Stopped: you pressed Esc twice, so I ended the job."
WAITING_WORDS = "Paused while you use the PC - I'll carry on when you stop"
NO_HOOKS_WORDS = ("Hands off could not listen to the mouse and keyboard on this PC, so "
                  "this job ran without it. Stop everything still works.")


class Refused(Exception):
    """A change that was not made, in words."""


# --------------------------------------------------------------------------
#   The switch and the choice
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


def _read() -> dict:
    try:
        doc = json.loads(file_path().read_text(encoding="utf-8"))
    except Exception:
        return {}
    return doc if isinstance(doc, dict) else {}


def enabled() -> bool:
    """OFF unless the file says true. A missing or damaged file reads as OFF:
    the owner switches this on himself (the batch's rule, 2026-12-19)."""
    return _read().get("enabled") is True


def after() -> str:
    """What happens after a takeover: "ask" unless the file says "resume"."""
    val = str(_read().get("after") or "")
    return val if val in AFTER_CHOICES else AFTER_ASK


def _write(doc: dict) -> None:
    p = file_path()
    with _LOCK:
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_name(p.name + ".tmp")
            tmp.write_text(json.dumps(doc), encoding="utf-8")
            os.replace(tmp, p)
        except OSError as exc:
            raise Refused("The Hands off setting could not be saved (%s)."
                          % type(exc).__name__)


def set_enabled(on: bool) -> dict:
    """At once both ways, no card: ON only adds a way for the owner to stop
    Atlas, and OFF puts the jobs back exactly as they were before this
    existed (Stop everything still works)."""
    doc = {"enabled": bool(on), "after": after()}
    _write(doc)
    return view(said=switch_words(bool(on)))


def set_after(choice: str) -> dict:
    choice = str(choice or "").strip().lower()
    if choice not in AFTER_CHOICES:
        raise Refused("Say \"ask me first\" or \"carry on by itself\".")
    _write({"enabled": enabled(), "after": choice})
    return view(said=after_words(choice))


def switch_words(on: bool) -> str:
    if on:
        return ("Hands off is on: while I'm clicking or typing in another program, touch "
                "the mouse or a key and I stop before my next step. Press Esc twice to "
                "end the job.")
    return ("Hands off is off: a job I'm doing in another program only stops when you "
            "say stop or press Stop everything.")


def after_words(choice: str) -> str:
    if choice == AFTER_RESUME:
        return (f"After you take over I'll carry on by myself once the mouse and keys "
                f"have been still for {int(RESUME_AFTER_S)} seconds.")
    return "After you take over I'll wait for you to say \"continue\"."


def view(said: str = "") -> dict:
    out = {"ok": True, "enabled": enabled(), "after": after(),
           "resume_after_s": RESUME_AFTER_S, "double_esc_s": DOUBLE_ESC_S}
    if said:
        out["said"] = said
    return out


# --------------------------------------------------------------------------
#   The watch: pure, fed events, tested with no desktop
# --------------------------------------------------------------------------

class Watch:
    """Keeps the times that matter and nothing else.

    `feed_mouse` / `feed_key` are called from the hook thread with each event;
    `checkpoint` is called by jarvis_ui_control.run before each step. Every
    clock and sleep is injectable, so every path is tested without Windows.
    """

    def __init__(self, *, mode: str = AFTER_ASK, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep,
                 resume_after_s: float = RESUME_AFTER_S, max_wait_s: float = MAX_WAIT_S,
                 double_esc_s: float = DOUBLE_ESC_S, move_px: int = MOVE_PX) -> None:
        self.mode = mode if mode in AFTER_CHOICES else AFTER_ASK
        self._clock = clock
        self._sleep = sleep
        self.resume_after_s = float(resume_after_s)
        self.max_wait_s = float(max_wait_s)
        self.double_esc_s = float(double_esc_s)
        self.move_px = int(move_px)
        self._lock = threading.Lock()
        self._acting = False
        self._last_input: Optional[float] = None
        self._touched = False          # a takeover not yet answered
        self._last_esc: Optional[float] = None
        self._hard_stop = False
        self._move_from: Optional[tuple] = None
        #: How the run ended, for the words the owner reads: "", "took_over",
        #: "waited_too_long" or "hard_stop".
        self.why = ""
        self.took_over_count = 0

    # -- what the hooks report -------------------------------------------
    def _owner(self) -> None:
        self._last_input = self._clock()
        if not self._touched:
            self._touched = True
            self.took_over_count += 1

    def feed_mouse(self, *, injected: bool, moved: bool, x: int = 0, y: int = 0) -> None:
        """One mouse event. `moved` is False for a button or wheel."""
        if injected:
            return
        with self._lock:
            if moved:
                if self._acting:
                    return
                if self._move_from is None:
                    self._move_from = (x, y)
                    return
                dx = abs(x - self._move_from[0])
                dy = abs(y - self._move_from[1])
                if max(dx, dy) < self.move_px:
                    return
                self._move_from = (x, y)
            self._owner()

    def feed_key(self, *, injected: bool, vk: int, down: bool = True) -> None:
        if injected or not down:
            return
        with self._lock:
            now = self._clock()
            if vk == VK_ESCAPE:
                if self._last_esc is not None and now - self._last_esc <= self.double_esc_s:
                    self._hard_stop = True
                self._last_esc = now
            self._owner()

    # -- Atlas's own step ------------------------------------------------
    def acting(self, on: bool) -> None:
        with self._lock:
            self._acting = bool(on)
            if not on:
                self._move_from = None

    @property
    def hard_stopped(self) -> bool:
        return self._hard_stop

    @property
    def touched(self) -> bool:
        return self._touched

    # -- the check before each step --------------------------------------
    def checkpoint(self, base: Optional[Callable[[], Optional[str]]] = None,
                   tell: Optional[Callable[[str], None]] = None) -> Optional[str]:
        """"stop", "pause" or None - the same three answers jarvis_ui_control.run
        already reads. The job's own signal (Stop everything) comes first."""
        base = base or (lambda: None)
        tell = tell or (lambda _t: None)
        signal = base()
        if signal in ("stop", "pause"):
            return signal
        if self._hard_stop:
            self.why = "hard_stop"
            return "stop"
        if not self._touched:
            return None
        if self.mode == AFTER_ASK:
            self.why = "took_over"
            return "pause"
        # Carry on by itself: wait for stillness, still listening for a stop.
        tell(WAITING_WORDS)
        start = self._clock()
        while True:
            signal = base()
            if signal in ("stop", "pause"):
                return signal
            if self._hard_stop:
                self.why = "hard_stop"
                return "stop"
            now = self._clock()
            last = self._last_input if self._last_input is not None else start
            if now - last >= self.resume_after_s:
                with self._lock:
                    self._touched = False
                    self._move_from = None
                return None
            if now - start >= self.max_wait_s:
                self.why = "waited_too_long"
                return "pause"
            self._sleep(POLL_S)


def explain(result: dict, watch: Optional[Watch]) -> dict:
    """The run's own result, with the owner's reason in place of the run's
    generic one when the takeover or the double Esc is what ended it."""
    if watch is None or not isinstance(result, dict) or result.get("ok"):
        return result
    words = {"hard_stop": HARD_STOP_WORDS, "took_over": TOOK_OVER_ASK_WORDS,
             "waited_too_long": TOOK_OVER_WAITED_WORDS}.get(watch.why)
    if words:
        result = dict(result)
        result["reason"] = words
        result["hands_off"] = watch.why
    return result


# --------------------------------------------------------------------------
#   The Windows hooks (only while a job runs)
# --------------------------------------------------------------------------

class _Hooks:  # pragma: no cover - needs a Windows desktop
    """Two low-level hooks on their own thread with its own message loop.

    Windows calls a low-level hook on the thread that put it in, and only
    while that thread is pumping messages - so the thread does nothing else.
    The callbacks do the least possible (two flag reads and a time) and always
    hand the event on with CallNextHookEx, so the owner's input is never held
    up or swallowed."""

    WH_KEYBOARD_LL = 13
    WH_MOUSE_LL = 14
    WM_QUIT = 0x0012
    WM_MOUSEMOVE = 0x0200
    WM_KEYDOWN = 0x0100
    WM_SYSKEYDOWN = 0x0104
    LLMHF_INJECTED = 0x01
    LLMHF_LOWER_IL_INJECTED = 0x02
    LLKHF_INJECTED = 0x10
    LLKHF_LOWER_IL_INJECTED = 0x02

    def __init__(self, watch: Watch) -> None:
        self.watch = watch
        self.ok = False
        self._tid = 0
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="atlas-hands-off",
                                        daemon=True)

    def start(self, timeout: float = 2.0) -> bool:
        self._thread.start()
        self._ready.wait(timeout)
        return self.ok

    def _loop(self) -> None:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        LRESULT = ctypes.c_ssize_t
        HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

        class MSLL(ctypes.Structure):
            _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG),
                        ("mouseData", wintypes.DWORD), ("flags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]

        class KBDLL(ctypes.Structure):
            _fields_ = [("vk", wintypes.DWORD), ("scan", wintypes.DWORD),
                        ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
                        ("extra", ctypes.c_size_t)]

        user32.SetWindowsHookExW.argtypes = (ctypes.c_int, HOOKPROC, wintypes.HINSTANCE,
                                             wintypes.DWORD)
        user32.SetWindowsHookExW.restype = wintypes.HHOOK
        user32.CallNextHookEx.argtypes = (wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM,
                                          wintypes.LPARAM)
        user32.CallNextHookEx.restype = LRESULT
        user32.UnhookWindowsHookEx.argtypes = (wintypes.HHOOK,)
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE
        watch = self.watch
        c = type(self)

        def on_mouse(code, wparam, lparam):
            if code >= 0:
                try:
                    ev = ctypes.cast(lparam, ctypes.POINTER(MSLL)).contents
                    inj = bool(ev.flags & (c.LLMHF_INJECTED | c.LLMHF_LOWER_IL_INJECTED))
                    watch.feed_mouse(injected=inj, moved=(wparam == c.WM_MOUSEMOVE),
                                     x=ev.x, y=ev.y)
                except Exception:
                    pass
            return user32.CallNextHookEx(None, code, wparam, lparam)

        def on_key(code, wparam, lparam):
            if code >= 0:
                try:
                    ev = ctypes.cast(lparam, ctypes.POINTER(KBDLL)).contents
                    inj = bool(ev.flags & (c.LLKHF_INJECTED | c.LLKHF_LOWER_IL_INJECTED))
                    watch.feed_key(injected=inj, vk=int(ev.vk),
                                   down=wparam in (c.WM_KEYDOWN, c.WM_SYSKEYDOWN))
                except Exception:
                    pass
            return user32.CallNextHookEx(None, code, wparam, lparam)

        # Kept on self so the callbacks are not freed while Windows holds them.
        self._procs = (HOOKPROC(on_mouse), HOOKPROC(on_key))
        mod = kernel32.GetModuleHandleW(None)
        hm = user32.SetWindowsHookExW(c.WH_MOUSE_LL, self._procs[0], mod, 0)
        hk = user32.SetWindowsHookExW(c.WH_KEYBOARD_LL, self._procs[1], mod, 0)
        self._tid = kernel32.GetCurrentThreadId()
        self.ok = bool(hm) and bool(hk)
        self._ready.set()
        if self.ok:
            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        for h in (hm, hk):
            if h:
                user32.UnhookWindowsHookEx(h)

    def stop(self) -> None:
        if self._tid:
            try:
                import ctypes
                ctypes.windll.user32.PostThreadMessageW(self._tid, self.WM_QUIT, 0, 0)
            except Exception:
                pass
        self._thread.join(2.0)


def _default_hooks(watch: Watch):  # pragma: no cover - needs a Windows desktop
    import sys
    if sys.platform != "win32":
        return None
    hooks = _Hooks(watch)
    return hooks if hooks.start() else None


# --------------------------------------------------------------------------
#   The one entry point jarvis_agent uses
# --------------------------------------------------------------------------

class Session:
    """One running job's watch: hooks in at start, out at close.

    `checkpoint` and `act` are what jarvis_ui_control.run takes; `close()` takes
    the hooks out (always - the caller uses try/finally); `explain(result)`
    puts the owner's reason into the run's result."""

    def __init__(self, base_checkpoint=None, *, announce=None, mode: Optional[str] = None,
                 hooks: Optional[Callable[[Watch], object]] = None,
                 clock=time.monotonic, sleep=time.sleep) -> None:
        self.watch = Watch(mode=mode or after(), clock=clock, sleep=sleep)
        self._base = base_checkpoint
        self._tell = announce
        factory = hooks or _default_hooks
        try:
            self._hooks = factory(self.watch)
        except Exception:
            self._hooks = None
        self.listening = self._hooks is not None

    def checkpoint(self) -> Optional[str]:
        return self.watch.checkpoint(self._base, self._tell)

    def act(self, actor: Callable):
        """Wrap jarvis_ui_control's step so a pointer move Windows makes for
        Atlas's own click is not read as the owner's."""
        def wrapped(step):
            self.watch.acting(True)
            try:
                return actor(step)
            finally:
                self.watch.acting(False)
        return wrapped

    def explain(self, result: dict) -> dict:
        out = explain(result, self.watch)
        if not self.listening and isinstance(out, dict):
            out = dict(out)
            out["hands_off_note"] = NO_HOOKS_WORDS
        return out

    def close(self) -> None:
        h, self._hooks = self._hooks, None
        if h is not None:
            try:
                h.stop()
            except Exception:
                pass


def session_for_run(base_checkpoint=None, *, announce=None, force: bool = False,
                    **kw) -> Optional[Session]:
    """A Session when the owner has switched Hands off on (or `force`, for a
    job run with Show targets before clicking), else None - and then the job
    runs exactly as it did before this module existed."""
    try:
        if not (force or enabled()):
            return None
    except Exception:
        return None
    return Session(base_checkpoint, announce=announce, **kw)


# --------------------------------------------------------------------------
#   The route: GET and POST /api/hands-off
# --------------------------------------------------------------------------

def handle(method: str, body: Optional[dict] = None) -> tuple:
    """(status, json) for the route. POST takes {"enabled": bool} and/or
    {"after": "ask"|"resume"}; both are at once, no card."""
    if method == "GET":
        return 200, view()
    if method != "POST":
        return 405, {"ok": False, "why": "GET or POST"}
    body = body if isinstance(body, dict) else {}
    try:
        out = view()
        if "after" in body:
            out = set_after(str(body.get("after") or ""))
        if "enabled" in body:
            if not isinstance(body.get("enabled"), bool):
                return 400, {"ok": False, "why": "enabled must be true or false"}
            out = set_enabled(body["enabled"])
        return 200, out
    except Refused as exc:
        return 400, {"ok": False, "why": str(exc)}


def install(handler_cls, *, origin_ok, token_ok, read_body=None) -> str:
    """Answer GET and POST /api/hands-off after the server's own origin and
    token checks; every other request goes to the original handler. The same
    shape as jarvis_show_where.install. Never raises."""
    if handler_cls.__dict__.get("_jarvis_hands_off_on"):
        return "  handsoff   Hands off (already on)"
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
        code, out = handle("GET")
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
        code, out = handle("POST", body)
        return self._send(code, out)

    handler_cls.do_GET = do_GET
    handler_cls.do_POST = do_POST
    handler_cls._jarvis_hands_off_on = True
    return "  handsoff   Hands off, you take over: on"
