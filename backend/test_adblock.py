"""jarvis_adblock.py and how jarvis_browser_control.py uses it (2026-12-27):
ads and trackers blocked, one site switched off when blocking visibly breaks
it, and only then. No browser here - a fake page stands in; the real-browser
half is in test_browser_control_live.py."""
import os
import sys
import tempfile
from pathlib import Path

os.environ["OPENJARVIS_CONFIG_DIR"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent))

import jarvis_adblock as A
import jarvis_browser_control as B

_TMP = Path(tempfile.mkdtemp())
A._config_dir = lambda: _TMP
B._USE_THREAD = False

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def reset():
    (_TMP / A.STATE_FILE).unlink(missing_ok=True)
    B._ads.clear()
    B._events.clear()


class _CDP:
    def __init__(self):
        self.urls = []

    def send(self, method, params=None):
        if method == "Network.setBlockedURLs":
            self.urls = params["urls"]


class _Refused:
    failure = "net::ERR_BLOCKED_BY_CLIENT"


class Page:
    """Looks broken while anything is blocked, if `broken` says how."""

    def __init__(self, broken="", needs_no_blocking=False):
        self.cdp = _CDP()
        self.handlers = {}
        self.url = "about:blank"
        self.broken = broken
        self.loads = 0
        self.typed = False
        self.needs_no_blocking = needs_no_blocking
        self.main_frame = self
        self.frames = [self]
        self.watching = True
        self.touched = False
        self.init_scripts = []
        cdp = self.cdp
        self.context = type("C", (), {"new_cdp_session": lambda _s, p: cdp})()

    def add_init_script(self, js):
        self.init_scripts.append(js)

    def on(self, name, fn):
        self.handlers[name] = fn

    def goto(self, url, **_kw):
        self.url = url
        self.loads += 1
        self.handlers["framenavigated"](self)
        if self.cdp.urls:
            self.handlers["requestfailed"](_Refused())

    def evaluate(self, js, arg=None):
        blocked = bool(self.cdp.urls)
        if js == B._BROKEN_JS:
            if blocked and self.broken == "blank" or self.broken == "always_blank":
                return {"text": "", "controls": 0}
            if blocked and self.broken == "wall":
                return {"text": "Please turn off your ad blocker to continue.", "controls": 3}
            return {"text": "An ordinary page with plenty of words on it, really.",
                    "controls": 4}
        if js == B._TYPED_INTO_JS:
            return self.typed
        if js == B._WATCHED_JS:
            return [self.watching, self.touched]
        return True

    def get_by_role(self, role, name=None, exact=False):
        here = not (self.needs_no_blocking and self.cdp.urls)
        return type("L", (), {"count": lambda _s: 1 if here else 0})()

    def wait_for_timeout(self, _ms):
        pass

    def wait_for_load_state(self, *_a, **_k):
        pass


def open_(page, url="https://www.example.com/", session="s"):
    B._wire_page(session, page)
    B._open_address(session, page, url)
    return [e["message"] for e in B._drain(session) if e["kind"] == "adblock"]


def t_sites_and_patterns():
    reset()
    check("a site is its last two names", A.site_of("https://www.bbc.co.uk/a") == "bbc.co.uk"
          and A.site_of("news.example.com") == "example.com")
    check("junk is no site", A.site_of("hello") == "" and A.site_of("") == "")
    p = A.patterns_for("https://example.com/")
    check("ad servers are blocked by default", "*://*.doubleclick.net/*" in p)
    check("the page's own site is never blocked",
          not any("doubleclick.net" in x for x in A.patterns_for("https://doubleclick.net/")))
    check("robot checks and sign-ins are left alone",
          not any(w in x for x in p for w in ("recaptcha", "hcaptcha", "gstatic",
                                              "challenges.cloudflare", "accounts.google")))


def t_why_a_page_looks_broken():
    check("nothing blocked, nothing to blame", A.broken_reason(0, "", 0) is None)
    check("blank page", A.broken_reason(2, " ", 0) is not None)
    check("a wall asking to stop blocking",
          A.broken_reason(1, "We noticed you're using an ad blocker.", 9) is not None)
    check("an ordinary page", A.broken_reason(5, "Words " * 40, 0) is None)


def t_blank_page_turns_that_site_off():
    reset()
    page = Page("blank")
    said = open_(page)
    check("reloaded once", page.loads == 2, str(page.loads))
    check("the owner is told", len(said) == 1 and "example.com" in said[0], str(said))
    check("only that site is off", A.off_sites_among(["example.com"]) == ["example.com"]
          and A.blocking_for("https://other.org/"))
    check("and nothing is blocked there now", page.cdp.urls == [])
    check("Atlas is marked as who did it", A.view()["sites"][0]["by"] == "atlas")


def t_wall_turns_that_site_off():
    reset()
    check("an ad blocker wall", len(open_(Page("wall"))) == 1)


