// The Jarvis bar's Tasks panel and side questions (2026-12-15): the words,
// the side-question rule, and that the page is wired to the PC's own event.
// Run: node tests/task-progress.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  agentRows, AGENT_WORDS, answerFrom, basisWords, sideBody, nowLine, OUTCOME_WORDS, recentLine, seeMoreLines,
  shouldAskOnTheSide, span, taskRunning,
} from "../src/task-progress.js";

const read = (p) => readFileSync(new URL(p, import.meta.url), "utf8");

// Spans read the way the phone says them.
assert.equal(span(45), "45 s");
assert.equal(span(180), "3 min");
assert.equal(span(3900), "1 h 5 min");
assert.equal(span(7200), "2 h");

// What runs: title, step, and time left only when the PC gave an estimate.
assert.equal(
  nowLine({ title: "Computer control", step: 2, of: 4, seconds: 14, seconds_left: 30, estimated: true }),
  "Computer control · step 2 of 4 · about 30 s left (estimate)",
);
assert.equal(nowLine({ title: "Downloading a model", seconds: 75 }), "Downloading a model · 1 min so far");
assert.equal(nowLine({ title: "X", seconds: 5, seconds_left: 0 }), "X · 5 s so far");
assert.match(basisWords({ basis: "steps" }), /its steps/);
assert.match(basisWords({ basis: "last_time" }), /last time/);
assert.equal(basisWords({}), "");

// What finished, and its "See more".
assert.equal(recentLine({ outcome: "done", seconds: 120, finished: 1000 }, 1300), "Finished · took 2 min · 5 min ago");
assert.equal(recentLine({ outcome: "nonsense" }, 0), "Ended");
assert.deepEqual(Object.keys(OUTCOME_WORDS).sort(), ["done", "ended", "failed", "paused", "stopped"]);
const more = seeMoreLines({
  outcome: "stopped", step: 3, of: 5, started: 1000, finished: 1100,
  lines: [{ step: 1, words: "Step 1/5: a tap on the phone", seconds: 4 }, { step: 2, words: null, seconds: null }],
});
assert.ok(more.some((l) => l === "Stopped at step 3 of 5."), more);
assert.ok(more.includes("Step 1/5: a tap on the phone (4 s)"), more);
assert.ok(more.includes("Step 2"), more);
assert.deepEqual(seeMoreLines({}), ["No more detail was kept for this one."]);

// Mini agents at work (2026-12-24): each one's state in words, and a Stop only
// while it can still help. The phone says the same (MiniAgentsTest.kt).
const mini = { active: true, state: "running", items: [
  { n: 1, name: "Fox", state: "working", doing: "working on your files" },
  { n: 2, name: "Moth", state: "needs_you", doing: "waiting for your yes to read its web pages" },
  { n: 3, name: "Sprout", state: "done", doing: "finished" }, { n: 4, name: "Box", state: "dancing" }] };
assert.deepEqual(agentRows(mini).map((r) => [r.line, r.canStop]), [
  ["Fox: working on your files", true],
  ["Moth: needs you, waiting for your yes to read its web pages", true],
  ["Sprout: finished", false],
]);
assert.deepEqual(agentRows({ ...mini, active: false }), []);
assert.deepEqual(agentRows(null), []);
assert.equal(agentRows({ active: true, items: [{ n: 1, name: "Fox", state: "stuck", doing: "stuck, so it is trying another way" }] })[0].line,
  "Fox: stuck, so it is trying another way");
assert.equal(agentRows({ active: true, items: [{ n: 1, name: "Fox", state: "working", doing: "reading a file" }] })[0].line, "Fox: working, reading a file");
{
  // Every state the PC can send has a word here, and the face knows it too.
  const { noteAgents, faceAgents } = await import("../src/jarvis-link.js");
  const send = (data, now) => noteAgents({ kind: "mini_agents", data }, now);
  for (const state of Object.keys(AGENT_WORDS)) {
    send({ active: true, state: "running", items: [{ n: 1, name: "Fox", state }] }, 1000);
    assert.deepEqual(faceAgents(1000), [{ look: "fox", state }], state);
  }
  assert.equal(faceAgents(61001), null, "gone a minute after the PC last said so");
  send({ ...mini, state: "asking" }, 1000);
  assert.equal(faceAgents(1000), null, "nobody has started while question one waits");
  send({ active: false, state: "done", items: [{ n: 1, name: "Fox", state: "done" }] }, 1000);
  assert.ok(faceAgents(8000) && !faceAgents(9001), "the finished ones stay a few seconds");
  send({ active: false, state: "done", items: [] }, 1000);
}

// The side-question rule: only while the bar's own answer runs a task.
assert.equal(taskRunning([{ kind: "job" }, { kind: "task" }]), true);
assert.equal(taskRunning([{ kind: "answer" }]), false);
assert.equal(taskRunning(undefined), false);
assert.equal(shouldAskOnTheSide(true, true, false), true);
assert.equal(shouldAskOnTheSide(false, true, false), false);
assert.equal(shouldAskOnTheSide(true, false, false), false);
assert.equal(shouldAskOnTheSide(true, true, true), false);

// A `stream: false` body, its error, and a body that is not JSON.
assert.equal(answerFrom(JSON.stringify({ choices: [{ message: { content: " Step 2 of 4. " } }] })), "Step 2 of 4.");
assert.throws(() => answerFrom(JSON.stringify({ error: { message: "The model is not running." } })), /not running/);
assert.equal(answerFrom("plain words"), "plain words");

// The wiring: the panel, the event from Rust, the side stream, and the bar
// keeping the words when it cannot send them.
const html = read("../src/index.html");
assert.match(html, /id="task-panel"/);
assert.match(html, /id="task-recent"/);
assert.match(read("../src/task-progress.js"), /listen\("task-progress"/);
assert.match(read("../src-tauri/src/lib.rs"), /TASK_PROGRESS: &str = "task-progress"/);
assert.match(read("../src-tauri/src/progress_box.rs"), /events::TASK_PROGRESS/);
assert.match(read("../src/task-progress.js"), /invoke\("side_chat"/);
assert.match(read("../src-tauri/capabilities/quickbar.json"), /"side-question"/);
assert.match(read("../src/main.js"), /shouldAskOnTheSide\(true, planRunning\(\), sideQuestionBusy\(\)\)/);
assert.match(read("../src/main.js"), /Your words are kept in the box/);


// Side questions are saved in History (the owner's pick, 2026-12-16): each
// carries its own conversation id, the question alone, answered in one piece.
{
  const a = sideBody("how far along are you?");
  const b = sideBody("how far along are you?");
  assert.match(a.conversation_id, /^[A-Za-z0-9_-]{8,64}$/);
  assert.notEqual(a.conversation_id, b.conversation_id);
  assert.deepEqual(a.messages, [{ role: "user", content: "how far along are you?" }]);
  assert.equal(a.stream, false);
  assert.equal(sideBody("x", "fixed-id-1234").conversation_id, "fixed-id-1234");
}
console.log("task-progress: ok");
