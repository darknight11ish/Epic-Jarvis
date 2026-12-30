"""Screen history (jarvis_screen_history): off by default, ON behind one card, words only,
sealed, the pause rules first, search here, pause and delete, and the chat door.

No real screen, Credential Manager or approval card is touched: the readers, the key,
the gate and the clock are stand-ins.

    python3 test_screen_history.py
"""
import secrets
import sqlite3
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_screen_history.py")
require_shipped("jarvis_quick.py")
require_shipped("jarvis_schedule.py")
import jarvis_screen_history as SH  # noqa: E402
import jarvis_quick as Q  # noqa: E402
import jarvis_schedule as S  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


tmp = Path(tempfile.mkdtemp(prefix="screen-history-"))
cfg = tmp / "screen-history.json"
KEY = secrets.token_bytes(32)
store = SH.Store(tmp / "screen-history.db", key_provider=lambda: KEY)

# --- 1. off by default ------------------------------------------------------
doc = SH.load(cfg)
check("off by default", doc["on"] is False and doc["keep_days"] == 7, doc)
(tmp / "broken.json").write_text("{not json", encoding="utf-8")
check("a broken settings file reads as off", SH.load(tmp / "broken.json")["on"] is False)

# --- 2. on is ONE card at tier ask; anything else refuses -----------------
seen = []


def yes(a, d, p):
    seen.append((a, d, p))
    return {"allowed": True, "outcome": "approved", "tier": "ask"}


said = SH.turn_on(path=cfg, gate=yes, tier_of=lambda a: "allow", start=False)
check("a tier other than ask refuses, with no card", "Nothing was changed" in said and not seen
      and not SH.load(cfg)["on"], said)
said = SH.turn_on(path=cfg, gate=lambda a, d, p: {"allowed": False, "outcome": "denied", "tier": "ask"},
                  tier_of=lambda a: "ask", start=False)
check("a no on the card changes nothing", "Nothing was changed" in said and not SH.load(cfg)["on"], said)
said = SH.turn_on(path=cfg, gate=lambda a, d, p: {"allowed": True, "outcome": "approved", "tier": "allow"},
                  tier_of=lambda a: "ask", start=False)
check("a yes that did not come from a person refuses", not SH.load(cfg)["on"], said)
said = SH.turn_on(path=cfg, gate=yes, tier_of=lambda a: "ask", start=False)
check("a yes turns it on", SH.load(cfg)["on"] and "never a picture" in said, said)
check("the card is the screen_history_on action", seen and seen[-1][0] == SH.ACTION_ON == "screen_history_on")
check("the card says words only, encrypted and the keep time",
      seen and "never a picture" in seen[-1][2] and "encrypted" in seen[-1][2] and "7 days" in seen[-1][2])

# --- 3. pause, resume, keep time, off -------------------------------------
said = SH.pause(60, path=cfg, now=1000.0)
check("pause for an hour", SH.load(cfg)["paused_until"] == 1000.0 + 3600 and "1 hour" in said, said)
check("paused is not running", not SH.running(SH.load(cfg), 1500.0) and SH.running(SH.load(cfg), 5000.0))
check("a pause is capped at a day", "24 hours" in SH.pause(99999, path=cfg, now=0.0))
SH.resume(path=cfg)
check("resume runs again", SH.running(SH.load(cfg), 1.0))
check("keep time 1 to 30 days", "3 days" in SH.set_keep_days(3, path=cfg) and SH.load(cfg)["keep_days"] == 3
      and "1 to 30" in SH.set_keep_days(31, path=cfg) and SH.load(cfg)["keep_days"] == 3)

# --- 4. the look: pause rules first, words only, password boxes and secrets ----
snap = {"exe": r"C:\Program Files\Mozilla Firefox\firefox.exe", "title": "Flights to Denver", "hwnd": 7}
items = ["Flights to Denver", {"text": "hunter2", "password": True}, "Leaves 9:40 AM"]


