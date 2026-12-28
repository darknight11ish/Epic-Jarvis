/**
 * Card details in words, not code (src/card-body-words.js). Run with Node
 * alone: node tests/card-body-words.mjs
 */
import assert from "node:assert/strict";
import { detailWords } from "../src/card-body-words.js";

// The phone's sentence for a model switch.
assert.equal(detailWords('{"from":"qwen3.5:9b","to":"gemma4","why":"preset"}'),
  "From qwen3.5:9b to gemma4 (preset)");
assert.equal(detailWords({ path: "a.txt", size: 3 }), "Path: a.txt\nSize: 3");
assert.equal(detailWords({ paths: ["a", "b"] }), "Paths: a, b");
// Nothing is dropped, however deep.
assert.equal(detailWords({ who: { first_name: "Priya", tags: [{ t: "x" }] } }),
  "Who: First name: Priya; Tags: T: x");
assert.equal(detailWords([{ a: 1 }, "two"]), "A: 1\ntwo");
// Ordinary text, broken data and empty data are left to the caller.
for (const same of ["rm -rf build", "{ not json }", "", "{}", "[]"]) {
  assert.equal(detailWords(same), "", JSON.stringify(same));
}
console.log("card body words: ok");
