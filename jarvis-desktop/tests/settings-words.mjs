/**
 * Every Settings card has search words, and the words a person would type find
 * the right card (the owner, 2026-12-25: "hey Atlas" found nothing on the
 * phone). The list of words is shared with the phone:
 * fixtures/settings-words-cases.json, read by SettingsWordsTest.kt too.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as K from "./uikit.mjs";

const { cases } = JSON.parse(
  readFileSync(new URL("./fixtures/settings-words-cases.json", import.meta.url), "utf8"));
const { base, close } = await K.serve();
const browser = await K.launch();
const page = await K.open(browser, base, "settings.html", {}, { width: 900, height: 1000 });
await page.waitForTimeout(800);
const fails = [];

// 1. No card without search words - a new card must bring its own.
const bare = await page.evaluate(async () => {
  const { SEARCH_WORDS, cardKey } = await import("./settings-words.js");
  return [...document.querySelectorAll("main .card")]
    .map(cardKey)
    .filter((key) => !(SEARCH_WORDS[key] || "").trim());
});
if (bare.length) fails.push(`cards with no entry in settings-words.js: ${bare.join(", ")}`);

// 2. The words a person types find the card.
for (const c of cases) {
  if (!c.desktop) continue;
  await page.locator("#settings-search-input").fill(c.q);
  const found = await page.evaluate(async (want) => {
    const { cardKey } = await import("./settings-words.js");
    return [...document.querySelectorAll("main .card")]
      .some((card) => cardKey(card) === want && !card.hidden);
  }, c.desktop);
  if (!found) fails.push(`"${c.q}" does not show #${c.desktop}`);
}

await page.close();
await browser.close();
close();
assert.deepEqual(fails, [], fails.join("\n"));
console.log(`settings words: every card has some, ${cases.filter((c) => c.desktop).length} searches land`);
