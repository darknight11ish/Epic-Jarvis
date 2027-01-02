"""test_download_retry.py - a model download survives a dropped connection.

    python3 backend/test_download_retry.py

No network, no model, no real waiting: the pull is a fake that drops on cue and
the sleep is a list. Proves: a drop (error frame, exception or a cut-off stream)
is retried and the download finishes; new bytes reset the count; after
MAX_TRIES with no progress it stops and says so; a real error is not retried;
cancel ends the waiting; a download with no room is refused, before its card
where the size is known, on every path; and the ONE approval card - jarvis_models.install()
asks once however many retries happen - for install, model lab and tool updates.
"""
from __future__ import annotations

import sys
import tempfile
import threading
import urllib.error
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_download_retry.py")
import os  # noqa: E402
os.environ["OPENJARVIS_CONFIG_DIR"] = tempfile.mkdtemp(prefix="jarvis-dl-")
import jarvis_download_retry as R  # noqa: E402

#: These suites are about the connection, so the drive has plenty of room;
#: the room checks below set their own numbers.
GIB = 1024 ** 3
R.free_for_models = lambda: 900 * GIB
R._partly_downloaded = lambda: False
FAILED = []


def check(name, ok, detail=""):
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        FAILED.append(name)


def frame(done, digest="a", total=100, status="pulling"):
    return {"status": status, "digest": digest, "total": total, "completed": done}


SUCCESS = {"status": "success"}
DROP = {"error": "pull model manifest: Get \"https://registry.ollama.ai\": dial tcp: "
                 "lookup registry.ollama.ai: no such host"}


def script(*runs):
    """A fake pull: each call plays the next run; an exception in it is raised."""
    calls = []

    def pull(ref, timeout=0.0):
        calls.append(ref)
        for item in runs[min(len(calls), len(runs)) - 1]:
            if isinstance(item, BaseException):
                raise item
            yield item

    return pull, calls


def run(pull, **kw):
    waits, events = [], []
    kw.setdefault("sleep", lambda s: waits.append(s) or False)
    kw.setdefault("publish", lambda ref, state, words, n=0: events.append((state, words, n)))
    out = list(R.stream("m:1", pull, **kw))
    return out, waits, events


def room(M, LAB, TU, Yes):
    """No download that would leave the models' drive under 25 GB free."""
    disk = {"free": 0}
    R.free_for_models = lambda: disk["free"] * GIB
    weights = [frame(0, "w", 10 * GIB), frame(10 * GIB, "w", 10 * GIB), SUCCESS]

    def streamed(free, *runs):
        disk["free"] = free
        pull, calls = script(*runs)
        out, waits, events = run(pull)
        return out, calls, events

    out, calls, events = streamed(36, weights)
    check("room for it and 25 GB to spare: it downloads", out[-1] == SUCCESS, out)
    out, calls, events = streamed(34, weights)
    check("10 GB on a drive with 34 GB free stops at the first number, not at the end",
          len(out) == 1 and "not enough room" in out[0].get("error", ""), out)
    check("... in plain words, once, with no retry",
          "10.0 GB" in out[0]["error"] and "34.0 GB free" in out[0]["error"]
          and len(calls) == 1 and [e[0] for e in events] == ["failed"], (out, events))
    out, calls, _ = streamed(34, [frame(8 * GIB, "w", 10 * GIB),
                                  frame(10 * GIB, "w", 10 * GIB), SUCCESS])
    check("a half-finished download counts only what is missing", out[-1] == SUCCESS, out)
    # Ollama leaves "completed" out of a file's first line, and out of every
    # line while it is still 0.
    bare = {"status": "w", "digest": "w", "total": 10 * GIB}
    out, calls, _ = streamed(34, [bare, frame(8 * GIB, "w", 10 * GIB),
                                  frame(10 * GIB, "w", 10 * GIB), SUCCESS])
    check("... also when the first line does not say how much is already here",
          out[-1] == SUCCESS, out)
    out, calls, _ = streamed(34, [bare, bare, frame(1, "w", 10 * GIB), frame(10 * GIB, "w", 10 * GIB),
                                  SUCCESS])
    check("... and a new one is stopped at the first line that does",
          len(out) == 3 and "not enough room" in out[-1].get("error", ""), out)
    out, calls, _ = streamed(34, [frame(5 * GIB, "a", 5 * GIB), frame(0, "b", 6 * GIB),
                                  frame(0, "c", 6 * GIB), SUCCESS])
    check("files add up across one model", "error" in out[-1] and "12.0 GB" in out[-1]["error"], out)
    out, calls, _ = streamed(2, weights)
    check("a nearly full drive is refused before Ollama is asked", not calls and "error" in out[0], out)
    out, calls, _ = streamed(0, weights)
    check("free space that cannot be read is a no, and says so",
          not calls and "could not read" in out[0]["error"], out)

    # Every way in, through the real jarvis_models.install.
    cards, pulls = [], []

    def arm_again(size_gb):
        del cards[:], pulls[:]
        M._gate = lambda action, detail, prompt: cards.append(action) or Yes()
        M.preflight = lambda ref, models=None: {
            "already_installed": False, "fits": True, "size_gb": size_gb,
            "vram_mb": 1, "budget_mb": 2}

        def pull(ref, timeout=0.0):
            pulls.append(ref)
            yield from weights
        M._pull_lines = pull
        R.arm(M)

    arm_again(10)
    disk["free"] = 30
    got = M.install("m:1")
    check("Models card and phone: refused before any card",
          not got["ok"] and "not enough room" in got["reason"] and not cards and not pulls,
          (got, cards, pulls))
    disk["free"] = 60
    got = M.install("m:1")
    check("... and with room, one card and a download",
          got["ok"] and cards == ["download_model"] and pulls == ["m:1"], (got, cards))

    import jarvis_welcome as W
    arm_again(10)
    disk["free"] = 30
    W._set_download = lambda ref, status: said.__setitem__(ref, status)
    said = {}
    W.start_downloads({"confirm": True, "models": ["big:1", "big:2"]}, spawn=False,
                      installed=lambda ref: False)
    check("welcome setup: a list sent in the request is checked model by model",
          set(said) == {"big:1", "big:2"} and not cards and not pulls
          and all("not enough room" in s for s in said.values()), (said, cards))

    arm_again(0)
    row = {"ref": "o/n", "quant": "Q4_K_M", "quants": [{"label": "Q4_K_M", "bytes": 10 * GIB}]}
    got = LAB.download(row)
    check("chat's model download: the listing's size is used before the card",
          not got["ok"] and "not enough room" in got["state"] and not cards, (got, cards))

    arm_again(0)
    got = M.install("hf.co/o/unknown:Q4")
    check("a size nobody knows is still caught before the weights come in",
          not got["ok"] and "not enough room" in got["reason"] and cards == ["download_model"],
          (got, cards))
    got = TU._default_runner({"kind": "model", "name": "m:1"})
    check("a model update is checked too", not got["ok"] and "not enough room" in got["why"], got)

    arm_again(10)
    R._partly_downloaded = lambda: True
    disk["free"] = 30
    M.install("m:1")
    check("Continue on a kept half download still gets its card", cards == ["download_model"])
    M._gate("switch_model", {"ref": "m:1", "size_gb": 999}, "switch")
    check("other cards are left alone", cards[-1] == "switch_model", cards)


