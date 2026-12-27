/**
 * tasks-page.mjs - the Brain's Tasks tab (2026-12-27): the words it shows, the
 * report under a finished run, and the wiring the tab depends on. Plain Node,
 * no browser.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import {
  NO_DETAIL, historyTitle, jobsById, pausedLine, reportLines, runningItems,
} from "../src/task-page.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");

const fails = [];
const check = (name, fn) => {
  try {
    fn();
    console.log(`ok    ${name}`);
  } catch (e) {
    fails.push(name);
    console.log(`FAIL  ${name}\n      ${e.message}`);
  }
};

const schedule = { jobs: [{ id: "s1", text: "summarize my week", note: "Busy week." }], wentOff: [] };

check("the answer being written is not listed as running", () => {
  const got = runningItems({ now: [{ kind: "answer" }, { kind: "task", title: "Computer control" }] });
  assert.deepEqual(got.map((i) => i.kind), ["task"]);
  assert.deepEqual(runningItems(null), []);
});

check("a paused task says what Continue does", () => {
  assert.equal(pausedLine({ steps_left: 1 }), "Paused with 1 step left. Continuing asks you first.");
  assert.match(pausedLine({ steps_left: 3, resume_waiting_for_approval: true }), /approval card/);
});

check("a scheduled run is named from the schedule, or plainly when its words are hidden", () => {
  const entry = { kind: "scheduled", job: "s1", title: "A scheduled job" };
  assert.equal(historyTitle(entry, jobsById(schedule)), "Scheduled: summarize my week");
  const hidden = jobsById({ jobs: [{ id: "s1", text: "" }], wentOff: [] });
  assert.equal(historyTitle(entry, hidden), "A scheduled job");
  assert.equal(historyTitle({ title: "Downloading a model" }, hidden), "Downloading a model");
});

check("the report ends with what the run said", () => {
  const byId = jobsById(schedule);
  const sched = reportLines({ kind: "scheduled", job: "s1", lines: [] }, byId, []);
  assert.deepEqual(sched, ["Newest answer: Busy week."]);
  const job = reportLines({ kind: "job", id: "job_7", lines: [] }, byId,
    [{ id: 7, result_summary: "Found 3 files." }]);
  assert.deepEqual(job, ["Found 3 files."]);
  assert.deepEqual(reportLines({ kind: "task", lines: [] }, byId, []), [NO_DETAIL]);
});

const HTML = read("src/brain.html");
const JS = read("src/brain.js");

check("Background jobs and Activity are on the Tasks tab; Coming up is on My day", () => {
  const tasks = HTML.slice(HTML.indexOf('id="view-tasks"'), HTML.indexOf('id="view-myday"'));
  const myday = HTML.slice(HTML.indexOf('id="view-myday"'), HTML.indexOf('id="view-work"'));
  for (const id of ["jobs-card", "activity-card"]) {
    assert.ok(tasks.includes(`id="${id}"`), `${id} is not in view-tasks`);
    assert.equal(HTML.split(`id="${id}"`).length, 2, `${id} appears more than once`);
  }
  assert.ok(myday.includes('id="coming-up-card"'), "Coming up is not on My day");
  assert.equal(HTML.split('id="coming-up-card"').length, 2, "Coming up appears more than once");
  assert.ok(tasks.includes('id="tasks-open-myday"'), "no way from Scheduled to My day");
});

check("every card on the tab belongs to one of the four parts", () => {
  const tasks = HTML.slice(HTML.indexOf('id="view-tasks"'), HTML.indexOf('id="view-myday"'));
  const parts = ["now", "scheduled", "history", "approvals"];
  for (const part of parts) {
    assert.ok(tasks.includes(`data-part-pick="${part}"`), `no button for ${part}`);
    assert.ok(tasks.includes(`data-tasks-part="${part}"`), `nothing in ${part}`);
  }
  const cards = tasks.match(/class="card[^"]*"[^>]*/g) || [];
  assert.ok(cards.length >= 5);
  for (const card of cards) assert.match(card, /data-tasks-part="/);
});

check("the tab reads its sections and the Brain may stop and pause", () => {
  assert.match(JS, /tasks:\s*\["jobs",\s*"tasks",\s*"gate_history",\s*"task_run",\s*"tool_history"\]/);
  assert.match(read("src-tauri/src/brain/routes.rs"), /\("task_run",\s*"\/api\/task"\)/);
  assert.ok(read("src-tauri/capabilities/brain.json").includes('"brain-task-control"'));
  const set = read("src-tauri/permissions/surfaces.toml");
  const block = set.slice(set.indexOf('identifier = "brain-task-control"'));
  assert.match(block.slice(0, 400), /"allow-pause-task", "allow-resume-task", "allow-stop-task"\]/);
});

check("a read of what runs does not repaint the failure banner", () => {
  const fn = JS.slice(JS.indexOf("async function refreshTaskRun"), JS.indexOf("function showTaskPart"));
  assert.ok(fn.includes('invoke("brain_read", { sections: ["task_run"] })'));
  assert.doesNotMatch(fn, /dom\.banner|load\(/);
});

if (fails.length) {
  console.log(`\n${fails.length} failed: ${fails.join(", ")}`);
  process.exit(1);
}
console.log("\nthe Tasks page holds");
