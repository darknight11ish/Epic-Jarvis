/**
 * "Start a private chat" starts one (batch 2, 2027-01-02). The PC cannot switch
 * the bar's Incognito on, and used to read the words as a program to open. So
 * the bar does it itself, and the words are sent nowhere.
 *
 *   node tests/incognito-by-words.mjs
 *
 * Pure Node: the real words test, plus send()'s own block cut out of main.js.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as PC from "../src/private-chat.js";

const MAIN = readFileSync(new URL("../src/main.js", import.meta.url), "utf8").replace(/\r\n/g, "\n");
const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

await check("the sentences that mean it", () => {
  for (const words of ["start a private chat", "Start a new private chat.", "open an incognito chat",
    "turn on incognito", "go incognito", "switch to incognito mode please", "can you start a temporary chat?",
    "hey Atlas, start a private chat", "can you please start a private chat", "start a private chat, please",
    "I want to start a private chat", "start a private chat now", "launch a private chat",
    "launch incognito", "start a private session", "let's start a private chat"]) {
    assert.equal(PC.asksToStartPrivate(words), true, words);
  }
});

await check("the sentences that do not", () => {
  for (const words of ["open the private folder", "start a chat about private schools",
    "what is a private chat?", "how do I start a private chat", "don't start a private chat",
    "start over", "go", "use private", ""]) {
    assert.equal(PC.asksToStartPrivate(words), false, words);
  }
});

const from = MAIN.indexOf("  // \"Start a private chat\" is this app's own switch");
const to = MAIN.indexOf("  state.inFlight = message;", from);
async function run(message, provenance, { on = false, isLive = false } = {}) {
  const did = [];
  const privateChat = { on, async toggle() { did.push("toggle"); this.on = !this.on; } };
  const env = {
    message, provenance, isLive, privateChat,
    asksToStartPrivate: PC.asksToStartPrivate, PRIVATE_ALREADY: PC.PRIVATE_ALREADY,
    isSpoken: (p) => p === "voice", showChatNote: (line) => did.push(line),
  };
  const AsyncFunction = (async () => {}).constructor;
  await new AsyncFunction(...Object.keys(env),
    `"use strict";\n${MAIN.slice(from, to)}\nreturn "sent";`)(...Object.values(env))
    .then((r) => { if (r === "sent") did.push("sent"); });
  return { did, privateChat };
}

await check("send() has the block, before the words go anywhere", () => {
  assert.ok(from > 0 && to > from, "main.js has no such block before state.inFlight");
});
await check("typed or spoken: Incognito goes on, nothing is sent", async () => {
  for (const provenance of ["typed", "voice"]) {
    const r = await run("start a private chat", provenance);
    assert.deepEqual(r.did, ["toggle"], provenance);
    assert.equal(r.privateChat.on, true);
  }
});
await check("already Incognito: it stays on, and says so", async () => {
  const r = await run("start a private chat", "typed", { on: true });
  assert.equal(r.privateChat.on, true, "the words switched Incognito off");
  assert.deepEqual(r.did, [PC.PRIVATE_ALREADY]);
});
await check("pasted words, an unchecked voice or Live switch nothing", async () => {
  for (const [provenance, extra] of [["pasted", {}], ["voice_unverified", {}], ["voice", { isLive: true }]]) {
    const r = await run("start a private chat", provenance, extra);
    assert.deepEqual(r.did, ["sent"], provenance);
  }
});

if (fails.length) { console.log(`\n${fails.length} failed`); process.exit(1); }
console.log("\nall passed");
