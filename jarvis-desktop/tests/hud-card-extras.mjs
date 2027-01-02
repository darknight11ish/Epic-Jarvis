/**
 * hud-card-extras.mjs - the parts of the HUD window's card that the Atlas bar
 * and the phone already had (2027-01-01). Run in a real browser page.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { chromium } from "playwright";
import { costLine, hiddenLines } from "../src/hud-card-extras.js";

const src = (name) => readFileSync(new URL(`../src/${name}`, import.meta.url), "utf8");

assert.equal(costLine({}), "");
assert.equal(
  costLine({ cost: { estimate_usd: 0.003, monthly_usd: 1.14, cap_usd: 10 } }),
  "Est. $0.003 · Monthly cloud ledger: $1.14 / $10.00",
);
assert.equal(costLine({ cost: { why: "no ledger" } }), "No cost shown: no ledger");
assert.deepEqual(
  hiddenLines({ hidden_bytes: [{ label: "[hidden byte: U+202E]", position: 3 }], hidden_bytes_more: 2 }),
  ["[hidden byte: U+202E] at character 4", "and 2 more"],
);
assert.deepEqual(hiddenLines({ hidden_bytes: [] }), []);

// The desktop shell loads both files; the browser page names neither.
for (const name of ["hud-card-extras.js", "hud-card-extras.css"]) {
  assert.ok(readFileSync(new URL("../src-tauri/src/hud_bootstrap.js", import.meta.url), "utf8").includes(name));
  assert.ok(!src("jarvis_hud.html").includes(`"${name}"`));
}

const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  await page.route("http://hud.test/**", (route) => {
    const name = new URL(route.request().url()).pathname.slice(1);
    if (!name) {
      return route.fulfill({
        contentType: "text/html",
        body: `<!doctype html><div id="approvals"><div class="appr" data-id="7">
          <div class="det">send it</div><div class="left"></div>
          <div class="btns"><button class="no">Deny</button><button class="yes">Approve</button></div>
          </div></div>`,
      });
    }
    return route.fulfill({ contentType: "text/javascript", body: src(name) });
  });
  await page.goto("http://hud.test/");
  await page.evaluate(async () => {
    window.sent = [];
    window.__TAURI__ = { core: { invoke: async (command, args) => {
      window.sent.push([command, args]);
      return command === "form_review_picture" ? { ok: false } : {};
    } } };
    await import("/hud-card-extras.js");
    const row = {
      id: "7",
      notice: { weight: "heavy" },
      detail: JSON.stringify({ picture: "fr_1" }),
      cost: { why: "no ledger" },
      hidden_bytes: [{ label: "[hidden byte: U+200B]", position: 0 }],
    };
    const box = document.getElementById("approvals");
    window.__hudCardExtras.paint(box, [row]);
    window.__hudCardExtras.paint(box, [row]);
  });
  assert.equal(await page.locator(".appr-warning").count(), 1);
  assert.equal(await page.locator(".appr-cost").count(), 1);
  assert.equal(await page.locator(".yes").isDisabled(), true, "a heavy card waits");
  assert.equal(await page.locator(".no").isDisabled(), false, "Deny is never held");
  await page.waitForFunction(() => !document.querySelector(".yes").disabled, null, { timeout: 5000 });
  await page.fill(".appr-note input", "ask Sam first");
  await page.click(".appr-note-send");
  assert.deepEqual(
    await page.evaluate(() => window.sent.map(([c]) => c)),
    ["form_review_picture", "amend_approval"],
  );
} finally {
  await browser.close();
}
console.log("all hud-card-extras checks passed");
