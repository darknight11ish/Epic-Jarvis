"""jarvis_play_queue.py - "play this video, then that song, then pause 5 minutes".

One sentence with several things to play, played in order. The owner asked for
it on 2026-12-27. This file is the PC's half; the phone plays its own queues
itself (jarvis-client, data/PlayQueue.kt), and both read sentences the same
way - contract/play-queue-cases.json is the shared table.

GENERIC ON PURPOSE (the owner, the same day: a simple app should not need its
own integration). Nothing here talks to YouTube's, Tidal's or Spotify's own
API. It opens an ordinary web address in the default browser, then watches
what Windows says is playing (jarvis_media.players - every player reports
there) to know when a thing has ended. The only per-app knowledge is the
address of each site's search page.

WHAT THAT COSTS, PLAINLY. A thing given as a LINK starts by itself. A thing
given by NAME opens that site's search page, and the owner clicks the one they
mean; the queue sees it start and carries on from there. Nothing here clicks.

THE PERMISSION. The same as "Music/video control on the PC: no card, only
from the owner's own words" (2026-09-27): no model tool, so the model cannot
start a queue and outside text cannot reach one. The sentence is the yes for
that one named job. It is held in memory only (it dies when Atlas restarts),
ends by itself after MAX_AGE_S, lists what it played, and "stop the queue"
ends it at once. Titles of what is playing are outside text: they are compared
to tell when a thing ends, and never said, saved or learned.
"""
from __future__ import annotations

import os
import re
import threading
import time
import webbrowser
from dataclasses import dataclass, field
from typing import Callable, Optional
from urllib.parse import quote, urlsplit

MAX_ITEMS = 20
MAX_QUERY = 120
MAX_SENTENCE = 1500       # longer than this is a paste, not a queue
MAX_WAIT_S = 4 * 3600
MAX_AGE_S = 6 * 3600
POLL_S = 1.0

#: How long after opening a thing before the queue says it is waiting for the
#: owner to start it (it keeps watching either way).
START_GRACE_S = 20.0
#: A first track no longer than this, followed at once by another in the same
#: player, is taken for an advert and not for the thing asked for.
ADVERT_MAX_S = 65.0
MAX_ADVERTS = 3
NEAR_END_S = 2.5
GONE_S = 5.0

# --------------------------------------------------------------------------
#   Reading a sentence
# --------------------------------------------------------------------------

KNOWN_APPS = ("youtube music", "youtube", "tidal", "spotify")
_ALIASES = {"yt music": "youtube music", "you tube music": "youtube music",
            "youtube-music": "youtube music", "you tube": "youtube"}

_SEARCH_PAGES = {
    "youtube": "https://www.youtube.com/results?search_query={q}",
    "youtube music": "https://music.youtube.com/search?q={q}",
    "tidal": "https://listen.tidal.com/search?q={q}",
    "spotify": "https://open.spotify.com/search/{q}",
}
_LINK_HOSTS = {
    "youtube.com": "youtube", "www.youtube.com": "youtube", "m.youtube.com": "youtube",
    "youtu.be": "youtube", "music.youtube.com": "youtube music",
    "tidal.com": "tidal", "listen.tidal.com": "tidal", "open.spotify.com": "spotify",
}

_NUMBERS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
            "seven": 7, "eight": 8, "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20,
            "thirty": 30, "forty": 40, "forty five": 45, "forty-five": 45, "sixty": 60}
_UNITS = {"second": 1, "sec": 1, "minute": 60, "min": 60, "hour": 3600, "hr": 3600}
_NUM = r"(?:\d{1,4}|" + "|".join(sorted(_NUMBERS, key=len, reverse=True)) + ")"
_DUR = r"(half an hour|" + _NUM + r"[\s-]*(?:second|sec|minute|min|hour|hr)s?)"
_WAIT = re.compile(
    r"(?:and )?(?:"
    r"(?:pause|wait|stop|break|rest)(?: the (?:music|queue))?(?: for)? " + _DUR +
    r"(?: break| pause)?|"
    r"(?:take |have )?(?:a )?" + _DUR + r"[\s-](?:break|pause)|"
    r"(?:take|have) a (?:break|pause) (?:for |of )" + _DUR + r")", re.I)

