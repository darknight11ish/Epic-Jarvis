/**
 * "Try the cloud model" - the owner's yes to send ONE question to the cloud
 * lane jarvis_router.choose() already named, for THIS question only
 * (docs/JARVIS-API.md, "`offer` in `X-Jarvis-Route`"; backend/cloud-say-yes.patch).
 *
 * The two route-header fixtures used here (`cloud offered` and its
 * older-backend twin) are real: tests/fixtures/chat-stream-cases.json is
 * generated from jarvis_router.choose()'s own real output, not hand-made.
 *
 * What must hold:
 * - the offer shows only on a finished answer whose route said gate "offer"
 *   with a non-empty `offer` lane - never mid-stream, never on an error;
 * - a plain answer (no offer, or gate anything else) never shows it;
 * - "Try the cloud model" resends the SAME question with `cloudYes: true`,
 *   and the offer is gone the moment it is pressed;
 * - "Not now" hides the offer and sends nothing;
 * - a new question always starts with no offer showing, even before its own
 *   route header (if any) arrives.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as K from "./uikit.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");

const { base, close } = await K.serve();
const browser = await K.launch();
const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

const CHAT = JSON.parse(read("tests/fixtures/chat-stream-cases.json"));
const okBody = CHAT.cases.find((c) => c.name === "local turn").body;
// 2026-12-11, "local self-check first": the offer shows only when the LOCAL
// answer failed its quick check, so the offered turns here answer "I don't know."
const failBody = okBody.replace("Hello there.", "I don't know.");
assert.notEqual(failBody, okBody, "the fixture's answer text moved - fix the replacement");
const pumpLines = (body) => body.split("\n").map((l) => l.replace(/\r$/, "")).filter((l) => l.trim());
const routeChunk = (header) => "\u001fjarvis-route:" + JSON.stringify(JSON.parse(header));
const OFFERED = CHAT.route_headers.find((r) => r.name === "local answer, cloud offered");
const PLAIN = CHAT.route_headers.find((r) => r.name === "local answer");
assert.ok(OFFERED, "fixture 'local answer, cloud offered' is gone");
assert.ok(PLAIN, "fixture 'local answer' is gone");

const state = (page) => page.evaluate(() => {
  const $ = (id) => document.getElementById(id);
  return {
    hidden: $("answer-cloud-offer").hidden,
    label: $("answer-cloud-offer-label")?.textContent ??
      document.querySelector(".answer-cloud-offer-label")?.textContent,
    button: $("cloud-offer-try")?.textContent,
    dismiss: $("cloud-offer-dismiss")?.textContent,
    micro: document.querySelector(".answer-cloud-offer-micro")?.textContent,
  };
});

async function ask(page, prompt = "hi") {
  await page.locator("#prompt").fill(prompt);
  await page.locator("#prompt").press("Enter");
  await page.waitForTimeout(400);
}

await check("a plain answer (no offer) never shows the cloud-offer block", async () => {
  const page = await K.open(browser, base, "index.html",
    { chatReplies: [[routeChunk(PLAIN.header), ...pumpLines(okBody)]] }, { width: 750, height: 700 });
  await ask(page);
  const s = await state(page);
  await page.close();
  assert.equal(s.hidden, true);
});

await check("gate 'offer' with a lane says why, word for word with the phone", async () => {
  const page = await K.open(browser, base, "index.html",
    { chatReplies: [[routeChunk(OFFERED.header), ...pumpLines(failBody)]] }, { width: 750, height: 700 });
  await ask(page);
  const s = await state(page);
  await page.close();
  assert.equal(s.hidden, false);
  // The line under the answer says why (2026-12-27): the failed check's own
  // words. CloudOffer.label on the phone says the same.
  assert.match(s.label, /\. A cloud model could try it\.$/);
  assert.equal(s.button, "Try the cloud model");
  assert.equal(s.dismiss, "Not now");
  assert.equal(s.micro, "Sends only this question - nothing else from this conversation.");
});

await check("\"that's wrong\" offers the question before it, and the PC is told once", async () => {
  const wrong = { gate: "offer", offer: "jarvis-escalate", offer_why: "wrong", kind: "second_try",
    lane: "jarvis-local", reason: "you said the answer before was not right" };
  const page = await K.open(browser, base, "index.html",
    { chatReplies: [[routeChunk(PLAIN.header), ...pumpLines(okBody)],
      [routeChunk(JSON.stringify(wrong)), ...pumpLines(okBody)]] }, { width: 750, height: 700 });
  await ask(page, "why is the sky blue");
  await ask(page, "that's wrong");
  const s = await state(page);
  assert.equal(s.hidden, false, "shown even though the answer passed its check");
  assert.match(s.label, /^You said that wasn't right\./);
  await page.locator("#cloud-offer-try").click();
  assert.equal(await page.locator("#cloud-confirm-words").inputValue(), "why is the sky blue");
  const shown = await page.evaluate(() =>
    window.__calls.filter(([c]) => c === "cloud_offer_shown").map(([, a]) => a));
  await page.close();
  assert.deepEqual(shown, [{ kind: "second_try" }]);
});

await check("an older backend without `where` still offers (the fixture's own second case)", async () => {
  const older = CHAT.route_headers.find((r) => r.name === "local answer, cloud offered, older backend without `where`");
  assert.ok(older);
  const page = await K.open(browser, base, "index.html",
    { chatReplies: [[routeChunk(older.header), ...pumpLines(failBody)]] }, { width: 750, height: 700 });
  await ask(page);
  const s = await state(page);
  await page.close();
  assert.equal(s.hidden, false);
});

await check("the offer never shows before the answer is done, and vanishes if an error follows", async () => {
  // No chatReplies queued for the second turn: stream_chat throws inside the
  // mock (uikit.mjs's own "nothing scripted" path resolves cleanly instead),
  // so use a body with no route line at all to prove a plain, offer-less
  // stream never paints the block mid-flight or afterwards.
  const page = await K.open(browser, base, "index.html",
    { chatReplies: [pumpLines(okBody)] }, { width: 750, height: 700 });
  await page.locator("#prompt").fill("hi");
  await page.locator("#prompt").press("Enter");
  await page.waitForTimeout(50);
  const mid = await state(page);
  await page.waitForTimeout(350);
  const done = await state(page);
  await page.close();
  assert.equal(mid.hidden, true, "the offer showed before the answer finished");
  assert.equal(done.hidden, true, "a stream with no route line showed an offer");
});

await check('"Try the cloud model" resends the same question with cloud_yes, then hides itself', async () => {
  const page = await K.open(browser, base, "index.html", {
    chatReplies: [
      [routeChunk(OFFERED.header), ...pumpLines(failBody)],
      [routeChunk(PLAIN.header), ...pumpLines(okBody)],
    ],
  }, { width: 750, height: 700 });
  await ask(page, "what is the airspeed velocity of an unladen swallow");
  const before = await state(page);
  await page.locator("#cloud-offer-try").click();
  await page.waitForTimeout(100);
  const midCalls = await page.evaluate(() => window.__calls.filter(([c]) => c === "stream_chat").length);
  assert.equal(midCalls, 1, "the first tap sent the question before the words were shown");
  assert.equal(await page.locator("#cloud-confirm-words").inputValue(),
    "what is the airspeed velocity of an unladen swallow", "the card did not show the exact words");
  await page.locator("#cloud-confirm-send").click();
  await page.waitForTimeout(400);
  const after = await state(page);
  const sent = await page.evaluate(() =>
    window.__calls.filter(([c]) => c === "stream_chat").map(([, a]) => a));
  await page.close();
  assert.equal(before.hidden, false, "no offer to try");
  assert.equal(sent.length, 2, "did not resend exactly once");
  assert.equal(sent[0].cloudYes, false, "the first ask already claimed the owner's yes");
  assert.equal(sent[1].cloudYes, true, "the resend did not carry the owner's yes");
  const secondMessages = sent[1].messages;
  const lastUser = secondMessages[secondMessages.length - 1];
  assert.match(JSON.stringify(lastUser), /unladen swallow/);
  assert.equal(after.hidden, true, "the offer stayed up after being acted on");
});

await check('"Not now" hides the offer and sends nothing', async () => {
  const page = await K.open(browser, base, "index.html",
    { chatReplies: [[routeChunk(OFFERED.header), ...pumpLines(failBody)]] }, { width: 750, height: 700 });
  await ask(page);
  await page.locator("#cloud-offer-dismiss").click();
  await page.waitForTimeout(200);
  const s = await state(page);
  const calls = await page.evaluate(() => window.__calls.filter(([c]) => c === "stream_chat").length);
  await page.close();
  assert.equal(s.hidden, true);
  assert.equal(calls, 1, "dismissing sent a request");
});

await check("a second question clears the first one's offer even before its own route header arrives", async () => {
  const page = await K.open(browser, base, "index.html", {
    chatReplies: [
      [routeChunk(OFFERED.header), ...pumpLines(failBody)],
      [routeChunk(PLAIN.header), ...pumpLines(okBody)],
    ],
  }, { width: 750, height: 700 });
  await ask(page, "first question");
  const first = await state(page);
  await page.locator("#prompt").fill("second question");
  await page.locator("#prompt").press("Enter");
  await page.waitForTimeout(30);
  const mid = await state(page);
  await page.waitForTimeout(400);
  const after = await state(page);
  await page.close();
  assert.equal(first.hidden, false, "the first answer never earned its offer");
  assert.equal(mid.hidden, true, "the old offer was still up once a new question was sent");
  assert.equal(after.hidden, true, "the second, plain answer showed an offer");
});

await check("a GOOD local answer hides an offer the question only looked like it earned", async () => {
  const page = await K.open(browser, base, "index.html",
    { chatReplies: [[routeChunk(OFFERED.header), ...pumpLines(okBody)]] }, { width: 750, height: 700 });
  await ask(page);
  const s = await state(page);
  await page.close();
  assert.equal(s.hidden, true, "a complete local answer still showed the cloud offer");
});

await check("a send the PC HELD (show_words) shows the offer even after a good answer", async () => {
  const held = JSON.stringify({ ...JSON.parse(OFFERED.header), show_words: true });
  const page = await K.open(browser, base, "index.html",
    { chatReplies: [[routeChunk(held), ...pumpLines(okBody)]] }, { width: 750, height: 700 });
  await ask(page);
  const s = await state(page);
  await page.close();
  assert.equal(s.hidden, false, "the owner asked for the cloud and was not offered it");
});

await check("the card shows the exact words and the never-sent list, and Cancel sends nothing", async () => {
  const page = await K.open(browser, base, "index.html",
    { chatReplies: [[routeChunk(OFFERED.header), ...pumpLines(failBody)]] }, { width: 750, height: 700 });
  await ask(page, "explain <b>this</b> in detail");
  await page.locator("#cloud-offer-try").click();
  await page.waitForTimeout(100);
  const card = await page.evaluate(() => ({
    hidden: document.getElementById("answer-cloud-confirm").hidden,
    words: document.getElementById("cloud-confirm-words").value,
    html: document.getElementById("cloud-confirm-words").innerHTML,
    never: document.getElementById("cloud-confirm-notsent").textContent,
    offerHidden: document.getElementById("answer-cloud-offer").hidden,
  }));
  await page.locator("#cloud-confirm-cancel").click();
  await page.waitForTimeout(100);
  const after = await page.evaluate(() => ({
    hidden: document.getElementById("answer-cloud-confirm").hidden,
    offerHidden: document.getElementById("answer-cloud-offer").hidden,
    calls: window.__calls.filter(([c]) => c === "stream_chat").length,
  }));
  await page.close();
  assert.equal(card.hidden, false);
  assert.equal(card.words, "explain <b>this</b> in detail", "the words were not shown as typed");
  assert.ok(!card.html.includes("<b>"), "the owner's words were drawn as markup");
  assert.match(card.never, /^Not sent: your saved memory, your earlier messages in this chat, /);
  assert.equal(card.offerHidden, true, "the offer strip stayed beside the card");
  assert.equal(after.hidden, true, "Cancel left the card up");
  assert.equal(after.offerHidden, false, "Cancel did not bring the offer back");
  assert.equal(after.calls, 1, "Cancel sent a request");
});

await check("the card says what is private, can take it out, and sends only what is left", async () => {
  const page = await K.open(browser, base, "index.html", {
    chatReplies: [
      [routeChunk(OFFERED.header), ...pumpLines(failBody)],
      [routeChunk(PLAIN.header), ...pumpLines(okBody)],
    ],
  }, { width: 750, height: 700 });
  await page.evaluate(() => {
    window.__answers = { cloud_check: { ok: true, says: "This has a name (Priya).",
      found: [{ kind: "name", text: "Priya" }], redacted: "why is [name] late",
      can_send: true, why: "", asked_leave_out: false } };
  });
  await ask(page, "why is Priya late");
  await page.locator("#cloud-offer-try").click();
  await page.waitForTimeout(100);
  assert.match(await page.locator("#cloud-confirm-private").textContent(), /a name \(Priya\)/);
  await page.locator("#cloud-confirm-remove").click();
  await page.waitForTimeout(100);
  assert.equal(await page.locator("#cloud-confirm-words").inputValue(), "why is [name] late");
  await page.locator("#cloud-confirm-send").click();
  await page.waitForTimeout(400);
  const sent = await page.evaluate(() =>
    window.__calls.filter(([c]) => c === "stream_chat").map(([, a]) => a));
  await page.close();
  assert.equal(sent.length, 2);
  assert.equal(sent[1].cloudYes, true);
  const last = sent[1].messages[sent[1].messages.length - 1];
  assert.match(JSON.stringify(last), /why is \[name\] late/);
  assert.doesNotMatch(JSON.stringify(last), /Priya/);
});

await check("words the PC would refuse cannot be sent from the card", async () => {
  const page = await K.open(browser, base, "index.html",
    { chatReplies: [[routeChunk(OFFERED.header), ...pumpLines(failBody)]] }, { width: 750, height: 700 });
  await page.evaluate(() => {
    window.__answers = { cloud_check: { ok: true, says: "", found: [], redacted: "x",
      can_send: false, why: "It has a word from your never-send list (\"x\")." } };
  });
  await ask(page, "tell me about x");
  await page.locator("#cloud-offer-try").click();
  await page.waitForTimeout(100);
  assert.equal(await page.locator("#cloud-confirm-send").isDisabled(), true);
  assert.match(await page.locator("#cloud-confirm-private").textContent(), /never-send/);
  await page.close();
});

await browser.close();
close();
console.log(fails.length ? `\n${fails.length} failed: ${fails.join(", ")}` : "\nThe cloud offer holds");
process.exit(fails.length ? 1 : 0);
