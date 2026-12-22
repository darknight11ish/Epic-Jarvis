/**
 * Automatic learning, on the Brain's Memory tab (JARVIS-API.md section 19;
 * src/auto-learn.js, brain.js "Automatic learning",
 * src-tauri/src/brain/auto_learn.rs).
 *
 * What must hold (section 5 of the contract, and the rules around it):
 * - "Learn automatically" (on by default) and "Also remember sensitive
 *   topics automatically" (off by default), in the contract's words, next
 *   to the learning switch;
 * - either ON raises a card and shows "Waiting for your approval" until the
 *   card leaves the queue - a card raised on the phone too; OFF is
 *   immediate; ON is greyed (and held in Rust) on a stale link, OFF never;
 * - "Saved automatically": newest first, the fact, when, a "said aloud"
 *   mark for voice, Forget on each after a confirm, and "Load older";
 * - on `memory_saved` ({ids} only) a quiet line, "Jarvis remembered 2
 *   things", that opens those facts, with Forget on each (2026-09-25) -
 *   never the fact's words before it is opened, never a pop-up;
 * - a card that stayed a card says why, in the PC's words;
 * - "Windows Hello for memory lists and chat history" hides this list too.
 *
 * Two halves, like history.mjs: the pure module, then the Brain window in a
 * real browser on the uikit mock. The answers are the contract's shapes
 * (section 4); the backend is built to the same contract in parallel.
 * CONTROL checks read the Rust.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import {
  addPage,
  AUTO_DETAIL,
  AUTO_LABEL,
  AUTO_OFF,
  cardReason,
  EMPTY,
  factMeta,
  FORGOTTEN,
  forgetQuestion,
  HISTORY_NOTE,
  FORGET_ERASE_NOTE,
  lastLine,
  lastLineNow,
  LEARNING_OFF_NOTE,
  olderThan,
  QUIET_EMPTY,
  QUIET_LIST_TITLE,
  QUIET_MARK,
  QUIET_MISSING,
  readAuto,
  readQuiet,
  refreshRows,
  rememberedLine,
  saidAgainWords,
  saidLine,
  savedIds,
  UNQUIET_LABEL,
  PARAPHRASE_DETAIL,
  PARAPHRASE_LABEL,
  REWORDED_MARK,
  REWORDED_TITLE,
  SENSITIVE_DETAIL,
  SENSITIVE_LABEL,
  SENSITIVE_NEEDS_AUTO,
  stillOffLine,
  SWITCHES,
} from "../src/auto-learn.js";
import * as K from "./uikit.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");

const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

const NOW = Math.floor(Date.now() / 1000);
/** `n` auto-saved facts, one a minute apart, newest first. */
function many(n, extra = () => ({})) {
  return Array.from({ length: n }, (_, i) => ({
    id: 100 + i, text: `Fact number ${i}.`, saved_at: NOW - 60 * (i + 1) + 0.25,
    provenance: "typed", device: i % 2 ? "phone" : "desktop", ...extra(i),
  }));
}
const LIST = {
  auto: true, auto_sensitive: false,
  facts: [
    { id: 12, text: "Is building Jarvis, a local assistant.", saved_at: NOW - 300.5,
      provenance: "typed", device: "desktop" },
    { id: 11, text: "Prefers tea to coffee.", saved_at: NOW - 7200,
      provenance: "voice", device: "phone" },
  ],
};

/* ── The pure module ───────────────────────────────────────────────────── */

await check("the wording is the contract's, word for word (section 5)", async () => {
  assert.equal(AUTO_LABEL, "Learn automatically");
  assert.equal(AUTO_DETAIL, "Jarvis saves facts about you and your projects from what you type or say " +
    "to it - never from web pages, emails, documents or notes. You can forget any of them here.");
  assert.equal(SENSITIVE_LABEL, "Also remember sensitive topics automatically");
  assert.equal(SENSITIVE_DETAIL, "Health, money, and private details about other people. When this " +
    "is off, Jarvis asks you first. Passwords, PINs, account and ID numbers, birthdays, phone numbers and email addresses always wait for your yes.");
  assert.equal(rememberedLine(2), "Atlas remembered 2 things");
  assert.equal(rememberedLine(1), "Atlas remembered 1 thing");
  assert.equal(rememberedLine(0), "");
  assert.equal(SWITCHES.auto.action, "learning_auto_enable");
  assert.equal(SWITCHES.sensitive.action, "learning_sensitive_enable");
  // 2026-11-02 (option C1): the third switch, off by default, and the mark a
  // fact saved under it carries.
  assert.equal(PARAPHRASE_LABEL, "Save facts even when Jarvis had to reword them");
  assert.equal(SWITCHES.paraphrase.action, "learning_paraphrase_enable");
  assert.equal(SWITCHES.paraphrase.command, "brain_memory_learning_paraphrase");
  assert.equal(REWORDED_MARK, "Jarvis's own words");
  assert.match(REWORDED_TITLE, /may not say what you said/);
});

await check("the list is read as the PC sends it; a switch is on only when the PC says true", async () => {
  const v = readAuto(LIST);
  assert.equal(v.available, true);
  assert.equal(v.auto, true);
  assert.equal(v.sensitive, false);
  assert.deepEqual(v.facts[0], { id: 12, text: "Is building Jarvis, a local assistant.",
    savedAt: NOW - 300.5, provenance: "typed", device: "desktop", saidAgain: 0, trueFrom: "", said: "", quiet: false,
    reworded: false });
  // 2026-11-02: a fact saved in Jarvis's own words carries the mark's flag,
  // and the switch (off unless the PC says true) rides on the list too.
  const reworded = readAuto({ auto: true, paraphrase: true,
    facts: [{ id: 9, text: "Owner works at Google", saved_at: NOW - 10, reworded: true }] });
  assert.equal(reworded.facts[0].reworded, true);
  assert.equal(reworded.paraphrase, true);
  assert.equal(readAuto(LIST).paraphrase, false);
  // Missing or damaged: off, never assumed on.
  const bare = readAuto({ facts: [] });
  assert.equal(bare.auto, false);
  assert.equal(bare.sensitive, false);
  assert.equal(readAuto({ auto: "yes", facts: [] }).auto, false);
  // A row without a whole-number id cannot be forgotten, so it is not shown.
  assert.equal(readAuto({ facts: [{ id: "12", text: "x" }, { text: "y" }] }).facts.length, 0);
  const hidden = readAuto({ auto: true, facts: [], hidden: true, hidden_count: 4 });
  assert.equal(hidden.hidden, true);
  assert.equal(hidden.hiddenCount, 4);
});

