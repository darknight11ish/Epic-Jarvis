/**
 * The mic while Atlas is busy (2026-12-21), desktop half: the press rule, and
 * the bar's waiting list being the HUD's rules, not a second set. Pure node.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { decide, modeOf, MODES, DEFAULT_MODE } from "../src/mic-press.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (...p) => readFileSync(join(HERE, "..", ...p), "utf8").replace(/\r\n/g, "\n");

let failed = 0;
const check = (name, fn) => {
  try { fn(); console.log(`ok    ${name}`); } catch (e) { failed++; console.log(`FAIL  ${name}\n      ${e.message}`); }
};

check("queue is the default, and the three choices are the PC's", () => {
  assert.equal(DEFAULT_MODE, "queue");
  assert.equal(modeOf(undefined), "queue");
  assert.deepEqual(MODES.map((m) => m.id), ["queue", "stop", "wait"]);
  const pc = read("..", "backend", "jarvis_mic_press.py");
  for (const m of MODES) assert.ok(pc.includes(`"${m.label}"`), m.label);
  const phone = read("..", "jarvis-client", "app", "src", "main", "java", "com", "jarvis",
    "client", "voice", "MicPress.kt");
  for (const m of MODES) assert.ok(phone.includes(`"${m.id}", "${m.label}"`), m.label);
});

check("the press rule", () => {
  for (const { id } of MODES) assert.equal(decide(id, false), "normal");
  assert.equal(decide("queue", true), "queue");
  assert.equal(decide("stop", true), "interrupt");
  assert.equal(decide("wait", true), "refused");
});

check("the bar's list rules are the HUD page's, line for line", () => {
  const html = read("src", "jarvis_hud.html");
  const block = html.slice(html.indexOf("const FQ_MAX_ITEMS"), html.indexOf("/*FQ-PURE-END*/")).trimEnd();
  assert.ok(block.length > 500);
  assert.ok(read("src", "follow-up-queue.js").includes(block), "src/follow-up-queue.js has drifted");
});

check("a queued clip is held, not sent, and playback is paused while it records", () => {
  const main = read("src", "main.js");
  const press = main.slice(main.indexOf("async function startPushToTalk"), main.indexOf("function holdSpeechForRecording"));
  assert.ok(press.includes("holdSpeechForRecording()"));
  assert.ok(main.includes("function releaseSpeechHold"));
  assert.ok(main.includes("queueSpoken(text, privacyFromHeard(heard), side, stopsBefore)"));
});

process.exit(failed ? 1 : 0);
