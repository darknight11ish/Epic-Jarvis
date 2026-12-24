// The orange spill warning drops a budget sentence that contradicts itself.
import assert from "node:assert/strict";
import { offloadNote } from "../src/model-chat.js";

const head = "Only 90% of the model is on the graphics card.";
assert.equal(offloadNote(`${head} The model needs about 15873 MB and the configured budget is 28672 MB.`), head);
const over = `${head} The model needs about 9000 MB and the configured budget is 8192 MB.`;
assert.equal(offloadNote(over), over);
assert.equal(offloadNote(head), head);
assert.equal(offloadNote("Only 96% of the model is on the graphics card."), "");
console.log("4 passed, 0 skipped, 0 failed");
