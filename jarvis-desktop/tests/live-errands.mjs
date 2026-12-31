/**
 * Live errands on this PC (2026-12-19; live-errands.js, live.rs, voice.rs,
 * stream.rs, main.js, live-badge.js; backend/jarvis_live_errands.py).
 *
 * Part 1 holds live-errands.js to the table both apps share
 * (tests/fixtures/live-errand-cases.json, written by
 * tools/gen_live_errand_cases.py from the backend; the phone's
 * LiveErrandsTest reads the same file).
 * Part 2 reads the Rust and the pages for the wiring the rules depend on.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as E from "../src/live-errands.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");
const T = JSON.parse(read("tests/fixtures/live-errand-cases.json"));

let failed = 0;
let passed = 0;
const check = (name, fn) => {
  try {
    fn();
    passed += 1;
    console.log(`ok    ${name}`);
  } catch (e) {
    failed += 1;
    console.log(`FAIL  ${name}\n      ${e.message}`);
  }
};

/* ── 1. The shared table ─────────────────────────────────────────────── */

check("the fixed words are the PC's own (said, shown, the notice, the button)", () => {
  assert.deepEqual({ ...E.ERRAND_SAY }, T.say);
  assert.deepEqual({ ...E.ERRAND_SEEN }, T.seen);
  assert.deepEqual({ ...E.ERRAND_NOTICE }, T.notice);
  assert.equal(E.ERRAND_STOP, T.stop_button);
  assert.equal(E.ERRAND_EVENT, T.event);
});

for (const c of T.work) {
  check(`work: ${c.name}`, () => {
    const got = E.liveWork(T.statuses[c.status], c.me, {
      thinking: c.thinking, cardShown: c.card_shown,
    });
    assert.deepEqual(got, c.want);
  });
}

for (const c of T.reply) {
  check(`reply: ${c.name}`, () => {
    assert.equal(E.liveErrandAction(c.heard), c.want);
    // voice.rs hands the bar the camelCase name; the rule reads both.
    const camel = { ...c.heard, liveErrand: c.heard.live_errand };
    delete camel.live_errand;
    assert.equal(E.liveErrandAction(camel), c.want);
  });
}

check("errandsToFetch: only this device's finished, unshown errands, by a real id", () => {
  const status = {
    errands: {
      items: [
        { id: "0a1b2c3d4e5f", state: "done", device: "desktop", heard: false },
        { id: "1a1b2c3d4e5f", state: "done", device: "desktop", heard: true },
        { id: "2a1b2c3d4e5f", state: "done", device: "phone", heard: false },
        { id: "3a1b2c3d4e5f", state: "working", device: "desktop", heard: false },
        { id: "../etc", state: "done", device: "desktop", heard: false },
      ],
    },
  };
  assert.deepEqual(E.errandsToFetch(status, "desktop"), ["0a1b2c3d4e5f"]);
  assert.deepEqual(E.errandsToFetch(null, "desktop"), []);
  assert.deepEqual(E.errandsToFetch({ errands: { items: "x" } }, "desktop"), []);
});

/* ── 2. The wiring ───────────────────────────────────────────────────── */

const main = read("src/main.js");
const badge = read("src/live-badge.js");
const html = read("src/index.html");
const liveRs = read("src-tauri/src/live.rs");
const voiceRs = read("src-tauri/src/voice.rs");
const streamRs = read("src-tauri/src/stream.rs");

check("the bar: an errand reply starts the errand and does NOT ask it as a turn", () => {
  const at = main.indexOf('case "answer":');
  const block = main.slice(at, main.indexOf("break;", main.indexOf("liveAsk(", at)) + 6);
  assert.ok(block.includes('liveErrandAction(heard) === "errand"'), block);
  assert.ok(block.indexOf("liveErrandStart(") < block.indexOf("liveAsk("), block);
});

