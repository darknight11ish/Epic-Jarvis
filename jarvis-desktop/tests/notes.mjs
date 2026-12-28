/**
 * Logseq / Joplin notes that are really filed - backend note-capture.patch.
 *
 * Before: `#log`, `#joplin`, Alt+Shift+N and the widget's capture field all
 * asked a MODEL to call `append_logseq_journal` / `create_joplin_note` -
 * tools that existed nowhere - and could only say "Sent". Now the owner's
 * own words go to `/api/notes/capture` with no model, and what the screen
 * says comes from the backend's answer: filed, waiting for approval, or not
 * filed and why.
 *
 * Two halves: the shared filer (`src/note-capture.js`) as plain logic, and
 * the two windows that use it, in a real browser.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as noteCapture from "../src/note-capture.js";
import { settleAnswer } from "../src/chat-history.js";
import {
  describeJob, fileNote, followNoteAnswer, noteJobFromRoute, notSetUp, noTargetsLine, readTargets,
} from "../src/note-capture.js";
import * as K from "./uikit.mjs";

/* The backend's real answers (backend/test_obsidian_notes.py --write). */
const T = K.NOTE_TARGETS;

const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

/* ── The filer, as logic ─────────────────────────────────────────────────── */

await check("filed is said only for state filed, in the server's words", async () => {
  const d = describeJob({ state: "filed", message: "Filed in Logseq, journals/2026_09_23.md." }, "logseq");
  assert.equal(d.text, "Filed in Logseq, journals/2026_09_23.md.");
  assert.equal(d.tone, "ok");
  assert.ok(d.final);
});

await check("waiting, not filed and failed never read as filed", async () => {
  for (const state of ["waiting", "not_filed", "failed", undefined, "weird"]) {
    const d = describeJob({ state, message: "Filed in Logseq." }, "logseq");
    if (state === "waiting") {
      assert.match(d.text, /Waiting for your approval/);
      assert.ok(!d.final);
    } else {
      assert.notEqual(d.tone, "ok", `state ${state} was shown as a success`);
    }
  }
});

await check("a waiting card is followed until it ends", async () => {
  const answers = [
    { id: "note_1", state: "waiting", message: "Waiting for your approval." },
    { id: "note_1", state: "waiting", message: "Waiting for your approval." },
    { id: "note_1", state: "not_filed", message: "You said no, so nothing was written." },
  ];
  const calls = [];
  const invoke = async (cmd, args) => { calls.push([cmd, args]); return answers.shift(); };
  const seen = [];
  const last = await fileNote(invoke, "logseq", "hello", (d) => seen.push(d), { pollMs: 1 });
  assert.deepEqual(calls.map((c) => c[0]), ["capture_note", "capture_note_status", "capture_note_status"]);
  assert.deepEqual(calls[0][1], { target: "logseq", text: "hello" });
  assert.equal(last.text, "You said no, so nothing was written.");
  assert.equal(last.tone, "bad");
  assert.match(seen[0].text, /Waiting/);
});

await check("it gives up saying nothing is filed, not that it was", async () => {
  const invoke = async () => ({ id: "note_2", state: "waiting" });
  const last = await fileNote(invoke, "joplin", "x", () => {}, { pollMs: 1, giveUpMs: 5 });
  assert.match(last.text, /Nothing is filed until you answer/);
});

/* ── Which note apps are set up: the backend's real answers ─────────────── */

await check("the PC's list is read as it is sent, for every setup", async () => {
  assert.deepEqual(readTargets(T.all.body), { known: true, targets: ["logseq", "joplin", "obsidian"] });
  assert.deepEqual(readTargets(T.none.body), { known: true, targets: [] });
  assert.deepEqual(readTargets(T.logseq_only.body), { known: true, targets: ["logseq"] });
  assert.deepEqual(readTargets(T.obsidian_only.body), { known: true, targets: ["obsidian"] });
});

