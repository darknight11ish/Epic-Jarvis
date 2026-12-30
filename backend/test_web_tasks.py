"""test_web_tasks.py - jobs on a website, start to finish (jarvis_web_tasks.py,
2026-12-20). Part 1: "search, then book" in one request.

    python3 backend/test_web_tasks.py

Runs anywhere: no model, no browser, no network. What it proves:

1. The rules: only public web reads count as "public", a private read never
   does, and a site is vouched for only by the owner's own words or this
   turn's web search results (a subdomain of a named site counts; a look-alike
   does not).
2. The agent: with the switch OFF a form after a web search is refused and the
   refusal names the switch; ON, a form after a web search passes the first
   check, but a mail or file read, a pasted message, an app-added message or an
   earlier turn's outside read still refuses exactly as before.
3. The run: a site the owner and the search did not name is refused before
   anything runs; a named one runs, and the Submit card says that a search came
   first and how the site was found. The card stays "ask"-only.
4. The switch is a Limits row on both apps (default off, ON is a loosening, so
   it asks), the shipped settings files carry it, chat and Atlas Live can turn
   it on and off, and "is it on?" reads the same line back.
"""
import copy
import os
import shutil
import sys
import tempfile
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
os.environ.setdefault("JARVIS_TEST_UNSEALED_FIXTURES", "1")
require_shipped("jarvis_web_tasks.py", "jarvis_agent.py", "jarvis_form_review.py",
                "jarvis_browser_control.py", "jarvis_limits.py",
                "jarvis_settings_registry.py", "jarvis_quick.py",
                "jarvis_feature_guide.py")
sys.path.append(str(HERE / "rebuilt"))

TMP = Path(tempfile.mkdtemp(prefix="jarvis-web-tasks-"))
os.environ["JARVIS_FRAMEWORK_TOML"] = str(TMP / "jarvis-framework.toml")
os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP)
os.environ["JARVIS_CONFIG_DIR"] = str(TMP)
SHIPPED = REPO / "backend" / "rebuilt" / "jarvis-framework.toml"
shutil.copyfile(SHIPPED, TMP / "jarvis-framework.toml")

import jarvis_web_tasks as WT  # noqa: E402
import jarvis_agent as AG  # noqa: E402
import jarvis_form_review as FR  # noqa: E402
import jarvis_browser_control as B  # noqa: E402
import jarvis_limits as L  # noqa: E402
import jarvis_settings_registry as R  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_feature_guide as G  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}"
          + (f"\n        {detail}" if detail and not cond else ""))


def toml_value():
    data = tomllib.loads((TMP / "jarvis-framework.toml").read_text(encoding="utf-8"))
    return (data.get("web_tasks") or {}).get("book_after_search", "<missing>")


def switch(on: bool):
    L.set_limit("web_book_after_search", on)


LOCAL = {"url": "http://127.0.0.1:11434", "model": "qwen3:8b"}
SITE = "https://evergreenbeauty.example/book"
REQS = [
    {"role": "textbox", "name": "Name", "action": "type", "value": "Boss", "why": "name"},
    {"role": "button", "name": "Book", "action": "click", "why": "book it",
     "leaves_machine": True, "final": True},
]
ARGS = {"goal": "book", "session": "s", "requests": [dict(r) for r in REQS]}


def watch(words="book a haircut at the evergreen beauty school for next wednesday",
          *, provenance="typed", tainted=False):
    msgs = [{"role": "user", "content": words}]
    w = AG._TurnWatch(msgs, {"messages": [dict(msgs[0], provenance=provenance)]},
                      tainted=tainted)
    w.lane = LOCAL
    return w


class Form:
    def __init__(self, url=SITE):
        self.url = url
        self.sent = []

    def read(self, session):
        return {"url": self.url, "title": "Book", "events": [], "elements": [
            {"role": "textbox", "name": "Name", "text": "Name", "enabled": True},
            {"role": "button", "name": "Book", "text": "Book", "enabled": True}]}


def plan_for(url=SITE):
    return B.plan("book a visit", "s", [dict(r) for r in REQS], read=Form(url).read)


class Yes:
    allowed = True
    outcome = "approved"
    tier = "ask"


# -- 1. the rules -------------------------------------------------------------

check("a web search alone is a public read", WT.public_reads_only({"web_search": 1}))
check("a search and a web page are public reads",
      WT.public_reads_only({"web_search": 1, "read_web_page": 1, "browser_control": 2}))
check("no other read at all is not 'public reads only'",
      not WT.public_reads_only({"browser_control": 1}))
for private in ("read_email", "my_files", "notes_search", "memory_search", "calendar_read"):
    check(f"a {private} read is never public",
          not WT.public_reads_only({"web_search": 1, private: 1}))
check("the same site, with or without www", WT.same_site("www.school.example", "school.example"))
check("a part of the named site", WT.same_site("book.school.example", "school.example"))
check("the named site is not vouched for by its own subdomain",
      not WT.same_site("school.example", "book.school.example"))
check("a look-alike is not the same site",
      not WT.same_site("school.example.evil.test", "school.example"))
check("a look-alike ending is not the same site",
      not WT.same_site("notschool.example", "school.example"))
ok, line = WT.site_origin(["evergreenbeauty.example"],
                          owner_words="book me at evergreenbeauty.example please")
check("a site the owner typed is vouched for", ok and line == WT.FOUND_TYPED, repr((ok, line)))
src = [{"kind": "web", "url": "https://www.evergreenbeauty.example/salon",
        "title": "Evergreen Beauty School - Salon"}]
ok, line = WT.site_origin(["evergreenbeauty.example"], owner_words="book a haircut",
                          sources=src)
check("a site a web search found is vouched for, and the card names the result",
      ok and "web search" in line and "Evergreen Beauty School" in line, repr((ok, line)))
ok, host = WT.site_origin(["booking.elsewhere.test"], owner_words="book a haircut",
                          sources=src)
check("a site nobody named is refused, and its host is returned for the words",
      not ok and host == "booking.elsewhere.test", repr((ok, host)))
check("the refusal names the site and says nothing was sent",
      "booking.elsewhere.test" in WT.refused_site_unknown(host)
      and "Nothing was sent" in WT.refused_site_unknown(host))
check("a note row is never a web source",
      not WT.site_origin(["evergreenbeauty.example"], owner_words="",
                         sources=[{"kind": "note", "url": SITE}])[0])
check("no hosts at all is refused", not WT.site_origin([], owner_words=SITE)[0])
check("the card's line is the same words in both modules",
      FR.AFTER_SEARCH_LINE == WT.CARD_AFTER_SEARCH)

# -- 2. the agent's first check -----------------------------------------------

switch(False)
w = watch()
w.read["web_search"] = 1
check("switch off: a form after a web search is refused, naming the switch",
      AG._form_review_refusal(ARGS, w) == WT.REFUSED_SWITCH_OFF
      and "Settings, Limits" in WT.REFUSED_SWITCH_OFF)
switch(True)
check("switch on: the settings file says so", toml_value() is True)
w = watch()
w.read["web_search"] = 1
check("switch on: a form after a web search passes the first check",
      AG._form_review_refusal(ARGS, w) == "" and w.form_after_search is True)
w = watch()
w.read["web_search"] = 1
w.read["read_email"] = 1
check("switch on, and a mail was read too: refused as before",
      AG._form_review_refusal(ARGS, w) == AG.FORM_REVIEW_OUTSIDE)
w = watch(provenance="pasted")
w.read["web_search"] = 1
check("switch on, a pasted message: refused as before",
      AG._form_review_refusal(ARGS, w) == AG.FORM_REVIEW_OUTSIDE)
w = watch()
w.app_context = True
w.read["web_search"] = 1
check("switch on, text the app added: refused as before",
      AG._form_review_refusal(ARGS, w) == AG.FORM_REVIEW_OUTSIDE)
w = watch(tainted=True)
w.read["web_search"] = 1
check("switch on, an earlier turn read outside text: refused as before",
      AG._form_review_refusal(ARGS, w) == AG.FORM_REVIEW_OUTSIDE)
w = watch()
w.read["web_search"] = 1
w.lane = {"url": "https://api.example.com", "model": "x"}
check("switch on, a model not on this PC: refused as before",
      AG._form_review_refusal(ARGS, w) == AG.FORM_REVIEW_NOT_LOCAL)
w = watch()
check("no read at all: unchanged (allowed, and not marked as after a search)",
      AG._form_review_refusal(ARGS, w) == "" and w.form_after_search is False)

# -- 3. the run ---------------------------------------------------------------

