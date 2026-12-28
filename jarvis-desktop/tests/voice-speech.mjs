/**
 * Sentence-streaming TTS and barge-in: a voice-initiated reply is spoken
 * sentence by sentence rather than only once the whole thing has streamed
 * in, markdown is not read aloud literally, a typed reply stays silent, and
 * starting to talk again - on either listening mode - stops whatever is
 * still queued or playing.
 */
import assert from "node:assert/strict";
import * as K from "./uikit.mjs";

const { base, close } = await K.serve();
const browser = await K.launch();
const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

const quickbar = (data) => K.open(browser, base, "index.html", data);
/** A real streamed chunk is JSON, not a bare string - `consumeLine` trims
 *  the raw SSE line, which would eat a bare string's own leading/trailing
 *  whitespace at a chunk boundary, but a JSON string's internal whitespace
 *  survives that trim untouched, same as it would from a real model. */
const delta = (text) => JSON.stringify({ choices: [{ delta: { content: text } }] });
const speakCalls = (page) => page.evaluate(() =>
  (window.__voiceCalls || []).filter((c) => Array.isArray(c) && c[0] === "speak").map((c) => c[1]));

async function holdAndRelease(page) {
  await page.hover("#mic");
  await page.mouse.down();
  await page.waitForTimeout(80);
  await page.mouse.up();
}

await check("a multi-sentence voice reply is spoken sentence by sentence, in order", async () => {
  const page = await quickbar({
    heard: K.HEARD_OWNER,
    chatReplies: [[delta("First sentence. "), delta("Second sentence. "), delta("Third, no trailing space")]],
  });
  await holdAndRelease(page);
  await page.waitForTimeout(500);
  const spoken = await speakCalls(page);
  await page.close();
  assert.deepEqual(spoken, ["First sentence.", "Second sentence.", "Third, no trailing space"],
    JSON.stringify(spoken));
});

await check("markdown is stripped before it reaches speech", async () => {
  const page = await quickbar({
    heard: K.HEARD_OWNER,
    chatReplies: [[delta("**Bold** and `code` and a [link](https://example.com). ")]],
  });
  await holdAndRelease(page);
  await page.waitForTimeout(400);
  const spoken = await speakCalls(page);
  await page.close();
  assert.deepEqual(spoken, ["Bold and code and a link."], JSON.stringify(spoken));
});

await check("a code block is dropped rather than read character by character", async () => {
  const page = await quickbar({
    heard: K.HEARD_OWNER,
    chatReplies: [[delta("Here you go: ```const x = 1;``` done. ")]],
  });
  await holdAndRelease(page);
  await page.waitForTimeout(400);
  const spoken = await speakCalls(page);
  await page.close();
  // The colon ends the first piece (speech-pieces.js); the code block in
  // the sentence after it is dropped.
  assert.deepEqual(spoken, ["Here you go:", "done."], JSON.stringify(spoken));
  assert.ok(!spoken.some((s) => s.includes("const x")), JSON.stringify(spoken));
});

await check("a typed reply, even multi-sentence, is never spoken", async () => {
  const page = await quickbar({
    chatReplies: [[delta("First. "), delta("Second. ")]],
  });
  await page.fill("#prompt", "typed, not spoken");
  await page.press("#prompt", "Enter");
  await page.waitForTimeout(400);
  const spoken = await speakCalls(page);
  await page.close();
  assert.deepEqual(spoken, []);
});

await check("CONTROL: with nothing to interrupt it, both sentences finish speaking", async () => {
  const page = await quickbar({
    heard: K.HEARD_OWNER,
    chatReplies: [[delta("One. "), delta("Two. ")]],
    speakDelayMs: 30,
  });
  await holdAndRelease(page);
  await page.waitForTimeout(600);
  const spoken = await speakCalls(page);
  await page.close();
  assert.deepEqual(spoken, ["One.", "Two."]);
});

