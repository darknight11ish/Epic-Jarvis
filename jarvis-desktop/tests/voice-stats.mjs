/**
 * "How Atlas is doing" (voice-stats.js): the page shows totals only, says what
 * it cannot, and deletes only after a yes. Pure node, no browser.
 */
import assert from "node:assert/strict";
import { DELETE_ASK, MISSING, dayLabel, headline, renderStats, seconds } from "../src/voice-stats.js";

const node = (tag, cls = "", text = "") => ({
  tag, className: cls, textContent: text, children: [], style: {},
  append(...c) { this.children.push(...c); },
  replaceChildren(...c) { this.children = [...c]; },
});
const words = (n) => [n.textContent, ...n.children.map(words)].join("|");

assert.equal(seconds(1234), "1.2 s");
assert.equal(seconds(null), "–");
assert.equal(dayLabel("2026-12-31"), "Thu 31");

const view = {
  available: true,
  sentence: "Spoken answers started faster than the week before.",
  records_start: "2026-12-20",
  note: "Not counted: private chats.",
  this: { answers: 12, spoken: 5, typed: 7, live: 3, first_sound_ms: 900, missed: 2 },
  before: { answers: 4 },
  by_day: [{ date: "2026-12-31", answers: 3, today: true }],
  stages: [{ label: "Turning speech into words", median_ms: 300, turns: 5 }],
  phone: { turns: 2, first_sound_ms: 2000, stages: [{ label: "Thinking", median_ms: 800, turns: 2 }] },
  missed: [{ label: "Too short to check", count: 2 }],
};
assert.deepEqual(headline(view)[0], ["Questions answered", "12", "4"]);

const calls = [];
const button = (label, onClick) => ({ ...node("button", "", label), click: onClick });
let said = false;
const host = node("div");
renderStats(host, view, { el: node, button, onDelete: async () => calls.push("del"), ask: (q) => { assert.equal(q, DELETE_ASK); return said; } });
const text = words(host);
for (const want of ["faster", "Records start on 2026-12-20", "Today so far", "Turning speech into words: 0.3 s", "As the phone saw it", "Too short to check: 2", "private chats"]) {
  assert.ok(text.includes(want), want);
}
const del = host.children.at(-1).children[0];
await del.click();
assert.deepEqual(calls, [], "no delete without a yes");
said = true;
await del.click();
assert.deepEqual(calls, ["del"]);

const flips = [];
const rec = { on: false, waiting: false, explain: "numbers only" };
const opts = { el: node, button, onDelete: async () => {}, onRecording: async (on) => flips.push(on) };
renderStats(host, { ...view, recording: rec }, opts);
assert.ok(words(host).includes("Nothing is recorded"));
assert.ok(words(host).includes("numbers only"));
await host.children[2].children[0].click();
assert.deepEqual(flips, [true]);
renderStats(host, { ...view, recording: { ...rec, on: true } }, opts);
await host.children[2].children[0].click();
assert.deepEqual(flips, [true, false]);

renderStats(host, { available: false }, { el: node, button, onDelete: async () => {} });
assert.ok(words(host).includes(MISSING));
console.log("voice-stats: ok");
