/**
 * Atlas Live on this PC (the owner's decision and answers of 2026-09-28;
 * docs/LIVE-DESIGN.md; live-rules.js, live.rs, main.js, live-badge.html).
 *
 * Part 1 holds live-rules.js to the table both apps share
 * (tests/fixtures/live-cases.json, written by tools/gen_live_cases.py from
 * backend/jarvis_live.py; the phone's LiveRulesTest reads the same file).
 * Part 2 reads the Rust and the pages for the wiring the rules depend on.
 * Part 3 drives the real Atlas bar: the sign, a Live question marked as
 * such, a long answer after a tool call spoken to the end, side talk never
 * spoken, tap buttons sent as typed words, and the fixed lines.
 *
 * (Named jarvis-live.mjs: tests/live.mjs is the Brain's "Live" tab.)
 */
import assert from "node:assert/strict";
import { readFileSync, existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as R from "../src/live-rules.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");
const T = JSON.parse(read("tests/fixtures/live-cases.json"));
const S = T.statuses;

let failed = 0;
let passed = 0;
const check = async (name, fn) => {
  try {
    await fn();
    passed += 1;
    console.log(`ok    ${name}`);
  } catch (e) {
    failed += 1;
    console.log(`FAIL  ${name}\n      ${e.message}`);
  }
};

/* ── 1. The shared table ─────────────────────────────────────────────── */

await check("the fixed words are the PC's (title, lines, seen, pauses, interrupt)", () => {
  assert.equal(R.TITLE, T.title);
  assert.equal(R.DOT, T.dot);
  assert.equal(R.LINK_WORDS, T.link_words);
  assert.equal(R.SIDE_TALK_MARK, T.side_talk_mark);
  assert.deepEqual({ ...R.LINES }, T.lines);
  assert.deepEqual({ ...R.SEEN }, T.seen);
  assert.deepEqual([...R.VOICE_PAUSES], T.voice_pauses);
  assert.deepEqual([...R.CARD_PAUSES], T.card_pauses);
  assert.equal(R.INTERRUPT_TITLE, T.interrupt_title);
  assert.deepEqual(R.INTERRUPT.map((c) => ({ ...c })), T.interrupt);
  assert.equal(R.STOP_TALKING, T.stop_talking);
  assert.deepEqual({ askAfterMs: R.TURN.askAfterMs, maxPauseMs: R.TURN.maxPauseMs },
    { askAfterMs: T.turn.ask_after_ms, maxPauseMs: T.turn.max_pause_ms });
  assert.equal(R.DUCK_VOLUME, T.duck_volume);
  assert.equal(R.MAX_CHIPS, T.max_chips);
  assert.deepEqual({ ...R.DEVICE_WORDS }, T.device_words);
  assert.equal(R.CARD_WORDS, T.pause_words.card);
  assert.equal(R.MOVED_SAID, T.end_said.other_device);
  assert.deepEqual({ ...R.BUTTONS }, {
    endLive: T.buttons.end_live, micOff: T.buttons.mic_off, micOn: T.buttons.mic_on,
    listenAnyway: T.buttons.listen_anyway, moreTime: T.buttons.more_time, stopTalking: T.buttons.stop_talking,
  });
  assert.equal(R.MORE_TIME_WITHIN_MIN, T.more_time_within_min);
  assert.equal(R.ENDED_SHOW_S, T.limits.ended_show_s);
  assert.equal(R.RESUME_S, T.limits.resume_s);
  assert.equal(R.CARD_SLACK_S, T.card_slack_s);
  assert.deepEqual(R.END_TONE.map((t) => [...t]), T.end_tone);
  assert.ok(T.needs_voice.startsWith(R.NEEDS_VOICE), "the PC's no-voice refusal is recognised");
  assert.ok(`${R.NEEDS_VOICE} - ${T.needs_voice_where.desktop}.`.startsWith(R.NEEDS_VOICE));
});

await check(`the sign: all ${T.sign.length} cases`, () => {
  for (const c of T.sign) {
    const got = R.liveSign(S[c.status], c.me, {
      stale: c.stale, thinking: c.thinking, short: c.short, cardShown: c.card_shown, endedAgo: c.ended_ago,
    });
    const { carryOn, moreTime, showCard, ...rest } = got;
    assert.deepEqual({ ...rest, carry_on: carryOn, more_time: moreTime, show_card: showCard }, c.want, c.name);
  }
});

await check("a session that just started says so, and Listening only after it", () => {
  const on = { on: true, device: "desktop", state: "on", minutes_left: 30, limits: T.limits };
  const warming = R.liveSign(
    { ...on, starting: true, starting_words: "Starting microphone & voice..." },
    "desktop",
    {}
  );
  assert.equal(warming.detail, "Starting microphone & voice...", "the honest starting line is shown");
  const ready = R.liveSign({ ...on, starting: false, starting_words: null }, "desktop", {});
  assert.equal(ready.detail, "", "nothing claims a wait once the PC can hear");
  // A card or Mute still wins: a starting session is not a reason to hide them.
  const card = R.liveSign({ ...on, starting: true, starting_words: "Starting microphone & voice..." }, "desktop", { cardShown: true });
  assert.equal(card.detail, R.CARD_WORDS);
  // An older PC without the keys is shown exactly as it always was.
  assert.equal(R.liveSign({ ...on, starting: undefined, starting_words: undefined }, "desktop", {}).detail, "");
});

await check(`may it listen, and may the microphone be open: all ${T.listen.length} cases`, () => {
  for (const c of T.listen) {
    const got = R.liveListen(S[c.status], c.me, {
      stale: c.stale, cardShown: c.card_shown, answering: c.answering,
      appLocked: c.app_locked, interrupt: c.interrupt,
    });
    assert.deepEqual(got, c.want, c.name);
  }
});

