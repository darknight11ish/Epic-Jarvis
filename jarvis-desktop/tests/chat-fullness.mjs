// node tests/chat-fullness.mjs - the "how full is this chat" line (2026-12-13).
import assert from "node:assert/strict";
import {
  BUTTON, DEFAULT_EXCHANGES, LINE_NEAR, NEAR_AT, SEED_QUESTION, SHOW_AT, exchangesLimit,
  fullnessView, percent, seededWindow, switchOn, windowPercent,
} from "../src/chat-fullness.js";
import { MAX_CHARS, MAX_EXCHANGES, commitExchange } from "../src/chat-history.js";

// "Full" is the owner's own number of earlier questions (2026-12-20), read
// from the PC's answer; 30 until the PC has said it, never past the app's ceiling.
assert.equal(DEFAULT_EXCHANGES, 30);
assert.equal(exchangesLimit({ max_exchanges: 10 }), 10);
assert.equal(exchangesLimit({ max_exchanges: 999 }), MAX_EXCHANGES);
assert.equal(exchangesLimit({ max_exchanges: 0 }), DEFAULT_EXCHANGES);
assert.equal(exchangesLimit({ max_exchanges: "10" }), DEFAULT_EXCHANGES);
assert.equal(exchangesLimit(null), DEFAULT_EXCHANGES);

assert.equal(percent(0, 0), 0);
assert.equal(percent(5, 10, 10), 50);
assert.equal(percent(15, 10), 50);
assert.equal(percent(1, MAX_CHARS / 2), 50);
assert.equal(percent(99, 999999), 100);

const pair = (q, a) => ({ question: q, answer: a });
assert.deepEqual(fullnessView([pair("a", "b")], true, 10), { line: null, button: false, pct: 10 });
const five = Array.from({ length: 5 }, () => pair("q", "a"));
assert.equal(fullnessView(five, true, 10).line, "This chat is about 50% full.");
assert.equal(fullnessView(five, true, 10).button, false);
assert.equal(fullnessView(five).line, null, "five of the default thirty is not half full");
const eight = Array.from({ length: 8 }, () => pair("q", "a"));
assert.equal(fullnessView(eight, true, 10).line, LINE_NEAR.replace("{pct}", "80"));
assert.equal(fullnessView(eight, true, 10).button, true);
assert.equal(fullnessView(eight, false, 10).line, null);
assert.ok(SHOW_AT < NEAR_AT);

// After the window outgrows the app's ceiling it is trimmed, and the line falls back.
let w = [];
for (let i = 0; i < MAX_EXCHANGES + 1; i++) w = commitExchange(w, "q" + i, "a" + i, "typed");
assert.ok(windowPercent(w, MAX_EXCHANGES) <= 70, String(windowPercent(w, MAX_EXCHANGES)));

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
