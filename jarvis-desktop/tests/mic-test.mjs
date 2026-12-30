/**
 * Settings -> Voice -> "Test my microphone" (src/mic-test.js, mic_test.rs and
 * the phone's voice/MicTest.kt). No browser needed: the page part is driven
 * through a few fake elements.
 *
 *     node tests/mic-test.mjs
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

import * as M from "../src/mic-test.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");
const RUST = read("src-tauri/src/mic_test.rs");
const VOICE = read("src-tauri/src/voice.rs");
const PHONE = "../jarvis-client/app/src/main/java/com/jarvis/client/";
const KOTLIN = read(`${PHONE}voice/MicTest.kt`);
const SPOTTER = read(`${PHONE}voice/WakeSpotter.kt`);
/** A source file with its "a " + "b" string joins closed up. */
const joined = (src) => src.replace(/"\s*\+\s*"/g, "");

let failed = 0;
async function check(name, run) {
  try {
    await run();
    console.log(`  ok   ${name}`);
  } catch (error) {
    failed += 1;
    console.log(`  FAIL ${name}\n       ${error.message}`);
  }
}

await check("each part of the test is a plain line with a countdown", () => {
  assert.deepEqual(M.view({ phase: "quiet", secondsLeft: 5, level: 0.1 }),
    { running: true, line: M.STEPS.quiet, count: "5 seconds left", level: 0.1 });
  assert.equal(M.view({ phase: "talk", secondsLeft: 1 }).count, "1 second left");
  assert.equal(M.view({ phase: "opening", secondsLeft: 5 }).count, "");
  assert.equal(M.view({ phase: "idle" }).line, "");
  assert.equal(M.view(null).running, false);
});

await check("every verdict the app can send has words, and a failure says why", () => {
  const kinds = [...RUST.match(/enum Verdict \{([\s\S]*?)\n\}/)[1].matchAll(/^\s+([A-Z]\w+),/gm)]
    .map((m) => m[1][0].toLowerCase() + m[1].slice(1));
  assert.deepEqual(kinds.sort(), Object.keys(M.VERDICTS).sort());
  for (const verdict of kinds) {
    assert.equal(M.view({ phase: "done", verdict }).line, M.VERDICTS[verdict]);
  }
  assert.equal(M.view({ phase: "done", problem: "no microphone was found" }).line,
    "The microphone could not be tested: no microphone was found.");
});

await check("the phone says the same words and uses the same numbers", () => {
  const kt = joined(KOTLIN);
  const same = [M.TITLE, M.DETAIL, ...Object.values(M.STEPS),
    M.VERDICTS.tooQuiet, M.VERDICTS.onlyJust, M.VERDICTS.good];
  for (const words of same) assert.ok(kt.includes(`"${words}"`), `the phone lacks: ${words}`);
  for (const n of ["QUIET_SECONDS", "TALK_SECONDS"]) {
    const rust = Number(RUST.match(new RegExp(`const ${n}: f32 = ([\\d.]+)`))[1]);
    assert.equal(rust, Number(KOTLIN.match(new RegExp(`const val ${n} = ([\\d.]+)f`))[1]), n);
  }
  for (const src of [RUST, KOTLIN]) {
    assert.match(src, /percentile\(quiet, 0\.5f?\)/);
    assert.match(src, /percentile\(talking, 0\.75f?\)/);
    assert.match(src, /voice < 2(\.0|f) \* bar/);
  }
  // The bar both listeners use: clamp(3 x noise), or 1.8 x a steady noise.
  assert.match(VOICE, /VAD_MIN_RMS: f32 = 0\.006;/);
  assert.match(VOICE, /VAD_MAX_RMS: f32 = 0\.05;/);
  assert.match(VOICE, /VAD_FLOOR_FACTOR: f32 = 3\.0;/);
  assert.match(VOICE, /NOISE_ABOVE: f32 = 1\.8;/);
  assert.match(VOICE, /NOISE_MAX_BAR: f32 = 0\.25;/);
  assert.match(SPOTTER, /\(floor \* 3f\)\.coerceIn\(0\.006f, 0\.05f\)/);
  assert.match(SPOTTER, /ABOVE_NOISE = 1\.8f/);
  assert.match(SPOTTER, /MAX_BAR = 0\.25f/);
});

