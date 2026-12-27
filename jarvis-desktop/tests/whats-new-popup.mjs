/**
 * The rules of the "What's new" pop-up after an update (whats-new-popup.js).
 * Plain node: no browser, so it checks what is shown, not how it looks.
 */
import assert from "node:assert/strict";
import { changes, unseen, lists, remember, FIRST_TIME } from "../src/whats-new-popup.js";

const fails = [];
const check = (name, fn) => {
  try { fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

const atlas = (title, fix = false) => ({ kind: "atlas", title, detail: `${title} detail`, fix });
const answer = {
  days: [
    { date: "2026-12-27", items: [atlas("A fix", true), atlas("A feature")] },
    { date: "2026-12-26", items: [{ kind: "yours", title: "weather", detail: "" }, atlas("Older")] },
  ],
};
const all = changes(answer);

check("only Atlas's own changes, in the PC's order", () =>
  assert.deepEqual(all.map((c) => c.title), ["A fix", "A feature", "Older"]));

check("a PC without the dated log shows nothing", () => {
  assert.deepEqual(changes({ bullets: ["x"] }), []);
  assert.deepEqual(changes(null), []);
});

check("the first time shows only the newest few", () => {
  const many = Array.from({ length: 20 }, (_, i) => ({ title: `t${i}`, fix: false }));
  assert.equal(unseen(many, null).length, FIRST_TIME);
});

check("after that, only what was not shown before", () => {
  assert.deepEqual(unseen(all, ["A feature", "Older"]).map((c) => c.title), ["A fix"]);
  assert.deepEqual(unseen(all, remember(all, null)), []);
});

check("features come first, fixes below, and an empty list has no heading", () => {
  assert.deepEqual(lists(all).map((l) => l.heading), ["New features", "Bug fixes"]);
  assert.deepEqual(lists(all.filter((c) => c.fix)).map((l) => l.heading), ["Bug fixes"]);
});

check("remembering keeps what was shown before, once", () =>
  assert.deepEqual(remember(all, ["gone", "Older"]), ["A fix", "A feature", "Older", "gone"]));

console.log(fails.length ? `\n${fails.length} FAILED` : "\nwhat's new pop-up rules hold");
process.exit(fails.length ? 1 : 0);
