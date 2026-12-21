/**
 * Settings -> Voice: training on this PC, how strict, private answers, the
 * guided test and the voice-ID model (voice-training.js, voice-panel.js,
 * voice_training.rs).
 *
 * Every status and every answer here is REAL: `K.TRAINING` is
 * tests/fixtures/voice-training-cases.json, the backend's own
 * jarvis_speech.status() and jarvis_voice_enroll.stage(), written by
 * tools/gen_voice_training_cases.py. The one thing made here is "an older
 * PC": today's real status minus the flags it added (`rounds`, `settings`,
 * `measure`), which is what a PC from before 2026-09-24 sends.
 *
 * What must hold (docs/JARVIS-API.md section 5.1; the owner's decisions):
 * - the PC's own plan: four condition rounds, twelve balanced phrases and
 *   three free-speech prompts; this desktop build records the first three
 *   conditions (its Rust sender accepts rounds 1-3) and says which one is not
 *   wired; ONE card at the end; "Train more" adds;
 * - the recordings the PC left out are offered again, topped up to the
 *   three a round needs, and only for this PC's own training;
 * - the Live-additions count, caps, drift guard and re-anchoring are the
 *   PC's own; reset is honestly not wired in this desktop build;
 * - the guided test's held-out FRR/FAR in the PC's own words, including the
 *   "not enough measured rows" answer, and that no threshold is applied;
 * - loosening a setting is only a card ("waiting for your approval"), and is
 *   held on a stale link; tightening is immediate and is never held;
 * - "voice check is enough" only while very strict;
 * - the guided test's numbers, and the "asked you to repeat" counts, in words;
 * - a small or missing voice-ID model is said plainly, with the README link;
 * - nothing is sent that raises a card while the link is stale, in the page
 *   AND in the Rust.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as K from "./uikit.mjs";
import { pythonFor } from "./lib/python.mjs";
import * as VT from "../src/voice-training.js";
import * as W from "../src/voice-settings.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");
const BACKEND_DIR = join(HERE, "..", "..", "backend");
// The interpreter is resolved once, `python3` else `python` (see
// tests/lib/python.mjs), and declared here rather than beside its first use so
// the `check` wrapper below can count skips against it.
const PY = pythonFor(BACKEND_DIR);
const T = K.TRAINING;
const S = T.statuses;
const A = (name) => K.TRAINING.answer(T.enroll[name]);
const WHERE = "in the Atlas bar, on the widget, or on your phone's Home screen";
/** The phrase THIS PC reports (`phraseOf`), which every sentence naming it
 *  must use - never a fixed word (the ruling of 2026-11-25). The real status
 *  below reports `hey_atlas`, so this is "Hey Atlas". */
const PHRASE = VT.phraseOf(S.strong_ready);
/** An older PC: today's status without the flags 2026-09-24 added. */
const older = (st) => {
  const c = JSON.parse(JSON.stringify(st));
  for (const k of ["rounds", "settings", "measure", "session", "round_asks", "training", "adaptation", "clear"]) {
    delete c.gate.training[k];
  }
  delete c.gate.settings;
  delete c.gate.models;
  delete c.gate.repeat;
  return c;
};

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
const VIEW = { width: 760, height: 2400 };
const open = (status, extra = {}) =>
  K.open(browser, base, "settings.html", { voice: { status }, ...extra }, VIEW);
const noRaw = (text) => {
  assert.doesNotMatch(text, /[{}]|HTTP \d|"available"|null|undefined|\[object|NaN/, `raw data on the page: ${text}`);
};
const calls = (page, cmd) => page.evaluate((c) => window.__vt.calls.filter((x) => x[0] === c).map((x) => x[1]), cmd);
const text = (page, id) => page.evaluate((i) => document.getElementById(i).innerText, id);
const click = async (page, box, label) => {
  await page.click(`#${box} button:text-is("${label}")`);
  await page.waitForTimeout(60);
};
/** Records every sentence of one round (or the test) and opens the review. */
async function readAll(page, box, n) {
  for (let i = 0; i < n; i += 1) {
    await click(page, box, "Record");
    await click(page, box, "Stop");
    await click(page, box, i === n - 1 ? "Review" : "Next sentence");
  }
}

/* ── The words, against every real status ───────────────────────────── */

await check("every real status reads as sentences, with no raw data", async () => {
  for (const [name, st] of Object.entries(S)) {
    const lines = [
      VT.modelLine(st)?.text, VT.noteLine(st), VT.trainingBlocker(st), VT.heldSession(st)?.line,
      W.lastTrainingLine(st.gate.training.last), VT.outlierLine(st.gate.training.last),
      VT.settingWaitingLine(VT.settingsView(st)?.waiting, WHERE),
      ...VT.repeatLines(st).map((l) => l.text),
      ...(VT.measureLines(st.gate.training.measure_last) || []),
      VT.planLine(VT.trainingPlan(st)), ...VT.introLines(VT.trainingPlan(st), st),
    ].filter(Boolean);
    for (const line of lines) {
      noRaw(line);
      assert.match(line, /[.!?)]$/, `${name}: "${line}" is not a sentence`);
    }
  }
});

await check("the PC's four conditions, twelve phrases and three prompts - all four conditions recordable here", async () => {
  const plan = VT.trainingPlan(S.strong_ready);
  assert.equal(plan.legacy, false);
  assert.equal(plan.missing, false);
  assert.equal(plan.add, false);
  assert.equal(plan.total, 4);
  assert.equal(plan.wiredTotal, 4);
  assert.deepEqual(plan.rounds.map((r) => r.round), [1, 2, 3, 4]);
  assert.deepEqual(plan.rounds.map((r) => r.wired), [true, true, true, true]);
  assert.deepEqual(plan.rounds.map((r) => r.items.length), [6, 6, 6, 4]);
  // Every balanced phrase and every free-speech prompt is used once in the
  // first three rounds; the fourth condition repeats opening phrases for its
  // own sub-print, so 16 read clips are sent for 15 distinct items. The first
  // three rounds each end with one wake sentence (field test 2026-12-12).
  const wired = plan.rounds.filter((r) => r.wired).flatMap((r) => r.items);
  assert.equal(wired.filter((i) => i.kind === "read").length, 16);
  assert.equal(wired.filter((i) => i.kind === "free").length, 3);
  assert.equal(wired.filter((i) => i.kind === "wake").length, 3);
  assert.equal(new Set(wired.map((i) => i.id)).size, 18);
  assert.deepEqual(plan.rounds.map((r) => r.ask),
    [1, 2, 3, 4].map((n) => S.strong_ready.gate.training.round_asks[String(n)]));
  assert.deepEqual([...VT.READ_PHRASES], S.strong_ready.gate.training.training.read_phrases);
  assert.deepEqual([...VT.FREE_SPEECH], S.strong_ready.gate.training.training.free_speech);
  assert.equal(VT.roundLine(plan, 1), "Round 2 of 4: about two to three metres away, on a table.");
  assert.equal(VT.roundLine(plan, 3), "Round 4 of 4: in another room, or at a different time of day.");
  assert.equal(VT.planLine(plan), "4 rounds on this PC, 22 recordings in all. Each round takes about a minute.");
  assert.deepEqual(VT.planLimitLines(plan), []);
});

await check("balanced sees the same four conditions; a PC without the new plan is not offered training", async () => {
  const plan = VT.trainingPlan(S.balanced);
  assert.deepEqual(plan.rounds.map((r) => r.round), [1, 2, 3, 4]);
  assert.equal(plan.wiredTotal, 4);
  const old = VT.trainingPlan(older(S.strong_ready));
  assert.equal(old.missing, true);
  assert.deepEqual(old.rounds, []);
  assert.match(VT.trainingBlocker(older(S.strong_ready)),
    /^This PC has not sent the new four-condition training plan yet\./);
});

await check("the recordings left out are asked for again, topped up to three, and added", async () => {
  const last = S.trained_outliers.gate.training.last;
  assert.deepEqual(last.outliers, [{ clip: 2, round: 2 }, { clip: 5, round: 2 }]);
  assert.equal(VT.outlierLine(last),
    "Atlas left out 2 recordings because they did not sound like the rest: round 2, recording 2 and round 2, recording 5. Record them again so it knows your voice in those conditions too.");
  const plan = VT.outlierPlan(S.trained_outliers, last.outliers);
  assert.equal(plan.add, true);
  assert.equal(plan.again, true);
  assert.deepEqual(plan.rounds.map((r) => r.round), [2]);
  assert.deepEqual(plan.rounds[0].items.map((i) => i.clip), [1, 4, 5]);
  assert.equal(plan.rounds[0].items.length >= 3, true);
  assert.equal(plan.rounds[0].wired, true);
  assert.equal(VT.roundLine(plan, 0), "Round 2 again: about two to three metres away, on a table.");
  // The fourth condition is wired now, so a left-out clip there can be redone.
  const fourth = VT.outlierPlan(S.strong_ready, [{ round: 4, clip: 1 }]);
  assert.deepEqual(fourth.rounds.map((r) => r.round), [4]);
  assert.equal(fourth.rounds[0].items.length >= 3, true);
  assert.equal(fourth.rounds[0].wired, true);
  // Most recordings unlike the rest: nothing saved, record again somewhere quieter.
  assert.match(VT.outlierLine(S.training_failed.gate.training.last), /^Most of those recordings did not sound like the same voice, so nothing was saved\./);
});

await check("what the PC answers to a round, in words", async () => {
  const held = VT.roundReply(A("round_held"), WHERE);
  assert.equal(held.held, true);
  assert.equal(held.text, T.enroll.round_held.body.message);
  const done = VT.roundReply(A("round_finish"), WHERE);
  assert.equal(done.finished, true);
  assert.equal(done.text, `Sent. A card is waiting to finish it. Approve it ${WHERE}.`);
  assert.equal(VT.roundReply(A("legacy_accepted"), WHERE).finished, true);
  assert.equal(VT.roundReply(A("round_bad_clip"), WHERE).text,
    "Clip 3 is too short (0.5 s) - read the whole sentence. That was in round 2.");
  assert.match(VT.roundReply(A("needs_model"), WHERE).text, /^No voice-ID model is installed/);
  assert.equal(VT.roundReply(A("card_waiting"), WHERE).tone, "bad");
});

await check("the settings: very strict and on screen by default, voice-is-enough only while very strict", async () => {
  const v = VT.settingsView(S.strong_ready);
  assert.deepEqual([v.strictness, v.privacy, v.voiceIsEnoughAllowed], ["very_strict", "private_on_screen", true]);
  const b = VT.settingsView(S.balanced);
  assert.deepEqual([b.strictness, b.privacy, b.voiceIsEnoughAllowed], ["balanced", "private_on_screen", false]);
  assert.equal(VT.settingsView(older(S.strong_ready)), null);
  assert.equal(VT.settingWaitingLine(VT.settingsView(S.setting_waiting).waiting, WHERE),
    `Waiting for your approval to change how strict the voice check is to "Balanced". Approve it ${WHERE} — nothing changes until you do.`);
  assert.equal(VT.settingReply(A("loosen_strictness"), WHERE).text,
    `Waiting for your approval. Approve it ${WHERE} — nothing changes until you do.`);
  assert.equal(VT.settingReply(A("tighten_strictness"), WHERE).text, "Done - that applies now.");
  assert.equal(VT.settingReply(A("tighten_already"), WHERE).text, "It was already set that way.");
  assert.equal(VT.settingReply(A("privacy_while_balanced"), WHERE).text,
    "Private answers can only be read aloud while the voice check is very strict - make it very strict first.");
  assert.equal(W.lastTrainingLine(S.balanced.gate.training.last, S.balanced), "Approved: \"Balanced\" is on now.");
  assert.equal(W.lastTrainingLine(S.voice_is_enough.gate.training.last, S.voice_is_enough),
    "Approved: \"Voice check is enough\" is on now.");
  assert.equal(W.lastTrainingLine(S.cancelled.gate.training.last), "The last training was cancelled, and its recordings were deleted.");
});