await check("barge-in via push-to-talk stops a reply still queued or playing", async () => {
  const page = await quickbar({
    heard: K.HEARD_OWNER,
    chatReplies: [[delta("One. "), delta("Two. "), delta("Three. ")]],
    // "One." stays in flight long after we interrupt, even on a busy machine.
    speakDelayMs: 1500,
  });
  // As below: a press barges in only with the mic button set to stop.
  await page.evaluate(() => { window.__micPress = "stop"; });
  await holdAndRelease(page);
  await page.waitForTimeout(60); // "One." is now mid-flight (speak_reply called, not yet resolved)
  // Barge in: hold the mic again, as if starting a new utterance.
  await page.hover("#mic");
  await page.mouse.down();
  await page.waitForTimeout(2500); // past "One.", so a kept queue would ask for "Two."
  await page.mouse.up();
  const spoken = await speakCalls(page);
  await page.close();
  // "One." was already in flight when the barge-in landed, so it may still
  // have been spoken - the property that matters is that "Two." and
  // "Three.", still in the queue at that moment, never were.
  assert.ok(!spoken.includes("Two.") && !spoken.includes("Three."),
    `barge-in did not clear the queue: ${JSON.stringify(spoken)}`);
});

await check("barge-in via automatic listening's voice-speech-started stops a queued reply", async () => {
  const page = await quickbar({
    heard: K.HEARD_OWNER,
    chatReplies: [[delta("One. "), delta("Two. "), delta("Three. ")]],
    speakDelayMs: 1500,
  });
  // Automatic mode must be on for this event to mean anything real, but the
  // event itself is what is under test here, emitted directly.
  await page.locator("#voice-auto").click();
  await page.waitForTimeout(100);
  await page.evaluate((heard) => window.__emit("voice-heard", heard), K.HEARD_OWNER);
  await page.waitForTimeout(60);
  await page.evaluate(() => window.__emit("voice-speech-started", null));
  await page.waitForTimeout(2500);
  const spoken = await speakCalls(page);
  await page.close();
  assert.ok(!spoken.includes("Two.") && !spoken.includes("Three."),
    `voice-speech-started did not clear the queue: ${JSON.stringify(spoken)}`);
});

// T1 (audit 3): "stop" used to silence only the sentence playing at that
// moment. The tests above queue every sentence BEFORE the barge-in, so they
// passed while the real case - the answer still streaming when the owner
// says "stop" - kept talking: the next sentence, and the tail, queued
// themselves again a moment later. These keep the stream open across the
// stop with a run of empty chunks (each one a real event-loop tick).
const filler = (n) => Array.from({ length: n }, () => delta(""));
const recordPlays = (page) => page.evaluate(() => {
  window.__played = 0;
  const play = HTMLMediaElement.prototype.play;
  HTMLMediaElement.prototype.play = function (...args) {
    window.__played += 1;
    return play.apply(this, args);
  };
});

await check("\"stop\" while the answer is still streaming silences the REST of it, tail included", async () => {
  const page = await quickbar({
    heard: K.HEARD_OWNER,
    chatReplies: [[delta("One. "), ...filler(300), delta("Two. "), delta("Three, the tail")]],
    speakDelayMs: 20,
  });
  await page.locator("#voice-auto").click();
  await page.waitForTimeout(100);
  await page.evaluate((heard) => window.__emit("voice-heard", heard), K.HEARD_OWNER);
  await page.waitForTimeout(80);
  const before = await speakCalls(page);
  const streaming = await page.evaluate(() => !document.querySelector("#stop").hidden);
  await page.evaluate(() => window.__emit("voice-speech-started", null));
  await page.waitForTimeout(2000);
  const spoken = await speakCalls(page);
  await page.close();
  assert.deepEqual(before, ["One."], `the scenario did not start speaking: ${JSON.stringify(before)}`);
  assert.ok(streaming, "the stream had already ended before the stop - this proves nothing");
  assert.deepEqual(spoken, ["One."], `sentences after "stop" were still spoken: ${JSON.stringify(spoken)}`);
});

await check("a clip still being made when \"stop\" lands is dropped, not played", async () => {
  const page = await quickbar({
    heard: K.HEARD_OWNER,
    chatReplies: [[delta("One. ")]],
    speakDelayMs: 250, // "One." is still at the backend when the stop arrives
  });
  await recordPlays(page);
  await page.locator("#voice-auto").click();
  await page.waitForTimeout(100);
  await page.evaluate((heard) => window.__emit("voice-heard", heard), K.HEARD_OWNER);
  await page.waitForTimeout(60);
  const asked = await speakCalls(page);
  await page.evaluate(() => window.__emit("voice-speech-started", null));
  await page.waitForTimeout(600);
  const played = await page.evaluate(() => window.__played);
  await page.close();
  assert.deepEqual(asked, ["One."], "speak_reply was not in flight when the stop landed");
  assert.equal(played, 0, "the clip that came back after \"stop\" was played anyway");
});

