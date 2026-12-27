"""Reading only what is new or changed (jarvis_reading_log), with photo search on it.

    python3 test_reading_log.py
"""
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_reading_log.py")
require_shipped("jarvis_photo_search.py")
import jarvis_reading_log as R  # noqa: E402
import jarvis_photo_search as P  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


tmp = Path(tempfile.mkdtemp(prefix="reading-log-"))
SET = tmp / "reading-log.json"
KEY = lambda: b"k" * 32  # noqa: E731
LOG = R.Log(tmp / "log.db", key_provider=KEY)

files = {}


def stat(i):
    return (len(files[i]), hash(files[i]) & 0xFFFF)


def look(**kw):
    return LOG.plan("s", {i: stat(i) for i in files}, fingerprint=lambda i: LOG.content_print(files[i]),
                    reader="m1", **kw)


def read_all(found):
    for item, _why, fp in found.todo:
        size, mtime = stat(item)
        LOG.note_read("s", item, fp=fp, size=size, mtime_ns=mtime, made="about " + item, reader="m1")


# -- the three checks ------------------------------------------------------------
files.update({"a": b"alpha", "b": b"bravo!"})
p = look()
check("new things need reading", sorted((i, w) for i, w, _ in p.todo) == [("a", "new"), ("b", "new")], p.todo)
read_all(p)
p = look()
check("a second look reads nothing", p.todo == [] and p.unchanged == 2, p.todo)
files["a"] = b"alpha changed"
p = look()
check("a change reads only that one", [(i, w) for i, w, _ in p.todo] == [("a", "changed")], p.todo)
read_all(p)
p = LOG.plan("s", {"a": (stat("a")[0], 12345), "b": stat("b")},
             fingerprint=lambda i: LOG.content_print(files[i]), reader="m1")
check("a touched file with the same content is not read", p.todo == [] and p.unchanged == 2, p.todo)

# -- your changes win ------------------------------------------------------------
LOG.correct("s", "b", "my words")
files["b"] = b"bravo rewritten"
read_all(look())
check("a later read never writes over your correction", LOG.get("s", "b").text == "my words"
      and LOG.get("s", "b").made == "about b")

# -- renames and deletions ------------------------------------------------------------
told = []
R.ON_FORGET.append(lambda source, items: told.append((source, sorted(items))))
files["moved/b"] = files.pop("b")
p = look()
check("a renamed file is not read again, and keeps your words",
      p.todo == [] and p.moved == [("b", "moved/b")] and LOG.get("s", "moved/b").text == "my words", p.moved)
check("...and nothing is reported as deleted", told == [], told)
files.pop("a")
p = look(complete=False)
check("a cut-short look deletes nothing", p.gone == [] and LOG.get("s", "a") is not None)
p = look()
check("deleting an item deletes what was made from it",
      p.gone == ["a"] and LOG.get("s", "a") is None and told == [("s", ["a"])], (p.gone, told))
R.ON_FORGET.clear()

# -- a better reader, and failures -------------------------------------------------------
files["c"] = b"charlie"
read_all(look())


def look2(**kw):
    return LOG.plan("s", {i: stat(i) for i in files}, fingerprint=lambda i: LOG.content_print(files[i]),
                    reader="m2", **kw)


p = look2()
check("an older model's items are counted, not read, unless asked", p.todo == [] and p.older == 1, (p.todo, p.older))
check("...and never one you corrected", [(i, w) for i, w, _ in look2(redo=True).todo] == [("c", "older")])
files["d"] = b"delta"
for n in range(R.MAX_TRIES):
    p = look()
    todo = [t for t in p.todo if t[0] == "d"]
    check(f"a failure is tried again ({n + 1})", len(todo) == 1, p.todo)
    LOG.note_failed("s", "d", fp=todo[0][2], size=stat("d")[0], mtime_ns=stat("d")[1], why="bad")
check("then it is listed, not tried for ever",
      look().todo == [] and LOG.count_failed("s") == 1 and LOG.count("s") == 2)

# -- the file on disk says nothing ---------------------------------------------------------
raw = (tmp / "log.db").read_bytes()
check("no names, descriptions or corrections in the file",
      not any(w in raw for w in (b"about c", b"my words", b"moved/b", b"charlie")))
con = sqlite3.connect(tmp / "log.db")
keys = [r[0] for r in con.execute("SELECT ikey FROM items")]
con.close()
check("items are looked up by keyed hash", keys and all(len(k) == 64 for k in keys))
try:
    R.Log(tmp / "log.db", key_provider=lambda: b"x" * 32).entries("s")
    check("a wrong key is refused", False)
