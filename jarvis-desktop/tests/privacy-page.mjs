/**
 * privacy-page.mjs - Brain -> Privacy (the owner's screen rework of
 * 2026-12-30): every row must open something that exists, and the few states it
 * shows must never be guessed. Pure node, no browser.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { PRIVACY_CARDS, PRIVACY_NOTE, learningWords, historyWord } from "../src/privacy-page.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (f) => readFileSync(join(HERE, "..", "src", f), "utf8");
const settings = read("settings.html");
const brain = read("brain.html");
const js = read("brain.js");

const fails = [];
const check = async (name, fn) => {
  try {
    await fn();
    console.log(`ok    ${name}`);
  } catch (e) {
    fails.push(name);
    console.log(`FAIL  ${name}\n      ${e.message}`);
  }
};

const rows = PRIVACY_CARDS.flatMap((c) => c.rows);

await check("four cards, in the approved picture's order", () => {
  assert.deepEqual(PRIVACY_CARDS.map((c) => c.title),
    ["What can leave this PC", "What Atlas remembers", "What Atlas may do",
      "Locks and your copies"]);
});

await check("every row opens a card or a view that exists", () => {
  for (const r of rows) {
    if (r.to.window === "settings") {
      assert.ok(settings.includes(`id="${r.to.place}"`), `${r.id}: no #${r.to.place} on settings.html`);
    } else {
      assert.ok(brain.includes(`id="view-${r.to.view}"`), `${r.id}: no view ${r.to.view}`);
      assert.ok(brain.includes(`id="${r.to.card}"`), `${r.id}: no card ${r.to.card}`);
    }
  }
});

await check("row ids are unique", () => {
  assert.equal(new Set(rows.map((r) => r.id)).size, rows.length);
});

await check("an unread state says Open, never On or Off", () => {
  assert.deepEqual(learningWords(null), { learning: "Open" });
  assert.equal(historyWord(null), "Open");
  assert.equal(historyWord({ available: false }), "Open");
});

await check("the states read what the PC says", () => {
  assert.deepEqual(learningWords({ enabled: true, auto: true, auto_sensitive: false }),
    { learning: "On" });
  assert.deepEqual(learningWords({ enabled: true, auto: true, auto_sensitive: true }),
    { learning: "On, sensitive too" });
  assert.equal(historyWord({ enabled: true, encrypted: true }), "Kept, encrypted");
  assert.equal(historyWord({ enabled: false }), "Not kept");
});

await check("the page says it gathers the main controls, not every record", () => {
  assert.match(PRIVACY_NOTE, /main privacy controls/i);
  assert.match(PRIVACY_NOTE, /not a complete list of every record Atlas keeps on your PC/i);
  assert.match(PRIVACY_NOTE, /other records Atlas writes by itself are not shown here/i);
  assert.doesNotMatch(PRIVACY_NOTE, /what Atlas keeps/i);
  const feature = JSON.parse(read("features.json")).find((f) => f.id === "privacy-page");
  assert.match(feature.what, /main privacy controls/i);
  assert.match(feature.what, /not every record Atlas keeps on this PC/i);
  assert.doesNotMatch(feature.what, /shows what Atlas keeps/i);
  assert.match(js, /privacy: \{ title: "Privacy", sub: "the main privacy controls/i);
});

await check("the page is wired into the rail and the views", () => {
  assert.ok(brain.includes('id="tab-privacy"'));
  assert.ok(brain.includes('id="privacy-root"'));
  assert.match(js, /case "privacy":/);
});

await check("nothing on the page writes a setting", () => {
  const src = read("privacy-page.js") + read("page-rows.js");
  const calls = [...src.matchAll(/invoke\("([a-z_]+)"/g)].map((m) => m[1]);
  assert.deepEqual(calls.sort(), ["brain_history_list", "brain_memory_learning_status"]);
});

if (fails.length) {
  console.log(`\n${fails.length} failed`);
  process.exit(1);
}
console.log("\nprivacy page: all ok");
