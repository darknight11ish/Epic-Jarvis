/**
 * Incognito stays on after a pause (bug audit 2026-12-31, desktop finding 1).
 *
 * After the owner's quiet wait (30 minutes by default) the next question
 * starts a new conversation. That used to switch Incognito off too, so the
 * very question being sent went out as an ordinary chat: memory used, kept in
 * History, tools allowed. Only the conversation may be new.
 *
 *   node tests/incognito-idle.mjs
 *
 * Pure Node: main.js's own startFreshQuietly() and send()'s own idle block are
 * cut out of the file and run with the real Incognito toggle and idle rule.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as CH from "../src/chat-history.js";
import { createPrivateToggle } from "../src/private-chat.js";

const read = (p) => readFileSync(new URL(`../src/${p}`, import.meta.url), "utf8").replace(/\r\n/g, "\n");
const MAIN = read("main.js");
const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};
function cut(from, to) {
  const a = MAIN.indexOf(from);
  const b = MAIN.indexOf(to, a);
  assert.ok(a > 0 && b > a, `main.js no longer holds ${from}`);
  return MAIN.slice(a, b);
}
const FRESH = `${cut("function startFreshQuietly(", "\n}\n")}\n}`;
const IDLE = cut("  const idleWaitMs = storedIdleNewMs();", "  // Atlas Live: a spoken turn is marked");

const node = () => ({ hidden: true, textContent: "", dataset: {}, title: "", setAttribute(k, v) { this[k] = v; } });

/** The bar with one finished question, `minutes` ago. */
async function bar({ incognito, minutes, wait = "30m" }) {
  const said = [];
  const state = {
    conversation: [{ question: "a", answer: "b" }], thread: [{}], conversationId: "chat-0001",
    lastTurnAt: Date.now() - minutes * 60_000, gameChat: false,
  };
  const quiet = { on: false, offQuietly() {}, setGame() {}, paint() {}, reset() {}, hide() {} };
  const strip = node();
  const privateChat = createPrivateToggle({
    button: node(), strip, line: node(), refused: node(), root: node(),
    check: async () => true, restart() {}, busy: () => false, announce() {}, onChange() {},
  });
  if (incognito) await privateChat.toggle();
  const env = {
    ...CH, state, privateChat, temporaryChat: quiet, projectChat: quiet, projectOffer: quiet,
    promiseOffer: quiet, offers: quiet, newConversationId: () => "chat-0002",
    thisChatWasDeleted: async () => false, storedIdleNewMs: () => CH.idleNewMsFor(wait), liveOnHere: () => false,
    renderPreviousAnswer() {}, syncNewConversation() {}, hideCarryOn() {},
    showChatNote: (line) => said.push(line), showCarryOn: (id) => said.push(`carry ${id}`),
  };
  const AsyncFunction = (async () => {}).constructor;
  await new AsyncFunction(...Object.keys(env), `"use strict";\n${FRESH}\n${IDLE}`)(...Object.values(env));
  return { state, privateChat, said, strip };
}

await check("45 quiet minutes in Incognito: a new conversation, still Incognito", async () => {
  const b = await bar({ incognito: true, minutes: 45 });
  assert.equal(b.state.conversationId, "chat-0002", "the conversation is not new");
  assert.deepEqual(b.state.conversation, [], "the old words would be sent again");
  assert.equal(b.privateChat.on, true, "the next question went out as an ordinary, kept chat");
  assert.equal(b.strip.hidden, false, "the Incognito line left the screen");
});

await check("the note says so, and offers no chat to carry on (none was kept)", async () => {
  const b = await bar({ incognito: true, minutes: 45 });
  assert.equal(b.said.length, 1, String(b.said));
  assert.match(b.said[0], /new conversation/);
  assert.match(b.said[0], /Incognito is still on/);
});

await check("an ordinary chat is as before: new, not Incognito, the last one a tap away", async () => {
  const b = await bar({ incognito: false, minutes: 45 });
  assert.equal(b.privateChat.on, false);
  assert.deepEqual(b.said, [CH.IDLE_NEW_LINE, "carry chat-0001"]);
});

await check("before the wait, and with Never, nothing changes", async () => {
  for (const o of [{ minutes: 5 }, { minutes: 5000, wait: "never" }]) {
    const b = await bar({ incognito: true, ...o });
    assert.equal(b.state.conversationId, "chat-0001");
    assert.equal(b.privateChat.on, true);
  }
});

await check("the question is sent with the mode as it is then", async () => {
  const sends = MAIN.slice(MAIN.indexOf("  const payload = {"));
  assert.match(sends.slice(0, 2600), /private: privateChat\.on,/);
});

await check("the main window has no Incognito to lose", async () => {
  // Its own new-conversation-after-a-pause code is in hud-new-chat.mjs. If this
  // page ever gains Incognito, that code needs the same care.
  assert.doesNotMatch(read("jarvis_hud.html"), /incognito/i);
});

if (fails.length) {
  console.log(`\n${fails.length} failed: ${fails.join(", ")}`);
  process.exit(1);
}
console.log("\nincognito after a pause: all checks passed");