/** The PC's reply as the desktop's HeardReply carries it (camelCase, and
 *  `isOwner` instead of `ok`/`owner`). */
function camel(h) {
  const out = {};
  for (const [k, v] of Object.entries(h)) {
    if (k === "ok" || k === "owner") continue;
    out[k.replace(/_([a-z])/g, (_, c) => c.toUpperCase())] = v;
  }
  out.isOwner = h.owner === true;
  return out;
}

await check(`what to do with the PC's answer: all ${T.reply.length} cases, both shapes`, () => {
  for (const c of T.reply) {
    assert.deepEqual(R.liveReply(c.heard), c.want, c.name);
    assert.deepEqual(R.liveReply(camel(c.heard)), c.want, `${c.name} (camelCase)`);
  }
});

// 2026-12-12: the desktop half of Live's spoken "could not answer" line. The
// PC sends its fixed sentence only while its switch is on; the bar says it
// only for a Live voice turn that ended with nothing said and nothing
// answered - the phone's rule (VoiceSession.kt).
const FAIL = "Sorry, I couldn't get an answer. Try again in a moment.";
await check("the could-not-answer line: read in both shapes, said only when nothing came back", () => {
  assert.equal(R.liveFailSay({ live_fail_say: FAIL }), FAIL);
  assert.equal(R.liveFailSay({ liveFailSay: ` ${FAIL} ` }), FAIL);
  assert.equal(R.liveFailSay({}), "", "switch off or an older PC: nothing");
  assert.equal(R.liveFailSay(null), "");
  const quiet = { failSay: FAIL, liveTurn: true };
  assert.equal(R.liveFailLine(quiet), FAIL, "a Live turn, nothing said, nothing back");
  assert.equal(R.liveFailLine({ ...quiet, failSay: "" }), "", "the switch is off");
  for (const why of ["sideTalk", "stopped", "muted", "sounded", "answered", "waiting"]) {
    assert.equal(R.liveFailLine({ ...quiet, [why]: true }), "", why);
  }
  assert.equal(R.liveFailLine({ ...quiet, liveTurn: false }), "", "not a Live voice turn");
  assert.equal(R.liveFailLine(), "");
});

await check(`the fixed line when the session changes by itself: all ${T.transition.length} cases`, () => {
  for (const c of T.transition) {
    assert.equal(R.liveTransition(S[c.before], S[c.after], c.me), c.want, c.name);
  }
});

await check(`tap buttons after a spoken question: all ${T.chips.length} cases`, () => {
  for (const c of T.chips) {
    assert.deepEqual(R.liveChips(c.answer, { cardShown: c.card_shown }), c.want, c.name);
  }
});

await check("side talk: the marker only, and speech waits while it could be it", () => {
  for (const c of T.side_talk) assert.equal(R.isSideTalk(c.answer), c.side_talk, c.name);
  for (const c of T.side_talk_partial) assert.equal(R.couldBeSideTalk(c.partial), c.hold, c.partial);
});

await check("interrupting pauses (or ducks) first, and a second thought joins the question", () => {
  for (const c of T.barge) {
    assert.equal(R.liveBarge(c.event, c.style), c.want, `${c.event} / ${c.style}`);
  }
  // No setting given: pause at once (the owner's answer of 2026-12-13).
  assert.equal(R.liveBarge("onset"), "pause");
  for (const c of T.fold) assert.equal(R.liveFold(c.previous, c.new, c.sounded), c.want);
});

await check(`the camera switch: never on the PC, off until the PC says ready (${T.camera.length} cases)`, () => {
  for (const c of T.camera) assert.equal(R.cameraShown(S[c.status], c.me), c.want, c.name);
  assert.equal(R.cameraShown(S.desktop_camera_ready, "desktop"), false);
});

await check(`"Live is on your PC - move it here?", and which cards hold Live (${T.card_in_session.length} cases)`, () => {
  for (const c of T.move) assert.equal(R.moveWords(c.device), c.want, c.device);
  for (const c of T.card_in_session) assert.equal(R.cardInSession(c.created, S[c.status]), c.want, c.name);
});

await check("talking over Atlas in Live: the phone's words, kept per PC, pause unless lower", () => {
  assert.equal(R.BARGE_TITLE, T.barge_title);
  assert.deepEqual(R.BARGE_STYLE.map((c) => ({ ...c })), T.barge_style);
  const kept = new Map();
  const storage = { getItem: (k) => (kept.has(k) ? kept.get(k) : null), setItem: (k, v) => kept.set(k, v) };
  assert.equal(R.loadBargeStyle(storage), "pause", "never chosen: pause at once");
  assert.equal(R.saveBargeStyle("lower", storage), true);
  assert.equal(R.loadBargeStyle(storage), "lower");
  R.saveBargeStyle("anything", storage);
  assert.equal(R.loadBargeStyle(storage), "pause", "an odd value is stored as pause");
  kept.set(R.BARGE_STYLE_KEY, "garbage");
  assert.equal(R.loadBargeStyle(storage), "pause");
  assert.equal(R.loadBargeStyle(null), "pause");
  const broken = { getItem: () => { throw new Error("x"); }, setItem: () => { throw new Error("x"); } };
  assert.equal(R.loadBargeStyle(broken), "pause");
  assert.equal(R.saveBargeStyle("lower", broken), false);
  const html = readFileSync(new URL("../src/settings.html", import.meta.url), "utf8");
  assert.ok(html.includes('id="voice-barge-style"'), "Settings shows the choice");
  assert.ok(html.indexOf('id="voice-barge-style"') > html.indexOf('id="voice-interrupt"'),
    "it sits under Interrupting Atlas");
});

