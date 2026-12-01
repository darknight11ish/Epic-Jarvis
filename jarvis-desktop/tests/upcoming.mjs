#!/usr/bin/env node
/**
 * upcoming.mjs - the desktop's side of the ONE "Coming up" read (PR-S2).
 *
 * The PC decides the groups (`GET /api/schedule/upcoming`); this page only
 * draws them. These are the pure helpers the Brain uses - no browser, no
 * Playwright - so a wrong group order or an invented "today" fails here first.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import {
  UPCOMING_PATH,
  UPCOMING_TITLE,
  UPCOMING_HIDDEN,
  upcomingGroups,
  upcomingRows,
} from "../src/coming-up.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const fails = [];
let count = 0;
const check = (name, fn) => {
  count += 1;
  try {
    fn();
    console.log(`ok    ${name}`);
  } catch (e) {
    fails.push(name);
    console.log(`FAIL  ${name}\n      ${e.message}`);
  }
};

const DOC = {
  available: true,
  now: 1796000000,
  tz: "America/Los_Angeles",
  truncated: false,
  overdue: [
    { id: "f", kind: "timer", text: "pasta", when: "5 minutes ago",
      due_iso: "2026-11-30T08:55:00", overdue: true },
  ],
  today: [{ id: "a", kind: "reminder", text: "ring Alex", when: "in 2 hours",
    due_iso: "2026-11-30T11:00:00", overdue: false }],
  tomorrow: [],
  this_week: [{ id: "c", kind: "reminder", text: "water plants",
    when: "in 4 days", due_iso: "2026-12-04T11:00:00", overdue: false }],
};

check("the path is the one the phone reads too", () => {
  assert.equal(UPCOMING_PATH, "/api/schedule/upcoming");
});

check("the PC's groups are drawn in its order, empty ones left out", () => {
  const groups = upcomingGroups(DOC);
  assert.deepEqual(groups.map(([title]) => title), ["Overdue", "Today", "This week"]);
  assert.deepEqual(groups[0][1].map((r) => r.id), ["f"]);
  assert.equal(groups[0][1][0].overdue, true);
  assert.deepEqual(upcomingRows(DOC).map((r) => r.id), ["f", "a", "c"]);
});

check("a hidden row's words are not drawn, and the row says why", () => {
  const doc = { available: true, overdue: [],
    today: [{ id: "a", kind: "reminder", text: "", hidden: true, when: "in 2 hours" }],
    tomorrow: [], this_week: [] };
  const rows = upcomingRows(doc);
  assert.equal(rows.length, 1);
  assert.equal(rows[0].text, UPCOMING_HIDDEN);
});

check("an unavailable or absent document invents no empty day", () => {
  assert.deepEqual(upcomingGroups({ available: false }), []);
  assert.deepEqual(upcomingGroups(null), []);
  assert.equal(UPCOMING_TITLE, "Coming up, grouped by the PC");
});

check("the Brain reads the endpoint and draws it (no second grouping here)", () => {
  const brain = readFileSync(join(HERE, "..", "src", "brain.js"), "utf8");
  assert.ok(brain.includes('invoke("brain_schedule_upcoming")'),
    "the Brain never invokes the route");
  assert.ok(brain.includes("upcomingGroups(upL.upcoming)"),
    "the Brain never draws the PC's groups");
  assert.ok(!/function\s+groupUpcoming|todayCutoff|startOfDay/.test(brain),
    "the Brain computes a grouping of its own");
  const rust = readFileSync(join(HERE, "..", "src-tauri", "src", "brain", "schedule.rs"), "utf8");
  assert.ok(rust.includes("/api/schedule/upcoming"),
    "the desktop command does not call the route");
  assert.ok(rust.includes("redact_upcoming"),
    "the private-list hiding does not reach the new read");
});

console.log(fails.length
  ? `\n${fails.length} failed: ${fails.join(", ")}`
  : `\nUpcoming: one PC grouping, drawn by both apps (${count} checks)`);
process.exit(fails.length ? 1 : 0);
