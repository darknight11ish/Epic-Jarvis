/**
 * The "One box" layout (the owner's pick of 2026-11-30, "as a new layout"):
 * one question box and Atlas, with everything else behind one button.
 *
 *   node tests/hud-onebox.mjs
 *
 * WHAT IS PROVEN, on the real page in a browser:
 *
 *   1. the header shows only Stop and Everything, and the ask box is there;
 *   2. Everything opens by click and by Ctrl+K, closes by Escape, and offers
 *      the way to AI Mode, layout editing, Settings and the three side cards;
 *   3. a menu row for a side card opens its drawer;
 *   4. a waiting approval card is still on the screen;
 *   5. editing the layout puts the full header back, offers the other layouts
 *      (they moved from the Presets menu to Edit HUD on 2026-11-30), and
 *      finishes with the ribbon's one Done; another layout does not answer
 *      Ctrl+K or show the button.
 *
 * Needs Playwright (the clone has it).
 */
import assert from "node:assert/strict";

import { launch, serve } from "./uikit.mjs";
import * as L from "../src/hud-layout.js";

let passed = 0;
let failed = 0;
async function check(name, fn) {
  try {
    await fn();
    passed += 1;
    console.log(`ok   ${name}`);
  } catch (error) {
    failed += 1;
    console.log(`FAIL ${name}\n     ${error && error.message ? error.message : error}`);
  }
}

const browser = await launch();
const site = await serve();

const PENDING = [{ id: "ob-1", tier: "ask", title: "A waiting card",
  action: "send_email", replaces: false, expires_in: 120 }];

async function openPage() {
  const page = await browser.newPage({ viewport: { width: 1280, height: 820 } });
  // Animations default to half speed; this test's waits are written for full speed.
  await page.addInitScript(() => localStorage.setItem("jarvis.motion", JSON.stringify({ speed: "full" })));
  const problems = [];
  page.on("pageerror", (error) => problems.push(String(error)));
  await page.route("**/api/**", (route) => {
    const pending = /\/api\/pending/.test(route.request().url());
    return route.fulfill({
      status: 200,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ok: true, available: false, jarvis: false, ollama: false,
        presets: [], personalities: [], pending: pending ? PENDING : [], history: [],
        items: [], events: [], nodes: [], links: [], cards: [] }),
    });
  });
  await page.goto(`${site.base}/jarvis_hud.html`);
  await page.waitForSelector("#hud-layout-badge", { timeout: 20000 });
  return { page, problems };
}

/** Switch the page to a layout the way the shell bootstrap does. */
async function wear(page, id) {
  const doc = L.presetLayout(id);
  await page.evaluate((layout) => {
    window.__jarvisHudLayout = layout;
    window.dispatchEvent(new CustomEvent("jarvis:hud-layout", { detail: layout }));
    window.dispatchEvent(new CustomEvent("jarvis:hud-shell", { detail: {
      shell_template: layout.shell_template, density: layout.density,
      default_stage_tab: layout.default_stage_tab, base_preset: layout.base_preset,
      name: layout.name } }));
  }, doc);
  await page.waitForTimeout(400);
}

/** The ids (or words) of the header bar's visible buttons. */
const headerButtons = (page) => page.evaluate(() => [...document.querySelectorAll(
  ".stage-bar button")].filter((node) => {
    const r = node.getBoundingClientRect();
    return r.width > 1 && r.height > 1 && getComputedStyle(node).visibility !== "hidden";
  }).map((node) => node.id || node.textContent.trim()));

const shown = (page, id) => page.evaluate((which) => {
  const node = document.getElementById(which);
  if (!node) return false;
  const r = node.getBoundingClientRect();
  const s = getComputedStyle(node);
  return s.display !== "none" && s.visibility !== "hidden" && r.width > 1 && r.height > 1
    && r.right > 1 && r.x < innerWidth - 1;
}, id);

const { page, problems } = await openPage();
await wear(page, "onebox");

await check("only Stop and Everything are in the header, and the ask box is there", async () => {
  assert.equal(await page.evaluate(
    () => document.documentElement.getAttribute("data-hud-preset")), "onebox");
  const buttons = await headerButtons(page);
  assert.deepEqual([...buttons].sort(), ["hud-onebox-door", "hud-stop"],
    `the header shows ${JSON.stringify(buttons)}`);
  for (const id of ["input", "send", "mic"]) {
    assert.equal(await shown(page, id), true, `#${id} is not on screen`);
  }
  assert.equal(await shown(page, "rail-right"), false, "the right rail is on screen");
  assert.equal(await shown(page, "rail-left"), false, "the left rail is on screen");
});

await check("a waiting approval is still on screen", async () => {
  await page.waitForSelector("#approvals .appr", { timeout: 10000 });
  assert.equal(await page.locator("#approvals .appr").first().isVisible(), true,
    "One box hid a card that is waiting for the owner");
});

const menuRows = () => page.evaluate(() => [...document.querySelectorAll(
  "#hud-onebox-menu [role='menuitem']")].map((node) => node.textContent.trim()));
const menuOpen = () => page.evaluate(
  () => !document.getElementById("hud-onebox-menu").hidden);

