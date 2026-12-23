// The step view (2026-12-23): the shared cases both apps run, the words both
// apps use, and that the bar is wired to it. Run: node tests/task-steps.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { GITHUB, OTHER, WORDS } from "../src/step-plain.js";
import { logEntry, taskSteps } from "../src/task-steps.js";

const read = (p) => readFileSync(new URL(p, import.meta.url), "utf8");

const cases = read("./fixtures/task-steps-cases.json");
assert.equal(
  cases,
  read("../../jarvis-client/app/src/test/resources/contract/task-steps-cases.json"),
  "the phone's copy of the cases differs",
);
for (const c of JSON.parse(cases)) assert.deepEqual(taskSteps(c.input), c.view, c.name);

// The phone's words are the same words.
const kt = read("../../jarvis-client/app/src/main/java/com/jarvis/client/net/StepPlain.kt");
const list = (t) => t.map((w) => `"${w}"`).join(", ");
for (const [tool, three] of Object.entries(WORDS)) {
  assert.ok(kt.includes(`"${tool}" to listOf(${list(three)}),`), tool);
}
assert.ok(kt.includes(`val GITHUB: List<String> = listOf(${list(GITHUB)})`));
assert.ok(kt.includes(`val OTHER: List<String> = listOf(${list(OTHER)})`));
// No tool id is ever a word.
for (const three of Object.values(WORDS)) for (const w of three) assert.doesNotMatch(w, /_/);

assert.equal(logEntry({ phase: "answer" }), null);
assert.deepEqual(logEntry({ phase: "tool_finished", tool: "web_search", ok: false }),
  { phase: "tool_finished", tool: "web_search", ok: false });

const html = read("../src/index.html");
assert.match(html, /id="task-steps"/);
// Above the approval card in the page, in its flow: it can never cover it.
assert.ok(html.indexOf('id="task-steps"') < html.indexOf('id="approval"'));
assert.doesNotMatch(read("../src/style.css").match(/\.task-steps\s*\{[^}]*\}/)[0], /position:\s*(absolute|fixed|sticky)/);
assert.match(read("../src/main.js"), /paintTaskSteps\(/);

console.log("task-steps: ok");