FR._reset_for_tests()
seen = {}
real_run = B.run
B.run = lambda plan, **kw: seen.update(kw) or {"ok": True}
try:
    w = watch()
    w.read["web_search"] = 1
    AG._form_review_refusal(ARGS, w)
    out = AG._run_browser_control({}, plan_for(), checker=lambda *a: Yes(), watch=w, out=None)
    check("a site nobody named is refused before anything runs",
          out.get("ok") is False and out.get("submitted") is False
          and "evergreenbeauty.example" in out.get("error", "") and not seen, repr(out))

    w = watch()
    w.read["web_search"] = 1
    w.sources = list(src)
    AG._form_review_refusal(ARGS, w)
    details = []
    out = AG._run_browser_control({}, plan_for(),
                                  checker=lambda a, d, p: details.append((a, d)) or Yes(),
                                  watch=w, out=None)
    check("a site the search found runs", out == {"ok": True} and "review" in seen, repr(out))
    verdict = seen["review"]({"site": "evergreenbeauty.example", "steps": [],
                              "final": {"role": "button", "name": "Book"}})
    check("the Submit card is still asked, and a yes is a yes",
          verdict.get("approved") is True and details and details[0][0] == FR.ACTION,
          repr(verdict))
    text = details[0][1]["text"] if details else ""
    check("the card says a web search came first", WT.CARD_AFTER_SEARCH in text, text[:300])
    check("the card says how the site was found",
          "a web search result" in text and "Evergreen Beauty School" in text, text[:400])
    check("the card still says the click cannot be undone", "cannot be undone" in text)

    seen.clear()
    details.clear()
    w = watch()
    out = AG._run_browser_control({}, plan_for(),
                                  checker=lambda a, d, p: details.append((a, d)) or Yes(),
                                  watch=w, out=None)
    seen["review"]({"site": "evergreenbeauty.example", "steps": [],
                    "final": {"role": "button", "name": "Book"}})
    text = details[0][1]["text"] if details else ""
    check("with no search first the card is exactly as it was",
          WT.CARD_AFTER_SEARCH not in text and "How Atlas found" not in text, text[:300])
finally:
    B.run = real_run

tiers = tomllib.loads(SHIPPED.read_text(encoding="utf-8"))
tier_table = ((tiers.get("autonomy") or {}).get("tiers") or {})
check("the Submit card stays 'ask' in the shipped file",
      tier_table.get("browser_form_submit") == "ask", repr(tier_table.get("browser_form_submit")))

# -- 4. the switch everywhere -----------------------------------------------------

row = L.find(WT.BOOK_AFTER_SEARCH_LIMIT)
check("the Limits table has the row", row is not None)
if row is not None:
    check("the row writes [web_tasks] book_after_search",
          (row.section, row.name) == (WT.SECTION, WT.BOOK_AFTER_SEARCH_KEY))
    check("an on/off, off by default, on both apps",
          row.kind == "bool" and row.default is False and row.app == "both")
    check("turning it on is a loosening, so it asks", row.loosening == "up")
shipped = tomllib.loads(SHIPPED.read_text(encoding="utf-8"))
check("the shipped toml sets book_after_search = false",
      (shipped.get("web_tasks") or {}).get("book_after_search") is False)
twin = REPO / "jarvis-backend" / "jarvis-framework.toml"
check("the jarvis-backend toml is the same file", twin.read_bytes() == SHIPPED.read_bytes())

setting = next((b for b in R.BOOL_SETTINGS if b.key == "forms_after_search"), None)
check("the chat switch exists", setting is not None)
for words, want in (("turn on forms after a web search", True),
                    ("turn off forms after a web search", False),
                    ("turn on search then book", True)):
    it = Q.match(words)
    got = (getattr(it, "name", None), (getattr(it, "f", None) or {}).get("key"),
           (getattr(it, "f", None) or {}).get("on"))
    check(f"'{words}' is the switch",
          got == ("settings_bool", "forms_after_search", want), repr(got))
if setting is not None:
    switch(True)
    setting.set(False)
    check("the chat switch turns it off at once", toml_value() is False)
    asked = []
    L.configure(gate=lambda action, detail, prompt: asked.append(action) or type(
        "V", (), {"allowed": False, "outcome": "denied", "reason": "you said no"})(),
        tier_of=lambda action: "ask")
    out = setting.set(True)
    check("turning it on by asking raises its card, and a no changes nothing",
          asked == [L.RAISE_ACTION] and toml_value() is False,
          f"{asked!r} {out!r} -> {toml_value()!r}")
    asked.clear()
    L.configure(gate=lambda action, detail, prompt: asked.append(action) or Yes(),
                tier_of=lambda action: "ask")
    out = setting.set(True)
    check("...and a yes on that card turns it on",
          asked == [L.RAISE_ACTION] and toml_value() is True,
          f"{asked!r} {out!r} -> {toml_value()!r}")
it = Q.match("is search then book on?")
check("'is search then book on?' asks its state",
      getattr(it, "name", None) == "feature_state_setting"
      and (getattr(it, "f", None) or {}).get("key") == "forms_after_search", repr(it))
reader = G.STATE_READERS.get("forms_after_search")
check("the state reader exists", reader is not None)
if reader is not None:
    switch(True)
    a = reader()
    switch(False)
    b = reader()
    check("the state reader follows the file", a is True and b is False, f"{a!r} / {b!r}")
check("a missing section reads as off", WT.book_after_search_on({}) is False)
check("a word in the file reads as off unless it means yes",
      WT.book_after_search_on({"web_tasks": {"book_after_search": "maybe"}}) is False)

# == Part 2: logins for named websites =========================================

import json  # noqa: E402
import jarvis_token_store as TS  # noqa: E402
import jarvis_connect_account as CA  # noqa: E402


class FakeStore:
    """A stand-in for one Credential Manager entry."""
    VAULT: dict = {}

    def __init__(self, target):
        self.target = target

    def read(self):
        return FakeStore.VAULT.get(self.target)

    def write(self, value):
        FakeStore.VAULT[self.target] = value

    def delete(self):
        return FakeStore.VAULT.pop(self.target, None) is not None


TS._STORE_FACTORY = FakeStore
USER, PW = "boss@example.com", "hunter2-Correct-Horse"


def logins(on: bool):
    L.set_limit(WT.SITE_LOGINS_LIMIT, on)


check("a site's name: lower case, without www.",
      WT.normal_domain("https://WWW.EvergreenBeauty.example/book?x=1") == "evergreenbeauty.example")
for bad in ("localhost", "user:pw@shop.example", "https://user:pw@shop.example/", "127.0.0.1",
            "", "not a site", "-bad-.example"):
    check(f"{bad!r} is not a site Atlas keeps a login for", WT.normal_domain(bad) == "")

logins(False)
try:
    CA.raise_site_login_card("evergreenbeauty.example")
    raised = True
except CA.ConnectAccountError as exc:
    raised = "switched off" in str(exc)
    raised = not raised
check("switch off: no login card can be raised", raised is False)

logins(True)
view = CA.raise_site_login_card("https://www.evergreenbeauty.example/book", "the page asked")
check("switch on: the card is a connect card the PC draws with two boxes",
      view["kind"] == "connect_account" and [f["name"] for f in view["fields"]]
      == ["username", "password"] and view["fields"][1]["secret"] is True
      and view["from_this_pc_only"] is False, repr(view)[:300])
check("the card names the exact site and where the login goes",
      "evergreenbeauty.example" in view["service_label"]
      and view["store_entries"] == [WT.target("evergreenbeauty.example", "username"),
                                    WT.target("evergreenbeauty.example", "password")])
check("the model's note is shown as unverified", view["agent_note_is_untrusted"] is True)
check("the card is waiting", CA.card_waiting(view["card_id"]))
try:
    CA.save_card(view["card_id"], {"username": USER, "password": PW, "extra": "x"})
    extra_ok = False
except CA.ConnectAccountError:
    extra_ok = True
check("an extra box is refused and nothing is saved",
      extra_ok and not WT.has_login("evergreenbeauty.example"))
receipt = CA.save_card(view["card_id"], {"username": USER, "password": PW})
check("saving puts both halves in the keyring, under the site's own names",
      FakeStore.VAULT.get(WT.target("evergreenbeauty.example", "username")) == USER
      and FakeStore.VAULT.get(WT.target("evergreenbeauty.example", "password")) == PW)
check("the receipt never holds a value",
      USER not in json.dumps(receipt) and PW not in json.dumps(receipt), repr(receipt))
check("the card is spent", not CA.card_waiting(view["card_id"]))
index_text = (TMP / WT.INDEX_NAME).read_text(encoding="utf-8")
check("the index file names the site and holds no username or password",
      "evergreenbeauty.example" in index_text and USER not in index_text
      and PW not in index_text, index_text)
check("the list says the site, and nothing secret",
      "evergreenbeauty.example" in WT.list_words() and PW not in WT.list_words())
check("the exact site has the login", WT.login_for_host("evergreenbeauty.example")
      == "evergreenbeauty.example" and WT.login_for_host("www.evergreenbeauty.example")
      == "evergreenbeauty.example")
for other in ("book.evergreenbeauty.example", "evergreenbeauty.example.evil.test",
              "notevergreenbeauty.example"):
    check(f"{other} does not get it", WT.login_for_host(other) == "")

cards = []


def gate_says(yes):
    def checker(action, detail, prompt):
        cards.append((action, detail))
        return Yes() if yes else type("No", (), {"allowed": False, "outcome": "denied"})()
    return checker


notes = []
hook = WT.make_secrets(gate_says(False), notes=notes)
check("first use, and the owner says no: nothing is typed",
      hook(WT.LOGIN_PASS, "evergreenbeauty.example") is None
      and cards and cards[0][0] == WT.USE_ACTION and notes, repr(notes))
check("the first-use card names the site and never the password",
      "evergreenbeauty.example" in cards[0][1]["text"] and PW not in json.dumps(cards[0][1]))
cards.clear()
hook = WT.make_secrets(gate_says(True))
check("first use, and a yes: the username is typed",
      hook(WT.LOGIN_USER, "www.evergreenbeauty.example") == USER and len(cards) == 1)
check("...and the password in the same plan asks nothing more",
      hook(WT.LOGIN_PASS, "evergreenbeauty.example") == PW and len(cards) == 1)