_LEAD = re.compile(
    r"^(?:(?:hey|ok|okay)[ ,]+atlas[ ,:]+|atlas[,:] +)?"
    r"(?:(?:can|could|would|will) you +|please +|i(?:'d| would) like you to +|i want you to +)*", re.I)
_INTRO = re.compile(r"^(?:set up|make|start|create|queue up|queue)(?: a| this| the)?"
                    r"(?: play)? queue(?: of| with)? *[:,-] *", re.I)
_TAIL = re.compile(r"(?:[ ,]+(?:please|for me|thanks|thank you))+$", re.I)
_TARGET_END = re.compile(r"[ ,]+on (?:my |the )?(phone|pc|computer|desktop|laptop)$", re.I)
_TARGET_START = re.compile(r"^on (?:my |the )?(phone|pc|computer|desktop|laptop)[ ,]+", re.I)
_SPLIT = re.compile(r"((?:\s*[,.;]\s*|\s+)(?:and\s+after\s+that|and\s+then|then|after\s+that|"
                    r"afterwards|followed\s+by)\b[ ,]*)", re.I)
_VERB = re.compile(r"^(?:and )?(?:play|watch|listen to|put on|queue up|queue)(?: me)? +", re.I)
_BARE_VERB = re.compile(r"(?:and )?(?:play|watch|listen to|put on|queue up|queue)", re.I)
_BACKGROUND = re.compile(r" *\b(?:in the background|in background|with the screen off)\b", re.I)
_LINK = re.compile(r"(?:https?://|www\.|youtu\.be/|(?:music\.|m\.)?youtube\.com/|"
                   r"(?:listen\.)?tidal\.com/|open\.spotify\.com/)\S+", re.I)
_MEDIA_WORD = re.compile(r"\b(song|track|video|playlist|album|podcast|music)s?\b", re.I)


@dataclass
class Item:
    kind: str                   # "play" | "wait"
    app: str = ""               # "" when none was named
    query: str = ""             # the words to look for; "" when a link was given
    link: str = ""
    video: bool = False
    seconds: int = 0

    def words(self) -> str:
        if self.kind == "wait":
            return "pause for " + _say_seconds(self.seconds)
        what = self.link or f"“{self.query}”"
        where = f" on {_app_name(self.app)}" if self.app else ""
        return what + where


def _app_name(app: str) -> str:
    return {"youtube": "YouTube", "youtube music": "YouTube Music", "tidal": "Tidal",
            "spotify": "Spotify"}.get(app, app.title())


def _say_seconds(n: int) -> str:
    for size, word in ((3600, "hour"), (60, "minute"), (1, "second")):
        if n >= size and n % size == 0:
            k = n // size
            return f"{k} {word}{'' if k == 1 else 's'}"
    return f"{n} seconds"


def _seconds(words: str) -> int:
    words = words.lower().strip()
    if words == "half an hour":
        return 1800
    m = re.fullmatch(r"(" + _NUM + r")[\s-]*(second|sec|minute|min|hour|hr)s?", words)
    if not m:
        return 0
    n = int(m.group(1)) if m.group(1).isdigit() else _NUMBERS[m.group(1)]
    return n * _UNITS[m.group(2)]


def _app_end(apps) -> "re.Pattern":
    names = sorted(set(apps) | set(_ALIASES), key=len, reverse=True)
    return re.compile(r"(?:^| )(?:on|in|from|with|using|through|via) (?:the |my )?("
                      + "|".join(re.escape(a) for a in names) + r")(?: app)?$", re.I)


