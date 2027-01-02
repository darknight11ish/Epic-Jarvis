"""test_model_disk.py - jarvis_model_disk.py: sizes, the one card, the refusals.

No network and no Ollama: tags, loaded, delete, gate and the model store are all
handed in; the store is a small folder built here.

Run: python -B backend/test_model_disk.py
"""
from __future__ import annotations

import email.message
import io
import json
import sys
import tempfile
from pathlib import Path

import _where  # noqa: F401 - puts the shipped modules on the path
import jarvis_model_disk as D

FAILED = []
PASSED = []


def check(name, ok, detail=""):
    if ok:
        PASSED.append(name)
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        FAILED.append(name)


GB = D.GB
ROOT = Path(tempfile.mkdtemp(prefix="model-disk-"))
STORE = ROOT / "store"


def manifest(rel, layers):
    p = STORE / "manifests" / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"config": {"digest": "sha256:c" + rel[-1], "size": 1},
                             "layers": [{"digest": d, "size": s} for d, s in layers]}), "utf-8")


manifest("registry.ollama.ai/library/qwen3/8b", [("sha256:shared", 4 * GB), ("sha256:a", GB)])
manifest("registry.ollama.ai/library/qwen3/8b-copy", [("sha256:shared", 4 * GB)])
manifest("hf.co/org/repo/Q4", [("sha256:b", 2 * GB)])
MODELS = [
    {"name": "qwen3:8b", "size": 5 * GB, "modified_at": "2026-12-01T00:00:00Z"},
    {"name": "qwen3:8b-copy", "size": 4 * GB, "modified_at": "2026-12-02T00:00:00Z"},
    {"name": "hf.co/org/repo:Q4", "size": 2 * GB, "modified_at": "2026-12-03T00:00:00Z"},
]


class Verdict:
    def __init__(self, allowed=True, tier="ask", reason="no"):
        self.allowed, self.tier, self.reason = allowed, tier, reason


def deps(loaded=(), current="", chosen="", verdict=None, models=None, deleted=None,
         cards=None):
    present = [dict(m) for m in (MODELS if models is None else models)]
    deleted = [] if deleted is None else deleted

    def delete(name):
        deleted.append(name)
        present[:] = [m for m in present if m["name"] != name]
        return True

    def gate(action, detail, prompt):
        if cards is not None:
            cards.append((action, detail, prompt))
        return verdict or Verdict()

    return D.Deps(tags=lambda: list(present),
                  loaded=lambda: None if loaded is None else list(loaded),
                  delete=delete, gate=gate, store=lambda: STORE,
                  current=lambda: current, chosen=lambda: chosen, previous=lambda: "",
                  seen_path=ROOT / "seen.json", clock=lambda: 1000.0)


def rows(body):
    return {r["name"]: r for r in body["models"]}


# --- the list
code, body = D.disk_view(deps(loaded=["qwen3:8b"]))
check("the list answers", code == 200 and body["ok"], body)
check("biggest first", [r["name"] for r in body["models"]][0] == "qwen3:8b")
check("a shared layer is counted once",
      abs(body["total_bytes"] - (7 * GB)) < 10, body["total_bytes"])
check("free space and drive are named", body["free_bytes"] and body["store"], body)
check("a loaded model is not removable and says why",
      not rows(body)["qwen3:8b"]["removable"] and "loaded" in rows(body)["qwen3:8b"]["why_not"])
check("a loaded model is stamped as last seen", rows(body)["qwen3:8b"]["last_seen"] == 1000.0)
code, body = D.disk_view(deps(current="hf.co/org/repo:Q4"))
check("the model chat uses is not removable", not rows(body)["hf.co/org/repo:Q4"]["removable"])
code, body = D.disk_view(deps(loaded=None))
check("when the PC cannot tell what is loaded, nothing is removable",
      not any(r["removable"] for r in body["models"]))

# --- presets
import jarvis_presets as P  # noqa: E402
general = P._BY_ID["general"].model
gm = [{"name": general, "size": 15 * GB, "modified_at": ""}]
code, body = D.disk_view(deps(models=gm))
check("a preset model lists its presets", "General" in rows(body)[general]["presets"], body)
check("a preset model is removable only behind the warning card",
      rows(body)["" + general]["removable"])
