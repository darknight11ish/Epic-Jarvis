"""test_price_watch.py - "track the price of X" (jarvis_price_watch.py): one
product, several shops, a price history on this PC and one alert per drop,
as a "tell me when" of its own source ("product").

    python3 -B backend/test_price_watch.py

What it proves, with a clock the test moves by hand, real SQLite files in a
temporary folder, the REAL jarvis_schedule.py, jarvis_tellme.py and
jarvis_quick.py (the shops, SearXNG and the gate are fakes; no socket opens,
nothing waits):

  - setting one up is ONE schedule_repeat card that lists every shop, says
    the price is read by plain code, that it never buys, what search adds
    and what is kept; nothing is read before the yes; a private address is
    refused before any card;
  - each look reads every shop once, keeps the price history in
    price-radar.db (numbers, host, address, time - never page words), and
    tells the owner ONCE per drop: below the owner's number, or down by the
    percent (10% by default); not again until it has gone back up;
  - a shop that fails is stale - never an alert, never the last good price
    replaced, and a cheap shop missing for one look cannot fake a "drop"
    when it is back; 403/429 rests that shop; every shop failing is the
    "cannot look" notice; the same shop is never asked twice within the gap;
  - SearXNG price mentions are "seen elsewhere": kept, shown, never an alert,
    and only for result titles that name the product;
  - "add <url> to X" is a new card; once approved, its first look ends the
    older watch and keeps the history;
  - the chat sentences, end to end through jarvis_quick.answer.

No pytest, no network, no model.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import traceback
import types
import urllib.error
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_schedule.py", "jarvis_tellme.py", "jarvis_quick.py",
                "jarvis_price_watch.py", "jarvis_local_http.py")

_TMP = Path(tempfile.mkdtemp(prefix="jarvis-price-watch-"))
fw = types.ModuleType("jarvis_framework")
fw.CONFIG_DIR = _TMP
fw.LOG_DIR = _TMP
fw.load_framework = lambda: {}
fw.audit_log = lambda *a, **k: None
fw.action_tier = lambda action: "ask"
sys.modules["jarvis_framework"] = fw

import jarvis_schedule as S  # noqa: E402
import jarvis_tellme as TM  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_price_watch as PW  # noqa: E402
import jarvis_local_http as LH  # noqa: E402

PASSED, FAILED = [], []
S._audit = lambda event, detail: None
TM._audit = lambda event, detail: None
_REAL_PRIVATE = LH.private_fetch_problem
LH.private_fetch_problem = lambda url: ("that address leads to this PC" if "127.0.0.1" in url
                                        else "")
SLEPT = []
PW._SLEEP = SLEPT.append
PW.STORE_PATH = _TMP / "price-radar.db"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def local(y, mo, d, hh, mm):
    return S.wall_to_epoch(y, mo, d, hh, mm)


def _raises(fn, exc, word=""):
    try:
        fn()
    except exc as e:
        return word.lower() in str(e).lower()
    return False


class Clock:
    def __init__(self, t):
        self.t = float(t)

    def __call__(self):
        return self.t


class Verdict:
    def __init__(self, allowed, tier, outcome):
        self.allowed, self.tier, self.outcome = allowed, tier, outcome


class Shops:
    """The shops, faked: url -> a price, None (no price), or an exception."""

    def __init__(self, **prices):
        self.prices = dict(prices)
        self.asked = []

    def __call__(self, url):
        self.asked.append(url)
        v = self.prices.get(url)
        if isinstance(v, BaseException):
            raise v
        return v


def _no_socket(*a, **k):
    raise ConnectionRefusedError("a test never opens a socket")


class World:
    def __init__(self, t, *, answer="approved", name="w", tiers=None, shops=None):
        self.clock = Clock(t)
        self.events, self.cards, self.reads = [], [], []
        self.answer = answer
        self.tiers = dict(tiers or {})
        self.shops = shops or Shops()
        path = _TMP / f"{name}-{len(os.listdir(_TMP))}.db"
        self.s = S.Scheduler(path, clock=self.clock, gate=self.gate,
                             tier_of=lambda a: "ask", spawn=lambda fn: fn(),
                             publish=lambda k, d: self.events.append((k, d)))
        S._SCHED = self.s
        TM.DEPS = TM.Deps(tier_of=self.tier_of, gate=self.read_gate,
                          tools_enabled=lambda: set(),
                          publish=lambda k, d: self.events.append((k, d)),
                          sched=lambda: self.s, page_fetch=_no_socket,
                          price_fetch=self.shops, github_get=_no_socket)
        PW.STORE_PATH = _TMP / f"{name}-{len(os.listdir(_TMP))}-radar.db"

    def tier_of(self, action):
        return self.tiers.get(action, "auto")

    def gate(self, action, detail, prompt):
        self.cards.append((action, detail, prompt))
        if self.answer == "approved":
            return Verdict(True, "ask", "approved")
        return Verdict(False, "ask", self.answer)

    def read_gate(self, action, detail, prompt):
        self.reads.append((action, prompt))
        t = self.tier_of(action)
        return Verdict(t == "auto", t, "auto")

    def of(self, state):
        return [d for k, d in self.events if k == "schedule" and d.get("state") == state]

    def look(self, job_id):
        return TM.look(job_id, deps=TM.DEPS, sched=self.s)

    def say(self, text):
        return Q.answer(text, sched=self.s, now=self.clock())


A = "https://shop-a.example.com/sony-xm6"
B = "https://shop-b.example.com/p/123"
C = "https://shop-c.example.org/item?id=9"


def _watch(**kw):
    w = {"source": "product", "product": "the Sony WH-1000XM6 headphones", "urls": [A, B]}
    w.update(kw)
    return w


# --------------------------------------------------------------------------

def t_the_numbers_agree():
    check("tellme's rule numbers are the module's (min, max, default minutes)",
          TM._MINUTES["product"] == (PW.MIN_MINUTES, PW.MAX_MINUTES, PW.DEFAULT_MINUTES))
    check("twice a day by default", PW.DEFAULT_MINUTES == 720)


def t_check_watch():
    w = PW.check_watch(_watch(urls=[A + "?utm_source=x&id=1", A + "?id=1"]))
    check("the name is tidied and filed by a key",
          w["product"] == "Sony WH-1000XM6 headphones"
          and w["key"] == "sony wh-1000xm6 headphones", w)
    check("click-tracking is taken out and the same address is kept once",
          w["urls"] == [A + "?id=1"], w["urls"])
    check("with no number and no percent, a 10% drop is the default",
          w["drop_percent"] == 10 and w["below"] is None, w)
    check("it tells every time a new drop happens (never once and done)", w["once"] is False)
    check("search alone is a watch", PW.check_watch(
        {"product": "kettle", "search": True})["urls"] == [])
    check("neither a shop nor search: refused",
          _raises(lambda: PW.check_watch({"product": "kettle"}), ValueError, "shop"))
    check("more than 6 shops: refused", _raises(lambda: PW.check_watch(
        {"product": "kettle", "urls": [f"https://s{i}.example.com/k" for i in range(7)]}),
        ValueError, "up to 6"))
    check("a percent out of range: refused", _raises(lambda: PW.check_watch(
        _watch(drop_percent=95)), ValueError, "percent"))
    check("'below 1,299.99' reads as a number", PW.check_watch(
        _watch(below="1,299.99"))["below"] == 1299.99)
    check("a name that is an address: refused",
          _raises(lambda: PW.check_watch({"product": "https://x.com/a", "urls": [A]}),
                  ValueError))
    check("'the sony headphones' finds the full name",
          PW.name_matches("the sony headphones", "Sony WH-1000XM6 headphones"))
    check("'the sony speaker' does not",
          not PW.name_matches("the sony speaker", "Sony WH-1000XM6 headphones"))


def t_one_card_listing_every_shop_and_nothing_read_before_it():
    now = local(2026, 12, 15, 9, 0)
    w = World(now, name="card", answer="denied")
    check("a private shop address is refused before any card",
          _raises(lambda: TM.add(_watch(urls=[A, "http://127.0.0.1/x"]), sched=w.s,
                                 forever=True), ValueError) and w.cards == [])
    TM.add(_watch(search=True, below=300, currency="$"), sched=w.s, forever=True)
    check("ONE card, the scheduler's schedule_repeat card",
          len(w.cards) == 1 and w.cards[0][0] == "schedule_repeat", w.cards)
    prompt = w.cards[0][2]
    for words in (A, B, "below $300", "plain code, never the AI model", "never buys",
                  "price-radar.db", "seen elsewhere", "never an alert", "SearXNG",
                  "every 12 hours", "Until: you delete it", "403 or 429"):
        check(f"the card says: {words!r}", words in prompt, prompt)
    check("denied: nothing is set up and no shop was asked",
          w.s.listed() == [] and w.shops.asked == [])


def _approved(w, **kw):
    j = TM.add(_watch(**kw), sched=w.s, forever=True)
    return j["id"]


def t_history_and_one_alert_per_drop():
    now = local(2026, 12, 15, 9, 0)
    shops = Shops(**{A: 349.99, B: 329.0})
    w = World(now, name="drop", shops=shops)
    jid = _approved(w)
    row = w.s.job(jid)
    check("approved: on the list, due straight away", row["state"] == "active", row)
    check("first look: both shops read, nothing to tell",
          w.look(jid)["matched"] == 0 and sorted(shops.asked) == sorted([A, B]), shops.asked)
    check("each read goes through the gate as page_read",
          [a for a, _p in w.reads] == ["page_read", "page_read"], w.reads)
    hist = PW.reads(PW.key_of("Sony WH-1000XM6 headphones"))
    check("the history keeps numbers, the host and the address - two reads",
          len(hist) == 2 and {r["price_cents"] for r in hist} == {34999, 32900}
          and {r["host"] for r in hist} == {"shop-a.example.com", "shop-b.example.com"},
          hist)
    check("the line under the watch shows the lowest and where",
          "Lowest at the last look: 329.00 at shop-b.example.com." in TM.note(jid),
          TM.note(jid))
    w.clock.t += 12 * 3600
    shops.prices[B] = 310.0
    check("down 6%: under the 10% default, nothing", w.look(jid)["matched"] == 0)
    w.clock.t += 12 * 3600
    shops.prices[A] = 289.0
    got = w.look(jid)
    check("down 12% in all (creeping down counts), at another shop: ONE match", got["matched"] == 1
          and len(w.of("matched")) == 1, got)
    ev = w.of("matched")[-1]
    check("the event carries no words (kind tellme, the id)",
          set(ev) == {"id", "kind", "state", "urgent"} and ev["kind"] == "tellme", ev)
    check("the notice: the owner's name, the shop, the numbers",
          TM.fields(jid)["alert"] == "The price of Sony WH-1000XM6 headphones dropped 12% to "
                                     "289.00 at shop-a.example.com (it was 329.00).",
          TM.fields(jid))
    w.clock.t += 12 * 3600
    check("the same price again: not told again", w.look(jid)["matched"] == 0)
    w.clock.t += 12 * 3600
    shops.prices[A] = 300.0
    shops.prices[B] = 320.0
    w.look(jid)
    w.clock.t += 12 * 3600
    shops.prices[A] = 260.0
    check("up, then down 13%: told again", w.look(jid)["matched"] == 1)
    check("the job keeps running (tells every time)", w.s.job(jid)["state"] == "active")


def t_the_owners_number():
    now = local(2026, 12, 15, 9, 0)
    shops = Shops(**{A: 320.0, B: 330.0})
    w = World(now, name="below", shops=shops)
    jid = _approved(w, below=300, currency="$")
    check("above the number: nothing", w.look(jid)["matched"] == 0)
    shops.prices[B] = 299.0
    w.clock.t += 43200
    check("below it: ONE match", w.look(jid)["matched"] == 1)
    check("the notice says the owner's number",
          TM.fields(jid)["alert"] == "The price of Sony WH-1000XM6 headphones is now $299.00 "
                                     "at shop-b.example.com - below your $300.", TM.fields(jid))
    w.clock.t += 43200
    check("still below: not again", w.look(jid)["matched"] == 0)
    shops.prices[B] = 310.0
    w.clock.t += 43200
    w.look(jid)
    shops.prices[B] = 295.0
    w.clock.t += 43200
    check("back above, then below again: told again", w.look(jid)["matched"] == 1)
    w2 = World(now, name="below2", shops=Shops(**{A: 250.0}))
    j2 = TM.add(_watch(urls=[A], below=300), sched=w2.s, forever=True)["id"]
    check("already below at the first look: told at once", w2.look(j2)["matched"] == 1)


def t_a_failed_shop_is_stale_and_never_alerts():
    now = local(2026, 12, 15, 9, 0)
    shops = Shops(**{A: 200.0, B: 260.0})
    w = World(now, name="stale", shops=shops)
    jid = _approved(w, drop_percent=10)
    w.look(jid)
    shops.prices[A] = TimeoutError("slow")
    w.clock.t += 43200
    check("the cheap shop fails: nothing told", w.look(jid)["matched"] == 0)
    last = [r for r in PW.reads("sony wh-1000xm6 headphones") if r["host"] ==
            "shop-a.example.com"][-1]
    check("its read is marked stale with a fixed reason, no price",
          last["stale"] == 1 and last["price_cents"] is None and last["reason"] == "fetch_failed",
          last)
    check("the line under the watch says a shop could not be read",
          "1 shop could not be read then." in TM.note(jid), TM.note(jid))
    shops.prices[A] = 200.0
    w.clock.t += 43200
    check("it is back at the same price: NOT a drop (the mark was not raised meanwhile)",
          w.look(jid)["matched"] == 0)
    shops.prices[A] = None
    shops.prices[B] = urllib.error.HTTPError(B, 500, "boom", {}, None)
    w.clock.t += 43200
    got = w.look(jid)
    said = TM._state(jid, w.s)["look_said"]
    check("every shop failing: 'Could not look', with fixed reasons only",
          got["matched"] == 0 and said.startswith("Could not look: no shop's price could be "
                                                  "read") and "no price could be read" in said,
          said)
    check("... and the owner is told once that it cannot look (tellme's notice)",
          len(w.of("broken")) == 1, w.events)


def t_a_refusing_shop_is_left_alone():
    now = local(2026, 12, 15, 9, 0)
    shops = Shops(**{A: urllib.error.HTTPError(A, 429, "slow down", {}, None), B: 100.0})
    w = World(now, name="rest", shops=shops)
    jid = _approved(w)
    w.look(jid)
    check("a 429 is marked 'blocked', and nothing retried",
          shops.asked.count(A) == 1
          and [r["reason"] for r in PW.reads("sony wh-1000xm6 headphones")
               if r["host"] == "shop-a.example.com"] == ["blocked"])
    shops.prices[A] = 90.0
    w.clock.t += 3 * 3600
    w.look(jid)
    check(f"within {PW.HOST_REST_HOURS} hours that shop is not asked at all",
          shops.asked.count(A) == 1, shops.asked)
    w.clock.t += PW.HOST_REST_HOURS * 3600
    w.look(jid)
    check("after the rest it is asked again", shops.asked.count(A) == 2, shops.asked)


def t_the_same_shop_is_not_asked_twice_at_once():
    now = local(2026, 12, 15, 9, 0)
    two = "https://shop-a.example.com/other"
    w = World(now, name="polite", shops=Shops(**{A: 10.0, two: 11.0}))
    real = PW._wall
    PW._wall = lambda: 1000.0
    del SLEPT[:]
    try:
        jid = TM.add(_watch(urls=[A, two]), sched=w.s, forever=True)["id"]
        w.look(jid)
    finally:
        PW._wall = real
    check("a pause between shops, and a wait for the gap on the same host",
          len(SLEPT) >= 2 and any(abs(x - PW.HOST_GAP_SECONDS) < 1e-6 for x in SLEPT), SLEPT)


def t_search_is_seen_elsewhere_and_never_alerts():
    now = local(2026, 12, 15, 9, 0)
    w = World(now, name="search", shops=Shops(**{A: 300.0}))
    PW.SEARCH = lambda q: {"ok": True, "results": [
        {"title": "Sony WH-1000XM6 headphones deal", "url": "https://deals.example.net/x",
         "min_cents": 19900},
        {"title": "Leather case for headphones", "url": "https://cases.example.net/y",
         "min_cents": 1500}]}
    try:
        jid = _approved(w, urls=[A], search=True)
        w.look(jid)
        w.clock.t += 43200
        got = w.look(jid)
        rows = [r for r in PW.reads("sony wh-1000xm6 headphones") if r["kind"] == "search"]
        check("only the title that names the product is kept",
              {r["host"] for r in rows} == {"deals.example.net"}, rows)
        check("a search price far lower never starts an alert", got["matched"] == 0)
        res = w.say("how's the price of the sony headphones")
        check("asked: 'seen elsewhere', marked as not checked",
              res is not None and "Seen elsewhere (in search results, not checked): 199.00 at "
              "deals.example.net." in res.reply, res and res.reply)
    finally:
        PW.SEARCH = None
    called = []
    PW.SEARCH = lambda q: called.append(q) or {"ok": False}
    import jarvis_search as WS
    try:
        w2 = World(now, name="search-ask", shops=Shops(**{A: 300.0}),
                   tiers={"search_the_web": "ask"})
        w2.look(_approved(w2, urls=[A], search=True))
        check("search_the_web at its shipped \"ask\": the card was the yes, it searches",
              called == ["Sony WH-1000XM6 headphones"], called)
        del called[:]
        w3 = World(now, name="search-never", shops=Shops(**{A: 300.0}),
                   tiers={"search_the_web": "never"})
        w3.look(_approved(w3, urls=[A], search=True))
        check("web search switched off (never): no search is made", called == [])
        WS.settings_path().write_text(json.dumps({"provider": "searxng",
                                                  "ask_every_time": True}), encoding="utf-8")
        w4 = World(now, name="search-askfirst", shops=Shops(**{A: 300.0}))
        w4.look(_approved(w4, urls=[A], search=True))
        check("\"Ask before every web search\" on: no search is made", called == [])
    finally:
        PW.SEARCH = None
        try:
            WS.settings_path().unlink()
        except OSError:
            pass


def t_adding_a_shop_is_a_new_card_that_replaces_the_old_watch():
    now = local(2026, 12, 15, 9, 0)
    shops = Shops(**{A: 300.0, B: 310.0, C: 280.0})
    w = World(now, name="add", shops=shops)
    res = w.say("track the price of the Sony WH-1000XM6 headphones at " + A + " and " + B)
    jobs = [j for j in w.s.listed() if j["kind"] == "tellme"]
    check("set up by chat: one card, one watch", len(jobs) == 1 and len(w.cards) == 1
          and "approval card" in res.reply, (jobs, res.reply))
    first = jobs[0]["id"]
    w.look(first)
    res = w.say("add " + C + " to the sony headphones")
    jobs = [j for j in w.s.listed() if j["kind"] == "tellme"]
    check("adding a shop: a SECOND card, the old watch still running",
          len(w.cards) == 2 and len(jobs) == 2 and C in w.cards[-1][2]
          and "replaces your current price watch" in w.cards[-1][2], (len(w.cards), jobs))
    second = [j["id"] for j in jobs if j["id"] != first][0]
    w.clock.t += 600
    w.look(second)
    check("its first look ends the older watch", w.s.job(first)["state"] == "fired"
          and w.s.job(second)["state"] == "active", (w.s.job(first), w.s.job(second)))
    check("all three shops are read and the history carries on",
          len(PW.reads("sony wh-1000xm6 headphones")) == 5)
    res = w.say("how's the price of the sony headphones")
    check("asked: the lowest now and where, the other shops",
          res is not None and "Lowest now: 280.00 at shop-c.example.org." in res.reply
          and "300.00 at shop-a.example.com" in res.reply, res and res.reply)


def t_since_last_week_and_lowest_ever():
    now = local(2026, 12, 15, 9, 0)
    w = World(now, name="week", shops=Shops(**{A: 270.0}))
    jid = _approved(w, urls=[A])
    key = "sony wh-1000xm6 headphones"
    PW.record(key, "shop", A, now - 7 * 86400, 30000)
    PW.record(key, "shop", A, now - 20 * 86400, 25000)
    w.look(jid)
    text = PW.status_words(PW.check_watch(_watch(urls=[A])), now)
    check("since last week: down 10% from 300.00", "Since last week: down 10% from 300.00."
          in text, text)
    check("the lowest ever, with its day", "Lowest Atlas has seen: 250.00 at "
          "shop-a.example.com" in text, text)


def t_the_chat_sentences():
    now = local(2026, 12, 15, 9, 0)
    cases = {
        "track the price of the Sony WH-1000XM6 headphones at https://shop-a.example.com/x "
        "below $300": ("price_watch", {"do": "track", "below": "300", "currency": "$",
                                       "urls": ["https://shop-a.example.com/x"],
                                       "name": "the Sony WH-1000XM6 headphones"}),
        "watch the price of the kettle on https://a.example.com/k and https://b.example.com/k "
        "if it drops 15%": ("price_watch", {"drop_percent": 15, "name": "the kettle",
                                            "urls": ["https://a.example.com/k",
                                                     "https://b.example.com/k"]}),
        "track the price of a Kindle using search": ("price_watch", {"search": True,
                                                                    "urls": []}),
        "track the price of the Sony headphones": ("price_watch", {"urls": [],
                                                                   "search": False}),
        "add https://c.example.com/s to the sony headphones": (
            "price_watch", {"do": "add", "urls": ["https://c.example.com/s"]}),
        "how's the price of the kettle": ("price_watch_read", {"do": "status",
                                                               "name": "the kettle"}),
        "what is the price of the kettle now?": ("price_watch_read", {"do": "status"}),
        "list my price watches": ("price_watch_read", {"do": "list"}),
        "what prices am i tracking": ("price_watch_read", {"do": "list"}),
        "stop tracking the price of the kettle": ("price_watch", {"do": "stop"}),
        "stop tracking the kettle": ("price_watch", {"do": "stop", "only_if_known": True}),
    }
    for text, (name, want) in cases.items():
        got = Q.match(text, now)
        ok = got is not None and got.name == name and all(got.f.get(k) == v
                                                           for k, v in want.items())
        check(f"understood: {text!r}", ok, got and (got.name, got.f))
    for text in ("tell me when the price on https://shop.example.com/k drops below 25",
                 "add https://example.com/feed.xml as a news feed"):
        got = Q.match(text, now)
        check(f"not a product watch: {text!r}", got is None or not got.name.startswith(
            "price_watch"), got and got.name)


def t_the_chat_end_to_end():
    now = local(2026, 12, 15, 9, 0)
    w = World(now, name="chat", shops=Shops(**{A: 120.0}))
    res = w.say("track the price of the Sony headphones")
    check("no shop and no search: it asks for links and offers search, sets nothing up",
          res is not None and "Which shops?" in res.reply and "using search" in res.reply
          and w.s.listed() == [], res and res.reply)
    res = w.say("how's the price of bitcoin")
    check("'how's the price of <something not tracked>' is left for the model or the web",
          res is None or not res.intent.startswith("price_watch"), res and res.intent)
    res = w.say("add https://music.example.com/song to my playlist")
    check("'add <url> to my playlist' is not a price watch", res is None
          or not res.intent.startswith("price_watch"), res and res.intent)
    check("... and nothing was set up", w.s.listed() == [])
    res = w.say("stop tracking my morning run")
    check("'stop tracking <something else>' is not taken", res is None
          or res.intent != "price_watch", res and res.reply)
    w.say("track the price of the kettle at " + A + " below 100")
    res = w.say("list my price watches")
    check("listed: name, shops, goal", res is not None and "- kettle: 1 shop, tells you when "
          "it drops below 100." in res.reply, res and res.reply)
    n = len(w.cards)
    res = w.say("track the price of the kettle below 90")
    jobs = [j for j in w.s.listed() if j["kind"] == "tellme"]
    check("a new number for a tracked product: a new card that keeps its shop",
          len(w.cards) == n + 1 and A in w.cards[-1][2] and "below 90" in w.cards[-1][2]
          and "replaces your current" in w.cards[-1][2], w.cards[-1][2])
    res = w.say("add https://shop-z.example.com/k to my price watch for the toaster")
    check("'... to my price watch for <new product>' starts one",
          res is not None and res.intent == "price_watch" and "approval card" in res.reply,
          res and res.reply)
    res = w.say("stop watching the kettles")
    check("'stop watching <one other word>' does not stop a watch", res is None
          or not res.intent.startswith("price_watch"), res and res.reply)
    res = w.say("track the price of the electric kettle at https://shop-y.example.com/e")
    check("a longer name is a NEW product, not more shops for the kettle",
          "replaces your current" not in w.cards[-1][2], w.cards[-1][2])
    res = w.say("stop tracking the price of the electric kettle")
    res = w.say("stop tracking the toaster")
    res = w.say("stop tracking the kettle")
    check("stopped at once, no card; history kept",
          res is not None and "Stopped tracking the price of kettle" in res.reply
          and [j for j in w.s.listed() if j["kind"] == "tellme"] == [], res and res.reply)


def t_at_most_five_products():
    now = local(2026, 12, 15, 9, 0)
    w = World(now, name="cap")
    w.s._spawn = lambda fn: None
    for i in range(PW.MAX_PRODUCT_WATCHES):
        TM.add({"source": "product", "product": f"thing {i}", "urls": [A]}, sched=w.s,
               forever=True)
    check("a sixth product is refused", _raises(lambda: TM.add(
        {"source": "product", "product": "thing 9", "urls": [A]}, sched=w.s, forever=True),
        OverflowError, "price watches"))
    check("...but a new list for one of the five is not (it replaces that one)",
          TM.add({"source": "product", "product": "thing 0", "urls": [A, B]}, sched=w.s,
                 forever=True)["state"] == "waiting")


def t_reads_that_ask_first_are_refused():
    now = local(2026, 12, 15, 9, 0)
    w = World(now, name="tier", tiers={"page_read": "ask"})
    check("page reads set to ask: refused with the reason, no card",
          _raises(lambda: TM.add(_watch(), sched=w.s, forever=True), OverflowError,
                  "yes each time") and w.cards == [])


def main():
    orig_tz = os.environ.get("TZ")
    os.environ["TZ"] = "Europe/London"
    if hasattr(time, "tzset"):
        time.tzset()
    try:
        for name, fn in list(globals().items()):
            if name.startswith("t_") and callable(fn):
                print(f"--- {name} ---")
                try:
                    fn()
                except Exception as exc:  # pragma: no cover
                    traceback.print_exc()
                    check(f"{name} ran without crashing", False, repr(exc))
    finally:
        S._SCHED = None
        LH.private_fetch_problem = _REAL_PRIVATE
        if orig_tz is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = orig_tz
        if hasattr(time, "tzset"):
            time.tzset()
        import shutil
        shutil.rmtree(_TMP, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