await check("nothing is recorded, written, sent or logged", () => {
  const code = RUST.slice(0, RUST.indexOf("#[cfg(test)]"));
  assert.doesNotMatch(code, /encode_wav|server_wav|std::fs|File::|\.post\(|jarvis_client|println!|log::/);
});

await check("the test takes the microphone from nobody, and nobody takes it from the test", () => {
  const taken = RUST.slice(RUST.indexOf("fn mic_taken("), RUST.indexOf("#[tauri::command]"));
  for (const who of ["LIVE_MODE", "AutoListenState", "VoiceCaptureState", "TalkTypeState", "sampling()"]) {
    assert.ok(taken.includes(who), `does not ask ${who}`);
  }
  assert.doesNotMatch(RUST, /stop_listening_because|suspend_for_live/);
  const training = read("src-tauri/src/voice_training.rs");
  assert.match(training, /fn recording\(&self\) -> bool \{\s+self\.sampling\(\) \|\| self\.mic_test\.running\(\)/);
});

await check("only the settings window may run it", () => {
  const sets = read("src-tauri/permissions/surfaces.toml").split("[[set]]").slice(1);
  for (const c of ["start_mic_test", "mic_test_now", "cancel_mic_test"]) {
    const holders = sets.filter((s) => s.includes(`"allow-${c.replace(/_/g, "-")}"`))
      .map((s) => s.match(/identifier = "([^"]+)"/)[1]);
    assert.deepEqual(holders, ["settings-surface"], c);
    assert.ok(read("src-tauri/build.rs").includes(`"${c}"`), `${c} not in build.rs`);
    assert.ok(read("src-tauri/src/lib.rs").includes(`mic_test::${c},`), `${c} not registered`);
  }
  const html = read("src/settings.html");
  assert.ok(html.includes('<div id="mic-test"></div>') && html.includes('src="mic-test.js"'));
});

await check("the button starts, shows, stops and closes the microphone with the window", async () => {
  class Fake {
    constructor() { this.style = {}; this.kids = []; this.on = {}; this.textContent = ""; }
    append(...k) { this.kids.push(...k); }
    setAttribute() {}
    addEventListener(name, run) { this.on[name] = run; }
  }
  const made = [];
  globalThis.document = { createElement: () => { const e = new Fake(); made.push(e); return e; } };
  globalThis.window = new Fake();
  const realSet = globalThis.setInterval;
  const realClear = globalThis.clearInterval;
  let tick = null;
  globalThis.setInterval = (run) => { tick = run; return 1; };
  globalThis.clearInterval = () => { tick = null; };
  try {
    const calls = [];
    let now = { phase: "quiet", secondsLeft: 3, level: 0.5 };
    let refuse = null;
    M.mount(new Fake(), async (cmd) => {
      calls.push(cmd);
      if (cmd === "start_mic_test" && refuse) throw refuse;
      return cmd === "mic_test_now" ? now : null;
    });
    const button = made.find((e) => e.on.click);
    const says = (words) => assert.ok(made.some((e) => e.textContent === words), `not shown: ${words}`);

    await button.on.click();
    says(M.STEPS.opening);
    assert.equal(button.textContent, "Stop the test");
    await tick();
    says(M.STEPS.quiet);
    says("3 seconds left");
    now = { phase: "done", verdict: "good" };
    await tick();
    says(M.VERDICTS.good);
    assert.equal(button.textContent, "Test again");
    assert.equal(tick, null, "still asking after the verdict");

    await button.on.click();
    await button.on.click(); // Stop
    assert.equal(calls.at(-1), "cancel_mic_test");
    assert.equal(button.textContent, M.TITLE);

    await button.on.click();
    globalThis.window.on.pagehide();
    assert.equal(calls.at(-1), "cancel_mic_test");
    await button.on.click();

    refuse = "Atlas Live is already listening - just talk.";
    await button.on.click();
    says(refuse);
    assert.equal(tick, null);
    assert.equal(button.disabled, false);
  } finally {
    globalThis.setInterval = realSet;
    globalThis.clearInterval = realClear;
    delete globalThis.document;
    delete globalThis.window;
  }
});

console.log(failed ? `\n${failed} failed` : "\nThe microphone test holds");
process.exit(failed ? 1 : 0);
