// node tests/chat-fullness.mjs - the "how full is this chat" line (2026-12-13).
import assert from "node:assert/strict";
import {
  BUTTON, LINE_NEAR, NEAR_AT, SEED_QUESTION, SHOW_AT, fullnessView, percent,
  seededWindow, switchOn, windowPercent,
} from "../src/chat-fullness.js";
import { MAX_CHARS, MAX_EXCHANGES, commitExchange } from "../src/chat-history.js";

assert.equal(MAX_EXCHANGES, 10);
assert.equal(MAX_CHARS, 18000);
assert.equal(percent(0, 0), 0);
assert.equal(percent(5, 10), 50);
assert.equal(percent(1, 9000), 50);
assert.equal(percent(99, 999999), 100);

const pair = (q, a) => ({ question: q, answer: a });
assert.deepEqual(fullnessView([pair("a", "b")]), { line: null, button: false, pct: 10 });
const five = Array.from({ length: 5 }, () => pair("q", "a"));
assert.equal(fullnessView(five).line, "This chat is about 50% full.");
assert.equal(fullnessView(five).button, false);
const eight = Array.from({ length: 8 }, () => pair("q", "a"));
assert.equal(fullnessView(eight).line, LINE_NEAR.replace("{pct}", "80"));
assert.equal(fullnessView(eight).button, true);
assert.equal(fullnessView(eight, false).line, null);
assert.ok(SHOW_AT < NEAR_AT);

// After the window outgrows its limit it is trimmed, and the line falls back.
let w = [];
for (let i = 0; i < 11; i++) w = commitExchange(w, "q" + i, "a" + i, "typed");
assert.ok(windowPercent(w) <= 60, String(windowPercent(w)));

assert.deepEqual(seededWindow("  We planned the trip.  "), [
  { question: SEED_QUESTION, answer: "We planned the trip." },
]);
assert.deepEqual(seededWindow(""), []);
assert.equal("provenance" in seededWindow("x")[0], false);

assert.equal(switchOn({ enabled: false }), false);
assert.equal(switchOn({ enabled: true }), true);
assert.equal(switchOn({ available: false }), true);
assert.equal(switchOn(null), true);
assert.equal(BUTTON, "Start fresh with a summary");
console.log("chat-fullness: ok");
