/**
 * answer-thumbs.mjs - thumbs under answers in the Atlas bar (2026-12-19): off
 * by default, the same two marks with words for a screen reader, and chat
 * reaches it. Plain Node.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as T from "../src/answer-thumbs.js";
import * as A from "../src/app-settings-route.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");
const store = (start = {}) => {
  const data = { ...start };
  return { data, getItem: (k) => (k in data ? data[k] : null), setItem: (k, v) => { data[k] = String(v); } };
};

assert.equal(T.thumbsOn(store()), false, "off by default");
assert.equal(T.thumbsOn({ getItem() { throw new Error("no"); } }), false);
const st = store();
assert.equal(T.saveThumbs("yes", st), false);
assert.equal(T.saveThumbs("on", st), true);
assert.equal(T.thumbsOn(st), true);

const words = T.markLabels(false);
assert.deepEqual([words.question, words.right, words.wrong], ["Was this answer right?", "Right", "Wrong"]);
const thumbs = T.markLabels(true);
assert.deepEqual([thumbs.right, thumbs.wrong], ["👍", "👎"]);
assert.ok(thumbs.rightName && thumbs.wrongName, "a screen reader still hears what each does");

assert.deepEqual(A.parseAppSetting({ app_setting: { key: "answer_thumbs", value: "on" } }),
  { key: "answer_thumbs", value: "on" });
const saved = [];
assert.equal(await A.applyAppSetting({ key: "answer_thumbs", value: "off" },
  { invoke: async () => null, saveHeard: () => true, saveOpenBarShown: () => true,
    saveThumbs: (v) => { saved.push(v); return true; } }), "");
assert.deepEqual(saved, ["off"]);

const main = read("src/main.js");
assert.ok(main.includes("const labels = markLabels(thumbsOn());"), "the bar paints from the choice");
assert.ok(main.includes('invokeStrict("mark_answer"'), "the marks still go through the one route");
console.log("ok    answer thumbs: off by default, same marks, reachable by chat");