await check("the switches come from GET /api/memory/learning, else from the list, else it says so", async () => {
  const STATUS = { enabled: false, auto: false, auto_sensitive: true, auto_waiting: true,
                   sensitive_waiting: false, auto_last: null, sensitive_last: null };
  // The learning route wins over the list's own copy.
  const v = readAuto(LIST, STATUS);
  assert.equal(v.switches, true);
  assert.equal(v.auto, false);
  assert.equal(v.sensitive, true);
  assert.equal(v.autoWaiting, true);
  assert.equal(v.sensitiveWaiting, false);
  assert.equal(v.learning, false);
  assert.equal(v.facts.length, 2);
  // An older PC without the route (Rust: {available: false}), or a failed
  // read (null): the list's `auto` / `auto_sensitive`.
  for (const status of [{ available: false }, null]) {
    const f = readAuto(LIST, status);
    assert.equal(f.switches, true);
    assert.equal(f.auto, true);
    assert.equal(f.autoWaiting, false);
    assert.equal(f.learning, null);
  }
  // Neither: the phone's words.
  const none = readAuto({ available: false }, { available: false });
  assert.equal(none.switches, false);
  assert.equal(none.available, false);
  assert.equal(none.why, "Your PC's Jarvis does not have automatic learning yet.");
  // A list that could not be read, with the route there: switches, no facts.
  const noList = readAuto(null, STATUS);
  assert.equal(noList.switches, true);
  assert.deepEqual(noList.facts, []);
});

await check("memory_saved carries ids only, and only whole numbers count", async () => {
  assert.deepEqual(savedIds({ ids: [3, 4] }), [3, 4]);
  assert.deepEqual(savedIds({ ids: [3, "4", 5.5, null] }), [3]);
  assert.deepEqual(savedIds({}), []);
  assert.deepEqual(savedIds(null), []);
});

await check("paging: the next page goes under, never twice, and asks from the oldest shown", async () => {
  const first = readAuto({ ...LIST, facts: many(3) }).facts;
  const rows = addPage(first, [first[2], ...readAuto({ ...LIST, facts: many(5) }).facts.slice(3)]);
  assert.deepEqual(rows.map((r) => r.id), [100, 101, 102, 103, 104]);
  assert.equal(olderThan(first), NOW - 180 + 0.25);
  assert.equal(olderThan([]), null);
  // The re-read keeps older pages under a full first page, drops them under a short one.
  const page = readAuto({ ...LIST, facts: many(30) }).facts;
  const older = readAuto({ ...LIST, facts: many(32) }).facts.slice(30);
  assert.equal(refreshRows([...page, ...older], page, 30, true).rows.length, 32);
  assert.deepEqual(refreshRows([...page, ...older], page.slice(0, 3), 30, true),
    { rows: page.slice(0, 3), more: false });
});

await check("a row says when and where; Forget asks today's question; a card says why", async () => {
  // History's device names, as the phone says them (FIXLIST 9).
  assert.equal(factMeta({ savedAt: NOW - 120, device: "phone" }, NOW * 1000), "2 min ago · from the phone");
  assert.equal(factMeta({ savedAt: NOW - 120, device: "desktop" }, NOW * 1000), "2 min ago · from the PC");
  assert.equal(factMeta({ savedAt: NOW - 120, device: "hud" }, NOW * 1000), "2 min ago · from the HUD");
  assert.equal(factMeta({ savedAt: NOW - 30, device: "" }, NOW * 1000), "just now");
  // Memory idea 3: how often the owner said it again, after where.
  assert.equal(factMeta({ savedAt: NOW - 120, device: "phone", saidAgain: 3 }, NOW * 1000),
    "2 min ago · from the phone · said again 3 times");
  assert.equal(factMeta({ savedAt: NOW - 30, device: "", saidAgain: 1 }, NOW * 1000),
    "just now · said again once");
  const again = readAuto({ facts: [
    { id: 1, text: "a", saved_at: NOW, said_again: { count: 2, last: NOW } },
    { id: 2, text: "b", saved_at: NOW },
    { id: 3, text: "c", saved_at: NOW, said_again: { count: "2" } },
    { id: 4, text: "d", saved_at: NOW, said_again: { count: -1 } },
  ] }).facts;
  assert.deepEqual(again.map((f) => f.saidAgain), [2, 0, 0, 0]);
  assert.equal(saidAgainWords(0), "");
  // Both apps' Forget words (FIXLIST 25); the question itself stays
  // (the owner's decision 24).
  assert.equal(forgetQuestion({ text: "Prefers tea." }),
    "Stop recalling this?\n\nPrefers tea.\n\nAtlas keeps a record that it once knew this, but will not use it " +
    "again. This cannot be undone.");
  assert.equal(FORGOTTEN, "Forgotten. Jarvis will not use it again.");
  assert.equal(cardReason({ auto_reason: "from pasted text" }), "Not saved automatically: from pasted text");
  assert.equal(cardReason({}), "");
});

await check("\"Your words\" and \"Kept quiet\": read from the PC, never guessed (2026-12-13)", async () => {
  const v = readAuto({ facts: [
    { id: 1, text: "Prefers tea.", saved_at: NOW, said: "  I always drink tea, never coffee  ", quiet: true },
    { id: 2, text: "Lives in Leeds.", saved_at: NOW, said: "Lives in Leeds." },
    { id: 3, text: "Has a dog.", saved_at: NOW, quiet: "yes", said: 7 },
  ] }).facts;
  assert.deepEqual(v.map((f) => [f.said, f.quiet]),
    [["I always drink tea, never coffee", true], ["Lives in Leeds.", false], ["", false]]);
  assert.equal(saidLine(v[0]), "Your words: \u201cI always drink tea, never coffee\u201d");
  // Nothing new to show: the words ARE the fact, or none were kept.
  assert.equal(saidLine(v[1]), "");
  assert.equal(saidLine(v[2]), "");
  // Only an answer that says it is the quiet list is one: an older PC
  // ignores ?quiet=1 and sends the ordinary list.
  const q = readQuiet({ quiet_list: true, facts: [
    { id: 4, text: "Sister is Ana.", saved_at: NOW, said: "my sister Ana", quiet: true },
    { text: "no id" }] });
  assert.equal(q.available, true);
  assert.deepEqual(q.facts.map((f) => [f.id, f.said, f.quiet]), [[4, "my sister Ana", true]]);
  const older = readQuiet({ auto: true, facts: [{ id: 5, text: "Not quiet.", saved_at: NOW }] });
  assert.equal(older.available, false);
  assert.deepEqual(older.facts, []);
  assert.equal(readQuiet({ available: false }).available, false);
  assert.equal(readQuiet(null).available, false);
  const hidden = readQuiet({ quiet_list: true, hidden: true, hidden_count: 2, facts: [] });
  assert.deepEqual([hidden.hidden, hidden.hiddenCount], [true, 2]);
  // The words, which the phone says too.
  assert.equal(QUIET_LIST_TITLE, "Kept quiet");
  assert.equal(QUIET_MARK, "Kept quiet");
  assert.equal(UNQUIET_LABEL, "Bring it up again");
  assert.equal(QUIET_EMPTY, "Nothing is kept quiet.");
  assert.match(QUIET_MISSING, /cannot list these yet/);
});

