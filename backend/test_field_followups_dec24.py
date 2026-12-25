#!/usr/bin/env python3
"""The 2026-12-24 field test, the parts #2437 does not cover: a second copy of
the preset's model, "I'll keep this stored here", and a video that could not be
followed."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

# Never the owner's real settings or change journal, even when run directly.
_HOME = tempfile.mkdtemp()
for _key in ("OPENJARVIS_CONFIG_DIR", "JARVIS_CONFIG_DIR", "OPENJARVIS_HOME", "JARVIS_HOME",
             "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"):
    os.environ[_key] = _HOME

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from _where import require_shipped  # noqa: E402
require_shipped("jarvis_claims.py", "jarvis_model_lanes.py", "jarvis_watch_along.py")

import jarvis_claims as C  # noqa: E402
import jarvis_model_lanes as L  # noqa: E402
import jarvis_presets as P  # noqa: E402
import jarvis_watch_along as W  # noqa: E402

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


BIG = "gemma4:26b-a4b-it-qat"


def main() -> int:
    # --- one copy of the preset's model --------------------------------------
    loaded = {}
    unloaded = []

    class Fake:
        def __init__(self, url):
            self.port = int(url.rsplit(":", 1)[1])

        def ps(self):
            return list(loaded.get(self.port, []))

        def unload(self, name):
            unloaded.append((self.port, name))

    def drop(chat_port, **ports):
        loaded.clear()
        loaded.update({int(k[1:]): v for k, v in ports.items()})
        unloaded.clear()
        P._persisted_lane_url = lambda: f"http://127.0.0.1:{chat_port}"
        return L.drop_duplicate_copy(ollama=Fake)

    check("a second copy on the everyday lane is unloaded",
          drop(11450, p11450=[BIG], p11436=[BIG]) == [BIG] and unloaded == [(11436, BIG)], unloaded)
    check("... not while the pooled lane holds nothing",
          drop(11450, p11450=[], p11436=[BIG]) == [] and not unloaded)
    check("... not while chat uses the everyday lane",
          drop(11436, p11450=[BIG], p11436=[BIG]) == [] and not unloaded)
    check("... a different model there is left alone",
          drop(11450, p11450=[BIG], p11436=["qwen3.5:9b"]) == [] and not unloaded)

    # --- "I'll keep this stored here" ----------------------------------------
    for words in ("I'll keep this stored here.", "I will keep that saved for you.",
                  "I've stored that.", "I have kept it on file."):
        check(f"nothing saved, so a claim: {words!r}", C.claims_done(words))
    for words in ("I'll keep it short.", "I'll keep that in mind.", "Should I keep this saved?",
                  "If you like, I'll keep this stored here.", "Keep this stored somewhere cool."):
        check(f"not a claim: {words!r}", not C.claims_done(words))

    # --- a video that could not be followed ----------------------------------
    now = [1000.0]

    class YT:
        def show(self, rid):
            return 200, {"ok": True, "request": {"state": "failed", "message": "No captions for this video."}}

    engine = W.Together(mono=lambda: now[0], youtube=lambda: YT(), publish=lambda *a: None, run_loop=False)
    W.ENGINE = engine
    engine.state, engine.rid = "waiting", "r1"
    engine.tick()
    for words in ("are we watching a video?", "what happens in the video?", "where are we in the video"):
        check(f"after a failure, answered here: {words!r}", W.hear(words) == {"do": "where"}, W.hear(words))
    check("... with the reason", engine.status()["message"] == "No captions for this video.",
          engine.status()["message"])
    now[0] += W.FAILED_HELD_S + 1
    check("... and not for ever", W.hear("what happens in the video?") is None)

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
