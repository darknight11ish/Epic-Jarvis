"""jarvis_price_watch.py - "track the price of X": one product, several
shops, a price history and one alert.

NEW MODULE, shipped whole (2026-12-15). The owner asked: "can Atlas track
prices for different products online from different data bases?" Before
this, a price could be watched only one page at a time ("tell me when the
price on <url> drops below 25", jarvis_tellme.py), with no history, and the
flight radar (jarvis_price_radar.py) only knew flights.

WHAT IT IS. A "tell me when" of a new source, "product" (jarvis_tellme.py
keeps the job, the card, the look loop, the notification and the "cannot
look" notice; this module keeps everything that is about the product):

  * ONE product ("the Sony WH-1000XM6 headphones"), several SOURCES:
      - shop pages the owner gives (up to MAX_URLS), each read with the SAME
        plain-code price reader a price watch uses (jarvis_tellme.price_of:
        schema.org JSON-LD, a price <meta> tag, else the first price shown);
      - optionally, price mentions in the titles of the owner's own SearXNG
        results (jarvis_price_sources.query_searxng_prices). These are LOWER
        TRUST: they are shown as "seen elsewhere" and NEVER start an alert -
        a result title for a case or an older model would otherwise ring.
  * A price HISTORY on this PC, in the price radar's file price-radar.db, in
    two tables of its own (`product_reads`, `product_hosts`) next to the
    radar's flight tables. Kept per product (its name, tidied), not per job,
    so adding a shop keeps the history. Only numbers, the shop's host name,
    the address the owner gave and a fixed reason word are kept - never a
    page's words.
  * ONE ALERT per drop, through the existing "tell me when" notification on
    both apps: when the lowest SHOP price falls below the owner's number, or
    falls by DEFAULT_DROP_PERCENT (or the owner's percent) from where it
    was. Told again only after the price has gone back up and drops again.
  * Re-checked on the one scheduler, about twice a day by default
    (DEFAULT_MINUTES), never more often than every MIN_MINUTES; the first
    look's time is offset by a random few minutes (START_JITTER_MINUTES), and
    within a look the shops are read in a random order with a random pause
    between them. Per-shop politeness: the same shop host is not asked twice
    within HOST_GAP_SECONDS (the look waits), and a shop that answers 403 or
    429 is rested for HOST_REST_HOURS - its reads are marked stale, never a
    retry and never an alert.

WHAT IT NEVER DOES. Never buys, never adds to a cart, never presses anything
on a page, never signs in, never sends a cookie. Nothing it reads goes to the
AI model. A failed or stale read keeps the last good price and never alerts.

PERMISSION. Setting one up - and adding a shop to one - is ONE approval card
(the scheduler's schedule_repeat card, tier "ask"; never auto-approved).
Adding a shop makes a NEW watch with the longer list; when its card is
approved, its first look ends the older watch of the same product (the
history is kept). Stopping is immediate.

THE FLIGHT RADAR. Its routes (jarvis_price_radar.PriceStore) are NOT checked
from here: they sit behind the radar's own off-by-default switch and Google's
page, and their changes have no job to notify through. A note, not a hook -
decisions.d/2026-12-15-price-watch-product-history.md says why.

    python3 -B backend/test_price_watch.py
"""
from __future__ import annotations

import json
import random
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
from pathlib import Path
from typing import Callable, Optional

try:                                    # the central sqlite helper (#673)
    import jarvis_sqlite as _sqlite
except Exception:                       # pragma: no cover
    _sqlite = None  # type: ignore

SOURCE = "product"
#: How often, in minutes: twice a day by default; jarvis_tellme._MINUTES
#: carries the same three numbers (test_price_watch checks they agree).
DEFAULT_MINUTES = 12 * 60
MIN_MINUTES = 3 * 60
MAX_MINUTES = 24 * 60
#: The looks' times move back by up to this many minutes, so watches set up
#: at the same moment never ask the same shops on the same tick.
START_JITTER_MINUTES = 45
MAX_URLS = 6
MAX_PRODUCT_WATCHES = 5
MAX_NAME = 80
DEFAULT_DROP_PERCENT = 10
#: Per-shop politeness.
HOST_GAP_SECONDS = 20.0
HOST_REST_HOURS = 12
PAUSE_BETWEEN = (2.0, 7.0)
#: "Seen elsewhere": at most this many search results are kept per look.
SEARCH_KEEP = 5
#: How long a read is kept.
KEEP_DAYS = 400
#: What a "tell me when" keeps for this source in its `last_state` column.
STATE_PREFIX = "pw1:"

