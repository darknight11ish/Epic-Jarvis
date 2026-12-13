"""test_tool_updates_undo.py - "update my tools" saves the versions first, and
"undo the tool update" puts them back (2026-12-13).

    python -B backend/test_tool_updates_undo.py

The owner picked this from the code review: an update let pip move other
packages too and kept no record of what was there. Proves:
1. every installed version is saved to a dated file BEFORE the first install,
   and nothing is installed when it cannot be saved;
2. what changed (old -> new, added, removed) is worked out and said;
3. the undo card names every package and the exact version it goes back to;
4. on a yes, exactly those versions are put back and the added ones removed;
5. a missing or changed snapshot is refused; an undo happens once;
6. chat: "undo the tool update" reaches the undo, "undo that" keeps its path.
pip is never run: the installed versions and both runners are fakes.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace as NS

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.pop("JARVIS_BACKEND", None)
os.environ["JARVIS_CONFIG_DIR"] = tempfile.mkdtemp(prefix="toolupundo_")
from _where import require_shipped  # noqa: E402

require_shipped("jarvis_tool_updates.py")
import jarvis_tool_updates as TU  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def yes(a, d, p):
    return NS(allowed=True, outcome="approved", tier="ask")


def no(a, d, p):
    return NS(allowed=False, outcome="denied", tier="ask")


def report():
    return {"checked_at": time.time(), "summary": "x", "groups": [
        {"ecosystem": "Python packages", "items": [
            {"name": "filelock", "current": "3.0.0", "latest": "3.1.0", "outdated": True,
             "target": "3.1.0", "released": "2026-11-01", "age_days": 30,
             "eligible_after_7_days": True, "bump": "minor", "advisories": []}],
         "unreachable": []}]}


BEFORE = {"filelock": "3.0.0", "idna": "3.0", "oldthing": "1.2", "pip": "24.0"}


class Env:
    """A fake Python environment: freeze() reads it, the runners change it."""
    def __init__(self, pk):
        self.pk = dict(pk)
        self.events = []

    def freeze(self):
        self.events.append("freeze")
        return dict(self.pk)

    def update_runner(self, item):
        # What a real `pip install filelock==3.1.0` may do: move another
        # package, pull a new one in and drop an old one.
        self.events.append("install")
        self.pk.update(filelock=item["target"], idna="3.4", newdep="0.9")
        self.pk.pop("oldthing", None)
        return {"ok": True}

    def undo_runner(self, plan):
        self.events.append(("undo", json.dumps(plan, sort_keys=True)))
        for p in plan["restore"]:
            self.pk[p["name"]] = p["to"]
        for p in plan["remove"]:
            self.pk.pop(p["name"], None)
        return {"ok": True}


def fresh():
    TU._reset_for_tests()
    for f in TU.snapshot_dir().glob("*") if TU.snapshot_dir().is_dir() else ():
        f.unlink()
    TU._R_STATE["report"] = report()


def update(env, gate=yes):
    seen = []

    def g(a, d, p):
        seen.append((a, d, p))
        return gate(a, d, p)
    out = TU.request_apply({"kind": "python"}, gate=g, tier_of=lambda a: "ask",
                           spawn=lambda fn: fn(), runner=env.update_runner,
                           freeze=env.freeze)
    return out, seen


def undo(env, gate=yes, body=None, tier="ask"):
    seen = []

    def g(a, d, p):
        seen.append((a, d, p))
        return gate(a, d, p)
    out = TU.request_undo(body or {}, gate=g, tier_of=lambda a: tier, spawn=lambda fn: fn(),
                          runner=env.undo_runner, freeze=env.freeze)
    return out, seen


# 1. the snapshot is saved before the install
fresh()
env = Env(BEFORE)
(code, out), seen = update(env)
check("the update started", code == 202 and out.get("ok"), str(out))
check("the versions were read before the install, and again after",
      env.events[:2] == ["freeze", "install"] and env.events[-1] == "freeze", str(env.events))
rows = TU._read_index()
check("one snapshot is listed in index.json", len(rows) == 1, str(rows))
snap_file = TU.snapshot_dir() / rows[0]["file"]
saved = json.loads(snap_file.read_text(encoding="utf-8"))
check("the dated snapshot file holds every version from before",
      saved["packages"] == BEFORE and rows[0]["file"].startswith(time.strftime("%Y-")),
      str(saved))
check("its hash is written beside it", len(rows[0].get("sha256") or "") == 64)
check("the update card says the versions are saved first",
      "saved first" in seen[0][2] and "undo the tool update" in seen[0][2], seen[0][2])

# 2. the diff
ch = TU.apply_view()["changes"]
check("what changed: the package asked for and the one pip moved",
      ch["changed"] == {"filelock": ["3.0.0", "3.1.0"], "idna": ["3.0", "3.4"]}, str(ch))
check("what changed: added and removed",
      ch["added"] == {"newdep": "0.9"} and ch["removed"] == {"oldthing": "1.2"}, str(ch))
check("said plainly", ch["words"] == ("Changed: filelock 3.0.0 -> 3.1.0, idna 3.0 -> 3.4. "
                                      "Newly installed: newdep 0.9. Removed: oldthing 1.2."),
      ch["words"])
offer = TU.apply_view()["undo"]
check("the result offers the undo for that snapshot",
      offer and offer["snapshot"] == rows[0]["id"] and offer["words"] == ch["words"], str(offer))

# 3. the undo card lists every package and the exact version
(code, out), seen = undo(env, gate=no)
check("a no puts nothing back", code == 202 and not any(
    isinstance(e, tuple) for e in env.events) and
    TU.apply_view()["undo_result"]["outcome"] == "denied", str(TU.apply_view()["undo_result"]))
action, detail, text = seen[0]
check("the card is raised under tool_update_undo", action == "tool_update_undo")
for name, words in (("filelock", "filelock: 3.1.0 back to 3.0.0"),
                    ("idna", "idna: 3.4 back to 3.0"),
                    ("oldthing", "oldthing: put back at 1.2 (the update removed it)"),
                    ("newdep", "newdep 0.9")):
    check(f"the card names {name} and its version", words in text, text)
check("the card says nothing else moves", "--no-deps" in text and "once" in text, text)
check("the card's detail lists them as data too",
      detail["packages"] == [{"name": "filelock", "to": "3.0.0"}, {"name": "idna", "to": "3.0"},
                             {"name": "oldthing", "to": "1.2"}]
      and detail["remove"] == ["newdep"] and detail["replaces"] is True, str(detail))

# 4. a yes reinstalls exactly those versions
(code, out), seen = undo(env)
check("the undo was raised", code == 202 and out.get("ok"), str(out))
plan = json.loads([e for e in env.events if isinstance(e, tuple)][-1][1])
check("the runner got exactly the saved versions",
      plan["restore"] == [{"name": "filelock", "now": "3.1.0", "to": "3.0.0"},
                          {"name": "idna", "now": "3.4", "to": "3.0"},
                          {"name": "oldthing", "now": None, "to": "1.2"}], str(plan))
check("and removes only what the update added",
      plan["remove"] == [{"name": "newdep", "now": "0.9"}], str(plan))
check("the environment is back as it was", env.pk == BEFORE, str(env.pk))
res = TU.apply_view()["undo_result"]
check("said as done", res["outcome"] == "undone" and "Restart Atlas" in res["words"], str(res))
check("no undo is offered any more", TU.apply_view()["undo"] is None)

# 5. once only
(code, out), seen = undo(env)
check("a second undo of the same update is refused, with no card",
      code == 409 and "already undone" in out["error"] and not seen, str(out))


def default_runner_args():
    """The real undo runner's pip arguments, with subprocess faked."""
    import subprocess
    calls = []
    real = subprocess.run
    subprocess.run = lambda args, **k: calls.append((args, k)) or NS(returncode=0, stdout="",
                                                                     stderr="")
    try:
        TU._default_undo_runner({"restore": [{"name": "filelock", "to": "3.0.0", "now": "3.1.0"}],
                                 "remove": [{"name": "newdep", "now": "0.9"}]})
    finally:
        subprocess.run = real
    return calls


