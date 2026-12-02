/**
 * hud-answer-format.mjs - a finished answer on the main screen is drawn by
 * markdown.js (2026-12-01, the owner's PC: a repository list showed as raw
 * "* `darknight11ish/...`"), safely, and only Atlas's own answers are.
 */
import assert from "node:assert/strict";
import { launch, serve } from "./uikit.mjs";

let passed = 0;
let failed = 0;
async function check(name, fn) {
  try { await fn(); passed += 1; console.log(`ok    ${name}`); }
  catch (error) { failed += 1; console.log(`FAIL  ${name}\n      ${error.message}`); }
}

const browser = await launch();
const site = await serve();
try {
  const page = await browser.newPage();
  await page.route("**/api/**", (r) => r.fulfill({ status: 200,
    headers: { "Content-Type": "application/json" }, body: "{}" }));
  await page.goto(`${site.base}/jarvis_hud.html`);
  await page.waitForFunction(() => typeof addMessage === "function", null, { timeout: 20000 });
  const out = await page.evaluate(async () => {
    const b = addMessage("jarvis",
      "Your repos:\n\n* `darknight11ish/Epic-Jarvis`\n* **bold** <img src=x onerror=alert(1)>");
    await new Promise((r) => setTimeout(r, 800));
    const u = addMessage("user", "* not formatted");
    return { html: b.innerHTML, md: b.classList.contains("md"), text: b.textContent,
             user: u.innerHTML, imgs: document.querySelectorAll(".msg img").length };
  });
  await check("an answer's list, code and bold are drawn, not shown as symbols", () => {
    assert.ok(out.md, "the answer is marked formatted");
    assert.match(out.html, /<ul><li><code>darknight11ish\/Epic-Jarvis<\/code><\/li>/);
    assert.match(out.html, /<strong>bold<\/strong>/);
  });
  await check("model text never becomes page markup (the planted <img> stays text)", () => {
    assert.equal(out.imgs, 0);
    assert.match(out.text, /<img src=x onerror=alert\(1\)>/);
  });
  await check("the owner's own message is never reformatted", () => {
    assert.equal(out.user, "* not formatted");
  });
} finally {
  await browser.close();
  await site.close();
}
console.log(`\n${passed} passed, 0 skipped, ${failed} failed`);
process.exit(failed ? 1 : 0);