await check("CONTROL: \"Kept quiet\" lives in About you and switches back with the same feedback call", async () => {
  const html = read("src/brain.html");
  const card = html.slice(html.indexOf('id="memory-aboutyou-card"'),
    html.indexOf('id="memory-about-card"'));
  assert.match(card, /id="memory-quiet"/, "the list is not inside About you");
  const js = read("src/brain.js");
  assert.match(js, /invoke\("brain_memory_auto_list",\s*\{ before: null, limit: null, quiet: true \}\)/);
  assert.match(js, /"brain_memory_feedback", \{ id: Number\(f\.id\), kind: "quiet", on: false \}/);
  const used = read("src/memory-used.js");
  assert.match(used, /You can switch it back in About you\./);
  const rust = read("src-tauri/src/brain/auto_learn.rs");
  assert.match(rust, /QUIET_LIST_PATH: &str = "\/api\/memory\/auto\?quiet=1"/);
  const list = rust.slice(rust.indexOf("pub async fn brain_memory_auto_list("));
  assert.match(list.slice(0, list.indexOf("\n}\n")), /private_hidden\(&app\)/,
    "the quiet list is not hidden with the other memory lists");
  // The Brain already holds the feedback call (the memory-used set).
  assert.match(read("src-tauri/capabilities/brain.json"), /"memory-used"/);
});

/* ── The Brain window ──────────────────────────────────────────────────── */

const { base, close } = await K.serve();
const browser = await K.launch();
const SIZE = { width: 1180, height: 900 };

async function memoryTab(auto = {}, extra = {}) {
  const page = await K.open(browser, base, "brain.html", { auto, ...extra }, SIZE);
  await page.locator("#tab-memory").click();
  await page.waitForTimeout(350);
  return page;
}
const settingsText = (page) => page.locator("#memory-auto").innerText();
const listText = (page) => page.locator("#memory-auto-list").innerText();
const autoState = (page) => page.evaluate(() => window.__auto);

await check("the Brain shows the learning state and one door to Settings, and keeps only the switch Settings does not own", async () => {
  // Brain IA audit, recommendation 1 (2026-11-09). "Also remember sensitive
  // topics automatically" and "Save facts even when Jarvis had to reword
  // them" are changed in Settings, Learning; this pane says what they are
  // doing. "Learn automatically" stays a real switch because the Settings
  // card deliberately does not hold its write (`learning-settings` grants the
  // state read, background learning and the two remembering switches - not
  // `brain_memory_learning_auto`), so it is not a duplicate of anything.
  const page = await memoryTab({ facts: LIST.facts });
  const inLearning = await page.locator("#view-memory .card", { has: page.locator("#memory-learning") })
    .locator("#memory-auto").count();
  const text = await settingsText(page);
  const auto = await page.locator("#memory-auto-on").isChecked();
  const roles = await page.locator("#memory-auto [role=switch]").count();
  const sensitiveState = await page.locator("#memory-sensitive-state").innerText();
  const paraphraseState = await page.locator("#memory-paraphrase-state").innerText();
  const door = await page.locator("#learning-open-settings").innerText();
  const heading = await page.locator("#memory-auto-card h2").textContent();
  const errors = page.__errors;
  await page.close();
  assert.equal(inLearning, 1, "the switches are not in the Learning card");
  assert.ok(text.includes(AUTO_LABEL) && text.includes(AUTO_DETAIL), text);
  assert.ok(text.includes(SENSITIVE_LABEL) && text.includes(SENSITIVE_DETAIL), text);
  assert.ok(text.includes(PARAPHRASE_LABEL) && text.includes(PARAPHRASE_DETAIL), text);
  assert.equal(auto, true);
  assert.equal(roles, 1, "the Brain still changes a learning switch Settings owns");
  assert.equal(sensitiveState, `${SENSITIVE_LABEL} — off.`, sensitiveState);
  assert.equal(paraphraseState, `${PARAPHRASE_LABEL} — off.`, paraphraseState);
  assert.match(door, /^Change these in Settings, Learning$/);
  assert.equal(heading, "Saved automatically");
  assert.deepEqual(errors, []);
});

await check("a fact in Jarvis's own words is marked, and Forget stays beside it", async () => {
  const facts = [{ id: 21, text: "Owner works at Google", saved_at: NOW - 40,
    provenance: "typed", device: "desktop", reworded: true }];
  const page = await memoryTab({ facts });
  const mark = page.locator("#memory-auto-list .history-mark-reworded");
  const text = await mark.textContent();
  const title = await mark.getAttribute("title");
  const marks = await page.locator("#memory-auto-list .history-mark-voice").count();
  const forget = await page.locator("#memory-auto-list .row-item button", { hasText: "Forget" }).count();
  const errors = page.__errors;
  await page.close();
  assert.equal(text, REWORDED_MARK);
  assert.equal(title, REWORDED_TITLE);
  // Only a reworded fact carries it; a voice mark is a different fact's.
  assert.equal(marks, 0);
  assert.equal(forget, 1, "the one-press Forget must stay on the row");
  assert.deepEqual(errors, []);
});

await check("the list: newest first, the fact, when, a 'said aloud' mark for voice only - as text", async () => {
  const facts = [...LIST.facts, { id: 13, text: "<b>Works nights</b>", saved_at: NOW - 60,
    provenance: "typed", device: "desktop" }];
  const page = await memoryTab({ facts });
  const rows = await page.locator("#memory-auto-list .row-item").allInnerTexts();
  const bold = await page.locator("#memory-auto-list b").count();
  const markTitle = await page.locator("#memory-auto-list .history-mark-voice").getAttribute("title");
  await page.close();
  assert.equal(rows.length, 3);
  assert.match(rows[0], /<b>Works nights<\/b>/);
  assert.match(rows[1], /Is building Jarvis/);
  assert.match(rows[1], /5 min ago · from the PC/);
  assert.doesNotMatch(rows[1], /said aloud/);
  assert.match(rows[2], /Prefers tea to coffee/);
  assert.match(rows[2], /said aloud/);
  assert.match(rows[2], /from the phone/);
  assert.equal(bold, 0, "a fact's text became markup");
  assert.match(markTitle, /said aloud/);
});

await check("a correction made at once says what it was, and Undo sends that one id (2026-12-22)", async () => {
  const fact = { ...LIST.facts[0], replaced: { id: 2, text: "Owner lives in York", undo: true } };
  const page = await memoryTab({ facts: [fact] });
  const text = await page.locator("#memory-auto-list").innerText();
  await page.locator("#memory-auto-list").getByRole("button", { name: "Undo", exact: true }).click();
  await page.waitForTimeout(300);
  const calls = await page.evaluate(() => window.__memoryWrites || []);
  await page.close();
  assert.match(text, /Updated\. Was: Owner lives in York/);
  assert.deepEqual(calls.filter((c) => c.cmd === "brain_memory_feedback"),
    [{ cmd: "brain_memory_feedback", id: fact.id, kind: "undo_correction" }]);
});

