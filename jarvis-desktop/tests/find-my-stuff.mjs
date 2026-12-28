/**
 * "Search my stuff" (src/find-my-stuff.js): the words it shows. No browser.
 *
 *   node tests/find-my-stuff.mjs
 */
import assert from "node:assert/strict";
import { detailLine, kindsIn, metaLine, noteLine, whyLine } from "../src/find-my-stuff.js";

assert.equal(whyLine({ why: "meaning", matched: [] }), "close in meaning");
assert.equal(whyLine({ why: "words", matched: ["boiler"] }), "matched “boiler”");
assert.match(whyLine({ why: "both", matched: ["boiler"] }), /and close in meaning$/);
assert.equal(whyLine({ why: "name" }), "matched the file name");

assert.match(metaLine({ label: "Old chats", when: 0, why: "meaning" }), /^Old chats · close in meaning$/);
assert.match(metaLine({ label: "Notes", when: 1_700_000_000, why: "words" }), /2023/);

const answer = {
  ok: true,
  results: [{ type: "notes" }],
  meaning: { on: true, ready: 3, total: 9 },
  types: [
    { id: "chats", label: "Old chats", why_not: "" },
    { id: "notes", label: "Notes", why_not: "" },
    { id: "email", label: "Email", why_not: "Turn on the deeper search to include this." },
    { id: "facts", label: "Saved facts", why_not: "Memory is switched off on this PC." },
  ],
};
assert.deepEqual(kindsIn(answer).map((k) => k.id), ["notes"]);
const note = noteLine(answer);
assert.match(note, /3 of 9/);
assert.match(note, /Saved facts: Memory is switched off/);
assert.doesNotMatch(note, /Email/);
assert.equal(noteLine({ ok: false, why: "Type more." }), "Type more.");
assert.match(noteLine({ ok: true, results: [] }), /Nothing matched\./);

assert.equal(detailLine({ snippet: "", open: { path: "C:/a.txt" } }), "C:/a.txt");

console.log("ok    find-my-stuff: what each result and note says");