await check("push-to-talk barge-in mutes the old answer even while it is still streaming", async () => {
  const page = await quickbar({
    heard: K.HEARD_OWNER,
    chatReplies: [[delta("One. "), ...filler(300), delta("Two. "), delta("Three, the tail")]],
    speakDelayMs: 20,
  });
  // A press barges in only with the mic button set to stop (2026-12-21); the
  // default, queue, records a follow-up and lets the answer finish.
  await page.evaluate(() => { window.__micPress = "stop"; });
  await holdAndRelease(page);
  await page.waitForTimeout(60);
  await page.hover("#mic");
  await page.mouse.down(); // barge in: hold the mic again
  await page.waitForTimeout(80);
  await page.mouse.up(); // the new question is refused while the old answer streams
  await page.waitForTimeout(2000);
  const spoken = await speakCalls(page);
  await page.close();
  assert.ok(!spoken.includes("Two.") && !spoken.includes("Three, the tail"),
    `the old answer kept talking after the barge-in: ${JSON.stringify(spoken)}`);
});

await check("CONTROL: after a \"stop\", the NEXT voice question is answered out loud again", async () => {
  const page = await quickbar({
    heard: K.HEARD_OWNER,
    chatReplies: [[delta("One. "), delta("Two. ")], [delta("Next answer. ")]],
    speakDelayMs: 20,
  });
  await page.locator("#voice-auto").click();
  await page.waitForTimeout(100);
  await page.evaluate((heard) => window.__emit("voice-heard", heard), K.HEARD_OWNER);
  await page.waitForTimeout(10);
  await page.evaluate(() => window.__emit("voice-speech-started", null));
  await page.waitForTimeout(500);
  await page.evaluate((heard) => window.__emit("voice-heard", heard), K.HEARD_OWNER);
  await page.waitForTimeout(500);
  const spoken = await speakCalls(page);
  await page.close();
  assert.ok(spoken.includes("Next answer."), `the next turn stayed muted: ${JSON.stringify(spoken)}`);
});

// The next sentence's sound is made while the current one plays (one
// ahead), instead of only once it has ended - which left a silence between
// sentences as long as the PC took to make the next one.
const played = (log) => log.filter((l) => l.startsWith("play ")).map((l) => l.slice(5));
const asked = (log) => log.filter((l) => l.startsWith("speak ")).map((l) => l.slice(6));
const at = (log, line) => {
  const i = log.indexOf(line);
  assert.ok(i >= 0, `"${line}" never happened: ${JSON.stringify(log)}`);
  return i;
};

await check("the next sentence's sound is asked for while the current one plays, not after it", async () => {
  const page = await quickbar({
    heard: K.HEARD_OWNER,
    chatReplies: [[delta("One. "), delta("Two. "), delta("Three. ")]],
    speakDelayMs: 30,
  });
  await K.slowSpeaker(page, 300);
  await holdAndRelease(page);
  await page.waitForTimeout(1600);
  const log = await K.speechLog(page);
  const errors = page.__errors;
  await page.close();
  assert.deepEqual(errors, []);
  assert.deepEqual(played(log), ["One.", "Two.", "Three."], JSON.stringify(log));
  assert.ok(at(log, "speak Two.") > at(log, "play One.") && at(log, "speak Two.") < at(log, "end One."),
    `Two was not asked for while One played: ${JSON.stringify(log)}`);
  assert.ok(at(log, "speak Three.") < at(log, "end Two."), JSON.stringify(log));
  // No gap: Two starts as One ends, its sound already made.
  assert.equal(at(log, "play Two."), at(log, "end One.") + 1, JSON.stringify(log));
});