#: The fixed reason words a stale read is marked with - never a page's words.
NO_PRICE = "no_price"
FAILED = "fetch_failed"
BLOCKED = "blocked"
RESTING = "resting"
PRIVATE = "private_address"
ASKS_FIRST = "asks_first"
REASON_WORDS = {
    NO_PRICE: "no price could be read on the page",
    FAILED: "the page did not answer",
    BLOCKED: "the shop refused (it answered 403 or 429), so it is left alone for "
             f"{HOST_REST_HOURS} hours",
    RESTING: "the shop refused earlier, so it is being left alone for now",
    PRIVATE: "the address now leads to this PC or a private network",
    ASKS_FIRST: "your settings ask before each read",
}

_STOP = frozenset("the a an my of for and with to at on in this that".split())

# --------------------------------------------------------------------------
#   Replaceable for tests (no socket, no waiting)
# --------------------------------------------------------------------------

_SLEEP: Callable[[float], None] = time.sleep
_RNG = random.Random()
#: (query) -> jarvis_price_sources.query_searxng_prices's answer. None: the
#: real one, against this PC's own SearXNG.
SEARCH: Optional[Callable[[str], dict]] = None
#: The history file. None: price-radar.db in the settings folder.
STORE_PATH: Optional[Path] = None
_LOCK = threading.RLock()


# --------------------------------------------------------------------------
#   The product's name and its key
# --------------------------------------------------------------------------

def clean_name(v) -> str:
    """The owner's name for the product, tidied - or ValueError."""
    t = "".join(ch if ch.isprintable() else " " for ch in str(v or ""))
    t = " ".join(t.split()).strip(" \"'.,;:!?“”‘’")
    t = re.sub(r"^(?:the|my|a|an)\s+", "", t, flags=re.IGNORECASE)
    if len(t) < 2 or len(t) > MAX_NAME or not re.search(r"[^\W_]", t):
        raise ValueError("say what to track in a few words, like \"track the price of the "
                         "Sony WH-1000XM6 headphones\"")
    if "://" in t:
        raise ValueError("say the product's name first, then the shop address, like \"track "
                         "the price of the kettle at https://...\"")
    return t


def key_of(name: str) -> str:
    """What the history is filed under: the name, lower case, plain spaces."""
    t = re.sub(r"^(?:the|my|a|an)\s+", "", str(name or "").casefold().strip())
    return " ".join(re.sub(r"[^\w\s.+-]", " ", t).split())


def _words(name: str) -> list:
    return [w for w in key_of(name).replace("-", " ").split() if w not in _STOP]


def name_matches(asked: str, name: str) -> bool:
    """"the sony headphones" finds "Sony WH-1000XM6 headphones": every word
    the owner said is in the product's name."""
    a, have = _words(asked), set(_words(name))
    return bool(a) and all(w in have for w in a)


def host_of(url: str) -> str:
    try:
        h = (urllib.parse.urlsplit(str(url)).hostname or "").lower()
    except ValueError:
        return ""
    return h[4:] if h.startswith("www.") else h


# --------------------------------------------------------------------------
#   The watch
# --------------------------------------------------------------------------

def _as_amount(v) -> Optional[float]:
    if v is None or v == "":
        return None
    if isinstance(v, str):
        import jarvis_tellme as TM
        v = TM.parse_number(v)
    if (not isinstance(v, (int, float)) or isinstance(v, bool) or not v == v
            or v <= 0 or v > 1_000_000_000):
        raise ValueError("say the price to watch for as a number, like \"below 300\"")
    return round(float(v), 2)


def check_watch(w: dict) -> dict:
    """A product watch, tidied - or ValueError with a sentence."""
    import jarvis_tellme as TM
    name = clean_name(w.get("product"))
    raw = w.get("urls") or []
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list):
        raise ValueError("the shops are a list of web addresses")
    urls = []
    for u in raw:
        u = TM.canonicalize_watch_url(TM._check_url(u))
        if u not in urls:
            urls.append(u)
    if len(urls) > MAX_URLS:
        raise ValueError(f"one product can have up to {MAX_URLS} shop addresses")
    search = w.get("search") is True
    if not urls and not search:
        raise ValueError("give at least one shop address for it, or ask Atlas to search for "
                         "prices")
    below = _as_amount(w.get("below"))
    pct = w.get("drop_percent")
    if isinstance(pct, str) and pct.strip().rstrip("%").isdigit():
        pct = int(pct.strip().rstrip("%"))
    if pct is not None and (not isinstance(pct, int) or isinstance(pct, bool)
                            or not 1 <= pct <= 90):
        raise ValueError("a drop is a whole percent from 1 to 90, like \"drops 10%\"")
    if below is None and pct is None:
        pct = DEFAULT_DROP_PERCENT
    currency = str(w.get("currency") or "").strip()
    if currency not in TM.CURRENCIES:
        currency = ""
    out = {"source": SOURCE, "product": name, "key": key_of(name), "urls": urls,
           "search": search, "below": below, "drop_percent": pct, "currency": currency,
           "urgent": w.get("urgent") is True, "once": False}
    if w.get("replaces") is True:
        out["replaces"] = True
    return out