code, body = D.disk_view(deps(models=gm, chosen="general"))
check("the chosen preset's model is refused", not rows(body)[general]["removable"])

# --- removal
cards, deleted = [], []
code, out = D.remove(["qwen3:8b"], deps=deps(cards=cards, deleted=deleted), wait=True)
check("an approved removal deletes", code == 200 and out["ok"] and deleted == ["qwen3:8b"], out)
check("exactly one card, under remove_model", len(cards) == 1 and cards[0][0] == "remove_model")
text = cards[0][2]
check("the card says are you sure and cannot be undone",
      text.startswith("Are you sure?") and "cannot be undone" in text, text)
check("the card frees only the unshared layer (1 GB of 5)",
      "frees about 1.0 GB" in text, text)

cards = []
code, out = D.remove(["qwen3:8b", "hf.co/org/repo:Q4"], deps=deps(cards=cards), wait=True)
check("two models are one card naming both", len(cards) == 1
      and "qwen3:8b " in cards[0][2] and "hf.co/org/repo:Q4" in cards[0][2], out)

cards = []
code, out = D.remove(general, deps=deps(models=gm, cards=cards), wait=True)
check("the card warns which presets lose their model",
      "WARNING" in cards[0][2] and "General" in cards[0][2], cards)

for label, kw in (("a denial", {"verdict": Verdict(False, "ask")}),
                  ("a tier that is not ask", {"verdict": Verdict(True, "auto")}),
                  ("a never tier", {"verdict": Verdict(False, "never")})):
    deleted = []
    code, out = D.remove("qwen3:8b", deps=deps(deleted=deleted, **kw), wait=True)
    check(f"{label} removes nothing", not deleted and not out["ok"], out)

for label, kw in (("a loaded model", {"loaded": ["qwen3:8b"]}),
                  ("the model in use", {"current": "qwen3:8b"}),
                  ("an unknown load state", {"loaded": None})):
    cards, deleted = [], []
    code, out = D.remove("qwen3:8b", deps=deps(cards=cards, deleted=deleted, **kw), wait=True)
    check(f"{label} is refused with no card", code == 409 and not cards and not deleted, out)

code, out = D.remove("llama9:70b", deps=deps(), wait=True)
check("a model that is not installed is refused", code == 409, out)
code, out = D.remove([f"m{i}:1" for i in range(11)], deps=deps(), wait=True)
check("more than ten at once is refused", code == 409, out)

# Loaded while the card waited.
state = {"loaded": []}
deleted = []
d = deps(deleted=deleted)
d.loaded = lambda: list(state["loaded"])
real_gate = d.gate


def gate_and_load(*a, **k):
    state["loaded"] = ["qwen3:8b"]
    return real_gate(*a, **k)


d.gate = gate_and_load
code, out = D.remove("qwen3:8b", deps=d, wait=True)
check("a model that loads while the card waits is kept", not deleted and not out["ok"], out)

check("one card at a time: nothing left pending", not D._PENDING)

# --- where models belong, moving one, and the way back (2026-12-26)
import hashlib  # noqa: E402
import os  # noqa: E402

SLOW, FAST = ROOT / "slow", ROOT / "fast"
FAST.mkdir()
(SLOW / "blobs").mkdir(parents=True)
BLOBS = {}
for text in (b"one model's weights" * 100, b"a layer" * 10):
    d = "sha256:" + hashlib.sha256(text).hexdigest()
    (SLOW / "blobs" / d.replace(":", "-")).write_bytes(text)
    BLOBS[d] = text
where = SLOW / "manifests" / "registry.ollama.ai" / "library" / "qwen3" / "8b"
where.parent.mkdir(parents=True)
where.write_text(json.dumps({"layers": [{"digest": d, "size": len(v)} for d, v in BLOBS.items()]}),
                 "utf-8")
DRIVES = [{"root": str(SLOW) + os.sep, "kind": "hdd", "free": 500 * GB, "total": 900 * GB},
          {"root": str(FAST) + os.sep, "kind": "nvme", "free": 100 * GB, "total": 900 * GB}]