await check("how a strictness, privacy or memory card ended: the words both apps use, never a training's", async () => {
  // The real `last` shape (the balanced status's), with the setting and
  // outcome of each card. "(recommended)" is never in the sentence.
  const card = (setting, value, outcome) => ({ ...S.balanced.gate.training.last, setting, value, outcome });
  const now = S.strong_ready; // very strict, on screen, memory read aloud
  const cases = [
    [card("memory", "memory_aloud", "setting_changed"), "Approved: \"Read aloud\" is on now."],
    [card("memory", "memory_aloud", "denied"), "You said no, so \"Read aloud\" stays."],
    [card("memory", "memory_aloud", "timed_out"), "Nobody answered the card in time, so nothing changed."],
    [card("memory", "memory_aloud", "withdrawn"), "You made it stricter while the card waited, so approving it changed nothing."],
    [card("strictness", "balanced", "denied"), "You said no, so \"Very strict\" stays."],
    [card("privacy", "voice_is_enough", "denied"), "You said no, so \"Stay on screen\" stays."],
    [card("privacy", "voice_is_enough", "timed_out"), "Nobody answered the card in time, so nothing changed."],
    [card("strictness", "balanced", "withdrawn"), "You made it stricter while the card waited, so approving it changed nothing."],
  ];
  for (const [last, want] of cases) {
    const got = W.lastTrainingLine(last, now);
    assert.equal(got, want, `${last.setting} ${last.outcome}`);
    assert.doesNotMatch(got, /training|recommended/i);
  }
  assert.equal(W.lastTrainingLine(card("memory", "memory_on_screen", "failed")),
    "The change to answers that use what Jarvis remembers failed.");
  // No status to name what stayed: still not a training's words.
  assert.equal(W.lastTrainingLine(card("memory", "memory_aloud", "denied")), "You said no, so nothing changed.");
  // The buttons say which is recommended; the sentences above do not.
  assert.deepEqual([VT.STRICTNESS, VT.PRIVACY, VT.MEMORY].map((l) => l.map(VT.choiceText)), [
    ["Very strict (recommended)", "Balanced"],
    ["Stay on screen (recommended)", "Voice check is enough"],
    ["Read aloud (recommended)", "Keep on screen"],
  ]);
  // Word for word what the phone says (StrictVoice.kt, pinned by
  // VoiceStrictTest.kt): one wording for both apps. The last two sentences
  // say plainly what the voice check cannot do (a recording or a clone).
  assert.equal(VT.STRICTNESS[0].detail,
    "Needs about 2 seconds of speech and a close match. Best at turning other people away; " +
    "now and then it may ask you to say it again. It tells your voice from other people's. " +
    "It cannot tell your voice from a recording or a copy of it.");
});

await check("\"asked you to repeat\" and the guided test, in plain words", async () => {
  assert.deepEqual(VT.repeatLines(S.measured_and_counted).map((l) => l.text),
    ["Very strict: Atlas asked you to repeat 2 of the last 5 times. (3 turned away, 1 too short.)"]);
  assert.equal(VT.repeatLines(S.strong_ready)[0].id, "none");
  const lines = VT.measureLines(S.measured_and_counted.gate.training.measure_last);
  assert.deepEqual(lines, [
    "Very strict let 15 of 20 through; balanced 17 of 20.",
    "So at very strict, Atlas would have asked you to repeat 5 of 20 sentences; at balanced, 3.",
    "2 of them were too short for very strict, which needs about 2 seconds of speech. Saying a little more helps.",
  ]);
  assert.deepEqual(VT.measureReply(A("measure")).lines, lines);
  assert.equal(VT.testSentences(PHRASE).length, S.strong_ready.gate.training.limits.measure_max_clips);
});

await check("the voice-ID model: the stronger one, only the small one, or none - with the README step", async () => {
  assert.equal(VT.modelLine(S.strong_ready).tone, "ok");
  const small = VT.modelLine(S.small_only);
  assert.equal(small.tone, "warn");
  assert.match(small.text, /^Only the small voice-ID model is installed, so very strict will turn you away far more often\./);
  assert.equal(small.link, VT.README_STRONGER);
  const none = VT.modelLine(S.no_model);
  assert.match(none.text, /^No voice-ID model is installed/);
  assert.equal(none.link, VT.README_MODEL);
  // The links point at headings that are really in the README.
  const readme = read("../backend/README.md");
  assert.ok(readme.includes("# The stricter voice check (2026-09-24) — only your voice, and more sure of it"));
  assert.ok(readme.includes("## Install the better voice check (recommended)"));
  assert.match(VT.trainingBlocker(S.no_model), /^No voice-ID model is installed on your PC, so training cannot help yet/);
  assert.equal(VT.modelLine(older(S.strong_ready)), null);
});

await check("clip problems: silent, too short, too long", async () => {
  assert.match(VT.clipProblem({ seconds: 3, peak: 0.001 }, S.strong_ready), /^That was silent\./);
  assert.equal(VT.clipProblem({ seconds: 0.4, peak: 0.3 }, S.strong_ready),
    "That was too short. Press Record, read the whole sentence, then press Stop.");
  assert.equal(VT.clipProblem({ seconds: 10.5, peak: 0.3 }, S.strong_ready), "That was too long. Keep it under 10 seconds.");
  assert.equal(VT.clipProblem({ seconds: 2.6, peak: 0.3 }, S.strong_ready), null);
});

/* ── The page ───────────────────────────────────────────────────────── */

await check("four recordable condition rounds, 22 recordings, finish only on the last - ONE card", async () => {
  const page = await open(S.strong_ready, { vt: { sends: [A("round_held"), A("round_2_held"), A("round_2_held"), A("round_finish")] } });
  await click(page, "vt-train", "Train my voice");
  const intro = await text(page, "vt-train");
  assert.match(intro, /12 short phrases/);
  assert.match(intro, /3 prompts in your own words/);
  assert.match(intro, /across 4 listening conditions/);
  assert.match(intro, /Each round records 4 of the phrases/);
  assert.match(intro, /The fourth condition repeats 4 phrases/);
  assert.match(intro, /The first 3 rounds also have one sentence that starts with "Hey Atlas"/);
  assert.ok(!intro.includes("first 3 of the 4 conditions"), "no condition is unwired now");
  await click(page, "vt-train", "Start");
  assert.match(await text(page, "vt-train"),
    /Round 1 of 4: normal, close to the microphone\.\s+Sentence 1 of 5\s+The blue boat floats slowly over the cold deep water\./);
  await readAll(page, "vt-train", 6);
  await click(page, "vt-train", "Send round 1");
  assert.match(await text(page, "vt-train"), /Round 1 is kept on your PC, in memory only\./);
  for (const r of [2, 3]) {
    await click(page, "vt-train", `Start round ${r}`);
    await readAll(page, "vt-train", 6);
    await click(page, "vt-train", `Send round ${r}`);
  }
  await click(page, "vt-train", "Start round 4");
  await readAll(page, "vt-train", 4);
  await click(page, "vt-train", "Send to your PC");
  const sends = await calls(page, "send_voice_training");
  const starts = await calls(page, "start_voice_sample");
  const all = await text(page, "vt-train");
  const errors = page.__errors;
  await page.close();
  assert.deepEqual(sends.map((s) => [s.round, s.finish, s.add, s.legacy, s.slots.length]),
    [[1, false, false, false, 6], [2, false, false, false, 6], [3, false, false, false, 6], [4, true, false, false, 4]]);
  assert.deepEqual(sends[1].slots, [...Array(6)].map((_, i) => `t2-${i}`));
  assert.equal(starts.length, 22);
  assert.match(all, new RegExp(`Sent\\. A card is waiting to finish it\\. Approve it ${WHERE}\\.`));
  noRaw(all);
  assert.deepEqual(errors, []);
  // Every condition the PC's plan lists is sent, including the fourth.
  assert.ok(sends.some((s) => s.round === 4));
});

await check("a PC without the new plan is not offered training, and says exactly what is missing", async () => {
  const page = await open(older(S.strong_ready));
  const words = await text(page, "vt-train");
  const buttons = await page.evaluate(() => [...document.querySelectorAll("#vt-train button")].map((b) => b.innerText));
  const settingsHidden = await page.evaluate(() => document.getElementById("vt-settings").hidden);
  await page.close();
  assert.match(words, /^This PC has not sent the new four-condition training plan yet\./);
  assert.ok(!buttons.includes("Train my voice"), `${buttons}`);
  assert.equal(settingsHidden, true, "an older PC has no strictness settings to show");
});

await check("\"Train more\" adds, and is offered only once a voice is trained", async () => {
  const page = await open(S.strong_ready, { vt: { sends: [A("round_held"), A("round_2_held"), A("add_finish")] } });
  await click(page, "vt-train", "Train more");
  assert.match(await text(page, "vt-train"), /Nothing it had is deleted\./);
  await click(page, "vt-train", "Start");
  await readAll(page, "vt-train", 6);
  await click(page, "vt-train", "Send round 1");
  const sends = await calls(page, "send_voice_training");
  await page.close();
  assert.equal(sends[0].add, true);
  const bare = JSON.parse(JSON.stringify(S.strong_ready));
  for (const print of Object.values(bare.gate.prints)) print.trained = false;
  const untrained = await open(bare);
  const buttons = await untrained.evaluate(() => [...document.querySelectorAll("#vt-train button")].map((b) => b.innerText));
  await untrained.close();
  assert.deepEqual(buttons, ["Train my voice"]);
});

await check("a silent or short recording must be made again before going on", async () => {
  const page = await open(S.strong_ready, { vt: { take: { seconds: 2.4, peak: 0.002 } } });
  await click(page, "vt-train", "Train my voice");
  await click(page, "vt-train", "Start");
  await click(page, "vt-train", "Record");
  await click(page, "vt-train", "Stop");
  const words = await text(page, "vt-train");
  const nextDisabled = await page.evaluate(() =>
    [...document.querySelectorAll("#vt-train button")].find((b) => b.innerText === "Next sentence").disabled);
  await page.close();
  assert.match(words, /That was silent\. Check the microphone/);
  assert.equal(nextDisabled, true);
});

await check("on a stale link the round that raises the card is held, and says why; the rounds before it are not", async () => {
  // The merged plan has four conditions and this desktop records all four.
  // Rounds 1-3 are held on the PC in memory (no card), round 4 is the one that
  // raises the card, so only round 4 is held on a stale link.
  const page = await open(S.balanced, { link: { stale: true } });
  await click(page, "vt-train", "Train my voice");
  await click(page, "vt-train", "Start");
  await readAll(page, "vt-train", 6);
  const round1 = await page.evaluate(() =>
    [...document.querySelectorAll("#vt-train button")].find((b) => b.innerText === "Send round 1").disabled);
  assert.equal(round1, false, "a round that is only held in memory is not held back");
  await click(page, "vt-train", "Send round 1");
  for (const r of [2, 3]) {
    await click(page, "vt-train", `Start round ${r}`);
    await readAll(page, "vt-train", 6);
    await click(page, "vt-train", `Send round ${r}`);
  }
  await click(page, "vt-train", "Start round 4");
  await readAll(page, "vt-train", 4);
  const send = await page.evaluate(() =>
    [...document.querySelectorAll("#vt-train button")].find((b) => b.innerText === "Send to your PC").disabled);
  const words = await text(page, "vt-train");
  await page.close();
  assert.equal(send, true);
  assert.match(words, /The connection to Jarvis is catching up, so this cannot be sent until it does\./);
});

