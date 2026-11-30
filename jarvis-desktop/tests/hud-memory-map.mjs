/**
 * hud-memory-map.mjs - the main window's memory map reads in plain words.
 *
 *     node tests/hud-memory-map.mjs
 *
 * Found in the 2026-11-30 screen check: abilities were drawn under their code
 * names ("code_interpreter_docker"), the Memory view of a PC with nothing
 * saved showed a lone skill dot and no explanation, and pressing the
 * "memory cards waiting" line logged an error. This pins the fixes:
 *
 *   1. abilities are named in plain words, the code name stays in the details
 *      panel and still matches the search box;
 *   2. skills and personalities belong to the abilities view, not Memory;
 *   3. an empty Memory view says "Nothing saved yet", offers the waiting
 *      cards when there are some, and says the PC's hidden sentence instead
 *      while the lists are hidden;
 *   4. the waiting-cards line opens the Memory tab with no page error;
 *   5. the offline sample map uses made-up examples only.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import * as K from "./uikit.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const HUD = readFileSync(join(HERE, "..", "src/jarvis_hud.html"), "utf8");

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

const node = (id, label, group, extra = {}) => ({ id, label, group, ...extra });
const graph = (memory = []) => {
  const nodes = [
    node("core", "Atlas", "core", { weight: 6 }),
    node("model:local", "qwen3.5:9b", "model", { weight: 3 }),
    node("model:jarvis-escalate", "jarvis-escalate", "model", { weight: 3 }),
    node("cluster:code", "Code", "cluster", { weight: 3 }),
    node("tool:code_interpreter_docker", "code_interpreter_docker", "tool", { detail: "Enabled ability" }),
    node("tool:send_a_postcard", "send_a_postcard", "tool", { detail: "Enabled ability" }),
    node("skill:meeting-notes", "meeting-notes", "skill"),
    node("persona:calm-coach", "calm-coach", "persona"),
    ...memory,
  ];
  const links = nodes.slice(1).map((n) => ({ source: "core", target: n.id, kind: "knows" }));
  return { nodes, links, counts: {} };
};

const { base, close } = await K.serve();
const browser = await K.launch();

const realErrors = (page) => (page.__errors || [])
  .filter((line) => !/^(HTTP \d{3}|REQFAIL) /.test(line));

async function openMap({ pending = [] } = {}) {
  const page = await K.open(browser, base, "jarvis_hud.html", { pending: [] },
    { width: 1200, height: 900 });
  await page.route("**/api/memory/pending*", (r) => r.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify({ pending }) }));
  await page.waitForFunction(() =>
    document.querySelectorAll(".galaxy-node-btn").length > 0, null, { timeout: 15000 });
  await page.locator('[data-view="brain"]').click();
  await page.waitForTimeout(300);
  return page;
}

const load = async (page, g, lens) => {
  await page.evaluate(({ g, lens }) => {
    galaxy.load(g);
    document.querySelector(`button[data-galaxy-lens="${lens}"]`).click();
  }, { g, lens });
  await page.waitForTimeout(250);
};

const dots = (page) => page.evaluate(() =>
  [...document.querySelectorAll(".galaxy-node-btn")].map((b) => ({
    id: b.getAttribute("data-galaxy-node"), label: b.getAttribute("aria-label") })));

const card = (page) => page.evaluate(() => {
  const c = document.getElementById("galaxy-empty");
  const review = document.getElementById("galaxy-empty-review");
  return {
    shown: !c.hidden && c.getClientRects().length > 0,
    title: document.getElementById("galaxy-empty-title").textContent,
    words: document.getElementById("galaxy-empty-words").textContent,
    review: review.hidden ? "" : review.textContent,
  };
});

await check("abilities, skills and personalities are named in plain words", async () => {
  const page = await openMap();
  await load(page, graph(), "neural");
  const byId = new Map((await dots(page)).map((d) => [d.id, d.label]));
  assert.equal(byId.get("tool:code_interpreter_docker"), "Running code (sandbox) (Abilities)");
  assert.equal(byId.get("tool:send_a_postcard"), "Send a postcard (Abilities)");
  assert.equal(byId.get("skill:meeting-notes"), "Meeting notes (Skills)");
  assert.equal(byId.get("persona:calm-coach"), "Calm coach (Personas)");
  assert.equal(byId.get("model:jarvis-escalate"), "Cloud helper (Brains)");
  await page.evaluate(() => document.querySelector(
    '[data-galaxy-node="tool:code_interpreter_docker"]').click());
  const detail = await page.evaluate(() => document.getElementById("insp-detail").textContent);
  assert.match(detail, /Code name: code_interpreter_docker\./,
    `the details panel lost the code name: ${detail}`);
  await page.close();
});