def place(cards=None, verdict=None, drives=DRIVES, loaded=()):
    d = deps(loaded=loaded, current="qwen3:8b", cards=cards, verdict=verdict,
             models=[{"name": "qwen3:8b", "size": 5 * GB, "modified_at": "2026-12-01"}])
    d.store, d.drives = (lambda: SLOW), (lambda: drives)
    d.free = lambda p: 100 * GB
    return d


got = D.placement(place())
check("a model in use on a slow drive is suggested for the fast one",
      got["ok"] and got["suggestions"][0]["to"] == str(FAST) + os.sep, got)
check("... with the load time before and after",
      got["suggestions"][0]["now_seconds"] > got["suggestions"][0]["then_seconds"], got)
full = [DRIVES[0], dict(DRIVES[1], free=GB)]
check("no room on the fast drive: nothing suggested",
      D.placement(place(drives=full))["suggestions"] == [])
code, out = D.move("qwen3:8b", deps=place(loaded=["qwen3:8b"]), wait=True)
check("a loaded model is not moved", code == 409, out)
code, out = D.move("qwen3:8b", deps=place(verdict=Verdict(allowed=False)), wait=True)
check("no on the card moves nothing",
      out["state"] == "declined" and not list(FAST.rglob("sha256-*")), out)
cards = []
code, out = D.move("qwen3:8b", deps=place(cards=cards), wait=True)
check("one move_model card", [c[0] for c in cards] == ["move_model"], cards)
check("the move finished", out["state"] == "done", out)
for d, text in BLOBS.items():
    old = SLOW / "blobs" / d.replace(":", "-")
    new = FAST / "AtlasModels" / "blobs" / d.replace(":", "-")
    check("the old place is a link that reads the same",
          old.is_symlink() and old.read_bytes() == text and new.read_bytes() == text)
code, out = D.move("qwen3:8b", back=True, deps=place(), wait=True)
check("move it back finished", out["state"] == "done", out)
for d, text in BLOBS.items():
    old = SLOW / "blobs" / d.replace(":", "-")
    check("... a real file again, the fast copy gone",
          not old.is_symlink() and old.read_bytes() == text
          and not (FAST / "AtlasModels" / "blobs" / old.name).exists())
check("nothing is recorded as moved", D.moves(place()) == {})

# --- removing a model that was moved (2027-01-01). This deletes real files, so
# every check is about what must still be there afterwards.


def sha(text):
    return "sha256:" + hashlib.sha256(text).hexdigest()


class World:
    """A store, a fast drive, and an Ollama that deletes like the real one: the
    manifest, then each store entry no other manifest uses (a link, not what it
    points to)."""
    count = 0

    def __init__(self, models, moved=()):
        World.count += 1
        base = Path(os.path.realpath(ROOT)) / f"world{World.count}"
        self.store, self.fast = base / "slow", base / "fast"
        self.folder = self.fast / "AtlasModels" / "blobs"
        self.fast.mkdir(parents=True)
        (self.store / "blobs").mkdir(parents=True)
        self.models, self.seen = {}, base / "seen.json"
        for name, texts in models.items():
            self.add(name, texts)
        self.drives = [{"root": str(self.store) + os.sep, "kind": "hdd",
                        "free": 500 * GB, "total": 900 * GB},
                       {"root": str(self.fast) + os.sep, "kind": "nvme",
                        "free": 100 * GB, "total": 900 * GB}]
        for name in moved:
            code, out = D.move(name, deps=self.deps(current=name), wait=True)
            assert out["state"] == "done", out

    def manifest(self, name):
        model, tag = name.split(":")
        return self.store / "manifests" / "registry.ollama.ai" / "library" / model / tag

    def add(self, name, texts):
        self.models[name] = [sha(t) for t in texts]
        for t in texts:
            blob = self.blob(t)
            if not blob.exists():
                blob.write_bytes(t)
        m = self.manifest(name)
        m.parent.mkdir(parents=True, exist_ok=True)
        m.write_text(json.dumps({"layers": [{"digest": sha(t), "size": len(t)}
                                            for t in texts]}), "utf-8")

    def blob(self, text):
        return self.store / "blobs" / sha(text).replace(":", "-")

    def real(self, text):
        return self.folder / sha(text).replace(":", "-")

    def delete(self, name):
        digests = self.models.pop(name)
        self.manifest(name).unlink()
        for d in digests:
            if not any(d in v for v in self.models.values()):
                (self.store / "blobs" / d.replace(":", "-")).unlink()
        return True

    def deps(self, current="", cards=None, verdict=None, delete=None):
        def gate(action, detail, prompt):
            if cards is not None:
                cards.append(prompt)
            return verdict or Verdict()
        return D.Deps(tags=lambda: [{"name": n, "size": 5, "modified_at": ""}
                                    for n in self.models],
                      loaded=lambda: [], delete=delete or self.delete, gate=gate,
                      store=lambda: self.store, current=lambda: current,
                      chosen=lambda: "", previous=lambda: "", seen_path=self.seen,
                      clock=lambda: 1.0, drives=lambda: self.drives,
                      free=lambda p: 100 * GB)

    def remove(self, *names, **kw):
        return D.remove(list(names), deps=self.deps(**kw), wait=True)[1]


