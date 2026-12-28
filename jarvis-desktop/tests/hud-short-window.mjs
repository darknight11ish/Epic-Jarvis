/**
 * A short window keeps the chat box on screen (field test E17, 2026-12-07:
 * "at 1280 by 720 the chat box sat below the bottom edge and could not be
 * scrolled to").
 *
 *   node tests/hud-short-window.mjs
 *
 * WHAT IS PROVEN: in the real page, at the window sizes a PC really gives the
 * app once Windows display scaling and the title bar are taken off (1280 by
 * 720, 1024 by 576, 1100 by 600, 853 by 480), the ask box (`#input`) and the
 * whole composer sit inside the window, and the conversation log keeps room
 * to show something. NOT proven: any other layout than the default
 * three-column one, or a real Windows window.
 */
import assert from "node:assert/strict";
import { launch, serve } from "./uikit.mjs";

const SIZES = [[1280, 720], [1024, 576], [1100, 600], [853, 480]];
const browser = await launch();
const site = await serve();
let failed = 0;
try {
  for (const [width, height] of SIZES) {
    const page = await browser.newPage({ viewport: { width, height } });
    await page.route("**/api/**", (route) => route.fulfill({
      status: 200, headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ok: true, presets: [], pending: [], history: [], items: [] }),
    }));
    await page.goto(`${site.base}/jarvis_hud.html`);
    await page.waitForSelector("#input", { timeout: 20000 });
    await page.waitForTimeout(800);
    const box = await page.evaluate(() => {
      const rect = (selector) => {
        const r = document.querySelector(selector).getBoundingClientRect();
        return { top: r.top, bottom: r.bottom, height: r.height };
      };
      return { window: innerHeight, input: rect("#input"), composer: rect(".composer"), log: rect("#log") };
    });
    try {
      assert.ok(box.input.bottom <= box.window, `the ask box ends at ${box.input.bottom}, below the ${box.window}px window`);
      assert.ok(box.composer.bottom <= box.window, `the composer ends at ${box.composer.bottom}, below the ${box.window}px window`);
      assert.ok(box.log.height >= 40, `the log is only ${box.log.height}px tall`);
      console.log(`ok   ${width}x${height}: ask box ends at ${Math.round(box.input.bottom)}, log ${Math.round(box.log.height)}px`);
    } catch (error) {
      failed += 1;
      console.log(`FAIL ${width}x${height}: ${error.message}`);
    }
    // A tall waiting card must not push the ask box away or squeeze the reply
    // to nothing (field test, 2026-12-27). Only the two sizes checked by hand.
    if (width === 1280 || width === 1024) {
      const carded = await page.evaluate(() => {
        const a = document.getElementById("approvals");
        a.hidden = false;
        a.innerHTML = ('<div class="appr"><div class="det">' + "line<br>".repeat(14) + "</div></div>").repeat(3);
        const rect = (q) => document.querySelector(q).getBoundingClientRect();
        return { window: innerHeight, input: rect("#input").bottom, log: rect("#log").height };
      });
      try {
        assert.ok(carded.input <= carded.window, `with cards the ask box ends at ${carded.input}`);
        assert.ok(carded.log >= 40, `with cards the log is only ${carded.log}px tall`);
        console.log(`ok   ${width}x${height}: still on screen with three cards waiting`);
      } catch (error) {
        failed += 1;
        console.log(`FAIL ${width}x${height} with cards: ${error.message}`);
      }
    }
    await page.close();
  }
} finally {
  await browser.close();
  site.close?.();
}
process.exit(failed ? 1 : 0);