except R.LogError:
    check("a wrong key is refused", True)
check("forget empties a source", LOG.forget("s") == 3 and LOG.entries("s") == [])

# -- settings ----------------------------------------------------------------------------
d = R.load(SET)
check("the defaults are the owner's choices",
      (d["how_often"], d["on_find"], d["redo"]) == ("nightly", "briefing", "ask"), d)
R.set_setting("how_often", "arrival", path=SET)
check("a setting is kept", R.load(SET)["how_often"] == "arrival")
try:
    R.set_setting("how_often", "hourly", path=SET)
    check("an unknown value is refused", False)
except R.LogError:
    check("an unknown value is refused", True)
(tmp / "broken.json").write_text("{", encoding="utf-8")
check("a broken settings file reads nothing on its own", R.load(tmp / "broken.json")["how_often"] == "ask")
R.leave_out("photos", "Trips\\Private/", path=SET)
check("a left-out folder covers what is inside it",
      R.left_out("photos", "trips/private/x.jpg", path=SET) and not R.left_out("photos", "trips/x.jpg", path=SET))
try:
    R.leave_out("photos", "../x", path=SET)
    check("no climbing out", False)
except R.LogError:
    check("no climbing out", True)
R.leave_out("photos", "Trips/Private", add=False, path=SET)
check("and it can be taken back", not R.left_out("photos", "trips/private/x.jpg", path=SET))


# -- the automatic look ----------------------------------------------------------------------
class Sig:
    IDLE_TO_START_S = 300
    PAUSE_IF_INPUT_WITHIN_S = 10

    def __init__(self, idle=900, quiet=True, chatting=False, work="", mode="active"):
        self.idle, self.quiet, self.chat, self.work, self.mode = idle, quiet, chatting, work, mode

    def keyboard_idle_seconds(self):
        return self.idle

    def in_quiet_hours(self):
        return self.quiet

    def _chatting(self):
        return self.chat

    def _power_mode(self):
        return self.mode

    def _other_work(self):
        return self.work


ran, notes = [], []
srcs = {"photos": R.Source("photos", "Photos", "photos",
                           lambda redo, stop, limit: ran.append(redo) or {"read": 1}, lambda: True)}
R.SOURCES.update(srcs)
SET.unlink()


def go(**sig):
    return R.look(path=SET, signals=Sig(**sig), notify=notes.append, sources=srcs)


check("nightly waits for quiet hours", go(quiet=False)["why"] == "it is not quiet hours" and ran == [])
check("nightly waits for an idle PC", go(idle=5)["why"] == "the PC is in use")
check("nightly never guesses idle", go(idle=None)["why"] == "the keyboard cannot be seen")
check("waits while Atlas Live is on", go(work="a Live call")["why"] == "a Live call" and ran == [])
check("then it looks, without redoing old ones", go()["found"] == {"photos": 1} and ran == [False])
check("once a night", go()["why"] == "already looked tonight" and len(ran) == 1)
check("the briefing is the default, so no notification", notes == [])
R.set_setting("how_often", "arrival", path=SET)
R.set_setting("on_find", "notify", path=SET)
R.set_setting("redo", "nightly", path=SET)
got = go(idle=1, quiet=False)
check("soon-after looks while the PC is in use", got["ran"] and ran[-1] is True, got)
check("the notification says counts only", notes == ["Atlas read 1 new or changed photo."], notes)
R.pause_source("photos", True, path=SET)
n = len(ran)
go()
check("a paused source is not read", len(ran) == n)
R.set_setting("how_often", "ask", path=SET)
check("only when asked means never on its own", go()["ran"] is False and len(ran) == n)

# -- the briefing line -----------------------------------------------------------------------
LOG.note_read("photos", "x.jpg", fp="f", size=1, mtime_ns=1, made="m", at=1000.0)
R.set_setting("on_find", "briefing", path=SET)
line = R.briefing_line(now=2000.0, path=SET, log=LOG)
check("the briefing says what was read since the last one",
      line == "Read since your last briefing: 1 new or changed photo.", line)
check("...once", R.briefing_line(now=3000.0, path=SET, log=LOG) == "")
R.set_setting("on_find", "quiet", path=SET)
check("quiet says nothing", R.briefing_line(now=4000.0, path=SET, log=LOG) == "")

