/**
 * initiative-one-card.mjs - one home-screen card per heartbeat check.
 *
 *     node tests/initiative-one-card.mjs
 *
 * Field test 2026-12-18, finding 12: the PC's home screen was buried in many
 * near-identical "Pull request worker" cards, covering the tiles and buttons.
 * The pull request worker files a note on most 30-second heartbeats, and
 * initPoll() added a new card for every one. This pins the fix:
 *
 *   1. several notes from the same check make ONE card, showing the newest
 *      words and how many updates there were;
 *   2. a different check still gets its own card;
 *   3. an alert is never folded into a note's card;
 *   4. Dismiss removes the card, and the next note starts a new one.
 */
import assert from "node:assert/strict";
import * as K from "./uikit.mjs";

const fails = [];
let passed = 0;
const check = async (name, fn) => {
  try {
    await fn();
    passed += 1;
    console.log(`ok    ${name}`);
  } catch (e) {
    fails.push(name);
    console.log(`FAIL  ${name}\n      ${e.message}`);
  }
};

const { base, close } = await K.serve();
const browser = await K.launch();

const note = (check, message, level = "note") => ({ level, check, message });

async function openHud() {
  const state = { items: [] };
  const page = await K.open(browser, base, "jarvis_hud.html", {}, { width: 1400, height: 900 });
  await page.route("**/api/initiative*", (route) => {
    const items = state.items;
    state.items = [];
    return route.fulfill({
      status: 200, contentType: "application/json",
      body: JSON.stringify({ available: true, items }),
    });
  });
  const poll = async (items) => {
    state.items = items;
    await page.evaluate(() => initPoll());
  };
  return { page, poll };
}

const cards = (page) => page.evaluate(() =>
  [...document.querySelectorAll("#initiative .init[data-check]")].map((c) => ({
    who: c.querySelector(".who").textContent,
    kind: c.querySelector(".kind").textContent,
    alert: c.classList.contains("alert"),
  })));

await check("three pull request worker notes make one card with the newest words", async () => {
  const { page, poll } = await openHud();
  await poll([note("pr-worker", "Pull request worker: watching #1")]);
  await poll([note("pr-worker", "Pull request worker: watching #2")]);
  await poll([note("pr-worker", "Pull request worker: merged #3")]);
  const got = await cards(page);
  assert.equal(got.length, 1, JSON.stringify(got));
  assert.equal(got[0].who, "Pull request worker: merged #3");
  assert.equal(got[0].kind, "pr-worker · 3 updates");
  await page.close();
});

await check("another check gets its own card, and an alert is never folded in", async () => {
  const { page, poll } = await openHud();
  await poll([note("pr-worker", "Pull request worker: watching #1"), note("disk", "Disk is 91% full")]);
  await poll([note("pr-worker", "Pull request worker: two checks failed", "alert")]);
  const got = await cards(page);
  assert.equal(got.length, 3, JSON.stringify(got));
  assert.deepEqual(got.map((c) => c.alert), [false, false, true]);
  await page.close();
});

await check("Dismiss removes the card, and the next note starts a new one", async () => {
  const { page, poll } = await openHud();
  await poll([note("pr-worker", "Pull request worker: watching #1")]);
  await poll([note("pr-worker", "Pull request worker: watching #2")]);
  await page.evaluate(() => document.querySelector("#initiative .init[data-check] .no").click());
  assert.equal((await cards(page)).length, 0);
  await poll([note("pr-worker", "Pull request worker: watching #3")]);
  const got = await cards(page);
  assert.equal(got.length, 1);
  assert.equal(got[0].kind, "pr-worker");
  await page.close();
});

await close();
await browser.close().catch(() => {});

if (fails.length) {
  console.log(`\n${fails.length} failed:`);
  for (const name of fails) console.log(`  - ${name}`);
  process.exit(1);
}
console.log(`\n${passed} passed, 0 failed`);
