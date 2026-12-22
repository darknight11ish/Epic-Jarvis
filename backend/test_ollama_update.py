"""test_ollama_update.py - noticing and updating Ollama (jarvis_ollama_update.py).

    python3 backend/test_ollama_update.py

No network, no installer, no processes: GitHub, the download, the signature and
the PC are fakes. Proves: a newer release is noticed; only Ollama's own release
address is accepted; a dropped download resumes; a wrong size, fingerprint,
signer or version refuses and deletes; the servers that were stopped are started
again even when the install fails; nothing happens without an approved "ask"
card; the chat sentences reach it.
"""
from __future__ import annotations

import hashlib
import io
import os
import sys
import tempfile
import urllib.error
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_ollama_update.py", "jarvis_quick.py")
TMP = Path(tempfile.mkdtemp(prefix="jarvis-ollama-up-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(TMP)
import jarvis_ollama_update as O  # noqa: E402

O._config_dir = lambda: TMP
O._say_log = []
FAILED = []
PASSED = []


def check(name, ok, detail=""):
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f"  {detail}"))
    (PASSED if ok else FAILED).append(name)


BODY = b"installer" * 1000
SHA = hashlib.sha256(BODY).hexdigest()
URL = O.DOWNLOAD_PREFIX + "v0.40.25/OllamaSetup.exe"


def release(url=URL, digest="sha256:" + SHA, tag="v0.40.25"):
    return {"tag_name": tag, "assets": [{"name": "OllamaSetup.exe", "size": len(BODY),
                                         "browser_download_url": url, "digest": digest}]}


GOOD_SIG = {"status": "Valid", "subject": "CN=Ollama Inc., O=Ollama Inc., C=CA",
            "version": "0.40.25"}


class Reply(io.BytesIO):
    def __init__(self, data, status=200):
        super().__init__(data)
        self.status = status


def flaky(drops):
    """An opener that gives `drops` partial answers, then the rest."""
    calls = []

    def opener(url, start):
        calls.append(start)
        if len(calls) <= drops:
            class Cut(Reply):
                def read(self, n=-1):
                    if self.tell():
                        raise ConnectionResetError("wifi")
                    return super().read(1000)
            return Cut(BODY[start:], 206 if start else 200)
        return Reply(BODY[start:], 206 if start else 200)

    return opener, calls


class FakePc:
    def __init__(self, code=0, down=(), boom=False):
        self.code, self.down, self.boom, self.did = code, list(down), boom, []

    def snapshot(self):
        return {"tasks": ["Lane A"], "app": True, "ports": [11434, 11436]}

    def stop(self, before):
        self.did.append("stop")

    def install(self, path):
        self.did.append("install")
        if self.boom:
            raise TimeoutError()
        return self.code

    def start(self, before):
        self.did.append("start")
        return self.down


class Card:
    def __init__(self, yes=True, tier="ask"):
        self.tier, self.allowed = tier, yes
        self.outcome = "approved" if yes else "refused"


