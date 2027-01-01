// The start-up animation (startup-anim.js, splash.js): the owner's choices are
// kept and read back, the timing comes from the clock, and nothing else in
// Atlas waits for it.
//
// Run: node tests/startup-anim.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as S from "../src/startup-anim.js";

const read = (p) => readFileSync(new URL(p, import.meta.url), "utf8");
const store = () => {
  const kept = new Map();
  return {
    getItem: (k) => kept.get(k) ?? null,
    setItem: (k, v) => kept.set(k, String(v)),
    removeItem: (k) => kept.delete(k),
  };
};

// The Atlas icon unless another is picked, 0.3x for it and 0.5x for the others.
let s = store();
assert.equal(S.readStartup(s), "ribbon");
assert.equal(S.readSpeed(s), 0.3);
assert.equal(S.durationMs(S.readSpeed(s)), 3000);
assert.ok(S.saveStartup("sky", s));
assert.equal(S.readSpeed(s), 0.5);
assert.equal(S.saveStartup("spin", s), false);

// Speed: a slider number, a chat id, faster, slower, and back to usual.
assert.ok(S.saveSpeed(1.35, s));
assert.equal(S.readSpeed(s), 1.35);
assert.ok(S.saveSpeed("faster", s));
assert.equal(S.readSpeed(s), 1.5);
assert.ok(S.saveSpeed("x025", s));
assert.ok(S.saveSpeed("slower", s));
assert.equal(S.readSpeed(s), 0.25);
assert.equal(S.saveSpeed(3, s), false);
assert.ok(S.saveSpeed("default", s));
assert.equal(S.readSpeed(s), 0.5);

// "New colour each time" never repeats the last start's colour.
s = store();
assert.equal(S.readColour(s), "theme");
assert.ok(S.saveColour("change", s));
let last = null;
for (let i = 0; i < 12; i += 1) {
  const c = S.nextColour(s);
  assert.notEqual(c, last);
  last = c;
}

// The ribbon is worked out from the share of the time passed, so a 60, 90 or
// 144 Hz screen takes equally long: it ends whole and see-through.
assert.deepEqual(S.ribbonAt(0).wipes, [0, 0, 0]);
assert.ok(S.ribbonAt(0.84).wipes.every((w) => Math.abs(w - 1.12) < 1e-9));
assert.equal(S.ribbonAt(1).alpha, 0);

// Ready early: it plays straight through. Not ready: it holds on the finished
// picture, then carries on the moment Atlas is ready.
const play = (readyAt, ms = 3000) => {
  let share = 0;
  let t = 0;
  while (share < 1) {
    share = S.advance(share, 10, ms, t >= readyAt);
    t += 10;
    if (t === 5000 && readyAt > 5000) assert.equal(share, S.HOLD_AT);
    assert.ok(t <= 10000);
  }
  return t;
};
assert.ok(Math.abs(play(0) - 3000) <= 20);
assert.ok(Math.abs(play(1000) - 3000) <= 20);
assert.ok(Math.abs(play(5500) - (5500 + 360)) <= 20);
assert.equal(S.ribbonAt(S.HOLD_AT).alpha, 1);
assert.ok(S.ribbonAt(S.HOLD_AT).wipes.every((w) => Math.abs(w - 1.12) < 1e-9));
assert.equal(S.GIVE_UP_MS, 6000);
assert.match(read("../src/splash.js"), /__atlasReady\) \|\| performance\.now\(\) >= GIVE_UP_MS/);

// Loading does not wait for it: Rust only opens the window (nothing awaits
// it, its failure is only logged), and the page asks Atlas for nothing.
const lib = read("../src-tauri/src/lib.rs");
assert.match(lib, /if let Err\(err\) = windows::show_splash\(&handle, ready\) \{\s*logfile::log/);
// Only when the owner opens Atlas, never when Windows starts it by itself.
assert.match(lib, /if !autostart::launched_at_login\(\) \{[\s\S]{0,600}if let Err\(err\) = windows::show_splash\(/);
assert.equal(lib.split("show_splash").length, 2);
for (const page of ["../src/splash.js", "../src/startup-anim.js"]) {
  assert.doesNotMatch(read(page), /\binvoke\(|\blisten\(|\bemit\(|fetch\(/, page);
}
const cap = JSON.parse(read("../src-tauri/capabilities/splash.json"));
assert.deepEqual(cap.permissions, ["core:window:allow-show", "core:window:allow-close"]);

console.log("startup-anim: choices kept, clock-based timing, and nothing waits for it");
