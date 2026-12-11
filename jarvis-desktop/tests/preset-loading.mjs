// "Loading the ... preset" in the command bar: the words, and that the bar is
// wired to the PC's own event. Run: node tests/preset-loading.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { loadingLine, span } from "../src/preset-loading.js";

const read = (p) => readFileSync(new URL(p, import.meta.url), "utf8");

// The words: the PC's title, then seconds so far, then an estimate only if it has one.
assert.equal(loadingLine(null), "");
assert.equal(loadingLine({ kind: "answer", title: "Thinking about your message" }), "");
assert.equal(
  loadingLine({ kind: "preset", title: 'Loading the "General" preset', seconds: 23, seconds_left: null }),
  'Loading the "General" preset · 23 s so far',
);
assert.equal(
  loadingLine({ kind: "preset", title: 'Loading the "General" preset', seconds: 23, seconds_left: 17, estimated: true }),
  'Loading the "General" preset · 23 s so far · about 17 s left (estimate)',
);
assert.equal(span(65), "1 min 5 s");
assert.equal(
  loadingLine({ kind: "preset", title: 'Waiting for your approval card ("General" preset)', seconds: 4 }),
  'Waiting for your approval card ("General" preset) · 4 s so far',
);
assert.match(loadingLine({ kind: "preset", title: "" }), /^Loading a preset$/);

assert.doesNotMatch(loadingLine({ kind: "preset", title: "T", seconds: 97, seconds_left: 0, estimated: true }), /left/);

// The wiring: the page node, its script, the event name on both sides.
assert.match(read("../src/index.html"), /id="preset-loading"[^>]*aria-live="polite"/);
assert.match(read("../src/index.html"), /preset-loading-bar\.js/);
assert.match(read("../src/preset-loading-bar.js"), /listen\("preset-loading"/);
assert.match(read("../src-tauri/src/lib.rs"), /PRESET_LOADING: &str = "preset-loading"/);
assert.match(read("../src-tauri/src/progress_box.rs"), /events::PRESET_LOADING/);
// The bar never asks the PC itself, and never writes anything.
assert.doesNotMatch(read("../src/preset-loading-bar.js"), /invoke\(|fetch\(/);

console.log("preset-loading: ok");
