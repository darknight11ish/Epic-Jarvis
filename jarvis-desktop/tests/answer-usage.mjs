/** Tokens and speed under answers: the words, and nothing when unknown. */
import assert from "node:assert/strict";
import * as U from "../src/answer-usage.js";

const usage = U.usageFromLine(': jarvis-usage {"in":812,"out":143,"per_second":42.0}');
assert.equal(U.usageText(usage), "812 tokens in · 143 out · 42 tokens per second");
assert.equal(U.usageText(U.usageFromLine(': jarvis-usage {"out":7,"per_second":0}')), "7 tokens out");
assert.equal(U.usageFromLine(": jarvis-usage {}"), null);
assert.equal(U.usageFromLine(": keepalive"), null);

const store = new Map();
const storage = { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, v) };
assert.equal(U.usageOn(storage), false, "off by default");
assert.equal(U.saveUsage("on", storage), true);
assert.equal(U.usageOn(storage), true);
console.log("ok    answer usage");
