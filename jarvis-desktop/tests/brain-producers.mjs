/**
 * The Brain window, fed what the backend's own modules really produce.
 *
 * Five things the 2026-09-23 audit found this window reading wrongly or not
 * at all:
 *
 * - Compute read plan / gpu / vram_total_mb / gpu_layers / context / note,
 *   and jarvis_compute.Plan.as_dict() sends none of them - so the pane always
 *   said "No compute plan reported".
 * - Models ignored the `speed` block (speed-record.patch) that JARVIS-API.md
 *   says to show, and had no way to install a model, which the phone has.
 * - The rush latch's quoted words were read as `phrase`; the phone read
 *   `quote`. jarvis_content_risk is only on the owner's PC, so both are read.
 * - The job list read only this window's field names; the phone's
 *   (label, capabilities, private) now read too. (The undo shelf is retired.)
 *
 * The compute plan and the speed block are not hand-written here: they are
 * made by running the REAL backend modules (backend/rebuilt/jarvis_compute.py,
 * backend/jarvis_speed.py) with Python, so a renamed key on either side fails
 * this test. It skips those two, loudly, when no Python interpreter is here.
 */
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as K from "./uikit.mjs";
import { pythonFor } from "./lib/python.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const BACKEND = join(HERE, "..", "..", "backend");

/** The interpreter both producers need, resolved once (`python3`, else
 *  `python` - see tests/lib/python.mjs). */
const PY = pythonFor(BACKEND);

// jarvis_compute.plan() with two cards, the owner's planned setup.
const PLAN = PY.run(`
import json
from unittest import mock
import jarvis_compute as C
cards = [C.Device(0, "NVIDIA GeForce RTX 2080 SUPER", 8192, 1944),
         C.Device(1, "NVIDIA GeForce RTX 2060", 12288, 11000)]
with mock.patch.object(C, "devices", return_value=cards):
    print(json.dumps(C.plan("qwen3:8b").as_dict()))
`);

// jarvis_speed.view() after one real answer (kept in memory only) and one
// explicit model-switch measurement in speed.jsonl. LOG-02: there is no
// per-answer history; old answer rows on disk are ignored.
const SPEED = PY.run(`
import json, os, tempfile
from pathlib import Path
import jarvis_speed as S
log = S.SpeedLog(Path(tempfile.mkdtemp()) / "speed.jsonl")
log.append({"kind": "switch", "old_model": "llama3.1:8b", "new_model": "qwen3:8b",
            "old_tokens_per_s": 21.0, "new_tokens_per_s": 19.0, "old_source": "measured"})
S.clear_memory()
clock = [0.0]
m = S.Meter("qwen3:8b", clock=lambda: clock[0])
def chunk(text):
    return ("data: " + json.dumps({"choices": [{"delta": {"content": text}}]}) + "\\n\\n").encode()
clock[0] = 0.2
m.feed(chunk("one "))
clock[0] = 1.0
m.feed(chunk("two"))
m.feed(("data: " + json.dumps({"choices": [], "usage": {
    "prompt_tokens": 4000, "prompt_tokens_details": {"cached_tokens": 3600},
    "completion_tokens": 31}}) + "\\n\\n").encode())
m.finish(gpu=lambda _: 100, background=False)
print(json.dumps(S.view(log=log, current="qwen3:8b")))
`);

// The same after a restart: memory is empty and an old answer row left on
// disk is not shown as history. The explicit switch measurement still is.
const SPEED_RESTART = PY.run(`
import json, tempfile
from pathlib import Path
import jarvis_speed as S
log = S.SpeedLog(Path(tempfile.mkdtemp()) / "speed.jsonl")
log.path.write_text(json.dumps({"kind": "answer", "model": "qwen3:8b", "at": 1700000000,
                                "first_word_ms": 800, "words_per_s": 14.2,
                                "tokens_per_s": 19.0, "total_ms": 1200}) + "\\n", encoding="utf-8")
S.clear_memory()
print(json.dumps(S.view(log=log, current="qwen3:8b")))
`);

