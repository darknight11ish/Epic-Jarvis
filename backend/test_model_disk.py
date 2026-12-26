"""test_model_disk.py - jarvis_model_disk.py: sizes, the one card, the refusals.

No network and no Ollama: tags, loaded, delete, gate and the model store are all
handed in; the store is a small folder built here.

Run: python -B backend/test_model_disk.py
"""
from __future__ import annotations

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

print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
