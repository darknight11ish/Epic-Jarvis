/**
 * The benchmark choices box (src/bench-choices.js): the sentence it puts in
 * the chat box is exactly the one contract/bench-choices.json pins, which the
 * PC's own test reads back as the same choices (backend/test_bench_chat.py).
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as C from "../src/bench-choices.js";

const doc = JSON.parse(readFileSync(new URL("../../contract/bench-choices.json", import.meta.url), "utf8"));
const fails = [];
const check = (name, fn) => {
  try { fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

check("the box offers the contract's suites, sizes and repeats", () => {
  assert.deepEqual(C.SUITES.map((s) => ({ ...s })), doc.suites);
  assert.deepEqual([...C.NUM_CTX], doc.num_ctx);
  assert.deepEqual([...C.PREFILL_TOKENS], doc.prefill_tokens);
  assert.deepEqual([...C.NUM_PREDICT], doc.num_predict);
  assert.deepEqual([...C.REPEATS], doc.repeats);
  assert.deepEqual({ ...C.DEFAULTS, suites: [...C.DEFAULTS.suites] }, doc.defaults);
});

for (const c of doc.cases) {
  check(`builds ${JSON.stringify(c.sentence)}`, () => {
    assert.equal(C.benchSentence({ ...doc.defaults, ...c.choices }), c.sentence);
  });
}

check("no suite picked means no sentence", () => {
  assert.equal(C.benchSentence({ suites: [] }), "");
});
check("a size that is not on the list is not passed on", () => {
  assert.equal(C.benchSentence({ suites: ["speed"], num_ctx: 500000, repeats: 40 }),
    "run the speed suite");
});
check("prompt, answer and repeats are only said with the Speed suite", () => {
  assert.equal(C.benchSentence({ suites: ["coding"], prefill_tokens: 8192, repeats: 7 }),
    "run the coding suite");
});

console.log(`\n${fails.length ? "FAILED" : "all passed"}`);
process.exit(fails.length ? 1 : 0);