await check("skills and personalities are in the abilities view, not Memory", async () => {
  const page = await openMap();
  await load(page, graph(), "neural");
  const counts = await page.evaluate(() => document.getElementById("galaxy-counts").textContent);
  assert.match(counts, /1 skill · 1 personality/, counts);
  await load(page, graph(), "memory");
  assert.deepEqual((await dots(page)).map((d) => d.id), ["core"],
    "the Memory view drew something that is not memory");
  await page.close();
});

await check("an empty Memory view says so, and only then", async () => {
  const page = await openMap();
  await load(page, graph(), "memory");
  let c = await card(page);
  assert.equal(c.shown, true, "no empty-map card on an empty Memory view");
  assert.equal(c.title, "Nothing saved yet");
  assert.equal(c.review, "", "a review button with no cards waiting");
  await load(page, graph(), "neural");
  assert.equal((await card(page)).shown, false, "the empty card showed on the abilities view");
  await load(page, graph([node("fact:0", "Likes tea", "fact")]), "memory");
  assert.equal((await card(page)).shown, false, "the empty card showed over a saved fact");
  assert.deepEqual(realErrors(page), []);
  await page.close();
});

await check("waiting cards are offered, and the button opens the Memory tab", async () => {
  const page = await openMap({ pending: [{ id: 1 }, { id: 2 }] });
  await load(page, graph(), "memory");
  await page.evaluate(() => initPoll());
  await page.waitForTimeout(400);
  const c = await card(page);
  assert.match(c.words, /2 memory cards are waiting/, c.words);
  assert.equal(c.review, "Review 2 cards");
  await page.locator("#galaxy-empty-review").click();
  await page.waitForTimeout(200);
  assert.equal(await page.evaluate(() => document.body.dataset.hudTab), "memory");
  assert.deepEqual(realErrors(page), [], "opening the memory cards logged an error");
  await page.close();
});

await check("the 'memory cards waiting' line opens the cards without an error", async () => {
  const page = await openMap({ pending: [{ id: 7 }] });
  await page.evaluate(() => initPoll());
  await page.waitForSelector("#init-memory", { state: "attached", timeout: 5000 });
  await page.evaluate(() => document.querySelector("#init-memory .who").click());
  await page.waitForTimeout(200);
  assert.equal(await page.evaluate(() => document.body.dataset.hudTab), "memory");
  assert.deepEqual(realErrors(page), []);
  await page.close();
});

await check("while memory lists are hidden the card says so, with no count", async () => {
  const page = await openMap({ pending: [{ id: 1 }] });
  await load(page, graph(), "memory");
  await page.evaluate(() => {
    window.__hudHiddenWords = "Memory is hidden until you unlock it.";
    galaxy.setMemoryWaiting(3);
    galaxy.setPrivateHidden(true);
  });
  const c = await card(page);
  assert.equal(c.shown, true);
  assert.equal(c.title, "Memory is hidden");
  assert.equal(c.words, "Memory is hidden until you unlock it.");
  assert.equal(c.review, "");
  await page.close();
});

await check("the offline sample map uses made-up examples only", async () => {
  const start = HUD.indexOf("function demoGraph()");
  const sample = HUD.slice(start, HUD.indexOf("return { nodes:n, links:l", start));
  assert.ok(start > -1 && sample.length > 0, "demoGraph() was not found");
  assert.match(sample, /Made-up examples only/);
  assert.doesNotMatch(sample, /VRAM|RTX|proxy|builds |licen[cs]e/i,
    "the sample map describes a real person or machine again");
});

await browser.close();
close();
if (fails.length) {
  console.log(`\n${fails.length} check(s) failed`);
  process.exit(1);
}
console.log("\nall memory map checks passed");
