// Tap-to-fix (src/tap-words.js): the pure half. Run: node tests/tap-words.mjs
import assert from "node:assert/strict";
import { rebuild, swap, change } from "../src/tap-words.js";

const words = [
  { w: "Open", after: " " },
  { w: "cocoro", after: "." },
];
assert.equal(rebuild("", words), "Open cocoro.");
assert.equal(swap("note: Open cocoro.", "Open cocoro.", "Open Kokoro."), "note: Open Kokoro.");
assert.equal(swap("edited", "Open cocoro.", "x"), null);
assert.equal(swap("a a", "a", "b"), "a b", "the newest copy is the one changed");

assert.deepEqual(change({ w: "cocoro" }, "Kokoro", false), { op: "fix", heard: "cocoro", meant: "Kokoro" });
assert.deepEqual(change({ w: "Kokoro", was: "cocoro" }, "cocoro", false),
  { op: "fix", heard: "Kokoro", meant: "cocoro" }, "choosing what was heard is the undo");
assert.deepEqual(change({ w: "Kokora", orig: "cocoro" }, "Kokoro", true),
  { op: "always", heard: "cocoro", meant: "Kokoro" }, "a second change teaches the first mistake");
assert.equal(change({ w: "cocoro" }, "cocoro", false), null);
assert.equal(change({ w: "cocoro" }, "", true), null);
assert.deepEqual(change({ w: "Kokoro", was: "cocoro" }, "Kokoro", true),
  { op: "always", heard: "cocoro", meant: "Kokoro" });
console.log("tap-words: ok");
