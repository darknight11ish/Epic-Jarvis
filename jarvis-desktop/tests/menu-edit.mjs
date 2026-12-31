// Edit mode: pin to the top, hide, "Hidden (n)" brings it back; essential
// cards get no buttons (menu-edit.js).
import assert from "node:assert/strict";
import * as K from "./uikit.mjs";

const { base, close } = await K.serve();
const browser = await K.launch();
const state = { pending: [], attention: K.ATTENTION_CLEAR, settingsGroup: "Start and devices" };

const page = await K.open(browser, base, "settings.html", state, { width: 1100, height: 800 });
await page.waitForTimeout(800);
const edit = page.locator(".menu-edit-toggle");
const panel = page.locator("#menu-edit-panel");
assert.equal(await panel.isVisible(), false);
await edit.click();
assert.equal(await panel.isVisible(), true);
assert.equal(await page.locator("#connection .menu-edit-tools").count(), 0, "essential: no buttons");
assert.equal(await page.locator("#security .menu-edit-tools").count(), 0, "safety: no buttons");

// Pin a card from another group: it comes to the top and shows on this page.
await page.locator(".settings-rail").getByRole("button", { name: "Show all" }).click();
await page.getByRole("button", { name: "Pin Voice", exact: true }).click();
await page.getByRole("button", { name: "Start and devices", exact: true }).click();
assert.equal(await page.locator("#voice").isVisible(), true, "pinned shows on every page");
const first = () => page.evaluate(() =>
  document.getElementById("menu-edit-panel").nextElementSibling.id);
assert.equal(await first(), "voice", "pinned is at the top");

// Hide it: unpinned, gone, listed under Hidden (1), and Show brings it back.
await page.locator("#voice").getByRole("button", { name: "Hide Voice", exact: true }).click();
assert.equal(await page.locator("#voice").isVisible(), false);
assert.equal(await panel.getByText("Hidden (1)").count(), 1);
assert.equal(await page.locator("[data-pinned]").count(), 0);
await panel.getByRole("button", { name: "Show Voice", exact: true }).click();
assert.equal(await panel.getByText("Hidden (0)").count(), 1);
await page.getByRole("button", { name: "Talk and voice", exact: true }).click();
assert.equal(await page.locator("#voice").isVisible(), true, "back in its own group");
await edit.click();
assert.equal(await page.locator(".menu-edit-tools").count(), 0, "Done removes the buttons");
assert.deepEqual(page.__errors, []);

const brain = await K.open(browser, base, "brain.html", state, { width: 1200, height: 800 });
await brain.waitForTimeout(800);
await brain.locator(".menu-edit-toggle").click();
assert.ok(await brain.locator(".menu-edit-tools").count() > 0, "Brain cards have buttons");
assert.deepEqual(brain.__errors, []);

await browser.close();
close();
console.log("menu edit: ok");