def _play_step(chunk: str, apps, need_marker: bool) -> Optional[Item]:
    """One thing to play, or None when `chunk` does not read like one.
    `need_marker`: a chunk with no play word must show it is about something
    to play (a link, an app, "song"/"video", or "<title> by <artist>")."""
    text = chunk.strip(" ,.;")
    had_verb = bool(_VERB.match(text))
    text = _VERB.sub("", text, count=1)
    if not had_verb and re.match(r"(?:by|and|stop|tell|set|remind|send|open|turn|add|what|"
                                 r"when|why|how|is|are|do|does)\b", text, re.I):
        return None
    text = _BACKGROUND.sub("", text).strip(" ,.;")
    link = ""
    m = _LINK.search(text)
    if m:
        link = m.group(0).rstrip(".,;:!?)\"'")
        if not link.lower().startswith("http"):
            link = "https://" + link
        text = (text[:m.start()] + text[m.end():]).strip(" ,.;")
    app = ""
    m = _app_end(apps).search(text)
    if m:
        app = m.group(1).lower()
        text = text[:m.start()].strip(" ,.;")
    text, lead_app, word = _strip_lead(text, apps)
    app = app or lead_app
    app = _ALIASES.get(app, app)
    if link and not app:
        app = _LINK_HOSTS.get((urlsplit(link).hostname or "").lower(), "")
    query = "" if link else text.strip(" ,.;\"'“”")
    marked = bool(link or app or word or _MEDIA_WORD.search(chunk))
    if not had_verb:
        if need_marker and not (marked or re.search(r"\S by \S", text)):
            return None
        if not query and not link and not word:
            return None
    video = word == "video" or app == "youtube"
    if video and not app:
        app = "youtube"
    return Item("play", app=app, query=query[:MAX_QUERY], link=link, video=video)


def _strip_lead(text: str, apps):
    """"this other song", "the YouTube video how to ..." -> the words left, the
    app named there, and the media word."""
    names = sorted(set(apps) | set(_ALIASES), key=len, reverse=True)
    m = re.match(r"(?:(this|that|the|my|a|an|another|some) +)?(other +)?(?:("
                 + "|".join(re.escape(a) for a in names) +
                 r") +)?(song|track|video|playlist|album|podcast|music)\b"
                 r"( +(?:called|named|titled|of))?[ :,-]*", text, re.I)
    if not m:
        return text, "", ""
    det, other, app, word, called = m.groups()
    rest = text[m.end():]
    if app or called or other or not rest or (det or "").lower() in ("this", "that", "another"):
        return rest, (app or "").lower(), word.lower()
    return text, "", word.lower()


def _clean(text) -> str:
    t = " ".join(str(text or "").replace("’", "'").split()).strip()
    t = t.rstrip(" .!?")
    t = _LEAD.sub("", t)
    return _TAIL.sub("", t).rstrip(" .!?")


def target_of(text) -> tuple:
    """("pc" | "phone" | "", the sentence without those words)."""
    t = _clean(text)
    for pattern in (_TARGET_START, _TARGET_END):
        m = pattern.search(t)
        if m:
            where = "phone" if m.group(1).lower() == "phone" else "pc"
            return where, (t[:m.start()] + t[m.end():]).strip(" ,")
    return "", t


def _chunks(text: str) -> list:
    """Split at "then" / "after that", never inside quotes, and never where
    the words are part of a title ("Now and Then by The Beatles")."""
    quoted: list = []

    def hide(m):
        quoted.append(m.group(0))
        return f"\x00{len(quoted) - 1}\x00"

    hidden = re.sub(r"\"[^\"]*\"|“[^”]*”", hide, text)
    parts = _SPLIT.split(hidden)
    out = [parts[0]]
    for sep, chunk in zip(parts[1::2], parts[2::2]):
        if (re.match(r"by\b", chunk, re.I) or _BARE_VERB.fullmatch(out[-1].strip())
                or re.search(r"\band$", out[-1], re.I)):
            out[-1] += sep + chunk
        else:
            out.append(chunk)
    return [re.sub("\x00(\\d+)\x00", lambda m: quoted[int(m.group(1))], c).strip(" ,.;")
            for c in out]


def _steps(chunks: list, apps, first_needs_verb: bool):
    """Items for every chunk, or None when any chunk is not a step."""
    items: list = []
    for i, chunk in enumerate(chunks):
        wait = _WAIT.fullmatch(chunk)
        if wait:
            words = next(g for g in wait.groups() if g)
            items.append(Item("wait", seconds=_seconds(words)))
            continue
        if i == 0 and first_needs_verb and not _VERB.match(chunk):
            return None
        item = _play_step(chunk, apps, need_marker=not (i == 0 and first_needs_verb))
        if item is None:
            return None
        if not item.app and not item.link:
            # A song with no app named plays where the last one did.
            last = next((p for p in reversed(items) if p.kind == "play" and not p.video), None)
            item.app = last.app if last else ""
        items.append(item)
    return items