const { base, close } = await K.serve();
const browser = await K.launch();
const fails = [];
const check = async (name, fn) => {
  try { await fn(); PY.noteRan(); console.log(`ok    ${name}`); }
  catch (e) {
    if (PY.caught(name, e)) return; // counted and printed as a skip, not a pass or a failure
    fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`);
  }
};
const SIZE = { width: 1180, height: 900 };

async function tab(id, brain) {
  const page = await K.open(browser, base, "brain.html", { brain: { ...K.BRAIN, ...brain } }, SIZE);
  await page.locator(`#tab-${id}`).click();
  await page.waitForTimeout(300);
  return page;
}

/* ── Compute ─────────────────────────────────────────────────────────────── */

await check("Compute shows the real plan, not 'No compute plan reported'", async () => {
  if (!PLAN) return PY.skip("Compute shows the real plan, not 'No compute plan reported'");
  const page = await tab("faculties", { compute: PLAN });
  const text = await page.locator("#compute").innerText();
  await page.close();
  assert.doesNotMatch(text, /No compute plan reported/);
  assert.match(text, /qwen3:8b/, "the model the plan is for");
  // Everyday chat stays on the 2080 SUPER. It used to go to the card with the
  // most FREE memory - the slower 2060 12 GB - which is what this test once
  // asserted; jarvis_compute now picks the monitor's card, else nvidia-smi's
  // first (docs/MODEL-TOPOLOGY.md, docs/SECOND-CARD.md).
  assert.match(text, /graphics card 0/, "where it runs, in words (text_on)");
  assert.doesNotMatch(text, /graphics card 1/, "everyday chat went to the second card");
  assert.match(text, /RTX 2060/, "the cards");
  assert.match(text, /everyday chat on the NVIDIA GeForce RTX 2080 SUPER/, "the plan's own why");
});

await check("CONTROL: a plan with no card measured says it is a guess", async () => {
  if (!PLAN) return PY.skip("CONTROL: a plan with no card measured says it is a guess");
  const guess = { ...PLAN, devices: [], simulated: true, total_mb: 0, text_on: "cpu" };
  const page = await tab("faculties", { compute: guess });
  const text = await page.locator("#compute").innerText();
  await page.close();
  assert.match(text, /this is a guess/);
  assert.match(text, /the processor/);
});

/* ── Models: speed, and installing one ───────────────────────────────────── */

const MODELS = { ...K.BRAIN.models, speed: SPEED };

await check("Models shows the current answer's speed from memory, not a retained history", async () => {
  if (!SPEED) return PY.skip("Models shows the current answer's speed from memory, not a retained history");
  assert.deepEqual(SPEED.by_model, {}, "no by_model history should be built");
  assert.equal(SPEED.slowdown, null, "no slowdown comparison without history");
  const page = await tab("faculties", { models: MODELS });
  const text = await page.locator("#models").innerText();
  await page.close();
  assert.match(text, /Last answer: 1\.0 s, 39 tokens a second, no cloud cost recorded\./);
  assert.doesNotMatch(text, /Recent answers:/, "it should not claim a kept answer history");
  assert.doesNotMatch(text, /slower than the 20 before them/, "no slowdown from history");
  assert.ok(SPEED.last_switch_note && text.includes(SPEED.last_switch_note.trim()),
    "the backend's own old-vs-new sentence, word for word");
});

await check("Models shows no answer history after a restart, even with an old answer row on disk", async () => {
  if (!SPEED_RESTART) return PY.skip("Models shows no answer history after a restart, even with an old answer row on disk");
  assert.deepEqual(SPEED_RESTART.recent, [], "no current answer after a restart");
  assert.deepEqual(SPEED_RESTART.by_model, {}, "no by_model history");
  assert.equal(SPEED_RESTART.last_answer_note, null, "no last-answer line");
  const page = await tab("faculties", { models: { ...K.BRAIN.models, speed: SPEED_RESTART } });
  const text = await page.locator("#models").innerText();
  await page.close();
  assert.doesNotMatch(text, /Recent answers:|Last answer:/, "an old answer row was shown as a speed line");
});

await check("Install sends the typed name, and only asks", async () => {
  const page = await tab("faculties", {});
  await page.locator("#model-install-ref").fill("  llama3.1:8b  ");
  await page.locator("#model-install").click();
  await page.waitForTimeout(300);
  const calls = await page.evaluate(() => window.__calls);
  const text = await page.locator("#models").innerText();
  await page.close();
  const sent = calls.find((c) => c[0] === "brain_model");
  assert.ok(sent, "brain_model was never called");
  assert.equal(sent[1].action, "install");
  assert.equal(sent[1].reference, "llama3.1:8b");
  assert.match(text, /Waiting for your approval: installing llama3\.1:8b/);
});

// AP-3 (audit 3): the "Waiting for your approval" line cleared only on a
// `model` event. A card denied or left to expire brings none, so the line
// kept claiming a card was waiting that no longer existed. The phone drops
// it when the card leaves /api/pending (JarvisRuntime.noteModelRequest).
const MODEL_CARD = { id: "gate-model-1", action: "install_model", tier: "ask",
                     detail: { reference: "llama3.1:8b" }, created: 1 };

async function installAsked(page) {
  // The click raises exactly one new card: the one the line is about.
  await page.evaluate((card) => { window.__pendingNow = [card]; }, MODEL_CARD);
  await page.locator("#model-install-ref").fill("llama3.1:8b");
  await page.locator("#model-install").click();
  await page.waitForTimeout(300);
  await page.evaluate((card) => window.__emit("approvals-changed", { count: 1, items: [card] }), MODEL_CARD);
  await page.waitForTimeout(100);
}
const cardGone = (page) => page.evaluate(() => {
  window.__pendingNow = [];
  window.__emit("approvals-changed", { count: 0, items: [] });
});
const modelsText = (page) => page.locator("#models").innerText();

await check("the waiting line goes when its card leaves the queue unanswered here, and says denied or ran out of time", async () => {
  const page = await tab("faculties", {});
  await installAsked(page);
  const before = await modelsText(page);
  await cardGone(page);
  await page.waitForTimeout(3600); // the grace an approval's `model` event gets
  const after = await modelsText(page);
  await page.close();
  assert.match(before, /Waiting for your approval: installing llama3\.1:8b/);
  assert.doesNotMatch(after, /Waiting for your approval/, "the line still claims a card is waiting");
  assert.match(after, /installing llama3\.1:8b is no longer waiting: it was denied or ran out of time/);
});

await check("a card denied on this PC says denied, at once", async () => {
  const page = await tab("faculties", {});
  await installAsked(page);
  await page.evaluate((id) => window.__emit("approval-resolved", { id, approved: false }), MODEL_CARD.id);
  await cardGone(page);
  await page.waitForTimeout(200);
  const after = await modelsText(page);
  await page.close();
  assert.doesNotMatch(after, /Waiting for your approval/);
  assert.match(after, /You denied installing llama3\.1:8b\. Nothing changed\./);
});

await check("CONTROL: an approval's `model` event clears the line and says nothing about denying", async () => {
  const page = await tab("faculties", {});
  await installAsked(page);
  await cardGone(page);
  await page.evaluate(() => window.__emit("jarvis-event", { kind: "model", data: {} }));
  await page.waitForTimeout(3600);
  const after = await modelsText(page);
  await page.close();
  assert.doesNotMatch(after, /Waiting for your approval/);
  assert.doesNotMatch(after, /denied/);
});

await check("CONTROL: while its card is still in the queue, the line stays", async () => {
  const page = await tab("faculties", {});
  await installAsked(page);
  // Another card comes and goes; the model's own card is still there.
  await page.evaluate((card) => window.__emit("approvals-changed", { count: 1, items: [card] }), MODEL_CARD);
  await page.waitForTimeout(3600);
  const after = await modelsText(page);
  await page.close();
  assert.match(after, /Waiting for your approval: installing llama3\.1:8b/);
});

await check("Install with nothing typed sends nothing", async () => {
  const page = await tab("faculties", {});
  await page.locator("#model-install").click();
  await page.waitForTimeout(200);
  const calls = await page.evaluate(() => window.__calls);
  await page.close();
  assert.ok(!calls.some((c) => c[0] === "brain_model"), "an empty install was sent");
});

await check("CONTROL: there is no catalogue - no list of models that could be installed", async () => {
  const page = await tab("faculties", {});
  const lists = await page.locator("#models datalist, #models select").count();
  await page.close();
  assert.equal(lists, 0);
});

/* ── Models: no "Use" on a model that cannot chat ────────────────────────── */

// Play tester, 2026-09-27: "Use" was offered on nomic-embed-text, a model
// that only turns text into numbers for memory search. Switching to it would
// leave Atlas unable to answer anything.
const modelRow = (page, ref) =>
  page.locator("#models .row-item").filter({ has: page.locator(".row-title", { hasText: ref }) });

await check("an embedding model has no Use, and says why", async () => {
  const page = await tab("faculties", {});
  const embed = modelRow(page, "nomic-embed-text");
  const embedButtons = await embed.locator("button").allInnerTexts();
  const embedText = await embed.innerText();
  const chatButtons = await modelRow(page, "llama3.1:8b").locator("button").allInnerTexts();
  await page.close();
  assert.deepEqual(embedButtons, [], "Use offered on an embedding model");
  assert.match(embedText, /for memory search only - it cannot chat/);
  assert.deepEqual(chatButtons, ["Use"], "a chat model lost its Use");
});

await check("...in the real route's shape too: bare names, no family", async () => {
  // gpu-offload.patch: `installed` is MM.installed(), a list of names.
  const models = { available: true, current: "qwen3:8b",
    installed: ["qwen3:8b", "llama3.1:8b", "mxbai-embed-large", "all-minilm", "bge-m3"] };
  const page = await tab("faculties", { models });
  const uses = {};
  for (const ref of models.installed.slice(1)) {
    uses[ref] = (await modelRow(page, ref).locator("button").allInnerTexts()).includes("Use");
  }
  await page.close();
  assert.deepEqual(uses, { "llama3.1:8b": true, "mxbai-embed-large": false,
    "all-minilm": false, "bge-m3": false });
});

await check("Ollama's own capabilities list wins over the name", async () => {
  const models = { available: true, current: "qwen3:8b", installed: [
    { ref: "qwen3:8b", capabilities: ["completion", "tools"] },
    { ref: "my-embedder", capabilities: ["embedding"] },
    { ref: "embed-chat-tuned", capabilities: ["completion"] }] };
  const page = await tab("faculties", { models });
  const a = await modelRow(page, "my-embedder").locator("button").allInnerTexts();
  const b = await modelRow(page, "embed-chat-tuned").locator("button").allInnerTexts();
  await page.close();
  assert.deepEqual(a, []);
  assert.deepEqual(b, ["Use"]);
});

/* ── Rush latch: `quote` as well as `phrase` ─────────────────────────────── */

await check("a rush latch whose words come as `quote` shows them", async () => {
  const risk = { ...K.BRAIN.content_risk,
    rush: { quote: "approve it now, no time", source: "tool:web_fetch" } };
  // The strip is at the top of every view, so the default one will do.
  const page = await tab("memory", { content_risk: risk });
  const strip = await page.locator("#rush-strip").innerText();
  await page.close();
  assert.match(strip, /approve it now, no time/);
});

/* ── Jobs: the phone's field names (the Undo shelf is retired) ────────────────────────── */

await check("jobs in the phone's field names still read, and the retired Undo shelf is gone", async () => {
  // 2026-12-13: the Undo shelf left Brain > Work; a change is put back from
  // the Undo button under the answer that made it (undo-change.js).
  const jobs = { available: true, jobs: [
    { id: "pj", label: "weekly digest", state: "running", capabilities: ["memory.read"],
      private: true, progress: 0.5 }] };
  const page = await tab("tasks", { jobs });
  // ATTENTION-FIRST (2026-11-04): a job nothing is waiting on is folded under
  // the "Quiet / healthy" bar, so its row is hidden until the bar is opened.
  const bar = page.locator("#jobs .quiet-bar");
  assert.equal(await bar.getAttribute("aria-expanded"), "false",
    "a quiet job starts folded, not expanded");
  await bar.click();
  assert.equal(await bar.getAttribute("aria-expanded"), "true",
    "the quiet bar opens when clicked");
  const work = await page.locator("#jobs").innerText();
  const shelves = await page.locator("#undo, #undo-card").count();
  await page.close();
  assert.equal(shelves, 0, "Brain > Work no longer draws the Undo shelf");
  assert.match(work, /memory\.read/);
  assert.match(work, /50% done/);
  assert.match(work, /private/);
});

await browser.close();
close();
console.log(PY.summary());
console.log(fails.length ? `\n${fails.length} failed: ${fails.join(", ")}` : "\nBrain reads what the backend sends");
process.exit(fails.length ? 1 : 0);
