// Brain -> Help and the tabs on Memory and Work (the screen rework of
// 2026-12-30), driven in a browser with the stubbed bridge: nothing is removed,
// every card is on exactly one tab, and the doors still land on their card.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as K from "./uikit.mjs";

const read = (p) => readFileSync(new URL("../" + p, import.meta.url), "utf8").replaceAll("\r\n", "\n");
let failed = 0;
async function check(name, fn) {
  try {
    await fn();
    console.log("ok    " + name);
  } catch (error) {
    failed++;
    console.log("FAIL  " + name + "\n      " + error.message);
  }
}

const { base, close } = await K.serve();
const browser = await K.launch();
const page = await K.open(browser, base, "brain.html", { brain: K.BRAIN, viewTabs: true }, { width: 1200, height: 860 });
const pick = (view) => page.click(`#tab-${view}`);
const shown = (selector) => page.$eval(selector, (n) => !n.classList.contains("tab-off"));

await check("every card on Memory and Work is on a tab that exists", async () => {
  const loose = await page.evaluate(() => {
    const out = [];
    for (const id of ["view-memory", "view-work"]) {
      const view = document.getElementById(id);
      const keys = [...view.querySelectorAll("[data-tab-pick]")].map((b) => b.dataset.tabPick);
      for (const card of view.querySelectorAll(".panes > *")) {
        const tab = card.dataset.tab;
        if (tab && !keys.includes(tab)) out.push(card.id);
        if (!tab && !["memory-about-card", "person-dossier-card"].includes(card.id)) out.push(card.id);
      }
    }
    return out;
  });
  assert.deepEqual(loose, []);
});

await check("Memory opens on the waiting tab, and a tab shows only its cards", async () => {
  await pick("memory");
  assert.equal(await shown("#memory-waiting-card"), true);
  assert.equal(await shown("#wiki-card"), false);
  await page.click('#view-memory [data-tab-pick="notes"]');
  assert.equal(await shown("#wiki-card"), true);
  assert.equal(await shown("#memory-waiting-card"), false);
});

await check("landing on the waiting cards keeps the tabs on screen", async () => {
  await pick("work");
  await pick("memory");
  await page.waitForTimeout(600);
  const top = await page.$eval("#view-memory .view-tabs", (n) => n.getBoundingClientRect().top);
  assert.ok(top >= 0, `the tab bar is scrolled off (${top}px)`);
});

await check("Work has five tabs, and the last one picked is kept", async () => {
  await pick("work");
  assert.equal(await page.$$eval("#view-work [data-tab-pick]", (b) => b.length), 5);
  await page.click('#view-work [data-tab-pick="money"]');
  await pick("memory");
  await pick("work");
  assert.equal(await shown("#retirement-card"), true);
  assert.equal(await shown("#focus-card"), false);
});

await check("Help has its four tabs and starts on Start here", async () => {
  await pick("tutorials");
  const labels = await page.$$eval("#view-tutorials [data-tab-pick]", (b) => b.map((x) => x.textContent));
  assert.deepEqual(labels,
    ["Start here", "Everything Atlas can do", "Tutorials and the FAQ", "Rules"]);
  await page.waitForSelector("#help-start-root .page-card");
  assert.equal(await page.$$eval("#help-start-root .page-card", (c) => c.length), 4);
});

await check("Help searches the feature list and lists the rules", async () => {
  await page.fill("#help-start-root input[type=search]", "backup");
  await page.waitForSelector("#help-start-root .help-results .feat-item");
  await page.click('#view-tutorials [data-tab-pick="everything"]');
  assert.ok(await page.$$eval("#help-everything-root .feat-item", (n) => n.length) > 100);
  await page.click('#view-tutorials [data-tab-pick="rules"]');
  await page.waitForSelector("#help-rules-root .feat-item");
});

await check("Privacy draws its four cards", async () => {
  await pick("privacy");
  await page.waitForSelector("#privacy-root .page-card");
  assert.equal(await page.$$eval("#privacy-root .page-card", (c) => c.length), 4);
});

await check("tabs hide with their own class, never `hidden`", () => {
  assert.ok(!/\.hidden\s*=/.test(read("src/view-tabs.js")));
});

await browser.close();
close();
if (failed) {
  console.error(`\n${failed} help-page check(s) failed`);
  process.exit(1);
}
console.log("\nhelp page and tabs: all ok");
