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

await check("the Rules tab says only what the code does", async () => {
  const words = await page.textContent("#help-rules-root");
  assert.ok(words.includes("Temporary chats are not kept in history or learned from"),
    "the temporary-chat rule is missing or still makes the old promise");
  assert.ok(!words.includes("leave nothing behind"), "a temporary chat still claims to leave nothing behind");
  assert.ok(words.includes("Other local records may still note that a turn happened"),
    "the temporary-chat rule does not say other local records may note the turn");
  assert.ok(words.includes("safety net, not a guarantee"),
    "the key rule does not say the scrubbers are only a safety net");
  assert.ok(!words.includes("never written in a log"), "a key still claims never to be written in a log");
});

await check("Privacy draws its four cards", async () => {
  await pick("privacy");
  await page.waitForSelector("#privacy-root .page-card");
  assert.equal(await page.$$eval("#privacy-root .page-card", (c) => c.length), 4);
});

/** Leaves a place the way the Atlas bar does, and lets the window read it. */
async function leave(place) {
  await page.evaluate((p) => {
    localStorage.setItem("jarvis.brain.place", JSON.stringify({ place: p, at: Date.now() }));
    window.dispatchEvent(new Event("focus"));
  }, place);
  await page.waitForTimeout(500);
}
const picked = (view) => page.$eval(`#${view}`, (v) => v.dataset.tab);

await check("a menu id (Find anything, \"open my notes\") switches view and tab", async () => {
  await pick("tutorials");
  await leave("brain.memory.notes");
  assert.equal(await picked("view-memory"), "notes");
  assert.equal(await shown("#notes-card"), true);
  await leave("brain.work.retirement");
  assert.equal(await picked("view-work"), "money");
  assert.equal(await page.$eval("#view-work", (v) => !v.hidden), true);
});

await check("a tab whose cards are all hidden is not offered", async () => {
  await pick("work");
  await page.click('#view-work [data-tab-pick="money"]');
  await page.evaluate(() => {
    for (const c of document.querySelectorAll('#view-work [data-tab="money"]')) c.hidden = true;
  });
  await page.waitForTimeout(100);
  assert.equal(await page.$eval('#view-work [data-tab-pick="money"]', (b) => b.hidden), true);
  assert.equal(await picked("view-work"), "focus");
  await page.evaluate(() => {
    for (const c of document.querySelectorAll('#view-work [data-tab="money"]')) c.hidden = false;
  });
  await page.waitForTimeout(100);
  assert.equal(await page.$eval('#view-work [data-tab-pick="money"]', (b) => b.hidden), false);
});

await check("a chat that stopped for you marks its tab, and \"Open Work\" goes there", async () => {
  const asked = JSON.parse(read("tests/fixtures/chatbot-cases.json")).asked_about_you;
  asked.session.state = "running"; // still going, and asking: something waits
  const other = await K.open(browser, base, "brain.html",
    { brain: K.BRAIN, viewTabs: true, chatbot: { status: asked } }, { width: 1200, height: 860 });
  await other.click("#tab-work");
  await other.waitForSelector('#view-work [data-tab-pick="chats"] .tab-mark');
  assert.equal(await other.$eval("#view-work", (v) => v.dataset.tab), "focus");
  await other.close();
  // "Open Work" opens the Brain at #work: the marked tab is the one shown.
  const fresh = await K.open(browser, base, "brain.html#work",
    { brain: K.BRAIN, viewTabs: true, chatbot: { status: asked } }, { width: 1200, height: 860 });
  await fresh.waitForSelector('#view-work [data-tab-pick="chats"][aria-pressed="true"] .tab-mark');
  await fresh.close();
});

await check("the waiting facts are counted on the Memory tab", async () => {
  await pick("memory");
  await page.waitForSelector('#view-memory [data-tab-pick="waiting"] .tab-mark');
  assert.equal(await page.textContent('#view-memory [data-tab-pick="waiting"] .tab-mark'), "2");
});

await check("cards hide with their own class, never `hidden`", () => {
  // Only the tab buttons are ever hidden here (all their cards are).
  assert.ok(!/(part|card|c)\.hidden\s*=/.test(read("src/view-tabs.js")));
});

await browser.close();
close();
if (failed) {
  console.error(`\n${failed} help-page check(s) failed`);
  process.exit(1);
}
console.log("\nhelp page and tabs: all ok");