# -- photo search on the log -----------------------------------------------------------------------
photos = tmp / "Photos"
photos.mkdir()
(photos / "dog.jpg").write_bytes(b"DOG")
(photos / "cat.jpg").write_bytes(b"CAT")
PLOG = R.Log(tmp / "photos.db", key_provider=KEY)
seen = []


def clean(data):
    return b"PNG:" + data


def describe(png):
    seen.append(png)
    return "a " + png[4:].decode().lower() + " on a rug"


def index(**kw):
    seen.clear()
    return P.build_index(photos, clean=clean, describe=describe, log=PLOG, settings=SET, **kw)


old_index = tmp / "old-index.json"
st = (photos / "cat.jpg").stat()
old_index.write_text(json.dumps({"version": 1, "folder": str(photos.resolve()), "photos": {
    "cat.jpg": {"size": st.st_size, "mtime": st.st_mtime, "taken": 5, "caption": "an old cat caption"}}}))
photos = photos.resolve()
P.index_path = lambda: old_index
got = index(reader="m1")
check("the old index is carried over, not described again",
      seen == [b"PNG:DOG"] and got["total"] == 2, (seen, got))
check("...and the plain-text file is deleted", not old_index.exists())
os.rename(photos / "dog.jpg", photos / "rex.jpg")
got = index(reader="m1")
check("a renamed photo is not described again", seen == [] and "rex.jpg" in P.load_index(PLOG, SET)["photos"], seen)
P.correct("rex", "Rex at the park", log=PLOG)
got = index(reader="m2", redo=True)
check("redo reads what an older model read, never your words",
      P.load_index(PLOG, SET)["photos"]["rex.jpg"]["caption"] == "Rex at the park" and b"PNG:DOG" not in seen, seen)
(photos / "cat.jpg").unlink()
got = index(reader="m2")
check("a deleted photo is forgotten", got["removed"] == 1 and got["total"] == 1, got)
R.leave_out("photos", "Secret", path=SET)
(photos / "Secret").mkdir()
(photos / "Secret" / "s.jpg").write_bytes(b"HUSH")
got = index(reader="m2")
check("a left-out folder is not read", seen == [], seen)
got = index(reader="m2", stop=lambda: True)
check("a stop between items reads nothing more", got["described"] == 0)

# -- the routes --------------------------------------------------------------------------------------
R._LOG = PLOG
os.environ["OPENJARVIS_CONFIG_DIR"] = str(tmp)
R.settings_path = lambda: SET
R.ensure_job = lambda sched=None: ""
view = R.view()
check("the card is drawn from the PC's own lists",
      [s["key"] for s in view["settings"]] == ["how_often", "on_find", "redo"]
      and any(s["id"] == "photos" for s in view["sources"]), view)
code, out = R.handle_post(R.STATE_PATH, {"setting": "redo", "value": "never"})
check("a change through the route", code == 200 and R.load(SET)["redo"] == "never", out)
code, out = R.handle_post(R.STATE_PATH, {"source": "photos", "paused": True})
check("pausing through the route", code == 200 and R.is_paused("photos", path=SET), out)
check("one unknown change is refused", R.handle_post(R.STATE_PATH, {"source": "photos"})[0] == 400
      and R.handle_post(R.STATE_PATH, {"source": "nope", "action": "read"})[0] == 400
      and R.handle_post(R.STATE_PATH, None)[0] == 400)

# -- the typed and Live sentences reach the three settings ------------------------
import jarvis_quick as Q  # noqa: E402


def heard(text):
    intent = Q.match(text)
    return (intent.name, intent.f.get("key"), intent.f.get("value")) if intent else None


check("set reading new things to only when i ask",
      heard("set reading new things to only when i ask") == ("settings_choice", "reading_how_often", "ask"))
check("change new finds to notify me",
      heard("change new finds to notify me") == ("settings_choice", "reading_on_find", "notify"))
check("set re-reading old things to never",
      heard("set re-reading old things to never") == ("settings_choice", "reading_redo", "never"))
check("open reading new things", (Q.match("open reading new things") or Q.match("x")) is not None
      and Q.match("open reading new things").f.get("id") == "reading-new")

# -- the module's promises, read from the source -----------------------------------------------------
import ast  # noqa: E402
tree = ast.parse((HERE / "jarvis_reading_log.py").read_text(encoding="utf-8"))
imported = {(n.module or "") for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {
    a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
check("the log opens no network connection and calls no model",
      not any(m.split(".")[0] in ("socket", "http", "requests", "jarvis_agent") or m == "urllib.request"
              for m in imported), sorted(imported))

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