cards.clear()
hook = WT.make_secrets(gate_says(False))
check("the yes is remembered for that site", hook(WT.LOGIN_PASS, "evergreenbeauty.example")
      == PW and not cards)
check("another site gets nothing", hook(WT.LOGIN_PASS, "book.evergreenbeauty.example") is None)
check("a secret that is not a site login gets nothing here", hook("bank_pin", "evergreenbeauty.example") is None)
logins(False)
notes = []
hook = WT.make_secrets(gate_says(True), notes=notes)
check("switch off: nothing is typed, and the reason names the switch",
      hook(WT.LOGIN_PASS, "evergreenbeauty.example") is None and "switched off" in notes[0])
logins(True)

asked = []


def ask_for_login(domain):
    asked.append(domain)
    WT.store_login(domain, "me", "pw-typed-on-the-card")
    return True


cards.clear()
hook = WT.make_secrets(gate_says(False), ask_for_login=ask_for_login)
check("a page that needs a login that is not saved asks for one, and the plan goes on",
      hook(WT.LOGIN_PASS, "salon.example") == "pw-typed-on-the-card"
      and asked == ["salon.example"] and not cards, repr((asked, cards)))
notes = []
hook = WT.make_secrets(gate_says(True), ask_for_login=lambda d: False, notes=notes)
check("a login card that is cancelled stops with nothing typed",
      hook(WT.LOGIN_PASS, "other.example") is None and "no saved login" in notes[0])

# the wait for the PC's card
clock = [0.0]
waited = WT.wait_for_login("wait.example", raise_card=lambda d: "card-1",
                           still_waiting=lambda c: True, timeout=5, poll=1,
                           sleep=lambda s: clock.__setitem__(0, clock[0] + s),
                           clock=lambda: clock[0])
check("a card nobody answers runs out, and the wait says no", waited is False and clock[0] >= 5)
waited = WT.wait_for_login("wait.example", raise_card=lambda d: "card-1",
                           still_waiting=lambda c: False, sleep=lambda s: None)
check("a cancelled card ends the wait at once", waited is False)

# forgetting
check("forgetting a login deletes it from the keyring and the list",
      WT.forget_login("evergreenbeauty.example")
      and WT.target("evergreenbeauty.example", "password") not in FakeStore.VAULT
      and not WT.has_login("evergreenbeauty.example"))
WT.store_login("evergreenbeauty.example", USER, PW)
cards.clear()
hook = WT.make_secrets(gate_says(True))
hook(WT.LOGIN_PASS, "evergreenbeauty.example")
check("a login saved again asks its first-use card again", len(cards) == 1)

# the sentences
for words, kind in (("what website logins have you saved?", "list"),
                    ("forget my login for shop.example", "forget"),
                    ("save a login for www.shop.example", "save")):
    it = Q.match(words)
    check(f"'{words}' is the logins sentence ({kind})",
          getattr(it, "name", None) == "site_logins"
          and WT.parse_login_words(words)[0] == kind, repr(it))
check("'forget that I like jazz' is still a saved fact",
      getattr(Q.match("forget that I like jazz"), "name", None) == "forget_fact")
said = WT.handle_login_words("save a login for shop.example",
                             raise_card=lambda d, note: CA.raise_site_login_card(d, note))
check("asking to save one raises the PC's card and says so",
      "waiting on your PC" in said and any(c["service"] == "site_login:shop.example"
                                           for c in CA.pending_cards()), said)
said = WT.handle_login_words("forget my login for salon.example")
check("forgetting by asking is at once", said.startswith("Done.")
      and not WT.has_login("salon.example"), said)
said = WT.handle_login_words("forget my login for nowhere.example")
check("forgetting one that is not there changes nothing", "nothing was changed" in said)

# the agent hands the hook to the browser only for a plan that uses a site login
plain = plan_for()
check("a plan with no site login gets no secrets", AG._site_login_hook(plain, None, None, None)[0] is None)
login_reqs = [{"role": "textbox", "name": "Name", "action": "type",
               "value": "<secret>site_username</secret>", "why": "sign in"}]
login_plan = B.plan("sign in", "s", login_reqs, read=Form().read)
hook, said_notes = AG._site_login_hook(login_plan, gate_says(True), watch(), None)
check("a plan that types a site login gets the hook", callable(hook))
seen.clear()
B.run = lambda plan, **kw: seen.update(kw) or {"ok": False, "reason": "stopped"}
try:
    out = AG._run_browser_control({}, login_plan, checker=gate_says(True), watch=watch(), out=None)
finally:
    B.run = real_run
check("the agent passes it to the browser", callable(seen.get("secrets")))

# a real run: the value reaches the page and never the result
WT.store_login("evergreenbeauty.example", USER, PW)


class LoginForm(Form):
    def __init__(self):
        super().__init__()
        self.typed = []

    def observe(self, session):
        return {"url": self.url, "events": []}

    def act(self, step):
        self.typed.append(step.value)
        return None


page = LoginForm()
p = B.plan("sign in", "s", login_reqs, read=page.read)
res = B.run(p, read=page.read, act=page.act, observe=page.observe, approved=True,
            secrets=WT.make_secrets(gate_says(True)))
check("the real username is typed on the page", page.typed == [USER], repr(page.typed))
check("the result never holds it", USER not in json.dumps(res), json.dumps(res)[:300])

# -- saved logins: https only, and the sign-in page they are for (2026-12-24) ---

FOCUS = [("textbox", "User name"), ("textbox", "Password"), ("button", "Sign in"),
         ("button", "Sign in with Other")]


class SignInPage:
    """A test page: `goes` says where each click leads. Nothing real is opened."""

    def __init__(self, url, goes=None, title="Welcome", extra=()):
        self.url, self.goes, self.title, self.extra = url, goes or {}, title, list(extra)
        self.typed, self.clicked = [], []

    def read(self, session):
        names = FOCUS + self.extra
        if self.url.endswith("/account"):       # signed in: no password box any more
            names = [("link", "Sign out")] + self.extra
        return {"url": self.url, "title": self.title, "events": [], "elements": [
            {"role": r, "name": n, "text": n, "enabled": True,
             "password": n == "Password"} for r, n in names]}

    def act(self, step):
        if step.action == "navigate":
            self.url = step.value
        elif step.action == "type":
            self.typed.append(step.value)
        else:
            self.clicked.append(step.name)
            self.url = self.goes.get(step.name, self.url)


TYPE_USER = {"role": "textbox", "name": "User name", "action": "type",
             "value": "<secret>site_username</secret>", "why": "sign in"}
TYPE_PASS = {"role": "textbox", "name": "Password", "action": "type",
             "value": "<secret>site_password</secret>", "why": "sign in"}
SIGN_IN = {"role": "button", "name": "Sign in", "action": "click", "why": "sign in"}


def sign_in_run(url, reqs, *, hook=None, **page_kw):
    page = SignInPage(url, **page_kw)
    WT.allow_site("evergreenbeauty.example")    # each case starts not paused
    p = B.plan("sign in", "signin-test", [dict(r) for r in reqs], read=page.read)
    B._clear_waiting("signin-test")
    out = B.run(p, read=page.read, act=page.act, observe=page.read, approved=True,
                secrets=hook or WT.make_secrets(gate_says(True)))
    return page, out


logins(True)
HOME = {"Sign in": "https://evergreenbeauty.example/account"}
FULL = [TYPE_USER, TYPE_PASS, SIGN_IN]

page, res = sign_in_run("http://evergreenbeauty.example/members", FULL)
check("a saved login is never typed on an http page",
      res["ok"] is False and page.typed == [] and page.clicked == [], repr((page.typed, res)))
check("...and the reason says it is not a secure page",
      "https" in res.get("reason", ""), res.get("reason", ""))
page, res = sign_in_run("http://evergreenbeauty.example/members", [TYPE_PASS],
                        hook=lambda name, host: PW)
check("no saved secret of any kind is typed on an http page",
      res["ok"] is False and page.typed == [], repr(page.typed))
page, res = sign_in_run("http://evergreenbeauty.example/login", FULL)
check("an http sign-in page still stops and waits for the owner",
      res.get("code") == "needs_owner" and page.typed == [], repr(res))

for path in ("/login", "/signin", "/sign-in", "/log-in"):
    page, res = sign_in_run("https://evergreenbeauty.example" + path, FULL, goes=HOME)
    check(f"a saved login signs in on an https {path} page",
          res["ok"] is True and page.typed == [USER, PW] and page.clicked == ["Sign in"],
          repr((page.typed, res.get("reason"))))

page, res = sign_in_run("https://evergreenbeauty.example/start",
                        [{"action": "navigate",
                          "value": "https://evergreenbeauty.example/login"}] + FULL, goes=HOME)
check("...also when the plan goes to the sign-in page itself",
      res["ok"] is True and page.typed == [USER, PW], repr((page.typed, res.get("reason"))))

page, res = sign_in_run("https://evergreenbeauty.example/login", FULL)
check("still on the sign-in page after signing in: it waits for the owner",
      res.get("code") == "needs_owner" and page.typed == [USER, PW], repr(res))

page, res = sign_in_run("https://evergreenbeauty.example/login",
                        [TYPE_USER, SIGN_IN, TYPE_PASS, SIGN_IN])
check("...but a second step typing the password goes on",
      page.typed == [USER, PW] and page.clicked == ["Sign in", "Sign in"], repr(page.typed))

page, res = sign_in_run("https://evergreenbeauty.example/login",
                        [{"role": "button", "name": "Sign in with Other", "action": "click",
                          "why": "x"}] + FULL)