def readers(front=None, words=None):
    seq = list(front or [snap, snap])
    return {"front_reader": lambda: seq.pop(0) if len(seq) > 1 else seq[0],
            "ui_text": lambda s: list(words if words is not None else items),
            "capture": lambda *a, **k: (_ for _ in ()).throw(AssertionError("no picture may be taken"))}


def words_of(its):
    lines = [i if isinstance(i, str) else i.get("text") for i in its
             if isinstance(i, str) or not i.get("password")]
    return "\n".join(x for x in lines if x), 0, 0, False


got = SH.take_moment(readers(), lambda s: None, words_of)
check("a look keeps the program, the title and the words", got is not None and got[1] == "Flights to Denver"
      and "Leaves 9:40 AM" in got[2], got)
check("a password box is skipped", got is not None and "hunter2" not in got[2], got)
check("a pause rule before the look keeps nothing",
      SH.take_moment(readers(), lambda s: "password_box", words_of) is None)
calls = []


def reason_after(s):
    calls.append(s)
    return None if len(calls) == 1 else "private_window"


check("a pause rule after the look keeps nothing", SH.take_moment(readers(), reason_after, words_of) is None)
other = dict(snap, hwnd=8)
check("a different window after the look keeps nothing",
      SH.take_moment(readers([snap, other]), lambda s: None, words_of) is None)
check("words whose secret check could not run keep nothing",
      SH.take_moment(readers(), lambda s: None, lambda its: ("", 0, 0, True)) is None)
check("a reader that fails keeps nothing",
      SH.take_moment({"front_reader": lambda: 1 / 0, "ui_text": lambda s: []}, lambda s: None, words_of) is None)

# --- 5. the sealed store ----------------------------------------------------
check("a moment is kept", store.add(100.0, "Firefox", "Flights to Denver", "Flights to Denver\nLeaves 9:40 AM"))
check("the same words are not kept twice", not store.add(160.0, "Firefox", "Flights to Denver",
                                                         "Flights to Denver\nLeaves 9:40 AM"))
store.add(200.0, "Word", "Budget notes", "The kitchen budget is 4000 dollars")
raw = (tmp / "screen-history.db").read_bytes()
check("the words and the title are sealed on disk", b"Denver" not in raw and b"kitchen" not in raw)
check("the program name is plain (for the count only)", store.count() == 2)
hits = store.search("denver flights")
check("search finds every query word, newest first", len(hits) == 1 and hits[0]["program"] == "Firefox"
      and "Denver" in hits[0]["snippet"], hits)
check("search with no match finds nothing", store.search("giraffe") == [])
wrong = SH.Store(tmp / "screen-history.db", key_provider=lambda: secrets.token_bytes(32))
try:
    wrong.search("denver")
    check("a different key is refused", False)
except SH.HistoryError as exc:
    check("a different key is refused", "does not open" in exc.words, exc.words)
check("trim removes moments past the keep time", store.trim(150.0) == 1 and store.count() == 1)
store.add(300.0, "Firefox", "Flights", "Flights to Denver again")
said = SH.search_answer("Denver", store=store, path=cfg, now=400.0)
check("the search answer names the program and a snippet", "Firefox" in said and "Denver" in said, said)
check("an empty search asks what to look for", "Tell me what to look for" in SH.search_answer("", store=store))

# --- 6. the watcher's tick --------------------------------------------------
clock = [10000.0]
w = SH.Watcher(store=store, settings=cfg, parts=lambda: (readers(), lambda s: None, words_of),
               clock=lambda: clock[0])
check("a tick while on keeps a moment", w.tick() == "kept")
check("a second tick with the same words keeps nothing new", w.tick() == "same")
SH.pause(30, path=cfg, now=clock[0])
check("a tick while paused looks at nothing", w.tick() == "paused")
SH.turn_off(path=cfg)
check("a tick while off looks at nothing", w.tick() == "off")
check("off keeps what was kept, and says how to delete it", store.count() >= 1
      and "delete my screen history" in SH.turn_off(path=cfg))