def readiness(deps) -> str:
    """"" when a product watch could look; the page reads' tier decides."""
    import jarvis_tellme as TM
    return TM._tier_words(deps.tier_of(TM.PAGE_ACTION), "a web page", "twice a day",
                          "the price of a product")


def money(cents, watch: Optional[dict] = None) -> str:
    n = int(cents)
    return f"{(watch or {}).get('currency') or ''}{n // 100:,}.{n % 100:02d}"


def _amount(n: float, watch: dict) -> str:
    import jarvis_tellme as TM
    return TM.money(n, watch)


def what_words(w: dict) -> str:
    return f"the price of {w['product']} drops"


def goal_words(w: dict) -> str:
    parts = []
    if w.get("below") is not None:
        parts.append(f"below {_amount(w['below'], w)}")
    if w.get("drop_percent"):
        parts.append(f"by {w['drop_percent']}% or more")
    return " or ".join(parts)


def card_lines(w: dict, every: str) -> list:
    """The card's middle: exactly what is read, where, and what is kept."""
    lines = [f"Watching for: the price of {w['product']} - when it drops {goal_words(w)}."]
    if w.get("replaces"):
        lines.append("This replaces your current price watch for it once you say yes. Its "
                     "price history is kept.")
    if w["urls"]:
        lines.append("Shops (one plain GET each, never a link on the page):")
        lines += [f"  - {u}" for u in w["urls"]]
    else:
        lines.append("Shops: none yet. Say \"add <address> to " + w["product"] + "\" to add "
                     "one; only a shop's own page can start an alert.")
    lines.append(
        f"How: right after your yes, then {every}, at times shifted by a random few minutes so "
        "watches never fire together, Atlas reads each shop's price with plain code, never the AI model: the "
        "price the page marks for shops' machines (schema.org), or else the first price shown. "
        "The shops are read one after another with a short pause, never the same shop twice "
        f"within {int(HOST_GAP_SECONDS)} seconds, and a shop that refuses (403 or 429) is left "
        f"alone for {HOST_REST_HOURS} hours - no retry. A page that cannot be read is marked "
        "stale; it never starts an alert and never replaces the last good price.")
    if w.get("search"):
        lines.append(
            f"Also searched: \"{w['product']}\", once per look, with your own SearXNG on this PC "
            "(it asks several search engines for you - they see those words and your internet "
            "address). Prices in result titles are kept as \"seen elsewhere\": shown when you "
            "ask, never an alert, because a title can be about a case or an older model.")
    lines.append(
        "Kept on this PC, in price-radar.db: each price read (a number), the shop's name, the "
        f"address you gave and when - for {KEEP_DAYS} days - so \"how's the price of "
        f"{w['product']}\" can say the lowest now, the lowest ever and the change since last "
        "week. Never a page's words. It never buys, adds to a cart or signs in.")
    return lines


# --------------------------------------------------------------------------
#   The history (price-radar.db, two tables of its own)
# --------------------------------------------------------------------------

_SCHEMA = """
CREATE TABLE IF NOT EXISTS product_reads (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    product_key TEXT NOT NULL,
    kind        TEXT NOT NULL,
    url         TEXT NOT NULL DEFAULT '',
    host        TEXT NOT NULL DEFAULT '',
    at          REAL NOT NULL,
    price_cents INTEGER,
    stale       INTEGER NOT NULL DEFAULT 0,
    reason      TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS product_reads_key ON product_reads(product_key, at);
CREATE TABLE IF NOT EXISTS product_hosts (
    host       TEXT PRIMARY KEY,
    last_at    REAL NOT NULL DEFAULT 0,
    rest_until REAL NOT NULL DEFAULT 0
);
"""


def store_path() -> Path:
    if STORE_PATH is not None:
        return Path(STORE_PATH)
    import jarvis_price_radar as PR
    return PR.store_path()


def _db():
    path = store_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    conn = _sqlite.connect(str(path)) if _sqlite is not None else sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.executescript(_SCHEMA)
    return conn


def record(key: str, kind: str, url: str, at: float, price_cents: Optional[int],
           reason: str = "") -> None:
    stale = price_cents is None
    with _LOCK, _db() as c:
        c.execute("INSERT INTO product_reads (product_key, kind, url, host, at, price_cents,"
                  " stale, reason) VALUES (?,?,?,?,?,?,?,?)",
                  (key, kind, str(url)[:500], host_of(url), float(at),
                   None if stale else int(price_cents), 1 if stale else 0,
                   reason if stale else ""))
        c.execute("DELETE FROM product_reads WHERE at < ?", (float(at) - KEEP_DAYS * 86400.0,))


def reads(key: str, since: float = 0.0) -> list:
    with _LOCK, _db() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM product_reads WHERE product_key = ? AND at >= ? ORDER BY at, id",
            (key, float(since)))]


def _host_row(host: str) -> dict:
    with _LOCK, _db() as c:
        r = c.execute("SELECT * FROM product_hosts WHERE host = ?", (host,)).fetchone()
    return dict(r) if r is not None else {"host": host, "last_at": 0.0, "rest_until": 0.0}


