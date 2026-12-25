/**
 * The card "When Atlas speaks up" draws under an answer (src/offers.js, wired
 * in src/main.js, 2026-12-24), in the real page: it asks once after an answer,
 * shows one thing, and a button sends its words as a typed message. The rules
 * without a browser are in offers.mjs.
 */
import assert from "node:assert/strict";
import * as K from "./uikit.mjs";

const { base, close } = await K.serve();
const browser = await K.launch();
const answer = ['data: {"choices":[{"delta":{"content":"It is 72 and clear."}}]}', "data: [DONE]"];
const OFFER = { id: "movement", kind: "feature_question",
  text: "The face moves more freely now. Do you like it?", say: "x",
  buttons: [{ label: "Keep it", send: "Keep it" }, { label: "A bit gentler", send: "Make the face move gently" },
    { label: "Turn it off", send: "Keep the animal still" }] };

try {
  const page = await K.open(browser, base, "index.html", { chatReplies: [answer, answer, answer] }, { width: 750, height: 760 });
  await page.evaluate((offer) => {
    window.__pauses = [];
    const was = window.__TAURI__.core.invoke;
    window.__TAURI__.core.invoke = (cmd, args) => {
      if (cmd !== "offers_pause") return was(cmd, args);
      window.__pauses.push(args);
      return Promise.resolve(offer);
    };
  }, OFFER);
  const card = page.locator("#atlas-offer");
  await page.locator("#prompt").fill("what's the weather");
  await page.locator("#prompt").press("Enter");
  await page.waitForTimeout(1500);
  assert.equal(await card.isVisible(), false, "it came at once, not at a pause");
  await card.waitFor({ state: "visible", timeout: 15000 });
  assert.equal(await page.locator("#atlas-offer-line").textContent(), OFFER.text);
  assert.deepEqual(await card.locator("button").allTextContents(), OFFER.buttons.map((b) => b.label));
  const [asked, ...more] = await page.evaluate(() => window.__pauses);
  assert.equal(more.length, 0, "it asked twice");
  assert.ok(asked.conversation && asked.live === false && Array.isArray(asked.on), JSON.stringify(asked));
  assert.ok(!JSON.stringify(asked).includes("weather"), "the chat's words went with it");
  if (process.env.SHOT) await page.screenshot({ path: process.env.SHOT });
  console.log("ok    one quiet card a few seconds after an answer, and nothing of the chat goes with the question");

  await card.locator("button").nth(1).click();
  assert.equal(await card.isVisible(), false);
  await page.waitForTimeout(400);
  const sent = await page.evaluate(() =>
    window.__calls.filter(([c]) => c === "stream_chat").map(([, a]) => a.messages.at(-1)));
  assert.equal(sent.length, 2, "a button sends exactly one message");
  assert.equal(sent[1].content, "Make the face move gently");
  assert.equal(sent[1].provenance, "typed");
  console.log("ok    a button sends its words as typed, and the card goes");

  await page.locator("#prompt").fill("half a tho");
  await page.waitForTimeout(8000);
  assert.equal((await page.evaluate(() => window.__pauses)).length, 1, "it interrupted someone typing");
  console.log("ok    it never asks while the owner is typing");
} finally {
  await browser.close();
  await close();
}