check("any other click on a sign-in page still stops",
      res.get("code") == "needs_owner" and page.clicked == [] and page.typed == [], repr(res))
page, res = sign_in_run("https://evergreenbeauty.example/login", [SIGN_IN])
check("a sign-in page with no saved login to type still stops",
      res.get("code") == "needs_owner" and page.clicked == [], repr(res))
page, res = sign_in_run("https://evergreenbeauty.example/login",
                        [dict(TYPE_USER, value="boss")])
check("...also for typing ordinary words",
      res.get("code") == "needs_owner" and page.typed == [], repr(res))

for what, kw in (("a captcha", {"title": "Complete the CAPTCHA"}),
                 ("a two-factor check", {"extra": [("textbox", "Verification code")]})):
    page, res = sign_in_run("https://evergreenbeauty.example/login", FULL, **kw)
    check(f"{what} on a sign-in page still stops before anything is typed",
          res.get("code") == "needs_owner" and page.typed == [], repr(res))
for url in ("https://evergreenbeauty.example/auth/login",
            "https://evergreenbeauty.example/sso/signin",
            "https://okta.com/login",
            "https://evergreenbeauty.example/account?next=/login",
            "https://evergreenbeauty.example/login/challenge"):
    page, res = sign_in_run(url, FULL, hook=lambda name, host: PW)
    check(f"still stops at {url}", res.get("code") == "needs_owner" and page.typed == [],
          repr((page.typed, res)))
page, res = sign_in_run("https://evergreenbeauty.example/login", FULL,
                        hook=lambda name, host: PW)
check("a secret hook that is not the website logins still stops",
      res.get("code") == "needs_owner" and page.typed == [], repr(res))

cards.clear()
WT.forget_login("evergreenbeauty.example")
WT.store_login("evergreenbeauty.example", USER, PW)
page, res = sign_in_run("https://evergreenbeauty.example/login", FULL,
                        hook=WT.make_secrets(gate_says(False)))
check("the first-use card refused: nothing typed, and the page waits for the owner",
      res.get("code") == "needs_owner" and page.typed == []
      and len(cards) == 1, repr(res))
logins(False)
page, res = sign_in_run("https://evergreenbeauty.example/login", FULL)
check("logins switched off: the sign-in page stops as before",
      res.get("code") == "needs_owner" and page.typed == [], repr(res))
logins(True)
B._clear_waiting("signin-test")

# -- account by account, and one try then stop (2026-12-26) ----------------------

B._SIGNIN_RECHECK_S = 0
ACCT = "evergreenbeauty.example"


def again(url, reqs, *, hook=None, **page_kw):
    """Like sign_in_run, but it does NOT clear a pause first."""
    page = SignInPage(url, **page_kw)
    p = B.plan("sign in", "signin-test", [dict(r) for r in reqs], read=page.read)
    B._clear_waiting("signin-test")
    out = B.run(p, read=page.read, act=page.act, observe=page.read, approved=True,
                secrets=hook or WT.make_secrets(gate_says(True)))
    return page, out


def row():
    return [r for r in WT.saved_sites() if r["site"] == ACCT][0]


LOGIN = "https://evergreenbeauty.example/login"
WT.forget_login(ACCT)
WT.store_login(ACCT, USER, PW)
check("a newly saved account is off until its card is approved",
      row()["first_use_ok"] is False)
page, res = again(LOGIN, FULL, goes=HOME)
check("a sign-in that works is not paused",
      res["ok"] is True and row()["failed_at"] == 0, repr((res, row())))

notes = []
page, res = again(LOGIN, FULL, hook=WT.make_secrets(gate_says(True), notes=notes))
check("a sign-in the site does not accept stops the run",
      res["ok"] is False and res.get("code") == "needs_owner"
      and "did not accept" in res.get("reason", ""), repr(res))
check("...pauses that account, and says so",
      row()["failed_at"] > 0 and any("stopped" in n for n in notes), repr(notes))
page, res = again(LOGIN, FULL)
check("...and nothing is typed there again", page.typed == [] and res["ok"] is False,
      repr(page.typed))
check("the list says which account stopped", "did not work: " + ACCT in WT.list_words(),
      WT.list_words())
said = WT.handle_login_words("let Atlas sign in to " + ACCT)
check("the owner can say to try again", row()["failed_at"] == 0 and ACCT in said, said)
page, res = again(LOGIN, FULL, goes=HOME)
check("...and then it signs in", res["ok"] is True and page.typed == [USER, PW], repr(res))

page, res = again(LOGIN, FULL, goes={"Sign in": "https://evergreenbeauty.example/help"},
                  extra=[])
check("a new page that still has a password box, not a sign-in one, is not called a failure",
      row()["failed_at"] == 0, repr(row()))
WT.allow_site(ACCT)
for _ in range(WT.MAX_UNCONFIRMED_TRIES):
    again(LOGIN, [TYPE_PASS])          # typed, never sent: nothing confirms it
page, res = again(LOGIN, [TYPE_PASS])
check("after three passwords with no sign-in seen to work, it stops typing",
      page.typed == [], repr(page.typed))

WT.store_login(ACCT, USER, PW)
check("saving the password again clears the pause and asks the card again",
      row()["failed_at"] == 0 and row()["first_use_ok"] is False, repr(row()))

again(LOGIN, FULL, goes=HOME)
said = WT.handle_login_words("stop signing in to " + ACCT)
cards.clear()
page, res = again(LOGIN, FULL, goes=HOME)
check("an account that is turned off gets nothing typed and no card",
      row()["off"] and page.typed == [] and not cards, repr((said, page.typed, cards)))
check("...and keeps its saved login", WT.has_login(ACCT))
check("the list says it is off", "Turned off: " + ACCT in WT.list_words(), WT.list_words())
WT.handle_login_words("turn on sign-in for " + ACCT)
cards.clear()
page, res = again(LOGIN, FULL, goes=HOME)
check("turned back on, the first-use card asks again",
      len(cards) == 1 and page.typed == [USER, PW], repr((cards, page.typed)))

for words, kind in (("stop signing in to shop.example", "stop"),
                    ("don't sign in to shop.example", "stop"),
                    ("let atlas sign in to shop.example", "allow"),
                    ("try signing in to shop.example again", "allow")):
    it = Q.match(words)
    check(f"'{words}' is the logins sentence ({kind})",
          getattr(it, "name", None) == "site_logins"
          and (WT.parse_login_words(words) or ("",))[0] == kind, repr(it))
for words in ("stop", "stop signing", "let atlas sign in", "sign in to shop"):
    check(f"'{words}' is not taken as a logins sentence", WT.parse_login_words(words) is None)
B._clear_waiting("signin-test")

# -- the warning, and turning it off (2026-12-26) --------------------------------

check("the sign-in warning is on unless turned off",
      WT.sign_in_warning_on() and WT.sign_in_warning_on({}) and
      not WT.sign_in_warning_on({"web_tasks": {"sign_in_warning": False}}))
check("...and is on the first-use card", WT.SIGNIN_WARNING in WT.first_use_prompt(ACCT))
view = CA.raise_site_login_card(ACCT, "x")
check("...and on the save-a-login card", WT.SIGNIN_WARNING in view["note"], view["note"])
CA.cancel_card(view["card_id"])
warn = L.find(WT.SIGNIN_WARNING_LIMIT)
check("its Limits row: on by default, both apps, OFF asks and ON does not",
      warn is not None and warn.default is True and warn.app == "both"
      and L._must_ask(warn, True, False) and not L._must_ask(warn, False, True))
for words, how in (("turn off the sign-in warning", "off"),
                   ("Atlas, turn off the sign in warning", "off"),
                   ("turn the login warning on", "on")):
    it = Q.match(words)
    check(f"'{words}' is the warning sentence ({how})",
          getattr(it, "name", None) == "site_logins"
          and WT.parse_login_words(words) == ("warning", how), repr(it))
check("'turn off the warning' alone is not taken", WT.parse_login_words("turn off the warning") is None)
L.set_limit(WT.SIGNIN_WARNING_LIMIT, False)
view = CA.raise_site_login_card(ACCT, "x")
check("turned off, neither card carries it",
      WT.SIGNIN_WARNING not in WT.first_use_prompt(ACCT) and WT.SIGNIN_WARNING not in view["note"])
CA.cancel_card(view["card_id"])
said = WT.handle_login_words("turn on the sign-in warning")
check("turning it back on is at once", WT.sign_in_warning_on() and said.startswith("Done"), said)

# -- staying signed in, account by account (2026-12-26) --------------------------

WT.store_login(ACCT, USER, PW)
COOKIE = {"name": "sid", "value": "sess-12345-made-up", "domain": "." + ACCT, "path": "/",
          "expires": -1, "httpOnly": True, "secure": True, "sameSite": "Lax"}
OTHER = dict(COOKIE, domain=".elsewhere.example", value="other-made-up")
kept_file = TMP / WT.STAY_DIR / (ACCT + ".bin")
check("off until asked", not WT.stays_signed_in(ACCT) and WT.stay_hook() is None
      and not WT.save_sign_in(ACCT, [COOKIE]) and not kept_file.exists())
said = WT.handle_login_words("stay signed in to " + ACCT)
check("asking approves nothing: the card asks again and says what it means",
      "card will ask" in said and not WT.stays_signed_in(ACCT)
      and "stay signed in" in WT.first_use_prompt(ACCT)
      and "Windows user could use it" in WT.first_use_prompt(ACCT), said)
