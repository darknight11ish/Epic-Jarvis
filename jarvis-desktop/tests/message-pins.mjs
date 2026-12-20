/**
 * Pinned messages on the desktop (the owner's ask of 2026-12-15; JARVIS-API.md
 * section 18.8; src/message-pins.js, src/history-view.js, brain.js, the bar's
 * answer menu in src-tauri/src/hud_bootstrap.js, src-tauri/src/brain/history.rs).
 *
 * PURE checks in plain node: the words, the request text (squeezed the way
 * the PC compares it, cut to 2000), and the reading of what the PC sends.
 * CONTROL checks read the page, the Brain window, the Rust and the permission
 * files, so a rename on one side cannot leave the other behind. No browser:
 * the Brain window's drawing is not driven here (the container has no
 * Chromium), so the list and the buttons on screen are not proven by this
 * file.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as P from "../src/message-pins.js";
import { readConversation } from "../src/history-view.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");

const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

await check("words are squeezed the way the PC compares them, then cut to 2000", () => {
  assert.equal(P.pinWords("  Hello\n\n  there\t you "), "Hello there you");
  assert.equal(P.pinWords(null), "");
  const long = "word ".repeat(1000);
  assert.equal(P.pinRequestText(long).length, P.PIN_MATCH);
  assert.equal(P.PIN_MATCH, 2000);
  assert.equal(P.PIN_CAP, 200);
});

await check("only a kept, numbered message is offered a Pin", () => {
  for (const role of ["user", "assistant", "support", "chatbot"]) assert.equal(P.pinOffered(role, 0), true);
  assert.equal(P.pinOffered("system", 1), false);
  assert.equal(P.pinOffered("assistant", null), false);
  assert.equal(P.pinOffered("assistant", -1), false);
  assert.equal(P.pinOffered("assistant", 1.5), false);
});

await check("a chat's pinned turns are whole numbers, sorted, once each", () => {
  assert.deepEqual(P.readPinnedTurns([4, 1, 4, "2", -3, 2.5, 0]), [0, 1, 4]);
  assert.deepEqual(P.readPinnedTurns(undefined), []);
  const conv = readConversation({ id: "c1", turns: [], pinned_turns: [3, 1] });
  assert.deepEqual(conv.pinnedTurns, [1, 3]);
  assert.deepEqual(readConversation({ id: "c1", turns: [] }).pinnedTurns, [],
    "an older PC sends no pinned_turns, and nothing reads as pinned");
});

await check("the PC's list is read, and a malformed row is dropped", () => {
  const v = P.readPinList({
    ok: true, count: 2, cap: 200, why_not: "",
    pins: [
      { id: "conv-a", idx: 3, role: "assistant", text: "The boiler code is E119.", title: "Boiler", at: 1765800000, pinned_at: 1765800100 },
      { id: "", idx: 1, role: "user", text: "no id" },
      { id: "conv-b", idx: -1, role: "user", text: "bad number" },
      { id: "conv-b", idx: 0, role: "user", text: "Remind me what we said.", title: "", at: null },
    ],
  });
  assert.equal(v.available, true);
  assert.equal(v.pins.length, 2);
  assert.deepEqual(v.pins[0], { id: "conv-a", idx: 3, role: "assistant", text: "The boiler code is E119.",
    title: "Boiler", at: 1765800000, pinnedAt: 1765800100 });
  assert.equal(v.count, 2);
  assert.equal(v.cap, 200);
});

await check("an older PC and a hidden list each read as themselves", () => {
  const old = P.readPinList({ available: false, why: "Update the backend." });
  assert.equal(old.available, false);
  assert.equal(old.why, "Update the backend.");
  const hidden = P.readPinList({ ok: true, hidden: true, hidden_count: 4, pins: [], count: 0 });
  assert.equal(hidden.hidden, true);
  assert.equal(hidden.hiddenCount, 4);
  assert.equal(P.readPinList(null).available, false);
});

await check("the count says the cap, and what to do at it", () => {
  assert.equal(P.pinCountWords(12), "12 of 200 pinned");
  assert.match(P.pinCountWords(200), /Unpin one/);
  assert.match(P.PINS_LEAD, /up to 200/);
  assert.match(P.PINS_LEAD, /phone/);
});

await check("a refusal shows the PC's own sentence, else a plain one", () => {
  assert.equal(P.pinErrorWords({ ok: false, error: "full", message: "You can pin up to 200 messages." }),
    "You can pin up to 200 messages.");
  assert.equal(P.pinErrorWords({}), P.PIN_ERROR_FALLBACK);
  assert.equal(P.pinWho("user"), "You");
  assert.equal(P.pinWho("assistant"), "Atlas");
});

await check("no user-facing word says Jarvis", () => {
  for (const [k, v] of Object.entries(P)) {
    if (typeof v === "string") assert.doesNotMatch(v, /Jarvis/, `${k} says Jarvis`);
  }
});

// ---- CONTROL: the Brain window ----

await check("the Brain window draws the list and passes Pin to the transcript", () => {
  const html = read("src/brain.html");
  assert.match(html, /id="message-pins-card"[\s\S]*?<h2>Pinned messages<\/h2>[\s\S]*?id="message-pins"/);
  const js = read("src/brain.js");
  assert.match(js, /invoke\("brain_message_pins"\)/);
  assert.match(js, /invoke\("brain_message_pin", \{ id, pinned: on, idx, text: null, role: null \}\)/);
  assert.match(js, /pin: pinHelpers\(chats\.open\)/);
  assert.match(js, /function openPinnedMessage\(pin\)/);
  assert.match(js, /data-idx="\$\{pin\.idx\}"/, "Open chat does not scroll to the pinned message");
  const view = read("src/history-view.js");
  assert.match(view, /pin = null \}/, "renderTranscript takes no pin helpers");
  assert.match(view, /item\.dataset\.idx = String\(t\.idx\)/);
  assert.match(view, /pinnedTurns: readPinnedTurns\(a\.pinned_turns\)/);
});

// ---- CONTROL: the bar's answer menu ----

await check("the bar's answer menu pins THIS answer by its kept words, through the shell", () => {
  const boot = read("src-tauri/src/hud_bootstrap.js");
  assert.match(boot, /item\("Pin message"/);
  assert.match(boot, /shellInvoke\("hud_message_pin", \{ id: target\.id, pinned: want, text: target\.text \}\)/);
  assert.doesNotMatch(boot, /fetch\([^)]*message-pin/, "the page must not post the pin itself");
  for (const p of ["src/jarvis_hud.html", "../backend/jarvis_hud.html", "../jarvis-backend/jarvis_hud.html"]) {
    const page = read(p);
    assert.match(page, /window\.__jarvisAnswerPinTarget = function\(bubble\)/, `${p} has no pin hook`);
    assert.match(page, /conversationId: S\.conversationId \}\);/, `${p} does not keep the answer's chat`);
  }
});

// ---- CONTROL: Rust and permissions ----

await check("the three commands are registered and each has its own grant", () => {
  const lib = read("src-tauri/src/lib.rs");
  const build = read("src-tauri/build.rs");
  const surfaces = read("src-tauri/permissions/surfaces.toml");
  for (const cmd of ["hud_message_pin", "brain_message_pins", "brain_message_pin"]) {
    assert.match(lib, new RegExp(`brain::history::${cmd}\\b`), `${cmd} is not in generate_handler!`);
    assert.match(build, new RegExp(`"${cmd}"`), `${cmd} is not in build.rs`);
    const perm = `allow-${cmd.replaceAll("_", "-")}`;
    assert.match(surfaces, new RegExp(`"${perm}"`), `${perm} is in no set`);
    read(`src-tauri/permissions/autogenerated/${cmd}.toml`);
  }
  // The bar may pin an answer by its words; only the Brain window may pin by
  // number or read the whole list.
  const hud = surfaces.slice(surfaces.indexOf('identifier = "hud-history"'));
  const hudPerms = hud.slice(hud.indexOf("permissions = ["), hud.indexOf("]") + 1);
  assert.doesNotMatch(hudPerms, /allow-brain-message-pin/);
  const rs = read("src-tauri/src/brain/history.rs");
  assert.match(rs, /message_pin_body\(&id, pinned, None, Some\(&text\), Some\("assistant"\)\)/);
  assert.match(rs, /redact_message_pins/);
});

if (fails.length) {
  console.log(`\n${fails.length} failed`);
  process.exit(1);
}
console.log("\nall message-pin checks passed");