A, B, SHARED = b"only a" * 50, b"only b" * 50, b"shared weights" * 50

w = World({"a:1": [A, SHARED], "b:1": [B]}, moved=["a:1", "b:1"])
(w.folder / "my-own-file.gguf").write_bytes(b"mine")
stray = w.folder / ("sha256-" + "0" * 64)
stray.write_bytes(b"not in any manifest")
cards = []
out = w.remove("a:1", cards=cards)
check("removing a moved model deletes its real files",
      out["state"] == "done" and not w.real(A).exists() and not w.real(SHARED).exists(), out)
check("... and says so on the card and after",
      str(w.folder) in cards[0] and "deleted too" in cards[0] and "deleted too" in out["said"],
      (cards, out))
check("... and nothing else in that folder: another moved model, a stray file, a file of yours",
      w.real(B).read_bytes() == B and w.blob(B).read_bytes() == B
      and stray.exists() and (w.folder / "my-own-file.gguf").read_bytes() == b"mine",
      list(w.folder.iterdir()))
check("the move is forgotten, the other one is not", list(D.moves(w.deps())) == ["b:1"],
      D.moves(w.deps()))
w.add("a:1", [A, SHARED])
out = D.move("a:1", deps=w.deps(current="a:1"), wait=True)[1]
check("downloaded again, it can be moved again", out["state"] == "done", out)

w = World({"a:1": [A, SHARED], "b:1": [B, SHARED]}, moved=["a:1"])
out = w.remove("a:1")
check("a file an unmoved model shares stays and still opens",
      w.real(SHARED).read_bytes() == SHARED and w.blob(SHARED).read_bytes() == SHARED
      and not w.real(A).exists(), out)
check("... the answer names who keeps it", "b:1" in out["said"], out)
out = w.remove("b:1")
check("... and it goes with the last model that used it",
      out["state"] == "done" and not w.real(SHARED).exists()
      and D.moves(w.deps()) == {}, (out, D.moves(w.deps())))

w = World({"a:1": [A, SHARED], "b:1": [B, SHARED]}, moved=["a:1", "b:1"])
out = w.remove("a:1")
check("a file another moved model shares stays",
      w.blob(SHARED).read_bytes() == SHARED and w.blob(B).read_bytes() == B, out)
out = World.remove(World({"a:1": [A, SHARED], "b:1": [B, SHARED]}, moved=["a:1", "b:1"]),
                   "a:1", "b:1")
check("both removed on one card: everything of theirs goes",
      out["state"] == "done" and out["said"].count("deleted too") == 2, out)

for label, kw in (("a no", {"verdict": Verdict(False)}),
                  ("a wrong tier", {"verdict": Verdict(True, "auto")}),
                  ("Ollama refusing", {"delete": lambda n: False}),
                  ("Ollama saying yes and doing nothing", {"delete": lambda n: True})):
    w = World({"a:1": [A]}, moved=["a:1"])
    out = w.remove("a:1", **kw)
    check(f"{label}: no file and no record is touched",
          w.real(A).read_bytes() == A and w.blob(A).read_bytes() == A
          and list(D.moves(w.deps())) == ["a:1"], out)

