/**
 * The risk rating on the PC (card-risk.js; backend/jarvis_card_risk.py).
 *
 *     node tests/card-risk.mjs
 *
 * No browser.
 */
import assert from "node:assert/strict";
import { noteLine, ratingLine, readRating, shortReasons } from "../src/card-risk.js";
import { mustStayOpen, readPrefs } from "../src/card-fold.js";
import { normaliseApproval } from "../src/jarvis-link.js";

const fails = [];
function check(name, fn) {
  try {
    fn();
    console.log(`ok    ${name}`);
  } catch (e) {
    fails.push(name);
    console.log(`FAIL  ${name}\n      ${e.message}`);
  }
}

const reason = (words, level, keep = false, code = "x") => ({ code, words, more: "m", level, keep });
const raw = {
  level: "high",
  label: "High risk",
  reasons: [
    reason("New address for Atlas", "high", true),
    reason("Can't be unsent", "medium", true),
    reason("2 attachments", "medium", true),
    reason("Leaves this PC", "medium"),
    reason("Easy to undo", "low"),
  ],
  note: { state: "done", found: [reason("Asks for money", "high", true, "ai_asks_money")] },
};

check("an older PC sends no rating, and nothing is drawn", () => {
  assert.equal(readRating(undefined), null);
  assert.equal(normaliseApproval({ id: "1", action: "x" }).rating, null);
  assert.equal(ratingLine(null), "");
});

check("a row's rating comes through", () => {
  const card = normaliseApproval({ id: "1", action: "send_email", rating: raw });
  assert.equal(card.rating.label, "High risk");
});

check("an unknown level reads as High, never as safe", () => {
  assert.equal(readRating({ level: "harmless" }).level, "high");
});

check("kept reasons are never folded away, whatever the setting", () => {
  const rating = readRating(raw);
  for (const reasons of ["card", "tap"]) {
    const short = shortReasons(rating, { reasons });
    assert.ok(short.includes("New address for Atlas") && short.includes("Can't be unsent")
      && short.includes("2 attachments"), `${reasons}: ${short}`);
  }
  assert.ok(!shortReasons(rating, { reasons: "tap" }).includes("Leaves this PC"));
});

check("others fill up to three, and low ones are left out of a High card", () => {
  const rating = readRating({ level: "medium", reasons: [
    reason("Can't be unsent", "medium", true), reason("Leaves this PC", "medium"),
    reason("Easy to undo", "low"),
  ] });
  assert.deepEqual(shortReasons(rating, { reasons: "card" }),
    ["Can't be unsent", "Leaves this PC"]);
});

check("the AI note is one plain line", () => {
  assert.equal(noteLine(readRating(raw)), "AI note: asks for money");
  assert.equal(noteLine(readRating({ level: "low", note: { state: "off" } })), "");
});

check("a High or heavy card cannot be folded", () => {
  assert.equal(mustStayOpen({ rating: { level: "high" } }), true);
  assert.equal(mustStayOpen({ notice: { weight: "heavy" } }), true);
  assert.equal(mustStayOpen({ rating: { level: "medium" }, notice: { weight: "normal" } }), false);
});

check("the card settings are read from the PC's options", () => {
  const prefs = readPrefs({ mode: "start_short", options: [
    { id: "text_size", value: "large" }, { id: "rating_place", value: "bottom" },
    { id: "reasons", value: "tap" },
  ] });
  assert.equal(prefs.textSize, "large");
  assert.equal(prefs.ratingPlace, "bottom");
  assert.equal(prefs.reasons, "tap");
  assert.equal(prefs.aiNote, "on");
});

console.log(fails.length ? `\n${fails.length} failing` : "\nall card-risk checks passed");
process.exit(fails.length ? 1 : 0);