def _problem(items: list) -> Optional[tuple]:
    """(code, 1-based number) for the first thing that cannot be queued."""
    if len(items) > MAX_ITEMS:
        return "too_many", MAX_ITEMS + 1
    for n, item in enumerate(items, 1):
        if item.kind == "play" and not item.query and not item.link:
            return "need_name", n
        if item.kind == "wait" and not 0 < item.seconds <= MAX_WAIT_S:
            return "wait_too_long", n
    return None


def parse(text, apps=KNOWN_APPS) -> Optional[dict]:
    """The queue a sentence asks for: {"items": [...]} or {"problem", "number"},
    or None when it is not asking for one."""
    if len(str(text or "")) > MAX_SENTENCE:
        return None
    _where, t = target_of(text)
    intro = _INTRO.match(t)
    if intro:
        t = t[intro.end():]
    chunks = _chunks(t)
    if len(chunks) < 2 and not intro:
        return None
    items = _steps(chunks, apps, first_needs_verb=not intro)
    if not items or not any(i.kind == "play" for i in items):
        return None
    if not intro:
        named = any(i.kind == "play" and (i.app or i.link) for i in items)
        # "play chess then pause for 5 minutes" is no queue; nor is a sentence
        # that starts with a pause and never says where to play.
        if not named and (items[0].kind == "wait" or not any(
                i.kind == "play" and _MEDIA_WORD.search(c) for i, c in zip(items, chunks))):
            return None
    bad = _problem(items)
    if bad:
        return {"problem": bad[0], "number": bad[1], "items": items}
    return {"items": items}


_WORD_Q = r"(?:the |my )?(?:play ?)?queue"
_PLAYQ = r"(?:the |my )?play ?queue"
_SKIP = re.compile(r"(?:skip|next)(?: (?:this|that|it|this one|one|the next one))?"
                   r"(?: (?:song|track|video|pause|break))?(?: please)?", re.I)


def control_of(text, running: bool, apps=KNOWN_APPS) -> Optional[tuple]:
    """("skip",) ("stop",) ("list",) ("remove", n) ("add", [items]) or None.
    While no queue runs, only a sentence that says "play queue" is ours."""
    if len(str(text or "")) > MAX_SENTENCE:
        return None
    _where, t = target_of(text)
    q = _WORD_Q if running else _PLAYQ
    if running and _SKIP.fullmatch(t):
        return ("skip",)
    if re.fullmatch(r"(?:stop|cancel|end|clear|quit) " + q, t, re.I):
        return ("stop",)
    if re.fullmatch(r"(?:(?:what'?s|what is) (?:in|on) |show(?: me)? |list )" + q, t, re.I):
        return ("list",)
    m = re.fullmatch(r"(?:remove|delete|drop) (?:number |item )?(\d{1,2}|" +
                     "|".join(k for k in _NUMBERS if " " not in k) + r") from " + q, t, re.I)
    if m:
        word = m.group(1).lower()
        return ("remove", int(word) if word.isdigit() else _NUMBERS[word])
    m = re.fullmatch(r"add (.+) to " + q, t, re.I)
    if m:
        items = _steps(_chunks(m.group(1)), apps, first_needs_verb=False)
        if items and not _problem(items):
            return ("add", items)
    return None


# --------------------------------------------------------------------------
#   The queue itself - no clock, no Windows: tick() is told both
# --------------------------------------------------------------------------