check("the bar starts it through live_act with the owner's words and this chat's id", () => {
  assert.match(main, /invokeStrict\("live_act", \{\s*action: "errand", text, conversationId: state\.conversationId,/);
});

check("the bar fetches a finished one, keeps it in the chat, marks it shown", () => {
  assert.match(main, /action: "errand_answer", errand: id/);
  assert.match(main, /commitExchange\(state\.conversation, question, out\.text, "voice"\)/);
  assert.match(main, /addToThread\(state\.thread, `\$\{ERRAND_HEAD\}\$\{question\}`, out\.text\)/);
  assert.match(main, /action: "errand_heard", errand: id/);
});

check("the bar listens for the PC's errand event and reads the status again", () => {
  assert.match(main, /frame\.kind !== ERRAND_EVENT/);
  assert.match(main, /invoke\("live_status"\)/);
});

check("the strip: the status line only where the sign says nothing, and Stop errand", () => {
  assert.match(main, /if \(!detail && work\.words\) detail = work\.words;/);
  assert.match(main, /hint = live\.explaining/);
  assert.match(main, /if \(on && signSaysNothing\) hint/);
  assert.match(main, /dom\.liveStopErrand\.hidden = !work\.stop/);
  assert.match(main, /action: "errand_stop"/);
  assert.match(html, /id="jarvis-live-stop-errand"[^>]*hidden>Stop errand</);
});

check("the badge says an errand's status, and keeps the end hint for plain listening", () => {
  assert.match(badge, /import \{ liveWork \} from "\.\/live-errands\.js";/);
  assert.match(badge, /work\.state !== "listening"/);
});

check("live.rs: errand actions are their own fixed list, only a start is held on a stale link", () => {
  assert.match(liveRs, /ERRAND_ACTIONS: &\[&str\] =\s*&\["errand", "errand_answer", "errand_heard", "errand_stop"\]/);
  assert.match(liveRs, /if action == "errand" && stale\(&app\)/);
  assert.match(liveRs, /text: Option<String>,\s*errand: Option<String>,/);
});

check("voice.rs passes live_errand on as liveErrand", () => {
  assert.match(voiceRs, /live_errand: bool,/);
  assert.match(voiceRs, /live_errand: raw\.live_errand,/);
});

check("stream.rs: a finished errand asked here is a toast, only when Live is not on here", () => {
  const at = streamRs.indexOf('"live_errand"');
  assert.ok(at > 0);
  const arm = streamRs.slice(at, at + 400);
  assert.match(arm, /Some\("done" \| "failed"\)/);
  assert.match(arm, /Some\("desktop"\)/);
  assert.match(arm, /!crate::live::on_here\(\)/);
});

/* ── 3. Slow Live answers (2026-12-26) ───────────────────────────────── */

check("slow answers: the seconds, choices and default are the PC's", () => {
  assert.equal(E.SLOW_SECONDS, T.slow.seconds);
  assert.deepEqual([...E.SLOW_CHOICES], T.slow.choices);
  assert.equal(E.SLOW_DEFAULT, T.slow.default);
});

for (const c of T.slow.step) {
  check(`slow step: ${c.choice} after ${c.waited_s} s (words ${c.words_came}, offered ${c.offered}, card ${c.card_shown}, working ${c.working})`, () => {
    assert.equal(E.liveSlowStep(c.choice, c.waited_s, {
      wordsCame: c.words_came, offered: c.offered, cardShown: c.card_shown, working: c.working,
    }), c.want);
  });
}

for (const c of T.slow.reply) {
  check(`slow reply: ${JSON.stringify(c.text)}`, () => {
    assert.equal(E.liveSlowReply(c.text), c.want);
  });
}

check("slow answers: the choice is read from Live's status, the default otherwise", () => {
  assert.deepEqual(E.liveSlow({ errands: { slow: "hand_off", slow_s: 12 } }), { choice: "hand_off", seconds: 12 });
  assert.deepEqual(E.liveSlow({ errands: { slow: "junk" } }), { choice: "ask", seconds: 10 });
  assert.deepEqual(E.liveSlow(null), { choice: "ask", seconds: 10 });
});

check("main.js: a slow Live answer is asked about or moved, and a yes moves it", () => {
  assert.match(main, /liveSlowStep\(/);
  assert.match(main, /liveSlowReply\(/);
  assert.match(main, /function liveSlowMove\(/);
  assert.match(main, /errand: true/);
});

check("no trained voice: a slow answer is never offered or moved to the background", () => {
  for (const choice of ["ask", "hand_off"]) {
    assert.equal(E.liveSlowStep(choice, 999, { unverified: true }), "none");
    assert.notEqual(E.liveSlowStep(choice, 999), "none");
  }
  assert.match(main, /unverified: Boolean\(live\.status\?\.untrained\) \|\| state\.lastAsked === "voice_unverified"/);
});

console.log(`\n${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
