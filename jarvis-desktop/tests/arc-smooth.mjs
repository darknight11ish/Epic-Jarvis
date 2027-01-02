/**
 * Arc, the face every new user gets, changes shape over 0.3 seconds instead of
 * in one frame, and its bars follow Atlas's voice while it talks (looks audit
 * of 2027-01-01). Arc's own draw() with a canvas that only records the bars.
 */
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const HTML = fs.readFileSync(path.join(HERE, "..", "src", "faces.html"), "utf8").replace(/\r\n/g, "\n");
const from = HTML.indexOf('  id:"arc"');
const src = "({" + HTML.slice(from, HTML.indexOf('  id:"orbit"', from)).replace(/\},\s*\{\s*$/, "}") + ")";
const world = vm.createContext({ TAU: Math.PI * 2, VIEW: { yaw: 0 }, PHASE: 0, TOUCH: { x: 0, y: 0, f: 0 },
  HUD: { beat: 0 }, rgba: (c) => c });
const face = vm.runInContext(src, world);

let alpha = 0;
const g = { set globalAlpha(v) { this.a = v; }, get globalAlpha() { return this.a; }, lineWidth: 0,
  save() {}, restore() {}, translate() {}, rotate() {}, beginPath() {}, moveTo() {}, lineTo() {}, arc() {}, closePath() {}, fill() {},
  stroke() { if (Math.abs(this.lineWidth - 256 * 0.007) < 1e-9) alpha = this.a; },
  createRadialGradient: () => ({ addColorStop() {} }) };
/** How far the bars are driven (0 to 1), read back from their opacity. */
const drive = (state, t, amp) => { face.draw(g, 256, 256, t, state, amp); return (alpha - 0.12) / 0.5; };

const fails = [];
const check = (name, ok, got) => {
  console.log(`${ok ? "ok   " : "FAIL "} ${name}   ${got}`);
  if (!ok) fails.push(name);
};
const idle = drive("idle", 10, 0);
const first = drive("listening", 10 + 1 / 60, 0.9);
check("the first frame of a new state has barely moved", Math.abs(first - idle) < 0.2, `${idle.toFixed(2)} -> ${first.toFixed(2)}`);
const later = drive("listening", 10.4, 0.9);
check("and 0.4 seconds later it has arrived", Math.abs(later - 0.9) < 0.02, later.toFixed(2));
check("then the bars follow the level at once", Math.abs(drive("listening", 10.42, 0.2) - 0.2) < 0.02, "");
drive("speaking", 11, 0.1);
const quiet = drive("speaking", 12, 0.1), loud = drive("speaking", 12 + 1 / 60, 0.9);
check("while talking the bars follow the voice", loud - quiet > 0.35, `quiet ${quiet.toFixed(2)}, loud ${loud.toFixed(2)}`);

assert.equal(fails.length, 0, `failed: ${fails.join(", ")}`);