await check("an older backend's answer is 'unknown', never 'all' and never 'none'", async () => {
  const r = readTargets(T.older_backend.body);
  assert.equal(r.known, false);
  assert.match(noTargetsLine(r), /Couldn't check which note apps are set up/);
  assert.match(noTargetsLine(readTargets(T.none.body)), /No note app is set up/);
});

await check("a prefix for an app that is not set up says so, in plain words", async () => {
  assert.match(notSetUp("obsidian"), /^Obsidian isn't set up on your PC, so nothing was filed\./);
  assert.match(notSetUp("obsidian"), /vault_directory/);
});

await check("#obs files to Obsidian, and the words come from the PC", async () => {
  const calls = [];
  const invoke = async (cmd, args) => {
    calls.push([cmd, args]);
    return { id: "n", state: "filed", message: "Filed in Obsidian, 2026-09-24.md." };
  };
  const last = await fileNote(invoke, "obsidian", "hi", () => {}, { pollMs: 1 });
  assert.deepEqual(calls[0], ["capture_note", { target: "obsidian", text: "hi" }]);
  assert.equal(last.text, "Filed in Obsidian, 2026-09-24.md.");
});

/* ── A chat answer left on its approval card ─────────────────────────────── */

const JOB = "note_0123456789abcdef";
const WAITING = "Waiting for your approval card.";

await check("only the PC's own note job shape is followed", async () => {
  assert.equal(noteJobFromRoute({ note_job: JOB }), JOB);
  for (const bad of [null, {}, { note_job: 7 }, { note_job: "note_1&x=y" },
    { note_job: "../../etc" }, { note_job: "job_0123456789abcdef" }]) {
    assert.equal(noteJobFromRoute(bad), "", JSON.stringify(bad));
  }
});

await check("a waiting answer becomes the PC's last sentence", async () => {
  const answers = [
    { id: JOB, state: "waiting", message: WAITING },
    { id: JOB, state: "filed", target: "obsidian", message: "Added to Practice.md. You can undo it." },
  ];
  const asked = [];
  const said = await followNoteAnswer(async (id) => { asked.push(id); return answers.shift(); },
    JOB, { pollMs: 1 });
  assert.equal(said, "Added to Practice.md. You can undo it.");
  assert.deepEqual(asked, [JOB, JOB]);
});

await check("a refused card is said as refused", async () => {
  const said = await followNoteAnswer(async () => ({ id: JOB, state: "not_filed",
    message: "You said no, so nothing was written." }), JOB, { pollMs: 1 });
  assert.equal(said, "You said no, so nothing was written.");
});

await check("losing the PC or waiting too long never claims the change happened", async () => {
  let calls = 0;
  const lost = await followNoteAnswer(async () => { calls += 1; throw new Error("offline"); },
    JOB, { pollMs: 1 });
  assert.match(lost, /^Lost track of the note \(offline\)/);
  assert.equal(calls, 3, "one failed poll gave up at once");
  const late = await followNoteAnswer(async () => ({ id: JOB, state: "waiting" }),
    JOB, { pollMs: 1, giveUpMs: 20 });
  assert.match(late, /^Could not find out how the note ended/);
  for (const text of [lost, late]) assert.doesNotMatch(text, /Added|Filed in|Done/);
});

await check("only the newest matching answer is replaced", async () => {
  const list = [
    { question: "add milk", answer: WAITING },
    { question: "add eggs", answer: WAITING },
    { question: "add milk", answer: WAITING },
  ];
  const next = settleAnswer(list, "add milk", WAITING, "Added.");
  assert.deepEqual(next.map((p) => p.answer), [WAITING, WAITING, "Added."]);
  assert.equal(list[2].answer, WAITING, "the old list was changed in place");
  assert.equal(settleAnswer(list, "add bread", WAITING, "Added."), list);
  assert.equal(settleAnswer(list, "add milk", WAITING, ""), list);
});

/* ── The main window (the HUD page) ──────────────────────────────────────── */

/** The page's own followWaitingNote(), cut out and run as written, with a
 *  stand-in for the PC and short waits. */
function hudFollow(jfetch) {
  const src = readFileSync(new URL("../src/jarvis_hud.html", import.meta.url), "utf8");
  const start = src.indexOf("function followWaitingNote(");
  assert.ok(start >= 0, "the HUD page does not follow a waiting note");
  const body = src.slice(start, src.indexOf("\n}", start) + 2);
  assert.ok(!body.includes("import("), "the backend-served page cannot load a module for this");
  const run = new Function("jfetch", `return ${body}`)(jfetch);
  return (route, bubble, message, giveUpMs = 5000) => run(route, bubble, message, 5, giveUpMs);
}

/** What the page puts on the bubble for one stand-in PC. */
async function hudSettles(jfetch, giveUpMs) {
  const bubble = { textContent: WAITING, isConnected: true };
  const message = { role: "assistant", content: WAITING };
  hudFollow(jfetch)({ note_job: JOB }, bubble, message, giveUpMs);
  for (let i = 0; i < 400 && message.content === WAITING; i += 1) {
    await new Promise((r) => setTimeout(r, 5));
  }
  assert.equal(bubble.textContent, message.content);
  return message.content;
}

await check("main window: says exactly what the shared filer says, for every ending", async () => {
  const jobs = [
    { state: "filed", target: "obsidian", message: "Added to Practice.md." },
    { state: "filed", target: "joplin" },
    { state: "filed" },
    { state: "not_filed", target: "obsidian", message: "You said no, so nothing was written." },
    { state: "not_filed", target: "logseq" },
    { state: "failed", target: "something-new" },
    { state: "surprise", target: "obsidian" },
    {},
  ];
  for (const job of jobs) {
    const page = await hudSettles(async () => ({ ok: true, json: async () => job }));
    const shared = await noteCapture.followNoteAnswer(async () => job, JOB, { pollMs: 1 });
    assert.equal(page, shared, JSON.stringify(job));
  }
  const gone = async () => { throw new Error("the PC is off"); };
  assert.equal(await hudSettles(gone),
    await noteCapture.followNoteAnswer(gone, JOB, { pollMs: 1 }));
  assert.equal(
    await hudSettles(async () => ({ ok: true, json: async () => ({ state: "waiting" }) }), 20),
    await noteCapture.followNoteAnswer(async () => ({ state: "waiting" }), JOB,
      { pollMs: 1, giveUpMs: 20 }));
});

await check("main window: the waiting line becomes the PC's sentence, on screen and re-sent", async () => {
  const asked = [];
  const follow = hudFollow(async (url, opts) => {
    asked.push([url, opts.headers["X-Jarvis-Client"]]);
    return { ok: true, json: async () => ({ id: JOB, state: "filed", target: "obsidian",
      message: "Added to Practice.md. You can undo it." }) };
  });
  const bubble = { textContent: WAITING, isConnected: true };
  const message = { role: "assistant", content: WAITING };
  follow({ note_job: JOB }, bubble, message);
  for (let i = 0; i < 200 && message.content === WAITING; i += 1) {
    await new Promise((r) => setTimeout(r, 50));
  }
  assert.equal(message.content, "Added to Practice.md. You can undo it.");
  assert.equal(bubble.textContent, message.content);
  assert.deepEqual(asked, [[`/api/notes/capture?id=${JOB}`, "hud"]]);
});

await check("main window: an answer with no note job asks the PC nothing", async () => {
  const asked = [];
  const follow = hudFollow(async (url) => { asked.push(url); return { ok: false }; });
  follow({ gate: "local" }, { textContent: "Hi", isConnected: true }, { content: "Hi" });
  follow({ note_job: "bad id" }, { textContent: "Hi", isConnected: true }, { content: "Hi" });
  await new Promise((r) => setTimeout(r, 100));
  assert.deepEqual(asked, []);
});

/* ── The windows ─────────────────────────────────────────────────────────── */

const { base, close } = await K.serve();
const browser = await K.launch();
const widget = (data) => K.open(browser, base, "widget.html", data, { width: 320, height: 520 });
const shown = (page, sel) => page.locator(sel).evaluate((el) => !el.hidden);

await check("widget: only the note apps that are set up get a button", async () => {
  const page = await widget({ noteTargets: T.obsidian_only });
  const buttons = { log: await shown(page, "#btn-quick-log"),
    jop: await shown(page, "#btn-quick-joplin"), obs: await shown(page, "#btn-quick-obs") };
  const target = await page.locator("#capture-target").innerText();
  await page.fill("#capture-input", "tea with Sam");
  await page.press("#capture-input", "Enter");
  await page.waitForTimeout(250);
  const calls = await page.evaluate(() => window.__noteCalls);
  const errors = page.__errors;
  await page.close();
  assert.deepEqual(buttons, { log: false, jop: false, obs: true });
  assert.equal(target, "Obsidian");
  assert.deepEqual(calls, [{ cmd: "capture_note", target: "obsidian", text: "tea with Sam" }]);
  assert.deepEqual(errors, [], JSON.stringify(errors));
});

await check("widget: the capture target cycles through the set-up apps only", async () => {
  const page = await widget({ noteTargets: T.all });
  const seen = [await page.locator("#capture-target").innerText()];
  for (let i = 0; i < 3; i += 1) {
    await page.click("#capture-target");
    seen.push(await page.locator("#capture-target").innerText());
  }
  await page.close();
  assert.deepEqual(seen, ["Logseq", "Joplin", "Obsidian", "Logseq"]);
});

await check("widget: nothing set up - no field, and a line that says so", async () => {
  const page = await widget({ noteTargets: T.none });
  const row = await shown(page, "#capture-row");
  const line = await page.locator("#note-targets-line").innerText();
  const any = await Promise.all(["#btn-quick-log", "#btn-quick-joplin", "#btn-quick-obs"]
    .map((s) => shown(page, s)));
  await page.close();
  assert.equal(row, false);
  assert.deepEqual(any, [false, false, false]);
  assert.match(line, /No note app is set up/);
});

await check("widget: the PC cannot say - none shown, and why", async () => {
  const page = await widget({ noteTargets: T.older_backend });
  const row = await shown(page, "#capture-row");
  const line = await page.locator("#note-targets-line").innerText();
  await page.close();
  assert.equal(row, false, "an unknown list showed the capture field anyway");
  assert.match(line, /Couldn't check which note apps are set up on your PC: .*apply-patches/);
});

await check("quickbar: the prefix help left with the primer, and nothing dead remains", async () => {
  const page = await K.open(browser, base, "index.html", { noteTargets: T.logseq_only });
  const gone = await page.evaluate(() => ({
    chips: document.querySelectorAll("[data-note-target]").length,
    line: document.querySelector("#note-targets-line") !== null,
    primer: document.querySelector("#primer") !== null,
  }));
  await page.close();
  assert.deepEqual(gone, { chips: 0, line: false, primer: false },
    "the removed primer (or its prefix help) is still in the bar's DOM");
});

await check("quickbar: #obs by hand, not set up - says so, and sends nothing", async () => {
  const page = await K.open(browser, base, "index.html", { noteTargets: T.logseq_only });
  await page.fill("#prompt", "#obs call Mum");
  const chip = await page.locator("#note-chip-label").innerText();
  await page.press("#prompt", "Enter");
  await page.waitForTimeout(300);
  const calls = await page.evaluate(() => window.__noteCalls);
  const answer = await page.locator("#answer").innerText();
  const status = await page.locator("#card-status-text").textContent();
  await page.close();
  assert.match(chip, /not set up/);
  assert.deepEqual(calls, [], "a note was sent to an app that is not set up");
  assert.match(answer, /Obsidian isn't set up on your PC, so nothing was filed/);
  assert.equal(status, "Not filed");
});

await check("quickbar: #obs files to Obsidian when it is set up", async () => {
  const page = await K.open(browser, base, "index.html", { noteTargets: T.all,
    noteJobs: [{ id: "o", state: "filed", message: "Filed in Obsidian, 2026-09-24.md." }] });
  await page.fill("#prompt", "#obs call Mum");
  const chip = await page.locator("#note-chip-label").innerText();
  await page.press("#prompt", "Enter");
  await page.waitForTimeout(300);
  const calls = await page.evaluate(() => window.__noteCalls);
  const answer = await page.locator("#answer").innerText();
  await page.close();
  assert.match(chip, /Obsidian/, "the note chip does not name the app the prefix picked");
  assert.deepEqual(calls, [{ cmd: "capture_note", target: "obsidian", text: "call Mum" }]);
  assert.match(answer, /Filed in Obsidian/);
});

await check("quickbar: an unreadable note list paints no help line, and typing still works", async () => {
  const page = await K.open(browser, base, "index.html", { noteTargets: { error: "could not reach the Jarvis server" } });
  await page.fill("#prompt", "#log call Mum");
  const chip = await page.locator("#note-chip-label").innerText();
  const gone = await page.evaluate(() => ({
    chips: document.querySelectorAll("[data-note-target]").length,
    line: document.querySelector("#note-targets-line") !== null,
  }));
  await page.close();
  assert.deepEqual(gone, { chips: 0, line: false },
    "the removed help line is still painted in the bar");
  assert.match(chip, /Logseq/, "a typed prefix no longer reaches the chip");
});

await check("widget: a filed note says where, in the PC's words", async () => {
  const page = await widget({});
  await page.fill("#capture-input", "buy milk");
  await page.press("#capture-input", "Enter");
  await page.waitForTimeout(250);
  const flash = await page.locator("#widget-flash").innerText();
  const calls = await page.evaluate(() => window.__noteCalls);
  const cleared = await page.locator("#capture-input").inputValue();
  const errors = page.__errors;
  await page.close();
  assert.deepEqual(calls, [{ cmd: "capture_note", target: "logseq", text: "buy milk" }]);
  assert.match(flash, /Filed in Logseq, journals\/2026_09_23\.md/);
  assert.equal(cleared, "");
  assert.deepEqual(errors, [], JSON.stringify(errors));
});

await check("widget: a refused note says so, and is not shown as filed", async () => {
  const page = await widget({ noteJobs: [{ id: "n", state: "not_filed",
    message: "You said no, so nothing was written." }] });
  await page.fill("#capture-input", "private");
  await page.press("#capture-input", "Enter");
  await page.waitForTimeout(250);
  const flash = await page.locator("#widget-flash").innerText();
  const tone = await page.locator("#widget-flash").getAttribute("data-tone");
  await page.close();
  assert.match(flash, /You said no/);
  assert.equal(tone, "bad");
});

await check("widget: a backend without the route says so, and keeps the text", async () => {
  const page = await widget({});
  await page.evaluate(() => { window.__captureNoteFails =
    "this Jarvis backend cannot file notes yet - apply the backend patches (note-capture.patch) to turn it on. Nothing was filed."; });
  await page.fill("#capture-input", "keep me");
  await page.press("#capture-input", "Enter");
  await page.waitForTimeout(250);
  const flash = await page.locator("#widget-flash").innerText();
  const kept = await page.locator("#capture-input").inputValue();
  await page.close();
  assert.match(flash, /cannot file notes yet/);
  assert.equal(kept, "keep me", "a note that was not filed must not vanish from the field");
});

await check("quickbar: #log files the note directly, with no chat turn", async () => {
  const page = await K.open(browser, base, "index.html", {});
  await page.fill("#prompt", "#log call the plumber");
  await page.press("#prompt", "Enter");
  await page.waitForTimeout(300);
  const calls = await page.evaluate(() => window.__noteCalls);
  const chats = await page.evaluate(() => (window.__calls || []).filter((c) => c[0] === "stream_chat"));
  const answer = await page.locator("#answer").innerText();
  const status = await page.locator("#card-status-text").textContent();
  const errors = page.__errors;
  await page.close();
  assert.deepEqual(calls, [{ cmd: "capture_note", target: "logseq", text: "call the plumber" }]);
  assert.equal(chats.length, 0, "a note still started a chat turn");
  assert.match(answer, /Filed in Logseq/);
  assert.equal(status, "Filed");
  assert.deepEqual(errors, [], JSON.stringify(errors));
});

await check("quickbar: #joplin waits for the card, then reports how it ended", async () => {
  const page = await K.open(browser, base, "index.html", { noteJobs: [
    { id: "n9", state: "waiting", message: "Waiting for your approval." },
    { id: "n9", state: "filed", message: "Filed in Joplin." },
  ] });
  await page.fill("#prompt", "#joplin dentist on Friday");
  await page.press("#prompt", "Enter");
  await page.waitForTimeout(300);
  const statusWaiting = await page.locator("#card-status-text").textContent();
  await page.waitForTimeout(2600);
  const statusAfter = await page.locator("#card-status-text").textContent();
  const answer = await page.locator("#answer").innerText();
  const calls = await page.evaluate(() => window.__noteCalls.map((c) => c.cmd));
  await page.close();
  assert.equal(statusWaiting, "Waiting for approval");
  assert.equal(statusAfter, "Filed");
  assert.match(answer, /Filed in Joplin/);
  assert.deepEqual(calls, ["capture_note", "capture_note_status"]);
});

await check("quickbar: an ordinary question is still a chat turn", async () => {
  const page = await K.open(browser, base, "index.html", {});
  await page.fill("#prompt", "what is the weather");
  await page.press("#prompt", "Enter");
  await page.waitForTimeout(300);
  const calls = await page.evaluate(() => window.__noteCalls);
  await page.close();
  assert.deepEqual(calls, [], "a question without a prefix was filed as a note");
});

await check("quickbar: a chat answer waiting on its card is updated once decided", async () => {
  const route = "\u001fjarvis-route:" + JSON.stringify({ note_job: "note_0123456789abcdef" });
  const page = await K.open(browser, base, "index.html", {
    chatReplies: [[route, "Waiting for your approval card."]],
    noteJobs: [
      { id: "note_0123456789abcdef", state: "waiting", message: "Waiting for your approval card." },
      { id: "note_0123456789abcdef", state: "filed", target: "obsidian",
        message: "Added to Practice.md. You can undo it." },
    ],
  });
  await page.fill("#prompt", "add milk to my Practice note");
  await page.press("#prompt", "Enter");
  await page.waitForFunction(() => /Waiting for your approval card/
    .test(document.querySelector("#answer").innerText));
  await page.waitForFunction(() => /Added to Practice\.md/
    .test(document.querySelector("#answer").innerText), null, { timeout: 20000 });
  const answer = await page.locator("#answer").innerText();
  const calls = await page.evaluate(() => window.__noteCalls);
  const errors = page.__errors;
  await page.close();
  assert.doesNotMatch(answer, /Waiting/);
  assert.deepEqual(calls.map((c) => c.cmd), ["capture_note_status", "capture_note_status"],
    "a chat's waiting note must only be read, never filed again");
  assert.deepEqual(errors, [], JSON.stringify(errors));
});

await browser.close();
close();
console.log(fails.length ? `\n${fails.length} failed: ${fails.join(", ")}`
  : "\nnotes are filed by the PC, and the screen only repeats what the PC said");
process.exit(fails.length ? 1 : 0);
