// Notices in the HUD are one short headline with the rest behind "Details", in
// a stack of limited height (the owner's ask of 2026-12-23: a 52-update notice
// pushed the chat box off the screen).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const page = readFileSync(new URL("../src/jarvis_hud.html", import.meta.url), "utf8");
const block = page.split("/* == notice words begin == */")[1].split("/* == notice words end == */")[0];
const { noticeShape, noticeLines, noticeMerge } = new Function(
  "apprEscape", "document", `${block}; return { noticeShape, noticeLines, noticeMerge };`)(String, null);

const short = noticeShape("Disk is nearly full.");
assert.deepEqual(short, { headline: "Disk is nearly full.", lines: [] });

const long = noticeShape("Pull request worker: " + Array.from({ length: 52 }, (_, i) =>
  `#${i} is waiting on build, test, lint`).join("; "));
assert.ok(long.headline.length <= 100, long.headline);
assert.equal(long.lines.length, 52);
assert.equal(noticeLines(long.lines).length, 20);
assert.equal(noticeLines(long.lines).at(-1), "and 33 more");

assert.deepEqual(noticeShape("Pull requests: 2 running", ["#1 waiting"]).lines, ["#1 waiting"]);
assert.deepEqual(noticeMerge(["b"], ["a", "b"]), ["b", "a"]);

const css = page.match(/#initiative\{[^}]*\}/)[0];
assert.match(css, /max-height:28vh/);
assert.match(css, /overflow-y:auto/);
console.log("hud-notice-short: ok");
