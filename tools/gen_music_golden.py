#!/usr/bin/env python3
"""What the phone's copy of moving to music must match, made by the desktop's
own critter-music.js: each character's pose part way through tapping, playing
and dancing, the beat clock following a song, and which way is picked.

    python3 tools/gen_music_golden.py          write it
    python3 tools/gen_music_golden.py --check  fail if it is behind
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "jarvis-desktop" / "src"
OUT = ROOT / "jarvis-client/app/src/test/resources/music-golden.json"

NODE = r"""
for (const f of ["critter-pose.js", "critter-council.js", "critter-music.js"]) require(process.argv[1] + "/" + f);
const C = globalThis.CritterPose, M = C.music, L = [];
const keep = ["uBodyPos", "uHeadR0", "uHeadR1", "uBodyR0", "uFx", "uEyes", "uLook", "uOrb", "uHandL", "uHandR", "uHandL2", "uHandR1", "uElL", "uElR", "uFootL", "uFootR"];
const W = [{ tap: 1 }, { play: 1 }, { dance: 1 }, { tap: 0.3, play: 0.7 }, { play: 0.4, dance: 0.5 }];
Object.keys(M.HOW).forEach((id, i) => W.forEach((w0, j) => [0, 0.42, 1.8].forEach((d, k) => {
  const w = { tap: 0, play: 0, dance: 0, turn: j === 2 ? 0.7 * k : 0, notch: j === 1 || j === 2 ? 0.45 * k : 0, ...w0 };
  const b = 3 + 5 * i + j + d + 0.01, bpm = 90 + 10 * j, e = 0.3 + 0.2 * k, t = 40.3 + 7 * i + j, size = j === 2 && k === 2 ? 0.6 : 1;
  const sp = C.species[id], music = Math.max(w.tap, w.play, w.dance);
  const U = sp.uniforms(M.groove(id, sp.pose("idle", "idle", 60, t, 0, {}, {}, { music }), w, M.beat(b, bpm, e), { turn: w.turn, notch: w.notch, size }), 0);
  L.push({ kind: "pose", id, t, b, bpm, e, size, ...w, music, away: U.uAway[0], uniforms: Object.fromEntries(keep.map((q) => [q, U[q]])) });
})));
// A song heard a little unevenly, stopping; and each one's way of going in and out of it.
let c = M.START, r = null;
for (let i = 0; i < 260; i++) {
  const now = 100 + i * 0.05, free = i < 40;
  if (i % 20 === 5 && i < 120) r = { bpm: 118 + (i % 3), at: now - 0.31 + 0.02 * (i % 7), e: 0.2 + i / 200, heard: now };
  c = M.clockStep(c, r, now, 0.05, free);
  if (i % 13 === 0 || i === 45) L.push({ kind: "clock", i, b: c.b, bpm: c.bpm, e: c.e, on: c.on });
}
for (const id of ["navigator", "prism", "moonherald", "vanguard", "steward"]) {
  let s = M.REST;
  for (let i = 0; i < 700; i++) {
    const m = M.beat(i * 0.04, 120, 0.5), want = i < 40 ? "" : i < 420 ? "dance" : i < 560 ? "play" : i < 640 ? "tap" : "";
    s = M.movesStep(s, id, m, 0.02, want, 0.6);
    if (i % 23 === 0) L.push({ kind: "moves", id, i, tap: s.tap, play: s.play, dance: s.dance, turn: s.turn, notch: s.notch });
  }
}
for (const id of Object.keys(M.HOW)) L.push({ kind: "choose", id, picks: [0, 17, 40, 90, 200, 333].map((b, i) => M.choose(id, b, 0.15 * (i + 1))) });
const n = (k, v) => (typeof v === "number" ? Math.round(v * 1e5) / 1e5 : v);
process.stdout.write("[\n" + L.map((x) => JSON.stringify(x, n)).join(",\n") + "\n]\n");
"""


def main() -> int:
    text = subprocess.run(["node", "-e", NODE, str(SRC)], check=True, capture_output=True, text=True).stdout
    if "--check" in sys.argv:
        same = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print("ok: it matches" if same else "FAIL: run python3 tools/gen_music_golden.py")
        return 0 if same else 1
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print("wrote", OUT.relative_to(ROOT), len(text))
    return 0


if __name__ == "__main__":
    sys.exit(main())
