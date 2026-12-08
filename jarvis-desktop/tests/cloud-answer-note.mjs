/**
 * A cloud answer says so under the answer (2026-12-08), in the phone's own
 * words. main.js is not importable, so this reads the function out of the
 * source and runs it - the same decision the badge makes (`where`, else gate).
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const src = readFileSync(join(here, "..", "src", "main.js"), "utf8");
const m = src.match(/function cloudAnswerNote\(route\) \{[\s\S]*?\n\}\n/);
assert.ok(m, "cloudAnswerNote is in main.js");
const note = new Function(`${m[0]}; return cloudAnswerNote;`)();

const WORDS = "Answered by a cloud model, not on your PC.";
assert.equal(note({ where: "cloud" }), WORDS);
assert.equal(note({ where: "local", gate: "escalate" }), "");
assert.equal(note({ gate: "escalate" }), WORDS, "older backend: the gate decides");
assert.equal(note({ gate: "offer" }), "", "an offer is not a cloud answer");
assert.equal(note(null), "");
assert.ok(src.includes("cloudAnswerNote(state.turnRoute)"), "finish adds the line");
console.log("cloud-answer-note: ok");
