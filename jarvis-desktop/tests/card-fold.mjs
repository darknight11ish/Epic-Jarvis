/**
 * "Approval cards read short" on the PC (card-fold.js): the same rule the
 * phone follows, checked against the PC's own card words.
 *
 *     node tests/card-fold.mjs
 *
 * No browser.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  ALWAYS_FULL, DEFAULT_PREFS, LESS_LABEL, MORE_LABEL, START_SHORT, foldPlan, readPrefs,
} from "../src/card-fold.js";
import { normaliseApproval } from "../src/jarvis-link.js";

const rows = JSON.parse(readFileSync(new URL(
  "../../jarvis-client/app/src/test/resources/contract/pending-rows.json", import.meta.url), "utf8"));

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

check("before the PC answers, cards start short", () => {
  assert.equal(DEFAULT_PREFS.mode, START_SHORT);
});

check("an older PC (no such setting) draws whole cards", () => {
  assert.equal(readPrefs({ available: false }).mode, ALWAYS_FULL);
});

check("folded: the short line and the button, not the whole card", () => {
  const plan = foldPlan(DEFAULT_PREFS, "Atlas wants to send the email shown.", false);
  assert.deepEqual(plan, {
    control: true, folded: true, summary: "Atlas wants to send the email shown.", label: MORE_LABEL,
  });
});

check("opened: the whole card, and the button closes it", () => {
  const plan = foldPlan(DEFAULT_PREFS, "Short.", true);
  assert.equal(plan.folded, false);
  assert.equal(plan.label, LESS_LABEL);
});

check("always show everything: no button, nothing folded", () => {
  const plan = foldPlan(readPrefs({ mode: ALWAYS_FULL }), "Short.", false);
  assert.equal(plan.control, false);
  assert.equal(plan.folded, false);
});

check("a row with no short words is never folded", () => {
  for (const summary of ["", "   ", undefined]) {
    assert.equal(foldPlan(DEFAULT_PREFS, summary, false).folded, false);
  }
});

check("the PC's short and whole words reach the card", () => {
  const withWords = rows.rows.filter((r) => r && r.notice && r.notice.summary);
  assert.ok(withWords.length > 0, "the fixture has no row with a short line");
  for (const row of withWords) {
    const item = normaliseApproval(row);
    if (!item) continue; // one fixture row is deliberately unreadable
    assert.equal(item.notice.summary, row.notice.summary);
    assert.equal(item.notice.full, row.notice.full);
  }
});

console.log(`${fails.length} failing`);
if (fails.length) process.exit(1);