w = World({"a:1": [A]}, moved=["a:1"])
(w.store / "manifests" / "registry.ollama.ai" / "library" / "odd").write_text("{broken", "utf-8")
out = w.remove("a:1")
check("one manifest that cannot be read: the real file is kept and that is said",
      w.real(A).exists() and "could not be sure" in out["said"], out)


def only_manifest(w):
    def delete(name):
        w.models.pop(name)
        w.manifest(name).unlink()
        return True
    return delete


w = World({"a:1": [A]}, moved=["a:1"])
out = w.remove("a:1", delete=only_manifest(w))
check("Ollama left the link in place: what it points to is kept",
      w.blob(A).read_bytes() == A and "could not be sure" in out["said"], out)

# A record, or a link, that points somewhere else can never reach another file.
for label in ("another folder", "a folder with the right name that holds no such link",
              "a path with .. in it"):
    w = World({"a:1": [A]}, moved=["a:1"])
    other = w.fast / ("elsewhere" if label == "another folder" else "x/AtlasModels/blobs")
    other.mkdir(parents=True)
    victim = other / w.real(A).name
    victim.write_bytes(A)
    told = other if ".." not in label else Path(f"{w.fast}/x/../x/AtlasModels/blobs")
    D._save_moves(w.deps(), {"a:1": str(told)})
    out = w.remove("a:1")
    check(f"a record naming {label}: nothing is deleted there or anywhere",
          victim.read_bytes() == A and w.real(A).read_bytes() == A, out)

w = World({"a:1": [A]}, moved=["a:1"])
precious = w.fast / "precious.bin"
precious.write_bytes(A)
w.blob(A).unlink()
os.symlink(precious, w.blob(A))
out = w.remove("a:1")
check("a store link pointing at some other file: both files are kept",
      precious.exists() and w.real(A).exists(), out)

w = World({"a:1": [A]}, moved=["a:1"])
w.real(A).unlink()
precious = w.fast / "precious.bin"
precious.write_bytes(A)
os.symlink(precious, w.real(A))
out = w.remove("a:1")
check("a moved file that is itself a link is not followed or removed",
      precious.read_bytes() == A and w.real(A).is_symlink(), out)

w = World({"a:1": [A]}, moved=["a:1"])
doc = json.loads(w.manifest("a:1").read_text("utf-8"))
outside = w.fast / "AtlasModels" / "outside.bin"
outside.write_bytes(b"x")
doc["layers"].append({"digest": "sha256:/../../outside.bin", "size": 1})
w.manifest("a:1").write_text(json.dumps(doc), "utf-8")
out = w.remove("a:1")
check("a file name that is not a SHA-256 is ignored", outside.exists()
      and not w.real(A).exists(), out)

# The note of the move (2027-01-01): never written from a failed read, and kept
# while a real file is still there.
for label, damage in (("damaged", lambda p: p.write_text("{broken", "utf-8")),
                      ("not a list of moves", lambda p: p.write_text("[1]", "utf-8")),
                      ("unreadable", lambda p: (p.unlink(), p.mkdir()))):
    w = World({"a:1": [A], "b:1": [B]}, moved=["a:1", "b:1"])
    note = D._moves_path(w.deps())

    def spoil(name, w=w, damage=damage, note=note):
        damage(note)
        return w.delete(name)
    wrote = []
    real_save = D._save_moves
    D._save_moves = lambda d, doc: wrote.append(doc)
    try:
        out = w.remove("a:1", delete=spoil)
    finally:
        D._save_moves = real_save
    check(f"a move note that is {label} is not written over, and that is said",
          wrote == [] and "note of that move" in out["said"], (wrote, out))

w = World({"a:1": [A, SHARED], "b:1": [B]}, moved=["a:1", "b:1"])
real_unlink = Path.unlink


def held(self, *a, **k):
    if self == w.real(A):
        raise PermissionError("in use")
    return real_unlink(self, *a, **k)


Path.unlink = held
try:
    out = w.remove("a:1")
finally:
    Path.unlink = real_unlink