@dataclass
class Queue:
    items: list
    created: float
    index: int = 0
    phase: str = "idle"          # idle | starting | waiting_you | playing | pausing | done | stopped
    since: float = 0.0
    baseline: dict = field(default_factory=dict)
    player: str = ""
    title: str = ""
    seen_at: float = 0.0
    duration: float = 0.0
    furthest: float = 0.0
    adverts: int = 0
    gone_since: float = 0.0
    stopped_since: float = 0.0

    @property
    def active(self) -> bool:
        return self.phase not in ("done", "stopped")

    def current(self) -> Optional[Item]:
        return self.items[self.index] if self.active and self.index < len(self.items) else None

    # Each of these returns a list of actions: ("open", item) / ("pause", player).

    def begin(self, now: float, players: list) -> list:
        item = self.current()
        if item is None:
            self.phase = "done"
            return []
        self.since = now
        self.player, self.title, self.adverts = "", "", 0
        self.gone_since = self.stopped_since = 0.0
        if item.kind == "wait":
            self.phase = "pausing"
            return []
        self.phase = "starting"
        self.baseline = {p["app"]: p["title"] for p in players if p.get("playing")}
        return [("open", item)]

    def _leave(self) -> list:
        return [("pause", self.player)] if self.player else []

    def advance(self, now: float, players: list) -> list:
        acts = self._leave()
        self.index += 1
        return acts + self.begin(now, players)

    def stop(self) -> list:
        acts = self._leave() if self.active else []
        self.phase = "stopped"
        return acts

    def remove(self, number: int, now: float, players: list) -> Optional[list]:
        """Take item `number` (1-based) out. None when there is no such item."""
        i = number - 1
        if not self.active or not 0 <= i < len(self.items):
            return None
        if i == self.index:
            acts = self._leave()
            del self.items[i]
            return acts + self.begin(now, players)
        del self.items[i]
        if i < self.index:
            self.index -= 1
        return []

    def _track(self, p: dict, now: float) -> None:
        self.player, self.title = p["app"], p["title"]
        self.phase, self.seen_at = "playing", now
        self.duration = float(p.get("duration_s") or 0.0)
        self.furthest = float(p.get("position_s") or 0.0)
        self.gone_since = self.stopped_since = 0.0

    def tick(self, now: float, players: list) -> list:
        if not self.active:
            return []
        if now - self.created > MAX_AGE_S:
            return self.stop()
        item = self.current()
        if item is None:
            self.phase = "done"
            return []
        if self.phase == "pausing":
            return self.advance(now, players) if now - self.since >= item.seconds else []
        if self.phase in ("starting", "waiting_you"):
            for p in players:
                if p.get("playing") and p.get("title") and self.baseline.get(p["app"]) != p["title"]:
                    self._track(p, now)
                    return []
            if self.phase == "starting" and now - self.since > START_GRACE_S:
                self.phase = "waiting_you"
            return []
        return self._tick_playing(now, players)

    def _tick_playing(self, now: float, players: list) -> list:
        p = next((x for x in players if x.get("app") == self.player), None)
        if p is None:
            self.gone_since = self.gone_since or now
            return self.advance(now, players) if now - self.gone_since >= GONE_S else []
        self.gone_since = 0.0
        short = 0 < self.duration <= ADVERT_MAX_S
        may_be_advert = self.adverts < MAX_ADVERTS and now - self.seen_at <= ADVERT_MAX_S + 5 \
            and (short or self.duration <= 0)
        if p.get("title") and p["title"] != self.title:
            if may_be_advert and p.get("playing"):
                self.adverts += 1
                self._track(p, now)
                return []
            return self.advance(now, players)
        length = float(p.get("duration_s") or 0.0)
        if length and self.duration and abs(length - self.duration) > 2.0:
            self.furthest = 0.0          # same name, another recording (an advert ended)
        self.duration = length or self.duration
        position = float(p.get("position_s") or 0.0)
        self.furthest = max(self.furthest, position)
        near_end = self.duration > 0 and self.furthest >= self.duration - NEAR_END_S
        if p.get("playing"):
            self.stopped_since = 0.0
            # A short track might be an advert: let the player move on first.
            if near_end and not (self.duration <= ADVERT_MAX_S and self.adverts < MAX_ADVERTS):
                return self.advance(now, players)
            return []
        if self.duration > 0 and self.furthest >= self.duration - 2 * NEAR_END_S:
            self.stopped_since = self.stopped_since or now
            if now - self.stopped_since >= 2.0:
                return self.advance(now, players)
        return []        # paused by the owner: wait for them


# --------------------------------------------------------------------------
#   The real world: open an address, read and pause the PC's players
# --------------------------------------------------------------------------

