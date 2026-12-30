/** slash-commands.mjs - "/" in the ask box lists shortcuts.  node tests/slash-commands.mjs */
import assert from "node:assert/strict";
import { SLASH_COMMANDS, slashMatches } from "../src/slash-commands.js";

assert.equal(slashMatches("/").length, SLASH_COMMANDS.length);
assert.equal(slashMatches("/")[0].command, "/find");
assert.deepEqual(slashMatches("/rem").map((c) => c.command), ["/remind", "/reminders"]);
for (const plain of ["", "hello", "1/2", "/remind me", "/etc/hosts", " /"]) {
  assert.deepEqual(slashMatches(plain), [], `"${plain}" opened the list`);
}
console.log("ok    what opens the list");

await import("playwright");
const K = await import("./uikit.mjs");
const { base, close } = await K.serve();
const browser = await K.launch();
try {
  const page = await K.open(browser, base, "index.html",
    { pending: [], attention: K.ATTENTION_CLEAR }, { width: 750, height: 800 });
  const box = () => page.evaluate(() => ({
    value: document.getElementById("prompt").value,
    menu: !document.getElementById("slash-menu").hidden,
    finder: !document.getElementById("palette").hidden,
    rows: document.querySelectorAll("#slash-menu li").length,
  }));
  await page.locator("#prompt").focus();
  await page.keyboard.type("/");
  assert.deepEqual(await box(), { value: "/", menu: true, finder: false, rows: SLASH_COMMANDS.length });
  await page.keyboard.type("tim");
  await page.keyboard.press("Enter");
  assert.deepEqual(await box(), { value: "set a timer for ", menu: false, finder: false, rows: 0 });
  console.log("ok    Enter fills the box and sends nothing");

  await page.locator("#prompt").fill("");
  await page.keyboard.type("/");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Tab");
  assert.equal((await box()).value, "remind me to ");
  console.log("ok    arrows and Tab pick");

  await page.locator("#prompt").fill("");
  await page.keyboard.type("/");
  await page.keyboard.press("Escape");
  assert.deepEqual(await box(), { value: "/", menu: false, finder: false, rows: 0 });
  console.log("ok    Escape closes only the list");

  await page.locator("#prompt").fill("");
  await page.keyboard.type("/al");
  await page.locator("#slash-menu li").first().click();
  assert.equal((await box()).value, "set an alarm for ");
  console.log("ok    a click picks");

  if (process.env.SHOT) {
    await page.locator("#prompt").fill("");
    await page.keyboard.type("/");
    await page.screenshot({ path: process.env.SHOT });
  }
  assert.deepEqual(page.__errors, []);
  await page.close();
} finally {
  await browser.close();
  close();
}
