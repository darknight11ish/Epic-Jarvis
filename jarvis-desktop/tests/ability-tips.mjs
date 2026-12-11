/**
 * Gentle ability tips (desktop). The owner's choice of 2026-12-11: "Tip only
 * when it fits what I'm doing" - at most one a day, never repeated, "Got it"
 * and "Not for me" remembered locally, and a Settings off switch.
 *
 * Pure rules, the catalogue's honesty (every tip names a real feature, none
 * says "Jarvis", the three copies are equal), and the wiring (the bar loads
 * the card, Settings has the switch, nothing is sent anywhere, no typed word
 * is stored).
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as T from "../src/ability-tips.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const root = join(HERE, "..", "..");
const read = (p) => readFileSync(join(root, p), "utf8");
const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

const cat = JSON.parse(read("jarvis-desktop/src/ability-tips.json"));
const day1 = new Date(2026, 11, 11, 9, 0);
const day2 = new Date(2026, 11, 12, 9, 0);

await check("the three copies of the catalogue are byte-identical", () => {
  const a = read("features/ability-tips.json");
  assert.equal(read("jarvis-desktop/src/ability-tips.json"), a);
  assert.equal(read("jarvis-client/app/src/main/assets/ability-tips.json"), a);
});

await check("every tip names a real feature, in plain words, with Atlas not Jarvis", () => {
  const ids = new Set(JSON.parse(read("features/features.json")).map((r) => r.id));
  const seen = new Set();
  assert.equal(cat.max_per_day, T.MAX_PER_DAY);
  for (const t of cat.tips) {
    assert.ok(ids.has(t.feature), `${t.id}: no feature ${t.feature}`);
    assert.ok(!seen.has(t.id), `duplicate ${t.id}`); seen.add(t.id);
    assert.ok(t.title && t.text && t.try && t.words.length >= 3, `${t.id}: incomplete`);
    assert.ok(t.text.length <= 160 && t.title.length <= 48, `${t.id}: too long`);
    assert.ok(!/jarvis/i.test(JSON.stringify(t)), `${t.id}: says Jarvis`);
    assert.ok(t.words.every((w) => w === w.toLowerCase() && /^[a-z0-9]+$/.test(w)), `${t.id}: words`);
  }
});

await check("a tip is chosen only when the words fit", () => {
  const s = T.emptyState();
  assert.equal(T.pickTip(cat, s, "what is the capital of France", day1), null);
  assert.equal(T.pickTip(cat, s, "remind me at six to call Sam", day1).id, "reminder-question");
  assert.equal(T.pickTip(cat, s, "", day1), null);
});

await check("the better match wins, ties go to the earlier tip", () => {
  const s = T.emptyState();
  assert.equal(T.pickTip(cat, s, "why does this pdf report show an error", day1).id, "ask-a-document");
});

await check("at most one a day, and a new day allows the next", () => {
  let s = T.markShown(T.emptyState(), "reminder-question", day1);
  assert.equal(T.pickTip(cat, s, "set an alarm", day1), null);
  assert.equal(T.pickTip(cat, s, "set a timer", day2).id, "timer-focus");
});

await check("a tip is never shown twice, whatever was answered", () => {
  let s = T.markShown(T.emptyState(), "reminder-question", day1);
  s = T.answer(s, "reminder-question", "notForMe");
  assert.equal(T.pickTip(cat, s, "remind me tomorrow", day2), null);
  assert.deepEqual(s.notForMe, ["reminder-question"]);
  s = T.answer(s, "timer-focus", "gotIt");
  assert.deepEqual(s.gotIt, ["timer-focus"]);
  assert.equal(T.answer(s, "timer-focus", "gotIt"), s);
});

await check("the off switch stops tips, and keeps what was answered", () => {
  let s = T.answer(T.markShown(T.emptyState(), "timer-focus", day1), "timer-focus", "gotIt");
  s = T.setEnabled(s, false);
  assert.equal(T.pickTip(cat, s, "remind me", day2), null);
  s = T.setEnabled(s, true);
  assert.equal(s.gotIt.length, 1);
  assert.equal(T.pickTip(cat, s, "remind me", day2).id, "reminder-question");
});

await check("start again forgets shown and answers but keeps the switch", () => {
  let s = T.setEnabled(T.answer(T.markShown(T.emptyState(), "timer-focus", day1), "timer-focus", "gotIt"), false);
  s = T.startOver(s);
  assert.deepEqual([s.seen, s.gotIt, s.notForMe, s.lastDay, s.enabled], [[], [], [], "", false]);
});

await check("a damaged stored value reads as a fresh state, never an error", () => {
  for (const bad of ["{", "null", "7", '{"seen":5}', undefined]) {
    const s = T.parseState(bad);
    assert.deepEqual(s.seen, []); assert.equal(s.enabled, true);
  }
  assert.equal(T.parseState('{"enabled":false}').enabled, false);
});

await check("storage keeps ids and a day, never a word that was typed", () => {
  const mem = new Map();
  const st = { getItem: (k) => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, v) };
  const said = T.wordsOf("remind me to email my secret plan to Sam");
  const tip = T.pickTip(cat, T.loadState(st), said, day1);
  T.saveState(st, T.markShown(T.loadState(st), tip.id, day1));
  const raw = mem.get(T.TIPS_KEY);
  assert.ok(!/secret|plan|sam/i.test(raw), raw);
  assert.ok(T.saveState({ setItem() { throw new Error("full"); } }, T.emptyState()) === false);
});

await check("the bar loads the card, and it sends nothing", () => {
  assert.match(read("jarvis-desktop/src/index.html"), /src="ability-tips-bar\.js"/);
  const bar = read("jarvis-desktop/src/ability-tips-bar.js");
  assert.ok(!/invoke\(|XMLHttpRequest|sendBeacon|WebSocket|http:\/\//.test(bar));
  assert.ok(/Got it|WORDS\.GOT_IT/.test(bar) && /WORDS\.NOT_FOR_ME/.test(bar));
  assert.ok(!/approve|decideApproval/i.test(bar));
});

await check("Settings has the off switch in plain words", () => {
  const html = read("jarvis-desktop/src/settings.html");
  assert.match(html, /id="ability-tips-switch"/);
  assert.match(html, /src="ability-tips-settings\.js"/);
  assert.ok(T.WORDS.SETTINGS_DETAIL.includes("this computer only"));
});

if (fails.length) { console.log(`\n${fails.length} failed`); process.exit(1); }
console.log("\nall ability-tips checks passed");