def main():
    found = O.check_now(fetch=lambda u: release(), installed=lambda: "0.40.21")
    check("a newer release is noticed", found["newer"] and "0.40.25" in found["words"], found)
    same = O.check_now(fetch=lambda u: release(), installed=lambda: "0.40.25")
    check("the same version is up to date", same["ok"] and not same["newer"], same)
    bad = O.check_now(fetch=lambda u: release(url="https://evil.example/OllamaSetup.exe"),
                      installed=lambda: "0.40.21")
    check("another address is refused", not bad["ok"], bad)
    rel = found["release"]

    opener, calls = flaky(2)
    path = O.download(rel, TMP / "d", opener=opener, sleep=lambda s: None,
                      say=lambda *a: None)
    check("a dropped download resumes from where it was",
          path.read_bytes() == BODY and calls == [0, 1000, 2000], calls)

    def dead(url, start):
        raise urllib.error.URLError("down")

    try:
        O.download(rel, TMP / "e", opener=dead, sleep=lambda s: None, say=lambda *a: None)
        words = ""
    except O.Refused as exc:
        words = str(exc)
    check("it stops after the limit and says so", f"tried {O.TRIES} times" in words, words)

    for name, sig, r in (
            ("wrong signer", dict(GOOD_SIG, subject="CN=Evil Inc."), rel),
            ("look-alike signer", dict(GOOD_SIG, subject="CN=Ollama Inc. Evil"), rel),
            ("invalid signature", dict(GOOD_SIG, status="HashMismatch"), rel),
            ("wrong version", dict(GOOD_SIG, version="0.40.24"), rel),
            ("wrong fingerprint", GOOD_SIG, dict(rel, sha256="0" * 64)),
            ("wrong size", GOOD_SIG, dict(rel, size=5))):
        pc = FakePc()
        folder = TMP / "v" / name.replace(" ", "_")
        O.run_update(r, "0.40.21", pc=pc, folder=folder, sleep=lambda s: None,
                     opener=lambda u, s, _r=r: Reply(BODY[s:], 206 if s else 200),
                     signature=lambda p, _s=sig: _s)
        if name == "wrong size":
            pass
        check(f"{name}: nothing is stopped or installed", pc.did == [] and
              O.status()["state"] == "failed" and not list(folder.glob("*.exe")),
              (pc.did, O.status()))

    def go(pc, now="0.40.25"):
        return O.run_update(rel, "0.40.21", pc=pc, folder=TMP / "g", sleep=lambda s: None,
                            opener=lambda u, s: Reply(BODY[s:], 206 if s else 200),
                            signature=lambda p: GOOD_SIG, installed=lambda: now)

    pc = FakePc()
    words = go(pc)
    check("a good update: stop, install, start", pc.did == ["stop", "install", "start"]
          and O.status()["state"] == "done" and "0.40.21" in words, (pc.did, words))
    check("the old version is written down",
          O.record()["previous"] == "0.40.21" and "v0.40.21" in O.record()["previous_installer"],
          O.record())
    for name, pc in (("installer fails", FakePc(code=2)), ("installer hangs", FakePc(boom=True))):
        go(pc, now="0.40.21")
        check(f"{name}: the servers are started again", pc.did[-1] == "start"
              and O.status()["state"] == "failed", (pc.did, O.status()))
    words = go(FakePc(down=[11450]))
    check("a server that stays down is named", "11450" in words and "preset" in words, words)

    ran = []

    def ask(card, spawn_now=True):
        O._STATE.update(state="", words="")
        seen = []
        said = O.request_update(
            gate=lambda a, d, p: seen.append((a, p)) or card, spawn=lambda f: f(),
            fetch=lambda u: release(), installed=lambda: "0.40.21",
            runner=lambda r, had: ran.append((r["version"], had)), windows=True)
        return said, seen

    said, seen = ask(Card(yes=False))
    check("a no installs nothing", ran == [] and seen[0][0] == "update_ollama"
          and O.status()["state"] == "declined", (ran, seen))
    ask(Card(tier="auto"))
    check("a loosened tier installs nothing", ran == [], ran)
    said, seen = ask(Card())
    check("a yes runs it once, from the version on the card",
          ran == [("0.40.25", "0.40.21")] and "0.40.21" in seen[0][1]
          and "0.40.25" in seen[0][1], (ran, seen))

    O._remember(check=False)
    seen = []
    said = O.request_check(gate=lambda a, d, p: seen.append(a) or Card(),
                           spawn=lambda f: f(), fetch=lambda u: release(),
                           installed=lambda: "0.40.21")
    check("the first check asks on a card", seen == ["check_tool_updates"]
          and O.checking_allowed(), (said, seen))
    O.stop_checking()
    O.watch_once(fetch=lambda u: (_ for _ in ()).throw(AssertionError("looked")),
                 installed=lambda: "0.40.21")
    check("turned off, the daily look does not go online", not O.checking_allowed())

    # What the real PC half runs, with every command recorded instead.
    import jarvis_model_lanes as L
    ran_cmds = []
    lanes_tasks = ("Jarvis Ollama - App pinned to the headless card",
                   "Jarvis Ollama - Everyday model (RTX 2060)")
    L.scheduled_tasks = lambda: lanes_tasks
    L.task_running = lambda name: "Everyday" in name
    O._run = lambda argv, **kw: (ran_cmds.append(argv) or (0, "ollama app.exe"))
    O._answers = lambda port: port == 11436
    O.time.sleep = lambda s: None
    pc = O.Pc()
    before = pc.snapshot()
    check("the running lane and the app's own task are found",
          before == {"tasks": [lanes_tasks[1]], "app": True, "app_task": lanes_tasks[0],
                     "ports": [11436]}, before)
    pc.stop(before)
    check("stop ends the lane task and the servers, and holds the restarter",
          ["schtasks", "/end", "/tn", lanes_tasks[1]] in ran_cmds and L._HOLD_UNTIL > 0,
          ran_cmds)
    del ran_cmds[:]
    down = pc.start(before)
    check("start runs the app's task and the lane's task, then releases",
          [c[-1] for c in ran_cmds if c[:2] == ["schtasks", "/run"]] == list(lanes_tasks)
          and down == [] and L._HOLD_UNTIL == 0, (ran_cmds, down))

    import jarvis_quick as Q
    for text, intent in (("is there a newer Ollama?", "ollama_update_check"),
                         ("check for Ollama updates", "ollama_update_check"),
                         ("can you update Ollama please", "ollama_update_run"),
                         ("how is the Ollama update going", "ollama_update_status"),
                         ("stop checking for Ollama updates", "ollama_update_off")):
        got = Q.match(text)
        check(f"chat: {text}", got is not None and got.name == intent,
              getattr(got, "name", got))
    got = Q.match("update my models")
    check("chat: update my models keeps its own meaning",
          got is not None and got.name == "tool_updates_apply", getattr(got, "name", got))

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
