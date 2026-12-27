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


class Frame:
    """A frame on a page: its address and how big it is drawn."""

    def __init__(self, url, width=300, height=80, visible=True, y=100):
        self.url = url
        self.box = {"width": width, "height": height, "x": 0, "y": y}
        self.visible = visible

    def frame_element(self):
        return self

    def is_visible(self):
        return self.visible

    def bounding_box(self):
        return self.box


class WidgetPage:
    def __init__(self, frames, answered=False):
        self.frames, self.answered = frames, answered

    def query_selector(self, selector):
        return None

    def evaluate(self, script):
        return self.answered


def kind(url="https://a.test/", title="", text="", elements=None, widgets=()):
    return B._owner_challenge({"url": url, "title": title, "challenge_text": text,
                               "elements": elements or [], "widgets": list(widgets)})


def human_checks():
    for title, text in (("Just a moment...", "Verifying you are human."),
                        ("Access", "Please verify you're a human to continue"),
                        ("x", "Press & Hold to confirm you are a human"),
                        ("x", "Slide to verify"),
                        ("x", "Select all images with traffic lights"),
                        ("x", "Let's confirm you are human"),
                        ("Robot Check", "Enter the characters you see below")):
        check(f"a short page saying {text!r} is a check",
              kind(title=title, text=text) == "captcha")
    long = "An article about the web. " * 100
    check("an article that mentions captchas is not a check",
          kind("https://a.test/blog/captcha", "What is a CAPTCHA? - Wiki",
               long + " captcha verify you are human") == "")
    check("a link named after a check is not one",
          kind(text=long, elements=[{"role": "link", "name": "Verify you are human"}]) == "")
    check("but a tick box of that name is",
          kind(text=long, elements=[{"role": "checkbox",
                                     "name": "I'm not a robot"}]) == "captcha")
    check("the legal line under a form is not a check",
          kind(text="Contact us. This site is protected by reCAPTCHA and the Google "
                    "Privacy Policy and Terms of Service apply.") == "")
    check("a coding site's challenges are not checks",
          kind("https://code.test/challenges/1", "Puzzles", "Solve me first") == "")
    check("Google's /sorry page is a check",
          kind("https://www.google.com/sorry/index", "x", long) == "captcha")
    check("a short page asking for a code is a second step",
          kind(text="Enter the verification code we sent you") == "unusual")
    check("an article about two-factor sign-in is not",
          kind(text=long + " two-factor, enter the verification code") == "")
    check("a puzzle that opened is a check, however long the page",
          kind(text=long, widgets=["popup"]) == "captcha")
    check("a tick box on a long page with a form does not stop reading",
          kind(text=long, widgets=["box"]) == "")
    check("a page that is only a tick box is a check",
          kind(text="One moment", widgets=["box"]) == "captcha")

    for role, name in (("button", "Select all images"), ("button", "Press and hold to record"),
                       ("checkbox", "Enable captcha"), ("button", "Slide to complete order"),
                       ("textbox", "Captcha site key")):
        look = [{"role": role, "name": name}]
        check(f"an ordinary {role} called {name!r} is not a check",
              kind(text=long, elements=look) == "" and kind(text=name, elements=look) == "",
              (kind(text=long, elements=look), kind(text=name, elements=look)))
    check("a box to type a captcha into is",
          kind(text=long, elements=[{"role": "textbox", "name": "Enter captcha"}]) == "captcha")
    check("a press-and-hold that says why is",
          kind(text="Press and hold to confirm you are a human") == "captcha")

    anchor = "https://www.google.com/recaptcha/api2/anchor?k=1&size=normal"
    popup = "https://www.google.com/recaptcha/api2/bframe?k=1"
    seen = B._challenge_widgets
    check("a visible reCAPTCHA tick box is seen",
          seen(WidgetPage([Frame(anchor, 304, 78)])) == ["box"])
    check("the invisible reCAPTCHA badge is not",
          seen(WidgetPage([Frame(anchor.replace("normal", "invisible"), 256, 60)])) == [])
    check("an answered tick box is left out",
          seen(WidgetPage([Frame(anchor, 304, 78)], answered=True)) == [])
    check("an unopened puzzle, hidden or far off the page, is not seen",
          seen(WidgetPage([Frame(popup, 400, 580, visible=False),
                           Frame(popup, 400, 580, y=-10000)])) == [])
    check("an open puzzle is seen", seen(WidgetPage([Frame(popup, 400, 580)])) == ["popup"])
    check("Cloudflare's box and a whole-page block are seen",
          seen(WidgetPage([Frame("https://challenges.cloudflare.com/x"),
                           Frame("https://geo.captcha-delivery.com/c", 800, 600)]))
          == ["block", "box"])