await check("Everything opens by click, offers the way on, and Escape closes it", async () => {
  await page.click("#hud-onebox-door");
  assert.equal(await menuOpen(), true, "the click did not open the menu");
  const rows = await menuRows();
  for (const want of ["Talk", "Waiting for you", "Reminders", "Speed and system health",
    "AI mode and personality", "Switch to Tidy dashboard", "Edit this screen"]) {
    assert.ok(rows.includes(want), `the menu has no "${want}" row: ${JSON.stringify(rows)}`);
  }
  // A browser tab has no desktop shell, so no row that needs one is offered:
  // the Brain window and the Settings gear exist only in the app.
  for (const shellOnly of ["Brain window", "Settings"]) {
    assert.equal(rows.includes(shellOnly), false,
      `a browser page offers "${shellOnly}", which only the desktop app has`);
  }
  await page.keyboard.press("Escape");
  assert.equal(await menuOpen(), false, "Escape did not close the menu");
  assert.equal(await page.evaluate(() => document.activeElement.id), "hud-onebox-door",
    "focus did not go back to the button");
});

await check("Ctrl+K opens and closes it, and the arrows move", async () => {
  await page.keyboard.press("Control+k");
  assert.equal(await menuOpen(), true, "Ctrl+K did not open the menu");
  const first = await page.evaluate(() => document.activeElement.textContent.trim());
  await page.keyboard.press("ArrowDown");
  const second = await page.evaluate(() => document.activeElement.textContent.trim());
  assert.notEqual(first, second, "ArrowDown did not move");
  await page.keyboard.press("Control+k");
  assert.equal(await menuOpen(), false, "Ctrl+K did not close the menu");
});

await check("a side card's row opens its drawer", async () => {
  await page.click("#hud-onebox-door");
  await page.getByRole("menuitem", { name: "Reminders", exact: true }).click();
  await page.waitForTimeout(500);
  assert.equal(await menuOpen(), false, "the menu stayed open");
  assert.equal(await shown(page, "rail-right"), true, "the drawer did not open");
  await page.keyboard.press("Escape");
  await page.waitForTimeout(400);
  assert.equal(await shown(page, "rail-right"), false, "Escape did not close the drawer");
});

await check("Past conversations opens the History panel", async () => {
  await page.click("#hud-onebox-door");
  await page.getByRole("menuitem", { name: "Past conversations" }).click();
  await page.waitForFunction(
    () => window.hudHistory && window.hudHistory.isOpen(), null, { timeout: 5000 });
  await page.keyboard.press("Escape");
  await page.waitForFunction(() => !window.hudHistory.isOpen(), null, { timeout: 5000 });
});

await check("AI Mode and personality opens the one Presets menu", async () => {
  await page.click("#hud-onebox-door");
  await page.getByRole("menuitem", { name: "AI Mode and personality" }).click();
  await page.waitForSelector("#hud-presets-menu:not([hidden])", { timeout: 5000 });
  await page.keyboard.press("Escape");
  await page.waitForSelector("#hud-presets-menu", { state: "hidden", timeout: 5000 });
});

await check("editing the layout puts the full header back", async () => {
  await page.click("#hud-onebox-door");
  await page.getByRole("menuitem", { name: "Edit this screen" }).click();
  await page.waitForFunction(
    () => document.body.getAttribute("data-hud-edit") === "on", null, { timeout: 5000 });
  await page.waitForTimeout(300);
  assert.equal(await shown(page, "hud-onebox-door"), false,
    "the Everything button stayed while editing");
  assert.equal(await shown(page, "hud-edit-done"), true,
    "there is no button to finish editing");
  assert.equal(await shown(page, "hud-edit-toggle"), false,
    "a second Done button is drawn beside the ribbon's own");
  await page.keyboard.press("Control+k");
  assert.equal(await menuOpen(), false, "Ctrl+K opened the menu while editing");
  // Nothing floats over the editing ribbon. The header of this shell is a
  // floating pill; while it stayed floating it covered "Layouts" wherever the
  // fonts were a little wider (seen on CI, 2026-11-30).
  for (const size of [{ width: 960, height: 640 }, { width: 1920, height: 1080 },
    { width: 1280, height: 820 }]) {
    await page.setViewportSize(size);
    await page.waitForTimeout(300);
    const covered = await page.evaluate(() => [...document.querySelectorAll(
      "#hud-edit-bar button")].filter((node) => {
        const r = node.getBoundingClientRect();
        if (r.width <= 1 || r.height <= 1) return false;
        return [0.1, 0.5, 0.9].some((x) => [0.2, 0.8].some((y) => {
          const hit = document.elementFromPoint(r.x + r.width * x, r.y + r.height * y);
          return hit !== node && !node.contains(hit);
        }));
      }).map((node) => node.id || node.textContent.trim()));
    assert.deepEqual(covered, [],
      `at ${size.width}x${size.height} something covers ${JSON.stringify(covered)}`);
  }
  // The way OUT of One box: the other layouts live here now.
  await page.click("#hud-edit-switch-preset");
  assert.equal(await page.getByRole("button", { name: "Use the layout Just Talk" })
    .isVisible(), true, "Edit this layout offers no way to switch layouts");
  await page.click("#hud-edit-done");
  await page.waitForFunction(
    () => document.body.getAttribute("data-hud-edit") !== "on", null, { timeout: 5000 });
  await page.waitForTimeout(400);
});

await check("another layout has no Everything button and ignores Ctrl+K", async () => {
  await wear(page, "cockpit");
  assert.equal(await shown(page, "hud-onebox-door"), false,
    "Just Talk shows the One box button");
  await page.keyboard.press("Control+k");
  assert.equal(await menuOpen(), false, "Ctrl+K opened One box's menu in Just Talk");
});

await check("the page raised no errors", async () => {
  assert.deepEqual(problems, []);
});

await browser.close();
await site.close();
console.log(`\n${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
