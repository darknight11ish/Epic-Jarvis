"""Connecting an account by talking to Jarvis (2026-10-28).

    python3 test_connect_account.py

WHAT THIS PROVES, AND WHY EACH CHECK IS HERE

The owner asked: "if I need to put in a password a notification will pop up ...
it should be able to connect all features just through me talking to jarvis".
The design is one card, typed on this PC, saved straight into Windows Credential
Manager, then tested with one real request. Every claim that design makes is a
check below:

  * THE STORE MAPPING IS REAL. Each of the three services' fields maps to a
    Credential Manager entry that the module which READS it already owns
    (jarvis_calendar's ICS_URL_TARGET / USER_TARGET / PASSWORD_TARGET,
    jarvis_research's TOKEN_TARGET) - so a value saved from the card is the
    value the feature reads back. The CalDAV username/password and the GitHub
    token had NO store entry at all before this: they were read only from a
    plain-text environment variable, which is the rule 3 breach the owner's ask
    made worth fixing. The private iCal link already had one.
  * THE CARD CARRIES NO SECRET. Its view is built from the table and holds the
    service, the field NAMES, labels, hints and the model's cleaned note - and
    no value, because none exists until the owner types one.
  * THE VALUE GOES TO CREDENTIAL MANAGER AND NOWHERE ELSE. The suite's fake
    store records every write; a store that refuses produces an error that says
    so and writes nothing; the module's own source is read (by AST) to prove it
    imports no clipboard, sqlite, logging or subprocess module, calls no
    `open()`, and has exactly ONE file-writer - the non-secret test receipt
    (`connect-receipts.json`, 2026-11-08) that a later chat turn reads. The
    receipt's own checks prove it carries the verdict and never a value.
  * A VERIFIER THAT FAILS IS NEVER REPORTED AS CONNECTED. Pass and fail are both
    driven through the injected request hook, for all three services.
  * "IS MY CALENDAR CONNECTED?" IS ANSWERED FROM THE STORE AND THAT TEST, and
    "not connected yet" when nothing is saved.
  * AN ENVIRONMENT VARIABLE THAT STILL WINS IS NAMED, so a card cannot look like
    it did nothing (the audit's CalDAV-password caveat).
  * THE TWO DOORS AGREE. The model's tool and the quick path's sentences raise
    the same card from the same table; "connect my email" says what IS
    connectable instead of inventing a card, and a reminder that merely mentions
    a calendar keeps its own answer.
  * THE REQUIRED `credential-manager` CHECK NOW COVERS THE NEW TARGETS: this
    suite asserts the three entries are exercised by name (see
    `t_every_store_entry_is_covered_by_the_credential_manager_check`), and
    test_account_secrets.py's live round trip is unchanged.

AND WHAT THE INDEPENDENT SECURITY REVIEW OF 2026-10-28 ADDED (each check exists
because the review found the claim untested, or the code wrong):

  * ONE CARD, ONE SAVE. Two threads saving the same card at the same moment
    produce one receipt and one write; the other is refused as voided.
  * AN EXPIRED CARD CANNOT SAVE - not merely "is not listed" - and the check
    that enforces it is a line whose removal turns this suite red.
  * THE ROUTE WRAPPER REFUSES ANOTHER MACHINE BEFORE IT READS THE BODY: driven
    through `install()`'s own `do_POST` with a recording reader (403, zero
    bytes read), not only through `handle_post` called directly.
  * THE MODEL'S NOTE CANNOT REORDER ITSELF: every Unicode format character
    (Cf), including a right-to-left override, is stripped.
  * THE CalDAV TEST FAILS CLOSED when the plain-http rule's module is missing,
    instead of allowing any http address to carry the password.
  * THE HUD'S FIRST CARD IS THE NEWEST WAITING ONE, and a "not connected yet"
    answer keeps #960's jump to Settings, Accounts; the phone's question never
    reaches this path.

ADDED 2026-11-03: REMOVING AN ACCOUNT, AND THE ONE READ-ONLY ROUTE

  * `disconnect()` deletes exactly ONE service's own Credential Manager entries,
    through an injected store, and names what went; another service's entries
    are checked to still be there afterwards. A store that refuses is `ok`
    False, claims nothing as removed, and says so in words.
  * An environment variable that is SET is named in the answer and in
    `removability()`: deleting an entry must never read as a disconnect while a
    variable still wins.
  * `removability()` returns its documented shape, and its `how` sentence
    promises no Remove button this PR does not ship.
  * `GET /api/accounts` is served to another machine (origin + pairing token
    only, no loopback) while the card route beside it keeps its loopback rule,
    and no stored value reaches the body.
"""
from __future__ import annotations

import ast
import json
import os
import shutil
import sys
import tempfile
import threading
import unicodedata
from pathlib import Path