await check("Forget asks first with the fact, sends one id, and a no sends nothing", async () => {
  const page = await memoryTab({ facts: LIST.facts });
  let asked = "";
  page.once("dialog", (d) => { asked = d.message(); d.dismiss(); });
  await page.locator("#memory-auto-list .row-item").first().getByRole("button", { name: "Forget" }).click();
  await page.waitForTimeout(200);
  const afterNo = await page.evaluate(() => window.__memoryWrites);
  page.once("dialog", (d) => d.accept());
  await page.locator("#memory-auto-list .row-item").first().getByRole("button", { name: "Forget" }).click();
  await page.waitForTimeout(400);
  const afterYes = await page.evaluate(() => window.__memoryWrites);
  const left = await page.locator("#memory-auto-list .row-item").allInnerTexts();
  const toast = await page.locator("#toast").innerText();
  await page.close();
  assert.equal(asked, forgetQuestion({ text: "Is building Jarvis, a local assistant." }));
  assert.deepEqual(afterNo, [], "dismissing the confirm still forgot");
  assert.deepEqual(afterYes, [{ cmd: "brain_memory_forget", id: 12 }]);
  assert.equal(left.length, 1);
  assert.match(left[0], /Prefers tea/);
  assert.equal(toast, FORGOTTEN);
});

await check("Load older asks for the page before the oldest shown, and adds it underneath", async () => {
  const page = await memoryTab({ facts: many(31) });
  const before = await page.locator("#memory-auto-list .row-item").count();
  await page.locator("#memory-auto-list").getByRole("button", { name: "Load older" }).click();
  await page.waitForTimeout(250);
  const after = await page.locator("#memory-auto-list .row-item").count();
  const reads = (await autoState(page)).reads;
  const more = await page.locator("#memory-auto-list").getByRole("button", { name: "Load older" }).count();
  await page.close();
  assert.equal(before, 30);
  assert.equal(after, 31);
  assert.deepEqual(reads.at(-1), { before: NOW - 60 * 30 + 0.25, limit: 30 });
  assert.equal(more, 0, "offered more after a short page");
});

/* ── Settings, Learning: the one control page (2026-11-09) ─────────────── */

// The three switches that were duplicated on the Brain moved here (Brain IA
// audit, recommendation 1). The write path did not go away and neither did
// its tests: what used to be driven through `#memory-sensitive-on` and
// "Start background learning" is driven through the Settings card, which
// calls the same three commands.

async function settingsLearning(extra = {}) {
  const page = await K.open(browser, base, "settings.html", extra, SIZE);
  await page.locator("#learning").scrollIntoViewIfNeeded();
  await page.waitForTimeout(300);
  return page;
}

await check("Settings, Learning draws its switches from the PC's own answer", async () => {
  const page = await settingsLearning();
  const background = await page.locator("#learning-background").isChecked();
  const sensitive = await page.locator("#learning-sensitive").isChecked();
  const paraphrase = await page.locator("#learning-paraphrase").isChecked();
  const line = await page.locator("#learning-background-line").innerText();
  const errors = page.__errors;
  await page.close();
  assert.equal(background, true);
  assert.equal(sensitive, false);
  assert.equal(paraphrase, false);
  assert.match(line, /^On\./);
  assert.deepEqual(errors, []);
});

await check("turning background learning OFF reaches the PC and says what it said", async () => {
  // The check that used to be "the learning switch reflects what the server
  // said", on the Brain. Same rule, now at the one control page.
  const page = await settingsLearning();
  await page.locator("#learning-background").click();
  await page.waitForTimeout(400);
  const said = await page.locator("#learning-status").innerText();
  await page.close();
  assert.equal(said, "Off.");
});

await check("turning a switch ON raises ONE card and says waiting - it is not on yet", async () => {
  // learning-asks.patch: ON answers 202 {waiting: true, enabled: false}. A
  // page that rendered its own request would show the switch as on. The
  // switch starts OFF so this click is the ON one.
  const page = await settingsLearning({
    auto: { status: { enabled: false } }, learningWaits: true });
  await page.locator("#learning-background").click();
  await page.waitForTimeout(400);
  const said = await page.locator("#learning-status").innerText();
  const waiting = await page.locator("#learning-background-waiting").innerText();
  await page.close();
  assert.match(said, /Waiting for your approval/);
  assert.match(waiting, /Waiting for your approval card/);
});

await check("a floor the PC set is relayed in the PC's own words, never as success", async () => {
  // JARVIS_EXTRACT=0 is a floor the switch cannot lift: the PC answers 200 and
  // still refuses. This is the check that used to live in tests/memory.mjs.
  const page = await settingsLearning({
    auto: { status: { enabled: false } }, learningFloor: true });
  await page.locator("#learning-background").click();
  await page.waitForTimeout(400);
  const said = await page.locator("#learning-status").innerText();
  await page.close();
  assert.match(said, /JARVIS_EXTRACT/);
});

await check("CONTROL: the Brain calls no learning write - Settings is the one control page", async () => {
  const brain = read("src/brain.js");
  const settings = read("src/learning-settings.js");
  for (const cmd of ["brain_memory_learning", "brain_memory_learning_sensitive",
                     "brain_memory_learning_paraphrase"]) {
    assert.ok(!brain.includes(`invoke("${cmd}"`), `the Brain still writes ${cmd}`);
    assert.ok(settings.includes(`"${cmd}"`), `Settings does not write ${cmd}`);
  }
});

await check("a card raised on the phone shows the waiting line, and it goes with the card", async () => {
  const CARD = { id: "gate-auto-7", action: "learning_auto_enable", tier: "ask", detail: {}, created: 1 };
  const page = await memoryTab({ status: { auto: false } });
  const before = await page.locator("#memory-auto .learning-waiting").count();
  await page.evaluate((card) => window.__emit("approvals-changed", { count: 1, items: [card] }), CARD);
  await page.waitForTimeout(150);
  const line = await page.locator("#memory-auto .learning-waiting").allInnerTexts();
  await page.evaluate((card) => window.__emit("approvals-changed",
    { count: 1, items: [{ ...card, id: "gate-other", action: "learning_enable" }] }), CARD);
  await page.waitForTimeout(150);
  const other = await page.locator("#memory-auto .learning-waiting").count();
  await page.close();
  assert.equal(before, 0);
  assert.equal(line.length, 1, "no waiting line for a card raised on the phone");
  assert.match(line[0], /^Waiting for your approval to turn on learning automatically\./);
  assert.equal(other, 0, "the line stayed after the card left");
});

await check("the card leaving the queue unapproved ends the wait and says so", async () => {
  const CARD = { id: "gate-auto-1", action: "learning_auto_enable", tier: "ask", detail: {}, created: 1 };
  const page = await memoryTab({ waits: ["auto"], status: { auto: false } });
  await page.evaluate((card) => { window.__pendingNow = [card]; }, CARD);
  await page.locator("#memory-auto-on").click();
  await page.waitForTimeout(300);
  await page.evaluate((card) => window.__emit("approvals-changed", { count: 1, items: [card] }), CARD);
  await page.waitForTimeout(100);
  const before = await settingsText(page);
  // Denied: the card goes, and the PC says not waiting, and how it ended.
  await page.evaluate(() => {
    window.__pendingNow = [];
    window.__auto.status.auto_waiting = false;
    window.__auto.status.auto_last = { outcome: "denied", why: "", message: "", at: 1 };
    window.__emit("approvals-changed", { count: 0, items: [] });
  });
  await page.waitForTimeout(3600); // the grace an approval gets to land
  const after = await settingsText(page);
  const toast = await page.locator("#toast").innerText();
  await page.close();
  assert.match(before, /Waiting for your approval/);
  assert.doesNotMatch(after, /Waiting for your approval/, "still claims a card is waiting");
  assert.equal(toast, "You said no, so \"Learn automatically\" stays off.");
  assert.match(after, /You said no, so "Learn automatically" stays off\./);
});

