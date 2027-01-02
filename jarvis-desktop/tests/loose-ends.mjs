/* Loose ends (src/loose-ends.js): the grouping, and that the page only copies
   words and never runs them. Run: node tests/loose-ends.mjs */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { groups } from "../src/loose-ends.js";

const items = [
  { key: "cards:1", guess: false, older: false },
  { key: "jobs:2", guess: false, older: true },
  { key: "asked:c:3", guess: true, older: false },
];
const g = groups({ items });
assert.deepEqual(g.sure.map((i) => i.key), ["cards:1"]);
assert.deepEqual(g.guesses.map((i) => i.key), ["asked:c:3"]);
assert.deepEqual(g.older.map((i) => i.key), ["jobs:2"]);
assert.deepEqual(groups(null), { sure: [], guesses: [], older: [] });

const source = readFileSync(new URL("../src/loose-ends.js", import.meta.url), "utf8");
const commands = [...source.matchAll(/invoke\("([a-z_]+)"/g)].map((m) => m[1]);
assert.deepEqual([...new Set(commands)].sort(), ["change_loose_ends", "get_loose_ends"]);
assert.ok(!source.includes("innerHTML"), "words from the PC go in as text only");

assert.ok(source.includes('typeof view.cards === "boolean"'), "an older PC gets no old-cards switch");
assert.ok(source.includes('typeof view.catch_up === "boolean"'), "an older PC gets no catch-up switch");

console.log("loose-ends: ok");