await check(`the one interrupt setting: every carry-over case (${T.interrupt_choice.length})`, () => {
  for (const c of T.interrupt_choice) {
    assert.equal(R.interruptChoice(c.saved, c.old_barge_in, c.old_live, c.echo), c.want, JSON.stringify(c));
  }
});

await check("the interrupt setting: stored per PC; the older two carry over; anything odd is by voice", () => {
  const box = new Map();
  const storage = { getItem: (k) => (box.has(k) ? box.get(k) : null), setItem: (k, v) => box.set(k, v) };
  assert.equal(R.loadInterrupt(storage), "voice");
  box.set(R.OLD_BARGE_IN_KEY, "off");
  assert.equal(R.loadInterrupt(storage), "off", "the old switch turned off: Don't interrupt");
  box.delete(R.OLD_BARGE_IN_KEY);
  box.set(R.OLD_LIVE_INTERRUPT_KEY, "tap");
  assert.equal(R.loadInterrupt(storage), "tap", "Live's tap only: By button only");
  R.saveInterrupt("voice", storage);
  assert.equal(R.loadInterrupt(storage), "voice", "a choice made now wins");
  R.saveInterrupt("off", storage);
  assert.equal(R.loadInterrupt(storage), "off");
  R.saveInterrupt("loud", storage);
  assert.equal(R.loadInterrupt(storage), "voice");
  const broken = { getItem: () => { throw new Error("blocked"); }, setItem: () => { throw new Error("blocked"); } };
  assert.equal(R.loadInterrupt(broken), "voice");
  assert.equal(R.saveInterrupt("tap", broken), false);
});

/* ── 2. The wiring ───────────────────────────────────────────────────── */

await check("Rust: the utterance reply carries live_short and live_elsewhere", () => {
  const voice = read("src-tauri/src/voice.rs");
  for (const f of ["live_short: String", "live_elsewhere: String", "live_say: String", "live_ended: String"]) {
    assert.ok(voice.includes(`pub ${f}`), f);
  }
  assert.ok(voice.includes("crate::live::heard_note("), "the instant heard note");
  assert.ok(voice.includes('if live { "live" } else { "wake_word" }'), "source=live");
});