await check("a card the PC refused says the PC's plain words - never \"denied or ran out of time\"", async () => {
  const CARD = { id: "gate-auto-2", action: "learning_auto_enable", tier: "ask", detail: {}, created: 1 };
  const MESSAGE = "Your PC's settings do not let this be approved, so it stayed off.";
  const page = await memoryTab({ waits: ["auto"], status: { auto: false } });
  await page.evaluate((card) => { window.__pendingNow = [card]; }, CARD);
  await page.locator("#memory-auto-on").click();
  await page.waitForTimeout(300);
  await page.evaluate((card) => window.__emit("approvals-changed", { count: 1, items: [card] }), CARD);
  await page.waitForTimeout(100);
  await page.evaluate((message) => {
    window.__pendingNow = [];
    window.__auto.status.auto_waiting = false;
    window.__auto.status.auto_last = { outcome: "refused", message, at: 1,
      why: "the gate answered at tier 'auto', which is not a person saying yes" };
    window.__emit("approvals-changed", { count: 0, items: [] });
  }, MESSAGE);
  await page.waitForTimeout(3600);
  const toast = await page.locator("#toast").innerText();
  const line = await page.locator("#memory-auto .auto-last").allInnerTexts();
  const title = await page.locator("#memory-auto .auto-last").getAttribute("title");
  await page.close();
  assert.equal(toast, MESSAGE);
  assert.deepEqual(line, [MESSAGE]);
  assert.doesNotMatch(toast + line.join(" "), /denied or ran out of time|tier/);
  // The PC's reason is kept for anyone who looks, out of the line itself.
  assert.match(title, /tier 'auto'/);
});

await check("how the last card ended, in both apps' words, and only where it fits the switch", async () => {
  const L = (outcome, extra = {}) => ({ outcome, why: "", message: "", ...extra });
  assert.equal(lastLine("auto", L("enabled")), "Approved: \"Learn automatically\" is on now.");
  assert.equal(lastLine("sensitive", L("denied")),
    "You said no, so \"Also remember sensitive topics automatically\" stays off.");
  assert.equal(lastLine("auto", L("timed_out")), "Nobody answered the card in time, so nothing changed.");
  assert.equal(lastLine("auto", L("withdrawn")),
    "You turned it off while the card waited, so approving it changed nothing.");
  assert.equal(lastLine("auto", L("refused")), "Your PC's settings do not let this be approved, so it stayed off.");
  assert.equal(lastLine("auto", L("failed", { message: "Jarvis could not save the setting." })),
    "Jarvis could not save the setting.");
  assert.equal(lastLine("auto", L("failed", { why: "OSError" })), "Your PC could not turn it on, so it stayed off.");
  assert.equal(lastLine("auto", L("something new")), "");
  assert.equal(lastLine("auto", null), "");
  assert.equal(stillOffLine("auto"), "\"Learn automatically\" stays off. The card was not approved.");
  // Read from the learning route; only the newest card, as the PC keeps it.
  const STATUS = { enabled: true, auto: false, auto_sensitive: false, auto_waiting: false, sensitive_waiting: false,
    auto_last: { outcome: "timed_out", why: "", at: 1 }, sensitive_last: { outcome: "enabled", why: "", at: 2 } };
  const v = readAuto(LIST, STATUS);
  assert.deepEqual(v.autoLast, { outcome: "timed_out", why: "", message: "" });
  assert.equal(lastLineNow("auto", v), "Nobody answered the card in time, so nothing changed.");
  // "Approved" under a switch that is off (turned off since) says nothing.
  assert.equal(lastLineNow("sensitive", v), "");
  // Nor anything while a card waits: the waiting line says it.
  assert.equal(lastLineNow("auto", readAuto(LIST, { ...STATUS, auto_waiting: true })), "");
  assert.equal(readAuto(LIST, { ...STATUS, auto_last: { why: "x" } }).autoLast, null, "no outcome, no line");
});

await check("a damaged settings file: the PC's sentence under \"Learn automatically\"", async () => {
  const WHY = "The automatic-learning settings file was damaged, so \"Learn automatically\" is off. " +
    "Turn \"Learn automatically\" on again to rewrite it.";
  assert.equal(readAuto(LIST, { enabled: true, auto: false, auto_sensitive: false, why: WHY }).fileWhy, WHY);
  const page = await memoryTab({ status: { auto: false, why: WHY } });
  const line = await page.locator("#memory-auto .auto-file-why").allInnerTexts();
  await page.close();
  const fine = await memoryTab({});
  const none = await fine.locator("#memory-auto .auto-file-why").count();
  await fine.close();
  assert.deepEqual(line, [WHY]);
  assert.equal(none, 0);
});

await check("the two Settings-owned rows say they do nothing while \"Learn automatically\" is off", async () => {
  assert.equal(SENSITIVE_NEEDS_AUTO, "\"Learn automatically\" is off, so this changes nothing until it is on.");
  const off = await memoryTab({ status: { auto: false } });
  const offText = await settingsText(off);
  const hints = await off.locator("#memory-auto .auto-needs-auto").count();
  await off.close();
  const on = await memoryTab({});
  const onText = await settingsText(on);
  await on.close();
  assert.ok(offText.includes(SENSITIVE_NEEDS_AUTO), offText);
  assert.ok(!onText.includes(SENSITIVE_NEEDS_AUTO), onText);
  // One hint under each of the two state rows (the third is the real switch).
  assert.equal(hints, 2, "a state row does not say it is inert without the first switch");
});

