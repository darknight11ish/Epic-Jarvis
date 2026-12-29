// Settings shows one group at a time, search still finds everything, and a
// jump opens the right group.
import assert from "node:assert/strict";
import * as K from "./uikit.mjs";

const { base, close } = await K.serve();
const browser = await K.launch();
const page = await K.open(browser, base, "settings.html",
  { pending: [], attention: K.ATTENTION_CLEAR, settingsGroup: "Start and devices" },
  { width: 1100, height: 800 });
await page.waitForTimeout(800);

const shown = (id) => page.locator(`#${id}`).isVisible();
assert.equal(await shown("connection"), true, "the first group is shown");
assert.equal(await shown("voice"), false, "another group is not");

await page.getByRole("button", { name: "Talk and voice", exact: true }).click();
assert.equal(await shown("voice"), true);
assert.equal(await shown("connection"), false);

await page.evaluate(() => { location.hash = "#backup"; });
await page.waitForTimeout(200);
assert.equal(await shown("backup"), true, "a jump opens its group");

await page.locator("#settings-search input").fill("Wi-Fi reconnect");
await page.waitForTimeout(300);
assert.equal(await shown("wifi-reconnect"), true, "search crosses groups");

await page.getByRole("button", { name: "Show all", exact: true }).click();
await page.waitForTimeout(200);
assert.equal(await shown("connection") && await shown("voice"), true, "show all is the long page");

assert.deepEqual(page.__errors, []);
await browser.close();
close();
console.log("settings groups: ok");