def _host_set(host: str, **fields) -> None:
    row = _host_row(host)
    row.update(fields)
    with _LOCK, _db() as c:
        c.execute("INSERT OR REPLACE INTO product_hosts (host, last_at, rest_until)"
                  " VALUES (?,?,?)", (host, float(row["last_at"]), float(row["rest_until"])))


# --------------------------------------------------------------------------
#   One look
# --------------------------------------------------------------------------

def _wall() -> float:
    return time.time()


def _read_shop(url: str, deps, now: float) -> tuple:
    """(price in cents or None, reason). One GET through tellme's own reader."""
    import jarvis_local_http as LH
    import jarvis_tellme as TM
    host = host_of(url)
    if LH.private_fetch_problem(url):
        return None, PRIVATE
    if float(_host_row(host)["rest_until"]) > now:
        return None, RESTING
    text = (f"Atlas would like to fetch {url} for a price watch: one plain GET, to read the "
            "price on it with plain code - never a link on the page, never a purchase; only "
            "the number is kept.")
    if not TM._ok_to_read(TM.PAGE_ACTION, "read a price on a web page for a price watch",
                          text, deps):
        return None, ASKS_FIRST
    # Politeness: the same shop is never asked twice within HOST_GAP_SECONDS
    # (measured on the wall clock: the scheduler's clock may be a test's).
    gap = HOST_GAP_SECONDS - (_wall() - float(_host_row(host)["last_at"]))
    if gap > 0:
        _SLEEP(min(gap, HOST_GAP_SECONDS))
    fetch = deps.price_fetch or TM._default_price_fetch
    try:
        price = fetch(url)
    except urllib.error.HTTPError as exc:
        _host_set(host, last_at=_wall())
        if getattr(exc, "code", 0) in (403, 429):
            _host_set(host, rest_until=now + HOST_REST_HOURS * 3600.0)
            return None, BLOCKED
        return None, FAILED
    except Exception:
        _host_set(host, last_at=_wall())
        return None, FAILED
    _host_set(host, last_at=_wall())
    if price is None:
        return None, NO_PRICE
    try:
        cents = int(round(float(price) * 100))
    except (TypeError, ValueError):
        return None, NO_PRICE
    return (cents, "") if cents > 0 else (None, NO_PRICE)


def _search(w: dict, deps) -> list:
    """[(url, cents)] for result titles that name the product, or [] - and
    nothing at all when web search is switched off or "Ask before every web
    search" is on. The same rule as a "tell me when a search shows something
    new" watch (jarvis_tellme._search_readiness): the card the owner approved
    is the yes for this search, so `search_the_web`'s own tier ("ask", which
    is about searches made in a conversation) is not asked each look - only
    "never" stops it."""
    try:
        import jarvis_search as WS
        if deps.tier_of(WS.ACTION_SEARCH) == "never" or WS.settings().get("ask_every_time"):
            return []
    except Exception:
        return []
    try:
        if SEARCH is not None:
            got = SEARCH(w["product"])
        else:
            import jarvis_price_sources as PS
            # The owner's yes on this watch's card is the consent for this
            # one search; the radar's own switch is about flights and the
            # radar's other sources, so it is passed as on HERE only.
            got = PS.query_searxng_prices(w["product"], cfg=dict(PS._price_cfg(),
                                                                  enabled=True))
    except Exception:
        return []
    if not isinstance(got, dict) or not got.get("ok"):
        return []
    want = _words(w["product"])
    out = []
    for r in got.get("results") or []:
        if not isinstance(r, dict) or r.get("min_cents") is None:
            continue
        title = set(_words(str(r.get("title") or "")))
        # A title that names the product: most of the owner's words in it.
        if not want or sum(1 for x in want if x in title) * 10 < len(want) * 7:
            continue
        out.append((str(r.get("url") or ""), int(r["min_cents"])))
        if len(out) >= SEARCH_KEEP:
            break
    return out


def _state_of(st: dict) -> dict:
    raw = (st or {}).get("last_state")
    if isinstance(raw, str) and raw.startswith(STATE_PREFIX):
        try:
            v = json.loads(raw[len(STATE_PREFIX):])
            return v if isinstance(v, dict) else {}
        except ValueError:
            return {}
    return {}


def _supersede(job_id: str, w: dict, sched) -> int:
    """End the older watches of the same product: this one's card was
    approved, and it carries their shops and more."""
    import jarvis_tellme as TM
    n = 0
    for j in sched.listed():
        if j.get("kind") != TM.KIND or j.get("id") == job_id:
            continue
        row, _r, other = TM._watch_of(j["id"], sched)
        if (row is not None and row["state"] in ("active", "paused")
                and (other or {}).get("source") == SOURCE and other.get("key") == w["key"]):
            sched.end(j["id"])
            n += 1
    return n