await check("while a card waits the switch is greyed; Cancel turns it OFF, withdraws the card, and is never held", async () => {
  const CARD = { id: "gate-auto-5", action: "learning_auto_enable", tier: "ask", detail: {}, created: 1 };
  const page = await memoryTab({ waits: ["auto"], status: { auto: false } }, { link: { stale: false } });
  await page.evaluate((card) => { window.__pendingNow = [card]; }, CARD);
  await page.locator("#memory-auto-on").click();
  await page.waitForTimeout(300);
  await page.evaluate((card) => window.__emit("approvals-changed", { count: 1, items: [card] }), CARD);
  await page.waitForTimeout(150);
  const greyed = await page.locator("#memory-auto-on").isDisabled();
  const cancel = page.locator("#memory-auto .auto-waiting").getByRole("button", { name: "Cancel the request" });
  const cancelOnStale = await cancel.isDisabled();
  await cancel.click();
  await page.waitForTimeout(400);
  const sent = (await autoState(page)).switches;
  // The withdrawn card is still in the queue (the PC lets go of it; it
  // leaves when answered or out of time) - and is not "waiting" any more.
  await page.evaluate((card) => window.__emit("approvals-changed", { count: 1, items: [card] }), CARD);
  await page.waitForTimeout(150);
  const waitingAfter = await page.locator("#memory-auto .auto-waiting").count();
  const usable = await page.locator("#memory-auto-on").isDisabled();
  const toast = await page.locator("#toast").innerText();
  // A NEW card (raised on the phone) is waiting again.
  await page.evaluate((card) => window.__emit("approvals-changed",
    { count: 2, items: [card, { ...card, id: "gate-auto-6" }] }), CARD);
  await page.waitForTimeout(150);
  const newCard = await page.locator("#memory-auto .auto-waiting").count();
  await page.close();
  assert.equal(greyed, true, "a second ON could be asked for while the card waits");
  assert.equal(cancelOnStale, false);
  assert.deepEqual(sent, [{ which: "auto", enabled: true }, { which: "auto", enabled: false }]);
  assert.equal(waitingAfter, 0, "a withdrawn card still reads as waiting");
  assert.equal(usable, false, "the switch stayed greyed after the card was withdrawn");
  assert.equal(toast, "\"Learn automatically\" is off. Every fact waits for your yes.");
  assert.equal(newCard, 1, "a new card raised elsewhere was not shown");
  // Cancel is OFF: it is offered on a stale link too.
  const stale = await memoryTab({ status: { auto: false, auto_waiting: true } }, { link: { stale: true } });
  const staleCancel = await stale.locator("#memory-auto .auto-waiting")
    .getByRole("button", { name: "Cancel the request" }).isDisabled();
  await stale.close();
  assert.equal(staleCancel, false, "OFF was held on a stale link");
});

await check("OFF says the PC's own sentence, and the app's own only when the PC sent none", async () => {
  const page = await memoryTab({ offMessage: "Jarvis now waits for your yes.", status: { auto: true } });
  await page.locator("#memory-auto-on").click();
  await page.waitForTimeout(400);
  const said = await page.locator("#toast").innerText();
  await page.close();
  const older = await memoryTab({ offSilent: true, status: { auto: true } });
  await older.locator("#memory-auto-on").click();
  await older.waitForTimeout(400);
  const own = await older.locator("#toast").innerText();
  await older.close();
  assert.equal(said, "Jarvis now waits for your yes.");
  assert.equal(own, SWITCHES.auto.off);
});

await check("the empty list, on and off, and the History line under Saved automatically", async () => {
  assert.equal(EMPTY, "Nothing has been saved automatically yet.");
  assert.equal(AUTO_OFF, "\"Learn automatically\" is off.");
  const on = await memoryTab({});
  const onText = (await listText(on)).trim();
  const note = await on.locator("#memory-auto-card .note").first().innerText();
  await on.close();
  const off = await memoryTab({ status: { auto: false } });
  const offText = (await listText(off)).trim();
  await off.close();
  assert.equal(onText, EMPTY);
  assert.equal(offText, `${EMPTY} ${AUTO_OFF}`);
  assert.equal(note, HISTORY_NOTE);
  assert.equal(FORGET_ERASE_NOTE,
    "Forget hides a fact but keeps its words as history. Erase the words removes them for good.");
  assert.equal(HISTORY_NOTE,
    "Deleting a conversation from History does not forget facts learned from it - use Forget here.");
  // 2026-11-09: the desktop's sentence names Settings, Learning, because the
  // button it used to point at is not on this pane any more (the phone still
  // draws it, so its own sentence still says "above" - net/AutoLearn.kt).
  assert.equal(LEARNING_OFF_NOTE,
    "Background learning is off, so nothing is saved automatically. Turn it on in Settings, Learning to use this.");
});

await check("saves while the Brain was closed are counted: Rust hands them over, and opening the list clears both", async () => {
  const page = await memoryTab({ facts: LIST.facts, unseen: [11, 12] });
  const line = await page.locator("#memory-saved-line").innerText();
  // The same id live again is not counted twice.
  await page.evaluate(() => window.__emit("jarvis-event", { kind: "memory_saved", id: 60, data: { ids: [12, 13] } }));
  await page.waitForTimeout(300);
  const line2 = await page.locator("#memory-saved-line").innerText();
  await page.locator("#memory-saved-line button").click();
  await page.waitForTimeout(250);
  const calls = (await autoState(page)).unseenCalls;
  await page.close();
  assert.equal(line.trim(), "Atlas remembered 2 things");
  assert.equal(line2.trim(), "Atlas remembered 3 things");
  assert.deepEqual(calls, [false, true], "the count was not read on open, or not cleared when seen");
  // CONTROL: the Rust keeps them from the event stream, ids only.
  const stream = read("src-tauri/src/stream.rs");
  assert.match(stream, /"memory_saved" => crate::brain::auto_learn::note_saved\(&event\.data\)/);
  const rust = read("src-tauri/src/brain/auto_learn.rs");
  assert.match(rust, /pub fn brain_memory_saved_unseen\(seen: bool\) -> serde_json::Value/);
  assert.match(read("src-tauri/src/windows.rs"), /pub\(crate\) fn show_brain_unlocked/);
});

await check("the learning card says \"background learning\", and a \"Remember:\" saved without a card says so", async () => {
  const pending = { ...K.BRAIN.memory_pending, setup: { ...K.BRAIN.memory_pending.setup,
    remember_last: { queued: false, auto_saved: true, note: "Saved without a card: it was in your own words." } } };
  const page = await memoryTab({}, { brain: { ...K.BRAIN, memory_pending: pending } });
  const learning = await page.locator("#memory-learning").innerText();
  await page.close();
  assert.match(learning, /Background learning/);
  assert.match(learning, /Saved without a card: it was in your own words\./);
  assert.match(learning, /New facts wait under .*Waiting for you.*until you approve them/,
    "the Learning note is not the plain user sentence");
  assert.doesNotMatch(learning, /scaffold|tune the prompt/,
    "the developer scaffold note is still shown in the Learning card");
  // CONTROL: a queued "Remember:" (a card) has nothing to add.
  const queued = { ...pending, setup: { ...pending.setup,
    remember_last: { queued: true, auto_saved: false, note: "Made a card." } } };
  const q = await memoryTab({}, { brain: { ...K.BRAIN, memory_pending: queued } });
  const qText = await q.locator("#memory-learning").innerText();
  await q.close();
  assert.doesNotMatch(qText, /Made a card/);
});

await check("turning Learn automatically OFF is immediate, and what was saved stays listed", async () => {
  const page = await memoryTab({ facts: LIST.facts });
  await page.locator("#memory-auto-on").click();
  await page.waitForTimeout(400);
  const sent = (await autoState(page)).switches;
  const toast = await page.locator("#toast").innerText();
  const checked = await page.locator("#memory-auto-on").isChecked();
  const rows = await page.locator("#memory-auto-list .row-item").count();
  await page.close();
  assert.deepEqual(sent, [{ which: "auto", enabled: false }]);
  assert.equal(toast, SWITCHES.auto.off);
  assert.equal(checked, false);
  assert.equal(rows, 2, "what was saved stays until forgotten");
});

