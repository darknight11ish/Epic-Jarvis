#!/usr/bin/env python3
"""Writes "Animal options"'s contract file for both apps, and checks it.

    python3 tools/gen_animal_cases.py            # write both copies
    python3 tools/gen_animal_cases.py --check    # compare only

Made by the real code (backend/jarvis_animal.py) - nothing is written by
hand:

    jarvis-desktop/tests/fixtures/animal-cases.json
    jarvis-client/app/src/test/resources/contract/animal-cases.json

(byte-identical). It holds:

  * what GET /api/animal answers on a PC nobody has changed (`view`), so
    both apps' fallback words (animal-shared.js SWITCHES, the phone's
    AnimalOptions.SWITCHES) are the PC's word for word;
  * `step_device` for every change in every starting tuning (`steps`), so
    the desktop's stepTuning and the phone's AnimalOptions.step make the
    same change from the same `face_tuning` header value;
  * what Jarvis says for each (`device_said`) and the words for an older PC.

The desktop's tests/animal-settings.mjs and the phone's AnimalOptionsTest
read it.
"""
import datetime as dt
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
_TMP = tempfile.mkdtemp(prefix="jarvis-animal-cases-")
os.environ["OPENJARVIS_CONFIG_DIR"] = _TMP
for p in (BACKEND, BACKEND / "rebuilt"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import jarvis_animal as AN  # noqa: E402

AN._config_dir = lambda: Path(_TMP)

# One fixed day. The
# document lists the holidays coming in the next year, so with today's date
# --check went red by itself the day a new one came into view (2026-12-24).
import jarvis_face_extras as FX  # noqa: E402

# Noon on the machine's own clock: "Follow the day and weather" goes by the
# local hour, so a fixed UTC instant wrote a different file in each time zone.
FX.clock = lambda: dt.datetime(2026, 12, 23, 12, 0).timestamp()

DESKTOP = ROOT / "jarvis-desktop" / "tests" / "fixtures" / "animal-cases.json"
PHONE = (ROOT / "jarvis-client" / "app" / "src" / "test" / "resources" / "contract"
         / "animal-cases.json")

#: Starting points: the default, each end, and a few in between.
TUNINGS = [
    {"quality": "high", "frameRate": "auto", "autoAdjust": True},
    {"quality": "low", "frameRate": "30", "autoAdjust": False},
    {"quality": "medium", "frameRate": "60", "autoAdjust": False},
    {"quality": "max", "frameRate": "max", "autoAdjust": False},
    {"quality": "high", "frameRate": "auto", "autoAdjust": False},
    {"quality": "low", "frameRate": "120", "autoAdjust": True},
]


def render() -> str:
    view = AN.view()
    # What both apps do. Ultra is the desktop's alone (its own tests hold it).
    SHARED = [c for c in AN.DEVICE_CHANGES if c != AN.ULTRA]
    steps = [{"from": t, "change": c, **AN.step_device(t, c)}
             for t in TUNINGS for c in SHARED]
    # Size and speed (owner, 2026-12-12): each app's own ladder of sizes.
    ladders = {"desktop": (AN.DESKTOP_SIZES, AN.DESKTOP_SIZE_DEFAULT),
               "phone": (AN.PHONE_SIZES, AN.PHONE_SIZE_DEFAULT)}
    look_steps = []
    for app, (sizes, default) in ladders.items():
        starts = [{"size": i, "speed": sp} for i, _ in sizes for sp in (0.25, 0.5, 1.0)]
        starts.append({"size": "unknown", "speed": 0.75})
        look_steps += [{"app": app, "from": lk, "change": c, **AN.step_look(lk, c, sizes, default)}
                       for lk in starts for c in AN.LOOK_CHANGES]
    doc = {"view": view, "missing": AN.MISSING, "defaults": AN.DEFAULTS,
           "device_changes": SHARED,
           "device_said": {k: w for k, w in AN.DEVICE_SAID.items() if k != AN.ULTRA},
           "steps": steps, "look_changes": list(AN.LOOK_CHANGES),
           "phone_changes": list(AN.PHONE_CHANGES),
           "speeds": [[sp, w] for sp, w in AN.SPEEDS],
           "sizes": {app: {"ladder": [[i, w] for i, w in sizes], "default": default}
                     for app, (sizes, default) in ladders.items()},
           "look_steps": look_steps}
    return json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv) -> int:
    text = render()
    if "--check" in argv:
        stale = [str(p.relative_to(ROOT)) for p in (DESKTOP, PHONE)
                 if not p.exists() or p.read_text(encoding="utf-8") != text]
        if stale:
            print("out of date - run python3 tools/gen_animal_cases.py:\n  " + "\n  ".join(stale))
            return 1
        print("animal cases: up to date")
        return 0
    for p in (DESKTOP, PHONE):
        p.parent.mkdir(parents=True, exist_ok=True)
        # newline="\n": without it, Python's text mode writes CRLF on Windows
        # and LF anywhere else, so the file this tool writes is not the same on
        # every machine. The repository is LF everywhere (.gitattributes).
        p.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {p.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