calls = default_runner_args()
check("the real runner pins exactly, with --no-deps, then uninstalls the added one",
      [c[0][1:] for c in calls] == [["-m", "pip", "install", "--no-deps", "--no-input",
                                     "filelock==3.0.0"],
                                    ["-m", "pip", "uninstall", "-y", "newdep"]]
      and all(c[1].get("shell") is False for c in calls), str(calls))

# refusal when the snapshot cannot be saved
fresh()
env = Env(BEFORE)
real_dir = TU.snapshot_dir
blocker = Path(tempfile.mkdtemp(prefix="toolupundo_block_")) / "a-file"
blocker.write_text("x", encoding="utf-8")
TU.snapshot_dir = lambda: blocker / "snaps"        # a folder that cannot be made
try:
    update(env)
finally:
    TU.snapshot_dir = real_dir
r = TU.apply_view()["results"]
check("nothing is installed when the snapshot cannot be saved",
      "install" not in env.events and env.pk == BEFORE, str(env.events))
check("and it says why", r and r[0]["outcome"] == "refused"
      and r[0]["why"] == TU.SNAPSHOT_FAILED_WORDS, str(r))
fresh()
env = Env({})
update(env)
check("an environment that reads as empty is refused too", "install" not in env.events)

# a changed or missing snapshot is refused
fresh()
env = Env(BEFORE)
update(env)
row = TU._read_index()[0]
path = TU.snapshot_dir() / row["file"]
path.write_text(path.read_text(encoding="utf-8").replace('"3.0.0"', '"0.0.1"'),
                encoding="utf-8")
