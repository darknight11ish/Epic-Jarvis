/**
 * answer-steps.mjs - steps under answers in the Atlas bar (2026-12-19): off
 * by default, tool rows only, names only, capped, and chat reaches it.
 * Plain Node.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as S from "../src/answer-steps.js";
import * as A from "../src/app-settings-route.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");
const store = (start = {}) => {
  const data = { ...start };
  return { data, getItem: (k) => (k in data ? data[k] : null), setItem: (k, v) => { data[k] = String(v); } };
};

assert.equal(S.stepsOn(store()), false, "off by default");
assert.equal(S.stepsOn({ getItem() { throw new Error("no"); } }), false);
const st = store();
assert.equal(S.saveSteps("maybe", st), false);
assert.equal(S.saveSteps("on", st), true);
assert.equal(S.stepsOn(st), true);

// A plain answer: model rounds and the answer add no rows.
let rows = [];
for (const d of [{ phase: "model", round: 1 }, { phase: "answer" }]) rows = S.addStep(rows, d);
assert.deepEqual(rows, [], "no tool, no list");

// A tool answer, in order, with one refused and one failed.
rows = [];
for (const d of [
  { phase: "model", round: 1 },
  { phase: "tool_started", tool: "web_search" },
  { phase: "tool_finished", tool: "web_search", ok: true },
  { phase: "tool_refused", tool: "shell" },
  { phase: "tool_started", tool: "read_file" },
  { phase: "tool_finished", tool: "read_file", ok: false },
  { phase: "tool_started", tool: "calendar" },
  { phase: "model", round: 2 },
]) rows = S.addStep(rows, d);
assert.deepEqual(S.stepLines(rows),
  ["✓ Used web_search", "✗ shell not allowed", "✗ read_file failed", "✱ Using calendar"]);
const before = rows;
rows = S.finishSteps(rows);
assert.equal(S.stepLines(rows)[3], "✓ Used calendar", "the answer ended: running is done");
assert.equal(before[3].state, "now", "finishing makes a new list");
assert.equal(S.stepLine({ tool: S.addStep([], { phase: "tool_refused", tool: "unknown" })[0].tool, state: "refused" }),
  "✗ a tool Atlas does not have not allowed");

// Only the name: arguments and results never reach a row.
const leaky = S.addStep([], { phase: "tool_started", tool: "web_search", args: "secret", result: "secret" });
assert.ok(!JSON.stringify(leaky).includes("secret"));

// Capped.
let many = [];
for (let i = 0; i < 12; i += 1) many = S.addStep(many, { phase: "tool_finished", tool: `t${i}`, ok: true });
const lines = S.stepLines(many);
assert.equal(lines.length, S.STEPS_MOST);
assert.equal(lines.at(-1), "and 5 more");

// Painting: hidden when off or empty.
const doc = { createElement: () => ({ textContent: "" }) };
const ul = { kids: [], replaceChildren() { this.kids = []; }, append(n) { this.kids.push(n); } };
const box = { hidden: true, querySelector: () => ul };
S.paintSteps(box, rows, true, doc);
assert.equal(box.hidden, false);
assert.equal(ul.kids.length, 4);
S.paintSteps(box, rows, false, doc);
assert.equal(box.hidden, true);
assert.equal(ul.kids.length, 0);
S.paintSteps(box, [], true, doc);
assert.equal(box.hidden, true);

// Chat.
assert.deepEqual(A.parseAppSetting({ app_setting: { key: "answer_steps", value: "on" } }),
  { key: "answer_steps", value: "on" });
const saved = [];
assert.equal(await A.applyAppSetting({ key: "answer_steps", value: "off" },
  { invoke: async () => null, saveHeard: () => true, saveOpenBarShown: () => true,
    saveSteps: (v) => { saved.push(v); return true; } }), "");
assert.deepEqual(saved, ["off"]);

// Wired into the bar and Settings.
const main = read("src/main.js");
assert.ok(main.includes("state.answerSteps = addStep(state.answerSteps, frame.data);"));
assert.ok(main.includes("paintSteps(dom.answerSteps, state.answerSteps, stepsOn());"));
assert.ok(read("src/index.html").includes('id="answer-steps"'));
assert.ok(read("src/settings.html").includes('id="steps-choice"'));
console.log("ok    answer steps: off by default, tool rows by name, capped, reachable by chat");
