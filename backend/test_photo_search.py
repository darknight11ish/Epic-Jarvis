"""Photo search on this PC (jarvis_photo_search), and its chat door.

    python3 test_photo_search.py
"""
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_photo_search.py")
require_shipped("jarvis_quick.py")
import jarvis_photo_search as P  # noqa: E402
import jarvis_quick as Q  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


tmp = Path(tempfile.mkdtemp(prefix="photo-search-"))
photos = tmp / "Photos"
(photos / "Summer 2024").mkdir(parents=True)
(photos / ".hidden").mkdir()
for rel, data in (("Summer 2024/lake.jpg", b"LAKE"), ("Summer 2024/kitchen.png", b"KITCHEN"),
                  ("screenshot.png", b"SECRET"), ("notes.txt", b"x"), (".hidden/x.jpg", b"LAKE")):
    (photos / rel).write_bytes(data)
import jarvis_reading_log as RL  # noqa: E402
LOG = RL.Log(tmp / "reading-log.db", key_provider=lambda: b"k" * 32)
FW = {"photo_search": {"enabled": "on", "folder": str(photos)}}

CAPTIONS = {b"LAKE": "This photo shows a brown dog swimming in a lake on a sunny afternoon",
            b"KITCHEN": "A kitchen table with a birthday cake and candles"}
seen = []


def clean(data):
    return None if data == b"SECRET" else b"PNG:" + data          # SECRET cannot be checked


def describe(png):
    seen.append(png)
    return CAPTIONS[png[4:]]


# ---- the switch and the folder ------------------------------------------------
check("off unless switched on", not P.enabled({}) and "switched off" in P.chat("find", "dog", framework={}))
check("a network share is refused", "network share" in P.folder_problem("\\\\nas\\photos"))
check("a relative path is refused", "full path" in P.folder_problem("Photos"))
check("a missing folder is refused", "does not exist" in P.folder_problem(str(tmp / "nope")))
check("on but no folder says what is missing",
      "no photos folder" in P.chat("find", "dog", framework={"photo_search": {"enabled": "on"}}))

# ---- walking the folder ---------------------------------------------------------
names = P.list_photos(photos)
check("only photo files, no hidden folders, relative paths",
      names == ["screenshot.png", "Summer 2024/kitchen.png", "Summer 2024/lake.jpg"], names)

# ---- indexing -----------------------------------------------------------------------
P._forget_for_tests()
said = P.chat("index", framework=FW, spawn=False, clean=clean, describe=describe, log=LOG)
check("indexing says nothing leaves the PC", "nothing leaves the PC" in said, said)
doc = P.load_index(LOG)
check("two photos described, the unchecked one left out",
      sorted(doc["photos"]) == ["Summer 2024/kitchen.png", "Summer 2024/lake.jpg"], doc["photos"].keys())
check("the model only ever saw cleaned pictures", all(p.startswith(b"PNG:") for p in seen))
check("the caption is tidied", doc["photos"]["Summer 2024/lake.jpg"]["caption"].startswith("a brown dog"))
check("the status counts the skipped photo", "1 could not be checked" in P.status(LOG), P.status(LOG))

seen.clear()
P.chat("index", framework=FW, spawn=False, clean=clean, describe=describe, log=LOG)
check("a second pass describes nothing that did not change", not seen)


def no_lane(png):
    raise RuntimeError("no_lane")


(photos / "Summer 2024/lake.jpg").write_bytes(b"LAKE2")
CAPTIONS[b"LAKE2"] = CAPTIONS[b"LAKE"]
P._forget_for_tests()
P.chat("index", framework=FW, spawn=False, clean=clean, describe=no_lane, log=LOG)
check("no Pictures lane: said plainly", "Pictures graphics-card lane is not running" in P.status(LOG))

# ---- searching ------------------------------------------------------------------------
said = P.chat("find", "the dog at the lake", framework=FW, log=LOG)
check("finds the lake photo, with its name and a caution", "lake.jpg" in said and "can miss" in said
      and "kitchen" not in said, said)
check("finds by the folder's name too", "lake.jpg" in P.chat("find", "summer dog", framework=FW, log=LOG))
said = P.chat("find", "snow mountains", framework=FW, log=LOG)
check("no match is said plainly", "found none" in said, said)
check("plural and singular match", P.search("birthday cakes", P.load_index(LOG))[0]["rel"] == "Summer 2024/kitchen.png")

# ---- forgetting ---------------------------------------------------------------------------
check("forget deletes the descriptions only", "deleted" in P.chat("forget", log=LOG) and LOG.count("photos") == 0
      and (photos / "Summer 2024/lake.jpg").exists())
check("forgetting twice says so", "no photo index" in P.chat("forget", log=LOG))

# ---- the door, through the real matcher ------------------------------------------------------
def route(t):
    r = Q.match(t)
    return (r.name, (r.f or {}).get("do"), (r.f or {}).get("query")) if r else None


for t, do in (("find photos of the dog at the lake", "find"), ("Show me pictures from the beach trip", "find"),
              ("search my photos for birthday cake", "find"), ("any photos of snow?", "find"),
              ("index my photos", "index"), ("stop indexing my photos", "stop"),
              ("how is the photo index going?", "status"), ("forget the photo index", "forget")):
    got = route(t)
    check(f"{t!r} reaches the door as {do}", got and got[:2] == ("photo_search", do), got)
check("the query is carried", route("find photos of the dog at the lake")[2] == "the dog at the lake")
for t in ("transfer this photo to my PC", "make a picture of a dog", "what photo tools do you have"):
    got = route(t)
    check(f"not ours: {t!r}", not got or got[0] != "photo_search", got)

# ---- the module's promises, read from the source ---------------------------------------------
import ast as _ast
_tree = _ast.parse((HERE / "jarvis_photo_search.py").read_text(encoding="utf-8"))
_imported = {(n.module or "") for n in _ast.walk(_tree) if isinstance(n, _ast.ImportFrom)} | {
    a.name for n in _ast.walk(_tree) if isinstance(n, _ast.Import) for a in n.names}
check("it opens no network connection of its own",
      not any(m.split(".")[0] in ("urllib", "socket", "http", "requests") for m in _imported), sorted(_imported))
_calls = [n for n in _ast.walk(_tree) if isinstance(n, _ast.Call)]
def _fname(c):
    f = c.func
    return f.attr if isinstance(f, _ast.Attribute) else getattr(f, "id", "")
check("it only shows the picture model the cleaned picture",
      any(_fname(c) == "clean_picture" and any(k.arg == "want_png" and isinstance(k.value, _ast.Constant)
                                                and k.value.value is True for k in c.keywords)
          for c in _calls))

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