await check("rounds the PC already holds: carry on from the next, or delete them", async () => {
  const page = await open(S.session_held);
  assert.match(await text(page, "vt-train"), /Your PC is keeping round 1 of a training from this PC \(12 recordings\)/);
  await click(page, "vt-train", "Carry on");
  await click(page, "vt-train", "Start");
  assert.match(await text(page, "vt-train"), /^Round 2 of 4: about two to three/);
  await click(page, "vt-train", "Cancel");
  const cancels = await calls(page, "cancel_voice_training");
  await page.close();
  assert.equal(cancels.length, 1, "cancelling after carrying on deletes what the PC holds");

  const del = await open(S.session_held);
  await click(del, "vt-train", "Delete them");
  const c2 = await calls(del, "cancel_voice_training");
  const said = await text(del, "vt-train");
  await del.close();
  assert.equal(c2.length, 1);
  assert.match(said, /The recordings were deleted\./);
});

await check("another app's training, a waiting card, or no voice-ID model: training is not offered, and the page says why", async () => {
  for (const [st, words] of [
    [S.phone_session_held, /Your phone is in the middle of a training\./],
    [S.training_waiting, /A voice card is already waiting\. Answer it first\./],
    [S.no_model, /No voice-ID model is installed on your PC, so training cannot help yet/],
  ]) {
    const page = await open(st);
    const all = await text(page, "vt-train");
    const buttons = await page.evaluate(() => [...document.querySelectorAll("#vt-train button")].map((b) => b.innerText));
    await page.close();
    assert.match(all, words);
    assert.ok(!buttons.includes("Train my voice"), `${buttons}`);
  }
});

await check("the left-out recordings are offered again only after THIS PC's training", async () => {
  const ours = await open(S.trained_outliers, { vt: { sends: [A("add_finish")] } });
  // This PC sent a training just before the PC's outcome (the fixture's
  // fixed time, 1790000000), and has not seen an outcome since.
  await ours.evaluate(() => localStorage.setItem("jarvis.voice.trainedAt", JSON.stringify({ sent: 1789999990, at: null })));
  await ours.reload();
  await ours.waitForTimeout(300);
  const said = await text(ours, "vt-train");
  assert.match(said, /Atlas left out 2 recordings/);
  await click(ours, "vt-train", "Record those again");
  await click(ours, "vt-train", "Start");
  assert.match(await text(ours, "vt-train"), /^Round 2 again: about two to three[\s\S]*Sentence 1 of 2\s+Judge the quick brown fox/);
  await readAll(ours, "vt-train", 3);
  await click(ours, "vt-train", "Send to your PC");
  const sends = await calls(ours, "send_voice_training");
  await ours.close();
  assert.deepEqual(sends.map((s) => [s.round, s.add, s.finish, s.slots]), [[2, true, true, ["t2-1", "t2-4", "t2-5"]]]);

  const theirs = await open(S.trained_outliers);
  const words = await text(theirs, "vt-train");
  await theirs.close();
  assert.doesNotMatch(words, /left out/, "a training from the phone is not the PC's to redo");
  // This PC's own outcome was an earlier one: a later outcome is not ours.
  const later = await open(S.trained_outliers);
  await later.evaluate(() => localStorage.setItem("jarvis.voice.trainedAt", JSON.stringify({ sent: 1789999000, at: 1789999500 })));
  await later.reload();
  await later.waitForTimeout(300);
  const laterWords = await text(later, "vt-train");
  await later.close();
  assert.doesNotMatch(laterWords, /left out/, "only the first outcome after this PC's training is its own");
});

await check("loosening is a card and says so; tightening is at once; the choice shows what Jarvis says", async () => {
  const page = await open(S.strong_ready);
  await page.click('#vt-strictness button[data-value="balanced"]');
  await page.waitForTimeout(150);
  const status = await text(page, "vt-setting-status");
  const pressed = await page.evaluate(() =>
    document.querySelector('#vt-strictness button[aria-pressed="true"]').dataset.value);
  const sent = await calls(page, "set_voice_setting");
  await page.close();
  assert.deepEqual(sent, [{ setting: "strictness", value: "balanced" }]);
  assert.equal(status, `Waiting for your approval. Approve it ${WHERE} — nothing changes until you do.`);
  assert.equal(pressed, "very_strict", "nothing changes until the card is approved");

  const bal = await open(S.balanced);
  const disabled = await bal.evaluate(() =>
    document.querySelector('#vt-privacy button[data-value="voice_is_enough"]').disabled);
  assert.equal(disabled, true, "voice-is-enough only while very strict");
  assert.match(await text(bal, "vt-privacy-note"), /can only be chosen while the check is very strict/);
  await bal.click('#vt-strictness button[data-value="very_strict"]');
  await bal.waitForTimeout(150);
  assert.equal(await text(bal, "vt-setting-status"), "Done - that applies now.");
  await bal.close();

  const waiting = await open(S.setting_waiting);
  const line = await text(waiting, "vt-setting-waiting");
  await waiting.close();
  assert.match(line, /^Waiting for your approval to change how strict the voice check is to "Balanced"\./);
});

await check("on a stale link only loosening is held; tightening still goes", async () => {
  const page = await open(S.balanced, { link: { stale: true } });
  await page.click('#vt-strictness button[data-value="very_strict"]');
  await page.waitForTimeout(150);
  const tight = await calls(page, "set_voice_setting");
  await page.close();
  assert.deepEqual(tight, [{ setting: "strictness", value: "very_strict" }]);
  const loose = await open(S.strong_ready, { link: { stale: true } });
  await loose.click('#vt-privacy button[data-value="voice_is_enough"]');
  await loose.waitForTimeout(150);
  const none = await calls(loose, "set_voice_setting");
  const said = await text(loose, "vt-setting-status");
  await loose.close();
  assert.deepEqual(none, []);
  assert.match(said, /catching up/);
});

await check("answers that use memories: read aloud by default; keeping them on screen is at once; back asks", async () => {
  const page = await open(S.strong_ready);
  const shown = await page.evaluate(() => !document.getElementById("vt-memory-box").hidden);
  const pressed = await page.evaluate(() =>
    document.querySelector('#vt-memory button[aria-pressed="true"]').dataset.value);
  assert.equal(shown, true, "offered when the PC reports it");
  assert.equal(pressed, "memory_aloud", "the owner's default");
  assert.match(await text(page, "vt-memory-note"), /Anyone near the speaker will hear them/);
  await page.click('#vt-memory button[data-value="memory_on_screen"]');
  await page.waitForTimeout(150);
  assert.deepEqual(await calls(page, "set_voice_setting"), [{ setting: "memory", value: "memory_on_screen" }]);
  await page.close();
  // An older PC (no memory in its settings): not offered at all.
  const older = JSON.parse(JSON.stringify(S.strong_ready));
  delete older.gate.settings.memory;
  const old = await open(older);
  const hidden = await old.evaluate(() => document.getElementById("vt-memory-box").hidden);
  await old.close();
  assert.equal(hidden, true);
  assert.equal(VT.loosens("memory", "memory_aloud"), true);
  assert.equal(VT.loosens("memory", "memory_on_screen"), false);
});

await check("while \"voice check is enough\" is on, the memory choices are disabled and say why", async () => {
  const page = await open(S.voice_is_enough);
  const got = await page.evaluate(() => ({
    disabled: [...document.querySelectorAll("#vt-memory button")].map((b) => b.disabled),
    labels: [...document.querySelectorAll("#vt-strictness button, #vt-privacy button, #vt-memory button")].map((b) => b.textContent),
    note: document.getElementById("vt-memory-note").textContent,
  }));
  await page.close();
  assert.deepEqual(got.disabled, [true, true]);
  assert.equal(got.note,
    "\"Voice check is enough\" already reads these answers aloud. Choose \"Stay on screen\" above to use this setting.");
  assert.deepEqual(got.labels, ["Very strict (recommended)", "Balanced", "Stay on screen (recommended)",
    "Voice check is enough", "Read aloud (recommended)", "Keep on screen"]);
  // CONTROL: on screen, both can be pressed.
  const on = await open(S.strong_ready);
  const free = await on.evaluate(() => [...document.querySelectorAll("#vt-memory button")].map((b) => b.disabled));
  await on.close();
  assert.deepEqual(free, [false, false]);
});

/** A status from a PC with decision 13's setting, as `value`, said in
 *  `gate.settings` or only in `gate`. (The fixtures carry it in both since
 *  they were regenerated from the backend.) */
const withSensitive = (st, value, where = "settings") => {
  const c = withoutSensitive(st);
  if (where === "settings") c.gate.settings.sensitive_memory = value;
  else c.gate.sensitive_memory = value;
  return c;
};
/** The same status from a PC older than decision 13: no such setting. */
function withoutSensitive(st) {
  const c = JSON.parse(JSON.stringify(st));
  delete c.gate.settings.sensitive_memory;
  delete c.gate.sensitive_memory;
  return c;
}

