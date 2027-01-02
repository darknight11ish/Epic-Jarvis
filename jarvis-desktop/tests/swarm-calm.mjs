/**
 * Swarm moves by the clock, not by the drawn frame, and its error and thinking
 * looks stay calm (looks audit of 2027-01-01: Swarm ran twice as fast on a
 * 120 Hz screen, and 40-51% of small squares flashed more than three times a
 * second). No browser: Swarm's own draw() is run with a canvas that only
 * records its dots. The flash count is rough (a 256 px picture, 16 px squares,
 * dots as even patches) - it compares, it is not a medical flash test.
 */
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const HTML = fs.readFileSync(process.env.FACES_HTML || path.join(HERE, "..", "src", "faces.html"), "utf8")
  .replace(/\r\n/g, "\n");

/** A top-level `function name(...){...}` from the page, or "". */
function fn(name) {
  const at = HTML.indexOf(`\nfunction ${name}(`);
  if (at < 0) return "";
  return HTML.slice(at, HTML.indexOf("\n}\n", at) + 3);
}
const from = HTML.indexOf('  id:"swarm"');
const swarmSrc = "({" + HTML.slice(from, HTML.indexOf('  id:"coreplate"', from)).replace(/\},\s*\{\s*$/, "}") + ")";

function makeWorld() {
  let seed = 7;
  const math = Object.create(Math);
  math.random = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  const world = vm.createContext({ Math: math, TAU: Math.PI * 2, VIEW: { yaw: 0, pitch: 0, zoom: 1 },
    SPEED: 1, DEPTH_GAIN: 1, _COL_MEMO: new Map(), PC: ["#9aa4b8", "#ff5c7a", "#cc808f"] });
  vm.runInContext(["lerp", "parseCol", "mix", "proj", "stepSpeed"].map(fn).join("\n"), world);
  if (!world.lerp) world.lerp = (a, b, t) => a + (b - a) * t;
  return world;
}
function lum(c) {
  const m = /^#(..)(..)(..)$/.exec(c);
  const rgb = m ? m.slice(1).map((h) => parseInt(h, 16)) : c.match(/\d+/g).slice(0, 3).map(Number);
  const lin = rgb.map((v) => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
  return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2];
}

/** Share of 16 px squares that flash more than 3 times a second, and how far
 *  the dots travel a second, for `state` drawn at `hz`. */
function run(state, hz, { errorRate = 1 } = {}) {
  const world = makeWorld();
  const face = vm.runInContext(swarmSrc, world);
  const CELL = 16, N = 256 / CELL, SECONDS = 4;
  let dots = [];
  const g = { set globalAlpha(v) { this.a = v; }, get globalAlpha() { return this.a; }, fillStyle: "", strokeStyle: "", lineWidth: 1,
    beginPath() {}, moveTo() {}, lineTo() {}, stroke() {}, fill() {},
    arc(x, y, r) { dots.push({ x, y, r, a: this.a, l: lum(this.fillStyle) }); } };
  const series = Array.from({ length: N * N }, () => []);
  const speedOf = world.stepSpeed || ((sub) => sub);          // the old page: one step a frame
  let travelled = 0;
  for (let f = 0; f < hz * SECONDS; f++) {
    world.SPEED = speedOf(1, 1 / hz, errorRate);
    dots = [];
    const before = face.ag && face.ag.map((a) => a.p.slice());
    face.draw(g, 256, 256, f / hz, state, 0.3);
    if (before) face.ag.forEach((a, i) => { travelled += Math.hypot(...a.p.map((v, k) => v - before[i][k])); });
    if (f < hz) continue;                                     // let the flock settle
    const cell = new Array(N * N).fill(0);
    for (const d of dots) {
      const cx = Math.floor(d.x / CELL), cy = Math.floor(d.y / CELL);
      if (cx >= 0 && cy >= 0 && cx < N && cy < N) cell[cy * N + cx] += d.a * d.l * Math.PI * d.r * d.r / (CELL * CELL);
    }
    cell.forEach((v, i) => series[i].push(Math.min(1, v)));
  }
  let flashing = 0;
  for (const s of series) {
    let dir = 0, mark = s[0], swings = 0;
    for (const v of s) {
      if (dir >= 0 && v > mark && dir === 1) mark = v;
      else if (dir <= 0 && v < mark && dir === -1) mark = v;
      else if (Math.abs(v - mark) >= 0.1) { dir = v > mark ? 1 : -1; mark = v; swings++; }
    }
    if (swings / 2 / (SECONDS - 1) > 3) flashing++;
  }
  return { flashing: flashing / series.length, travel: travelled / SECONDS };
}

const fails = [];
const check = (name, ok, got) => {
  console.log(`${ok ? "ok   " : "FAIL "} ${name}   ${got}`);
  if (!ok) fails.push(name);
};
const pct = (v) => `${(v * 100).toFixed(1)}%`;

const error60 = run("thinking", 60, { errorRate: 0.3 }), error120 = run("thinking", 120, { errorRate: 0.3 });
const think60 = run("thinking", 60), think120 = run("thinking", 120);
check("120 Hz moves no faster than 60 Hz", think120.travel < think60.travel * 1.25,
  `60: ${think60.travel.toFixed(0)}  120: ${think120.travel.toFixed(0)}`);
check("the error look hardly flashes", Math.max(error60.flashing, error120.flashing) <= 0.08,
  `60: ${pct(error60.flashing)}  120: ${pct(error120.flashing)}`);
check("the thinking look flashes no more than the other faces' worst", Math.max(think60.flashing, think120.flashing) <= 0.08,
  `60: ${pct(think60.flashing)}  120: ${pct(think120.flashing)}`);

assert.equal(fails.length, 0, `failed: ${fails.join(", ")}`);