check("a real file that will not go is said, with its folder",
      w.real(A).exists() and not w.real(SHARED).exists()
      and "left them in" in out["said"] and list(D.moves(w.deps())) == ["b:1"],
      (out, D.moves(w.deps())))
# Downloaded again elsewhere: the fast copy may be another store's, so it stays.
w.add("a:1", [A, SHARED])
out = w.remove("a:1")
check("... and a fresh download removed again leaves that fast copy alone",
      out["state"] == "done" and w.real(A).exists() and w.real(B).read_bytes() == B,
      (out, D.moves(w.deps())))

w = World({"a:1": [A], "b:1": [B]}, moved=["a:1"])
D._moves_path(w.deps()).write_text("{broken", "utf-8")
out = D.move("b:1", deps=w.deps(current="b:1"), wait=True)[1]
check("a move with a damaged note moves nothing and leaves the note",
      out.get("state") != "done" and not w.blob(B).is_symlink()
      and D._moves_path(w.deps()).read_text("utf-8") == "{broken", out)

w = World({"a:1": [A], "b:1": [B]})
out = w.remove("a:1")
check("a model that was never moved is removed as before",
      out["state"] == "done" and out["said"] == "Removed a:1." and not w.folder.exists(), out)
bad = next(iter(BLOBS))
(SLOW / "blobs" / bad.replace(":", "-")).write_bytes(b"damaged")
code, out = D.move("qwen3:8b", deps=place(), wait=True)
check("a file that fails its check is never replaced", out["state"] == "failed"
      and (SLOW / "blobs" / bad.replace(":", "-")).read_bytes() == b"damaged", out)

# --- keep loaded, or not
ROWS = [{"name": "a", "loaded": True, "size_bytes": 5 * GB, "presets": []},
        {"name": "b", "loaded": True, "size_bytes": 20 * GB, "presets": ["General"]}]
check("the default keeps everything", D.to_unload("keep", "", 9e9, True, ROWS, 30, "hdd") == [])
check("speed matters: kept", D.to_unload("unload_idle", "speed", 9e9, False, ROWS, 30, "nvme") == [])
check("not idle long enough: kept",
      D.to_unload("unload_idle", "", 60, False, ROWS, 30, "nvme") == [])
check("busy: kept", D.to_unload("unload_idle", "", None, False, ROWS, 30, "nvme") == [])
check("idle: unloaded", D.to_unload("unload_idle", "", 3600, False, ROWS, 30, "nvme") == ["a", "b"])
check("your preset's model stays when the drive is slow",
      D.to_unload("unload_idle", "", 3600, False, ROWS, 30, "hdd", "General") == ["a"])
check("games only: unloaded only for a game",
      D.to_unload("unload_for_games", "", 1, False, ROWS, 30, "nvme") == []
      and D.to_unload("unload_for_games", "", 1, True, ROWS, 30, "nvme") == ["a", "b"])
check("without the welcome setup the choice is keep", D._choice()[0] == "keep")

# --- the gate rows and the tier
import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location(
    "base_jarvis_gate_for_model_disk",
    Path(__file__).resolve().parent.parent / "jarvis-backend" / "jarvis_gate.py")
G = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = G
spec.loader.exec_module(G)
row = G._RISK.get("remove_model")
check("the gate row says no undo, this PC", row and row[0] == "no" and row[1] == "local", row)
check("a denial is not a standing rule", "remove_model" in G._NO_RULE_FROM_DENIAL)
row = G._RISK.get("move_model")
check("moving: can be undone, this PC", row and row[0] == "yes" and row[1] == "local", row)
check("... and a denial is not a standing rule", "move_model" in G._NO_RULE_FROM_DENIAL)

# --- chat words
import jarvis_quick as Q  # noqa: E402
Q._model_known_refs = lambda: {"qwen3:8b": "qwen3:8b", "qwen3:14b": "qwen3:14b"}
for words in ("what models take the most space", "how much disk space do my models take",
              "which is the biggest model"):
    got = Q._model_disk_intent(words)
    check(f"'{words}' reads the sizes", got is not None and got.name == "model_disk", got)