class Checked(Page):
    """A tab whose check is solved without the address changing."""

    def title(self):
        return "Shop"


def solved_in_place():
    page = Checked("https://shop.example/cart", "Verify you are human")
    B._sessions["t2"] = page
    B._mark_waiting("t2", "captcha", page.url,
                    {"url": page.url, "title": "Shop", "challenge_text": page.text})
    check("a check on the page keeps the tab waiting", len(waiting()) == 1)
    page.text = "Your cart has two things in it."
    check("solved at the same address, it stops waiting", waiting() == [])
    B._mark_waiting("t2", "captcha", page.url,
                    {"url": page.url, "elements": [{"role": "checkbox",
                                                    "name": "I'm not a robot"}]})
    check("a check only the element list saw still waits at the same address",
          len(waiting()) == 1)
    B._clear_waiting("t2")
    page.frames = [Frame("https://www.google.com/recaptcha/api2/anchor?size=normal", 304, 78)]
    page.query_selector = lambda selector: None
    page.answered = False
    page.evaluate = lambda script: page.answered if "response" in script else page.text
    B._mark_waiting("t2", "captcha", page.url,
                    {"url": page.url, "challenge_text": page.text, "widgets": ["box"]})
    check("an unanswered tick box keeps the tab waiting", len(waiting()) == 1)
    page.answered = True
    check("ticked, it stops waiting", waiting() == [])
    B._sessions.pop("t2")


def alert_picture():
    """The one picture for the phone's alert: captcha only, not too often."""
    class Shot(Checked):
        private = False

        @property
        def frames(self):
            return [self]

        def evaluate(self, script):
            return self.private if "password" in script else self.text

        def screenshot(self, **how):
            return b"\xff\xd8\xff\xd9"

    now = [100.0]
    HO._reset_for_tests(lambda: now[0])
    page = Shot("https://shop.example/x", "Verify you are human")
    B._sessions["t3"] = page
    B._mark_waiting("t3", "captcha", page.url)
    bid = waiting()[0][0]
    code, out = HO.preview("browser", bid)
    check("a waiting captcha gives one picture", code == 200 and out["jpeg"], (code, out))
    check("and starts no hand-off", HO.offer()["active"] == "")
    check("asked again at once, it says too soon", HO.preview("browser", bid)[0] == 429)
    now[0] += HO.PREVIEW_EVERY_S + 1
    page.private = True
    check("a page with a password box or typed details gives nothing",
          HO.preview("browser", bid)[0] == 409)
    page.private = False
    now[0] += HO.PREVIEW_EVERY_S + 1
    page.url = "https://shop.example/signin"
    check("a captcha on a sign-in address gives nothing", HO.preview("browser", bid)[0] == 409)
    page.url = "https://shop.example/x"
    now[0] += HO.PREVIEW_EVERY_S + 1
    check("a window that is not waiting gives nothing",
          HO.preview("browser", "br_00000000")[0] == 409)
    B._clear_waiting("t3")
    B._mark_waiting("t3", "login", page.url)
    check("a sign-in page gives nothing", HO.preview("browser", waiting()[0][0])[0] == 409)
    B._clear_waiting("t3")
    B._sessions.pop("t3")
    HO._reset_for_tests()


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

    human_checks()
    solved_in_place()
    alert_picture()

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