def look(job_id: str, w: dict, st: dict, deps, sched) -> tuple:
    """(1 when the owner is to be told now, the "Could not look" sentence or
    ""). Called by jarvis_tellme._look for a product watch."""
    import jarvis_tellme as TM
    now = sched.now()
    _supersede(job_id, w, sched)
    key = w["key"]
    urls = list(w["urls"])
    _RNG.shuffle(urls)
    fresh, stale = [], []
    for i, url in enumerate(urls):
        if i:
            _SLEEP(_RNG.uniform(*PAUSE_BETWEEN))
        cents, why = _read_shop(url, deps, now)
        record(key, "shop", url, now, cents, why)
        (fresh if cents is not None else stale).append((url, cents if cents else why))
    seen = _search(w, deps) if w.get("search") else []
    for url, cents in seen:
        record(key, "search", url, now, cents)
    prev = _state_of(st)
    state = {"ref": prev.get("ref"), "below_on": bool(prev.get("below_on")),
             "fresh": len(fresh), "stale": len(stale), "seen": len(seen),
             "why": "", "low": None, "host": "", "was": None, "pct": 0}
    if urls and not fresh:
        TM._save(job_id, sched, last_state=STATE_PREFIX + json.dumps(state))
        reasons = sorted({REASON_WORDS.get(r, r) for _u, r in stale})
        return 0, "Could not look: no shop's price could be read (" + "; ".join(reasons) + ")."
    if not urls:
        TM._save(job_id, sched, last_state=STATE_PREFIX + json.dumps(state))
        return 0, ""
    url, low = min(fresh, key=lambda x: x[1])
    state.update(low=low, host=host_of(url))
    every = not stale        # every shop answered: the lowest is the whole picture
    tell = 0
    below = w.get("below")
    if below is not None:
        if low < int(round(float(below) * 100)):
            if not state["below_on"]:
                tell, state["why"], state["below_on"] = 1, "below", True
        elif every:
            state["below_on"] = False
    ref = state["ref"]
    pct = w.get("drop_percent")
    if pct and ref is not None and low * 100 <= int(ref) * (100 - int(pct)):
        if not tell:
            tell, state["why"] = 1, "drop"
            state["was"], state["pct"] = int(ref), int(round(100 - low * 100 / int(ref)))
        state["ref"] = low
    elif ref is None or (every and low > int(ref)):
        # The mark is where the price was at the last alert (or the first
        # look), raised when it goes UP - never lowered by a small step, so a
        # price that creeps down a little each time is still told once it is
        # down by the percent in all. Raised only when every shop answered: a
        # cheap shop that failed this time must not lift the mark and then
        # look like a "drop" when it is back.
        state["ref"] = low
    TM._save(job_id, sched, last_state=STATE_PREFIX + json.dumps(state))
    return tell, ""


# --------------------------------------------------------------------------
#   Words: the alert, the line under the watch
# --------------------------------------------------------------------------

def alert_words(w: dict, st: Optional[dict] = None) -> str:
    """The notification - the owner's name for the product, the shop's host
    from the owner's own address, and numbers read by code. Nothing else."""
    s = _state_of(st or {})
    name = w["product"]
    if s.get("low") is None:
        return f"The price of {name} dropped."
    at = f" at {s['host']}" if s.get("host") else ""
    if s.get("why") == "drop" and s.get("was"):
        return (f"The price of {name} dropped {s['pct']}% to {money(s['low'], w)}{at} "
                f"(it was {money(s['was'], w)}).")
    if w.get("below") is not None:
        return (f"The price of {name} is now {money(s['low'], w)}{at} - below your "
                f"{_amount(w['below'], w)}.")
    return f"The price of {name} is now {money(s['low'], w)}{at}."


def note_words(w: dict, st: dict) -> str:
    s = _state_of(st)
    parts = []
    if s.get("low") is not None:
        parts.append(f"Lowest at the last look: {money(s['low'], w)} at {s['host']}.")
    if s.get("stale"):
        n = int(s["stale"])
        parts.append(f"{n} shop{'s' if n != 1 else ''} could not be read then.")
    return " ".join(parts)


# --------------------------------------------------------------------------
#   Asking: "how's the price of X", "list my price watches"
# --------------------------------------------------------------------------

def watches(sched=None) -> list:
    """[(job, watch)] of every product watch on the list (active, paused or
    waiting for its card), oldest first."""
    import jarvis_tellme as TM
    sched = sched or TM._sched()
    out = []
    for j in sched.listed():
        if j.get("kind") != TM.KIND:
            continue
        row, _r, w = TM._watch_of(j["id"], sched)
        if row is not None and (w or {}).get("source") == SOURCE:
            out.append((dict(j, state=row["state"]), w))
    return out


