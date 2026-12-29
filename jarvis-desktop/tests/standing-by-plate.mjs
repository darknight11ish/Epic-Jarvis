/**
 * "Standing by" on Daylight (2026-12-29): the word under the face straddled the
 * face's near-black circle, so the light theme's dark accent was faint. It has
 * a solid plate there; this checks the rule and does the contrast sum for it.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const hud = read("src/jarvis_hud.html");
const theme = read("src/theme.css");

const rule = hud.match(/\[data-theme="paper"\] \.reactor-state\{([^}]*)\}/);
assert.ok(rule, "Daylight gives the state word a plate of its own");
assert.match(rule[1], /background:var\(--surface-1\)/);

const paper = theme.slice(theme.indexOf('[data-theme="paper"] {'));
const rgb = (name) => {
  const m = paper.match(new RegExp(`--${name}:\\s*(#[0-9a-f]{6}|rgb\\(([^)]*)\\))`, "i"));
  return m[2] ? m[2].split(",").map(Number) : [1, 3, 5].map((i) => parseInt(m[1].slice(i, i + 2), 16));
};
const lum = (c) => c.map((v) => v / 255).map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
  .reduce((s, v, i) => s + v * [0.2126, 0.7152, 0.0722][i], 0);
const [a, b] = [lum(rgb("accent")), lum(rgb("surface-1"))].sort((x, y) => y - x);
const ratio = (a + 0.05) / (b + 0.05);
assert.ok(ratio >= 4.5, `the word on its plate is ${ratio.toFixed(2)}:1`);

console.log(`ok    Standing by on Daylight: a solid plate, ${ratio.toFixed(2)}:1`);
