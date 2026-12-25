/**
 * When Atlas speaks up by itself, on the desktop (src/offers.js, 2026-12-24):
 * the card waits for a pause, shows one thing or nothing, and its buttons only
 * type words. What is offered, and how often, is the PC's
 * (backend/test_offers.py).
 *
 * Run: node tests/offers.mjs
 */
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as O from "../src/offers.js";

const root = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const read = (p) => readFileSync(join(root, p), "utf8");
const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

/** Just enough of a page for one card. */
function el(tag = "div") {
  const e = { tag, hidden: true, textContent: "", children: [], on: {},
    replaceChildren(...c) { this.children = c; },
    addEventListener(t, f) { this.on[t] = f; } };
  e.ownerDocument = { createElement: (t) => el(t) };
  return e;
}
const OFFER = { id: "movement", kind: "feature_question", text: "The face moves more freely now. Do you like it?",
  say: "The face moves more freely now. Do you like it? Say keep it, gentler, or turn it off.",
  buttons: [{ label: "Keep it", send: "Keep it" }, { label: "Gentler", send: "Move gently" }] };

/** The card with a clock that only moves when told to. */
function rig({ offer = OFFER, now = {}, shown = true } = {}) {
  const box = el(), line = el(), row = el();
  const r = { box, line, row, asked: [], sent: [], said: [], timers: [],
    now: { conversation: "chat-one", live: false, talking: false, typing: false, busy: false, ...now } };
  r.card = O.createOffers({ box, line, row, shown: () => shown,
    ask: async (q) => { r.asked.push(q); if (offer instanceof Error) throw offer; return offer; },
    send: (w) => r.sent.push(w), speak: (w) => r.said.push(w), moment: () => ({ ...r.now }), looks: () => ["face"],
    timer: (f, ms) => { r.timers.push({ f, ms }); return r.timers.length; },
    clear: (id) => { if (id) r.timers[id - 1] = null; } });
  r.tick = async () => { const t = r.timers.at(-1); r.timers[r.timers.length - 1] = null; if (t) await t.f(); return t && t.ms; };
  return r;
}

await check("a few seconds after an answer it asks once, and draws the one thing", async () => {
  const r = rig();
  r.card.answered();
  assert.equal(r.asked.length, 0, "not at once");
  assert.equal(await r.tick(), O.PAUSE_MS);
  assert.deepEqual(r.asked, [{ conversation: "chat-one", live: false, on: ["face"], tipsOff: false }]);
  assert.equal(r.box.hidden, false);
  assert.equal(r.line.textContent, OFFER.text);
  assert.deepEqual(r.row.children.map((b) => b.textContent), ["Keep it", "Gentler"]);
  assert.deepEqual(r.said, [], "a typed chat stays silent");
});

await check("a button only types words into the chat, and the card goes", async () => {
  const r = rig();
  r.card.answered();
  await r.tick();
  r.row.children[1].on.click();
  assert.deepEqual(r.sent, ["Move gently"]);
  assert.equal(r.box.hidden, true);
});

await check("in Live it waits for the voice to end, then says it", async () => {
  const r = rig({ now: { live: true, talking: true } });
  r.card.answered();
  assert.equal(await r.tick(), O.LIVE_PAUSE_MS);
  assert.equal(r.asked.length, 0, "never over an answer");
  r.now.talking = false;
  assert.equal(await r.tick(), O.AGAIN_MS);
  assert.deepEqual(r.said, [OFFER.say]);
});

await check("it lets the moment go: typing, a new question, another chat, a waiting card", async () => {
  for (const now of [{ typing: true }, { busy: true }, { conversation: "chat-two" }]) {
    const r = rig();
    r.card.answered();
    Object.assign(r.now, now);
    await r.tick();
    assert.equal(r.asked.length, 0, JSON.stringify(now));
    assert.equal(r.box.hidden, true);
  }
  const r = rig();
  r.card.answered();
  r.card.hide();
  await r.tick();
  assert.equal(r.asked.length, 0, "they sent something");
  const priv = rig({ now: { conversation: "" } });
  priv.card.answered();
  assert.equal(priv.timers.length, 0, "a private or temporary chat never asks");
});

await check("nothing, half an offer or an error is silence", async () => {
  for (const offer of [null, {}, { text: "x" }, { text: "x", buttons: [{ label: "y" }] }, new Error("no link")]) {
    const r = rig({ offer });
    r.card.answered();
    await r.tick();
    assert.equal(r.box.hidden, true);
  }
});

await check("turned off here, the PC is told so and offers nothing", async () => {
  const r = rig({ shown: false, offer: null });
  r.card.answered();
  await r.tick();
  assert.equal(r.asked[0].tipsOff, true);
});

await check("the old tips switch carries over, and nothing typed is kept", () => {
  const store = { v: null, getItem() { return this.v; }, setItem(_k, v) { this.v = v; } };
  assert.equal(O.shownHere(store), true);
  store.v = JSON.stringify({ enabled: false, seen: ["a"], lastDay: "2026-12-20" });
  assert.equal(O.shownHere(store), false, "a computer where tips were off stays quiet");
  assert.equal(O.setShownHere(true, store), true);
  assert.equal(store.v, JSON.stringify({ enabled: true }));
  assert.equal(O.shownHere({ getItem() { throw new Error("no"); } }), true);
});

await check("the page has the card, and the word-matching tips are gone", () => {
  const html = read("jarvis-desktop/src/index.html");
  for (const id of ["atlas-offer", "atlas-offer-line", "atlas-offer-row"]) assert.ok(html.includes(`id="${id}"`), id);
  assert.ok(!html.includes("ability-tips"));
  for (const f of ["features/ability-tips.json", "jarvis-desktop/src/ability-tips.json",
    "jarvis-client/app/src/main/assets/ability-tips.json"]) assert.ok(!existsSync(join(root, f)), f);
  const settings = read("jarvis-desktop/src/settings.html");
  for (const id of ["atlas-offers-questions", "atlas-offers-ideas", "atlas-offers-here"]) assert.ok(settings.includes(`id="${id}"`), id);
  for (const w of [O.WORDS.SETTINGS_TITLE, O.WORDS.SETTINGS_SWITCH, O.WORDS.SETTINGS_QUESTIONS, O.WORDS.SETTINGS_IDEAS]) {
    assert.ok(settings.includes(w), w);
  }
});

await check("the phone says the same words and waits as long", () => {
  const kt = read("jarvis-client/app/src/main/java/com/jarvis/client/net/Offers.kt");
  for (const w of [O.WORDS.SETTINGS_TITLE, O.WORDS.SETTINGS_QUESTIONS, O.WORDS.SETTINGS_IDEAS, O.WORDS.MISSING]) {
    assert.ok(kt.includes(w), w);
  }
  assert.ok(kt.includes(`PAUSE_MS = ${O.PAUSE_MS}L`) && kt.includes(`LIVE_PAUSE_MS = ${O.LIVE_PAUSE_MS}L`));
});

await check("how many a day, in words", () => {
  assert.match(O.perDayLine(1), /At most one thing a day/);
  assert.match(O.perDayLine(0), /nothing/);
  assert.match(O.perDayLine(3), /At most 3/);
  assert.equal(O.perDayLine(undefined), "");
});

console.log(fails.length ? `\n${fails.length} failed: ${fails.join("; ")}` : "\nall ok");
process.exit(fails.length ? 1 : 0);