def t_a_reload_that_does_not_help_changes_nothing():
    reset()
    page = Page("always_blank")
    said = open_(page)
    check("tried once without blocking", page.loads == 2)
    check("kept blocking, said nothing", said == [] and A.view()["sites"] == [])
    check("and blocking is back on", page.cdp.urls != [])


def t_a_good_page_is_left_alone():
    reset()
    page = Page("")
    check("one load", open_(page) == [] and page.loads == 1)


def t_the_owners_choice_wins():
    reset()
    A.set_site("example.com", True)
    page = Page("blank")
    said = open_(page)
    check("not reloaded", page.loads == 1)
    check("he is told why it may look broken", said and "you set it that way" in said[0])
    check("still on", A.blocking_for("https://example.com/"))


def t_switched_off_everywhere():
    reset()
    A.set_on(False)
    page = Page("blank")
    check("nothing blocked, nothing reloaded",
          open_(page) == [] and page.loads == 1 and page.cdp.urls == [])


def t_a_missing_button():
    reset()
    page = Page(needs_no_blocking=True)
    B._sessions["m"] = page
    open_(page, session="m")
    check("reloaded to look for it", B._unblock_for_missing("m", [("button", "Book")]))
    check("kept off because it helped", A.off_sites_among(["example.com"]) == ["example.com"])
    reset()
    page = Page()
    B._sessions["m"] = page
    open_(page, session="m")
    page.typed = True
    check("never reloads a page with typing on it",
          not B._unblock_for_missing("m", [("button", "Book")]) and page.loads == 1)

    def refused(name, change):
        reset()
        page = Page(needs_no_blocking=True)
        B._sessions["m"] = page
        open_(page, session="m")
        change(page)
        check(name, not B._unblock_for_missing("m", [("button", "Book")]) and page.loads == 1)

    class Frame:                      # a chat widget with words typed in it
        def evaluate(self, js):
            return [True, True]
    refused("a rich-text box or React field that was typed into", lambda p: setattr(p, "touched", True))
    refused("words typed in a frame", lambda p: p.frames.append(Frame()))
    refused("after Atlas clicked on it", lambda p: B._ads["m"].__setitem__("acted", True))
    refused("after the page moved on", lambda p: setattr(p, "url", "https://www.example.com/step2"))
    refused("when it cannot be checked", lambda p: setattr(p, "watching", False))
    B._sessions.pop("m", None)


class Redirecting(Page):
    """short.link/x lands on example.com, which is blank while blocked."""

    def goto(self, url, **kw):
        super().goto("https://www.example.com/landed", **kw)


def t_a_redirect_switches_off_the_site_it_lands_on():
    reset()
    said = open_(Redirecting("blank"), url="https://short.link/x", session="r")
    check("the landed site is off, not the link's",
          A.off_sites_among(["example.com", "short.link"]) == ["example.com"], str(said))
    page = Redirecting("blank")
    said = open_(page, url="https://short.link/x", session="r2")
    check("next time nothing is said and nothing is blocked there", said == [] and page.cdp.urls == [],
          str(said) + str(page.loads))


def t_the_window_the_owner_uses_blocks_nothing():
    reset()
    page = Page("blank")
    B._wire_page("o", page)
    B._apply_blocking("o", page, "https://example.com/", off=True, manual=True)
    page.goto("https://example.com/")
    check("a navigation does not switch it back on", page.cdp.urls == [])


def t_the_apps_route():
    reset()
    code, out = A.handle_change({"site": "https://shop.example.org/x", "block": False})
    check("one site off", code == 200 and out["adblock"]["sites"][0]["site"] == "example.org")
    code, out = A.handle_change({"site": "example.org", "block": None})
    check("forgotten", code == 200 and out["adblock"]["sites"] == [])
    code, out = A.handle_change({"on": False})
    check("all off", code == 200 and out["adblock"]["on"] is False)
    for bad in ({}, {"on": "yes"}, {"site": "nonsense", "block": False},
                {"site": "a.com", "block": "no"}, []):
        check(f"refused {bad}", A.handle_change(bad)[0] == 400)


def t_chat():
    reset()
    for words, what, site in (
            ("Block ads on example.com.", "site_on", "example.com"),
            ("turn off ad blocking for bbc.co.uk", "site_off", "bbc.co.uk"),
            ("please stop blocking ads on news.org", "site_off", "news.org"),
            ("turn off ad blocking", "off", ""),
            ("turn ad blocking back on", "on", ""),
            ("which sites have ad blocking off?", "list", "")):
        check(f"heard: {words}", A.parse_words(words) == (what, site), str(A.parse_words(words)))
    for words in ("what is an ad blocker", "block the sun", "the page says turn off your "
                  "ad blocker", "write an ad for my shop"):
        check(f"not ours: {words}", A.parse_words(words) is None)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            fn()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    sys.exit(1 if FAILED else 0)