cards.clear()
again(LOGIN, FULL, goes=HOME, hook=WT.make_secrets(gate_says(False)))
check("a no on that card: nothing typed, nothing kept",
      len(cards) == 1 and not WT.stays_signed_in(ACCT) and not kept_file.exists())


class Jar:
    def __init__(self, cookies=()):
        self.cookies, self.added = list(cookies), []

    def get(self, session):
        return list(self.cookies)

    def add(self, session, cookies):
        self.added.append(list(cookies))
        self.cookies += cookies


def stay_run(url, reqs, jar, **page_kw):
    page = SignInPage(url, **page_kw)
    p = B.plan("sign in", "stay-test", [dict(r) for r in reqs], read=page.read)
    B._clear_waiting("stay-test")
    out = B.run(p, read=page.read, act=page.act, observe=page.read, approved=True,
                secrets=WT.make_secrets(gate_says(True)), stay=WT.stay_hook(),
                jar=(jar.get, jar.add))
    return p, page, out


B._SIGNED_IN.clear()
p, page, res = stay_run(LOGIN, FULL, Jar([COOKIE, OTHER]), goes=HOME)
check("after a yes and a sign-in that worked, only this site's cookie is kept",
      res["ok"] and kept_file.exists() and [c["value"] for c in WT.load_sign_in(ACCT)]
      == [COOKIE["value"]], repr((res, WT.load_sign_in(ACCT))))
raw = kept_file.read_bytes()
check("...scrambled on disk, with no cookie, site or password readable in it",
      raw.startswith(b"JSIGN1") and b"sess-12345" not in raw and ACCT.encode() not in raw
      and PW.encode() not in raw)
check("...and the result never holds the cookie", "sess-12345" not in json.dumps(res))
check("the list says so", "Stays signed in: " + ACCT in WT.list_words(), WT.list_words())

B._SIGNED_IN.clear()
jar = Jar()
GO = [{"action": "navigate", "value": "https://evergreenbeauty.example/account", "why": "x"}]
p, page, res = stay_run("about:blank", GO, jar)
check("going back to the site puts the kept sign-in back first",
      res["ok"] and jar.added and jar.added[0][0]["value"] == COOKIE["value"],
      repr((jar.added, res)))
check("the plan card says the steps run inside the account",
      "stays signed in to " + ACCT in B.describe(p), B.describe(p))
check("reading that site then needs a card, even when you named it",
      B.read_named_problem(p, "read " + ACCT, shaped="") == "a site Atlas stays signed in to",
      B.read_named_problem(p, "read " + ACCT, shaped=""))
for url in ("https://elsewhere.example/account", "http://evergreenbeauty.example/account",
            "https://evergreenbeauty.example.evil.test/account"):
    B._SIGNED_IN.clear()
    jar = Jar()
    stay_run("about:blank", [dict(GO[0], value=url)], jar)
    check(f"nothing is put back for {url}", not jar.added, repr(jar.added))

B._SIGNED_IN.clear()
had = kept_file.exists()
WT.STAY_DAYS = -1
gone = WT.load_sign_in(ACCT) == []
WT.STAY_DAYS = 30
check("a kept sign-in is thrown away after a month unused",
      had and gone and not kept_file.exists())


def stay_on():
    WT.store_login(ACCT, USER, PW)
    WT.stay_site(ACCT)
    WT._mark_first_use(ACCT)
    WT.save_sign_in(ACCT, [COOKIE])
    return kept_file.exists()


for what, end in (("signing out", lambda: WT.handle_login_words("sign out of " + ACCT)),
                  ("turning the account off",
                   lambda: WT.handle_login_words("stop signing in to " + ACCT)),
                  ("a refused password", lambda: WT.sign_in_result(ACCT, "failed")),
                  ("forgetting the login", lambda: WT.forget_login(ACCT))):
    had = stay_on()
    end()
    check(f"{what} deletes the kept sign-in", had and not kept_file.exists()
          and WT.load_sign_in(ACCT) == [], repr(had))
stay_on()
logins(False)
check("website logins switched off: nothing is put back", WT.load_sign_in(ACCT) == [])
logins(True)
for words, kind in (("stay signed in to shop.example", "stay"),
                    ("keep me logged in to shop.example", "stay"),
                    ("stop staying signed in to shop.example", "unstay"),
                    ("sign out of shop.example", "unstay")):
    it = Q.match(words)
    check(f"'{words}' is the logins sentence ({kind})",
          getattr(it, "name", None) == "site_logins"
          and (WT.parse_login_words(words) or ("",))[0] == kind, repr(it))
for words in ("sign out", "stay signed in", "keep me posted on shop.example"):
    check(f"'{words}' is not taken as a logins sentence", WT.parse_login_words(words) is None)
WT.forget_login(ACCT)
B._clear_waiting("stay-test")

# -- the same switches in both apps' Limits screens (2026-12-26) -----------------


def screen_rows(app):
    return {r["key"]: r for r in L.view(app=app)["limits"] if r["key"].startswith("signin_")}


for name in [r["site"] for r in WT.saved_sites()]:
    WT.forget_login(name)
check("no saved login, no switches", screen_rows(None) == {})
WT.store_login(ACCT, USER, PW)
on_key, stay_key = "signin_on:" + ACCT, "signin_stay:" + ACCT
for app in ("desktop", "phone"):
    got = screen_rows(app)
    check(f"the {app} app gets two switches for a saved login",
          set(got) == {on_key, stay_key} and got[on_key]["value"] is True
          and got[stay_key]["value"] is False and got[on_key]["kind"] == "bool", repr(got))
check("no switch ever carries a username or password",
      USER not in json.dumps(screen_rows(None)) and PW not in json.dumps(screen_rows(None)))
code, out = L.change({"key": on_key, "value": False})
check("turning signing in off from a screen is at once",
      code == 200 and WT.saved_sites()[0]["off"] and not out["loosening"], repr(out))
code, out = L.change({"key": on_key, "value": True})
check("...and back on keeps the first-use card in front of it",
      code == 200 and not WT.saved_sites()[0]["off"]
      and not WT.saved_sites()[0]["first_use_ok"], repr(out))
code, out = L.change({"key": stay_key, "value": True})
check("staying signed in from a screen keeps nothing before the card",
      code == 200 and WT.saved_sites()[0]["stay"] and not WT.stays_signed_in(ACCT), repr(out))
code, out = L.change({"key": stay_key, "value": False})
check("...and off is at once", code == 200 and not WT.saved_sites()[0]["stay"], repr(out))
WT.sign_in_result(ACCT, "failed")
row = screen_rows(None)[on_key]
check("a paused account shows off, and says why",
      row["value"] is False and "Paused" in row["note"], repr(row))
code, out = L.change({"key": on_key, "value": True})
check("...and turning it on tries again", WT.saved_sites()[0]["failed_at"] == 0, repr(out))
WT.forget_login(ACCT)
code, out = L.change({"key": on_key, "value": True})
check("a switch for a login that is gone changes nothing", code == 400, repr((code, out)))

TS._STORE_FACTORY = None

# == Part 3: tools that turn on by themselves for the task =======================

import jarvis_asks_first as AF  # noqa: E402

HAIRCUT = "please book a haircut at the evergreen beauty school in everett wa for next wednesday"
check("a booking request needs the browser, and a search to find the place",
      WT.tools_for_task(HAIRCUT) == ["browser_control", "web_search"],
      repr(WT.tools_for_task(HAIRCUT)))
low, ask = WT.plan_auto_tools("read this page https://example.com/a", set(), {"read_web_page"})
check("reading a page is low risk", low == ["read_web_page"] and ask == [])
low, ask = WT.plan_auto_tools(HAIRCUT, {"web_search"}, set(AG.TOOLS))
check("the browser touches privacy, so it is asked about, and a tool already on is left",
      low == [] and ask == ["browser_control"], repr((low, ask)))
check("a tool that is not a real tool here is never turned on",
      WT.plan_auto_tools(HAIRCUT, set(), {"web_search"}) == (["web_search"], []))
check("every private tool is a real tool", set(WT.ASK_FIRST_TOOLS) <= set(AG.TOOLS),
      sorted(set(WT.ASK_FIRST_TOOLS) - set(AG.TOOLS)))
check("every low-risk tool is a real tool", set(WT.LOW_RISK_TOOLS) <= set(AG.TOOLS),
      sorted(set(WT.LOW_RISK_TOOLS) - set(AG.TOOLS)))
check("no tool is both low risk and private", not (set(WT.LOW_RISK_TOOLS) & set(WT.ASK_FIRST_TOOLS)))
check("at most two privacy cards a message",
      len(WT.plan_auto_tools("book it, check my inbox, my calendar, send an email",
                             set(), set(AG.TOOLS))[1]) <= WT.MAX_ASKS_PER_MESSAGE)


def tools_line():
    data = tomllib.loads((TMP / "jarvis-framework.toml").read_text(encoding="utf-8"))
    return set((data.get("tools") or {}).get("enabled") or [])


auto_row = L.find(WT.AUTO_TOOLS_LIMIT)
check("the auto tools Limits row: off by default, both apps, ON asks",
      auto_row is not None and (auto_row.section, auto_row.name) == ("web_tasks", "auto_tools")
      and auto_row.default is False and auto_row.app == "both" and auto_row.loosening == "up")
