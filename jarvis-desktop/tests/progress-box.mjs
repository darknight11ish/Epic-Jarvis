// The floating progress box's words (2026-12-13: the owner's box said only
// "A background job" with nothing under it, for a long time). The line under a
// title is never blank, a long run reads in hours, and a job that has gone
// quiet shows the PC's "may be stuck" note. Run: node tests/progress-box.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { line, span } from "../src/progress-box.js";

const read = (p) => readFileSync(new URL(p, import.meta.url), "utf8");

assert.equal(line({ kind: "job", title: "Checking GitHub for news", seconds: 75 }), "1 min 15 s so far");
assert.equal(line({ kind: "job", title: "A background job", seconds: null }), "Running now");
assert.equal(line({}), "Running now");
assert.equal(line({ step: 3, of: 12, seconds: 9 }), "3 of 12 · 9 s so far");
assert.equal(span(59), "59 s");
assert.equal(span(3725), "1 h 2 min");
assert.equal(span(27 * 86400 + 3 * 3600), "27 days 3 h");
assert.equal(span(86400), "1 day 0 h");

// The note is drawn, and only a stuck one in the warning colour.
const js = read("../src/progress-box.js");
assert.match(js, /item\.note/);
assert.match(js, /item\.stuck \? "line stuck" : "line"/);
assert.match(read("../src/progress-box.css"), /\.stuck \{ color: var\(--warn\); \}/);
// The box still only reads: no command but the theme.
assert.doesNotMatch(js.replace(/invoke\("get_theme"\)/g, ""), /invoke\(|fetch\(/);

console.log("progress-box: ok");
