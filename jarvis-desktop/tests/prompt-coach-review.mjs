/**
 * The prompt coach review of 2026-12-23:
 * words the coach wrote are never tagged "typed" (problem 2), advice about old
 * words closes (5), the recent chat goes in order (6), a clean question says
 * "nothing to flag", and a choice that raised a card says it is waiting.
 */
import assert from "node:assert/strict";
import { boxTagAfter, coachedTag, sentProvenance } from "../src/chat-history.js";
import { historyFor, readCritique } from "../src/prompt-coach-panel.js";
import * as K from "./uikit.mjs";

const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

const mine = [{ question: "q1", answer: "a1", provenance: "typed" }];

await check("the history goes question first, then its answer", () => {
  assert.deepEqual(historyFor([{ question: "q1", answer: "a1" }, { question: "q2", answer: "a2" }])
    .map((t) => t.text), ["q1", "a1", "q2", "a2"]);
});

await check("words the coach wrote are tagged suggestion, never typed", () => {
  assert.equal(coachedTag("typed", mine), "suggestion");
  assert.equal(coachedTag("voice", []), "suggestion");
  assert.equal(coachedTag("suggestion", mine), "suggestion");
});

await check("pasted, clipboard or untagged words are never upgraded", () => {
  assert.equal(coachedTag("pasted", mine), "pasted");
  assert.equal(coachedTag("clipboard", mine), "clipboard");
  assert.equal(coachedTag("typed", [{ provenance: "pasted" }]), "pasted");
  assert.equal(coachedTag("typed", [{ question: "old" }]), "pasted");
});

await check("typing around it does not turn it back into typed", () => {
  assert.equal(boxTagAfter("suggestion", "edit", "and more"), "suggestion");
  assert.equal(boxTagAfter("suggestion", "paste"), "pasted");
  assert.equal(boxTagAfter("suggestion", "clear"), "typed");
  assert.equal(sentProvenance("suggestion", true), "picture_caption");
});

await check("the PC's line for no advice and no rewrite is read", () => {
  const c = readCritique({ coach: { score: 8, clear: true, issues: [], suggestion: "",
    advice_given: false, said: "Nothing here.", suggestion_note: "Strayed." } });
  assert.equal(c.adviceGiven, false);
  assert.equal(c.said, "Nothing here.");
  assert.equal(c.suggestionNote, "Strayed.");
});

/* ── The bar, in a real page ──────────────────────────────────────────── */

const { base, close } = await K.serve();
const browser = await K.launch();

function bridge(data) {
  const core = window.__TAURI__.core;
  const invoke = core.invoke;
  window.__sent = [];
  core.invoke = async (cmd, args) => {
    if (cmd === "get_prompt_coach") {
      return { ok: true, on: true, why: "", label: "Prompt coach", settings: [] };
    }
    if (cmd === "coach_prompt") return { ok: true, coach: data.coach };
    if (cmd === "stream_chat") window.__sent.push(JSON.parse(JSON.stringify(args)));
    return invoke(cmd, args);
  };
}

async function bar(coach) {
  const page = await K.open(browser, base, "index.html", {}, { width: 900, height: 900 });
  await page.addInitScript(bridge, { coach });
  await page.reload();
  await page.locator("#coach-this").waitFor({ state: "visible" });
  return page;
}

const ADVICE = { score: 4, clear: false, issues: [{ what: "w", why: "y", fix: "Say which week." }],
  missing: [], suggestion: "Summarise the report for last week." };

await check("advice closes when the question is edited, and stays after Add this", async () => {
  const page = await bar(ADVICE);
  await page.locator("#prompt").fill("summarise the report");
  await page.locator("#coach-this").click();
  await page.locator("#coach-panel").waitFor({ state: "visible" });
  await page.locator(".coach-fix-chip").click();
  assert.equal(await page.locator("#coach-panel").isVisible(), true, "Add this keeps it");
  await page.locator("#prompt").press("End");
  await page.locator("#prompt").type(" now");
  assert.equal(await page.locator("#coach-panel").isVisible(), false, "an edit closes it");
  await page.close();
});

await check("Send the suggestion empties the box, closes the advice and is not typed", async () => {
  const page = await bar(ADVICE);
  await page.locator("#prompt").fill("summarise the report");
  await page.locator("#coach-this").click();
  await page.locator("#coach-panel").waitFor({ state: "visible" });
  await page.locator(".coach-send-suggestion").click();
  await page.waitForFunction(() => window.__sent.length > 0, null, { timeout: 10000 });
  const sent = JSON.stringify(await page.evaluate(() => window.__sent[0]));
  assert.match(sent, /"provenance":"suggestion"/);
  assert.equal(await page.locator("#prompt").inputValue(), "");
  assert.equal(await page.locator("#coach-panel").isVisible(), false);
  await page.close();
});

await check("nothing to flag says so", async () => {
  const page = await bar({ score: 9, clear: true, issues: [], missing: [], suggestion: "" });
  await page.locator("#prompt").fill("what is nine times nine");
  await page.locator("#coach-this").click();
  await page.locator("#coach-panel").waitFor({ state: "visible" });
  assert.match(await page.locator(".coach-note").innerText(), /Nothing missing that it could see/);
  await page.close();
});

await check("Settings: a choice that raised a card says it is waiting", async () => {
  const view = { ok: true, on: true, why: "", label: "Prompt coach", settings: [{
    key: "counts_as_mine", name: "does a sent suggestion count as your words", value: "no",
    choices: [{ value: "no", name: "No", detail: "d" }, { value: "yes", name: "Yes", detail: "d" }] }] };
  const page = await K.open(browser, base, "settings.html", {}, { width: 900, height: 2000 });
  await page.addInitScript((v) => {
    const core = window.__TAURI__.core;
    const invoke = core.invoke;
    core.invoke = async (cmd, args) => {
      if (cmd === "get_prompt_coach") return v;
      if (cmd === "set_prompt_coach") return { ...v, waiting: true, message: "Waiting for your approval." };
      return invoke(cmd, args);
    };
  }, view);
  await page.reload();
  await page.locator('#coach-groups input[value="yes"]').click();
  await page.waitForFunction(() => /Waiting/.test(document.getElementById("coach-status").textContent));
  assert.equal(await page.locator("#coach-groups input:checked").evaluate((e) => e.value), "no");
  await page.close();
});

await browser.close();
close();

if (fails.length) {
  console.log(`\n${fails.length} failed: ${fails.join("; ")}`);
  process.exit(1);
}
console.log("\nall checks passed");