await check("the first piece is spoken at its first comma, the next made while it plays", async () => {
  // The owner's decision of 2026-09-24: speech starts at the first comma
  // once the phrase is long enough (speech-pieces.js); only the first piece.
  const page = await quickbar({
    heard: K.HEARD_OWNER,
    chatReplies: [[delta("Tomorrow looks mild, "), delta("with light rain in the afternoon, "),
      delta("then sun. "), delta("Later, it clears up. ")]],
    speakDelayMs: 30,
  });
  await K.slowSpeaker(page, 300);
  await holdAndRelease(page);
  await page.waitForTimeout(1600);
  const log = await K.speechLog(page);
  const errors = page.__errors;
  await page.close();
  assert.deepEqual(errors, []);
  assert.deepEqual(played(log),
    ["Tomorrow looks mild,", "with light rain in the afternoon, then sun.", "Later, it clears up."],
    JSON.stringify(log));
  assert.ok(at(log, "speak with light rain in the afternoon, then sun.") < at(log, "end Tomorrow looks mild,"),
    `the second piece was not made while the first played: ${JSON.stringify(log)}`);
});

await check("only one ahead: never two sounds being made at once", async () => {
  const page = await quickbar({
    heard: K.HEARD_OWNER,
    chatReplies: [[delta("One. "), delta("Two. "), delta("Three. "), delta("Four. ")]],
    speakDelayMs: 30,
  });
  await K.slowSpeaker(page, 250);
  await holdAndRelease(page);
  await page.waitForTimeout(1800);
  const log = await K.speechLog(page);
  const most = await page.evaluate(() => window.__mostAsking);
  await page.close();
  assert.deepEqual(played(log), ["One.", "Two.", "Three.", "Four."], JSON.stringify(log));
  assert.equal(most, 1, "more than one speak_reply was in flight at once");
  // Three is asked for once Two plays, not already while One plays.
  assert.ok(at(log, "speak Three.") > at(log, "play Two."), JSON.stringify(log));
  assert.ok(at(log, "speak Four.") > at(log, "play Three."), JSON.stringify(log));
});

await check("\"stop\" while one plays: the sound made ahead is dropped, never played", async () => {
  const page = await quickbar({
    heard: K.HEARD_OWNER,
    chatReplies: [[delta("One. "), delta("Two. "), delta("Three. ")]],
    speakDelayMs: 30,
  });
  await K.slowSpeaker(page, 300);
  await page.locator("#voice-auto").click();
  await page.waitForTimeout(100);
  await page.evaluate((heard) => window.__emit("voice-heard", heard), K.HEARD_OWNER);
  await page.waitForTimeout(150); // One plays; Two's sound has been made
  const before = await K.speechLog(page);
  await page.evaluate(() => window.__emit("voice-speech-started", null));
  await page.waitForTimeout(900);
  const log = await K.speechLog(page);
  await page.close();
  assert.ok(before.includes("speak Two.") && !before.includes("end One."),
    `the scenario did not have Two made ahead while One played: ${JSON.stringify(before)}`);
  assert.deepEqual(played(log), ["One."], JSON.stringify(log));
  assert.ok(!asked(log).includes("Three."), JSON.stringify(log));
});

await check("a new question supersedes the old answer: a sound made ahead for it is not played", async () => {
  const page = await quickbar({
    heard: K.HEARD_OWNER,
    chatReplies: [[delta("One. "), delta("Two. "), delta("Three. ")], [delta("Typed answer. ")]],
    speakDelayMs: 30,
  });
  await K.slowSpeaker(page, 400);
  await holdAndRelease(page);
  await page.waitForTimeout(200); // One plays, Two is made ahead, the stream is over
  const before = await K.speechLog(page);
  await page.fill("#prompt", "a typed follow-up");
  await page.press("#prompt", "Enter");
  await page.waitForTimeout(1200);
  const log = await K.speechLog(page);
  await page.close();
  assert.ok(before.includes("speak Two.") && !before.includes("end One."),
    `the scenario did not have Two made ahead while One played: ${JSON.stringify(before)}`);
  assert.deepEqual(played(log), ["One."], JSON.stringify(log));
});

await check("CONTROL: no page error from any of the above", async () => {
  const page = await quickbar({ heard: K.HEARD_OWNER, chatReplies: [[delta("Fine. ")]] });
  await holdAndRelease(page);
  await page.waitForTimeout(300);
  const errors = page.__errors;
  await page.close();
  assert.deepEqual(errors, [], JSON.stringify(errors));
});

await browser.close();
close();
console.log(fails.length ? `\n${fails.length} failed: ${fails.join(", ")}` : "\nsentence by sentence, cleaned up, and interruptible");
process.exit(fails.length ? 1 : 0);
