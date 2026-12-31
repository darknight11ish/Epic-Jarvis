/**
 * The local answer check, desktop half (2026-12-11, the owner's choices:
 * "local self-check first" and "show the exact words before every cloud send").
 *
 * cloud-check.js is a port of backend/jarvis_cloud_check.py. This runs the
 * SHARED cases (backend/cloud_check_cases.json, written from the Python) through
 * it, so a change in one language that is not made in the other fails here and
 * in backend/test_cloud_check.py / the phone's CloudCheckTest. Pure node.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { answerVerdict, NOT_SENT } from "../src/cloud-check.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");
const cases = JSON.parse(readFileSync(join(HERE, "..", "..", "backend", "cloud_check_cases.json"), "utf8")).cases;

let failed = 0;
const check = (name, fn) => {
  try { fn(); console.log(`ok    ${name}`); } catch (e) { failed++; console.log(`FAIL  ${name}\n      ${e.message}`); }
};

for (const c of cases) {
  check(`shared case: ${c.name}`, () => {
    const v = answerVerdict("q", c.answer, c.finish_reason);
    assert.equal(v.ok, c.ok);
    assert.equal(v.reason, c.reason);
    assert.equal(v.words, c.words);
  });
}
check("never throws on junk", () => {
  assert.equal(answerVerdict(null, null).reason, "empty");
  assert.equal(answerVerdict(undefined, { toString() { throw new Error("x"); } }).ok, false);
});
check("the never-sent list is the Python's, word for word", () => {
  const py = readFileSync(join(HERE, "..", "..", "backend", "jarvis_cloud_check.py"), "utf8");
  for (const item of NOT_SENT) assert.ok(py.includes(`"${item}"`), `Python lacks: ${item}`);
  assert.equal(NOT_SENT.length, 6);
});
check("the bar's card words: draws with textContent, sends only on Send it, no auto yes", () => {
  const js = read("src/main.js");
  assert.ok(js.includes('import { answerVerdict, NOT_SENT } from "./cloud-check.js"'));
  assert.match(js, /cloudConfirmWords\.textContent = state\.lastPrompt/);
  const tryFn = js.slice(js.indexOf("function tryCloudModel()"), js.indexOf("function sendToCloud()"));
  assert.ok(!tryFn.includes("send("), "the first tap sends before the words are confirmed");
  const sendFn = js.slice(js.indexOf("function sendToCloud()"), js.indexOf("function cancelCloudSend()"));
  assert.match(sendFn, /cloudYes: true/);
});
check("the HUD page: no automatic cloud_yes, a one-shot set only by Send it, words via textContent", () => {
  const h = read("src/jarvis_hud.html");
  assert.ok(!/if\(S\.cloudEscalate\) body\.cloud_yes = true/.test(h), "the automatic yes is back");
  assert.match(h, /if\(S\.cloudYesOnce\)\{ body\.cloud_yes = true; body\.cloud_tap = true; S\.cloudYesOnce = false; \}/);
  assert.match(h, /words\.textContent = question/);
  assert.match(h, /This exact text would be sent to the cloud:/);
});
check("the three surfaces say the same card sentence", () => {
  const sentence = "This exact text would be sent to the cloud:";
  assert.ok(read("src/index.html").includes(sentence));
  assert.ok(read("src/jarvis_hud.html").includes(sentence));
});
check("the HUD page twins match", () => {
  const a = read("src/jarvis_hud.html");
  assert.equal(readFileSync(join(HERE, "..", "..", "backend", "jarvis_hud.html"), "utf8"), a);
  assert.equal(readFileSync(join(HERE, "..", "..", "jarvis-backend", "jarvis_hud.html"), "utf8"), a);
});
check("\"Think harder and try again\": the same words on both apps, once, local only", () => {
  // The local second try (2026-12-13): shown under a FAILED answer before any
  // cloud offer, once per question, and it never sends cloud_yes.
  const kt = readFileSync(join(HERE, "..", "..", "jarvis-client", "app", "src", "main", "java", "com", "jarvis",
    "client", "net", "CloudCheck.kt"), "utf8");
  const words = /const val THINK_AGAIN = "([^"]+)"/.exec(kt)?.[1];
  assert.equal(words, "Think harder and try again");
  assert.ok(read("src/index.html").includes(`id="think-again-try">${words}</button>`));
  const js = read("src/main.js");
  const fn = js.slice(js.indexOf("function thinkAgain()"), js.indexOf("if (dom.thinkAgainTry)"));
  assert.match(fn, /send\(again, asked, \{ think: true \}\)/);
  assert.ok(!fn.includes("cloudYes"), "the local second try must never ask for the cloud");
  assert.match(js, /state\.lastThought = Boolean\(think\)/);
  assert.match(js, /!state\.lastThought/);
  assert.match(js, /\.\.\.\(think \? \{ think: true \} : \{\}\)/);
});
console.log(failed ? `\n${failed} failed` : "\nThe cloud check holds");
process.exit(failed ? 1 : 0);