def find(asked: str, sched=None, how: str = "words") -> list:
    """The product watches the owner's words name - newest per product.
    `how`: "exact" (the same name), "words" (every word said is in the name:
    "the sony headphones"), or "words2" (the same, but at least two words, for
    a sentence that may not be about prices at all: "stop watching the game"
    must not stop "Zelda game")."""
    asked_key, n = key_of(asked), len(_words(asked))
    by_key = {}
    for j, w in watches(sched):
        if asked_key == w.get("key") or (
                how != "exact" and (how == "words" or n >= 2)
                and name_matches(asked, w.get("product", ""))):
            by_key[w["key"]] = (j, w)
    return list(by_key.values())


def _pct_words(old: int, new: int) -> str:
    if old <= 0 or old == new:
        return "the same as"
    p = round(abs(new - old) * 100 / old)
    return f"{'down' if new < old else 'up'} {p}% from"


def status_words(w: dict, now: float, waiting: bool = False) -> str:
    """"how's the price of X": from this PC's history only - no network."""
    rows = reads(w["key"])
    name = w["product"]
    if not rows:
        if waiting:
            return f"Your price watch for {name} is waiting for your yes on its card."
        return f"Atlas has not read a price for {name} yet - the first look comes soon."
    shop = [r for r in rows if r["kind"] == "shop"]
    good = [r for r in shop if not r["stale"]]
    lines = []
    last_at = max(r["at"] for r in shop) if shop else None
    if last_at is not None:
        last = [r for r in shop if r["at"] == last_at]
        ok = [r for r in last if not r["stale"]]
        if ok:
            best = min(ok, key=lambda r: r["price_cents"])
            lines.append(f"Lowest now: {money(best['price_cents'], w)} at {best['host']}.")
            others = sorted((r for r in ok if r is not best), key=lambda r: r["price_cents"])
            if others:
                lines.append("Other shops: " + ", ".join(
                    f"{money(r['price_cents'], w)} at {r['host']}" for r in others[:5]) + ".")
        bad = [r for r in last if r["stale"]]
        if bad:
            lines.append("Not read at the last look: " + "; ".join(
                f"{r['host']} ({REASON_WORDS.get(r['reason'], r['reason'])})"
                for r in bad[:5]) + ".")
    if good:
        low = min(good, key=lambda r: (r["price_cents"], r["at"]))
        lines.append(f"Lowest Atlas has seen: {money(low['price_cents'], w)} at "
                     f"{low['host']}, on {time.strftime('%d %b', time.localtime(low['at']))}.")
        now_low = min(r["price_cents"] for r in good if r["at"] == max(x["at"] for x in good))
        week = [r for r in good if now - 9 * 86400 <= r["at"] <= now - 5 * 86400]
        if week:
            then = min(r["price_cents"] for r in week
                       if r["at"] == max(x["at"] for x in week))
            lines.append(f"Since last week: {_pct_words(then, now_low)} "
                         f"{money(then, w)}.")
        else:
            lines.append("Since last week: no reading from a week ago yet.")
    seen = [r for r in rows if r["kind"] == "search" and not r["stale"]
            and r["at"] >= now - 3 * 86400]
    if seen:
        s = min(seen, key=lambda r: r["price_cents"])
        lines.append(f"Seen elsewhere (in search results, not checked): "
                     f"{money(s['price_cents'], w)} at {s['host']}.")
    if not lines:
        lines.append(f"No price for {name} has been read yet.")
    return f"{name}: " + " ".join(lines)


def list_words(sched=None) -> str:
    got = watches(sched)
    if not got:
        return ("You are not tracking any prices. Say \"track the price of <product> at "
                "<shop address>\".")
    lines = []
    for j, w in got:
        shops = len(w.get("urls") or [])
        bits = [f"{shops} shop{'s' if shops != 1 else ''}"]
        if w.get("search"):
            bits.append("search")
        bits.append(f"tells you when it drops {goal_words(w)}")
        if j.get("state") == "waiting":
            bits.append("waiting for your yes")
        lines.append(f"- {w['product']}: " + ", ".join(bits) + ".")
    return "Your price watches:\n" + "\n".join(lines)


# --------------------------------------------------------------------------
#   Chat: the sentences, and what each does
# --------------------------------------------------------------------------

_URL = r"https?://[^\s,]+"
_TRACK = re.compile(
    r"(?:please\s+)?(?:track|watch|follow|monitor|keep\s+(?:an\s+)?eye\s+on)\s+"
    r"(?:the\s+)?prices?\s+(?:of|for|on)\s+(?P<rest>.+)")
_ADD = re.compile(
    r"(?:please\s+)?(?:add|also\s+watch|also\s+check)\s+(?P<urls>" + _URL
    + r"(?:\s*(?:,|and)\s*" + _URL + r")*)\s+(?:to|for)\s+"
    r"(?:my\s+|the\s+)?(?:price\s+watch\s+(?:for|of|on)\s+)?(?P<name>.+)")