def main():
    pull, calls = script([frame(10), DROP], [frame(60), urllib.error.URLError("reset")],
                         [frame(80)], [frame(100), SUCCESS])
    out, waits, events = run(pull)
    check("three drops then success", len(calls) == 4 and out[-1] == SUCCESS, (calls, out[-1]))
    check("each reconnect is announced",
          [s for s, _, _ in events].count("reconnecting") == 3
          and "reconnecting" in events[0][1], events)
    check("progress resets the count, so the wait stays short", waits == [5, 5, 5], waits)
    check("the reconnecting line clears when bytes arrive",
          [s for s, _, _ in events][-1] == "downloading", events)

    pull, calls = script([DROP])
    out, waits, events = run(pull)
    check("no progress stops after MAX_TRIES", len(calls) == R.MAX_TRIES, len(calls))
    check("the waits back off", waits == [5, 10, 20, 40, 60, 120, 300], waits)
    check("the end says how many tries and Continue",
          f"tried {R.MAX_TRIES} times" in out[-1].get("error", "")
          and "Continue" in out[-1]["error"] and events[-1][0] == "stopped", out[-1])

    pull, calls = script([frame(5)])
    out, _, _ = run(pull)
    check("a stream cut off before success counts as a drop", len(calls) == R.MAX_TRIES,
          len(calls))

    pull, calls = script([{"error": "pull model manifest: file does not exist"}])
    out, waits, events = run(pull)
    check("a real error is not retried", len(calls) == 1 and not waits
          and events[0][0] == "failed", (calls, events))

    pull, calls = script([urllib.error.HTTPError("u", 404, "no", {}, None)])
    try:
        run(pull)
        raised = False
    except urllib.error.HTTPError:
        raised = True
    check("a 404 is raised, not retried", raised and len(calls) == 1)

    cancel = threading.Event()
    pull, calls = script([DROP])
    out, _, events = run(pull, cancel=cancel,
                         sleep=lambda s: cancel.set() or True)
    check("cancel ends the waiting", len(calls) == 1 and out[-1]["status"] == "cancelled",
          out[-1])

    # ---- one card, every path -----------------------------------------
    import jarvis_models as M
    import jarvis_model_lab as LAB
    cards = []

    class Yes:
        allowed, tier, reason, outcome = True, "ask", "", "approved"

    M._gate = lambda action, detail, prompt: cards.append(action) or Yes()
    M.preflight = lambda ref, models=None: {"already_installed": False, "fits": True,
                                            "size_gb": 1, "vram_mb": 1, "budget_mb": 2}
    M.is_installed = lambda ref: True
    R.DELAYS = (0,)
    pull, calls = script([DROP], [frame(100), SUCCESS])
    M._pull_lines = pull
    R.arm(M)
    R.arm(M)
    seen = []
    result = M.install("m:1", on_progress=seen.append)
    check("install(): one card across a retry, and it finished",
          cards == ["download_model"] and result.get("ok") and len(calls) == 2,
          (cards, result, calls))
    check("install(): progress says reconnecting",
          any(str(p.get("status", "")).startswith("reconnecting") for p in seen), seen)

    del cards[:], calls[:]
    row = {"ref": "o/n", "quant": "Q4_K_M", "quants": [{"label": "Q4_K_M"}]}
    pull2, calls2 = script([DROP], [SUCCESS])
    M._pull_lines = pull2
    R.arm(M)
    got = LAB.download(row)
    check("model lab: same retry, one card", got.get("ok") and len(calls2) == 2
          and cards == ["download_model"], (got, calls2, cards))

    import jarvis_tool_updates as TU
    pull3, calls3 = script([DROP], [SUCCESS])
    M._pull_lines = pull3
    R.arm(M)
    got = TU._default_runner({"kind": "model", "name": "m:1"})
    check("tool updates: same retry", got.get("ok") and len(calls3) == 2, (got, calls3))

    room(M, LAB, TU, Yes)

    print(f"\n{len(FAILED)} failed" if FAILED else "\nAll passed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
