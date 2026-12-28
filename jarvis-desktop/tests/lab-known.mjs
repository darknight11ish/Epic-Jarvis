// Atlas Lab's "already known" notes: every one names a real feature.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (name) => JSON.parse(readFileSync(new URL(`../src/${name}`, import.meta.url), "utf8"));
const list = read("features.json");
const features = Array.isArray(list) ? list : list.features;
const ids = new Set(features.map((f) => f.id));
const { notes } = read("lab-known.json");

assert.ok(Object.keys(notes).length > 0, "no known notes");
for (const [id, words] of Object.entries(notes)) {
  assert.ok(ids.has(id), `lab-known.json names "${id}", which is not a feature`);
  assert.ok(typeof words === "string" && words.trim(), `"${id}" has an empty note`);
}
console.log("ok    every known note names a feature on the list");
