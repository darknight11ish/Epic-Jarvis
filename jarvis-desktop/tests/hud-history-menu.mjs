/**
 * The History row menu's second step - Rename, Merge with..., Delete, Export -
 * driven with REAL clicks in a real browser.
 *
 *   node tests/hud-history-menu.mjs
 *
 * On the installed app (0.2.1140) choosing Rename or Merge just closed the
 * menu: the step redraws the menu, which takes the clicked button out of the
 * page, so the "click outside closes the menu" listener no longer found it
 * inside the menu. Only a click that bubbles from a real element shows that,
 * so the pure-Node suite (hud-history.mjs) could not.
 *
 * The page here is a bare one with the module's anchor; the PC is stubbed.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const SRC = join(dirname(fileURLToPath(import.meta.url)), "..", "src");
const BASE = "http://jarvis.test";
const now = Math.floor(Date.now() / 1000);
const chat = (id, title, ago) => ({
  id, title, started: now - ago - 60, updated: now - ago, turns: 2,
  device: "hud", kind: "chat", tag_id: null, pinned: false, mergeable: true,
});

let passed = 0;
const failed = [];
const browser = await chromium.launch();

async function open(posts) {
  const page = await browser.newPage();
  const problems = [];
  page.on("pageerror", (e) => problems.push(String(e)));
  await page.route(BASE + "/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.pathname === "/") {
      return route.fulfill({
        contentType: "text/html",
        body: '<!doctype html><meta charset="utf-8"><div id="rail-toolbar"></div>' +
          '<script type="module" src="/hud-history.js"></script>',
      });
    }
    if (url.pathname.endsWith(".js")) {
      return route.fulfill({
        contentType: "text/javascript",
        body: readFileSync(join(SRC, url.pathname.slice(1)), "utf8"),
      });
    }
    if (request.method() === "POST") {
      posts.push([url.pathname, request.postDataJSON()]);
      return route.fulfill({ json: { ok: true, title: "x" } });
    }
    if (url.pathname === "/api/history/tags") return route.fulfill({ json: { tags: [] } });
    return route.fulfill({
      json: { conversations: [chat("c-a", "Alpha", 100), chat("c-b", "Beta", 200)] },
    });
  });
  await page.goto(BASE + "/");
  await page.click("#rail-history");
  return { page, problems };
}

const menu = "body > .hh-menu";
const item = (page, words) =>
  page.locator(`${menu} > button`, { hasText: words }).first();

async function check(name, choose, rest) {
  const posts = [];
  const { page, problems } = await open(posts);
  try {
    await page.getByRole("button", { name: "More for Alpha" }).click();
    await item(page, choose).click();
    assert.equal(await page.locator(menu).isVisible(), true,
      `choosing ${choose} closed the menu`);
    await rest(page, posts);
    assert.deepEqual(problems, []);
    passed += 1;
    console.log("ok   " + name);
  } catch (error) {
    failed.push(name);
    console.log("FAIL " + name + "\n     " + String((error && error.message) || error));
  } finally {
    await page.close();
  }
}

const sent = async (page, posts, path) => {
  await page.waitForFunction(() => document.querySelector("body > .hh-menu").hidden);
  for (let i = 0; i < 50 && !posts.length; i += 1) await page.waitForTimeout(20);
  assert.equal(posts.length, 1, "nothing was sent to the PC");
  assert.equal(posts[0][0], path);
};

await check("Rename shows its box and Save sends the new name", "Rename", async (page, posts) => {
  await page.locator("#hh-rename-input").fill("Gamma");
  await item(page, "Save").click();
  await sent(page, posts, "/api/conversations/rename");
});

await check("Merge with... picks a chat, asks once, and sends", "Merge", async (page, posts) => {
  await item(page, "Beta").click();
  assert.equal(await page.locator(menu).isVisible(), true, "picking a chat closed the menu");
  await page.locator("#hh-merge-note").waitFor();
  await page.locator(`${menu} > button[aria-describedby="hh-merge-note"]`).click();
  await sent(page, posts, "/api/conversations/merge");
});

await check("Delete asks first and then sends", "Delete", async (page, posts) => {
  assert.equal(posts.length, 0, "deleted without asking");
  await page.locator(`${menu} > button[aria-describedby="hh-del-note"]`).click();
  await sent(page, posts, "/api/conversations/clear");
});

await check("Export shows its warning first", "Export", async (page) => {
  await page.locator("#hh-export-note").waitFor();
  await item(page, "Cancel").click();
  assert.equal(await page.locator(menu).isVisible(), false, "Cancel left the menu open");
});

await check("a click outside still closes the menu", "Rename", async (page) => {
  await page.click("#hh-title");
  assert.equal(await page.locator(menu).isVisible(), false, "the menu stayed open");
});

await browser.close();
console.log(`\n${passed} passed, ${failed.length} failed`);
if (failed.length) process.exit(1);