def address_of(item: Item) -> str:
    """The https address to open for `item`, or "" when this PC will not."""
    if item.link:
        parts = urlsplit(item.link)
        ok = parts.scheme == "https" and (parts.hostname or "").lower() in _LINK_HOSTS
        return item.link if ok else ""
    page = _SEARCH_PAGES.get(item.app or "youtube music")
    return page.format(q=quote(item.query, safe="")) if page else ""


def _default_open(address: str) -> bool:
    try:
        if os.name == "nt":
            os.startfile(address)                  # noqa: S606 - our own https address
            return True
        return webbrowser.open(address)
    except Exception:                              # noqa: BLE001
        return False


def _default_players() -> list:
    import jarvis_media
    out = []
    for p in jarvis_media.players().get("players") or []:
        position = float(p.get("position_s") or 0.0)
        if p.get("playing"):
            position += float(p.get("age_s") or 0.0) * float(p.get("rate") or 1.0)
        out.append(dict(p, position_s=position))
    return out


def _default_pause(player: str) -> None:
    import jarvis_media
    jarvis_media.pause_app(player)


@dataclass
class Deps:
    open: Callable[[str], bool] = _default_open
    players: Callable[[], list] = _default_players
    pause: Callable[[str], None] = _default_pause
    clock: Callable[[], float] = time.monotonic
    #: False in a test: nothing runs by itself, the test calls tick().
    thread: bool = True


DEPS = Deps()
_LOCK = threading.RLock()
_QUEUE: Optional[Queue] = None
_THREAD: Optional[threading.Thread] = None


def _players(deps: Deps) -> list:
    try:
        return [p for p in deps.players() if isinstance(p, dict) and p.get("app")]
    except Exception:                              # noqa: BLE001
        return []


def _do(actions: list, deps: Deps) -> None:
    for kind, what in actions:
        try:
            if kind == "open":
                address = address_of(what)
                if address:
                    deps.open(address)
            else:
                deps.pause(what)
        except Exception:                          # noqa: BLE001 - the queue carries on
            pass


def tick(deps: Optional[Deps] = None) -> None:
    deps = deps or DEPS
    with _LOCK:
        if _QUEUE is None or not _QUEUE.active:
            return
    players = _players(deps)                       # outside the lock: Windows can be slow
    with _LOCK:
        acts = _QUEUE.tick(deps.clock(), players) if _QUEUE else []
    _do(acts, deps)


def _run(deps: Deps) -> None:
    global _THREAD
    while True:
        time.sleep(POLL_S)
        tick(deps)
        with _LOCK:
            if _QUEUE is None or not _QUEUE.active:
                _THREAD = None
                return


def _start_thread(deps: Deps) -> None:
    global _THREAD
    if deps.thread and _THREAD is None:
        _THREAD = threading.Thread(target=_run, args=(deps,), name="play-queue", daemon=True)
        _THREAD.start()


def running() -> bool:
    with _LOCK:
        return _QUEUE is not None and _QUEUE.active


def stop(deps: Optional[Deps] = None) -> bool:
    """Ends the queue and pauses what it started. True when one was running."""
    deps = deps or DEPS
    with _LOCK:
        if _QUEUE is None or not _QUEUE.active:
            return False
        acts = _QUEUE.stop()
    _do(acts, deps)
    return True


# --------------------------------------------------------------------------
#   What the owner reads
# --------------------------------------------------------------------------

NEED_PHONE = ("Your phone plays queues by itself, so say that to Atlas on your phone. If you "
              "just did, update the phone app. To play it on this PC, add “on my PC”.")
SAY_ON_PHONE = "Say that to Atlas on your phone, and the phone plays it there."
NOTHING = "No play queue is running on this PC."


def _problem_words(code: str, number: int, items: list) -> str:
    if code == "too_many":
        return f"A play queue holds {MAX_ITEMS} things at most, so I didn't start it."
    if code == "wait_too_long":
        return f"A pause in the queue can be 4 hours at most (number {number}), so I didn't start it."
    what = "video" if 0 < number <= len(items) and items[number - 1].video else "song"
    return (f"I need the name or a link for number {number}, the {what}. Say it like: play lofi "
            "beats on YouTube, then Yellow by Coldplay on Tidal, then pause for 5 minutes.")


