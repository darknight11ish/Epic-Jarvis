/**
 * "More settings": the everyday settings show first, the rest are one tap away,
 * search still finds everything, and going to a hidden card opens the rest.
 */
import assert from "node:assert/strict";
import * as K from "./uikit.mjs";

const { base, close } = await K.serve();
const browser = await K.launch();
const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};
const open = (file = "settings.html") =>
  K.open(browser, base, file, { short: true }, { width: 760, height: 1400 });
const shown = (page, id) => page.locator(`#${id}`).isVisible();

await check("everyday cards show first and the rest wait behind the button", async () => {
  const page = await open();
  assert.equal(await shown(page, "voice"), true);
  assert.equal(await shown(page, "limits"), false);
  assert.equal(await page.locator('#settings-jump a[href="#limits"]').isVisible(), false);
  await page.locator("#settings-more").click();
  assert.equal(await shown(page, "limits"), true);
  await page.locator("#settings-more").click();
  assert.equal(await shown(page, "limits"), false);
  await page.close();
});

await check("every id on the list is a card on the page", async () => {
  const page = await open();
  const missing = await page.evaluate(async () => {
    const m = await import("./settings-more.js");
    return m.ADVANCED.filter((id) => !document.getElementById(id));
  });
  await page.close();
  assert.deepEqual(missing, []);
});

await check("search finds a setting that is behind the button", async () => {
  const page = await open();
  await page.locator("#settings-search-input").fill("limits");
  assert.equal(await shown(page, "limits"), true);
  await page.locator("#settings-search-input").fill("");
  assert.equal(await shown(page, "limits"), false);
  await page.close();
});

await check("asking for a hidden card opens the rest", async () => {
  const page = await open("settings.html#limits");
  assert.equal(await shown(page, "limits"), true);
  await page.close();
});

await browser.close();
await close();
if (fails.length) process.exit(1);