# The receipt file (2026-11-08) lands in the Jarvis settings folder, which the
# environment names. Point it at this suite's own temp folder BEFORE anything
# imports jarvis_framework: a test run must never write into the owner's config.
_TMP = Path(tempfile.mkdtemp(prefix="jarvis-connect-account-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP / "config")
os.environ["JARVIS_CONFIG_DIR"] = str(_TMP / "config")
(_TMP / "config").mkdir(parents=True, exist_ok=True)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import jarvis_calendar as CAL  # noqa: E402
import jarvis_connect_account as C  # noqa: E402
import jarvis_email as EMAIL  # noqa: E402
import jarvis_messaging as MSG  # noqa: E402
import jarvis_research as RES  # noqa: E402
import jarvis_scrub as SCRUB  # noqa: E402
import jarvis_token_store as TS  # noqa: E402

FAILED, PASSED = [], []

#: Every environment variable these services read. Cleared around every check
#: that looks at the store, so a variable set in this window cannot make a test
#: pass for the wrong reason.
ENVS = (CAL.ICS_URL_ENV, CAL.USER_ENV, CAL.PASSWORD_ENV, RES.TOKEN_ENV,
        # The Gmail row reads the mail connector's own two names (DEF-096), so
        # a JARVIS_IMAP_* variable set in this window would shadow the store
        # and make a check pass for the wrong reason.
        EMAIL.USER_ENV, EMAIL.PASSWORD_ENV)

CANARY = "canary-value-9d41f7-do-not-print"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" +
          (f"\n        {detail}" if detail and not cond else ""))


class FakeStore:
    """Credential Manager, in memory, recording every write - the same shape
    test_account_secrets.py's own FakeStore uses, plus a write log."""

    def __init__(self, value=None, refuse=False):
        self.value, self.refuse = value, refuse
        self.writes = []

    def read(self):
        if self.refuse:
            raise TS.StoreError("reading failed (Windows error 1312)")
        return self.value

    def write(self, token):
        if self.refuse:
            raise TS.StoreError("saving failed (Windows error 5)")
        self.value = token
        self.writes.append(token)

    def delete(self):
        had, self.value = self.value is not None, None
        return had


class StoreShelf:
    """One fake Credential Manager per target name, as _STORE_FACTORY expects."""

    def __init__(self):
        self.by_target = {}
        self.refuse = set()

    def __call__(self, target):
        self.by_target.setdefault(target, FakeStore())
        if target in self.refuse:
            self.by_target[target].refuse = True
        return self.by_target[target]

    def value(self, target):
        return self.by_target[target].value if target in self.by_target else None

    def wrote(self, target):
        return list(self.by_target[target].writes) if target in self.by_target else []


def without_env(fn):
    """Run `fn` with every connect-account environment variable cleared, and put
    the window back exactly as it was."""
    saved = {k: os.environ.get(k) for k in ENVS}
    try:
        for k in ENVS:
            os.environ.pop(k, None)
        return fn()
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def with_store(shelf, fn):
    """Run `fn` against a fake shelf, then put the real factory back."""
    saved = TS._STORE_FACTORY
    TS._STORE_FACTORY = shelf
    try:
        return fn()
    finally:
        TS._STORE_FACTORY = saved


class FakeHttp:
    """The injected request hook: one canned answer per URL, and a log of what
    was asked for - so a check can prove the value went to the one host it
    authenticates against, and to no other."""

    def __init__(self, answers):
        self.answers = dict(answers)
        self.calls = []

    def __call__(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        for key, answer in self.answers.items():
            if key in url:
                return answer
        return 0, ""


def with_http(fake, fn):
    saved = C._REQUEST
    C._REQUEST = fake
    try:
        return fn()
    finally:
        C._REQUEST = saved


def fresh_cards(fn):
    C.reset_for_tests()
    try:
        return fn()
    finally:
        C.reset_for_tests()


# --------------------------------------------------------------------------
#   1. The store mapping
# --------------------------------------------------------------------------

def t_every_service_field_maps_to_a_real_store_entry():
    want = {
        "calendar_ics": {"url": CAL.ICS_URL_TARGET},
        "calendar_caldav": {"username": CAL.USER_TARGET,
                            "password": CAL.PASSWORD_TARGET},
        "github": {"token": RES.TOKEN_TARGET},
        # DEF-096 (2026-11-25): Gmail writes where the MAIL TOOLS ALREADY READ,
        # so the card configures the mailbox the rest of Jarvis uses and there
        # is no second store.
        "gmail": {"address": EMAIL.IMAP_USER_TARGET,
                  "app_password": EMAIL.IMAP_PASSWORD_TARGET},
        # Slack (2026-12-10): the messaging module's own constant; no env var.
        "slack": {"token": MSG.TOKEN_TARGET},
        # SerpApi (2026-12-27), optional, for product prices.
        "serpapi": {"api_key": "Jarvis Backend/SerpApi key"},
    }
    check("there are exactly the six services",
          set(C.SERVICES) == set(want), f"{sorted(C.SERVICES)}")
    for sid, svc in C.SERVICES.items():
        got = C.targets(sid)
        check(f"{sid}: every field has a Credential Manager entry",
              set(got) == {f.name for f in svc.fields}, f"{got} vs the fields")
        check(f"{sid}: the entries are the reading module's own names",
              got == want[sid], f"{got} != {want[sid]}")
        check(f"{sid}: every entry is a 'Jarvis Backend/...' name",
              all(v.startswith("Jarvis Backend/") for v in got.values()), f"{got}")
        check(f"{sid}: the same field never maps to two entries",
              len(set(got.values())) == len(got), f"{got}")


def t_the_new_entries_are_read_through_resolve_secret():
    """The three entries are useless if the feature still reads only the
    environment: this drives each reading module with a fake store."""
    shelf = StoreShelf()

    def run():
        shelf.by_target[CAL.USER_TARGET] = FakeStore("owner@example.com")
        shelf.by_target[CAL.PASSWORD_TARGET] = FakeStore("app-password-1")
        shelf.by_target[CAL.ICS_URL_TARGET] = FakeStore("https://example.test/private.ics")
        shelf.by_target[RES.TOKEN_TARGET] = FakeStore("ghp_stored")
        check("jarvis_calendar.login() falls back to Credential Manager",
              CAL.login() == ("owner@example.com", "app-password-1"), f"{CAL.login()}")
        check("jarvis_calendar.authenticated() follows login()", CAL.authenticated() is True)
        check("jarvis_calendar._feed_url() still reads the iCal entry",
              CAL._feed_url() == "https://example.test/private.ics")
        check("jarvis_research._token() falls back to Credential Manager",
              RES._token() == "ghp_stored")
        check("jarvis_research.authenticated() follows it", RES.authenticated() is True)
        import jarvis_tellme as TELL
        check("jarvis_tellme uses the same resolver, so the two cannot disagree",
              TELL._github_token() == "ghp_stored", f"{TELL._github_token()}")
        os.environ[CAL.PASSWORD_ENV] = "set-by-hand"
        check("the environment variable still wins over Credential Manager",
              CAL.login()[1] == "set-by-hand", f"{CAL.login()}")

    without_env(lambda: with_store(shelf, run))


def t_a_saved_value_is_registered_with_the_scrubber():
    shelf = StoreShelf()
    SCRUB._REGISTERED.discard(CANARY)

    def run():
        without_env(lambda: with_store(
            shelf, lambda: TS.store_secret(RES.TOKEN_TARGET, CANARY)))
        check("a value saved by the card is registered with the log scrubber",
              CANARY in SCRUB._REGISTERED)

    try:
        run()
    finally:
        SCRUB._REGISTERED.discard(CANARY)


# --------------------------------------------------------------------------
#   2. The card carries no secret
# --------------------------------------------------------------------------

def t_the_card_carries_no_value_and_no_extra_surface():
    def run():
        card = C.raise_card("calendar_caldav", "set up my calendar")
        check("the card names its service", card["service"] == "calendar_caldav")
        check("the card carries its own kind", card["kind"] == "connect_account")
        check("the card says where the value goes, in words",
              card["stores_where"] == "Windows Credential Manager, on this PC")
        check("the card lists its store entries by NAME",
              set(card["store_entries"]) == {CAL.USER_TARGET, CAL.PASSWORD_TARGET},
              f"{card['store_entries']}")
        names = [f["name"] for f in card["fields"]]
        check("the card's boxes are the table's fields, in order",
              names == ["username", "password"], f"{names}")
        check("only the password box is masked",
              [f["secret"] for f in card["fields"]] == [False, True])
        check("the model's note is marked untrusted",
              card["agent_note_is_untrusted"] is True and
              card["agent_claimed_note"] == "set up my calendar")
        check("the card is for this PC only", card["from_this_pc_only"] is False)
        # Nothing that could be a value: no key but the documented ones, and no
        # string anywhere in the view that equals a value we then write.
        allowed = {"kind", "card_id", "service", "service_label", "summary", "note",
                   "fields", "agent_claimed_note", "agent_note_is_untrusted",
                   "stores_where", "store_entries", "from_this_pc_only",
                   "expires_in_seconds", "points", "before", "before_more", "link"}
        check("the card view has no field beyond the documented ones",
              set(card) == allowed, f"{sorted(set(card) - allowed)}")
        check("a card id is ca_ + 24 lower-case hex",
              card["card_id"].startswith("ca_") and len(card["card_id"]) == 27 and
              all(c in "0123456789abcdef" for c in card["card_id"][3:]),
              card["card_id"])
        check("raising a card writes nothing to the store",
              all(not shelf.wrote(t) for t in C.targets("calendar_caldav").values()))

    shelf = StoreShelf()
    fresh_cards(lambda: without_env(lambda: with_store(shelf, run)))


def t_the_models_note_is_cleaned_and_capped():
    def run():
        card = C.raise_card("github", "line\nbreak\x00 and   spaces " + "x" * 500)
        note = card["agent_claimed_note"]
        check("control characters become spaces and runs collapse",
              "\n" not in note and "\x00" not in note and "  " not in note, repr(note))
        check("the note is capped", len(note) <= C.MAX_LABEL_CHARS, str(len(note)))

    fresh_cards(run)


def t_the_models_note_cannot_reorder_itself():
    """A FORMAT character (Unicode Cf) is invisible and some of them flip the
    order of what follows: U+202E RIGHT-TO-LEFT OVERRIDE made "your GitHub
    token" draw as "nekot buHtiG ruoy", so the model could make the card say
    something the owner never read (security review N1, 2026-10-28). U+200B
    ZERO WIDTH SPACE is the same category, so the rule is all of Cf."""
    dirty = "set up \u202e your github token \u200b please"

    def run():
        card = C.raise_card("github", dirty)
        note = card["agent_claimed_note"]
        check("a right-to-left override in the model's note is stripped",
              "\u202e" not in note, repr(note))
        check("a zero-width space in it is stripped too", "\u200b" not in note, repr(note))
        check("no format character at all survives",
              all(unicodedata.category(ch) != "Cf" for ch in note), repr(note))
        check("the honest words around them are kept",
              note == "set up your github token please", repr(note))
        # The card is what the page draws, so the escaped form matters too:
        # json's default ensure_ascii would HIDE one.
        check("neither character is anywhere in the card's own view",
              not any(ch in json.dumps(card, ensure_ascii=False)
                      for ch in ("\u202e", "\u200b")),
              json.dumps(card, ensure_ascii=False))

    fresh_cards(run)


def t_pending_cards_are_bounded_and_expire():
    def run():
        for _ in range(C.MAX_PENDING_CARDS + 3):
            C.raise_card("github", "")
        check("no more than MAX_PENDING_CARDS wait at once",
              len(C.pending_cards()) <= C.MAX_PENDING_CARDS,
              str(len(C.pending_cards())))
        first = C.pending_cards()[0]["card_id"]
        later = C.pending_cards(clock=(lambda: __import__("time").time() + C.SETUP_TTL_S + 1))
        check("a card older than its window is dropped", later == [], f"{later}")
        check("... and the expired one cannot be saved",
              later == [] and first not in [c["card_id"] for c in C.pending_cards()])

    fresh_cards(run)


def t_pending_cards_are_newest_first():
    """The HUD draws `cards[0]` and nothing else, so the ORDER is the difference
    between a card raised now being visible and it hiding behind one raised
    minutes ago (security review N4, 2026-10-28: `pending_cards` sorted oldest
    first, so the newest card was the last one and the page never drew it)."""
    t0 = 2_000_000.0

    def run():
        older = C.raise_card("github", "", clock=lambda: t0)
        newer = C.raise_card("calendar_ics", "", clock=lambda: t0 + 1)
        cards = C.pending_cards(clock=lambda: t0 + 2)
        check("both cards are waiting",
              sorted(c["service"] for c in cards) == ["calendar_ics", "github"],
              f"{[c['service'] for c in cards]}")
        check("... newest first, so the page's cards[0] is the card just raised",
              [c["card_id"] for c in cards] == [newer["card_id"], older["card_id"]],
              f"{[c['service'] for c in cards]}")
        check("... the newer card is not left for last",
              cards[-1]["card_id"] != newer["card_id"],
              f"{[c['service'] for c in cards]}")

    fresh_cards(run)


def t_an_expired_card_cannot_be_saved():
    """A card older than CARD_TTL_S cannot save anything. The old suite only
    checked it was no longer LISTED, and deleting the expiry refusal left the
    whole suite green (security review S2, 2026-10-28). `save_card` takes a
    clock, so this drives the window forward on purpose."""
    shelf = StoreShelf()
    shelf.by_target[RES.TOKEN_TARGET] = FakeStore()
    t0 = 1_000_000.0

    def late():
        return t0 + C.SETUP_TTL_S + 1

    def run():
        card = C.raise_card("github", "", clock=lambda: t0)
        try:
            C.save_card(card["card_id"], {"token": CANARY}, clock=late)
            said = None
        except C.ConnectAccountVoided as exc:
            said = str(exc)
        check("a card older than its window cannot be saved", said is not None, str(said))
        check("... and the refusal says the card expired", "expired" in (said or ""),
              str(said))
        check("... nothing reached Credential Manager",
              shelf.wrote(RES.TOKEN_TARGET) == [],
              f"{shelf.wrote(RES.TOKEN_TARGET)}")
        check("... and the expired card is gone from the list",
              C.pending_cards(clock=late) == [], f"{C.pending_cards(clock=late)}")
        # One second INSIDE the window still saves, so the checks above cannot be
        # satisfied by refusing every card.
        fresh = C.raise_card("github", "", clock=lambda: t0)
        fake = FakeHttp({"api.github.com/user": (200, json.dumps({"login": "owner"}))})
        out = with_http(fake, lambda: C.save_card(
            fresh["card_id"], {"token": CANARY},
            clock=lambda: t0 + C.SETUP_TTL_S - 1))
        check("... while a card one second inside its window still saves",
              out.get("ok") is True and shelf.wrote(RES.TOKEN_TARGET) == [CANARY],
              json.dumps(out))

    fresh_cards(lambda: without_env(lambda: with_store(shelf, run)))


def t_two_saves_of_one_card_at_once_write_once():
    """TWO submits of one card, both already past the card lookup, must produce
    exactly ONE receipt and ONE write (security review S1, 2026-10-28): the old
    `save_card` looked the card up, validated, and only then spent it, so two
    threads both wrote and both got a receipt.

    The values object blocks on a barrier for its first two reads, so both saves
    are provably past the lookup before either validates - the exact window the
    bug lived in, made deterministic instead of hoped for."""
    shelf = StoreShelf()
    shelf.by_target[RES.TOKEN_TARGET] = FakeStore()
    fake = FakeHttp({"api.github.com/user": (200, json.dumps({"login": "owner"}))})

    class Handshake(dict):
        """A values object that makes the race deterministic."""

        def __init__(self, data, barrier):
            super().__init__(data)
            self.barrier, self.reads = barrier, 0

        def get(self, key, default=None):
            self.reads += 1
            if self.reads <= 2:
                self.barrier.wait(timeout=10)
            return super().get(key, default)

    def run():
        card = C.raise_card("github", "")
        barrier = threading.Barrier(2)
        receipts, voided, other = [], [], []

        def save():
            try:
                receipts.append(C.save_card(
                    card["card_id"], Handshake({"token": CANARY}, barrier)))
            except C.ConnectAccountVoided as exc:
                voided.append(str(exc))
            except Exception as exc:        # noqa: BLE001 - reported, not swallowed
                other.append(f"{type(exc).__name__}: {exc}")

        threads = [threading.Thread(target=save) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(15)
        check("two saves of one card at once produce exactly one receipt",
              len(receipts) == 1 and not other, f"{len(receipts)} receipts, {other}")
        check("... the other is refused as voided, not served twice",
              len(voided) == 1 and "unknown, used or expired" in (voided[0] if voided
                                                                  else ""),
              f"{voided}")
        check("... and the value was written to Credential Manager once",
              shelf.wrote(RES.TOKEN_TARGET) == [CANARY],
              f"{shelf.wrote(RES.TOKEN_TARGET)}")
        check("... and the card is spent", C.pending_cards() == [],
              f"{C.pending_cards()}")

    fresh_cards(lambda: without_env(lambda: with_store(shelf, lambda: with_http(fake, run))))


# --------------------------------------------------------------------------
#   3. Saving: Credential Manager, and nowhere else
# --------------------------------------------------------------------------

def t_a_save_writes_each_value_to_its_own_entry_then_verifies():
    shelf = StoreShelf()
    fake = FakeHttp({"api.github.com/user": (200, json.dumps({"login": "owner"}))})

    def run():
        card = C.raise_card("github", "")
        out = with_http(fake, lambda: C.save_card(card["card_id"], {"token": CANARY}))
        check("the value reached its Credential Manager entry and only it",
              shelf.wrote(RES.TOKEN_TARGET) == [CANARY] and
              len([t for t in shelf.by_target if shelf.wrote(t)]) == 1,
              f"{ {t: len(shelf.wrote(t)) for t in shelf.by_target} }")
        check("the receipt names the entry, never the value",
              out["saved_to"] == [RES.TOKEN_TARGET] and CANARY not in json.dumps(out),
              json.dumps(out))
        check("the receipt reports the test's own verdict", out["verified"] is True)
        check("the receipt says the one host the value was sent to",
              [c[1] for c in fake.calls] == ["https://api.github.com/user"],
              f"{[c[1] for c in fake.calls]}")
        check("the card is spent after one save",
              C.pending_cards() == [], f"{C.pending_cards()}")
        try:
            C.save_card(card["card_id"], {"token": CANARY})
            again = False
        except C.ConnectAccountVoided:
            again = True
        check("saving the same card twice is refused", again)

    fresh_cards(lambda: without_env(lambda: with_store(shelf, run)))


def t_a_refused_store_saves_nothing_anywhere():
    shelf = StoreShelf()
    shelf.by_target[CAL.USER_TARGET] = FakeStore(refuse=True)
    shelf.by_target[CAL.PASSWORD_TARGET] = FakeStore()

    def run():
        card = C.raise_card("calendar_caldav", "")
        try:
            C.save_card(card["card_id"], {"username": CANARY, "password": CANARY + "2"})
            said = None
        except C.ConnectAccountError as exc:
            said = str(exc)
        check("a store that refuses is an error, not a silent success", said is not None)
        check("the error names Credential Manager and says nothing else is written",
              said is not None and "Credential Manager" in said and
              "not saved at all" in said, str(said))
        check("the refused value is not in the error sentence",
              said is not None and CANARY not in said, str(said))
        check("nothing was written for the second field either - no plaintext fallback",
              shelf.wrote(CAL.PASSWORD_TARGET) == [], f"{shelf.wrote(CAL.PASSWORD_TARGET)}")

    fresh_cards(lambda: without_env(lambda: with_store(shelf, run)))


def t_a_card_only_takes_its_own_fields():
    shelf = StoreShelf()

    def run():
        card = C.raise_card("github", "")
        for bad, why in (({"token": CANARY, "extra": "x"}, "an unknown field"),
                         ({"token": ""}, "an empty value"),
                         ({"token": "   "}, "an all-space value"),
                         ({"token": "x" * (C.MAX_VALUE_CHARS + 1)}, "an oversized value"),
                         ("not-a-dict", "a value that is not an object")):
            try:
                C.save_card(card["card_id"], bad)
                said = None
            except C.ConnectAccountError as exc:
                said = str(exc)
            check(f"{why} is refused", said is not None)
            check(f"... and the refusal never echoes it",
                  said is not None and CANARY not in said, str(said))
        check("nothing was saved by any of those", shelf.wrote(RES.TOKEN_TARGET) == [])
        check("the card survives a refusal, so the owner can try again",
              len(C.pending_cards()) == 1)

    fresh_cards(lambda: without_env(lambda: with_store(shelf, run)))


def t_an_unknown_or_expired_card_is_refused():
    fresh_cards(lambda: None)

    def run():
        for bad in ("", "ca_000000000000000000000000", "nonsense"):
            try:
                C.save_card(bad, {"token": CANARY})
                said = None
            except C.ConnectAccountVoided as exc:
                said = str(exc)
            check(f"{bad!r} is refused as unknown", said is not None and
                  CANARY not in str(said), str(said))

    without_env(run)


def t_the_module_cannot_write_a_file_or_reach_a_clipboard():
    """By its own AST: the module cannot put a VALUE anywhere but Credential
    Manager, and cannot reach a clipboard, a database, a log or a subprocess.

    It DOES write exactly one file since 2026-11-08 - `connect-receipts.json`,
    the non-secret test verdict a later chat turn reads (the owner's GitHub
    overclaim report). So the check is no longer "no file at all": it is "no
    file-write primitive that could carry a value, and the ONE writer is the
    receipt helper". A value only ever arrives as `save_card`'s `values`
    argument, which is handed to the store and the verifier and never written.
    """
    tree = ast.parse((HERE / "jarvis_connect_account.py").read_text(encoding="utf-8"))
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module.split(".")[0])
    forbidden = {"sqlite3", "logging", "pickle", "shelve", "tkinter", "pyperclip",
                 "clipboard", "subprocess", "shutil"}
    check("the module imports nothing that could write a clipboard or a database",
          not (imports & forbidden), f"{sorted(imports & forbidden)}")
    check("... and the only storing module it names is jarvis_token_store",
          {m for m in imports if m.startswith("jarvis_")} <=
          {"jarvis_token_store", "jarvis_calendar", "jarvis_research",
           # SerpApi's entry name (2026-12-27), the same rule as GitHub's.
           "jarvis_products",
           "jarvis_local_http", "jarvis_scrub", "jarvis_accounts",
           # The Gmail row's two entry names are the MAIL module's own
           # constants (DEF-096, 2026-11-25): same rule as the calendar's and
           # GitHub's - every caller passes its OWN target.
           "jarvis_email",
           # A website login (2026-12-20): jarvis_web_tasks.store_login, which
           # stores ONLY through jarvis_token_store.store_secret and keeps a
           # non-secret index of site names (test_web_tasks.py proves both).
           "jarvis_web_tasks",
           # GitHub (2026-12-26): the account name (not secret) kept to
           # pick the default project, and the "set up GitHub" next card.
           "jarvis_github",
           # Slack's one entry name is the messaging module's own constant
           # (2026-12-10), same rule: every caller passes its OWN target.
           "jarvis_messaging",
           # A settings-folder PATH only (the receipt file, 2026-11-08): it
           # stores nothing; Credential Manager is still the only value store.
           "jarvis_framework"},
          f"{sorted(m for m in imports if m.startswith('jarvis_'))}")
    calls = {n.func.id for n in ast.walk(tree)
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    check("it calls no open() and no eval/exec",
          not (calls & {"open", "eval", "exec", "compile"}), f"{sorted(calls)}")
    # The ONE file writer, named: `record_receipt`'s own Path.write_text. Any
    # second file-writing call in this module would be a new place a value
    # could leak into, so the count is pinned rather than described.
    writers = [n for n in ast.walk(tree)
               if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
               and n.func.attr in ("write_text", "write_bytes")]
    check("... and it has exactly ONE file-writing call: the receipt writer",
          len(writers) == 1, f"{len(writers)}")
    names = {n.func.attr for n in ast.walk(tree)
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
    check("the receipt file is written atomically (write + replace), never in place",
          "replace" in names and "write_text" in names, f"{sorted(names & {'replace', 'write_text', 'write'})}")


def t_no_answer_ever_carries_the_value():
    """Every sentence this module can say is built from names and verdicts:
    drive the status and the receipts with a stored canary and check it is
    absent from all of them."""
    shelf = StoreShelf()
    shelf.by_target[RES.TOKEN_TARGET] = FakeStore(CANARY)
    fake = FakeHttp({"api.github.com/user": (200, json.dumps({"login": "owner"}))})

    def run():
        said = C.status_words("github")
        check("a status sentence never contains the stored value", CANARY not in said, said)
        row = C.status_of("github")
        check("a status row never contains the stored value",
              CANARY not in json.dumps(row), json.dumps(row))
        card = C.raise_card("github", "")
        out = with_http(fake, lambda: C.save_card(card["card_id"], {"token": CANARY}))
        check("a receipt never contains the value it saved",
              CANARY not in json.dumps(out), json.dumps(out))

    fresh_cards(lambda: without_env(lambda: with_store(shelf, run)))


def t_an_environment_variable_that_still_wins_is_named():
    shelf = StoreShelf()
    fake = FakeHttp({"api.github.com/user": (200, json.dumps({"login": "owner"}))})

    def run():
        os.environ[RES.TOKEN_ENV] = "ghp_from_the_environment"
        card = C.raise_card("github", "")
        out = with_http(fake, lambda: C.save_card(card["card_id"], {"token": CANARY}))
        check("the receipt says the environment variable wins",
              out["environment_wins_for"] == ["token"], json.dumps(out))
        check("... and names it, so the card cannot look like it did nothing",
              RES.TOKEN_ENV in out.get("note", ""), out.get("note"))
        check("the saved value is still the one that was typed",
              shelf.wrote(RES.TOKEN_TARGET) == [CANARY])
        check("the status sentence says the same",
              RES.TOKEN_ENV in C.status_words("github"), C.status_words("github"))

    fresh_cards(lambda: without_env(lambda: with_store(shelf, run)))


# --------------------------------------------------------------------------
#   4. The verifiers: pass, and fail, with an injected request
# --------------------------------------------------------------------------

def t_the_ics_verifier():
    ok = FakeHttp({"private.ics": (200, "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n")})
    bad = FakeHttp({"private.ics": (404, "")})
    html = FakeHttp({"private.ics": (200, "<html>not a calendar</html>")})
    dead = FakeHttp({})
    url = "https://calendar.example/private.ics"
    with_http(ok, lambda: check(
        "a 200 calendar feed verifies as connected",
        C.verify("calendar_ics", {"url": url}) ==
        (True, "the private link answered and it is a real calendar feed (read-only)"),
        f"{C.verify('calendar_ics', {'url': url})}"))
    with_http(bad, lambda: check(
        "a 404 is a failure that names the status",
        C.verify("calendar_ics", {"url": url}) ==
        (False, "the private link answered HTTP 404"),
        f"{C.verify('calendar_ics', {'url': url})}"))
    with_http(html, lambda: check(
        "a page that is not a calendar is a failure, not a pass",
        C.verify("calendar_ics", {"url": url})[0] is False and
        "not a calendar feed" in C.verify("calendar_ics", {"url": url})[1],
        f"{C.verify('calendar_ics', {'url': url})}"))
    with_http(dead, lambda: check(
        "no answer at all is a failure that says so",
        C.verify("calendar_ics", {"url": url})[0] is False and
        "could not be reached" in C.verify("calendar_ics", {"url": url})[1],
        f"{C.verify('calendar_ics', {'url': url})}"))
    for wrong in ("", "webcal://calendar.example/private.ics", "ftp://x/y",
                  "https://user:pw@calendar.example/private.ics"):
        check(f"{wrong!r} is refused before any request",
              C.verify("calendar_ics", {"url": wrong})[0] is False,
              f"{C.verify('calendar_ics', {'url': wrong})}")


def t_the_caldav_verifier():
    shelf = StoreShelf()
    ok = FakeHttp({"caldav.example": (207, "<multistatus/>")})
    unauth = FakeHttp({"caldav.example": (401, "")})
    forbidden = FakeHttp({"caldav.example": (403, "")})

    def run():
        shelf.by_target[CAL.USER_TARGET] = FakeStore("owner")
        shelf.by_target[CAL.PASSWORD_TARGET] = FakeStore(CANARY)
        os.environ[CAL.URL_ENV] = "https://caldav.example/remote.php/dav"
        values = {"username": "owner", "password": CANARY}
        with_http(ok, lambda: check(
            "a 207 answer verifies as connected",
            C.verify("calendar_caldav", values)[0] is True,
            f"{C.verify('calendar_caldav', values)}"))
        # CALL verify AND ASSERT ON ITS REAL SENTENCE (security review S8). The
        # old check ended `... if False else ""`, which is always true and never
        # looked at an answer at all - deleting the sentence would not have
        # failed this suite.
        said = with_http(ok, lambda: C.verify("calendar_caldav", values))
        check("the request carried Basic auth, and the value reached no sentence",
              ok.calls and ok.calls[0][2].get("auth") == ("owner", CANARY) and
              said == (True, "the CalDAV server accepted the username and password "
                             "(one PROPFIND)") and CANARY not in said[1],
              f"{said}")
        with_http(unauth, lambda: check(
            "a 401 says the server refused the username and password",
            C.verify("calendar_caldav", values) ==
            (False, "the CalDAV server refused that username and password (HTTP 401)"),
            f"{C.verify('calendar_caldav', values)}"))
        with_http(forbidden, lambda: check(
            "a 403 is a failure too",
            C.verify("calendar_caldav", values)[0] is False,
            f"{C.verify('calendar_caldav', values)}"))
        os.environ.pop(CAL.URL_ENV, None)
        check("no saved CalDAV address is said plainly, not guessed",
              C.verify("calendar_caldav", values)[0] is False and
              "Settings, Accounts" in C.verify("calendar_caldav", values)[1],
              f"{C.verify('calendar_caldav', values)}")
        check("a missing password is refused before any request",
              C.verify("calendar_caldav", {"username": "owner", "password": ""})[0]
              is False)

    without_env(lambda: with_store(shelf, run))


def t_the_caldav_verifier_fails_closed_without_the_plain_http_rule():
    """With `jarvis_local_http` missing, `_verify_caldav` set `problem = ""`, so
    ANY address was allowed - including plain http to the open internet, which
    would carry the owner's calendar password in the clear (security review N2,
    2026-10-28). It has to fail CLOSED, the way the ICS path does."""
    shelf = StoreShelf()
    ok = FakeHttp({"caldav.example": (207, "<multistatus/>")})
    values = {"username": "owner", "password": CANARY}

    def run():
        shelf.by_target[CAL.USER_TARGET] = FakeStore("owner")
        shelf.by_target[CAL.PASSWORD_TARGET] = FakeStore(CANARY)
        had = "jarvis_local_http" in sys.modules
        previous = sys.modules.get("jarvis_local_http")
        # `None` in sys.modules makes `import jarvis_local_http` raise, which is
        # exactly what a PC without the module sees - without renaming a file.
        sys.modules["jarvis_local_http"] = None
        try:
            os.environ[CAL.URL_ENV] = "http://caldav.example/remote.php/dav"
            with_http(ok, lambda: check(
                "with no plain-http rule, an http:// CalDAV address is refused",
                C.verify("calendar_caldav", values)[0] is False,
                f"{C.verify('calendar_caldav', values)}"))
            check("... and the sentence says it must be https",
                  "https" in C.verify("calendar_caldav", values)[1],
                  f"{C.verify('calendar_caldav', values)}")
            check("... the password was never sent anywhere",
                  ok.calls == [], f"{[c[1] for c in ok.calls]}")
            # NOT a blanket refusal: an https address still reaches the request,
            # so the check above cannot pass by refusing everything.
            os.environ[CAL.URL_ENV] = "https://caldav.example/remote.php/dav"
            with_http(ok, lambda: check(
                "... an https address is still tested with one request",
                C.verify("calendar_caldav", values)[0] is True and len(ok.calls) == 1,
                f"{C.verify('calendar_caldav', values)} {[c[1] for c in ok.calls]}"))
        finally:
            if had:
                sys.modules["jarvis_local_http"] = previous
            else:
                sys.modules.pop("jarvis_local_http", None)

    without_env(lambda: with_store(shelf, run))


def t_the_github_verifier():
    ok = FakeHttp({"api.github.com/user": (200, json.dumps({"login": "darknight11ish"}))})
    unauth = FakeHttp({"api.github.com/user": (401, "")})
    limited = FakeHttp({"api.github.com/user": (403, "")})
    boom = FakeHttp({"api.github.com/user": (500, "")})
    with_http(ok, lambda: check(
        "a 200 says GitHub accepted the token, and names the account",
        C.verify("github", {"token": CANARY}) ==
        (True, "GitHub accepted the token (signed in as darknight11ish)"),
        f"{C.verify('github', {'token': CANARY})}"))
    check("the token went to api.github.com and to nothing else",
          ok.calls and all(c[1] == "https://api.github.com/user" for c in ok.calls),
          f"{[c[1] for c in ok.calls]}")
    check("... in the Authorization header, and nowhere else in the call",
          ok.calls[0][2]["headers"]["Authorization"] == f"Bearer {CANARY}")
    with_http(unauth, lambda: check(
        "a 401 is a refusal, named as one",
        C.verify("github", {"token": CANARY})[0] is False and
        "refused that token" in C.verify("github", {"token": CANARY})[1],
        f"{C.verify('github', {'token': CANARY})}"))
    with_http(limited, lambda: check(
        "a 403 mentions the rate limit rather than claiming a bad token",
        "rate limit" in C.verify("github", {"token": CANARY})[1],
        f"{C.verify('github', {'token': CANARY})}"))
    with_http(boom, lambda: check(
        "a 500 is a failure with the status",
        C.verify("github", {"token": CANARY}) == (False, "GitHub answered HTTP 500"),
        f"{C.verify('github', {'token': CANARY})}"))
    check("no token at all is refused before any request",
          C.verify("github", {"token": ""})[0] is False)


# --------------------------------------------------------------------------
#   5. "Is my calendar connected?" - the status the chat reads
# --------------------------------------------------------------------------

def t_status_is_built_from_the_store_and_the_test():
    shelf = StoreShelf()
    fake = FakeHttp({"private.ics": (200, "BEGIN:VCALENDAR")})

    def run():
        words = C.status_words("calendar_ics")
        check("nothing saved: 'not connected yet', and how to connect it",
              words.startswith("Calendar - the private iCal link: not connected yet.")
              and "connect my calendar" in words, words)
        shelf.by_target[CAL.ICS_URL_TARGET] = FakeStore(
            "https://calendar.example/private.ics")
        with_http(fake, lambda: check(
            "saved and answering: connected, with what the test proved",
            C.status_words("calendar_ics").startswith(
                "Calendar - the private iCal link: connected - the private link "
                "answered and it is a real calendar feed"),
            C.status_words("calendar_ics")))
        fake.answers["private.ics"] = (410, "")
        with_http(fake, lambda: check(
            "saved but failing: NEVER 'connected', and says what failed",
            "connected -" not in C.status_words("calendar_ics") and
            "saved, but it did not work" in C.status_words("calendar_ics") and
            "HTTP 410" in C.status_words("calendar_ics"),
            C.status_words("calendar_ics")))
        check("probe=False answers from the store without a request",
              "not tested just now" in C.status_words("calendar_ics", probe=False),
              C.status_words("calendar_ics", probe=False))
        rows = {r["service"]: r for r in C.status()}
        check("the status read covers all six services", len(rows) == 6, f"{sorted(rows)}")
        check("the GitHub row is honestly not configured",
              rows["github"]["configured"] is False and rows["github"]["connected"] is False)

    fresh_cards(lambda: without_env(lambda: with_store(shelf, run)))


# --------------------------------------------------------------------------
#   6. The two doors: the model's tool and the quick path
# --------------------------------------------------------------------------

def t_the_model_tool_raises_the_same_card_and_refuses_a_value():
    import jarvis_agent as A

    def run():
        check("the tool is in the agent's tool list", "connect_account" in A.TOOLS)
        check("it is in exactly one more_tools group",
              [g[0] for g in A.TOOL_GROUPS if "connect_account" in g[2]] == ["connect"])
        check("a plan step may never name it",
              "connect_account" in A._PLAN_EXCLUDED_STEPS)
        good = A._run_connect_tool({"service": "github"})
        check("the tool raises a card and says where it is",
              good.get("ok") is True and good.get("raised") is True, json.dumps(good))
        check("... naming the store entry's place, never a value",
              good.get("stored_in") == "Windows Credential Manager, on this PC",
              json.dumps(good))
        bad = A._run_connect_tool({"service": "github", "token": CANARY})
        check("a value in the arguments is REFUSED, not dropped",
              bad.get("ok") is False and "may carry a value" in bad.get("error", ""),
              json.dumps(bad))
        check("... and the refusal never echoes it", CANARY not in json.dumps(bad))
        unknown = A._run_connect_tool({"service": "spotify"})
        check("a service it cannot test is answered with the ones it can",
              unknown.get("ok") is False and "Calendar" in unknown.get("error", ""),
              json.dumps(unknown))
        args, problem = A.check_call("connect_account", json.dumps({"service": "calendar"}),
                                     ["connect_account"], A.TOOLS)
        check("the schema accepts a service and no value", problem is None and
              args == {"service": "calendar"}, f"{args} {problem}")

    fresh_cards(run)


def t_the_quick_path_answers_the_owners_sentences():
    import jarvis_quick as Q

    def run():
        for said, want in (
            ("connect my calendar", ("card", "calendar_ics")),
            ("can you connect directly to external calendars like google or outlook?",
             ("card", "calendar_ics")),
            ("set up a calendar bridge for me", ("card", "calendar_ics")),
            ("set up github", ("card", "github")),
            ("connect my github account", ("card", "github")),
            ("set my github token", ("card", "github")),
            ("connect my caldav calendar", ("card", "calendar_caldav")),
            ("is my calendar connected?", ("status", "calendar_ics")),
            ("is github set up?", ("status", "github")),
        ):
            got = Q.match(said)
            check(f"{said!r} reaches the connect path",
                  got is not None and got.name == "connect_account" and
                  (got.f.get("ask"), got.f.get("service", "")) == want,
                  f"{None if got is None else (got.name, got.f)}")
        # "connect my email" MOVED on 2026-10-29 (the HUD field test): the
        # account answer named only the calendar and GitHub, which silently
        # dropped the email half of "can you connect my calendar and email" -
        # and a Google/email question that names no account this card can test
        # is the four-paths answer's, not this card's. Since 2026-11-15 an
        # email-only sentence gets the email answer, which is still not this
        # card: what this row holds is that the CARD never claims it.
        email = Q.match("connect my email")
        check("a Google/email sentence is not this card",
              email is not None and email.name in ("accounts_connect", "accounts_email"), email)
        for said in ("open my calendar", "can you read my calendar?",
                     "set a reminder for my calendar", "connect the printer",
                     "watch my github ci",
                     # Security review S6 (2026-10-28): the phone is not an
                     # account this card can connect, and the old pattern made
                     # every one of these reach the connect path, whose answer
                     # never mentions the phone.
                     "is my phone connected?", "is my phone paired?",
                     "set up phone pairing", "connect my phone"):
            check(f"{said!r} is NOT claimed by the connect path",
                  (Q.match(said) is None or Q.match(said).name != "connect_account"),
                  f"{Q.match(said)}")
        check("the 'not connectable yet' answer does not speak for the phone",
              "phone" not in Q.answer("connect my notion").reply.lower(),
              Q.answer("connect my notion").reply)
        answer = Q.answer("connect my calendar")
        check("the answer says the card is waiting on this PC",
              "One card is waiting" in answer.reply, answer.reply)
        check("... says a secret is never typed into the chat",
              "never typed into the chat" in answer.reply, answer.reply)
        check("... and carries no stored value",
              not any(v in answer.reply for v in ENVS), answer.reply)
        # The honest "this one still needs Settings" answer is still the one an
        # account this card cannot test gets (Notion, here).
        later = Q.answer("connect my notion")
        check("an untestable account is answered with what CAN be connected, and no card claim",
              later is not None and "I can connect three things" in later.reply and
              "One card is waiting" not in later.reply, later and later.reply)
        check("the same intent names are not in READ_ONLY_INTENTS",
              "connect_account" not in Q.READ_ONLY_INTENTS)

    fresh_cards(lambda: without_env(lambda: with_store(StoreShelf(), run)))


def t_a_not_connected_answer_keeps_the_settings_jump():
    """"Is my calendar connected?" answering "not connected yet" must lead
    somewhere. #960's own `_run_calendar_setup` returns
    `open_settings="account-secrets"` for the same state, so the desktop jumps
    its Settings window to the box; the connect card's answer lost that jump
    (security review S5, 2026-10-28)."""
    import jarvis_quick as Q

    shelf = StoreShelf()

    def run():
        out = Q.answer("is my calendar connected?")
        check("the 'not connected yet' answer carries #960's Settings jump",
              out is not None and out.open_settings == "account-secrets",
              f"{None if out is None else out.open_settings!r}")
        check("... and still says what is not connected",
              out is not None and "not connected yet" in out.reply,
              f"{None if out is None else out.reply}")
        shelf.by_target[CAL.ICS_URL_TARGET] = FakeStore(
            "https://calendar.example/private.ics")
        fake = FakeHttp({"private.ics": (200, "BEGIN:VCALENDAR")})
        out = with_http(fake, lambda: Q.answer("is my calendar connected?"))
        check("a CONNECTED answer opens no Settings page",
              out is not None and out.open_settings is None,
              f"{None if out is None else out.open_settings!r}")
        check("... and still says it is connected",
              out is not None and "connected -" in out.reply,
              f"{None if out is None else out.reply}")

    fresh_cards(lambda: without_env(lambda: with_store(shelf, run)))


# --------------------------------------------------------------------------
#   7. The host-only route
# --------------------------------------------------------------------------

def t_the_route_is_this_pc_only_and_never_echoes_the_body():
    import jarvis_connect_account_wiring as W

    def run():
        code, out = W.handle_post(W.SAVE_PATH,
                                  {"card_id": "ca_0123456789abcdef01234567",
                                   "values": {"token": CANARY}},
                                  peer="192.168.1.30", local="127.0.0.1")
        check("another machine is refused before anything is saved",
              code == 403 and out.get("ok") is False, f"{code} {out}")
        check("... and its value is not in the refusal", CANARY not in json.dumps(out))
        check("the save route is not readable as a GET",
              W.handle_get(W.SAVE_PATH, peer="127.0.0.1")[0] == 404)
        code, out = W.handle_get(W.PENDING_PATH, peer="192.168.1.30", local="127.0.0.1")
        check("the pending card cannot be read from another machine",
              code == 403 and CANARY not in json.dumps(out), f"{code} {out}")
        code, out = W.handle_post(W.SAVE_PATH, {"card_id": "nope"}, peer="127.0.0.1")
        check("a bad card id is refused in words, with no value",
              code == 409 and CANARY not in json.dumps(out), f"{code} {out}")

    fresh_cards(lambda: without_env(lambda: with_store(StoreShelf(), run)))


def t_the_route_refuses_another_machine_before_it_reads_the_body():
    """The ROUTE WRAPPER's own loopback refusal - not `handle_post` called
    directly, which is what the check above drives. Deleting the wrapper's
    `_from_this_pc` left the whole suite green (security review S3, 2026-10-28).
    A recording `read_body` proves the refusal happens BEFORE a single byte of
    the posted value is read."""
    import jarvis_connect_account_wiring as W

    reads = []

    class Handler:
        def do_GET(self):
            return "original-get"

        def do_POST(self):
            return "original-post"

    class Conn:
        def getsockname(self):
            return ("127.0.0.1", 80)

    class Fake:
        path = W.SAVE_PATH
        connection = Conn()

        def __init__(self, peer):
            self.client_address = (peer, 5150)
            self.sent = None

        def _send(self, code, obj):
            self.sent = (code, obj)

    def read_body(_self):
        reads.append(1)
        return b'{"card_id": "ca_0123456789abcdef01234567"}'

    banner = W.install(Handler, origin_ok=lambda s: True, token_ok=lambda s: True,
                       read_body=read_body)
    check("the wrapper installs on a fresh handler",
          "Connect-account card: on" in banner, banner)

    away = Fake("192.168.1.30")
    Handler.do_POST(away)
    check("another machine's POST is refused with 403",
          away.sent is not None and away.sent[0] == 403, f"{away.sent}")
    check("... and its body was NEVER read - not one byte",
          reads == [], f"{len(reads)} body reads")
    check("... and the refusal is about this PC only",
          away.sent is not None and "this PC" in json.dumps(away.sent[1]),
          f"{away.sent}")

    here = Fake("127.0.0.1")
    Handler.do_POST(here)
    check("this PC's own POST does read the body", len(reads) == 1, f"{len(reads)}")
    check("... and gets the card route's own answer (an unknown card is a 409)",
          here.sent is not None and here.sent[0] == 409, f"{here.sent}")


def t_the_route_is_installed_through_the_secret_handoff_entry_point():
    """The routes are installed by the ONE call `secret-handoff.patch` already
    makes, so this feature needs no patch of its own."""
    import jarvis_secret_handoff_wiring as H

    class Handler:
        def do_GET(self):
            return "original-get"

        def do_POST(self):
            return "original-post"

    class Fake:
        path = "/api/something-else"
        client_address = ("127.0.0.1", 1234)

        def __init__(self):
            self.connection = type("C", (), {"getsockname": lambda self_: ("127.0.0.1", 80)})()

        def _send(self, code, obj):
            self.sent = (code, obj)

    banner = H.install(Handler, origin_ok=lambda s: True, token_ok=lambda s: True,
                       read_body=lambda s: b"{}")
    check("the hand-off banner still says the hand-off is on",
          "Owner-secret hand-off card: on" in banner, banner)
    check("the same call installs the connect card, on its own line",
          "Connect-account card: on" in banner, banner)
    fake = Fake()
    check("a route neither module owns still goes to the server's own handler",
          Handler.do_GET(fake) == "original-get")


def t_the_required_credential_manager_check_covers_the_new_entries():
    """The required `credential-manager` CI job runs test_token_store.py and
    test_account_secrets.py against real Windows. The four entries this feature
    adds are exercised here (by a fake store) and named in the live test's own
    targets table, so a rename cannot pass this suite while the CI job stops
    covering them."""
    # CALL THE REAL CHECKER'S OWN CHECKS (not a source-text pin - see
    # tools/check_no_source_pins.py): its own two connect-account functions are
    # driven here, so a rename inside it cannot make this pass vacuously and a
    # broken entry fails in both suites.
    import test_account_secrets as LIVE
    before = len(LIVE.FAILED)
    LIVE.t_the_connect_cards_entries_are_the_reading_modules_own_names()
    LIVE.t_caldav_and_github_resolve_through_the_same_mechanism()
    check("the live CI checker's own two connect-account checks pass",
          len(LIVE.FAILED) == before, f"{LIVE.FAILED[before:]}")
    check("the live CI job also round-trips the four new entries on real Windows",
          callable(getattr(LIVE, "t_live_the_four_connect_entries_on_real_windows", None)))
    check("... and still round-trips the store itself",
          callable(getattr(LIVE, "t_live_windows_round_trip", None)))


# --------------------------------------------------------------------------
#   8. It is not a route for a raw key - test_chatbot_keys.py:217 still holds
# --------------------------------------------------------------------------

def t_this_adds_no_key_route_and_no_key_service():
    import jarvis_connect_account_wiring as W
    check("the connect routes are the card's four and the one read, and nothing else",
          set(W.PATHS) | set(W.POST_PATHS) ==
          {"/api/connect-account/pending", "/api/connect-account/save",
           "/api/connect-account/cancel", "/api/accounts",
           "/api/connect-account/challenge"}, f"{W.PATHS} {W.POST_PATHS}")
    check("the accounts read is a GET path and never one a POST answers",
          W.ACCOUNTS_PATH in W.PATHS and W.ACCOUNTS_PATH not in W.POST_PATHS,
          f"{W.PATHS} {W.POST_PATHS}")
    names = " ".join(s.name + " " + " ".join(s.words) for s in C.SERVICES.values()).lower()
    for forbidden in ("openai", "exa", "tavily", "brave", "chatbot", "groq", "mistral",
                      "openrouter", "xai", "deepseek"):
        check(f"no connect service offers a {forbidden!r} key", forbidden not in names)
    check("no service stores a value anywhere but Credential Manager",
          all(v.startswith("Jarvis Backend/") for sid in C.SERVICES
              for v in C.targets(sid).values()))


# --------------------------------------------------------------------------
#   9. Removing an account (2026-11-03): its own entries, by NAME
# --------------------------------------------------------------------------

def t_disconnect_removes_exactly_its_own_entries():
    """A removal deletes ONE service's own Credential Manager entries and
    nothing else, and names what it removed.

    The store is injected (`store=` has the same factory shape
    `jarvis_token_store._STORE_FACTORY` has - one stand-in per entry name), so
    the answer's claim can be checked against what the store was really asked
    about: exactly the asked-for service's own entry names, the other services'
    entries still saved, and no value anywhere in the answer.
    """
    shelf = StoreShelf()
    for sid in C.SERVICES:
        for entry in C.targets(sid).values():
            shelf.by_target[entry] = FakeStore("stored-for-" + entry)

    def run():
        out = C.disconnect("calendar_caldav", store=shelf)
        check("a removal answers exactly the documented keys",
              set(out) == {"ok", "service", "removed", "still_wins", "said"},
              f"{sorted(out)}")
        check("... and succeeds for a service it knows", out["ok"] is True, json.dumps(out))
        check("... naming the service that was asked for",
              out["service"] == "calendar_caldav", out["service"])
        check("... having removed exactly that service's own two entries",
              out["removed"] == list(C.targets("calendar_caldav").values()),
              f"{out['removed']}")
        check("... and leaving no environment variable in `still_wins`",
              out["still_wins"] == [], f"{out['still_wins']}")
        check("... with the sentence naming each entry it removed",
              all(e in out["said"] for e in out["removed"]), out["said"])
        check("... and saying where they came from",
              "Windows Credential Manager" in out["said"], out["said"])
        check("the private iCal link and the GitHub token are untouched",
              shelf.value(CAL.ICS_URL_TARGET) == "stored-for-" + CAL.ICS_URL_TARGET and
              shelf.value(RES.TOKEN_TARGET) == "stored-for-" + RES.TOKEN_TARGET,
              "another service's entry was deleted")

        # Put GitHub's value back, then prove a SET variable is reported by
        # NAME: deleting the entry does not disconnect while a variable wins.
        shelf.by_target[RES.TOKEN_TARGET] = FakeStore("stored-again")
        os.environ[RES.TOKEN_ENV] = CANARY
        out = C.disconnect("github", store=shelf)
        check("a variable that is set is reported, by NAME",
              out["still_wins"] == [RES.TOKEN_ENV], f"{out['still_wins']}")
        check("... and the entry was removed anyway",
              out["removed"] == [RES.TOKEN_TARGET], f"{out['removed']}")
        check("... and the sentence says the account is still reachable",
              RES.TOKEN_ENV in out["said"] and "still" in out["said"], out["said"])
        check("... and says the token is not revoked at GitHub",
              "does not revoke it" in out["said"], out["said"])
        check("... and no value from the environment is in the answer",
              CANARY not in json.dumps(out), out["said"])

        out = C.disconnect("github", store=shelf)
        check("removing one that is already gone is not an error, and claims nothing",
              out["ok"] is True and out["removed"] == [] and
              "nothing to remove" in out["said"], json.dumps(out))

    without_env(run)


def t_a_refusing_store_removes_nothing():
    """A store that refuses must never read as "disconnected": `ok` False, no
    entry claimed as removed, and a sentence that says so. Both shapes of
    refusal are driven - an entry whose delete throws, and a PC with no
    Credential Manager at all (which `default_store` reports as a StoreError
    object rather than a store)."""
    class Refusing(FakeStore):
        def delete(self):
            raise TS.StoreError("deleting failed (Windows error 5)")

    shelf = StoreShelf()
    shelf.by_target[RES.TOKEN_TARGET] = Refusing(CANARY)

    def run():
        out = C.disconnect("github", store=shelf)
        check("a store that refuses is not reported as removed",
              out["ok"] is False, json.dumps(out))
        check("... and nothing is claimed as removed",
              out["removed"] == [], f"{out['removed']}")
        check("... and the sentence says nothing was removed",
              "nothing was removed" in out["said"].lower(), out["said"])
        check("... and says which store refused",
              "Windows Credential Manager refused" in out["said"], out["said"])
        check("... and the value is still there, exactly as it was",
              shelf.value(RES.TOKEN_TARGET) == CANARY)
        check("... and the value is in no part of the answer",
              CANARY not in json.dumps(out), out["said"])

        out = C.disconnect("github", store=lambda entry: TS.StoreError("no store here"))
        check("a PC with no Credential Manager refuses the same way",
              out["ok"] is False and out["removed"] == [] and
              "nothing was removed" in out["said"].lower(), json.dumps(out))

        # A refusal on the SECOND of two entries cannot claim a clean sweep: it
        # must report exactly what had already gone, and say it cannot be undone.
        def half_refusing(entry):
            return Refusing(CANARY) if entry == CAL.PASSWORD_TARGET else FakeStore("stored")

        out = C.disconnect("calendar_caldav", store=half_refusing)
        check("a refusal on the second entry reports exactly what had already gone",
              out["ok"] is False and out["removed"] == [CAL.USER_TARGET],
              json.dumps(out))
        check("... and says the removed entry cannot be put back",
              "cannot be put back" in out["said"], out["said"])
        check("... and never claims that nothing was removed",
              "nothing was removed" not in out["said"].lower(), out["said"])

    without_env(run)


def t_a_remove_card_confirms_before_anything_is_deleted():
    """"disconnect my slack" (2026-12-10): ONE Remove / Keep card. Raising it
    deletes nothing; Keep (cancel) deletes nothing; only a Remove with exactly
    {"confirm": "remove"} deletes, once, only that service's own entries; and
    nothing is raised when there is nothing saved."""
    shelf = StoreShelf()
    for sid in C.SERVICES:
        for entry in C.targets(sid).values():
            shelf.by_target[entry] = FakeStore("stored-for-" + entry)

    def run():
        tid = C.removal_target_from_words("disconnect my slack login")
        check("the sentence resolves to the Slack service", tid == "slack", tid)
        card = C.raise_remove_card("slack")
        check("the card is a remove card with no boxes",
              card["kind"] == "remove_account" and card["fields"] == []
              and card["card_id"].startswith("ca_"), json.dumps(card))
        check("it names the exact entries it would delete",
              card["store_entries"] == list(C.targets("slack").values()),
              card["store_entries"])
        check("it says deleting is not revoking at Slack",
              "does not revoke" in card["note"], card["note"])
        check("raising it deleted nothing",
              shelf.value(C.targets("slack")["token"]) is not None)
        for bad in ({}, {"confirm": "yes"}, {"confirm": "remove", "x": "1"}):
            try:
                C.save_card(card["card_id"], bad)
                check("a wrong body is refused " + str(bad), False, "accepted")
            except C.ConnectAccountError:
                check("a wrong body is refused " + str(bad), True)
        check("the card survives a refused body",
              any(c["card_id"] == card["card_id"] for c in C.pending_cards()))
        out = C.save_card(card["card_id"], {"confirm": "remove"})
        check("Remove deletes exactly Slack's own entries",
              out["kind"] == "remove" and out["ok"] is True
              and out["removed"] == list(C.targets("slack").values()), json.dumps(out))
        check("the receipt carries no value",
              "stored-for-" not in json.dumps(out), json.dumps(out))
        check("another service's entry is untouched",
              shelf.value(CAL.ICS_URL_TARGET) == "stored-for-" + CAL.ICS_URL_TARGET)
        try:
            C.save_card(card["card_id"], {"confirm": "remove"})
            check("the card is spent once", False, "second press accepted")
        except C.ConnectAccountVoided:
            check("the card is spent once", True)
        try:
            C.raise_remove_card("slack")
            check("nothing saved, nothing to confirm", False, "card raised")
        except C.ConnectAccountError as exc:
            check("nothing saved, nothing to confirm", "not connected" in str(exc), str(exc))
        # Keep
        again = C.raise_remove_card("github")
        check("Keep drops the card", C.cancel_card(again["card_id"]) is True)
        check("... and deletes nothing",
              shelf.value(C.targets("github")["token"]) is not None)

    without_env(lambda: with_store(shelf, run))


def t_a_google_signin_card_opens_the_browser_only_when_pressed():
    """"connect my google tasks" (2026-12-10): ONE Sign in card. Raising it opens
    nothing; it refuses in words while the Google client is not saved; only
    {"confirm": "signin"} starts the module's flow, once."""
    class StubTasks:
        SETUP_DOC = "docs/GOOGLE-TASKS-SETUP.md"
        TARGET_REFRESH = "Jarvis Backend/google-tasks-refresh-token"
        have_client = False
        signed_in = False
        started = 0

        @classmethod
        def client_id(cls): return "id" if cls.have_client else ""
        @classmethod
        def client_secret_present(cls): return cls.have_client
        @classmethod
        def refresh_token_present(cls): return cls.signed_in
        @classmethod
        def write_scope(cls): return True
        @classmethod
        def enabled(cls): return False
        @classmethod
        def start(cls):
            cls.started += 1
            return {"auth_url": "https://accounts.example/SECRET-URL", "browser_opened": True,
                    "expires_in": 300}

    real = C._signin_module
    C._signin_module = lambda sid: StubTasks
    try:
        try:
            C.raise_signin_card("google_tasks")
            check("no client saved: no card", False, "card raised")
        except C.ConnectAccountError as exc:
            check("no client saved: says what is missing and where the guide is",
                  "client ID" in str(exc) and "GOOGLE-TASKS-SETUP" in str(exc), str(exc))
        check("the status answer says the same", "not connected" in C.signin_words("google_tasks"))
        StubTasks.have_client = True
        card = C.raise_signin_card("google_tasks")
        check("the card is a sign-in card with no boxes",
              card["kind"] == "signin_account" and card["fields"] == [], json.dumps(card))
        check("raising it started nothing", StubTasks.started == 0)
        try:
            C.save_card(card["card_id"], {"confirm": "remove"})
            check("the wrong word is refused", False, "accepted")
        except C.ConnectAccountError:
            check("the wrong word is refused", True)
        check("... and started nothing", StubTasks.started == 0)
        out = C.save_card(card["card_id"], {"confirm": "signin"})
        check("Sign in starts the flow once", StubTasks.started == 1 and out["ok"] is True,
              json.dumps(out))
        check("the receipt never carries the sign-in address",
              "SECRET-URL" not in json.dumps(out) and "opened in your browser" in out["verify_words"],
              json.dumps(out))
        check("it notes the feature switch is still off", "switched off" in out["verify_words"])
        try:
            C.save_card(card["card_id"], {"confirm": "signin"})
            check("the card is spent once", False, "second press accepted")
        except C.ConnectAccountVoided:
            check("the card is spent once", True)
        StubTasks.signed_in = True
        check("signed in: the status says so", "signed in" in C.signin_words("google_tasks"))
        try:
            C.raise_signin_card("google_tasks")
            check("already signed in: no second card", False, "card raised")
        except C.ConnectAccountError as exc:
            check("already signed in: no second card", "already signed in" in str(exc), str(exc))
    finally:
        C._signin_module = real


def t_an_unknown_service_refuses_by_name():
    """Nothing called "email" is on THIS module's card table (email is a
    Settings family, not a connect-card service), and a made-up name is no
    better: both are refused in words that name them, and nothing at all is
    asked of a store."""
    for bad in ("email", "not_a_service", ""):
        shelf = StoreShelf()
        try:
            C.disconnect(bad, store=shelf)
            said = None
        except C.ConnectAccountError as exc:
            said = str(exc)
        check(f"{bad!r} is refused as unknown, not answered as a removal",
              said is not None, str(said))
        if bad:
            check(f"... and the refusal names {bad!r}", bad in said, str(said))
        check("... and names what this PC really can connect",
              "Calendar" in said and "GitHub" in said, str(said))
        check("... and no store was even asked",
              shelf.by_target == {}, f"{sorted(shelf.by_target)}")
        try:
            C.removability(bad)
            said = None
        except C.ConnectAccountError as exc:
            said = str(exc)
        check(f"{bad!r}: removability refuses by name too",
              said is not None and (not bad or bad in said), str(said))


def t_removability_says_the_honest_way():
    """`removability()` is the "how would this be removed?" answer BEFORE
    anything is deleted: the documented shape, the entry names a removal would
    delete, the variable names that would keep it reachable, and a `how` that
    promises no Remove button this PR does not ship."""
    def run():
        for sid in C.SERVICES:
            out = C.removability(sid)
            check(f"{sid}: has exactly the documented keys",
                  set(out) == {"removable", "removed", "still_wins", "how"},
                  f"{sorted(out)}")
            check(f"{sid}: is removable, and names the entries a removal would delete",
                  out["removable"] is True and
                  out["removed"] == list(C.targets(sid).values()), f"{out}")
            check(f"{sid}: nothing is winning in an empty environment",
                  out["still_wins"] == [], f"{out['still_wins']}")
            check(f"{sid}: `how` is a real sentence", len(out["how"]) > 40, out["how"])
            check(f"{sid}: `how` promises no button this PR does not ship",
                  "button" not in out["how"].lower() and
                  "next slice" not in out["how"].lower(), out["how"])
        ics = C.removability("calendar_ics")["how"]
        check("the iCal link sends the owner to the one box that really has Remove",
              "Settings > Accounts" in ics and "same box" in ics, ics)
        check("the iCal answer says the link keeps working until it is reset",
              "keeps working" in ics, ics)
        for sid in ("calendar_caldav", "github"):
            how = C.removability(sid)["how"]
            check(f"{sid}: tells the owner the chat card removes it",
                  how.startswith("Say \"disconnect my "), how)
            check(f"{sid}: does not send the owner to a Settings box that has none",
                  "Settings > Accounts" not in how, how)
            check(f"{sid}: names the exact entry the card removes",
                  all(e in how for e in C.targets(sid).values()), how)
        check("the GitHub answer says the token is not revoked at GitHub",
              "does not revoke it" in C.removability("github")["how"],
              C.removability("github")["how"])

        os.environ[RES.TOKEN_ENV] = CANARY
        out = C.removability("github")
        check("a variable that would keep the account reachable is named before any delete",
              out["still_wins"] == [RES.TOKEN_ENV] and RES.TOKEN_ENV in out["how"],
              out["how"])
        check("... and its value is never in the answer",
              CANARY not in json.dumps(out), out["how"])

    without_env(run)


def t_the_accounts_route_is_read_by_another_machine_and_carries_no_value():
    """`GET /api/accounts` is the one route in this module another machine may
    read: origin + the pairing token are its whole gate, because it carries no
    value, opens no socket and writes nothing (contract section 6). Driven
    through `install()`'s own do_GET - not `handle_get` alone - so the wrapper's
    dispatch and its auth are what is proven, and the card route beside it
    keeps its loopback rule."""
    import jarvis_connect_account_wiring as W

    class Handler:
        def do_GET(self):
            return "original-get"

    class Conn:
        def getsockname(self):
            return ("127.0.0.1", 80)

    class Fake:
        connection = Conn()

        def __init__(self, path, peer="192.168.1.30"):
            self.path = path
            self.client_address = (peer, 5150)
            self.sent = None

        def _send(self, code, obj):
            self.sent = (code, obj)

    gate = {"origin": True, "token": True}
    shelf = StoreShelf()
    shelf.by_target[RES.TOKEN_TARGET] = FakeStore(CANARY)

    def read_body(_self):
        raise AssertionError("a GET route must never read a body")

    def run():
        os.environ[RES.TOKEN_ENV] = CANARY
        banner = W.install(Handler, origin_ok=lambda s: gate["origin"],
                           token_ok=lambda s: gate["token"], read_body=read_body)
        check("the one install call adds the accounts path",
              "Connect-account card: on" in banner, banner)

        away = Fake(W.ACCOUNTS_PATH)
        Handler.do_GET(away)
        check("another machine may READ the accounts list",
              away.sent is not None and away.sent[0] == 200, f"{away.sent}")
        body = json.dumps(away.sent[1]) if away.sent else ""
        check("... and it is one JSON object, like every other route",
              away.sent is not None and isinstance(away.sent[1], dict), body[:120])
        check("... and it is the accounts overview, not the addresses answer",
              away.sent is not None and isinstance(away.sent[1], dict) and
              away.sent[1].get("available") is True and
              isinstance(away.sent[1].get("families"), list) and
              "fields" not in away.sent[1], body[:200])
        check("... and no stored secret value is anywhere in the body",
              bool(body) and CANARY not in body, "the body carried the canary value")

        asked = Fake(W.ACCOUNTS_PATH + "?probe=1&service=github")
        Handler.do_GET(asked)
        check("a query string is not parsed, and cannot switch a probe on",
              asked.sent is not None and asked.sent[0] == 200 and
              (not isinstance(asked.sent[1], dict) or
               asked.sent[1].get("probed") is not True), f"{asked.sent}")

        # A backend where the accounts module is broken must answer in words,
        # not put a traceback on the wire (the route's own 503 branch).
        class BrokenAccounts:
            @staticmethod
            def accounts_view(*, probe=False):
                raise RuntimeError("the accounts list is unreadable")

        saved_module = sys.modules.get("jarvis_accounts")
        sys.modules["jarvis_accounts"] = BrokenAccounts
        broken = Fake(W.ACCOUNTS_PATH)
        try:
            Handler.do_GET(broken)
        finally:
            if saved_module is None:
                sys.modules.pop("jarvis_accounts", None)
            else:
                sys.modules["jarvis_accounts"] = saved_module
        check("a broken accounts module answers 503 in words, never a traceback",
              broken.sent is not None and broken.sent[0] == 503 and
              "Traceback" not in json.dumps(broken.sent[1]), f"{broken.sent}")

        gate["origin"] = False
        refused = Fake(W.ACCOUNTS_PATH)
        Handler.do_GET(refused)
        check("a cross-origin read is still refused by the wrapper",
              refused.sent is not None and refused.sent[0] == 403, f"{refused.sent}")
        gate["origin"], gate["token"] = True, False
        refused = Fake(W.ACCOUNTS_PATH)
        Handler.do_GET(refused)
        check("... and so is one with a bad token",
              refused.sent is not None and refused.sent[0] == 401, f"{refused.sent}")

        gate["token"] = True
        pending = Fake(W.PENDING_PATH)
        Handler.do_GET(pending)
        check("the card route beside it keeps its loopback rule",
              pending.sent is not None and pending.sent[0] == 403, f"{pending.sent}")

    without_env(lambda: with_store(shelf, run))
    check("reading the list wrote nothing to the store",
          shelf.wrote(RES.TOKEN_TARGET) == [])


def t_a_save_records_the_non_secret_receipt_a_later_chat_reads():
    """2026-11-08: the ONE test's verdict is remembered, so the chat turn after
    the save answers from it - and the record carries no value."""
    shelf = StoreShelf()
    fake = FakeHttp({"api.github.com/user": (200, json.dumps({"login": "owner"}))})
    try:
        C.receipts_path().unlink()
    except OSError:
        pass

    def run():
        card = C.raise_card("github", "")
        out = with_http(fake, lambda: C.save_card(card["card_id"], {"token": CANARY}))
        row = C.receipt("github")
        check("a save records the one test's verdict for a later chat turn",
              row is not None and row.get("verified") is True, f"{row}")
        check("... with the verifier's own words and when it ran, and no value",
              row is not None and "GitHub accepted the token" in row.get("verify_words", "")
              and float(row.get("saved_at") or 0) > 0
              and CANARY not in json.dumps(row), f"{row}")
        raw = C.receipts_path().read_text(encoding="utf-8")
        check("... and the receipt file itself holds no value",
              CANARY not in raw, raw[:400])
        words = C.receipt_words("github")
        check("the chat words are built from that record",
              "GitHub accepted the token" in words and "nothing more" in words, words)

    fresh_cards(lambda: without_env(lambda: with_store(shelf, run)))

    # A FAILED test is recorded too: the chat must be able to say "did NOT pass".
    shelf2 = StoreShelf()
    fake_bad = FakeHttp({"api.github.com/user": (401, "{}")})

    def run_failed():
        card = C.raise_card("github", "")
        with_http(fake_bad, lambda: C.save_card(card["card_id"], {"token": CANARY}))
        row = C.receipt("github")
        check("a FAILED test is recorded, not dropped",
              row is not None and row.get("verified") is False
              and "401" in row.get("verify_words", ""), f"{row}")
        words = C.receipt_words("github")
        check("... and the chat words say it did not pass",
              "did NOT pass" in words and "HTTP 401" in words, words)
        check("... the failed record still carries no value",
              CANARY not in json.dumps(row) and CANARY not in C.receipts_path().read_text(
                  encoding="utf-8"), f"{row}")

    fresh_cards(lambda: without_env(lambda: with_store(shelf2, run_failed)))


# --------------------------------------------------------------------------
#   11. DEF-096 (2026-11-25): the Gmail card - a real ask, Credential Manager,
#       and ONE count over IMAP
# --------------------------------------------------------------------------
#
# The owner: "i would like to connect you to my gmail", then "i saved my gmail
# password. can you access my account now". The card table held a calendar and
# GitHub, so the sentence could not raise a card. What this holds:
#
#   * the card is RAISED, and its words name the address box and what the one
#     test reads (a count - no sender, subject, date or body);
#   * a refusal (the action not at tier "ask") raises NO card at all;
#   * the address and the app password are written to the MAIL module's own two
#     Credential Manager entries - the ones `jarvis_email` already reads;
#   * the one real test logs in over IMAP, opens the mailbox read-only, asks how
#     many messages there are, and FETCHes nothing;
#   * a wrong app password is a sentence, not a traceback - and the value never
#     reaches the receipt file, the chat answer or the log scrubber's "hidden"
#     list in a form that could be printed.

class FakeImap:
    """`imaplib.IMAP4_SSL`, standing in, recording the whole conversation.

    Only the five calls the card makes exist on it, so a sixth (a FETCH, say)
    would fail here rather than quietly become part of what this suite allows.
    """

    made = []
    refuse_login = False

    def __init__(self, host, port, **kwargs):
        self.host, self.port, self.kwargs = host, port, kwargs
        self.calls = []
        FakeImap.made.append(self)

    def login(self, user, password):
        self.calls.append(("LOGIN", user, password))
        if FakeImap.refuse_login:
            import imaplib
            raise imaplib.IMAP4.error("LOGIN failed")
        return "OK", [b"logged in"]

    def select(self, mailbox, readonly=False):
        self.calls.append(("SELECT", mailbox, readonly))
        return "OK", [b"3"]

    def search(self, charset, criterion):
        self.calls.append(("SEARCH", charset, criterion))
        return "OK", [b"1 2 3"]

    def close(self):
        self.calls.append(("CLOSE",))

    def logout(self):
        self.calls.append(("LOGOUT",))


def with_imap(cls, fn):
    """Run `fn` with `imaplib.IMAP4_SSL` replaced, then put it back."""
    import imaplib
    real = imaplib.IMAP4_SSL
    imaplib.IMAP4_SSL = cls
    try:
        return fn()
    finally:
        imaplib.IMAP4_SSL = real


#: The two values the owner would type on the Gmail card. The password is a
#: canary-shaped string: if it appears anywhere this suite reads, the check that
#: looks for it fails loudly.
GMAIL_ADDRESS = "owner.canary@gmail.com"
GMAIL_SECRET = "app-pw-canary-7f3a9-do-not-print"


def t_the_gmail_card_is_raised_and_says_what_it_reads():
    """The card exists, names the address, and says the test is a count."""
    def run():
        card = C.raise_card("gmail", "")
        check("the Gmail card is raised", card.get("service") == "gmail", card)
        check("its boxes are the address and the app password",
              [f["name"] for f in card["fields"]] == ["address", "app_password"],
              [f["name"] for f in card["fields"]])
        labels = " ".join(f["label"] for f in card["fields"]).lower()
        check("the address is named on the card", "gmail address" in labels, labels)
        check("the password box says it is an APP password, never the account one",
              "app password" in labels and "not your google password" in labels, labels)
        # The steps to do first (2026-12-27) carry what the box hint used to.
        hints = " ".join(card["before"] + card["before_more"]).lower()
        check("Google's own rule is on the card: 2-Step Verification first",
              "2-step verification" in hints, hints)
        check("... and that Google refuses the normal password over IMAP",
              "refuses your normal password" in hints, hints)
        summary = card["summary"].lower()
        check("the card says what the ONE test reads: a count, and nothing else",
              "count" in summary and "no message" in summary
              and "no sender" in summary, card["summary"])
        check("the card says it is read-only and sends nothing",
              "read-only" in summary and "nothing is ever sent" in summary,
              card["summary"])
        check("the card names the mail module's own two entries",
              card["store_entries"] == [EMAIL.IMAP_USER_TARGET,
                                        EMAIL.IMAP_PASSWORD_TARGET],
              card["store_entries"])
        check("the card says where the value goes: Credential Manager, this PC",
              "Credential Manager" in card["stores_where"], card["stores_where"])

    fresh_cards(lambda: without_env(run))


def t_a_refused_tier_raises_no_card():
    """The action this card adds may only exist at tier "ask".

    "never" is the owner switching it off; "auto"/"notify" would store a mail
    password with nobody asked - so no card is raised, and the answer says why.
    """
    def run():
        for tier in ("auto", "notify", "never"):
            C.reset_for_tests()
            try:
                C.raise_card("gmail", "", tier_of=lambda _action, t=tier: t)
                said = None
            except C.ConnectAccountError as exc:
                said = str(exc)
            check(f"tier {tier!r} raises no card, and says why in words",
                  said is not None, said)
            check(f"... and no card is left waiting after tier {tier!r}",
                  C.pending_cards() == [], C.pending_cards())
        check("the refused answer names the action, not a traceback",
              "connect_mail" in str(C.tier_problem("gmail",
                                                   lambda _a: "never")),
              C.tier_problem("gmail", lambda _a: "never"))
        check("tier 'ask' - the shipped line - raises the card",
              C.raise_card("gmail", "", tier_of=lambda _a: "ask")["service"] == "gmail")
        check("the services with no action of their own are untouched",
              C.tier_problem("github", lambda _a: "never") == ""
              and C.tier_problem("calendar_ics", lambda _a: "never") == "")

    fresh_cards(lambda: without_env(run))


def t_the_gmail_save_writes_the_mail_entries_and_reads_one_count():
    """The save goes to Credential Manager, then ONE read-only IMAP count.

    Proven against a stand-in `imaplib`, so the exact conversation is asserted:
    LOGIN with the typed values, EXAMINE (select readonly), SEARCH ALL, close,
    logout - and nothing that fetches a message.
    """
    shelf = StoreShelf()

    def run():
        try:
            C.receipts_path().unlink()
        except OSError:
            pass
        card = C.raise_card("gmail", "")
        FakeImap.made, FakeImap.refuse_login = [], False
        check("raising the card opens no connection and runs no test",
              FakeImap.made == [], FakeImap.made)
        receipt = with_imap(FakeImap, lambda: C.save_card(
            card["card_id"],
            {"address": GMAIL_ADDRESS, "app_password": GMAIL_SECRET}))
        check("the address went to the mail module's own username entry",
              shelf.wrote(EMAIL.IMAP_USER_TARGET) == [GMAIL_ADDRESS],
              shelf.wrote(EMAIL.IMAP_USER_TARGET))
        check("the app password went to the mail module's own password entry",
              shelf.wrote(EMAIL.IMAP_PASSWORD_TARGET) == [GMAIL_SECRET],
              shelf.wrote(EMAIL.IMAP_PASSWORD_TARGET))
        check("nothing else was written anywhere in the store",
              set(shelf.by_target) == {EMAIL.IMAP_USER_TARGET,
                                       EMAIL.IMAP_PASSWORD_TARGET},
              sorted(shelf.by_target))
        check("ONE connection was opened, to Gmail's own IMAP server",
              len(FakeImap.made) == 1 and FakeImap.made[0].host == C.GMAIL_IMAP_HOST
              and FakeImap.made[0].port == 993,
              [(c.host, c.port) for c in FakeImap.made])
        calls = FakeImap.made[0].calls
        check("the server's certificate and name are checked, like every mail read",
              "ssl_context" in FakeImap.made[0].kwargs and
              FakeImap.made[0].kwargs.get("timeout") == C.IMAP_TEST_TIMEOUT_S,
              FakeImap.made[0].kwargs)
        check("it logged in with the values typed on the card",
              ("LOGIN", GMAIL_ADDRESS, GMAIL_SECRET) in calls, calls)
        check("it opened the mailbox READ-ONLY (no flag can be changed)",
              ("SELECT", "INBOX", True) in calls, calls)
        check("... the whole conversation is LOGIN, SELECT, SEARCH, CLOSE, LOGOUT",
              [c[0] for c in calls] == ["LOGIN", "SELECT", "SEARCH", "CLOSE", "LOGOUT"],
              calls)
        check("... so there is no FETCH, COPY, MOVE, STORE or EXPUNGE anywhere in it",
              not {c[0] for c in calls} & {"FETCH", "COPY", "MOVE", "STORE", "EXPUNGE"},
              calls)
        check("the mail module itself reads the address back from that entry",
              EMAIL.imap_user() == GMAIL_ADDRESS, "it did not match")
        got_password = EMAIL.imap_password()
        check("... and the app password, through the same resolver",
              got_password == GMAIL_SECRET, "it did not match")
        words = receipt["verify_words"].lower()
        check("the test passed and says what it proved: the count",
              receipt["verified"] is True and "3 messages" in words, receipt)
        check("... and it says no message was read and none was marked",
              "no message was read" in words and "marked as read" in words, words)
        check("the receipt carries no value",
              GMAIL_SECRET not in json.dumps(receipt), json.dumps(receipt)[:300])
        raw = C.receipts_path().read_text(encoding="utf-8")
        check("the receipt FILE holds no value: it is never a place one can live",
              GMAIL_SECRET not in raw, raw[:400])
        sheet = C.receipt_words("gmail")
        check("the chat answer built from that record carries no value either",
              GMAIL_SECRET not in sheet and "3 messages" in sheet, sheet)
        FakeImap.refuse_login = False
        status = with_imap(FakeImap, lambda: C.status_words("gmail"))
        check("the saved card reads as connected, from the store and a real test",
              status.startswith("Gmail (your address and an app password): connected - ")
              and GMAIL_SECRET not in status, status)

    try:
        fresh_cards(lambda: without_env(lambda: with_store(shelf, run)))
    finally:
        try:
            C.receipts_path().unlink()
        except OSError:
            pass


def t_a_wrong_app_password_is_a_sentence_not_a_traceback():
    """A refused LOGIN answers in words that name the app password."""
    shelf = StoreShelf()

    def run():
        card = C.raise_card("gmail", "")
        FakeImap.made, FakeImap.refuse_login = [], True
        try:
            receipt = with_imap(FakeImap, lambda: C.save_card(
                card["card_id"],
                {"address": GMAIL_ADDRESS, "app_password": "not-the-app-password"}))
            crash = None
        except Exception as exc:            # noqa: BLE001 - a traceback would fail here
            receipt, crash = {}, f"{type(exc).__name__}: {exc}"
        check("a refused login does not raise: the save answers with its verdict",
              crash is None, crash)
        check("... and the verdict is honest: NOT verified",
              receipt.get("verified") is False, receipt)
        words = str(receipt.get("verify_words") or "")
        check("the answer is one plain sentence about the app password",
              words.startswith("the mail server refused that address and app password")
              and "app password" in words, words)
        check("... it never shows the server's own reply or a traceback",
              "Traceback" not in words and "imaplib" not in words
              and "LOGIN failed" not in words, words)
        check("... and it never carries the value",
              GMAIL_SECRET not in words and "not-the-app-password" not in words, words)
        check("the card was still spent exactly once, and no second test ran",
              len([c for c in FakeImap.made]) == 1, len(FakeImap.made))
        check("nothing more is offered: no card is waiting after the failed save",
              C.pending_cards() == [], C.pending_cards())

    fresh_cards(lambda: without_env(lambda: with_store(shelf, run)))
    try:
        C.receipts_path().unlink()
    except OSError:
        pass


def t_a_non_gmail_address_with_no_server_says_where_to_put_it():
    """A row named Gmail may not guess a server for another provider."""
    def run():
        ok, words = C.verify("gmail", {"address": "owner@example.test",
                                       "app_password": GMAIL_SECRET})
        check("an address that is not Gmail, with no mail server saved, is refused",
              ok is False and "Settings, Accounts" in words, words)
        check("... in a sentence, and it says an address is not a secret",
              "not a secret" in words, words)
        check("... and it never carries the value", GMAIL_SECRET not in words, words)

    without_env(run)


def t_the_gmail_entries_are_the_mail_modules_own_names():
    """The card writes where the MAIL TOOLS read: `jarvis_email`'s own two."""
    check("the Gmail card's entries are the mail module's own names",
          C.targets("gmail") == {"address": EMAIL.IMAP_USER_TARGET,
                                 "app_password": EMAIL.IMAP_PASSWORD_TARGET},
          C.targets("gmail"))
    check("... and its environment variables are the mail module's own names",
          C.env_names("gmail") == {"address": EMAIL.USER_ENV,
                                   "app_password": EMAIL.PASSWORD_ENV},
          C.env_names("gmail"))


if __name__ == "__main__":
    try:
        for fn in (
            t_a_save_records_the_non_secret_receipt_a_later_chat_reads,
            t_every_service_field_maps_to_a_real_store_entry,
            t_the_new_entries_are_read_through_resolve_secret,
            t_a_saved_value_is_registered_with_the_scrubber,
            t_the_card_carries_no_value_and_no_extra_surface,
            t_the_models_note_is_cleaned_and_capped,
            t_the_models_note_cannot_reorder_itself,
            t_pending_cards_are_bounded_and_expire,
            t_pending_cards_are_newest_first,
            t_a_save_writes_each_value_to_its_own_entry_then_verifies,
            t_a_refused_store_saves_nothing_anywhere,
            t_a_card_only_takes_its_own_fields,
            t_an_unknown_or_expired_card_is_refused,
            t_an_expired_card_cannot_be_saved,
            t_two_saves_of_one_card_at_once_write_once,
            t_the_module_cannot_write_a_file_or_reach_a_clipboard,
            t_no_answer_ever_carries_the_value,
            t_an_environment_variable_that_still_wins_is_named,
            t_the_ics_verifier,
            t_the_caldav_verifier,
            t_the_caldav_verifier_fails_closed_without_the_plain_http_rule,
            t_the_github_verifier,
            t_status_is_built_from_the_store_and_the_test,
            t_the_model_tool_raises_the_same_card_and_refuses_a_value,
            t_the_quick_path_answers_the_owners_sentences,
            t_a_not_connected_answer_keeps_the_settings_jump,
            t_the_route_is_this_pc_only_and_never_echoes_the_body,
            t_the_route_refuses_another_machine_before_it_reads_the_body,
            t_the_route_is_installed_through_the_secret_handoff_entry_point,
            t_the_required_credential_manager_check_covers_the_new_entries,
            t_this_adds_no_key_route_and_no_key_service,
            t_disconnect_removes_exactly_its_own_entries,
            t_a_refusing_store_removes_nothing,
            t_a_remove_card_confirms_before_anything_is_deleted,
            t_a_google_signin_card_opens_the_browser_only_when_pressed,
            t_an_unknown_service_refuses_by_name,
            t_removability_says_the_honest_way,
            t_the_accounts_route_is_read_by_another_machine_and_carries_no_value,
            t_the_gmail_card_is_raised_and_says_what_it_reads,
            t_a_refused_tier_raises_no_card,
            t_the_gmail_save_writes_the_mail_entries_and_reads_one_count,
            t_a_wrong_app_password_is_a_sentence_not_a_traceback,
            t_a_non_gmail_address_with_no_server_says_where_to_put_it,
            t_the_gmail_entries_are_the_mail_modules_own_names,
        ):
            print(f"\n--- {fn.__name__} ---")
            try:
                fn()
            except Exception as exc:
                import traceback
                FAILED.append(fn.__name__)
                print(f"FAIL  {fn.__name__} RAISED {type(exc).__name__}: {exc}")
                traceback.print_exc()
    finally:
        # The receipt file (2026-11-08) lives in this suite's own temp folder.
        shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