(code, out), seen = undo(env)
check("a changed snapshot is refused, with no card",
      code == 409 and "changed since it was saved" in out["error"] and not seen, str(out))
path.unlink()
(code, out), seen = undo(env)
check("a missing snapshot is refused, with no card",
      code == 409 and "missing" in out["error"] and not seen, str(out))

# a snapshot changed WHILE the card waits is refused at the yes
fresh()
env = Env(BEFORE)
update(env)
row = TU._read_index()[0]
path = TU.snapshot_dir() / row["file"]


def gate_then_tamper(a, d, p):
    path.write_text(path.read_text(encoding="utf-8").replace('"1.2"', '"9.9"'),
                    encoding="utf-8")
    return yes(a, d, p)


undo(env, gate=gate_then_tamper)
check("a snapshot changed while the card waited runs nothing",
      not any(isinstance(e, tuple) for e in env.events)
      and TU.apply_view()["undo_result"]["outcome"] == "refused",
      str(TU.apply_view()["undo_result"]))

# the tier must be ask; nothing to undo says so
fresh()
env = Env(BEFORE)
update(env)
(code, out), seen = undo(env, tier="auto")
check("a looser tier is refused before any card", code == 503 and not seen, str(out))
fresh()
(code, out), seen = undo(Env(BEFORE))
check("with no update saved there is nothing to undo", code == 409 and not seen, str(out))

# only the newest SNAPSHOT_KEEP are kept
fresh()
for _ in range(TU.SNAPSHOT_KEEP + 2):
    TU._take_snapshot(lambda: dict(BEFORE))
files = sorted(p.name for p in TU.snapshot_dir().glob("*.json") if p.name != "index.json")
check(f"only the newest {TU.SNAPSHOT_KEEP} snapshots are kept",
      len(TU._read_index()) == TU.SNAPSHOT_KEEP and len(files) == TU.SNAPSHOT_KEEP,
      f"{len(TU._read_index())} {len(files)}")
check("no half-written file is left behind",
      not list(TU.snapshot_dir().glob("*.tmp")))

# the route
fresh()
code, out = TU.handle_post(TU.UNDO_ROUTE, {})
check("the undo route reaches the undo",
      TU.UNDO_ROUTE == "/api/tool_updates/undo" and code == 409
      and "no saved tool update" in out.get("error", ""), str(out))

# chat
try:
    import jarvis_quick as Q
except Exception as exc:  # pragma: no cover - quick is shipped beside it
    Q = None
    check("jarvis_quick imports", False, repr(exc))
if Q is not None:
    for said in ("undo the tool update", "undo the last tool update",
                 "can you undo my tool updates", "put my tools back"):
        i = Q.match(said)
        check(f"chat: {said!r} -> tool_updates_undo",
              i is not None and i.name == "tool_updates_undo", repr(i))
    check("chat: 'undo that' keeps its own path", Q.match("undo that").name == "undo")
    check("chat: 'update my tools' keeps its own path",
          Q.match("update my tools").name == "tool_updates_apply")
    fresh()
    env = Env(BEFORE)
    update(env)
    real = TU.request_undo
    TU.request_undo = lambda body: real(body, gate=no, tier_of=lambda a: "ask",
                                        spawn=lambda fn: fn(), runner=env.undo_runner,
                                        freeze=env.freeze)
    try:
        r = Q.run(Q.match("undo the tool update"), None, time.time())
    finally:
        TU.request_undo = real
    check("chat raises the one card and names how many packages",
          "one approval card" in r.reply and "all 4 package(s)" in r.reply
          and "filelock 3.0.0 -> 3.1.0" in r.reply, r.reply)
    fresh()
    r = Q.run(Q.match("undo the tool update"), None, time.time())
    check("chat with nothing to undo says nothing changed",
          r.reply.startswith("Nothing was changed: there is no saved tool update"), r.reply)

print(f"\n{len(PASSED)} passed, 0 skipped, {len(FAILED)} failed")
if FAILED:
    print("failed: " + "; ".join(FAILED))
    sys.exit(1)