await check("Rust: the pauses that close the microphone are the table's card pauses", () => {
  const rs = read("src-tauri/src/live.rs");
  const m = rs.match(/pub\(crate\) const CARD_PAUSES: &\[&str\] = &\[([^\]]*)\]/);
  assert.ok(m, "CARD_PAUSES");
  assert.deepEqual(m[1].split(",").map((s) => s.trim().replace(/"/g, "")).filter(Boolean), T.card_pauses);
  // A voice pause keeps the microphone open (check-only): it is not there.
  for (const p of T.voice_pauses) assert.ok(!m[1].includes(p), p);
  // Stop is never held; start is (stale link, App lock).
  assert.ok(rs.includes("STALE_HELD") && rs.includes("APP_LOCK_HELD"));
  assert.ok(/pub\(crate\) const STARTS: &\[&str\] = &\["button", "tray", "hotkey"\]/.test(rs));
});

await check("the commands are registered, allowed and held by the bar and the badge only", () => {
  const lib = read("src-tauri/src/lib.rs");
  const build = read("src-tauri/build.rs");
  const cmds = ["live_status", "live_start", "live_stop", "live_act", "live_mute", "live_hold"];
  for (const c of cmds) {
    assert.ok(lib.includes(`live::${c},`), `lib.rs ${c}`);
    assert.ok(build.includes(`"${c}",`), `build.rs ${c}`);
  }
  const bar = JSON.parse(read("src-tauri/capabilities/quickbar.json"));
  assert.ok(bar.permissions.includes("live"));
  assert.ok(bar.permissions.includes("live-hold"), "the bar holds the microphone for cards and answers");
  const badge = JSON.parse(read("src-tauri/capabilities/live-badge.json"));
  assert.deepEqual(badge.windows, ["live-badge"]);
  assert.ok(badge.permissions.includes("live"));
  // The badge never calls live_hold, so it does not hold it (audit #5).
  assert.ok(!badge.permissions.includes("live-hold"));
  assert.ok(!read("src/live-badge.js").includes("live_hold"));
  const toml = read("src-tauri/permissions/surfaces.toml");
  const liveSet = toml.slice(toml.indexOf('identifier = "live"\n'), toml.indexOf('identifier = "live-hold"'));
  assert.ok(liveSet.length > 0 && !liveSet.includes("allow-live-hold"), "live_hold is its own set");
  assert.ok(!badge.permissions.includes("voice") && !badge.permissions.includes("approvals"));
  for (const f of ["brain.json", "settings.json", "widget.json", "hud.json", "floating.json", "faces.json"]) {
    const cap = JSON.parse(read(`src-tauri/capabilities/${f}`));
    assert.ok(!cap.permissions.includes("live"), f);
    assert.ok(!cap.permissions.includes("live-hold"), f);
  }
});

await check("talk-to-type and Live on the microphone: two-sided, and the words name Atlas Live (audit #1)", () => {
  const tt = read("src-tauri/src/talk_type.rs");
  const free = tt.slice(tt.indexOf("fn mic_free"), tt.indexOf("/// Is the switch on?"));
  const liveAt = free.indexOf("LIVE_MODE");
  assert.ok(liveAt > 0 && liveAt < free.indexOf("AutoListenState"), "Live is asked before the hey Atlas listener");
  assert.ok(free.includes("Err(MIC_LIVE)"));
  const rules = read("src-tauri/src/talk_type/rules.rs");
  const m = rules.match(/const MIC_LIVE: &str = "([^;]*)";/s);
  assert.ok(m && m[1].includes("Atlas Live") && !m[1].includes("hey Jarvis"), "MIC_LIVE names Atlas Live");
  // A pause ending while talk-to-type holds the microphone makes Live wait, not end.
  const live = read("src-tauri/src/live.rs");
  const hold = live.slice(live.indexOf("fn apply_hold"), live.indexOf("fn spawn_watcher"));
  assert.ok(hold.includes("MicStep::WaitForTalkType") && hold.includes("mic_busy()"));
  assert.ok(live.includes('out["micWait"] = serde_json::json!(WAIT_TALK_TYPE)'));
  // #7: talk-to-type stops an animal's "Try it" before the microphone opens.
  const start = tt.slice(tt.indexOf("async fn start("), tt.indexOf("fn open_microphone("));
  const emitAt = start.indexOf("VOICE_CAPTURE_STARTED");
  assert.ok(emitAt > 0 && emitAt < start.indexOf("open_microphone(opener"), "Try it stops first");
  // #2: Settings recording during Live says Live ended.
  const vt = read("src-tauri/src/voice_training.rs");
  assert.ok(vt.includes('"Atlas Live ended because Settings is recording."'));
  assert.ok(vt.includes("LIVE_MODE") && vt.includes("LIVE_ENDED_FOR_SETTINGS"));
});

await check("no clash with the Brain's \"Live\" tab: the bar's ids are jarvis-live-*", () => {
  const html = read("src/index.html");
  assert.ok(!/id="live[-"]/.test(html), "no id=\"live...\" in the bar");
  assert.ok(html.includes('id="jarvis-live-toggle"'));
  assert.ok(existsSync(join(HERE, "..", "src", "live-badge.html")));
  const badge = read("src/live-badge.html");
  assert.ok(!badge.includes("innerHTML"), "the badge shows fixed words only");
});

await check("Settings -> Voice: the Live trust setting's three choices, the same words as the phone's", async () => {
  const VT = await import("../src/voice-training.js");
  // The Live choices are templates since 2026-11-25 - the phrase is the PC's,
  // read in Settings from the status - so this check fills the slot with the
  // shipped phrase, which is the phrase the phone's copy names.
  const live = VT.handsFreeLive(VT.DEFAULT_WAKE_PHRASE);
  assert.deepEqual(live.map((c) => c.id),
    ["live_trust_fully", "live_button_start_only", "live_like_hey_jarvis"]);
  assert.deepEqual(live.map(VT.choiceText),
    ["Trust Live fully (default)", "Only when I start it with the button", "Be as careful as with \"Hey Atlas\""]);
  // Which way is looser depends on the choice now; unknown counts as the strictest.
  assert.equal(VT.loosens("hands_free_live", "live_button_start_only", "live_trust_fully"), false);
  assert.equal(VT.loosens("hands_free_live", "live_button_start_only", "live_like_hey_jarvis"), true);
  assert.equal(VT.loosens("hands_free_live", "live_trust_fully", "live_button_start_only"), true);
  assert.equal(VT.loosens("hands_free_live", "live_like_hey_jarvis", "live_trust_fully"), false);
  assert.equal(VT.loosens("hands_free_live", "live_button_start_only"), true);
  assert.equal(VT.loosens("hands_free_screen", "screen_aloud"), true, "the others unchanged");
  const kt = read("../jarvis-client/app/src/main/java/com/jarvis/client/voice/StrictVoice.kt")
    .replace(/"\s*\+\s*\n\s*"/g, "").replace(/\\"/g, '"');
  for (const c of live) assert.ok(kt.includes(c.detail), c.detail);
  assert.ok(kt.includes(VT.LIVE_ONLY_WHEN_STRICT_NOTE));
  const html = read("src/settings.html");
  assert.ok(html.includes('id="vt-live"') && html.includes('id="vt-live-end"'));
  assert.ok(html.includes("How far Atlas Live is trusted"), "the heading says what it is");
  // The ONE interrupt setting sits where the old switch was, outside the
  // part that needs the PC to answer (it is this PC's own), and not above
  // the "looser shows you an approval card" footnote.
  assert.ok(!html.includes("vt-live-interrupt"), "no second interrupt setting");
  const body = html.slice(html.indexOf('id="voice-body"'));
  const at = html.indexOf('id="voice-interrupt"');
  assert.ok(at > 0 && html.indexOf('id="vt-setting-status"') < at, "after the PC's settings");
  assert.ok(body.length > 0);
  // The interrupt setting's words are the phone's too.
  const rules = read("../jarvis-client/app/src/main/java/com/jarvis/client/voice/LiveRules.kt")
    .replace(/"\s*\+\s*\n\s*"/g, "").replace(/\\"/g, '"');
  for (const c of R.INTERRUPT) assert.ok(rules.includes(`"${c.label}"`) && rules.includes(c.detail), c.id);
  // The PC's own setting: when Atlas Live ends on this PC with App lock on.
  assert.deepEqual(VT.LIVE_END.map((c) => c.id), ["live_end_app_lock", "live_end_windows_lock"]);
  assert.equal(VT.loosens("live_end", "live_end_windows_lock"), true);
  assert.equal(VT.loosens("live_end", "live_end_app_lock"), false);
});

/* ── 3. The Atlas bar ───────────────────────────────────────────────── */

let K;
try {
  K = await import("./uikit.mjs");
} catch (e) {
  console.log(`skip  the Atlas bar (${e.message.split("\n")[0]})`);
}

if (K) {
  const { base, close } = await K.serve();
  const browser = await K.launch();
  const ON = S.desktop_on;
  const delta = (text) => JSON.stringify({ choices: [{ delta: { content: text } }] });
  const step = (data) => ({ emit: "jarvis-event", payload: { kind: "step", id: 90, data } });
  const HEARD = { ...K.HEARD_OWNER, source: "live", live: "on", privateAloud: false, questionPrivate: false };
  const speakCalls = (page) => page.evaluate(() =>
    (window.__voiceCalls || []).filter((c) => Array.isArray(c) && c[0] === "speak").map((c) => c[1]));
  const chats = (page) => page.evaluate(() =>
    (window.__calls || []).filter((c) => c[0] === "stream_chat").map((c) => c[1]));
  const bar = async (chatReplies) => {
    const page = await K.open(browser, base, "index.html", { chatReplies });
    await page.evaluate((st) => window.__emit("live-status", { status: st, stale: false }), ON);
    await page.waitForTimeout(50);
    return page;
  };
  const hear = (page, heard) => page.evaluate((h) => window.__emit("voice-heard", h), heard);

  await check("no trained voice: a Live sentence is tagged voice_unverified, and re-sent so", async () => {
    const page = await bar([[delta("Done.")], [delta("Yes.")]]);
    await hear(page, { ...HEARD, unverifiedVoice: true, text: "note: buy milk" });
    await page.waitForTimeout(300);
    await hear(page, { ...HEARD, unverifiedVoice: true, text: "and eggs" });
    await page.waitForTimeout(300);
    const sent = await chats(page);
    assert.equal(sent.length, 2, "asked twice, nothing filed by the app");
    const users = sent[1].messages.filter((m) => m.role === "user");
    assert.deepEqual(users.map((m) => m.provenance), ["voice_unverified", "voice_unverified"]);
    assert.equal(users.at(-1).live, true);
    await page.close();
  });

  await check("talk-to-type holding the microphone: the sign says Live is waiting for it", async () => {
    const page = await K.open(browser, base, "index.html", { chatReplies: [] });
    const WAIT = "Talk-to-type is using the microphone. Atlas Live listens again when you let go of its key.";
    await page.evaluate(([st, w]) => window.__emit("live-status", { status: st, stale: false, micWait: w }), [ON, WAIT]);
    await page.waitForTimeout(100);
    assert.equal((await page.textContent("#jarvis-live-detail")).trim(), WAIT);
    await page.evaluate((st) => window.__emit("live-status", { status: st, stale: false }), ON);
    await page.waitForTimeout(100);
    assert.notEqual((await page.textContent("#jarvis-live-detail")).trim(), WAIT, "gone once it lets go");
    await page.close();
  });

  await check("the badge: a refused button's words stay about six seconds, through the watcher's repaints (audit #6)", async () => {
    const page = await K.open(browser, base, "live-badge.html", { chatReplies: [] });
    await page.evaluate(() => {
      const real = window.__TAURI__.core.invoke;
      window.__TAURI__.core.invoke = (cmd, args) => cmd === "live_stop"
        ? Promise.reject(new Error("The connection to Atlas is catching up.")) : real(cmd, args);
    });
    await page.evaluate((st) => window.__emit("live-status", { status: st, stale: false }), ON);
    await page.waitForTimeout(50);
    await page.click("#stop");
    await page.waitForTimeout(50);
    const WORDS = "The connection to Atlas is catching up.";
    assert.equal((await page.textContent("#detail")).trim(), WORDS);
    // The watcher repaints every second: the words stay.
    await page.evaluate((st) => window.__emit("live-status", { status: st, stale: false }), ON);
    await page.waitForTimeout(1200);
    await page.evaluate((st) => window.__emit("live-status", { status: st, stale: false }), ON);
    assert.equal((await page.textContent("#detail")).trim(), WORDS);
    await page.waitForTimeout(5200);
    await page.evaluate((st) => window.__emit("live-status", { status: st, stale: false }), ON);
    assert.notEqual((await page.textContent("#detail")).trim(), WORDS, "gone after about six seconds");
    await page.close();
  });

  await check("the sign in the bar: title, minutes, End Live and Mic off, the end hint; the Live button pressed", async () => {
    const page = await bar([]);
    assert.equal(await page.isHidden("#jarvis-live-strip"), false);
    assert.equal((await page.textContent("#jarvis-live-title")).trim(), "Atlas Live · 30 min left");
    assert.equal((await page.textContent("#jarvis-live-end")).trim(), "End Live");
    assert.equal((await page.textContent("#jarvis-live-mute")).trim(), "Mic off");
    assert.equal(await page.getAttribute("#jarvis-live-toggle", "aria-pressed"), "true");
    assert.equal(await page.getAttribute("#jarvis-live-toggle", "aria-label"), "Atlas Live", "one name");
    assert.equal((await page.textContent("#jarvis-live-toggle")).trim(), "Live", "a visible label");
    assert.ok((await page.textContent("#jarvis-live-hint")).length > 0, "the end hint or the first-time line");
    assert.equal(await page.isHidden("#jarvis-live-more"), true, "20 more minutes only in the last five");
    await page.click("#jarvis-live-end");
    await page.click("#jarvis-live-mute");
    const calls = await page.evaluate(() => (window.__calls || []).map((c) => c[0]));
    assert.ok(calls.includes("live_stop") && calls.includes("live_mute"));
    assert.deepEqual(page.__errors, []);
    await page.close();
  });

  await check("the Live strip's temporary line can no longer fire: the bar has no temporary toggle", async () => {
    // This used to drive #temporary and read the line it raised. The owner's
    // decision of 2026-10-27 removed that button - the one Incognito chip is
    // the strict private chat - so `temporaryChat.on` is never true from the
    // bar. The line and its words stay (a game chat still uses the temporary
    // strip), so this pins the shape: the words are unchanged, the strip is
    // hidden, and there is no control that can turn it on.
    assert.equal(R.SEEN.temporary_on, "Incognito is on - this Live session will not be kept in History.");
    const page = await bar([]);
    assert.equal(await page.isHidden("#jarvis-live-temporary"), true, "said with no temporary chat on");
    const toggle = await page.evaluate(() => document.querySelector("#temporary"));
    const pressed = await page.evaluate(() => document.querySelector("#private")?.getAttribute("aria-pressed"));
    assert.equal(toggle, null, "the #temporary button is back, so this line can be raised again");
    assert.equal(pressed, "false");
    assert.deepEqual(page.__errors, []);
    await page.close();
  });

  await check("a Live sentence goes as a spoken question marked live, and a long answer after a tool is spoken to the end", async () => {
    const sentences = [
      "It is sunny in Lisbon today.", "The high is twenty-four degrees.", "Tomorrow looks much the same.",
      "There is a light wind from the west.", "Rain is not expected this week.", "The evenings stay warm.",
    ];
    const page = await bar([[
      step({ phase: "tool_started", tool: "web_search" }),
      ": jarvis-status working",
      step({ phase: "tool_finished", tool: "web_search", ok: true }),
      ...sentences.map((s) => delta(`${s} `)),
    ]]);
    await page.evaluate(() => window.__emit("jarvis-link", { connected: true, stale: false }));
    await hear(page, { ...HEARD, text: "what's the weather in Lisbon this week" });
    await page.waitForTimeout(900);
    const sent = await chats(page);
    assert.equal(sent.length, 1);
    const last = sent[0].messages[sent[0].messages.length - 1];
    assert.equal(last.provenance, "voice");
    assert.equal(last.live, true, "marked live");
    assert.deepEqual(await speakCalls(page), sentences);
    assert.deepEqual(page.__errors, []);
    await page.close();
  });

  await check("side talk: \"[not for me]\" is never spoken, shows (not for Atlas), and is not kept", async () => {
    const page = await bar([[delta("[not "), delta("for me]")], [delta("Sure. ")]]);
    await hear(page, { ...HEARD, text: "no I said the blue one" });
    await page.waitForTimeout(500);
    assert.deepEqual(await speakCalls(page), []);
    assert.ok((await page.textContent("#answer")).includes(R.SEEN.not_for_me));
    await hear(page, { ...HEARD, text: "Atlas, what time is it" });
    await page.waitForTimeout(500);
    const sent = await chats(page);
    assert.equal(sent.length, 2);
    const words = JSON.stringify(sent[1].messages);
    assert.ok(!words.includes("blue one") && !words.includes("not for me"), "side talk left out of the conversation");
    assert.deepEqual(page.__errors, []);
    await page.close();
  });

  await check("tap buttons after a spoken question; a tap is sent as TYPED words", async () => {
    const page = await bar([[delta("I found two timers. Do you want me to cancel both?")], [delta("Done.")]]);
    await hear(page, { ...HEARD, text: "what timers are running" });
    await page.waitForTimeout(600);
    assert.equal(await page.isHidden("#jarvis-live-chips"), false);
    const chips = await page.$$eval("#jarvis-live-chips button", (b) => b.map((x) => x.textContent));
    assert.deepEqual(chips, ["Yes", "No"]);
    await page.click("#jarvis-live-chips button:first-child");
    await page.waitForTimeout(400);
    const sent = await chats(page);
    const last = sent[1].messages[sent[1].messages.length - 1];
    assert.equal(last.content, "Yes");
    assert.equal(last.provenance, "typed");
    assert.equal(last.live, undefined, "a tap is not a Live voice turn");
    assert.equal(await page.isHidden("#jarvis-live-chips"), true);
    assert.deepEqual(page.__errors, []);
    await page.close();
  });

  await check("too short but probably the owner: the line once, and \"Didn't catch that\" on the sign", async () => {
    const page = await bar([]);
    await hear(page, { ...HEARD, isOwner: false, text: "", tooShort: true, liveShort: "owner", liveSay: R.LINES.short });
    await page.waitForTimeout(200);
    assert.deepEqual(await speakCalls(page), [R.LINES.short]);
    assert.equal((await page.textContent("#jarvis-live-detail")).trim(), R.SEEN.short);
    assert.equal((await chats(page)).length, 0, "nothing sent to the model");
    await page.close();
  });

  await check("Live could not get an answer: the PC's fixed line is said once, and only with its switch on", async () => {
    const page = await bar([[]]);
    await hear(page, { ...HEARD, text: "what time is it", liveFailSay: FAIL });
    await page.waitForTimeout(500);
    assert.equal((await chats(page)).length, 1, "the question was sent");
    assert.deepEqual(await speakCalls(page), [FAIL]);
    await page.close();
    const off = await bar([[]]);
    await hear(off, { ...HEARD, text: "what time is it" });
    await off.waitForTimeout(500);
    assert.deepEqual(await speakCalls(off), [], "switch off: silent, as before");
    await off.close();
    const answered = await bar([[delta("It is three o'clock.")]]);
    await hear(answered, { ...HEARD, text: "what time is it", liveFailSay: FAIL });
    await answered.waitForTimeout(500);
    assert.deepEqual(await speakCalls(answered), ["It is three o'clock."], "an answer is never followed by it");
    assert.deepEqual(answered.__errors, []);
    await answered.close();
  });

  await check("someone else, or too short and someone else: nothing said, nothing sent", async () => {
    const page = await bar([]);
    await hear(page, { ...HEARD, isOwner: false, text: "" });
    await hear(page, { ...HEARD, isOwner: false, text: "", tooShort: true, liveShort: "other" });
    await page.waitForTimeout(200);
    assert.deepEqual(await speakCalls(page), []);
    assert.equal((await chats(page)).length, 0);
    await page.close();
  });

  await check("the fixed lines: the start line, two minutes left, and \"that's all\"", async () => {
    const page = await K.open(browser, base, "index.html", { chatReplies: [] });
    await page.evaluate((st) => window.__emit("live-status", { status: st, stale: false, say: "I'm listening." }), ON);
    await page.evaluate((st) => window.__emit("live-status", { status: st, stale: false }), { ...ON, ending_soon: true });
    await hear(page, { ...HEARD, text: "", live: "ended", liveEnded: "bye", liveSay: R.LINES.bye });
    await page.waitForTimeout(300);
    assert.deepEqual(await speakCalls(page), ["I'm listening.", R.LINES.warn, R.LINES.bye]);
    await page.close();
  });

  await check("hey Atlas here while Live is on the phone: the offer to move it, one click", async () => {
    const page = await K.open(browser, base, "index.html", { chatReplies: [] });
    await hear(page, { ...K.HEARD_OWNER, source: "wake_word", text: "", wakeHeard: false, liveElsewhere: "phone" });
    await page.waitForTimeout(100);
    assert.equal((await page.textContent("#jarvis-live-detail")).trim(), "Live is on your phone - move it here?");
    assert.equal((await page.textContent("#jarvis-live-move")).trim(), "Move it here");
    await page.click("#jarvis-live-move");
    const calls = await page.evaluate(() => (window.__calls || []).filter((c) => c[0] === "live_start"));
    // No session chat named by the phone here: a fresh chat id goes with
    // Start (the chat audit, 2026-09-28), so the phone can hand it back.
    assert.equal(calls[0][1].by, "button");
    assert.match(String(calls[0][1].conversationId), /^[A-Za-z0-9_-]{8,64}$/);
    assert.equal((await chats(page)).length, 0);
    await page.close();
  });

  await check("Move it here carries on the phone's own chat: its id goes with Start, and its kept words come back (the chat audit)", async () => {
    const PHONE_CID = "conv-phone-live-0001";
    const page = await K.open(browser, base, "index.html", {
      chatReplies: [],
      history: { transcripts: { [PHONE_CID]: { id: PHONE_CID, kind: "live", title: "Planning the weekend",
        tainted: false, turns: [
          { role: "user", text: "what shall we do on Saturday", provenance: "voice", answer_kept: true },
          { role: "assistant", text: "A walk by the river, then lunch." },
        ] } } },
    });
    await page.evaluate((st) => window.__emit("live-status", { status: st, stale: false }),
      { ...S.phone_on, conversation_id: PHONE_CID });
    await page.waitForTimeout(50);
    await page.click("#jarvis-live-move");
    const calls = await page.evaluate(() => (window.__calls || []).filter((c) => c[0] === "live_start"));
    assert.deepEqual(calls[0][1], { by: "button", conversationId: PHONE_CID });
    // The PC answers that Live is on here now, in that same chat.
    await page.evaluate((st) => window.__emit("live-status", { status: st, stale: false }),
      { ...S.desktop_on, conversation_id: PHONE_CID });
    await page.waitForTimeout(200);
    const opened = await page.evaluate(() => (window.__calls || []).filter((c) => c[0] === "chat_continue_open"));
    assert.deepEqual(opened.map((c) => c[1]), [{ id: PHONE_CID }]);
    assert.equal((await page.textContent("#chat-note")).trim(), "Carrying on the same chat here.");
    assert.match(await page.textContent("#previous-answer-body"), /A walk by the river/);
    await page.close();
  });

  await check("a card that was waiting from BEFORE Live does not hold it (the PC's rule, the review's B8)", async () => {
    const page = await K.open(browser, base, "index.html", { pending: [K.APPROVAL_PLAIN], chatReplies: [] });
    await page.evaluate((st) => window.__emit("live-status", { status: st, stale: false }), ON);
    await page.waitForTimeout(100);
    const holds = await page.evaluate(() =>
      (window.__calls || []).filter((c) => c[0] === "live_hold" && c[1].what === "card"));
    assert.deepEqual(holds, []);
    await page.close();
  });

  await check("a card of this session on screen: the microphone is held closed, the sign says so, speech waits, and it is let go after", async () => {
    const card = { ...K.APPROVAL_PLAIN, created: ON.started_at + 5 };
    const page = await K.open(browser, base, "index.html", { pending: [card], chatReplies: [] });
    await page.evaluate((st) => window.__emit("live-status", { status: st, stale: false }), ON);
    await page.waitForTimeout(100);
    const holds = () => page.evaluate(() =>
      (window.__calls || []).filter((c) => c[0] === "live_hold" && c[1].what === "card").map((c) => `${c[1].what}:${c[1].on}`));
    assert.deepEqual(await holds(), ["card:true"]);
    assert.equal((await page.textContent("#jarvis-live-detail")).trim(), R.CARD_WORDS);
    assert.equal(await page.isHidden("#jarvis-live-show-card"), false);
    // Cards are decided by tapping - here, Deny.
    await page.locator("#approval-deny").click();
    await page.waitForTimeout(200);
    await page.evaluate(() => window.__emit("approvals-changed", { count: 0, items: [] }));
    await page.waitForTimeout(300);
    assert.deepEqual(await holds(), ["card:true", "card:false"]);
    await page.close();
  });

  await check("side talk after an answer: the answer (and a crisis panel) stays on screen, the sign says (not for Atlas)", async () => {
    const page = await bar([[delta("It is sunny today.")], [delta("[not for me]")]]);
    await hear(page, { ...HEARD, text: "what's the weather" });
    await page.waitForTimeout(500);
    await hear(page, { ...HEARD, text: "pass me the salt please" });
    await page.waitForTimeout(500);
    assert.ok((await page.textContent("#answer")).includes("It is sunny today."), "the answer stayed");
    assert.ok(!(await page.textContent("#answer")).includes("not for"), "no marker in the card");
    assert.equal((await page.textContent("#jarvis-live-detail")).trim(), R.SEEN.not_for_me);
    assert.deepEqual(await speakCalls(page), ["It is sunny today."]);
    await page.close();
  });

  await check("Esc during Live hides the bar and keeps the conversation (the review's #1)", async () => {
    const page = await bar([[delta("Sunny.")], [delta("Rain.")]]);
    await hear(page, { ...HEARD, text: "what's the weather" });
    await page.waitForTimeout(500);
    await page.keyboard.press("Escape");
    await page.waitForTimeout(200);
    const calls = await page.evaluate(() => (window.__calls || []).map((c) => c[0]));
    assert.ok(calls.includes("hide_quickbar"));
    await hear(page, { ...HEARD, text: "and tomorrow" });
    await page.waitForTimeout(500);
    const sent = await chats(page);
    assert.equal(sent.length, 2);
    assert.ok(JSON.stringify(sent[1].messages).includes("what's the weather"), "the conversation carried on");
    await page.close();
  });

  await check("typing in Live keeps it open, and a Live turn brings the bar on screen quietly", async () => {
    const page = await bar([[delta("Sunny.")], [delta("Fine.")]]);
    await hear(page, { ...HEARD, text: "what's the weather" });
    await page.waitForTimeout(400);
    await page.fill("#prompt", "thanks");
    await page.keyboard.press("Enter");
    await page.waitForTimeout(400);
    const acts = await page.evaluate(() =>
      (window.__calls || []).filter((c) => c[0] === "live_act").map((c) => c[1].action));
    assert.ok(acts.includes("show") && acts.includes("active"), JSON.stringify(acts));
    await page.close();
  });

  await check("20 more minutes in the last five; the phone's Live shows here with Move it here", async () => {
    const page = await K.open(browser, base, "index.html", { chatReplies: [] });
    await page.evaluate((st) => window.__emit("live-status", { status: st, stale: false }), S.desktop_4_min);
    await page.waitForTimeout(50);
    assert.equal(await page.isHidden("#jarvis-live-more"), false);
    await page.click("#jarvis-live-more");
    await page.evaluate((st) => window.__emit("live-status", { status: st, stale: false }), S.phone_on);
    await page.waitForTimeout(50);
    assert.equal((await page.textContent("#jarvis-live-title")).trim(), "Atlas Live is on your phone");
    assert.equal(await page.isHidden("#jarvis-live-move"), false);
    assert.equal(await page.isHidden("#jarvis-live-end"), true);
    const acts = await page.evaluate(() =>
      (window.__calls || []).filter((c) => c[0] === "live_act").map((c) => c[1]));
    // Live on here with no chat named yet (started by voice, the tray or the
    // phone before this build) first names this bar's chat ("active"); then
    // the click asks for 20 more minutes.
    assert.deepEqual(acts.find((a) => a.action === "extend"), { action: "extend", minutes: 20 });
    await page.close();
  });

  await check("Live running on the phone shows in the bar from the PC's event, with Move it here", async () => {
    const page = await K.open(browser, base, "index.html", { chatReplies: [] });
    await page.evaluate((st) => window.__emit("jarvis-event", { kind: "live", id: 7, data: st }), S.phone_on);
    await page.waitForTimeout(100);
    assert.equal(await page.isHidden("#jarvis-live-strip"), false);
    assert.equal((await page.textContent("#jarvis-live-title")).trim(), "Atlas Live is on your phone");
    await page.click("#jarvis-live-move");
    const calls = await page.evaluate(() => (window.__calls || []).filter((c) => c[0] === "live_start"));
    assert.equal(calls.length, 1);
    await page.close();
  });

  await check("ended: the strip says why for 15 s and goes; a quiet end read on opening offers Resume Live", async () => {
    const page = await K.open(browser, base, "index.html", { chatReplies: [] });
    await page.evaluate((st) => window.__emit("live-status", { status: st, stale: false }), ON);
    await page.evaluate((st) => window.__emit("live-status", { status: st, stale: false }), S.desktop_stopped);
    await page.waitForTimeout(50);
    assert.equal((await page.textContent("#jarvis-live-detail")).trim(), "You ended it.");
    await page.evaluate((st) => window.__emit("live-status", { status: st, stale: false }),
      { ...S.desktop_stopped, session: 99, ended_ago_s: 16 });
    await page.waitForTimeout(50);
    assert.equal(await page.isHidden("#jarvis-live-strip"), true, "an old end is not shown");
    const quiet = { ...S.phone_quiet, ended_device: "desktop", session: 100, ended_ago_s: 120 };
    await page.evaluate((st) => window.__emit("live-status", { status: st, stale: false }), quiet);
    await page.waitForTimeout(50);
    assert.equal(await page.isHidden("#jarvis-live-resume"), false, "Resume Live, from the PC's own count");
    await page.close();
  });

  await check("a refused start says why in the strip, with a button to Settings, then Voice", async () => {
    const page = await K.open(browser, base, "index.html", { chatReplies: [] });
    await page.evaluate((why) => {
      const real = window.__TAURI__.core.invoke;
      window.__TAURI__.core.invoke = async (cmd, args) => {
        if (cmd === "live_start") {
          window.__calls.push([cmd, args]);
          throw new Error(why);
        }
        return real(cmd, args);
      };
    }, "Atlas Live didn't start: it needs your voice trained first - Settings, then Voice.");
    await page.click("#jarvis-live-toggle");
    await page.waitForTimeout(150);
    const detail = (await page.textContent("#jarvis-live-detail")).trim();
    assert.ok(detail.startsWith(R.NEEDS_VOICE), detail);
    assert.equal(await page.isHidden("#jarvis-live-fix"), false);
    assert.equal(await page.isHidden("#answer-problem"), true, 'not "Atlas could not answer"');
    await page.click("#jarvis-live-fix");
    const opened = await page.evaluate(() => (window.__calls || []).some((c) => c[0] === "open_fix_place"));
    assert.ok(opened);
    await page.close();
  });

  await browser.close();
  close();
}

console.log(`\nAtlas Live: ${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
