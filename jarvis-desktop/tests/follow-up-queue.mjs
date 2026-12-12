/**
 * Follow-up messages queued while Atlas answers (2026-12-11), desktop half.
 * The rules are the same as the phone's FollowUpQueue.kt (FollowUpQueueTest).
 * The pure queue is read straight out of jarvis_hud.html between its
 * FQ-PURE markers, so the page and the test cannot drift. Pure node.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const HERE = dirname(fileURLToPath(import.meta.url));
const html = readFileSync(join(HERE, "..", "src", "jarvis_hud.html"), "utf8");
const m = /\/\*FQ-PURE-BEGIN\*\/([\s\S]*?)\/\*FQ-PURE-END\*\//.exec(html);
assert.ok(m, "the page has no FQ-PURE block");
const { fqCreate, FQ_WORDS, FQ_MAX_ITEMS, FQ_MAX_CHARS } =
  new Function(m[1] + "\nreturn { fqCreate, FQ_WORDS, FQ_MAX_ITEMS, FQ_MAX_CHARS };")();

let failed = 0;
const check = (name, fn) => {
  try { fn(); console.log(`ok    ${name}`); } catch (e) { failed++; console.log(`FAIL  ${name}\n      ${e.message}`); }
};
const q = (...w) => { const x = fqCreate(); w.forEach(t => x.add(t, "typed")); return x; };

check("messages wait in order and go one at a time", () => {
  const x = q("first", "second");
  assert.equal(x.takeNext().text, "first");
  assert.equal(x.takeNext().text, "second");
  assert.equal(x.takeNext(), null);
});
check("a message handed over is never in the list again", () => {
  const x = q("only");
  x.takeNext();
  assert.equal(x.items.length, 0);
  x.holdFor("failed"); x.resume();
  assert.equal(x.takeNext(), null);
});
for (const why of ["stopped", "failed", "offline"]) {
  check(`${why} holds the list until the owner resumes`, () => {
    const x = q("a", "b");
    x.holdFor(why);
    assert.equal(x.beginRun(), false);
    assert.equal(x.takeNext(), null);
    assert.equal(x.items.length, 2);
    assert.ok(FQ_WORDS.paused[why]);
    x.resume();
    assert.equal(x.takeNext().text, "a");
  });
}
check("holding an empty list holds nothing back", () => {
  const x = fqCreate();
  x.holdFor("stopped");
  assert.equal(x.pause, "");
  assert.equal(x.add("later", "typed"), "added");
  assert.equal(x.beginRun(), true);
});
check("removing the last waiting message clears the hold", () => {
  const x = q("a");
  x.holdFor("stopped");
  assert.equal(x.remove(x.items[0].id).text, "a");
  assert.equal(x.pause, "");
  assert.equal(x.remove(1), null);
});
check("five wait; blanks and very long messages are refused", () => {
  const x = q("1", "2", "3", "4", "5");
  assert.equal(FQ_MAX_ITEMS, 5);
  assert.equal(x.add("6", "typed"), "full");
  assert.equal(fqCreate().add("   ", "typed"), "empty");
  assert.equal(fqCreate().add("x".repeat(FQ_MAX_CHARS + 1), "typed"), "too-long");
});
check("a second run cannot start while one is running", () => {
  const x = q("a", "b");
  assert.equal(x.beginRun(), true);
  assert.equal(x.beginRun(), false);
  x.endRun();
  assert.equal(x.beginRun(), true);
});
check("a pasted message keeps its tag; a fresh chat clears the list", () => {
  const x = fqCreate();
  x.add("p", "pasted");
  assert.equal(x.items[0].provenance, "pasted");
  x.holdFor("stopped"); x.clear();
  assert.deepEqual([x.items.length, x.pause, x.running], [0, "", false]);
});
check("the limits and words match the phone's file", () => {
  const kt = readFileSync(join(HERE, "..", "..", "jarvis-client", "app", "src", "main", "java", "com", "jarvis", "client", "net", "FollowUpQueue.kt"), "utf8");
  assert.ok(kt.includes(`MAX_ITEMS = ${FQ_MAX_ITEMS}`));
  assert.ok(kt.includes(`MAX_CHARS = ${FQ_MAX_CHARS}`));
  assert.ok(kt.includes(FQ_WORDS.full));
  assert.ok(kt.includes(FQ_WORDS.tooLong));
  assert.ok(kt.includes(FQ_WORDS.paused.offline));
});
check("the page wires Stop, the list, and the drain", () => {
  for (const needle of ['id="stop"', 'id="followups"', "async function fqDrain", "async function sendOrQueue", 'SEND_RESULT = "ok"',
    '$("stop").addEventListener("click", stopAnswer)', "if(text && (SEND_INFLIGHT || FQ.running)"]) {
    assert.ok(html.includes(needle), `page lacks: ${needle}`);
  }
});
check("the three copies of the page are identical", () => {
  const a = readFileSync(join(HERE, "..", "..", "backend", "jarvis_hud.html"), "utf8");
  const b = readFileSync(join(HERE, "..", "..", "jarvis-backend", "jarvis_hud.html"), "utf8");
  assert.equal(a, html); assert.equal(b, html);
});
if (failed) { console.log(`\n${failed} failed`); process.exit(1); }
console.log("\nall follow-up queue checks passed");