await check("answers that use sensitive saved facts: on screen by default, the contract's words, and only when the PC has it", async () => {
  assert.deepEqual(VT.SENSITIVE_MEMORY.map(VT.choiceText), ["Keep on screen (recommended)", "Read aloud"]);
  assert.equal(VT.SENSITIVE_MEMORY[0].detail,
    "Answers that use a saved fact about your health, money, passwords or other people's private details are shown, not read aloud.");
  assert.equal(VT.SENSITIVE_MEMORY[1].detail,
    "Those answers are read aloud when your voice passes the check. Anyone near the speaker will hear them.");
  assert.equal(VT.loosens("sensitive_memory", "sensitive_aloud"), true);
  assert.equal(VT.loosens("sensitive_memory", "sensitive_on_screen"), false);
  // Read from gate.settings, or gate itself; anything else is not offered.
  assert.equal(VT.settingsView(withSensitive(S.strong_ready, "sensitive_on_screen")).sensitiveMemory, "sensitive_on_screen");
  assert.equal(VT.settingsView(withSensitive(S.strong_ready, "sensitive_aloud", "gate")).sensitiveMemory, "sensitive_aloud");
  assert.equal(VT.settingsView(withSensitive(S.strong_ready, "loud")).sensitiveMemory, "");
  assert.equal(VT.settingsView(withoutSensitive(S.strong_ready)).sensitiveMemory, "");

  const page = await open(withSensitive(S.strong_ready, "sensitive_on_screen"));
  const got = await page.evaluate(() => ({
    shown: !document.getElementById("vt-sensitive-box").hidden,
    title: document.querySelector("#vt-sensitive-box h3").textContent,
    labels: [...document.querySelectorAll("#vt-sensitive button")].map((b) => b.textContent),
    pressed: document.querySelector('#vt-sensitive button[aria-pressed="true"]').dataset.value,
  }));
  const note = await text(page, "vt-sensitive-note");
  await page.close();
  assert.equal(got.shown, true, "not offered by a PC that reports it");
  assert.equal(got.title, "Answers that use sensitive saved facts");
  assert.deepEqual(got.labels, ["Keep on screen (recommended)", "Read aloud"]);
  assert.equal(got.pressed, "sensitive_on_screen");
  assert.match(note, /health, money, passwords or other people's private details are shown, not read aloud/);
  // A PC without it ("" or missing): not offered at all.
  const old = await open(withoutSensitive(S.strong_ready));
  const hidden = await old.evaluate(() => document.getElementById("vt-sensitive-box").hidden);
  await old.close();
  assert.equal(hidden, true);
});

await check("sensitive saved facts under \"Keep on screen\" for memories: the note says that already covers them", async () => {
  const NOTE = "\"Keep on screen\" above already keeps these answers on screen.";
  assert.equal(VT.SENSITIVE_COVERED_NOTE, NOTE);
  const withMemory = (st, memory) => {
    const c = JSON.parse(JSON.stringify(st));
    c.gate.settings.memory = memory;
    return c;
  };
  const covered = withMemory(withSensitive(S.strong_ready, "sensitive_aloud"), "memory_on_screen");
  assert.equal(VT.sensitiveCovered(VT.settingsView(covered)), true);
  const page = await open(covered);
  const note = await text(page, "vt-sensitive-note");
  const free = await page.evaluate(() => [...document.querySelectorAll("#vt-sensitive button")].map((b) => b.disabled));
  await page.close();
  assert.ok(note.endsWith(NOTE), note);
  assert.match(note, /^Those answers are read aloud/, "the chosen one's own words stay");
  assert.deepEqual(free, [false, false], "still usable: it takes over if the memory choice changes");
  // CONTROL: memories read aloud - this choice is what holds them back.
  const aloud = await open(withMemory(withSensitive(S.strong_ready, "sensitive_on_screen"), "memory_aloud"));
  const plain = await text(aloud, "vt-sensitive-note");
  await aloud.close();
  assert.ok(!plain.includes(NOTE), plain);
  // CONTROL: "Voice check is enough" makes the memory choice moot, so it
  // covers nothing - no note.
  const moot = withMemory(withSensitive(S.voice_is_enough, "sensitive_on_screen"), "memory_on_screen");
  assert.equal(VT.sensitiveCovered(VT.settingsView(moot)), false);
  const mootPage = await open(moot);
  const mootNote = await text(mootPage, "vt-sensitive-note");
  await mootPage.close();
  assert.ok(!mootNote.includes(NOTE), mootNote);
});

await check("sensitive saved facts: keeping them on screen is at once; Read aloud asks, and is held on a stale link", async () => {
  // Never moot: it holds even under "Voice check is enough".
  const moot = await open(withSensitive(S.voice_is_enough, "sensitive_on_screen"));
  const free = await moot.evaluate(() => [...document.querySelectorAll("#vt-sensitive button")].map((b) => b.disabled));
  await moot.close();
  assert.deepEqual(free, [false, false]);
  // Aloud -> on screen: sent at once, even on a stale link.
  const tighten = await open(withSensitive(S.strong_ready, "sensitive_aloud"), { link: { stale: true } });
  await tighten.click('#vt-sensitive button[data-value="sensitive_on_screen"]');
  await tighten.waitForTimeout(150);
  const sentTight = await calls(tighten, "set_voice_setting");
  await tighten.close();
  assert.deepEqual(sentTight, [{ setting: "sensitive_memory", value: "sensitive_on_screen" }]);
  // On screen -> aloud on a stale link: nothing sent, and it says why.
  const held = await open(withSensitive(S.strong_ready, "sensitive_on_screen"), { link: { stale: true } });
  await held.click('#vt-sensitive button[data-value="sensitive_aloud"]');
  await held.waitForTimeout(150);
  const none = await calls(held, "set_voice_setting");
  const said = await text(held, "vt-setting-status");
  await held.close();
  assert.deepEqual(none, []);
  assert.match(said, /catching up/);
  // On a live link it is sent - the PC answers with the card.
  const live = await open(withSensitive(S.strong_ready, "sensitive_on_screen"));
  await live.click('#vt-sensitive button[data-value="sensitive_aloud"]');
  await live.waitForTimeout(150);
  const sent = await calls(live, "set_voice_setting");
  await live.close();
  assert.deepEqual(sent, [{ setting: "sensitive_memory", value: "sensitive_aloud" }]);
  // The waiting line and the last-card line name it.
  assert.match(VT.settingWaitingLine({ setting: "sensitive_memory", value: "sensitive_aloud" }, WHERE),
    /^Waiting for your approval to change answers that use sensitive saved facts to "Read aloud"\./);
  const card = { ...S.balanced.gate.training.last, setting: "sensitive_memory", value: "sensitive_aloud" };
  const now = withSensitive(S.strong_ready, "sensitive_on_screen");
  assert.equal(W.lastTrainingLine({ ...card, outcome: "setting_changed" }, now), "Approved: \"Read aloud\" is on now.");
  assert.equal(W.lastTrainingLine({ ...card, outcome: "denied" }, now), "You said no, so \"Keep on screen\" stays.");
  // CONTROL: the Rust knows the setting, and holds only its loosening.
  const rust = read("src-tauri/src/voice_training.rs");
  assert.match(rust, /\("sensitive_memory", "sensitive_aloud"\) => \{?\s*Ok\(\("sensitive_memory", "sensitive_aloud", true\)\)/);
  assert.match(rust, /\("sensitive_memory", "sensitive_on_screen"\) => \{?\s*Ok\(\("sensitive_memory", "sensitive_on_screen", false\)\)/);
});

/** The same status with the fifth setting ("hands_free") at `value`, or,
 *  with `value` undefined, from a PC older than it. */
const withHandsFree = (st, value, where = "settings") => {
  const c = JSON.parse(JSON.stringify(st));
  delete c.gate.settings.hands_free;
  delete c.gate.hands_free;
  if (value === undefined) return c;
  if (where === "settings") c.gate.settings.hands_free = value;
  else c.gate.hands_free = value;
  return c;
};

await check("hands-free (\"Hey Atlas\"): same as the talk button by default, the agreed words, and only when the PC has it", async () => {
  assert.deepEqual(VT.handsFree(PHRASE).map(VT.choiceText), ["Same as the talk button (default)", "Only trust the talk button"]);
  assert.equal(VT.handsFree(PHRASE)[0].detail,
    "A question started with \"Hey Atlas\" is trusted like one where you press the button.");
  assert.equal(VT.handsFree(PHRASE)[1].detail,
    "Hey Atlas still works, but it cannot teach Atlas facts without a card, and memory or private answers stay on screen. Safer if a recording of your voice could be played near the microphone.");
  assert.equal(VT.loosens("hands_free", "same_as_button"), true);
  assert.equal(VT.loosens("hands_free", "button_only"), false);
  // The REAL status (the backend's own, regenerated) carries it.
  assert.equal(VT.settingsView(S.strong_ready).handsFree, "same_as_button");
  assert.equal(VT.settingsView(withHandsFree(S.strong_ready, "button_only", "gate")).handsFree, "button_only");
  assert.equal(VT.settingsView(withHandsFree(S.strong_ready, "everyone")).handsFree, "");
  assert.equal(VT.settingsView(withHandsFree(S.strong_ready)).handsFree, "");

  const page = await open(S.strong_ready);
  const got = await page.evaluate(() => ({
    shown: !document.getElementById("vt-handsfree-box").hidden,
    title: document.querySelector("#vt-handsfree-box h3").textContent,
    labels: [...document.querySelectorAll("#vt-handsfree button")].map((b) => b.textContent),
    pressed: document.querySelector('#vt-handsfree button[aria-pressed="true"]').dataset.value,
  }));
  const note = await text(page, "vt-handsfree-note");
  await page.close();
  assert.equal(got.shown, true, "not offered by a PC that reports it");
  assert.equal(got.title, "Hands-free (\"Hey Atlas\")");
  assert.deepEqual(got.labels, ["Same as the talk button (default)", "Only trust the talk button"]);
  assert.equal(got.pressed, "same_as_button");
  assert.equal(note, VT.handsFree(PHRASE)[0].detail);
  // A PC without it: not offered at all.
  const old = await open(withHandsFree(S.strong_ready));
  const hidden = await old.evaluate(() => document.getElementById("vt-handsfree-box").hidden);
  await old.close();
  assert.equal(hidden, true);
});

await check("hands-free: \"only trust the talk button\" is at once; going back asks, and is held on a stale link", async () => {
  // Same -> button only: sent at once, even on a stale link.
  const tighten = await open(S.strong_ready, { link: { stale: true } });
  await tighten.click('#vt-handsfree button[data-value="button_only"]');
  await tighten.waitForTimeout(150);
  const sentTight = await calls(tighten, "set_voice_setting");
  await tighten.close();
  assert.deepEqual(sentTight, [{ setting: "hands_free", value: "button_only" }]);
  // Button only -> same, on a stale link: nothing sent, and it says why.
  const strict = withHandsFree(S.strong_ready, "button_only");
  const held = await open(strict, { link: { stale: true } });
  await held.click('#vt-handsfree button[data-value="same_as_button"]');
  await held.waitForTimeout(150);
  const none = await calls(held, "set_voice_setting");
  const said = await text(held, "vt-setting-status");
  const note = await text(held, "vt-handsfree-note");
  await held.close();
  assert.deepEqual(none, []);
  assert.match(said, /catching up/);
  assert.equal(note, VT.handsFree(PHRASE)[1].detail);
  // On a live link it is sent - the PC answers with the card.
  const live = await open(strict);
  await live.click('#vt-handsfree button[data-value="same_as_button"]');
  await live.waitForTimeout(150);
  const sent = await calls(live, "set_voice_setting");
  await live.close();
  assert.deepEqual(sent, [{ setting: "hands_free", value: "same_as_button" }]);
  // The waiting line and the last-card lines name it, in the same shape.
  assert.match(VT.settingWaitingLine({ setting: "hands_free", value: "same_as_button" }, WHERE),
    /^Waiting for your approval to change how far "Hey Atlas" is trusted to "Same as the talk button"\./);
  const card = { ...S.balanced.gate.training.last, setting: "hands_free", value: "same_as_button" };
  assert.equal(W.lastTrainingLine({ ...card, outcome: "setting_changed" }, strict),
    "Approved: \"Same as the talk button\" is on now.");
  assert.equal(W.lastTrainingLine({ ...card, outcome: "denied" }, strict),
    "You said no, so \"Only trust the talk button\" stays.");
  assert.equal(W.lastTrainingLine({ ...card, outcome: "timed_out" }, strict),
    "Nobody answered the card in time, so nothing changed.");
  assert.equal(W.lastTrainingLine({ ...card, outcome: "withdrawn" }, strict),
    "You made it stricter while the card waited, so approving it changed nothing.");
  assert.equal(W.lastTrainingLine({ ...card, outcome: "refused", reason: "no" }, strict),
    "Your PC refused the change to how far \"Hey Atlas\" is trusted: no.");
  // CONTROL: the Rust knows the setting, and holds only its loosening.
  const rust = read("src-tauri/src/voice_training.rs");
  assert.match(rust, /\("hands_free", "same_as_button"\) => \{?\s*Ok\(\("hands_free", "same_as_button", true\)\)/);
  assert.match(rust, /\("hands_free", "button_only"\) => \{?\s*Ok\(\("hands_free", "button_only", false\)\)/);
});

/** The same status with the sixth setting ("hands_free_screen") at
 *  `value`, or, with `value` undefined, from a PC older than it. */
const withScreen = (st, value, where = "settings") => {
  const c = JSON.parse(JSON.stringify(st));
  delete c.gate.settings.hands_free_screen;
  delete c.gate.hands_free_screen;
  if (value === undefined) return c;
  if (where === "settings") c.gate.settings.hands_free_screen = value;
  else c.gate.hands_free_screen = value;
  return c;
};

await check("answers about your screen or the camera after \"Hey Atlas\": on screen by default, the agreed words, and only when the PC has it", async () => {
  assert.deepEqual(VT.handsFreeScreen(PHRASE).map(VT.choiceText), ["Keep on screen (recommended)", "Read aloud"]);
  assert.equal(VT.handsFreeScreen(PHRASE)[0].detail,
    "With \"Only trust the talk button\" chosen, a question about your screen or the camera that starts with \"Hey Atlas\" gets a written answer only.");
  assert.equal(VT.handsFreeScreen(PHRASE)[1].detail,
    "Those answers are read aloud, even with \"Only trust the talk button\" chosen. Anyone near the speaker will hear them.");
  assert.equal(VT.SCREEN_ONLY_WHEN_STRICT_NOTE,
    "This only matters when \"Only trust the talk button\" is chosen above. With \"Same as the talk button\", answers about your screen or the camera are read aloud already.");
  assert.equal(VT.loosens("hands_free_screen", "screen_aloud"), true);
  assert.equal(VT.loosens("hands_free_screen", "screen_on_screen"), false);
  // The REAL status (the backend's own, regenerated) carries it.
  assert.equal(VT.settingsView(S.strong_ready).handsFreeScreen, "screen_on_screen");
  assert.equal(VT.settingsView(withScreen(S.strong_ready, "screen_aloud", "gate")).handsFreeScreen, "screen_aloud");
  assert.equal(VT.settingsView(withScreen(S.strong_ready, "loud")).handsFreeScreen, "");
  assert.equal(VT.settingsView(withScreen(S.strong_ready)).handsFreeScreen, "");

  // Under "Same as the talk button" (the real status's default): shown,
  // with the note that it only matters under the stricter choice - and
  // both choices can still be pressed.
  const page = await open(S.strong_ready);
  const got = await page.evaluate(() => ({
    shown: !document.getElementById("vt-screen-box").hidden,
    title: document.querySelector("#vt-screen-box h3").textContent,
    labels: [...document.querySelectorAll("#vt-screen button")].map((b) => b.textContent),
    pressed: document.querySelector('#vt-screen button[aria-pressed="true"]').dataset.value,
    disabled: [...document.querySelectorAll("#vt-screen button")].map((b) => b.disabled),
  }));
  const note = await text(page, "vt-screen-note");
  await page.close();
  assert.equal(got.shown, true, "not offered by a PC that reports it");
  assert.equal(got.title, "Answers about your screen or the camera after \"Hey Atlas\"");
  assert.deepEqual(got.labels, ["Keep on screen (recommended)", "Read aloud"]);
  assert.equal(got.pressed, "screen_on_screen");
  assert.deepEqual(got.disabled, [false, false]);
  assert.equal(note, `${VT.handsFreeScreen(PHRASE)[0].detail} ${VT.SCREEN_ONLY_WHEN_STRICT_NOTE}`);
  assert.equal(VT.screenCovered(VT.settingsView(S.strong_ready)), true);
  // Under "Only trust the talk button": no such note - this is where it matters.
  const strict = await open(withHandsFree(S.strong_ready, "button_only"));
  const strictNote = await text(strict, "vt-screen-note");
  await strict.close();
  assert.equal(strictNote, VT.handsFreeScreen(PHRASE)[0].detail);
  assert.equal(VT.screenCovered(VT.settingsView(withHandsFree(S.strong_ready, "button_only"))), false);
  // A PC without it: not offered at all.
  const old = await open(withScreen(S.strong_ready));
  const hidden = await old.evaluate(() => document.getElementById("vt-screen-box").hidden);
  await old.close();
  assert.equal(hidden, true);
});

await check("answers about your screen: keeping them on screen is at once; Read aloud asks, and is held on a stale link", async () => {
  const strict = withHandsFree(S.strong_ready, "button_only");
  // Read aloud -> keep on screen: sent at once, even on a stale link.
  const tighten = await open(withScreen(strict, "screen_aloud"), { link: { stale: true } });
  await tighten.click('#vt-screen button[data-value="screen_on_screen"]');
  await tighten.waitForTimeout(150);
  const sentTight = await calls(tighten, "set_voice_setting");
  await tighten.close();
  assert.deepEqual(sentTight, [{ setting: "hands_free_screen", value: "screen_on_screen" }]);
  // Keep on screen -> read aloud, on a stale link: nothing sent, and it says why.
  const held = await open(strict, { link: { stale: true } });
  await held.click('#vt-screen button[data-value="screen_aloud"]');
  await held.waitForTimeout(150);
  const none = await calls(held, "set_voice_setting");
  const said = await text(held, "vt-setting-status");
  await held.close();
  assert.deepEqual(none, []);
  assert.match(said, /catching up/);
  // On a live link it is sent - the PC answers with the card.
  const live = await open(strict);
  await live.click('#vt-screen button[data-value="screen_aloud"]');
  await live.waitForTimeout(150);
  const sent = await calls(live, "set_voice_setting");
  await live.close();
  assert.deepEqual(sent, [{ setting: "hands_free_screen", value: "screen_aloud" }]);
  // The waiting line and the last-card lines name it, in the same shape.
  assert.match(VT.settingWaitingLine({ setting: "hands_free_screen", value: "screen_aloud" }, WHERE),
    /^Waiting for your approval to change answers about your screen or the camera after "Hey Atlas" to "Read aloud"\./);
  const card = { ...S.balanced.gate.training.last, setting: "hands_free_screen", value: "screen_aloud" };
  assert.equal(W.lastTrainingLine({ ...card, outcome: "setting_changed" }, strict), "Approved: \"Read aloud\" is on now.");
  assert.equal(W.lastTrainingLine({ ...card, outcome: "denied" }, strict), "You said no, so \"Keep on screen\" stays.");
  assert.equal(W.lastTrainingLine({ ...card, outcome: "refused", reason: "no" }, strict),
    "Your PC refused the change to answers about your screen or the camera after \"Hey Atlas\": no.");
  // CONTROL: the Rust knows the setting, and holds only its loosening.
  const rust = read("src-tauri/src/voice_training.rs");
  assert.match(rust, /\("hands_free_screen", "screen_aloud"\) => \{?\s*Ok\(\("hands_free_screen", "screen_aloud", true\)\)/);
  assert.match(rust, /\("hands_free_screen", "screen_on_screen"\) => \{?\s*Ok\(\("hands_free_screen", "screen_on_screen", false\)\)/);
});

/** The same status with talk-to-type at `value`, or, with `value`
 *  undefined, from a PC older than it. */
const withTalkType = (st, value, where = "settings") => {
  const c = JSON.parse(JSON.stringify(st));
  delete c.gate.settings.talk_to_type;
  delete c.gate.talk_to_type;
  if (value === undefined) return c;
  if (where === "settings") c.gate.settings.talk_to_type = value;
  else c.gate.talk_to_type = value;
  return c;
};

await check("talk-to-type: off by default, on is ONE card held on a stale link, off at once, only when the PC has it", async () => {
  assert.deepEqual(VT.TALK_TO_TYPE.map(VT.choiceText), ["Off (default)", "On"]);
  assert.match(VT.TALK_TO_TYPE[1].detail, /password box/);
  assert.match(VT.TALK_TO_TYPE[1].detail, /not kept in chat history/);
  assert.equal(VT.loosens("talk_to_type", "on"), true);
  assert.equal(VT.loosens("talk_to_type", "off"), false);
  // The REAL status (the backend's own, regenerated) carries it, off.
  assert.equal(VT.settingsView(S.strong_ready).talkToType, "off");
  assert.equal(VT.settingsView(withTalkType(S.strong_ready, "on", "gate")).talkToType, "on");
  assert.equal(VT.settingsView(withTalkType(S.strong_ready, "maybe")).talkToType, "");
  assert.equal(VT.settingsView(withTalkType(S.strong_ready)).talkToType, "");

  const page = await open(S.strong_ready);
  const got = await page.evaluate(() => ({
    shown: !document.getElementById("vt-talktype-box").hidden,
    title: document.querySelector("#vt-talktype-box h3").textContent,
    pressed: document.querySelector('#vt-talktype button[aria-pressed="true"]').dataset.value,
  }));
  assert.equal(got.shown, true);
  assert.equal(got.title, "Talk-to-type (this PC only)");
  assert.equal(got.pressed, "off");
  assert.equal(await text(page, "vt-talktype-note"), VT.TALK_TO_TYPE[0].detail);
  await page.close();
  const old = await open(withTalkType(S.strong_ready));
  assert.equal(await old.evaluate(() => document.getElementById("vt-talktype-box").hidden), true);
  await old.close();

  // On, on a stale link: nothing sent, and it says why.
  const held = await open(S.strong_ready, { link: { stale: true } });
  await held.click('#vt-talktype button[data-value="on"]');
  await held.waitForTimeout(150);
  assert.deepEqual(await calls(held, "set_voice_setting"), []);
  assert.match(await text(held, "vt-setting-status"), /catching up/);
  await held.close();
  // On a live link: sent - the PC answers with the card.
  const live = await open(S.strong_ready);
  await live.click('#vt-talktype button[data-value="on"]');
  await live.waitForTimeout(150);
  assert.deepEqual(await calls(live, "set_voice_setting"), [{ setting: "talk_to_type", value: "on" }]);
  await live.close();
  // Off: at once, even on a stale link.
  const on = withTalkType(S.strong_ready, "on");
  const off = await open(on, { link: { stale: true } });
  await off.click('#vt-talktype button[data-value="off"]');
  await off.waitForTimeout(150);
  assert.deepEqual(await calls(off, "set_voice_setting"), [{ setting: "talk_to_type", value: "off" }]);
  await off.close();

  assert.match(VT.settingWaitingLine({ setting: "talk_to_type", value: "on" }, WHERE),
    /^Waiting for your approval to change talk-to-type to "On"\./);
  const card = { ...S.balanced.gate.training.last, setting: "talk_to_type", value: "on" };
  assert.equal(W.lastTrainingLine({ ...card, outcome: "setting_changed" }, on), "Approved: \"On\" is on now.");
  assert.equal(W.lastTrainingLine({ ...card, outcome: "denied" }, S.strong_ready), "You said no, so \"Off\" stays.");
  assert.equal(W.lastTrainingLine({ ...card, outcome: "withdrawn" }, S.strong_ready),
    "You turned talk-to-type off while the card waited, so approving it changed nothing.");
  // CONTROL: the Rust knows the setting, and holds only turning it on.
  const rust = read("src-tauri/src/voice_training.rs");
  assert.match(rust, /\("talk_to_type", "on"\) => \{?\s*Ok\(\("talk_to_type", "on", true\)\)/);
  assert.match(rust, /\("talk_to_type", "off"\) => \{?\s*Ok\(\("talk_to_type", "off", false\)\)/);
});

/** The same status with a "Better voice" setting at `value` and its
 *  "blocked" words at `blocked` (undefined: from a PC older than it). */
const withBetter = (st, setting, value, blocked = "") => {
  const c = JSON.parse(JSON.stringify(st));
  delete c.gate.settings[setting];
  delete c.gate[setting];
  if (value === undefined) return c;
  c.gate.settings[setting] = value;
  c.gate.settings.blocked = { ...(c.gate.settings.blocked || {}), [setting]: blocked };
  return c;
};

await check("better voice: two detectors at once, back to one is a card; the newer model is a card; both greyed out with the PC's words until installed", async () => {
  assert.deepEqual(VT.wakeConfirmChoices(PHRASE).map(VT.choiceText), ["One detector (default)", "Two detectors must agree"]);
  assert.deepEqual(VT.VOICE_ID_MODEL.map(VT.choiceText),
    ["The stronger one (measured) (recommended)", "The newer one (not measured yet)"]);
  for (const c of VT.VOICE_ID_MODEL) assert.match(c.detail, /cannot tell your voice from a recording or a copy/);
  assert.equal(VT.loosens("wake_confirm", "one"), true);
  assert.equal(VT.loosens("wake_confirm", "both"), false);
  assert.equal(VT.loosens("voice_id_model", "resnet221"), true);
  assert.equal(VT.loosens("voice_id_model", "titanet"), false);
  // The REAL status (the backend's own): one detector, the measured model,
  // and both extra choices blocked - nothing is installed in the fixture.
  const v = VT.settingsView(S.strong_ready);
  assert.equal(v.wakeConfirm, "one");
  assert.equal(v.voiceIdModel, "titanet");
  assert.match(VT.blockedWhy(S.strong_ready, "wake_confirm", "both"), /not installed/);
  assert.match(VT.blockedWhy(S.strong_ready, "voice_id_model", "resnet221"), /not installed/);
  assert.equal(VT.blockedWhy(S.strong_ready, "wake_confirm", "one"), "");
  // Unknown values read as the strict one; a PC older than them: not offered.
  assert.equal(VT.settingsView(withBetter(S.strong_ready, "wake_confirm", "maybe")).wakeConfirm, "both");
  assert.equal(VT.settingsView(withBetter(S.strong_ready, "voice_id_model", "other")).voiceIdModel, "titanet");
  assert.equal(VT.settingsView(withBetter(S.strong_ready, "wake_confirm")).wakeConfirm, "");

  const page = await open(S.strong_ready);
  const got = await page.evaluate(() => ({
    shown: !document.getElementById("vt-wakeconfirm-box").hidden && !document.getElementById("vt-voiceid-box").hidden,
    titles: [...document.querySelectorAll("#vt-wakeconfirm-box h3, #vt-voiceid-box h3")].map((h) => h.textContent),
    bothOff: document.querySelector('#vt-wakeconfirm button[data-value="both"]').disabled,
    resnetOff: document.querySelector('#vt-voiceid button[data-value="resnet221"]').disabled,
    oneOn: document.querySelector('#vt-wakeconfirm button[data-value="one"]').getAttribute("aria-pressed"),
  }));
  assert.equal(got.shown, true);
  assert.deepEqual(got.titles, ["Second \"Hey Atlas\" check", "Voice-ID model"]);
  assert.equal(got.bothOff, true);
  assert.equal(got.resnetOff, true);
  assert.equal(got.oneOn, "true");
  assert.match(await text(page, "vt-wakeconfirm-note"), /not installed/);
  await page.close();
  const old = await open(withBetter(withBetter(S.strong_ready, "wake_confirm"), "voice_id_model"));
  assert.equal(await old.evaluate(() => document.getElementById("vt-wakeconfirm-box").hidden
    && document.getElementById("vt-voiceid-box").hidden), true);
  await old.close();

  // Installed: two detectors goes at once, even on a stale link.
  const ready = withBetter(S.strong_ready, "wake_confirm", "one", "");
  const tight = await open(ready, { link: { stale: true } });
  await tight.click('#vt-wakeconfirm button[data-value="both"]');
  await tight.waitForTimeout(150);
  assert.deepEqual(await calls(tight, "set_voice_setting"), [{ setting: "wake_confirm", value: "both" }]);
  await tight.close();
  // Back to one on a stale link: held, nothing sent.
  const both = withBetter(S.strong_ready, "wake_confirm", "both", "");
  const held = await open(both, { link: { stale: true } });
  await held.click('#vt-wakeconfirm button[data-value="one"]');
  await held.waitForTimeout(150);
  assert.deepEqual(await calls(held, "set_voice_setting"), []);
  assert.match(await text(held, "vt-setting-status"), /catching up/);
  await held.close();
  // The newer model, installed, on a live link: sent - the PC answers with the card.
  const rn = withBetter(S.strong_ready, "voice_id_model", "titanet", "");
  const live = await open(rn);
  await live.click('#vt-voiceid button[data-value="resnet221"]');
  await live.waitForTimeout(150);
  assert.deepEqual(await calls(live, "set_voice_setting"), [{ setting: "voice_id_model", value: "resnet221" }]);
  await live.close();

  assert.match(VT.settingWaitingLine({ setting: "wake_confirm", value: "one" }, WHERE),
    /^Waiting for your approval to change the second "[Hh]ey Atlas" check to "One detector"\./);
  const card = { ...S.balanced.gate.training.last, setting: "voice_id_model", value: "resnet221" };
  assert.equal(W.lastTrainingLine({ ...card, outcome: "withdrawn" }, S.strong_ready),
    "You chose the measured model again while the card waited, so approving it changed nothing.");
  assert.equal(W.lastTrainingLine({ ...card, outcome: "denied" }, S.strong_ready),
    "You said no, so \"The stronger one (measured)\" stays.");
  // The status lines: the second detector and the speech detector.
  assert.match(W.wakeConfirmLine(S.strong_ready).text, /not installed on this PC\. One detector decides/);
  assert.match(W.speechDetectorLine(S.strong_ready).text, /^Speech detector \(Silero VAD\): /);
  const withVad = JSON.parse(JSON.stringify(S.strong_ready));
  withVad.vad = { available: true, status: "ready", version: "v4", chosen: "v6",
                  note: "the newer speech detector (v6) is chosen but not installed" };
  assert.equal(W.speechDetectorLine(withVad).text,
    "Speech detector (Silero VAD): v4. The newer speech detector (v6) is chosen but not installed.");
  // CONTROL: the Rust knows both, and holds only the looser choice of each.
  const rust = read("src-tauri/src/voice_training.rs");
  assert.match(rust, /\("wake_confirm", "one"\) => \{?\s*Ok\(\("wake_confirm", "one", true\)\)/);
  assert.match(rust, /\("wake_confirm", "both"\) => \{?\s*Ok\(\("wake_confirm", "both", false\)\)/);
  assert.match(rust, /\("voice_id_model", "resnet221"\) => \{?\s*Ok\(\("voice_id_model", "resnet221", true\)\)/);
  assert.match(rust, /\("voice_id_model", "titanet"\) => \{?\s*Ok\(\("voice_id_model", "titanet", false\)\)/);
});

await check("wake sensitivity: fewer false wakes and normal at once, more sensitive is a card and is held on a stale link", async () => {
  assert.deepEqual(VT.wakeSensitivityChoices(PHRASE).map(VT.choiceText),
    ["Fewer false wakes", "Normal (default)", "More sensitive"]);
  for (const c of VT.wakeSensitivityChoices(PHRASE)) assert.doesNotMatch(c.detail, /\{p\}/);
  assert.equal(VT.loosens("wake_sensitivity", "more_sensitive"), true);
  assert.equal(VT.loosens("wake_sensitivity", "normal"), false);
  assert.equal(VT.loosens("wake_sensitivity", "fewer_false_wakes"), false);
  // The REAL status (the backend's own): normal, read from wake.sensitivity.
  assert.equal(VT.settingsView(S.strong_ready).wakeSensitivity, "normal");
  const withSens = (value) => {
    const c = JSON.parse(JSON.stringify(S.strong_ready));
    if (value === undefined) delete c.wake.sensitivity; else c.wake.sensitivity = value;
    delete c.gate.settings.wake_sensitivity;
    return c;
  };
  // A hand-set number ("custom") and an older PC: the row is not offered.
  assert.equal(VT.settingsView(withSens("custom")).wakeSensitivity, "");
  assert.equal(VT.settingsView(withSens(undefined)).wakeSensitivity, "");
  const page = await open(S.strong_ready);
  const got = await page.evaluate(() => ({
    shown: !document.getElementById("vt-wakesens-box").hidden,
    title: document.getElementById("vt-wakesens-title").textContent,
    normalOn: document.querySelector('#vt-wakesens button[data-value="normal"]').getAttribute("aria-pressed"),
  }));
  assert.equal(got.shown, true);
  assert.equal(got.title, "How easily \"Hey Atlas\" wakes");
  assert.equal(got.normalOn, "true");
  await page.close();
  const old = await open(withSens(undefined));
  assert.equal(await old.evaluate(() => document.getElementById("vt-wakesens-box").hidden), true);
  await old.close();
  // Fewer false wakes goes at once, even on a stale link.
  const tight = await open(S.strong_ready, { link: { stale: true } });
  await tight.click('#vt-wakesens button[data-value="fewer_false_wakes"]');
  await tight.waitForTimeout(150);
  assert.deepEqual(await calls(tight, "set_voice_setting"), [{ setting: "wake_sensitivity", value: "fewer_false_wakes" }]);
  await tight.close();
  // More sensitive on a stale link: held, nothing sent.
  const held = await open(S.strong_ready, { link: { stale: true } });
  await held.click('#vt-wakesens button[data-value="more_sensitive"]');
  await held.waitForTimeout(150);
  assert.deepEqual(await calls(held, "set_voice_setting"), []);
  assert.match(await text(held, "vt-setting-status"), /catching up/);
  await held.close();
  assert.match(VT.settingWaitingLine({ setting: "wake_sensitivity", value: "more_sensitive" }, WHERE),
    /^Waiting for your approval to change how easily "[Hh]ey Atlas" wakes to "More sensitive"\./);
  const rust = read("src-tauri/src/voice_training.rs");
  assert.match(rust, /\("wake_sensitivity", "more_sensitive"\) => \{?\s*Ok\(\("wake_sensitivity", "more_sensitive", true\)\)/);
  assert.match(rust, /\("wake_sensitivity", "normal"\) => \{?\s*Ok\(\("wake_sensitivity", "normal", false\)\)/);
});

await check("the guided test: 20 sentences, one request, the result and the held-out report in words", async () => {
  const page = await open(S.strong_ready);
  await click(page, "vt-test", "Start the test");
  await readAll(page, "vt-test", 20);
  await click(page, "vt-test", "Check them");
  const sent = await calls(page, "measure_voice");
  const words = await text(page, "vt-test");
  const held = await text(page, "vt-held");
  await page.close();
  assert.deepEqual(sent, [{ slots: [...Array(20)].map((_, i) => `m${i}`), condition: "close" }]);
  assert.match(words, /Very strict let 15 of 20 through; balanced 17 of 20\./);
  assert.match(words, /would have asked you to repeat 5 of 20 sentences/);
  // The full answer's held-out report: the PC's own sentence, and why a
  // number cannot be given (the guided test sends only the owner's clips).
  assert.match(held, /Not enough held-out scores yet; no threshold was chosen\./);
  assert.match(held, /Close: Not enough measured rows for this condition \(owner 20\/10, other 0\/10\)\./);
  assert.match(held, /No threshold was changed\. A measured bar only changes with your approval\./);
  const counted = await open(S.measured_and_counted);
  const rep = await text(counted, "vt-repeat");
  const last = await text(counted, "vt-test");
  const kept = await text(counted, "vt-held");
  await counted.close();
  assert.match(rep, /Very strict: Atlas asked you to repeat 2 of the last 5 times\./);
  assert.match(last, /The last guided test:\s+Very strict let 15 of 20 through/);
  // The status keeps only the reduced report; it still never invents a number.
  assert.match(kept, /Not enough held-out scores yet; no threshold was chosen\./);
  assert.match(kept, /Close: not enough measured rows yet, so no number\./);
});

await check("Live additions: the PC's count and caps, the drift rule, re-anchoring, and a wired reset", async () => {
  const page = await open(S.strong_ready);
  const words = await text(page, "vt-adapt");
  const reset = await page.evaluate(() => {
    const b = document.getElementById("vt-adapt-reset");
    return { disabled: b.disabled, text: b.innerText };
  });
  assert.match(words, /No Live additions yet\./);
  assert.match(words, /Close: 0 of 4 Live additions\./);
  assert.match(words, /The cap is 4 for each condition and 12 in all\./);
  assert.match(words, /Not re-anchored yet\./);
  assert.match(words, /sounds too different from your enrolled voice is refused/);
  assert.equal(reset.disabled, false, "the reset is wired through the desktop command");
  assert.equal(reset.text, "Reset the count");
  assert.match(words, /Reset the count: this zeroes the PC's Live-additions counters/);
  // Clicking it asks the PC; the page reports whatever the PC answered.
  await page.click("#vt-adapt-reset");
  await page.waitForTimeout(200);
  const resetCalls = await page.evaluate(() => (window.__calls || []).filter((c) => c[0] === "reset_voice_adaptation"));
  const resetErrors = page.__errors;
  await page.close();
  assert.equal(resetCalls.length, 1, `the reset asks the PC exactly once (${resetErrors})`);

  // The PC's own counts, re-anchors and resets: shown as they came.
  const counted = JSON.parse(JSON.stringify(S.strong_ready));
  counted.gate.training.adaptation = {
    available: true, counts: { close: 2, noise: 1 }, count: 3,
    caps: { per_condition: 4, total: 12 }, reanchors: 2, last_reanchor: 1790000000,
    resets: 1, reset_at: 1790000000, last_at: 1790000100,
    words: "close: 2, noise: 1 Live additions.",
  };
  const shown = await open(counted);
  const shownWords = await text(shown, "vt-adapt");
  const shownReset = await shown.evaluate(() => document.getElementById("vt-adapt-reset").disabled);
  await shown.close();
  assert.match(shownWords, /Close: 2, noise: 1 Live additions\./);
  assert.match(shownWords, /Close: 2 of 4 Live additions\./);
  assert.match(shownWords, /Re-anchored to your original enrollment 2 times, the last on /);
  assert.match(shownWords, /The count has been reset 1 time/);
  assert.equal(shownReset, false);
  noRaw(shownWords);
});

await check("the small model is said plainly, with a link that opens in the real browser", async () => {
  const page = await open(S.small_only);
  const got = await page.evaluate(() => {
    const a = document.getElementById("vt-model-link");
    return { text: document.getElementById("vt-model").innerText, href: a.href, ext: a.dataset.external, hidden: a.hidden };
  });
  await page.click("#vt-model-link");
  await page.waitForTimeout(100);
  const opened = await page.evaluate(() => window.__calls.filter((c) => c[0] === "open_external_url").map((c) => c[1].url));
  await page.close();
  assert.match(got.text, /very strict will turn you away far more often/);
  assert.equal(got.href, VT.README_STRONGER);
  assert.equal(got.ext, "true");
  assert.deepEqual(opened, [VT.README_STRONGER]);
});

/* ── The "someone else" check ───────────────────────────────────────── */

// REAL answers: backend/jarvis_voice_enroll.calibrate() itself, run on
// three real WAV clips with the voice-ID model stood in by fixed scores
// (the scoring is the model's job; the reply's shape and words, the
// suggestion and the counting are the module's).
//
// This is the top-level call that used to throw `spawnSync python3 ENOENT`
// straight out of the module - not out of a `check()` - and kill the run at
// check 34, so checks 34 to 51 had never executed on Windows. With the
// interpreter resolved above they either run or say SKIP.
function realCalibrate(got) {
  const code = [
    "import sys, json, io, wave, base64, struct, math",
    "sys.path.insert(0, 'rebuilt'); sys.path.insert(0, '.')",
    "import jarvis_voice_enroll as E",
    "def clip():",
    "    b = io.BytesIO(); w = wave.open(b, 'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)",
    "    w.writeframes(b''.join(struct.pack('<h', int(8000 * math.sin(i / 7.0))) for i in range(32000))); w.close()",
    "    return base64.b64encode(b.getvalue()).decode()",
    `got = json.loads(${JSON.stringify(JSON.stringify(got))})`,
    "code, body = E.calibrate({'mode': 'calibrate', 'mic': 'desktop', 'clips': [clip(), clip(), clip()]}, score=lambda pcm, mic: got)",
    "body['http'] = code; print(json.dumps(body))",
  ].join("\n");
  return PY.run(code, { env: { ...process.env, JARVIS_NO_EMBED: "1" } });
}
const APART = realCalibrate({ ok: true, scores: [0.21, 0.33, 0.28], threshold: 0.35,
  owner_scores: [0.62, 0.7, 0.66], print: "desktop", strictness: "very_strict",
  passed: [false, false, false], model: "strong" });
const ONE_IN = realCalibrate({ ok: true, scores: [0.4, 0.3, 0.2], threshold: 0.35,
  owner_scores: [0.62, 0.7, 0.66], print: "desktop", strictness: "very_strict",
  passed: [true, false, false], model: "small" });
const TOO_CLOSE = realCalibrate({ ok: true, scores: [0.6, 0.5, 0.55], threshold: 0.35,
  owner_scores: [0.52, 0.7, 0.66], print: "desktop", strictness: "very_strict", model: "strong" });
const NOTHING_TRAINED = realCalibrate({ ok: false, why: "no voice has been trained yet" });
// What stage_threshold() answers when the card is up (jarvis_voice_enroll.py:
// `return 202, {"ok": True, "pending": True, "threshold": new, "model": which,
// "message": ...}`), as voice_training.rs passes it on (`http` added).
const THRESHOLD_UP = { ok: true, pending: true, threshold: 0.47, model: "strong", http: 202,
  message: "Approve the card on your PC or phone to use the new setting. Nothing changes until you do." };

await check("the \"someone else\" check in words, from the PC's real answers", async () => {
  if (!APART) return PY.skip("the \"someone else\" check in words, from the PC's real answers");
  assert.equal(APART.http, 200);
  const a = VT.checkResult(APART);
  assert.equal(a.text, "Good: none of their 3 clips would pass as you now. A stricter setting, 0.47 (now 0.35), would turn them away and still let you in.");
  assert.deepEqual([a.ok, a.suggested, a.model], [true, 0.47, "strong"]);
  const b = VT.checkResult(ONE_IN);
  assert.match(b.text, /^1 of their 3 clips would pass as you now\./);
  assert.equal(b.model, "small");
  const c = VT.checkResult(TOO_CLOSE);
  assert.equal(c.suggested, null, "no safe stricter setting, so none is offered");
  assert.match(c.text, /^3 of their 3 clips would pass as you now\. /, "no verdicts: the PC counts against the bar");
  const d = VT.checkResult(NOTHING_TRAINED);
  assert.equal(NOTHING_TRAINED.http, 409);
  assert.deepEqual([d.ok, d.text], [false, "No voice has been trained yet."]);
  for (const r of [a, b, c, d]) noRaw(r.text);
  assert.equal(VT.thresholdReply(THRESHOLD_UP, WHERE).text,
    `Waiting for your approval. Approve it ${WHERE} — nothing changes until you do.`);
  // Only a PC that understands it, with a print to compare against.
  assert.equal(VT.canCheck(S.strong_ready), true);
  const old = JSON.parse(JSON.stringify(S.strong_ready));
  delete old.gate.training.calibrate;
  assert.equal(VT.canCheck(old), false, "an older PC reads the clips as a training");
  const none = JSON.parse(JSON.stringify(S.strong_ready));
  for (const k of ["desktop", "phone", "general"]) none.gate.prints[k].trained = false;
  assert.equal(VT.canCheck(none), false);
  // The phone's three sentences and intro, word for word ("this phone" made "this PC's microphone").
  const phone = read("../jarvis-client/app/src/main/java/com/jarvis/client/voice/VoiceTraining.kt");
  const kotlin = phone.slice(phone.indexOf("val OTHER_SENTENCES"), phone.indexOf(")", phone.indexOf("val OTHER_SENTENCES")));
  assert.deepEqual([...kotlin.matchAll(/"([^"]+)"/g)].map((m) => m[1]), [...VT.otherSentences(PHRASE)]);
});

const othersPage = (status, extra = {}) =>
  open(status, { vt: { check: APART, threshold: THRESHOLD_UP }, ...extra });

await check("someone else reads 3 sentences; the PC compares; the stricter bar is ONE card", async () => {
  if (!APART) return PY.skip("someone else reads 3 sentences; the PC compares; the stricter bar is ONE card");
  const page = await othersPage(S.strong_ready);
  await click(page, "vt-others", "Start the check");
  await readAll(page, "vt-others", 3);
  await click(page, "vt-others", "Compare them");
  await page.waitForTimeout(150);
  const checked = await calls(page, "check_voice_with_someone_else");
  const said = await text(page, "vt-others");
  await click(page, "vt-others", "Use 0.47 (asks for approval)");
  await page.waitForTimeout(150);
  const proposed = await calls(page, "propose_voice_threshold");
  const after = await text(page, "vt-others");
  const sampled = await calls(page, "start_voice_sample");
  await page.close();
  assert.deepEqual(sampled.map((c) => c.slot), ["o0", "o1", "o2"]);
  assert.deepEqual(checked, [{ slots: ["o0", "o1", "o2"] }]);
  assert.match(said, /Good: none of their 3 clips would pass as you now\. A stricter setting, 0\.47 \(now 0\.35\)/);
  assert.match(said, /Nothing changes until you approve the card\./);
  assert.deepEqual(proposed, [{ threshold: 0.47, model: "strong" }]);
  assert.match(after, /Waiting for your approval\. Approve it in the Atlas bar/);
});

await check("on a stale link the check still runs, but the stricter bar's card is held", async () => {
  if (!APART) return PY.skip("on a stale link the check still runs, but the stricter bar's card is held");
  const page = await othersPage(S.strong_ready, { link: { stale: true } });
  await click(page, "vt-others", "Start the check");
  await readAll(page, "vt-others", 3);
  await click(page, "vt-others", "Compare them");
  await page.waitForTimeout(150);
  const checked = await calls(page, "check_voice_with_someone_else");
  const use = await page.evaluate(() => document.getElementById("vt-others-use").disabled);
  const said = await text(page, "vt-others");
  await page.close();
  assert.equal(checked.length, 1, "the check was held, though it changes nothing");
  assert.equal(use, true, "the card could be asked for on a stale link");
  assert.match(said, /catching up/);
});

await check("an older PC is not offered the check at all", async () => {
  if (!APART) return PY.skip("an older PC is not offered the check at all");
  const old = JSON.parse(JSON.stringify(S.strong_ready));
  delete old.gate.training.calibrate;
  const page = await othersPage(old);
  const hidden = await page.evaluate(() => [document.getElementById("vt-others").hidden,
    document.getElementById("vt-others-head").hidden]);
  await page.close();
  assert.deepEqual(hidden, [true, true]);
});

await check("the guided test's 20 sentences are ONE list: the phone's is this one, word for word", async () => {
  assert.equal(VT.testSentences(PHRASE).length, 20);
  assert.equal(new Set(VT.testSentences(PHRASE)).size, 20);
  const phone = read("../jarvis-client/app/src/main/java/com/jarvis/client/voice/StrictVoice.kt");
  const at = phone.indexOf("val MEASURE_SENTENCES");
  assert.ok(at > -1, "StrictVoice.MEASURE_SENTENCES is gone");
  const kotlin = phone.slice(at, phone.indexOf(")", at));
  assert.deepEqual([...kotlin.matchAll(/"([^"]+)"/g)].map((m) => m[1]), [...VT.testSentences(PHRASE)],
    "the phone's guided test reads other sentences (jarvis-client voice/StrictVoice.kt)");
});

/* ── Clearing the saved voice training (2026-10-19) ─────────────────── */

// REAL answers, from the route's own table (docs/JARVIS-API.md section 5;
// backend/jarvis_voice_enroll.stage_clear()), not mocked counts: a waiting
// card (202), "nothing to clear" (200), a card already up (409) and a tier
// that cannot end in a person's yes (409). The page may only relay these.
const CLEAR_PENDING = {
  http: 202, ok: true, pending: true, files: 7, prints: 3, verifiers: 3, adaptation: 1,
  message: "Approve the card on your PC or phone to clear it. Nothing is deleted until you do.",
};
const CLEAR_NOTHING = {
  http: 200, ok: true, cleared: false, pending: false, trained: false,
  message: "There is nothing to clear: no saved voice training was found on this PC, so no voice files are saved.",
};
const CLEAR_WAITING = {
  http: 409, pending: true, expires_in: 170,
  error: "a voice training is already waiting for approval - approve or deny that card first",
};
const CLEAR_TIER = {
  http: 409, pending: false,
  error: "change_own_config is tier 'auto' in jarvis-framework.toml; clearing your voice training needs a person to say yes, so it must be 'ask'",
};

await check("clear: the button is only on a PC that understands it and has something saved", async () => {
  const page = await open(S.strong_ready, { vt: { clear: CLEAR_PENDING } });
  const found = await page.evaluate(() => {
    const b = document.getElementById("vt-clear");
    return b ? { text: b.innerText, disabled: b.disabled } : null;
  });
  const words = await text(page, "vt-train");
  await page.close();
  assert.deepEqual(found, { text: VT.CLEAR_LABEL, disabled: false });
  assert.match(words, /ONE card approves it/);
  assert.match(words, /does not delete your custom speaking voices/);
  assert.equal(VT.understands(S.strong_ready).clear, true);
  // An older PC (no `clear` flag) offers no button at all, not a disabled one.
  assert.equal(VT.understands(older(S.strong_ready)).clear, false);
  const old = await open(older(S.strong_ready), { vt: { clear: CLEAR_PENDING } });
  assert.equal(await old.evaluate(() => document.getElementById("vt-clear")), null);
  await old.close();
  // Nothing saved: no button (there is nothing to clear), and the pure map
  // still says exactly what the route answers.
  const untrained = JSON.parse(JSON.stringify(S.strong_ready));
  for (const k of ["desktop", "phone", "general"]) if (untrained.gate.prints[k]) untrained.gate.prints[k].trained = false;
  assert.equal(VT.clearAvailable(untrained), false);
  const nothing = VT.clearReply(CLEAR_NOTHING, WHERE);
  assert.equal(nothing.text, CLEAR_NOTHING.message);
  assert.equal(nothing.tone, "note");
  assert.equal(nothing.waiting, false);
});

await check("clear: ONE click asks the PC once, and a waiting card is never drawn as cleared", async () => {
  const page = await open(S.strong_ready, { vt: { clear: CLEAR_PENDING } });
  await page.click("#vt-clear");
  await page.waitForTimeout(200);
  const sent = await calls(page, "clear_voice_training");
  const said = await page.evaluate(() => {
    const status = document.getElementById("vt-clear-status");
    const b = document.getElementById("vt-clear");
    return { words: status ? status.innerText : "", disabled: b ? b.disabled : null };
  });
  await page.close();
  assert.equal(sent.length, 1, "the button asks the PC exactly once");
  assert.match(said.words, /Approve the card .*Nothing is deleted until you do\./);
  assert.doesNotMatch(said.words, /cleared|were deleted|file stays/i,
    "a waiting card must never be drawn as cleared or as anything already done");
});

await check("clear: a 409 says a card is already waiting, and no success is claimed", async () => {
  const page = await open(S.strong_ready, { vt: { clear: CLEAR_WAITING } });
  await page.click("#vt-clear");
  await page.waitForTimeout(200);
  const sent = await calls(page, "clear_voice_training");
  const words = await page.evaluate(() => document.getElementById("vt-clear-status").innerText);
  const trained = await page.evaluate(() => document.getElementById("vt-train").innerText);
  await page.close();
  assert.equal(sent.length, 1);
  assert.match(words, /already waiting for approval/);
  assert.doesNotMatch(words, /cleared|deleted|were removed/i);
  assert.match(trained, /Train more/, "the trained state is still shown; nothing was claimed deleted");
});

await check("clear: nothing-to-clear says so, and deny/timeout/failure never read as success", async () => {
  const page = await open(S.strong_ready, { vt: { clear: CLEAR_NOTHING } });
  await page.click("#vt-clear");
  await page.waitForTimeout(200);
  const sent = await calls(page, "clear_voice_training");
  const words = await page.evaluate(() => document.getElementById("vt-clear-status").innerText);
  await page.close();
  assert.equal(sent.length, 1);
  assert.match(words, /^There is nothing to clear: .*so no voice files are saved\.$/);
  assert.doesNotMatch(words, /cleared|a card was raised/i, "no card-looking success for nothing-to-clear");

  // The outcome words, from the PC's status `last` - each tells the truth.
  assert.equal(VT.clearOutcomeLine({ outcome: "cleared" }).text, VT.CLEARED_LINE);
  assert.match(VT.clearOutcomeLine({ outcome: "denied" }).text, /^You said no, so every saved voice file stays/);
  assert.match(VT.clearOutcomeLine({ outcome: "timed_out" }).text, /Nobody answered the clear card/);
  assert.match(VT.clearOutcomeLine({ outcome: "failed", reason: "could not delete 1 of 7 saved voice files" }).text,
    /did not finish: .*could not delete 1 of 7 saved voice files/i);
  assert.match(VT.clearOutcomeLine({ outcome: "refused", reason: "the approval gate failed (RuntimeError)" }).text,
    /^Your PC refused the clear/);
  assert.equal(VT.clearOutcomeLine(null), null);
  // A tier that is not `ask` is a refusal, never a card, and it says so.
  const tier = VT.clearReply(CLEAR_TIER, WHERE);
  assert.equal(tier.tone, "bad");
  assert.equal(tier.waiting, false);
  assert.match(tier.text, /needs a person to say yes/);
  // A status with a card waiting names it, so a second request is not fired.
  const pendingStatus = JSON.parse(JSON.stringify(S.strong_ready));
  pendingStatus.gate.training.pending = true;
  pendingStatus.gate.training.kind = "clear";
  assert.match(VT.clearWaitingLine(pendingStatus), /A clear card is already waiting/);
});


/* ── The Rust ───────────────────────────────────────────────────────── */

const fnBody = (src, sig) => {
  const at = src.indexOf(sig);
  assert.ok(at > -1, `${sig} is gone`);
  const rest = src.slice(at);
  return rest.slice(0, rest.indexOf("\n}\n"));
};
const RUST = read("src-tauri/src/voice_training.rs");
const COMMANDS = ["start_voice_sample", "voice_sample_level", "stop_voice_sample", "cancel_voice_sample",
  "discard_voice_samples", "send_voice_training", "cancel_voice_training", "clear_voice_training",
  "measure_voice",
  "set_voice_setting", "check_voice_with_someone_else", "propose_voice_threshold",
  "get_custom_voices", "create_custom_voice", "set_active_voice",
  "delete_custom_voice", "set_better_voice"];

await check("CONTROL (Rust): the clear is ONE card on the existing route, and is held on a stale link", async () => {
  assert.match(fnBody(RUST, "pub async fn clear_voice_training("), /if stale\(&app\) \{\s*return Err\(HELD_STALE/);
  assert.match(fnBody(RUST, "pub async fn clear_voice_training("), /post\(&app, "\/api\/voice\/enroll", &clear_body\(\), ENROLL_TIMEOUT\)/);
  assert.match(fnBody(RUST, "pub async fn clear_voice_training("), /enroll_answer\(status, &text\)/);
  assert.match(fnBody(RUST, "pub\(crate\) fn clear_body\("), /json!\(\{ "mode": "clear" \}\)/);
  // The page asks through the one command; it never talks HTTP itself.
  const panel = read("src/voice-panel.js");
  assert.match(panel, /invoke\("clear_voice_training"\)/);
  assert.doesNotMatch(panel, /\/api\/voice\/enroll/);
  assert.match(panel, /VT\.clearOutcomeLine\(last\)/);
});

await check("CONTROL (Rust): what raises a card is held on a stale link, and nothing else", async () => {
  assert.match(fnBody(RUST, "pub async fn send_voice_training("), /if \(finish \|\| legacy\) && stale\(&app\) \{\s+return Err\(HELD_STALE/);
  assert.match(fnBody(RUST, "pub async fn set_voice_setting("), /if loosening && stale\(&app\)/);
  assert.doesNotMatch(fnBody(RUST, "pub async fn cancel_voice_training("), /stale/);
  assert.doesNotMatch(fnBody(RUST, "pub async fn measure_voice("), /stale/);
  // The "someone else" check changes nothing: never held. Its card is.
  assert.doesNotMatch(fnBody(RUST, "pub async fn check_voice_with_someone_else("), /stale/);
  assert.match(fnBody(RUST, "pub async fn propose_voice_threshold("), /if stale\(&app\) \{\s+return Err\(HELD_STALE/);
  // ...and it goes only to a PC that says it understands it.
  assert.match(fnBody(RUST, "pub async fn check_voice_with_someone_else("),
    /calibrate_understood\(&status\)[\s\S]*if !understood \{[\s\S]*return Err\(CHECK_UPDATE[\s\S]*"mode": "calibrate"/);
  assert.match(fnBody(RUST, "pub(crate) fn voice_setting("), /\("strictness", "balanced"\) => Ok\(\("strictness", "balanced", true\)\)/);
  assert.match(fnBody(RUST, "pub(crate) fn voice_setting("), /\("privacy", "voice_is_enough"\) => Ok\(\("privacy", "voice_is_enough", true\)\)/);
});

await check("CONTROL (Rust): every request goes through jarvis_headers, trains mic=desktop, and logs nothing", async () => {
  assert.match(fnBody(RUST, "async fn post("), /\.headers\(jarvis_headers\(app\)\?\)/);
  assert.match(RUST, /const MIC_DESKTOP: &str = "desktop";/);
  assert.match(RUST, /const TRAINING_RATE: u32 = 16_000;/);
  assert.doesNotMatch(RUST, /println!|eprintln!|log::|tracing::|dbg!|logfile/);
  assert.doesNotMatch(RUST, /\/api\/voice\/utterance|transcri(be|ption)\(/, "nothing here turns speech into text");
});

await check("CONTROL: only the settings window holds the new commands", async () => {
  const toml = read("src-tauri/permissions/surfaces.toml");
  const sets = toml.split("[[set]]").slice(1);
  const build = read("src-tauri/build.rs");
  const lib = read("src-tauri/src/lib.rs");
  for (const c of COMMANDS) {
    const perm = `"allow-${c.replace(/_/g, "-")}"`;
    const holders = sets.filter((s) => s.includes(perm)).map((s) => s.match(/identifier = "([^"]+)"/)[1]);
    assert.deepEqual(holders, ["settings-surface"], `${c} is held by ${holders}`);
    assert.ok(build.includes(`"${c}"`), `${c} not in build.rs`);
    assert.ok(lib.includes(`voice_training::${c},`), `${c} not registered`);
    assert.match(read(`src-tauri/permissions/autogenerated/${c}.toml`), new RegExp(`commands.allow = \\["${c}"\\]`));
  }
  assert.ok(lib.includes(".manage(voice_training::SampleState::default())"));
});

await check("CONTROL: push-to-talk and \"hey Atlas\" listening refuse while Settings records", async () => {
  const voice = read("src-tauri/src/voice.rs");
  assert.match(fnBody(voice, "pub fn start_voice_capture("), /if training\.recording\(\) \{\s+return Err\(crate::voice_training::MIC_IN_SETTINGS/);
  assert.match(fnBody(voice, "pub async fn start_automatic_listening("), /if training\.recording\(\) \{/);
  assert.match(fnBody(RUST, "pub fn start_voice_sample("), /stop_listening_because\(/);
});

await browser.close();
close();
console.log(PY.summary());
console.log(fails.length ? `\n${fails.length} failed: ${fails.join(", ")}` : "\nVoice training on this PC holds");
process.exit(fails.length ? 1 : 0);
