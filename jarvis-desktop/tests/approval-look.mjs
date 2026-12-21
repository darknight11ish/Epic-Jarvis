/**
 * The approval look (the owner, 2026-12-14: "Can you build all 3 options and
 * I can choose which one I want"): how the face shows "waiting for your
 * yes", so it stops looking like listening.
 *
 * Pure node, no browser: the look table and its functions are cut out of the
 * real faces.html and run on their own, as the page runs them. Holds:
 *   - the three looks, their colours and clocks, and that "tick" is the
 *     default and is what the spec's own colours already show;
 *   - picking a look and reading it back give the same look, keep patterns
 *     and params, and swap a colour-ignoring pattern for the default;
 *   - the ticking clock steps one twelfth a second, snaps, and goes round;
 *   - the three copies of faces.html are still one file;
 *   - the phone's ApprovalLook.kt names the same ids, colours and clocks.
 *
 *     node tests/approval-look.mjs
 */
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.join(HERE, "..", "..");
const PAGE = path.join(HERE, "..", "src", "faces.html");
const html = fs.readFileSync(PAGE, "utf8");

const start = html.indexOf("const APPROVAL_TICK_S");
const end = html.indexOf("// Error's entry envelope");
assert.ok(start > 0 && end > start, "the approval-look block is in faces.html");
const ctx = {};
vm.createContext(ctx);
vm.runInContext(html.slice(start, end) + `
  globalThis.T = { APPROVAL_LOOKS, APPROVAL_LOOK_DEFAULT, APPROVAL_TICK_STEPS,
    colourFamily, approvalTicks, tickClockFrac, approvalLookOf, withApprovalLook };`, ctx);
// Out of the vm's realm, so deepEqual compares values, not prototypes.
const j = x => (x === undefined ? x : JSON.parse(JSON.stringify(x)));
const T = ctx.T;

const spec = JSON.parse(fs.readFileSync(path.join(HERE, "..", "src", "jarvis-visual-spec.json"), "utf8"));
const defaults = {};
spec.states.forEach(st => { defaults[st.id] = st.default; });
const kindOf = pid => (spec.patterns.find(p => p.id === pid) || {}).kind;
const colours = new Set(spec.palette.colors.map(c => c.id));

// The table.
assert.deepEqual(j(T.APPROVAL_LOOKS.map(l => l.id)), ["tick", "green-approval", "green-listening"]);
assert.equal(T.APPROVAL_LOOK_DEFAULT, "tick");
for (const l of T.APPROVAL_LOOKS) {
  assert.ok(colours.has(l.approval) && colours.has(l.listening), `${l.id}: real palette colours`);
  assert.ok(["tick", "sweep"].includes(l.clock), `${l.id}: a known clock`);
  assert.ok(l.label && l.detail, `${l.id}: plain words to show`);
}

// The spec's own colours ARE the default look, so nothing changes colour for
// anyone who has not picked: they just get the ticking clock.
assert.equal(T.approvalLookOf(defaults), "tick");
assert.equal(T.approvalTicks(defaults.approval), true);
assert.equal(T.approvalTicks({ pattern: "pulse", params: { clock: "sweep" } }), false);
assert.equal(T.approvalTicks({ pattern: "pulse", params: { clock: "something new" } }), true);

// Pick, then read back: the same look, every time.
for (const l of T.APPROVAL_LOOKS) {
  const next = T.withApprovalLook(defaults, l.id, kindOf, defaults);
  const bind = { ...defaults, ...next };
  assert.equal(T.approvalLookOf(bind), l.id, `${l.id} reads back as itself`);
  assert.equal(next.approval.color, l.approval);
  assert.equal(next.listening.color, l.listening);
  assert.equal(next.approval.params.clock, l.clock);
  assert.equal(next.approval.pattern, "pulse", "approval keeps its pattern");
  assert.equal(next.listening.pattern, "solid", "listening keeps its pattern");
  assert.equal(next.listening.params, undefined, "listening gets no clock");
}

// Patterns and params the owner set are kept; a pattern that ignores colour
// goes back to the default so the pick is visible.
const mine = {
  ...defaults,
  approval: { pattern: "breathe", color: "amber-3", params: { period_s: 3 } },
  listening: { pattern: "rainbow", params: { span_deg: 120 } },
};
assert.equal(T.approvalLookOf(mine), null, "hand-picked colours mark no look");
const g = T.withApprovalLook(mine, "green-approval", kindOf, defaults);
assert.deepEqual(j(g.approval), { pattern: "breathe", color: "verdant-5", params: { period_s: 3, clock: "sweep" } });
assert.equal(g.listening.pattern, "solid", "a rainbow listening goes back to solid");
assert.equal(g.listening.color, "ember-4");
assert.equal(T.withApprovalLook(mine, "nope", kindOf, defaults), null);

// A face whose approval and listening are both green is no look at all.
assert.equal(T.approvalLookOf({ approval: { color: "verdant-5" }, listening: { color: "verdant-4" } }), null);

// The ticking clock.
const near = (a, b) => Math.abs(a - b) < 1e-9;
assert.equal(T.tickClockFrac(0), 0);
assert.equal(T.tickClockFrac(-1), 0);
assert.equal(T.tickClockFrac(NaN), 0);
assert.equal(T.tickClockFrac(Infinity), 0);
assert.ok(near(T.tickClockFrac(0.15), 1 / 12), "the first step has snapped in by 0.15 s");
assert.ok(near(T.tickClockFrac(0.9), 1 / 12), "and holds until the next second");
assert.ok(near(T.tickClockFrac(1.5), 2 / 12));
assert.ok(T.tickClockFrac(1.05) > 1 / 12 && T.tickClockFrac(1.05) < 2 / 12, "a snap, not a jump");
assert.ok(near(T.tickClockFrac(11.5), 1), "a full ring after twelve seconds");
assert.ok(near(T.tickClockFrac(12), 0), "then round again");
assert.ok(near(T.tickClockFrac(13.5), 2 / 12));
let prev = 0;
for (let t = 0; t < 12; t += 1 / 240) {
  const f = T.tickClockFrac(t);
  assert.ok(f >= prev - 1e-12 && f <= 1, `never runs backwards inside one turn (t=${t})`);
  prev = f;
}

// The three copies stay one file.
for (const twin of ["backend/static/faces.html", "jarvis-backend/faces.html"]) {
  assert.equal(fs.readFileSync(path.join(ROOT, twin), "utf8"), html, `${twin} matches jarvis-desktop/src/faces.html`);
}

// The phone's table says the same.
const kt = fs.readFileSync(path.join(ROOT, "jarvis-client/app/src/main/java/com/jarvis/client/face/ApprovalLook.kt"), "utf8");
for (const l of T.APPROVAL_LOOKS) {
  const clockConst = l.clock === "tick" ? "CLOCK_TICK" : "CLOCK_SWEEP";
  const row = new RegExp(`"${l.id}", "${l.label}",[\\s\\S]*?"${l.approval}", "${l.listening}", ${clockConst},`);
  assert.match(kt, row, `ApprovalLook.kt has ${l.id} with the same label, colours and clock`);
}
assert.match(kt, /const val TICK_STEPS = 12\b/);
assert.match(kt, /const val TICK_S = 1f\b/);
assert.match(kt, /const val TICK_SNAP_S = 0\.15f\b/);
assert.match(kt, /val DEFAULT = TICK\b/);

console.log("approval-look: ok");