_HOW = re.compile(
    r"(?:how's|how\s+is|hows|what's|what\s+is|whats)\s+the\s+price\s+(?:of|for|on)\s+"
    r"(?P<name>.+?)(?:\s+(?:doing|now|today|looking))?\??"
    r"|(?:any\s+)?price\s+(?:news|update)\s+(?:on|for)\s+(?P<name2>.+?)\??")
_STOP_RX = re.compile(
    r"(?:stop|quit)\s+(?:tracking|watching|following|monitoring)\s+(?:the\s+)?"
    r"price\s+(?:of|for|on)\s+(?P<name>.+)"
    r"|(?:stop|delete|remove|cancel)\s+(?:my\s+|the\s+)?price\s+watch\s+(?:for|of|on)\s+"
    r"(?P<name2>.+)"
    r"|(?:stop|quit)\s+(?:tracking|watching)\s+(?P<maybe>.+)")
_LIST = re.compile(
    r"(?:list|show)\s+(?:me\s+)?(?:all\s+)?(?:of\s+)?my\s+price\s+(?:watch(?:es)?|tracking)"
    r"|(?:what|which)\s+(?:prices|products)\s+am\s+i\s+(?:tracking|watching)"
    r"|(?:what|which)\s+price\s+watches\s+do\s+i\s+have")
_BELOW = re.compile(r"\s+(?:if\s+it\s+(?:goes|drops|falls)\s+|when\s+it\s+(?:goes|drops|falls)\s+)?"
                    r"(?:below|under|beneath|less\s+than)\s+(?P<cur>[£$€])?\s*"
                    r"(?P<n>\d[\d,.]*)(?:\s*(?:dollars|pounds|euros|bucks))?")
_PCT = re.compile(r"\s+(?:if|when)\s+it\s+(?:drops|falls|goes\s+down)\s+(?:by\s+)?"
                  r"(?P<p>\d{1,2})\s*(?:%|percent|per\s+cent)")
_SEARCH = re.compile(r"\s+(?:(?:and\s+)?(?:using|with|by)\s+(?:a\s+)?(?:web\s+)?search(?:ing)?"
                     r"|and\s+search\s+(?:for\s+it|the\s+web|online)|everywhere|online)")
_TAIL = re.compile(r"\s+(?:at|on|from)\s+(?=" + _URL + r")")


def _restore(original: str, part: str) -> str:
    """The owner's own spelling of `part` (the sentence is matched lower case)."""
    i = str(original).casefold().find(part.casefold())
    return str(original)[i:i + len(part)] if i >= 0 else part


def match(s: str, original: str) -> Optional[dict]:
    """The chat sentence as {"do": ...} - or None. `s` is the normalised,
    lower-case sentence; `original` keeps the owner's spelling."""
    s = s.strip().rstrip(".!")
    if _LIST.fullmatch(s):
        return {"do": "list"}
    m = _HOW.fullmatch(s)
    if m:
        name = (m.group("name") or m.group("name2") or "").strip()
        return {"do": "status", "name": _restore(original, name)} if name else None
    m = _STOP_RX.fullmatch(s)
    if m:
        name = (m.group("name") or m.group("name2") or "").strip()
        if name:
            return {"do": "stop", "name": _restore(original, name)}
        maybe = (m.group("maybe") or "").strip()
        if maybe and "://" not in maybe:
            return {"do": "stop", "name": _restore(original, maybe), "only_if_known": True}
        return None
    m = _ADD.fullmatch(s)
    if m:
        urls = [_restore(original, u) for u in re.findall(_URL, m.group("urls"))]
        name = m.group("name").strip()
        if re.fullmatch(r"(?:my\s+)?(?:news\s+)?feeds?|(?:my\s+)?(?:reading\s+)?list.*", name):
            return None
        # "add <url> to my playlist" is not ours: only a product already
        # watched, or a sentence that says "price watch", is.
        return {"do": "add", "urls": urls, "name": _restore(original, name),
                "only_if_known": "price watch" not in s}
    m = _TRACK.fullmatch(s)
    if not m:
        return None
    rest = m.group("rest")
    f = {"do": "track", "below": None, "currency": "", "drop_percent": None,
         "search": False}
    b = _BELOW.search(rest)
    if b:
        f["below"], f["currency"] = b.group("n"), b.group("cur") or ""
        rest = rest[:b.start()] + rest[b.end():]
    p = _PCT.search(rest)
    if p:
        f["drop_percent"] = int(p.group("p"))
        rest = rest[:p.start()] + rest[p.end():]
    q = _SEARCH.search(rest)
    if q:
        f["search"] = True
        rest = rest[:q.start()] + rest[q.end():]
    urls = re.findall(_URL, rest)
    f["urls"] = [_restore(original, u) for u in urls]
    t = _TAIL.search(rest)
    name = rest[:t.start()] if t else re.split(_URL, rest)[0]
    name = re.sub(r"\s+(?:and|,)\s*$", "", name.strip()).strip()
    if not name:
        return None
    f["name"] = _restore(original, name)
    return f


