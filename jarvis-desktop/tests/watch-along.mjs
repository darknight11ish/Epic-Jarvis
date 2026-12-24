/**
 * Watching a video together (src/watch-along.js, JARVIS-API section 265): what the
 * page reads from the PC, what the strip says, and that nothing is kept.
 *
 *     node tests/watch-along.mjs
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as W from "../src/watch-along.js";

let bad = 0;
const check = (name, fn) => {
  try { fn(); console.log(`ok    ${name}`); } catch (e) { bad += 1; console.log(`FAIL  ${name}\n      ${e.message}`); }
};
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const on = { ok: true, state: "on", on: true, message: "Following the video with you.", at: "3:20", playing: true,
  marks: ["1:05", 7], settings: { enabled: true, looks: false }, options: [{ key: "react", title: "T" }, { key: 1 }] };

check("the status is read, and anything else is not guessed at", () => {
  const s = W.readStatus(on);
  assert.equal(s.on, true);
  assert.deepEqual(s.marks, ["1:05"]);
  assert.equal(s.options.length, 1);
  assert.equal(W.readStatus({ available: false }).available, false);
  for (const v of [null, 3, "x", {}, { state: "on" }]) assert.equal(W.readStatus(v), null);
});
check("\"Find it on this PC\" is there again when the one being read may not be the video", () => {
  assert.equal(W.readStatus(on).find, false);
  assert.equal(W.readStatus({ ...on, where: "pc", find: true }).find, true);
  assert.match(read("src/watch-along.js"), /auto\.hidden = s\.where === "pc" && !s\.find;/);
});
check("the strip says it the whole time a video is on, and nothing when none is", () => {
  assert.equal(W.stripLine(W.readStatus(on)), "Following the video with you. 3:20");
  assert.equal(W.stripLine(W.readStatus({ ...on, state: "waiting", on: false, at: "", message: "Waiting." })), "Waiting.");
  assert.equal(W.stripLine(W.readStatus({ ...on, state: "idle" })), "");
  assert.equal(W.stripLine(null), "");
});
check("the bar and the Brain both have their place for it, and may ask for it", () => {
  assert.match(read("src/index.html"), /id="watch-along-strip" hidden/);
  assert.match(read("src/brain.html"), /id="watch-along-block"/);
  for (const c of ["brain", "quickbar"]) assert.ok(JSON.parse(read(`src-tauri/capabilities/${c}.json`)).permissions.includes("watch-along"), c);
});
check("the link is kept nowhere, and every word from the PC goes in as text", () => {
  const src = read("src/watch-along.js");
  assert.doesNotMatch(src, /localStorage|sessionStorage|console\.|innerHTML|insertAdjacentHTML/);
});
if (bad) process.exit(1);
console.log("\nall passed");