await check("on a stale link ON is greyed and Forget with it; OFF never is", async () => {
  const page = await memoryTab({ facts: LIST.facts }, { link: { stale: true } });
  // The two Settings-owned rows have nothing to grey: they are read-only.
  const gone = await page.locator("#memory-sensitive-on, #memory-paraphrase-on").count();
  const autoOff = await page.locator("#memory-auto-on").isDisabled();
  const forget = await page.locator("#memory-auto-list").getByRole("button", { name: "Forget" }).first().isDisabled();
  await page.close();
  assert.equal(gone, 0, "a Settings switch came back to the Brain");
  assert.equal(autoOff, false, "OFF was held on a stale link");
  assert.equal(forget, true, "Forget was offered on a stale link");
});

await check("memory_saved: a quiet line with the count, the list read again, no fact text, no pop-up", async () => {
  const page = await memoryTab({ facts: LIST.facts });
  const readsBefore = (await autoState(page)).reads.length;
  let popped = false;
  page.on("dialog", (d) => { popped = true; d.dismiss(); });
  await page.evaluate((now) => {
    window.__auto.facts.push({ id: 20, text: "Has a dentist on Fridays.", saved_at: now, provenance: "typed", device: "desktop" },
                             { id: 21, text: "Uses Logseq for notes.", saved_at: now - 1, provenance: "voice", device: "phone" });
    window.__emit("jarvis-event", { kind: "memory_saved", id: 40, data: { ids: [20, 21] } });
  }, NOW);
  await page.waitForTimeout(400);
  const line = await page.locator("#memory-saved-line").innerText();
  const rows = await page.locator("#memory-auto-list .row-item").allInnerTexts();
  const readsAfter = (await autoState(page)).reads.length;
  const toastShown = await page.locator("#toast").isVisible();
  // The same ids again are not counted twice; a new one is.
  await page.evaluate(() => {
    window.__emit("jarvis-event", { kind: "memory_saved", id: 41, data: { ids: [21, 22] } });
    window.__emit("jarvis-event", { kind: "memory_saved", id: 42, data: {} });
  });
  await page.waitForTimeout(250);
  const line2 = await page.locator("#memory-saved-line").innerText();
  await page.locator("#memory-saved-line button").click();
  await page.waitForTimeout(250);
  // Since 2026-09-25 the line opens the facts themselves (memory-used.js),
  // read by id, with Forget beside each - and "Show everything saved
  // automatically" still goes to the whole list.
  const opened = await page.locator("#memory-saved-line").innerText();
  const facts = await page.locator("#memory-saved-line .row-item").allInnerTexts();
  const asked = await page.evaluate(() => window.__usedReads);
  await page.locator("#memory-saved-line button", { hasText: "Show everything saved automatically" }).click();
  await page.waitForTimeout(250);
  const focused = await page.evaluate(() => document.activeElement && document.activeElement.id);
  await page.close();
  assert.equal(line.trim(), "Atlas remembered 2 things");
  assert.doesNotMatch(line, /dentist|Logseq/);
  assert.ok(readsAfter > readsBefore, "the list was not read again");
  assert.match(rows[0], /Has a dentist on Fridays/);
  assert.equal(rows.length, 4);
  assert.equal(toastShown, false, "a pop-up for a saved fact");
  assert.equal(popped, false);
  assert.equal(line2.trim(), "Atlas remembered 3 things");
  assert.doesNotMatch(opened, /Jarvis remembered/, "opening the facts left the line");
  assert.deepEqual(asked, [[20, 21, 22]], "the three facts were not read by id");
  assert.equal(facts.length, 2, `22 is not on the PC: ${facts}`);
  assert.match(facts[0], /Has a dentist on Fridays[\s\S]*Forget[\s\S]*Erase the words/);
  assert.match(opened, /1 of them is no longer on this PC/);
  assert.equal(focused, "memory-auto-list", "Show everything did not open the list");
});

await check("a memory_saved on another tab waits for the Memory tab, and the list is read then", async () => {
  const page = await K.open(browser, base, "brain.html", { auto: { facts: [] } }, SIZE);
  await page.locator("#tab-history").click();
  await page.waitForTimeout(200);
  await page.evaluate((now) => {
    window.__auto.facts.push({ id: 30, text: "Drives a blue car.", saved_at: now, provenance: "typed", device: "desktop" });
    window.__emit("jarvis-event", { kind: "memory_saved", id: 50, data: { ids: [30] } });
  }, NOW);
  await page.waitForTimeout(200);
  await page.locator("#tab-memory").click();
  await page.waitForTimeout(400);
  const line = await page.locator("#memory-saved-line").innerText();
  const rows = await listText(page);
  await page.close();
  assert.equal(line.trim(), "Atlas remembered 1 thing");
  assert.match(rows, /Drives a blue car/);
});

await check("private answers hide the list, keep the count and the switch, and Show brings it back", async () => {
  const page = await memoryTab({ facts: many(3) }, { security: { hidden: true } });
  const hidden = await listText(page);
  const switches = await page.locator("#memory-auto [role=switch]").count();
  await page.locator("#memory-auto-list button", { hasText: "Show" }).click();
  await page.waitForTimeout(350);
  const shown = await page.locator("#memory-auto-list .row-item").count();
  await page.close();
  assert.match(hidden, /3 facts, hidden until Windows Hello confirms it is you/);
  assert.doesNotMatch(hidden, /Fact number/);
  assert.equal(switches, 1,
    "Learn automatically stays beside the count; the Settings-owned rows are not switches");
  assert.equal(shown, 3);
});

await check("with background learning off, it says automatic learning waits for it", async () => {
  const brain = { ...K.BRAIN, memory_facts: { ...K.BRAIN.memory_facts, learning: false } };
  // The learning route's `enabled`, and an older PC's facts-list flag.
  const off = await memoryTab({ status: { enabled: false } }, { brain });
  const offText = await settingsText(off);
  await off.close();
  const older = await memoryTab({ statusMissing: true }, { brain });
  const olderText = await settingsText(older);
  await older.close();
  const on = await memoryTab({});
  const onText = await settingsText(on);
  await on.close();
  assert.match(offText, /Background learning is off, so nothing is saved automatically/);
  assert.match(olderText, /Background learning is off, so nothing is saved automatically/);
  assert.doesNotMatch(onText, /Background learning is off/);
});

await check("the PC's own 'waiting' shows the line even before the queue has the card", async () => {
  const page = await memoryTab({ status: { auto_sensitive: false, sensitive_waiting: true } });
  const line = await page.locator("#memory-auto .learning-waiting").allInnerTexts();
  const reads = (await autoState(page)).statusReads;
  await page.close();
  assert.equal(line.length, 1);
  assert.match(line[0], /remember sensitive topics automatically/);
  assert.ok(reads >= 1, "the switches were not read from GET /api/memory/learning");
});

