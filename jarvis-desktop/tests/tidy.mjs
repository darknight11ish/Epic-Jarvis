/**
 * "Tidy up" (src/tidy.js): the list of changes it shows. No page needed.
 *
 *   node tests/tidy.mjs
 */
import assert from "node:assert/strict";
import { changeList } from "../src/tidy.js";

assert.deepEqual(
  changeList([
    { t: "I " },
    { o: "recieved", n: "received" },
    { t: " it yesterday" },
    { o: " ,", n: "," },
    { t: " at last" },
    { o: "", n: "." },
  ]),
  [
    { before: "recieved", after: "received" },
    { before: "yesterday ,", after: "yesterday," },
    { before: "last", after: "last." },
  ],
);
assert.deepEqual(changeList(undefined), []);
console.log("tidy: all passed");