def _setup_words(j: dict, w: dict) -> str:
    import jarvis_schedule as S
    rule = j.get("rule") or {}
    how = f"about {S.rule_words(rule)}" if rule else "about twice a day"
    shops = len(w["urls"])
    what = f"{shops} shop{'s' if shops != 1 else ''}" + (" and a web search" if w["search"]
                                                          else "")
    return (f"That needs your yes on the approval card, which lists every shop. Then Atlas "
            f"checks {what} for {w['product']} {how} and tells you when it drops "
            f"{goal_words(w)}.")


def chat(f: dict, sched=None) -> Optional[tuple]:
    """(reply, [job ids], private) for a matched sentence - or None when it
    is not about a price watch after all (\"stop tracking my run\")."""
    import jarvis_schedule as S
    import jarvis_tellme as TM
    sched = sched or TM._sched()
    do = f.get("do")
    if do == "list":
        return list_words(sched), [], True
    if do == "status":
        got = find(f["name"], sched)
        if not got:
            # "what's the price of bitcoin" is a question for the web, not a
            # watch: only a product being tracked is answered here.
            return None
        if len(got) > 1:
            return ("That could be " + " or ".join(w["product"] for _j, w in got)
                    + " - say which.", [], True)
        j, w = got[0]
        return status_words(w, sched.now(), waiting=j.get("state") == "waiting"), [], True
    if do == "stop":
        got = find(f["name"], sched, "words2" if f.get("only_if_known") else "words")
        if not got:
            if f.get("only_if_known"):
                return None
            return f"You are not tracking the price of {f['name']}.", [], False
        if len(got) > 1:
            return ("That could be " + " or ".join(w["product"] for _j, w in got)
                    + " - say which.", [], True)
        key = got[0][1]["key"]
        gone = 0
        for j, w in watches(sched):
            if w.get("key") == key:
                code, _body = sched.delete(j["id"])
                gone += 1 if code == 200 else 0
        name = got[0][1]["product"]
        return (f"Stopped tracking the price of {name}. Its price history stays on this PC, "
                "so tracking it again carries on from it.", [], False)
    if do == "add":
        got = find(f["name"], sched, "words2" if f.get("only_if_known") else "words")
        if len(got) > 1:
            return ("That could be " + " or ".join(w["product"] for _j, w in got)
                    + " - say which.", [], True)
        if got:
            old = got[0][1]
            watch = dict(old, urls=list(old["urls"]) + list(f["urls"]), replaces=True)
        elif f.get("only_if_known"):
            return None
        else:
            watch = {"product": f["name"], "urls": f["urls"]}
        return _add(watch, sched)
    if do == "track":
        # The same name only: "track the price of headphones at <url>" is a
        # new product, not more shops for "Sony headphones".
        got = find(f["name"], sched, "exact")
        if not got and not f["urls"] and not f.get("search"):
            try:
                name = clean_name(f.get("name"))
            except ValueError:
                name = "it"
            return (f"Which shops? Paste a link to {name} on each shop's page, like \"track "
                    f"the price of {name} at https://...\" (add more later with \"add "
                    f"<address> to {name}\"). Or say \"track the price of {name} using "
                    "search\" and Atlas will note the prices your own SearXNG search shows - "
                    "those are only shown when you ask, never an alert.", [], False)
        watch = {"product": f["name"], "urls": f["urls"], "search": f.get("search"),
                 "below": f.get("below"), "currency": f.get("currency") or "",
                 "drop_percent": f.get("drop_percent")}
        if got:
            if len(got) > 1:
                return ("That could be " + " or ".join(w["product"] for _j, w in got)
                        + " - say which.", [], True)
            old = got[0][1]
            watch = dict(old, urls=list(old["urls"]) + list(f["urls"]), replaces=True,
                         search=bool(old.get("search") or f.get("search")))
            for k in ("below", "drop_percent"):
                if f.get(k) is not None:
                    watch[k] = f[k]
            if f.get("currency"):
                watch["currency"] = f["currency"]
        return _add(watch, sched)
    return None


def _add(watch: dict, sched) -> tuple:
    import jarvis_schedule as S
    import jarvis_tellme as TM
    watch = dict(watch, source=SOURCE)
    try:
        w = check_watch(watch)
        # The later looks' times move by a random few minutes (the first is
        # when the card is approved), so watches never fire on one tick.
        start = sched.now() - _RNG.uniform(0, START_JITTER_MINUTES) * 60
        j = TM.add(w, source="quick", sched=sched, forever=True, start=start)
    except (ValueError, OverflowError) as exc:
        return S._sentence(exc), [], False
    return _setup_words(j, w), [j["id"]], False


def count_for_cap(listed_watches: list, key: str) -> int:
    """How many OTHER products are watched (the same product's older watch,
    about to be replaced, does not count)."""
    return len({w.get("key") for w in listed_watches
                if w.get("source") == SOURCE and w.get("key") != key})