check("the shipped toml sets auto_tools = false",
      (tomllib.loads(SHIPPED.read_text(encoding="utf-8")).get("web_tasks") or {})
      .get("auto_tools") is False)

base = set(AG.offered_tools(AG.enabled_tools_for_turn()))
L.set_limit(WT.AUTO_TOOLS_LIMIT, False)
cards.clear()
got = AG._auto_tools_for_task(watch(HAIRCUT), base, gate_says(False))
check("switch off (ask me first): a needed tool gets the card, not silently on",
      cards and cards[0][0] == AF.ENABLE_TOOL_ACTION, repr(cards)[:200])
cards.clear()
got = AG._auto_tools_for_task(watch("read this page https://example.com/a"), base,
                              gate_says(False))
check("switch off: a low-risk tool is asked about too, and a no leaves it off",
      got == base and cards and "read a web page" in cards[0][1]["text"], repr(cards)[:200])
cards.clear()
AF_lock = AF.lockdown_on
AF.lockdown_on = lambda: True
got = AG._auto_tools_for_task(watch("read this page https://example.com/a"), base,
                              gate_says(True))
check("Lockdown: nothing is switched on or asked", got == base and not cards)
AF.lockdown_on = AF_lock
held = AG._mode_held_tools
AG._mode_held_tools = lambda: {"read_web_page"}
got = AG._auto_tools_for_task(watch("read this page https://example.com/a"), base,
                              gate_says(True))
check("a tool a mode holds back is not asked about", got == base and not cards)
AG._mode_held_tools = held
cards.clear()
got = AG._auto_tools_for_task(watch("install the skill pack at https://example.com/a.zip"), base,
                              gate_says(True))
check("ask me first: an address alone raises no card to read it", not cards, repr(cards)[:200])
cards.clear()
check("ask me first: 'search my notes' is not a web search, 'turn off the lights' reads nothing",
      WT.tools_for_task("search my notes", strict=True) == []
      and WT.tools_for_task("turn off the lights") == []
      and WT.tools_for_task("what is the thermostat set to?") == ["home_read"]
      and WT.tools_for_task("search the web for it", strict=True) == ["web_search"])
for said in ("recommend me a good book", "I finished my book last night",
             "reserve judgement on that", "what's my booking number",
             "how much is too much coffee"):
    check(f"ask first raises no card for {said!r}",
          WT.plan_auto_tools(said, set(), set(AG.TOOLS), ask_all=True) == ([], []),
          repr(WT.plan_auto_tools(said, set(), set(AG.TOOLS), ask_all=True)))
for said in ("book a table for two", "can you book me a flight", "sign me up for the race",
             "log in to the council site", "can you book me in for a haircut", "book it",
             "book dinner for Friday", "book this flight for me", "I want to make a booking"):
    check(f"ask first still asks for {said!r}",
          "browser_control" in WT.plan_auto_tools(said, set(), set(AG.TOOLS), ask_all=True)[1])
check("ask first: a sum with a number still asks for the calculator",
      WT.plan_auto_tools("how much is 12 x 7", set(), set(AG.TOOLS), ask_all=True)[1]
      == ["calculator"]
      and WT.plan_auto_tools("how much is half of ninety", set(), set(AG.TOOLS),
                             ask_all=True)[1] == ["calculator"])

L.set_limit(WT.AUTO_TOOLS_LIMIT, True)
said = []
got = AG._auto_tools_for_task(watch("read this page https://example.com/a"), base,
                              gate_says(True), announce=said.append)
check("a low-risk tool is on for this request, with no card",
      "read_web_page" in got and not cards and "read_web_page" not in tools_line())
check("...and the owner is told it is for this request only",
      said and "this request only" in said[0], repr(said))

cards.clear()
w = watch(HAIRCUT)
w.conversation_id = "c-auto-1"
got = AG._auto_tools_for_task(w, base, gate_says(False))
check("a private tool raises the Tools page's own card, naming the request",
      cards and cards[0][0] == AF.ENABLE_TOOL_ACTION and "evergreen beauty school"
      in cards[0][1]["text"] and "work a website" in cards[0][1]["text"], repr(cards)[:300])
check("a no leaves it off, in this turn and in the settings file",
      "browser_control" not in got and "browser_control" not in tools_line())
cards.clear()
AG._auto_tools_for_task(w, base, gate_says(True))
check("the no is remembered for the rest of the chat", not cards)

cards.clear()
w = watch(HAIRCUT)
w.conversation_id = "c-auto-2"
got = AG._auto_tools_for_task(w, base, gate_says(True))
check("a yes turns it on for this turn", "browser_control" in got and len(cards) == 1)
check("...and keeps it on in the settings file", "browser_control" in tools_line())
AF.set_tools_enabled("browser_control", False)

cards.clear()
got = AG._auto_tools_for_task(watch(HAIRCUT, provenance="pasted"), base, gate_says(True))
check("a pasted message turns nothing on and asks nothing", got == base and not cards)
L.set_limit(WT.AUTO_TOOLS_LIMIT, False)

# == Part 4: progress lines on the phone for a browser plan ========================

import jarvis_phone_updates as PP  # noqa: E402

sent = []
real_notify = PP.notify
PP.notify = lambda kind, done=None, total=None: sent.append((kind, done, total))


def fake_run(plan, **kw):
    for st in plan.steps:
        kw["announce"]("step")
    if kw.get("review"):
        kw["review"]({"site": "evergreenbeauty.example", "steps": [],
                      "final": {"role": "button", "name": "Book"}})
    return {"ok": True}


B.run = fake_run
try:
    told = []
    AG._run_browser_control({}, plan_for(), announce=told.append,
                            checker=lambda *a: Yes(), watch=watch(), out=None)
finally:
    B.run = real_run
    PP.notify = real_notify
check("a two-step plan sends '1 of 2 steps done', 'waiting for you' and 'finished'",
      sent == [("step", 1, 2), ("waiting", None, None), ("finished", None, None)], repr(sent))
check("the owner's own announce line still runs for every step", told == ["step", "step"])
sent.clear()
PP.notify = lambda kind, done=None, total=None: sent.append((kind, done, total))
try:
    one = B.plan("book a visit", "s", [dict(REQS[1])], read=Form().read)
    told_one, _r, done_one = AG._phone_progress(one, None, None)
    told_one("step")
    done_one({"ok": True})
finally:
    PP.notify = real_notify
check("a one-step plan sends nothing to the phone", sent == [], repr(sent))

# == Part 5: the live view, and the background mode ===============================

import base64  # noqa: E402

for key, limit, loosen in (("live_view", WT.LIVE_VIEW_LIMIT, "up"),
                           ("background", WT.BACKGROUND_LIMIT, "none")):
    row = L.find(limit)
    check(f"the {key} Limits row: off by default, both apps, loosening {loosen}",
          row is not None and (row.section, row.name) == ("web_tasks", key)
          and row.default is False and row.app == "both" and row.loosening == loosen)
check("the two routes agree", FR.LIVE_ROUTE == WT.LIVE_ROUTE)

class FakePage:
    url = "https://www.evergreenbeauty.example/book"

    def __init__(self):
        self.shots = 0

    def screenshot(self, **kw):
        self.shots += 1
        assert kw.get("full_page") is False and kw.get("type") == "jpeg"
        return TINY_JPEG


# a real, tiny JPEG (1x1), so FR.fit can read its size
TINY_JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAAMCAgICAgMCAgIDAwMDBAYEBAQEBAgGBgUGCQgKCgkICQkKDA8MCgsOCwkJDRENDg8Q"
    "EBEQCgwSExIQEw8QEBD/yQALCAABAAEBAREA/8wABgAQEAX/2gAIAQEAAD8A0s8g/9k=")
fake_page = FakePage()
live_seen = []


def live_run(plan, **kw):
    for _ in plan.steps:
        kw["announce"]("step")
        live_seen.append(WT.live_status(picture=True))
    return {"ok": True}


L.set_limit(WT.LIVE_VIEW_LIMIT, True)
B._sessions["s"] = fake_page
B.run = live_run
try:
    AG._run_browser_control({}, plan_for(), checker=lambda *a: Yes(), watch=watch(), out=None)
finally:
    B.run = real_run
    B._sessions.pop("s", None)
first = live_seen[0] if live_seen else {}
check("while the plan runs, the status names the site and the step",
      first.get("running") is True and first.get("site") == "evergreenbeauty.example"
      and "step 1 of 2" in first.get("words", ""), repr({k: v for k, v in first.items() if k != "jpeg"}))
check("a picture of the tab is taken before each step, viewport only",
      fake_page.shots == 2 and first.get("jpeg"), fake_page.shots)
after = WT.live_status(picture=True)
check("when the plan ends, the picture is gone at once",
      after["running"] is False and "jpeg" not in after and after["words"] == WT.LIVE_IDLE)
check("the plain status never carries a picture",
      "jpeg" not in WT.live_status(picture=False))

L.set_limit(WT.LIVE_VIEW_LIMIT, False)
fake_page.shots = 0
live_seen.clear()
B._sessions["s"] = fake_page
B.run = live_run
try:
    AG._run_browser_control({}, plan_for(), checker=lambda *a: Yes(), watch=watch(), out=None)
finally:
    B.run = real_run
    B._sessions.pop("s", None)
check("switch off: no picture is taken, and the status says how to turn it on",
      fake_page.shots == 0 and live_seen and "jpeg" not in live_seen[0]
      and live_seen[0].get("picture_words") == WT.LIVE_OFF)
