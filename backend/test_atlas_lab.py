"""Atlas Lab in chat (2026-12-27): "what has not been tested?".

    py -3 test_atlas_lab.py
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="atlas-lab-"))
os.environ["OPENJARVIS_CONFIG_DIR"] = str(_TMP)
os.environ["JARVIS_CONFIG_DIR"] = str(_TMP)

from _where import require_shipped  # noqa: E402

require_shipped("jarvis_quick.py", "jarvis_feature_catalogue.py")

import jarvis_feature_catalogue as F  # noqa: E402
import jarvis_quick as Q  # noqa: E402

FAILS = []


def check(name, cond, detail=""):
    print(("ok    " if cond else "FAIL  ") + name + ("" if cond else f"  [{detail}]"))
    if not cond:
        FAILS.append(name)


def say(words):
    return Q._run_atlas_lab(Q._atlas_lab(words)).reply


for words in ("What has not been tested?", "what's untested", "how is testing going",
              "what failed testing"):
    got = Q.match(words)
    check(f"{words!r} is a Lab question", getattr(got, "name", None) == "atlas_lab",
          getattr(got, "name", None))
check("a sentence about testing something else is left alone",
      Q._atlas_lab("what has not been tested on my car") is None)

n = len(F.FEATURES)
check("with no notes file, everything is not tested",
      f"0 of {n} " in say("how is testing going"), say("how is testing going"))
first = F.FEATURES[0]
(_TMP / "atlas-lab.json").write_text(json.dumps(
    {"rows": {first["id"]: {"status": "failed", "note": "no sound"},
              "gone-feature": {"status": "passed"}}}), encoding="utf-8")
out = say("what failed testing")
check("a failed row is named with its note, and an unknown id is not counted",
      f"1 of {n} " in out and first["title"] in out and "no sound" in out, out)
(_TMP / "atlas-lab.json").write_text("{broken", encoding="utf-8")
check("a damaged file is said, never read as nothing tested",
      "could not read" in say("how is testing going"))

tool = Path(__file__).resolve().parent.parent / "tools" / "gen_lab_market.py"
if tool.exists():                           # only in a checkout of the repository
    ran = subprocess.run([sys.executable, str(tool), "--check"], capture_output=True, text=True)
    check("the Lab's GitHub list matches the notices", ran.returncode == 0, ran.stdout)

print(f"\n{len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
