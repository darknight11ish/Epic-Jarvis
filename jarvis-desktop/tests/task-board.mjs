/**
 * task-board.mjs - the task board over Brain's jobs (2026-12-19): off by
 * default, the right lane for every job state, counts with waiting cards,
 * a lane filter, and chat reaches it. Plain Node.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as B from "../src/task-board.js";
import * as A from "../src/app-settings-route.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");
const store = (start = {}) => {
  const data = { ...start };
  return { data, getItem: (k) => (k in data ? data[k] : null), setItem: (k, v) => { data[k] = String(v); } };
};

assert.equal(B.boardOn(store()), false, "off by default");
const st = store();
assert.equal(B.saveBoard("maybe", st), false);
assert.equal(B.saveBoard("on", st), true);
assert.equal(B.boardOn(st), true);

// Every state jarvis_jobs.STATES has, in one lane.
const want = { queued: "working", running: "working", waiting_approval: "needs",
  done: "done", failed: "stopped", cancelled: "stopped" };
const py = read("../backend/jarvis_jobs.py");
const states = py.match(/^STATES = \(([^)]*)\)/m)[1].match(/"([a-z_]+)"/g).map((x) => x.slice(1, -1));
assert.deepEqual(states.sort(), Object.keys(want).sort(), "the board knows every job state");
for (const [s, lane] of Object.entries(want)) assert.equal(B.laneOf(s), lane, s);
assert.equal(B.laneOf(undefined), "working");

const jobs = [{ state: "running" }, { state: "queued" }, { state: "waiting_approval" },
  { state: "failed" }, { state: "done" }, { state: "done" }];
assert.deepEqual(B.laneCounts(jobs, 2), { needs: 3, working: 2, stopped: 1, done: 2 });
assert.deepEqual(B.laneCounts(jobs, -1), { needs: 1, working: 2, stopped: 1, done: 2 });
assert.equal(B.inLane(jobs, "done").length, 2);
assert.equal(B.inLane(jobs, null).length, 6, "no lane is all of them");

// The row: one button per lane, the chosen one pressed, Show all only then.
const made = [];
const node = () => {
  const n = { attrs: {}, dataset: {}, kids: [], className: "", textContent: "", click: null,
    setAttribute(k, v) { this.attrs[k] = v; }, append(c) { this.kids.push(c); },
    addEventListener(_t, f) { this.click = f; } };
  made.push(n);
  return n;
};
const doc = { createElement: node };
const picks = [];
let row = B.renderBoard(doc, B.laneCounts(jobs, 0), null, (l) => picks.push(l));
assert.equal(row.kids.length, 4);
assert.equal(row.kids[0].textContent, "Needs you 1");
row.kids[3].click();
assert.deepEqual(picks, ["done"]);
row = B.renderBoard(doc, B.laneCounts(jobs, 0), "done", (l) => picks.push(l));
assert.equal(row.kids.length, 5, "Show all while a lane is chosen");
assert.equal(row.kids[3].attrs["aria-pressed"], "true");
row.kids[3].click();
assert.equal(picks.at(-1), null, "tapping the chosen lane again shows all");

// Chat.
assert.deepEqual(A.parseAppSetting({ app_setting: { key: "task_board", value: "on" } }),
  { key: "task_board", value: "on" });
const saved = [];
assert.equal(await A.applyAppSetting({ key: "task_board", value: "on" },
  { invoke: async () => null, saveHeard: () => true, saveOpenBarShown: () => true,
    saveBoard: (v) => { saved.push(v); return true; } }), "");
assert.deepEqual(saved, ["on"]);

const brain = read("src/brain.js");
assert.ok(brain.includes("const shown = board ? inLane(list, boardLane) : list;"));
assert.ok(read("src/settings.html").includes('id="board-choice"'));
console.log("ok    task board: off by default, every job state in a lane, counts, filter, chat");