await check("an older PC without the learning route: the state comes from the list", async () => {
  const page = await memoryTab({ statusMissing: true, status: { auto: false, auto_sensitive: true } });
  const auto = await page.locator("#memory-auto-on").isChecked();
  const sensitive = await page.locator("#memory-sensitive-state").innerText();
  await page.close();
  assert.equal(auto, false);
  assert.equal(sensitive, `${SENSITIVE_LABEL} — on.`, sensitive);
});

await check("a card that stayed a card says why, in the PC's words", async () => {
  const pending = { ...K.BRAIN.memory_pending, pending: [
    { id: 51, text: "Takes 20mg of something daily.", source: "conversation", confidence: 0.9,
      created: NOW - 60, auto_reason: "sensitive: health" }] };
  const page = await memoryTab({}, { brain: { ...K.BRAIN, memory_pending: pending } });
  const card = await page.locator("#memory-proposals .row-item").first().innerText();
  await page.close();
  assert.match(card, /Not saved automatically: sensitive: health/);
});

await check("a PC without automatic learning at all says so, in the phone's words", async () => {
  const page = await memoryTab({ missing: true, statusMissing: true });
  const text = await settingsText(page);
  const list = await listText(page);
  const switches = await page.locator("#memory-auto [role=switch]").count();
  await page.close();
  assert.equal(text.trim(), "Your PC's Jarvis does not have automatic learning yet.");
  assert.equal(switches, 0);
  assert.doesNotMatch(text + list, /[{}]|undefined|null/);
});

await check("CONTROL: the learning switches' commands are the Brain's, plus ONE narrow Settings grant; ON is held on a stale link, OFF never", async () => {
  const toml = read("src-tauri/permissions/surfaces.toml");
  const sets = toml.split("[[set]]").slice(1);
  const holders = (perm) => sets.filter((s) => s.includes(`"${perm}"`))
    .map((s) => s.match(/identifier = "([^"]+)"/)[1]);
  const cmds = ["brain_memory_learning_status", "brain_memory_auto_list", "brain_memory_learning_auto",
    "brain_memory_learning_sensitive", "brain_memory_learning_paraphrase",
    "brain_memory_saved_unseen"];
  // The four the Settings window also holds since 2026-10-28, plus the
  // 2026-11-02 reworded-facts switch (see below).
  const shared = new Set(["brain_memory_learning_status", "brain_memory_learning_sensitive",
    "brain_memory_learning_paraphrase"]);
  for (const cmd of cmds) {
    const perm = `allow-${cmd.replace(/_/g, "-")}`;
    const want = shared.has(cmd) ? ["brain-memory", "learning-settings"] : ["brain-memory"];
    assert.deepEqual(holders(perm), want, `${perm} is held by ${holders(perm)}`);
  }
  // The 2026-10-28 settings audit (G1) gave the two learning switches a
  // Settings card, so the settings window holds their THREE commands too - and
  // only those three. 2026-11-02 added the reworded-facts switch, whose card
  // sits in the same Settings plate, so FOUR. The grant is deliberately narrow:
  // the state read and the three switch writes, never the fact list, the saved
  // ids or Forget.
  const learning = sets.find((s) => /identifier = "learning-settings"/.test(s));
  assert.ok(learning, "the settings window's learning-settings set is missing");
  const granted = [...learning.matchAll(/"allow-([a-z-]+)"/g)].map((m) => m[1]).sort();
  assert.deepEqual(granted, ["brain-memory-learning", "brain-memory-learning-paraphrase",
    "brain-memory-learning-sensitive", "brain-memory-learning-status"],
  `the Settings grant is ${granted}`);
  for (const perm of ["allow-brain-memory-learning", "allow-brain-memory-learning-status",
    "allow-brain-memory-learning-sensitive", "allow-brain-memory-learning-paraphrase"]) {
    assert.deepEqual(holders(perm), ["brain-memory", "learning-settings"], `${perm} is held by ${holders(perm)}`);
  }
  assert.match(read("src-tauri/capabilities/settings.json"), /"learning-settings"/);
  for (const c of ["brain", "faces", "floating", "hud", "onboarding", "quickbar", "settings", "widget"]) {
    const json = read(`src-tauri/capabilities/${c}.json`);
    assert.equal(json.includes("\"brain-memory\""), c === "brain", `${c} and brain-memory`);
  }
  const build = read("src-tauri/build.rs");
  const lib = read("src-tauri/src/lib.rs");
  for (const cmd of cmds) {
    assert.match(build, new RegExp(`"${cmd}"`), `${cmd} missing from build.rs`);
    assert.match(lib, new RegExp(`brain::auto_learn::${cmd},`), `${cmd} missing from lib.rs`);
  }
  const rust = read("src-tauri/src/brain/auto_learn.rs");
  const set = rust.slice(rust.indexOf("async fn set("));
  assert.match(set, /if enabled \{\s*require_link_live\(app\)\?;\s*\}/, "ON is not held, or OFF is");
  assert.ok(set.indexOf("require_link_live") < set.indexOf(".post("), "the hold comes after the send");
  const list = rust.slice(rust.indexOf("pub async fn brain_memory_auto_list("));
  assert.match(list, /private_hidden\(&app\)/, "the list is not hidden with the other memory lists");
  assert.match(rust, /"\/api\/memory\/learning\/auto"/);
  assert.match(rust, /"\/api\/memory\/learning\/sensitive"/);
  assert.doesNotMatch(rust, /Vec<i64>|Vec<String>/, "a list of ids reaches an automatic-learning command");
  const forget = read("src-tauri/src/brain.rs");
  const f = forget.slice(forget.indexOf("pub async fn brain_memory_forget("));
  assert.ok(f.indexOf("require_link_live") < f.indexOf("post("), "Forget is not held on a stale link");
});

await check("the first-run walkthrough says what memory really does, and is shown again once", async () => {
  // Version 1 said "Jarvis only remembers what you approve", which stopped
  // being true when learning became automatic (2026-09-24).
  const page = read("src/onboarding.html");
  const screen = page.slice(page.indexOf('id="screen-3"'), page.indexOf("</section>", page.indexOf('id="screen-3"')));
  assert.doesNotMatch(screen, /only remembers what you approve|doesn't save it right away/i);
  assert.match(screen, /your own words/);
  assert.match(screen, /Forget/);
  assert.match(screen, /wait for your\s+yes/);
  // The "seen" marker is a version, raised with that change (commands.rs).
  const rust = read("src-tauri/src/commands.rs");
  assert.match(rust, /pub const ONBOARDING_VERSION: u64 = 2;/);
  assert.doesNotMatch(rust, /store\.set\("onboarding_seen"/, "the old yes/no marker is still written");
});

await browser.close();
close();
console.log(fails.length ? `\n${fails.length} failed: ${fails.join(", ")}` : "\nautomatic learning is shown, and forgettable one at a time");
process.exit(fails.length ? 1 : 0);
