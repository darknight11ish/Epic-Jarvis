"""test_download_retry.py - a model download survives a dropped connection.

    python3 backend/test_download_retry.py

No network, no model, no real waiting: the pull is a fake that drops on cue and
the sleep is a list. Proves: a drop (error frame, exception or a cut-off stream)
is retried and the download finishes; new bytes reset the count; after
MAX_TRIES with no progress it stops and says so; a real error is not retried;
cancel ends the waiting; and the ONE approval card - jarvis_models.install()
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

    print(f"\n{len(FAILED)} failed" if FAILED else "\nAll passed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
