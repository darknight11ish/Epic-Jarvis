/**
 * action-rules.mjs - "Allow, ask or block" (src/action-rules.js) against the
 * PC's real answers (tests/fixtures/asks-first-cases.json, written by
 * tools/gen_asks_first_cases.py from backend/jarvis_asks_first.py).
 *
 *     node tests/action-rules.mjs
 *
 * What it proves, on plain Node:
 *  - every row the PC sends is drawn with three choices, the current one
 *    pressed, a locked one disabled with the PC's own reason;
 *  - "Run freely" is open only where the PC opens it, and it is a card press
 *    (ask: false), held on a stale link;
 *  - "Never" is never held and never a card;
 *  - a blocked row's "Ask first" is a card press (unblocking);
 *  - an older PC with no rules is "not available", never guessed at;
 *  - the page carries the section, its jump link and its script.
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as R from "../src/action-rules.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");
const FIX = JSON.parse(read("tests/fixtures/asks-first-cases.json"));
const HTML = read("src/settings.html");

const fails = [];
const check = (name, fn) => {
  try {
    fn();
    console.log(`ok    ${name}`);
  } catch (e) {
    fails.push(name);
    console.log(`FAIL  ${name}\n        ${e.message}`);
  }
};

const rowsOf = (screen) => screen.groups.flatMap((g) => g.rows);
const find = (screen, action) => rowsOf(screen).find((r) => r.action === action);
const pick = (views, choice) => views.find((v) => v.choice === choice);

for (const [name, answer] of Object.entries(FIX.cases)) {
  const screen = R.readRules(answer);
  check(`${name}: the screen is available and has rows`, () => {
    assert.equal(screen.available, true);
    assert.ok(rowsOf(screen).length > 50);
  });
  check(`${name}: every row has three choices and at most one pressed`, () => {
    for (const row of rowsOf(screen)) {
      const v = R.choicesView(row, screen, true);
      assert.deepEqual(v.map((c) => c.choice), R.CHOICES, row.id);
      assert.ok(v.filter((c) => c.checked).length <= 1, row.id);
      for (const c of v) {
        if (c.disabled && !c.checked && c.line === "") {
          // a locked choice always says why (a fixed row says it once, under Run freely)
          assert.ok(row.rule.now === null, `${row.id} ${c.choice} locked with no reason`);
        }
        assert.ok(!/[{}<>]/.test(c.line), `${row.id}: no JSON in a line`);
      }
    }
  });
  check(`${name}: Run freely is only open on the PC's short safe list`, () => {
    for (const row of rowsOf(screen)) {
      const allow = pick(R.choicesView(row, screen, true), "allow");
      if (!allow.disabled && !allow.checked) {
        assert.ok(FIX.switchable.includes(row.action), `${row.action} offered to run freely`);
        assert.equal(allow.card, true, `${row.action}: running freely must be a card press`);
      }
    }
  });
  check(`${name}: Never is never a card and never held`, () => {
    for (const row of rowsOf(screen)) {
      const block = pick(R.choicesView(row, screen, false), "block");
      assert.equal(block.card, false, row.id);
      if (!row.rule.off?.block && row.rule.now !== null) {
        assert.equal(block.disabled, false, `${row.id}: Never held on a stale link`);
      }
    }
  });
}

const shipped = R.readRules(FIX.cases.pc_shipped);

check("money, devices and sending stay locked from running freely, with the PC's reason", () => {
  for (const [action, key] of [["spend_money", "money"], ["home_control", "device"],
    ["send_email", "out"]]) {
    const row = find(shipped, action);
    assert.ok(row, action);
    const allow = pick(R.choicesView(row, shipped, true), "allow");
    assert.equal(allow.disabled, true, action);
    assert.equal(allow.line, FIX.cases.pc_shipped.rules.why[key], action);
  }
});

check("the loosening card's own action cannot be blocked", () => {
  const row = find(shipped, "loosen_what_asks_first");
  const block = pick(R.choicesView(row, shipped, true), "block");
  assert.equal(block.disabled, true);
  assert.equal(block.line, FIX.cases.pc_shipped.rules.why.no_block);
});

check("a short-list row that asks: Run freely is one card, held while the link is stale", () => {
  const row = rowsOf(shipped).find((r) => FIX.switchable.includes(r.action) && r.rule.now === "ask"
    && !r.rule.off.allow) || { ...find(shipped, "calendar_read"),
    rule: { now: "ask", off: {}, card: ["allow"] } };
  const liveAllow = pick(R.choicesView(row, shipped, true), "allow");
  assert.equal(liveAllow.card, true);
  assert.equal(liveAllow.disabled, false);
  assert.deepEqual(R.pressBody(row, "allow", true), { action: row.action, ask: false,
    choice: "allow" });
  const staleAllow = pick(R.choicesView(row, shipped, false), "allow");
  assert.equal(staleAllow.disabled, true);
  assert.equal(staleAllow.line, R.STALE);
});

check("a blocked row: Ask first is an unblocking card press", () => {
  const row = { action: "send_email", id: "send_email", title: "Send an email",
    rule: { now: "block", off: { allow: "out" }, card: ["ask"] } };
  const ask = pick(R.choicesView(row, shipped, true), "ask");
  assert.equal(ask.card, true);
  assert.equal(ask.line, FIX.cases.pc_shipped.rules.card.ask);
  assert.deepEqual(R.pressBody(row, "ask", true), { action: "send_email", ask: false,
    choice: "ask" });
  assert.equal(pick(R.choicesView(row, shipped, true), "block").checked, true);
});

check("what ships switched off stays off: both ways back are locked", () => {
  const row = find(shipped, "open_public_tunnel");
  assert.equal(row.rule.now, "block");
  const v = R.choicesView(row, shipped, true);
  assert.equal(pick(v, "ask").disabled, true);
  assert.equal(pick(v, "allow").disabled, true);
  assert.equal(pick(v, "ask").line, FIX.cases.pc_shipped.rules.why.shipped_never);
});

check("a card already waiting holds every card press, never Never", () => {
  const waiting = { ...shipped, waiting: { action: "x", title: "x" } };
  const row = { action: "calendar_read", id: "calendar_read", title: "Read your calendar",
    rule: { now: "ask", off: {}, card: ["allow"] } };
  const v = R.choicesView(row, waiting, true);
  assert.equal(pick(v, "allow").disabled, true);
  assert.equal(pick(v, "allow").line, R.WAITING);
  assert.equal(pick(v, "block").disabled, false);
});

check("an older PC with no rules: not available, never guessed", () => {
  const older = JSON.parse(JSON.stringify(FIX.cases.pc_shipped));
  delete older.rules;
  for (const g of older.groups) for (const r of g.rows) delete r.rule;
  const s = R.readRules(older);
  assert.equal(s.available, false);
  assert.equal(s.why, R.MISSING);
  assert.equal(R.readRules({ available: false }).available, false);
});

check("the PC's words and these fallbacks agree", () => {
  const w = FIX.cases.pc_shipped.rules;
  assert.equal(w.title, R.TITLE);
  assert.equal(w.detail, R.DETAIL);
  assert.deepEqual(w.labels, R.LABELS);
  assert.deepEqual(w.choices, R.CHOICES);
  assert.deepEqual(w.card, R.CARD_WORDS);
});

check("the Settings page carries the section, its jump link and its script", () => {
  assert.ok(HTML.includes('<section class="card" id="action-rules">'));
  assert.ok(HTML.includes('<a href="#action-rules">Allow, ask or block</a>'));
  assert.ok(HTML.includes('<script type="module" src="action-rules-settings.js"></script>'));
  for (const id of ["ar-state", "ar-body", "ar-groups", "ar-status"]) {
    assert.ok(HTML.includes(`id="${id}"`), id);
  }
});

console.log(fails.length ? `\n${fails.length} failed: ${fails.join(", ")}` : "\nall passed");
process.exit(fails.length ? 1 : 0);