got = Q._model_disk_intent("remove the model qwen3:8b")
check("'remove the model X' asks to remove it",
      got is not None and got.f["names"] == ["qwen3:8b"], got)
got = Q._model_disk_intent("delete qwen3:8b and qwen3:14b")
check("two names are one request", got is not None and len(got.f["names"]) == 2, got)
check("'remove all models' is refused by name",
      Q._model_disk_intent("remove all my models").f.get("all") is True)
for words, kind in (("where should my models go", "model_place"),
                    ("move qwen3:8b to the fast drive", "model_move"),
                    ("move qwen3:8b back", "model_move"),
                    ("how does atlas load models", "model_loading"),
                    ("unload the model after 15 minutes", "model_idle_minutes")):
    got = Q._model_disk_intent(words)
    check(f"'{words}' is {kind}", got is not None and got.name == kind, got)
for words in ("move the meeting back", "move the file to the fast drive", "keep the model loaded",
              "unload the model when idle"):
    check(f"'{words}' is left to others", Q._model_disk_intent(words) is None)
for words in ("remove the data model", "delete the note called shopping", "remove milk",
              "delete the model kit from my list"):
    check(f"'{words}' is not a model removal", Q._model_disk_intent(words) is None)

# --- a typed download that cannot work is said, not silently dropped (2027-01-02)


def pre(size_gb, fits=True, vram=1000, budget=28000, have=False):
    return lambda ref: {"size_gb": size_gb, "fits": fits, "vram_mb": vram,
                        "budget_mb": budget, "already_installed": have}


def problem(p, ref="qwen3:70b"):
    return D.download_problem(ref, D.Deps(preflight=p))


said = problem(pre(40, fits=False, vram=42000))
check("too big for the graphics memory is said, with both numbers",
      "Not downloaded" in said and "41 GB" in said and "27 GB" in said, said)
check("a model that fits goes on", problem(pre(5)) == "")
check("an unknown size goes on", problem(pre(0, fits=False)) == "")
check("one already here goes on", problem(pre(40, fits=False, have=True)) == "")


def boom(ref):
    raise ValueError("no")


check("a check that fails goes on", problem(boom) == "")
long_name = "hf.co/" + "x" * 150
said = problem(pre(40, fits=False, vram=42000), ref=long_name)
check("a long name still fits in what the apps show",
      len(json.dumps({"ok": False, "error": said})) < 200, len(said))


class Handler:
    """Just enough of the server's handler for the wrapper."""

    def __init__(self, path, body):
        raw = json.dumps(body).encode()
        self.path, self.rfile = path, io.BytesIO(raw)
        self.headers = email.message.Message()
        self.headers["Content-Length"] = str(len(raw))
        self.sent, self.seen = None, None

    def _send(self, code, out):
        self.sent = (code, out)

    def do_POST(self):
        self.seen = self.rfile.read(int(self.headers["Content-Length"]))


def read(h):
    return h.rfile.read(int(h.headers["Content-Length"]))


def wrapped(ok_token, preflight):
    cls = type("H", (Handler,), {})
    real = D.start_idle_watcher
    D.start_idle_watcher = lambda *a, **k: None
    try:
        D.install(cls, origin_ok=lambda h: True, token_ok=lambda h: ok_token, read_body=read,
                  deps=D.Deps(preflight=preflight))
    finally:
        D.start_idle_watcher = real
    h = cls("/api/models/install", {"ref": "qwen3:70b"})
    h.do_POST()
    return h


h = wrapped(True, pre(40, fits=False, vram=42000))
check("the download route refuses with the reason and starts nothing",
      h.sent is not None and h.sent[0] == 422 and "graphics memory" in h.sent[1]["error"]
      and h.seen is None, (h.sent, h.seen))
h = wrapped(True, pre(5))
check("one that fits reaches the server's own route with its body whole",
      h.sent is None and json.loads(h.seen) == {"ref": "qwen3:70b"}, (h.sent, h.seen))
asked = []
h = wrapped(False, lambda ref: asked.append(ref) or pre(40, fits=False)(ref))
check("without the token nothing is looked up; the server's own check answers",
      asked == [] and h.seen is not None, (asked, h.sent))

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