check("...but the one-line status still says what Atlas is doing",
      live_seen and live_seen[0]["running"] is True)

# the route, behind the server's own checks
class Handler:
    def do_GET(self):
        self.sent = ("old", None)

    def _send(self, code, body):
        self.sent = (code, body)


FR.install(Handler, origin_ok=lambda h: True, token_ok=lambda h: getattr(h, "tok", False))
h = Handler()
h.path = "/api/browser/live?picture=1"
h.tok = False
h.do_GET()
check("the live route refuses a request without the token", h.sent[0] == 401)
h.tok = True
h.do_GET()
check("with the token it answers the status", h.sent[0] == 200 and h.sent[1]["ok"] is True
      and "running" in h.sent[1], repr(h.sent))
h.path = "/api/something-else"
h.do_GET()
check("any other address goes to the server as before", h.sent == ("old", None))

# the background mode
L.set_limit(WT.BACKGROUND_LIMIT, False)
check("background off: no extra start-up flag", "args" not in B._launch_options())
L.set_limit(WT.BACKGROUND_LIMIT, True)
check("background on: the browser starts minimized",
      "--start-minimized" in (B._launch_options().get("args") or []))
check("turning background on asks nothing (it only shows less)",
      L.find(WT.BACKGROUND_LIMIT).loosening == "none")
L.set_limit(WT.BACKGROUND_LIMIT, False)

# == Part 6: paying with a card the website saved ================================

check("the PAY action is the same name in both modules", FR.PAY_ACTION == WT.PAY_ACTION)
pay_row = L.find(WT.PAY_LIMIT)
check("the pay Limits row: off by default, both apps, ON asks",
      pay_row is not None and (pay_row.section, pay_row.name) == ("web_tasks", "pay_saved_card")
      and pay_row.default is False and pay_row.app == "both" and pay_row.loosening == "up")
check("the PAY card stays 'ask' in the shipped file",
      tier_table.get(WT.PAY_ACTION) == "ask" or
      ((tomllib.loads(SHIPPED.read_text(encoding="utf-8")).get("autonomy") or {})
       .get("tiers") or {}).get(WT.PAY_ACTION) == "ask")
for name in ("Pay now", "Place order", "Buy now", "Complete purchase", "Confirm and pay",
             "Pay $42.00"):
    check(f"'{name}' is a payment click", WT.is_payment_click(name))
for name in ("Book appointment", "Next", "Submit", "Confirm booking"):
    check(f"'{name}' is not a payment click", not WT.is_payment_click(name))
PAGE = "Haircut  $25.00\nTax $2.00\nOrder total: $27.00\nPaying with Visa ending in 4242"
check("the total is the page's last total", WT.find_total(PAGE) == "$27.00", WT.find_total(PAGE))
check("the saved card is read as the page shows it",
      WT.saved_card_words(PAGE) == "Visa ending 4242", WT.saved_card_words(PAGE))
check("no total on the page: none is made up", WT.find_total("Pay now") == "")

PAY_REQS = [{"role": "textbox", "name": "Name", "action": "type", "value": "Boss", "why": "name"},
            {"role": "button", "name": "Pay now", "action": "click", "why": "pay",
             "leaves_machine": True, "final": True}]


class PayPage(FakePage):
    def __init__(self, text=PAGE):
        super().__init__()
        self.text = text

    def inner_text(self, selector, timeout=0):
        return self.text


class PayForm(Form):
    def read(self, session):
        return {"url": self.url, "title": "Checkout", "events": [], "elements": [
            {"role": "textbox", "name": "Name", "text": "Name", "enabled": True},
            {"role": "button", "name": "Pay now", "text": "Pay now", "enabled": True}]}


def pay_run(page_text, *, on):
    L.set_limit(WT.PAY_LIMIT, on)
    asked, verdicts = [], []
    p = B.plan("book a haircut", "s", [dict(r) for r in PAY_REQS], read=PayForm().read)
    assert p.steps, vars(p)
    B._sessions["s"] = PayPage(page_text)

    def run(plan, **kw):
        verdicts.append(kw["review"]({"site": "evergreenbeauty.example", "steps": [],
                                      "final": {"role": "button", "name": "Pay now"}}))
        return {"ok": True}

    B.run = run
    try:
        AG._run_browser_control({}, p, checker=lambda a, d, pr: asked.append((a, d)) or Yes(),
                                watch=watch(), out=None)
    finally:
        B.run = real_run
        B._sessions.pop("s", None)
    return asked, verdicts[0] if verdicts else {}


asked, verdict = pay_run(PAGE, on=False)
check("switch off: the page is handed back unpaid, and nobody is asked",
      verdict.get("approved") is False and verdict.get("reason") == WT.PAY_HAND_BACK
      and not asked, repr(verdict))
asked, verdict = pay_run(PAGE, on=True)
check("switch on: ONE card, under the PAY action", len(asked) == 1 and asked[0][0] == WT.PAY_ACTION,
      repr([a for a, _ in asked]))
text = asked[0][1]["text"] if asked else ""
check("the PAY card names the total and the saved card from the page",
      "PAY $27.00" in text and "Visa ending 4242" in text and "never saw" in text, text[:400])
check("...and only a yes pays", verdict.get("approved") is True)
asked, verdict = pay_run("Pay now", on=True)
check("no total on the page: nothing is paid and nobody is asked",
      verdict.get("approved") is False and verdict.get("reason") == WT.PAY_NO_TOTAL and not asked)
L.set_limit(WT.PAY_LIMIT, False)

# Atlas never types into a card box, switch or no switch
card_page = {"url": SITE, "title": "Checkout", "events": [], "elements": [
    {"role": "textbox", "name": "Card number", "text": "Card number", "enabled": True},
    {"role": "textbox", "name": "Email", "text": "Email", "enabled": True, "card": True}]}
p = B.plan("pay", "s", [{"role": "textbox", "name": "Card number", "action": "type",
                         "value": "4242424242424242", "why": "x"},
                        {"role": "textbox", "name": "Email", "action": "type",
                         "value": "4242424242424242", "why": "x"}], read=lambda s: card_page)
check("typing into a card box is refused, by its name or its autocomplete mark",
      not p.steps and len(p.unmatched) == 2
      and all("card" in u["reason"] for u in p.unmatched), repr(p.unmatched))
check("...and the refusal never repeats the number",
      "4242424242424242" not in json.dumps(p.unmatched))

# -- 9. three weak points (2026-12-24): typing, memory, the site check ----------

FACTS = {"role": "system", "content": "About the owner:\n---FACTS---\n"
         "Recalled for this question:\n- [2026-12-01] the owner's phone is 555 0100\n"
         "---END FACTS---"}


def fwatch(words, *, facts=False, sources=()):
    msgs = [{"role": "user", "content": words}]
    w = AG._TurnWatch(([FACTS] if facts else []) + msgs,
                      {"messages": [dict(msgs[0], provenance="typed")]}, tainted=False)
    w.lane = LOCAL
    w.sources = list(sources)
    return w


TYPE_ONLY = [dict(REQS[0])]
CLICK_ONLY = [{"role": "button", "name": "Book", "action": "click", "why": "look"}]


def turn(w, requests, url=SITE, yes=False, domains=None):
    """One browser_control call through the agent's own path, on a fake page."""
    typed, cards = [], []
    form = Form(url)
    saved = (B._default_read, B._default_act, B._default_observe)
    B._default_read = form.read
    B._default_act = lambda step: typed.append((step.action, step.value))
    B._default_observe = lambda session: {"url": form.url, "events": []}
    args = {"goal": "book", "session": "s", "requests": [dict(r) for r in requests]}
    if domains:
        args["allowed_domains"] = domains
    convo, stp = [], []
    tool = copy.copy(AG.TOOLS["browser_control"])

    def prepare(a):
        p = B.plan(a["goal"], a["session"], a["requests"],
                   allowed_domains=a.get("allowed_domains"), read=form.read)
        return p, B.describe(p)
    tool.prepare = prepare

    def gate(action, detail, prompt):
        cards.append(detail.get("text", ""))
        if yes:
            return Yes()
        no = Yes()
        no.allowed, no.outcome = False, "denied"
        return no
    try:
        AG._one_call({"id": "1", "function": {"name": "browser_control",
                                              "arguments": json.dumps(args)}},
                     ["browser_control"], convo, stp, gate, None,
                     AG._Out(lambda b: None, sse=False), lambda *a, **k: None, watch=w,
                     tools={"browser_control": tool})
    finally:
        B._default_read, B._default_act, B._default_observe = saved
    result = json.loads(convo[-1]["content"]) if convo else {}
    return cards, typed, result


NAMED = "book me at evergreenbeauty.example"
TYPING = "typing into a page already gives that website the words"

# (1) the first card says it, and nothing is typed before that yes
cards, typed, out = turn(fwatch(NAMED), REQS)
check("the first card says plainly that typing gives the site the words",
      len(cards) == 1 and TYPING in cards[0] and "evergreenbeauty.example" in cards[0], repr(cards))
check("...above the steps", bool(cards) and 0 <= cards[0].find(TYPING) < cards[0].find("step(s)"))
check("a no on the first card: nothing was typed", typed == [], repr(typed))
check("...and it never says that nothing is sent without the second card",
      bool(cards) and "nothing is sent unless" not in cards[0])
check("a plan that types nothing carries no typing line",
      TYPING not in B.describe(B.plan("look", "s", CLICK_ONLY, read=Form().read)))
