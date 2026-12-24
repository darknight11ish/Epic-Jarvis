"""A browser tab stopped at a sign-in, code or captcha is offered to
"Solve it here" (2026-12-23). No real browser: fake pages."""
import os
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _where  # noqa: E402

_where.require_shipped("jarvis_browser_control.py", "jarvis_handoff.py")

import jarvis_browser_control as B  # noqa: E402
import jarvis_handoff as HO  # noqa: E402

FAILS = []
PASSES = []


def check(name, ok, detail=""):
    print(("  ok   " if ok else "  FAIL ") + name + ("" if ok else f"  {detail}"))
    (PASSES if ok else FAILS).append(name)


class Page:
    def __init__(self, url, text=""):
        self.url, self.text, self.closed, self.thread = url, text, False, ""

    def is_closed(self):
        return self.closed

    def title(self):
        return "Sign in"

    def evaluate(self, script):
        self.thread = threading.current_thread().name
        return self.text


def waiting():
    for row in B._WAITING.values():
        row["checked"] = 0.0
    return B.waiting_for_owner()


def main():
    page = Page("https://shop.example/login")
    B._sessions["t1"] = page
    B._mark_waiting("t1", "login", page.url)
    rows = [r for r in HO._targets() if r[0] == "browser"]
    check("a stopped tab is offered", len(rows) == 1 and rows[0][2] == "shop.example", rows)
    bid = rows[0][1]
    check("its id has the shape the apps accept",
          bid.startswith("br_") and len(bid) == 11, bid)
    check("the same stop keeps the same id",
          B._mark_waiting("t1", "login", page.url) is None and waiting()[0][0] == bid)
    page.url, page.text = "https://shop.example/two-step", "Enter your verification code"
    check("moving on to a code page keeps it waiting", [r[0] for r in waiting()] == [bid])
    check("the look ran on the browser's own thread", page.thread == "jarvis-browser",
          page.thread)
    page.url, page.text = "https://shop.example/account", "Your orders"
    check("past the sign-in it is no longer offered", waiting() == [])
    B._mark_waiting("t1", "captcha", page.url)
    page.closed = True
    B._sessions.pop("t1")
    check("a closed tab is never offered", waiting() == [])

    check("its stuck line does not mention a Resume button",
          "Resume" not in HO.stuck_line("shop.example", "login", "browser")["text"])

    def boom():
        raise KeyError("x")
    try:
        B._on_browser(boom)
        check("an error crosses back from the browser thread", False)
    except KeyError:
        check("an error crosses back from the browser thread", True)

    print(f"\n{len(PASSES)} passed, {len(FAILS)} failed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    os._exit(code)
