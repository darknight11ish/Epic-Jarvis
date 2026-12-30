// "Free up space": the words, what starts ticked, and what is sent.
import assert from "node:assert/strict";
import { ROWS, sizeWords, rowSize, picked, answerWords } from "../src/free-space-rules.js";

const on = ROWS.filter((r) => r.on).map((r) => r.key);
assert.deepEqual(on, ["temp_files", "pycache"], "only temporary files and cache start ticked");
for (const row of ROWS) if (row.on) assert.ok(row.safe);
assert.equal(ROWS.length, 7);
assert.equal(sizeWords(0), "0 MB");
assert.equal(sizeWords(5), "under 1 MB");
assert.equal(sizeWords(3 * 1024 * 1024), "3.0 MB");
assert.equal(sizeWords(2 * 1024 ** 3), "2.0 GB");
assert.equal(rowSize(null, "logs"), "");
assert.equal(rowSize({ logs: { count: 0, bytes: 0 } }, "logs"), "Nothing to clear now.");
assert.deepEqual(picked(new Set(["logs", "temp_files"])), ["temp_files", "logs"]);
assert.match(answerWords({ waiting: true, remaining_count: 3 }), /approval.*3 more/s);
assert.match(answerWords({ nothing_to_clear: true }), /nothing safe/);
console.log("free-space: all passed");