second = FR.card_text({"site": "evergreenbeauty.example", "steps": [],
                       "final": {"role": "button", "name": "Book"}}, has_picture=False)
check("the second card does not claim the site has seen nothing",
      "nothing was sent" not in second and "nothing is sent" not in second
      and "may already have seen" in second, second)

# (2) recalled memories are a private read
w = fwatch(NAMED, facts=True)
check("recalled memories refuse a form",
      AG._form_review_refusal(ARGS, w) == getattr(AG, "FORM_REVIEW_MEMORY", None))
w.read["web_search"] = 1
check("...also after a public search with the switch on",
      AG._form_review_refusal(ARGS, w) == getattr(AG, "FORM_REVIEW_MEMORY", None))
cards, typed, out = turn(fwatch(NAMED, facts=True), REQS, yes=True)
check("...with no card and nothing typed", cards == [] and typed == []
      and "saved memories" in out.get("error", ""), repr((cards, typed, out)))

# (3) the site check runs every time, before the first card
cards, typed, out = turn(fwatch("book a haircut"), REQS, yes=True)
check("no search, a site you did not name: refused before any card",
      cards == [] and typed == [] and "did not come from your own words" in out.get("error", ""),
      repr((cards, typed, out)))
cards, typed, out = turn(fwatch("book a haircut"), TYPE_ONLY, yes=True)
check("...also a plan that only types, with no final click",
      cards == [] and typed == [], repr((cards, typed, out)))
cards, typed, out = turn(fwatch(NAMED), TYPE_ONLY, yes=True, domains=[
    "evergreenbeauty.example", "elsewhere.test"])
check("...also a site the plan adds to the allowed list",
      cards == [] and typed == [] and "elsewhere.test" in out.get("error", ""),
      repr((cards, typed, out)))
cards, typed, out = turn(fwatch("book a haircut"), CLICK_ONLY)
check("a plan that types nothing is not held to it", len(cards) == 1, repr((cards, out)))
cards, typed, out = turn(fwatch(NAMED), TYPE_ONLY, yes=True)
check("a site you named: one card, typed after the yes, no search line",
      len(cards) == 1 and len(typed) == 1 and "web search" not in cards[0],
      repr((cards, typed, out)))
cards, typed, out = turn(fwatch("book a haircut", sources=src), TYPE_ONLY)
check("a site a search found: allowed, and the first card shows the address and says so",
      len(cards) == 1 and SITE in cards[0] and "A web search found" in cards[0]
      and "you did not name" in cards[0] and typed == [], repr((cards, typed, out)))
cards, typed, out = turn(fwatch("fill in the form at 127.0.0.1:8099"), TYPE_ONLY,
                         url="http://127.0.0.1:8099/f")
check("a local address you typed counts as named", len(cards) == 1, repr((cards, out)))


# -- "sign me in": one step, one card, fixed code --------------------------------

ME = "onestep.example"


class Site:
    """A test website: a sign-in page, then an account page. Nothing real."""

    def __init__(self, *, two_pages=False, accepts=True, lands=None, boxes=True, extra=()):
        self.url, self.two, self.accepts = "about:blank", two_pages, accepts
        self.lands, self.boxes, self.extra = lands, boxes, list(extra)
        self.typed, self.clicked, self.opened = [], [], []

    def read(self, session):
        if self.url.endswith("/account"):
            names = [("link", "Sign out")]
        elif not self.boxes:
            names = [("link", "Home")]
        elif self.two and self.url.endswith("/login"):
            names = [("textbox", "Email"), ("button", "Continue")]
        elif self.two:
            names = [("textbox", "Password"), ("button", "Sign in")]
        else:
            names = FOCUS
        return {"url": self.url, "title": "Test", "events": [], "elements": [
            {"role": r, "name": n, "text": n, "enabled": True,
             "password": n == "Password"} for r, n in names + self.extra]}

    def act(self, step):
        if step.action == "navigate":
            self.opened.append(step.value)
            self.url = self.lands or step.value
        elif step.action == "type":
            self.typed.append(step.value)
        else:
            self.clicked.append(step.name)
            if step.name == "Continue":
                self.url = f"https://{ME}/login/password"
            elif self.accepts:
                self.url = f"https://{ME}/account"

    def hooks(self):
        return {"read": self.read, "act": self.act, "observe": self.read}


def sign_me_in(site, *, yes=True, keep=False):
    if not keep:
        WT.allow_site(ME)
    B._clear_waiting(WT.SIGNIN_SESSION)
    cards.clear()
    return WT.sign_in_now(ME, checker=gate_says(yes), hooks=site.hooks(),
                          store_factory=FakeStore)


logins(True)
WT._browser_tool_on = lambda: True
B._SIGNIN_RECHECK_S = 0
WT.forget_login(ME, store_factory=FakeStore)
asked_save = []
said = WT.sign_in_now(ME, raise_card=lambda d, why: asked_save.append(d),
                      checker=gate_says(True))
check("sign me in with no login saved: the save card comes up, nothing else",
      asked_save == [ME] and "no saved login" in said, said)
WT.store_login(ME, USER, PW, store_factory=FakeStore)

site = Site()
said = sign_me_in(site)
check("sign me in: one card, then the sign-in page, the login and the button",
      said == f"Signed in to {ME}." and len(cards) == 1 and cards[0][0] == WT.USE_ACTION
      and site.opened == [f"https://{ME}/login"] and site.typed == [USER, PW]
      and site.clicked == ["Sign in"], repr((said, cards, site.opened, site.clicked)))
check("the one card names the page it will open and never the password",
      f"https://{ME}/login" in cards[0][1]["text"] and PW not in json.dumps(cards[0][1])
      and PW not in said, cards[0][1]["text"])
check("a sign-in that worked leaves no try counted",
      WT._load_index()[ME]["tries"] == 0 and WT._load_index()[ME]["failed_at"] == 0)

site = Site()
said = sign_me_in(site, yes=False)
check("a no: nothing is opened and nothing typed",
      site.opened == [] and site.typed == [] and "did not say yes" in said, said)

site = Site(two_pages=True)
said = sign_me_in(site)
check("a site that asks for the name first is followed to the password page",
      said == f"Signed in to {ME}." and site.typed == [USER, PW]
      and site.clicked == ["Continue", "Sign in"] and len(cards) == 1,
      repr((said, site.typed, site.clicked, site.url)))

site = Site(accepts=False)
said = sign_me_in(site)
check("a sign-in the site refuses: one try, then stopped",
      "did not accept" in said and site.typed == [USER, PW]
      and WT._load_index()[ME]["failed_at"] > 0, repr((said, site.typed)))
again = Site()
said = sign_me_in(again, keep=True)
check("...and asking again types nothing until the owner says to try again",
      again.opened == [] and again.typed == [] and cards == [] and "Nothing was done" in said, said)

site = Site(lands="https://other.example/login")
said = sign_me_in(site)
check("a sign-in page that moves to another site: nothing is typed there",
      site.typed == [] and "nothing" in said.lower(), said)
site = Site(extra=[("textbox", "Please complete the CAPTCHA")])
said = sign_me_in(site)
check("a captcha stops it before anything is typed", site.typed == [], said)
site = Site(extra=[("textbox", "Account email")])
said = sign_me_in(site)
check("two name boxes: it stops rather than guess",
      site.typed == [] and "rather than guess" in said, said)
site = Site(boxes=False)
said = sign_me_in(site)
check("no sign-in boxes: says so and how to give the page's address",
      site.typed == [] and "sign-in page for" in said, said)

check("the sign-in page sentence keeps the address's capitals and drops a token",
      WT.parse_login_words(f"the sign-in page for {ME} is https://{ME}/My/Account?t=abc")
      == ("page", ME, f"https://{ME}/My/Account?t=abc"))
said = WT.handle_login_words(f"the sign-in page for {ME} is https://{ME}/My/Login?t=abc")
check("...it is saved", WT.sign_in_page(ME) == f"https://{ME}/My/Login" and "Done" in said, said)
for bad_page in (f"http://{ME}/login", "https://evil.example/login",
                 f"https://{ME}.evil.example/login"):
    check(f"{bad_page} is not taken as the sign-in page",
          WT.set_sign_in_page(ME, bad_page) is False)
WT.store_login(ME, USER, PW, store_factory=FakeStore)
check("saving the login again keeps the sign-in page", WT.sign_in_page(ME).endswith("/My/Login"))

for words in (f"sign me in to {ME}", f"log me into {ME}", f"Atlas, sign in to {ME}.",
              f"please log in to {ME}"):
    check(f"{words!r} is the one-step sign-in", WT.parse_login_words(words) == ("now", ME),
          repr(WT.parse_login_words(words)))
for words in (f"sign in to {ME} and check my orders", "sign me in", f"sign out of {ME}"):
    got = WT.parse_login_words(words)
    check(f"{words!r} is not the one-step sign-in", not got or got[0] != "now", repr(got))
logins(False)
check("with logins off the sentence is left to the model, as before",
      WT.parse_login_words(f"sign me in to {ME}") is None)
logins(True)
WT._browser_tool_on = lambda: False
cards.clear()
said = WT.sign_in_now(ME, checker=gate_says(True))
check("browser control off: no card, no window", cards == [] and "switched off" in said, said)
WT.stop_site(ME)

shutil.rmtree(TMP, ignore_errors=True)
print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
if FAILED:
    print("failed: " + ", ".join(FAILED))
sys.exit(1 if FAILED else 0)
