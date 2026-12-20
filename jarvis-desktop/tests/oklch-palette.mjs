/**
 * The "Even" palette: the spec's 50 colours redone in OKLCH (the owner's
 * pick 5A, 2026-12-13, "with the ability to be changeable").
 *
 * Pure node, no browser. Holds, with its own colour maths (not the
 * generator's), that:
 *   - every chromatic family's step k sits at the same OKLCH lightness, the
 *     ladder tools/gen_oklch_palette.py names - which is the whole point;
 *   - each family keeps its classic core's hue, and no colour got MORE
 *     colourful than its classic self (chroma is only ever cut to fit);
 *   - neutral is exactly the classic neutral;
 *   - the desktop's PALETTE_EVEN (in all three identical faces.html copies)
 *     and the phone's PaletteEven.kt are the same 50 values;
 *   - both apps offer the same two palettes, with Even as the default;
 *   - the spec itself still carries the classic colours, so nothing that
 *     reads it (the tray, the goldens, the PC's server) changed.
 *
 *     node tests/oklch-palette.mjs
 */
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.join(HERE, "..", "..");
const read = rel => fs.readFileSync(path.join(ROOT, rel), "utf8");

const spec = JSON.parse(read("jarvis-desktop/src/jarvis-visual-spec.json"));
const classic = Object.fromEntries(spec.palette.colors.map(c => [c.id, c.hex.toLowerCase()]));
const page = read("jarvis-desktop/src/faces.html");

// One file, three places.
for (const twin of ["backend/static/faces.html", "jarvis-backend/faces.html"]) {
  assert.equal(read(twin), page, `${twin} matches jarvis-desktop/src/faces.html`);
}

// The two copies of the palette.
const block = page.match(/const PALETTE_EVEN = Object\.freeze\((\{[\s\S]*?\})\);/);
assert.ok(block, "faces.html carries PALETTE_EVEN");
const even = JSON.parse(block[1]);
const kt = read("jarvis-client/app/src/main/java/com/jarvis/client/face/PaletteEven.kt");
const ktEven = Object.fromEntries([...kt.matchAll(/"([a-z]+-\d)" to Color\(0xFF([0-9A-F]{6})\)/g)]
  .map(m => [m[1], "#" + m[2].toLowerCase()]));
assert.deepEqual(Object.keys(even), Object.keys(classic), "the same 50 ids, in the spec's order");
assert.deepEqual(ktEven, even, "PaletteEven.kt and faces.html's PALETTE_EVEN agree");

// Independent OKLab.
const lin = v => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
function oklch(hex) {
  const [r, g, b] = [1, 3, 5].map(i => lin(parseInt(hex.slice(i, i + 2), 16)));
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  const L = 0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s;
  const A = 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s;
  const B = 0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s;
  return { L, C: Math.hypot(A, B), H: ((Math.atan2(B, A) * 180 / Math.PI) + 360) % 360 };
}
const hueGap = (a, b) => { const d = Math.abs(a - b) % 360; return Math.min(d, 360 - d); };

const tool = read("tools/gen_oklch_palette.py");
const ladder = JSON.parse(tool.match(/^LADDER = (\[[^\]]+\])/m)[1]);
assert.equal(ladder.length, 5);
for (let i = 1; i < 5; i++) assert.ok(ladder[i] > ladder[i - 1], "the ladder climbs");

const coreHue = {};
for (const c of spec.palette.colors) if (c.step === 3) coreHue[c.family] = oklch(c.hex).H;

for (const c of spec.palette.colors) {
  if (c.family === "neutral") {
    assert.equal(even[c.id], classic[c.id], `${c.id}: neutral is unchanged`);
    continue;
  }
  const e = oklch(even[c.id]);
  const was = oklch(classic[c.id]);
  // 8-bit rounding moves lightness by well under 0.005.
  assert.ok(Math.abs(e.L - ladder[c.step - 1]) < 0.006,
    `${c.id}: lightness ${e.L.toFixed(3)} is the ladder's ${ladder[c.step - 1]}`);
  assert.ok(e.C <= was.C + 0.006, `${c.id}: no more colourful than before (${e.C.toFixed(3)} vs ${was.C.toFixed(3)})`);
  if (e.C > 0.03) {
    assert.ok(hueGap(e.H, coreHue[c.family]) < 3,
      `${c.id}: keeps its family's hue (${e.H.toFixed(1)} vs ${coreHue[c.family].toFixed(1)})`);
  }
}

// Within a family the shades still read as a ramp, deep to mist.
for (const fam of spec.palette.families.map(f => f.id)) {
  const Ls = [1, 2, 3, 4, 5].map(k => oklch(even[`${fam}-${k}`]).L);
  for (let i = 1; i < 5; i++) assert.ok(Ls[i] > Ls[i - 1], `${fam}: step ${i + 1} is lighter than step ${i}`);
}

// The setting, on both apps: the same two ids, Even first and the default.
const schemes = page.match(/const PALETTE_SCHEMES = \[([\s\S]*?)\];/)[1];
assert.deepEqual([...schemes.matchAll(/id: "([a-z]+)"/g)].map(m => m[1]), ["even", "classic"]);
assert.match(page, /return PALETTE_SCHEMES\.some\(x => x\.id === v\) \? v : "even";/, "the desktop defaults to Even");
const ks = read("jarvis-client/app/src/main/java/com/jarvis/client/face/PaletteScheme.kt");
assert.match(ks, /EVEN\(\s*"even",/);
assert.match(ks, /CLASSIC\("classic",/);
assert.match(ks, /val DEFAULT = EVEN\b/, "the phone defaults to Even");

// The spec is untouched: these are still the classic colours everything else reads.
assert.equal(classic["ice-4"], "#6fe3ff");
assert.equal(classic["ember-4"], "#ff9b52");

console.log("oklch-palette: ok");