check("off still needs the minute look while anything is kept", w._wanted())
clock[0] += 8 * 86400
check("a tick while off still deletes what is past its days", w.tick() == "off" and store.count() == 0)
check("and then the minute look is no longer needed", not w._wanted())
clock[0] -= 8 * 86400
SH.turn_on(path=cfg, gate=yes, tier_of=lambda a: "ask", start=False)
w.tick()
SH.turn_off(path=cfg)
w2 = SH.Watcher(store=store, settings=cfg, parts=lambda: ({}, None, None), clock=lambda: clock[0])
SH.turn_on(path=cfg, gate=yes, tier_of=lambda a: "ask", start=False)
check("off Windows a tick says unavailable", w2.tick() == "unavailable")

# --- 7. delete ----------------------------------------------------------------
said = SH.delete_all(store=store)
check("delete removes everything and says it cannot be undone", store.count() == 0 and "cannot be undone" in said,
      said)
conn = sqlite3.connect(str(tmp / "screen-history.db"))
check("nothing is left in the file's table", conn.execute("SELECT COUNT(*) FROM moments").fetchone()[0] == 0)
conn.close()

# --- 8. the chat door ----------------------------------------------------------


def route(t):
    r = Q.match(t)
    return (r.name, dict(r.f or {})) if r else None


for t, want in (("turn on screen history", {"do": "on"}), ("Turn off my screen history.", {"do": "off"}),
                ("pause screen history", {"do": "pause", "minutes": 60}),
                ("pause screen history for 20 minutes", {"do": "pause", "minutes": 20}),
                ("pause my screen history for 2 hours", {"do": "pause", "minutes": 120}),
                ("pause screen history for half an hour", {"do": "pause", "minutes": 30}),
                ("resume screen history", {"do": "resume"}), ("is screen history on?", {"do": "status"}),
                ("screen history status", {"do": "status"}), ("keep screen history for 14 days", {"do": "keep", "days": 14}),
                ("delete my screen history", {"do": "delete_ask"}),
                ("yes, delete my screen history", {"do": "delete"}),
                ("search my screen history for flight to Denver", {"do": "search", "query": "flight to Denver"}),
                ("what was on my screen about the kitchen budget?", {"do": "search", "query": "the kitchen budget"}),
                ("when did I see the invoice number on my screen?", {"do": "search", "query": "the invoice number"})):
    got = route(t)
    check(f"{t!r} reaches the screen history door", got is not None and got[0] == "screen_history" and got[1] == want, got)
for t in ("look at my screen", "what's on my screen?", "turn on the screen", "delete my history",
          "clear my chat history", "pause the music"):
    got = route(t)
    check(f"not ours: {t!r}", got is None or got[0] != "screen_history", got)
r = Q.run(Q.match("delete my screen history"), sched=None, now=None) if Q.match("delete my screen history") else None
check("delete asks are you sure first", r is not None and "Are you sure?" in r.reply
      and "yes, delete my screen history" in r.reply, getattr(r, "reply", None))
check("read-only intent (on has its own card, delete asks first)", "screen_history" in Q.READ_ONLY_INTENTS)
check("the scheduler imports it at start, so it resumes after a restart",
      "jarvis_screen_history" in S.KIND_MODULES)
check("Stop everything pauses it", SH.STOP_ALL_NAME == "screen_history")
src = (HERE / "jarvis_screen_history.py").read_text(encoding="utf-8")
check("it never takes or keeps a picture", "capture" not in src.replace("capture_protected", "")
      .replace("asks not to be captured", "").replace("not be captured", ""))
import ast as _ast
_tree = _ast.parse(src)
_imported = {(n.module or "") for n in _ast.walk(_tree) if isinstance(n, _ast.ImportFrom)} | {
    a.name for n in _ast.walk(_tree) if isinstance(n, _ast.Import) for a in n.names}
check("it sends nothing anywhere",
      not any(m.split(".")[0] in ("urllib", "socket", "http", "requests") for m in _imported), sorted(_imported))

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