def listing() -> str:
    with _LOCK:
        if _QUEUE is None or not _QUEUE.active:
            return NOTHING
        lines = []
        for n, item in enumerate(_QUEUE.items, 1):
            mark = "done" if n - 1 < _QUEUE.index else "now" if n - 1 == _QUEUE.index else "next"
            lines.append(f"{n}. {item.words()} ({mark})")
        tail = ""
        if _QUEUE.phase == "waiting_you":
            tail = ("\n\nI'm waiting for number %d to start. Click it in your browser, or say "
                    "“skip”." % (_QUEUE.index + 1))
        return "Play queue on this PC:\n" + "\n".join(lines) + tail


def _started_words(items: list) -> str:
    said = "Started a play queue on this PC:\n" + "\n".join(
        f"{n}. {i.words()}" for n, i in enumerate(items, 1))
    if any(i.kind == "play" and not i.link for i in items):
        said += ("\n\nThings given by name open a search page: click the one you want, and I "
                 "carry on when it ends.")
    return said + "\n\nSay “skip”, “stop the queue” or “what's in the queue”."


def _start(items: list, deps: Deps) -> str:
    global _QUEUE
    bad = [n for n, i in enumerate(items, 1) if i.kind == "play" and not address_of(i)]
    if bad:
        return (f"On this PC I can only queue YouTube, YouTube Music, Tidal and Spotify, so I "
                f"didn't start it (number {bad[0]}).")
    stop(deps)
    with _LOCK:
        _QUEUE = Queue(items=items, created=deps.clock())
        for item in items:
            if item.kind == "play" and not item.app and not item.link:
                item.app = "youtube music"
    players = _players(deps)
    # Whatever is already playing is paused, so there are not two sounds at once
    # and its next track is not mistaken for the first thing in the queue.
    _do([("pause", p["app"]) for p in players if p.get("playing")], deps)
    with _LOCK:
        acts = _QUEUE.begin(deps.clock(), players)
    _do(acts, deps)
    _start_thread(deps)
    return _started_words(items)


def answer(text, *, surface: str = "hud", deps: Optional[Deps] = None) -> Optional[str]:
    """What to say to a play-queue sentence, having done it; None when the
    sentence is not one. `surface`: "phone" or "hud", who is asking."""
    deps = deps or DEPS
    where, _t = target_of(text)
    active = running()
    command = control_of(text, active)
    if command is not None:
        if where == "phone" and surface != "phone":
            return SAY_ON_PHONE
        if not active and command[0] != "add":
            return NOTHING
        if command[0] == "skip":
            players = _players(deps)
            with _LOCK:
                acts = _QUEUE.advance(deps.clock(), players)
                done = not _QUEUE.active
            _do(acts, deps)
            return "Skipped. That was the last one." if done else "Skipped."
        if command[0] == "stop":
            stop(deps)
            return "Stopped the play queue."
        if command[0] == "list":
            return listing()
        if command[0] == "remove":
            players = _players(deps)
            with _LOCK:
                acts = _QUEUE.remove(command[1], deps.clock(), players)
            if acts is None:
                return f"There is no number {command[1]} in the queue."
            _do(acts, deps)
            return "Removed. " + listing()
        added = command[1]
        if not active:
            return NEED_PHONE if surface == "phone" and where != "pc" else _start(added, deps)
        if any(i.kind == "play" and not i.app and not i.link for i in added):
            for item in added:
                item.app = item.app or ("youtube music" if item.kind == "play" else "")
        with _LOCK:
            if len(_QUEUE.items) + len(added) > MAX_ITEMS:
                return f"A play queue holds {MAX_ITEMS} things at most."
            _QUEUE.items.extend(added)
        return "Added. " + listing()
    got = parse(text)
    if got is None:
        return None
    if surface == "phone" and where != "pc":
        return NEED_PHONE
    if where == "phone":
        return SAY_ON_PHONE
    if "problem" in got:
        return _problem_words(got["problem"], got["number"], got["items"])
    return _start(got["items"], deps)
