#!/usr/bin/env python3
"""How much each part of the owner's own character adds to its drawing.

    python3 tools/made_cost.py             # measure every part; writes critters/made/cost.json
    python3 tools/made_cost.py --check 40  # 40 random mixes: is the sum of the parts the real size?

A character built in the Face studio ("Build it into Atlas", 2026-12-24) is
joined from parts, and Android refuses a drawing over a size (shader_size.py).
Which mixes fit cannot be looked up: there are more than five thousand. So each part
is measured once, as what it adds to every step of the march and what it adds
once, and backend/jarvis_face_made.py picks for each mix the most steps that
stay inside the limit (`steps_for`). Its `COST` is a copy of what this writes,
and test_face_made.py holds the two equal: after a change to kit.sksl, run
gen_critters.py, then this, then copy the numbers over.

`heaviest` gives shader_size.py the largest mixes there are, so CI measures
those for real on every run.

Needs glslangValidator, as shader_size.py does.
"""
from __future__ import annotations

import itertools
import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for folder in ("tools", "backend"):
    sys.path.insert(0, str(ROOT / folder))

import gen_critters as G  # noqa: E402
import jarvis_face_made as M  # noqa: E402
import shader_size as Z  # noqa: E402

COST = G.MADE / "cost.json"
KINDS = M._KINDS
PLAIN = {"head": "person", "hair": "none", "whiskers": "none", "top": "tee", "low": "legs", "back": "none"}


def kit() -> dict:
    return json.loads(G.OUT_MADE_PHONE.read_text(encoding="utf-8"))


def text(k: dict, q: dict, steps: int) -> str:
    """The phone's own drawing of a mix (MadeParts.source), in GLSL clothes."""
    p = k["parts"]
    hair = next(paint for _n, part, paint in M.HAIR.values() if part == q["hair"])
    back = "fur" if q["back"] == "tuft" else M.BACKS[q["back"]][1]
    return (G.GLSL_HEAD + k["head"] + f"const int MARCH_STEPS = {steps};\nconst float4 SPAN = float4(0.4, 0.5, 0.1, 0.5);\n"
            "const float SHADOW = 0.36;\nconst float GLOVE = 0.0;\n" + k["frame"] + k["toon"] + (k["human"] if q["head"] == "person" else "")
            + p["frame"] + p["paint"] + p["hair " + q["hair"]] + p["hairpaint " + hair] + p["whiskers " + q["whiskers"]] + p["head " + q["head"]]
            + p["top " + q["top"]] + p["low " + q["low"]] + p["back " + q["back"]] + p["backpaint " + back] + p["join"] + k["tail"] + G.GLSL_MAIN)


def split(k: dict, q: dict) -> tuple:
    """(what each step costs, what is there once). Android adds three steps' worth of its own."""
    a, b = Z.measure(text(k, q, 10)), Z.measure(text(k, q, 11))
    return b - a, a - 13 * (b - a)


def mixes() -> list:
    """Every joining of parts the builder can make."""
    seen = {}
    for head, hair, beard, top, low, back in itertools.product(M.HEADS, M.HAIR, ("none", "thick"), M.TOPS, M.LOWS, M.BACKS):
        q = M.parts(M.whole({"head": head, "hair": hair, "beard": beard, "top": top, "low": low, "back": back}))
        seen[tuple(q[x] for x in KINDS)] = q
    return list(seen.values())


def heaviest(n: int = 3) -> dict:
    """The mixes that come closest to the limit, as drawn: name to GLSL."""
    k = kit()
    worst = sorted(mixes(), key=lambda q: -M.size_of(q, M.steps_for(q)))[:n]
    return {"your own (" + ", ".join(q[x] for x in KINDS) + ")": text(k, q, M.steps_for(q)) for q in worst}


def main() -> None:
    k = kit()
    with ThreadPoolExecutor(4) as pool:
        if "--check" in sys.argv:
            n = int(sys.argv[sys.argv.index("--check") + 1])
            pick = random.Random(4).sample(mixes(), n)
            real = list(pool.map(lambda q: Z.measure(text(k, q, M.steps_for(q))), pick))
            off = max(abs(r - M.size_of(q, M.steps_for(q))) for r, q in zip(real, pick))
            print(f"{n} mixes of {len(mixes()):,}: the largest is {max(real):,} (held to {Z.BUDGET:,}); the sum of the parts is off by {off} at most")
            sys.exit(1 if max(real) > Z.BUDGET or off > 400 else 0)
        base = split(k, PLAIN)
        names = [name for name in M.COST if name != "base"]
        rows = list(pool.map(lambda name: split(k, {**PLAIN, name.split(" ", 1)[0]: name.split(" ", 1)[1]}), names))
    out = {"base": list(base), **{name: [r[0] - base[0], r[1] - base[1]] for name, r in zip(names, rows)}}
    COST.write_text("{\n" + ",\n".join(f" {json.dumps(name)}: {json.dumps(v)}" for name, v in out.items()) + "\n}\n", encoding="utf-8")
    print(f"wrote {COST.relative_to(ROOT)}; copy it into jarvis_face_made.COST")


if __name__ == "__main__":
    main()
