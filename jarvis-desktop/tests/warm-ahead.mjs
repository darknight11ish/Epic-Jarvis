// "Warm up while I type": one warm-up per pause, never for an empty box, and
// the words being typed are never part of what is sent.
import assert from "node:assert/strict";
import { createWarmAhead, WARM_PAUSE_MS } from "../src/warm-ahead.js";

let clock = 1_000_000;
const sent = [];
const warm = createWarmAhead({ send: (r) => sent.push(r), now: () => clock });
const context = () => ({ messages: [{ role: "user", content: "earlier" }] });

assert.equal(warm.typed("   ", context), false);
assert.equal(warm.typed("h", context), true);
assert.equal(warm.typed("he", context), false, "one per pause");
clock += WARM_PAUSE_MS - 1;
assert.equal(warm.typed("hel", context), false, "a short gap is not a pause");
clock += WARM_PAUSE_MS + 1;
assert.equal(warm.typed("hell", context), true, "after a pause it warms again");
warm.sent();
clock += 10;
assert.equal(warm.typed("n", context), true, "after a send the next typing warms");
warm.sent();
assert.equal(warm.typed("n", () => null), false, "no context, no warm-up");
assert.ok(sent.every((r) => !JSON.stringify(r).includes("hell")), "typed words never go");

const broken = createWarmAhead({ send: () => { throw new Error("x"); }, now: () => clock });
assert.equal(broken.typed("a", context), true, "a failed warm-up is not shown");
console.log("warm-ahead: ok");
