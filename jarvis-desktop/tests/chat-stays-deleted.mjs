/**
 * A deleted chat stays deleted (bug audit 2026-12-31, desktop finding 4).
 *
 * A delete waits for its approval card, and nothing told the windows once it
 * was approved. The Atlas bar and the main window kept the chat on screen and
 * carried it on, so its old words were sent again and it came back in History.
 *
 *   node tests/chat-stays-deleted.mjs
 *
 * Pure Node: the bar's own functions cut out of main.js, and hud-history.js's
 * own question to the PC. The main window's send() is in hud-switch-chat.mjs,
 * the PC's half in backend/test_chat_undo_delete.py. Not here: a real window.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as CH from "../src/chat-history.js";

const read = (p) => readFileSync(new URL(`../src/${p}`, import.meta.url), "utf8").replace(/\r\n/g, "\n");
const MAIN = read("main.js");
const PAGE = read("jarvis_hud.html");
const SIDE = read("hud-history.js");
const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};
const cut = (src, from, to) => {
  const a = src.indexOf(from);
  const b = src.indexOf(to, a);
  return a < 0 || b < 0 ? "" : src.slice(a, b + to.length);
};
const tick = (ms = 5) => new Promise((r) => setTimeout(r, ms));

/* ── The Atlas bar ─────────────────────────────────────────────────────── */

const BAR = [
  cut(MAIN, "function startFreshQuietly(", "\n}\n"),
  cut(MAIN, "async function thisChatWasDeleted(", "\n}\n"),
  cut(MAIN, "function chatsGoneElsewhere(", "\n}\n"),
  cut(MAIN, 'window.addEventListener("storage", (e) => {', "\n});\n"),
  MAIN.includes('window.addEventListener("focus", async () => {')
    ? cut(MAIN, 'window.addEventListener("focus", async () => {', "\n});\n")
    : 'window.addEventListener("focus", chatsGoneElsewhere);',
  `async function beforeSending() {\n${cut(MAIN, "  const idleWaitMs = storedIdleNewMs();", "  // Atlas Live: a spoken turn is marked")}\n}`,
  "return { beforeSending };",
].join("\n");

function bar({ pc, conversation = [{ question: "a", answer: "b" }], live = false, left = null } = {}) {
  const said = [], asked = [], on = {};
  const state = { conversation, thread: [{}], conversationId: "chat-0001", lastTurnAt: Date.now(), turnQuestion: null };
  const store = { [CH.CHAT_GONE_KEY]: left };
  const quiet = { on: false, offQuietly() {}, setGame() {}, paint() {}, reset() {}, hide() {} };
  const env = {
    ...CH, state, IS_TAURI: true, temporaryChat: quiet, privateChat: quiet, projectChat: quiet,
    projectOffer: quiet, promiseOffer: quiet, offers: quiet, newConversationId: () => "chat-0002",
    storedIdleNewMs: () => CH.IDLE_NEW_MS, liveOnHere: () => live, renderPreviousAnswer() {},
    syncNewConversation() {}, hideCarryOn() {}, showCarryOn() {}, showChatNote: (line) => said.push(line),
    invokeStrict: async (cmd, args) => { asked.push([cmd, args]); return pc(); },
    takeChatsGone: () => CH.takeChatsGone({ getItem: (k) => store[k] ?? null, removeItem: (k) => { delete store[k]; } }),
    window: { addEventListener: (name, f) => { on[name] = f; } },
  };
  const made = new Function(...Object.keys(env), `"use strict";\n${BAR}`)(...Object.values(env));
  return { ...made, state, said, asked, on };
}
const GONE = async () => ({ deleted: true, waiting: false });
const HERE = async () => ({ deleted: false, waiting: false });

await check("bar: the next question after a delete starts a new chat, with none of the old words", async () => {
  const b = bar({ pc: GONE });
  await b.beforeSending();
  assert.deepEqual(b.asked, [["chat_delete_state", { id: "chat-0001" }]]);
  assert.deepEqual(b.state.conversation, [], "the deleted words would be sent again");
  assert.equal(b.state.conversationId, "chat-0002", "the deleted chat would come back");
  assert.deepEqual(b.said, [CH.CHAT_GONE]);
});

await check("bar: a chat still there, a delete still waiting, an older or a silent PC change nothing", async () => {
  for (const pc of [HERE, async () => ({ deleted: false, waiting: true }), async () => ({ available: false }),
    async () => { throw new Error("busy"); }]) {
    const b = bar({ pc });
    await b.beforeSending();
    assert.equal(b.state.conversationId, "chat-0001");
    assert.deepEqual(b.said, []);
  }
});

await check("bar: a PC that never answers holds the question up for no more than two seconds", async () => {
  const b = bar({ pc: () => new Promise(() => {}) });
  const t = Date.now();
  await b.beforeSending();
  assert.ok(Date.now() - t < 2000);
  assert.equal(b.state.conversationId, "chat-0001");
});

await check("bar: an empty chat and Atlas Live are not asked about", async () => {
  for (const o of [{ conversation: [] }, { live: true }]) {
    const b = bar({ pc: GONE, ...o });
    await b.beforeSending();
    assert.deepEqual(b.asked, []);
  }
});

await check("bar: coming back to the bar is enough - the chat is cleared before a word is typed", async () => {
  const b = bar({ pc: GONE });
  await b.on.focus();
  await tick();
  assert.equal(b.state.conversationId, "chat-0002");
  assert.deepEqual(b.said, [CH.CHAT_GONE], "said once");
});

await check("bar: deleted while its answer is still coming, that answer does not join the new chat", async () => {
  const b = bar({ pc: GONE, left: JSON.stringify({ ids: ["chat-0001"], at: Date.now() }) });
  b.state.turnQuestion = "asked in the old chat";
  b.on.storage({ key: CH.CHAT_GONE_KEY, newValue: "x" });
  assert.equal(b.state.conversationId, "chat-0002");
  assert.equal(b.state.turnQuestion, null, "finishStream would add the old answer to the new chat");
});

/* ── The main window ───────────────────────────────────────────────────── */

globalThis.document = undefined;
await import(new URL("../src/hud-history.js", import.meta.url).href);
const H = globalThis.hudHistory;
const now = async () => {};

await check("sidebar: a delete is followed until its card is answered", async () => {
  const answers = [{ deleted: false, waiting: true }, new Error("busy"), { deleted: false, waiting: true },
    { deleted: true, waiting: false }];
  const paths = [];
  const ask = H.createDeleteAsk(async (p) => {
    paths.push(p);
    const a = answers.shift();
    if (a instanceof Error) throw a;
    return a;
  }, now);
  assert.equal(await ask.follow("chat-0001"), true);
  assert.equal(paths.length, 4);
  assert.equal(paths[0], "/api/conversations/clear?id=chat-0001");
  assert.equal(await H.createDeleteAsk(async () => ({ deleted: false, waiting: false }), now).follow("c"), false, "denied");
  assert.equal(await H.createDeleteAsk(async () => ({}), now).follow("c"), null, "an older PC");
  assert.equal(await H.createDeleteAsk(async () => { throw Object.assign(new Error("x"), { status: 404 }); }, now).follow("c"), null);
});

await check("sidebar: only the PC's plain yes means deleted, and a question never waits long for it", async () => {
  const slow = (ms) => new Promise((r) => setTimeout(r, ms));
  const was = (read, wait = slow) => H.createDeleteAsk(read, wait).wasDeleted("chat-0001");
  assert.equal(await was(async () => ({ deleted: true })), true);
  assert.equal(await was(async () => ({ deleted: false })), false);
  assert.equal(await was(async () => ({ deleted: "yes" })), false);
  assert.equal(await was(async () => null), false);
  assert.equal(await was(async () => { throw new Error("busy"); }), false);
  assert.equal(await was(() => new Promise(() => {}), now), false, "a PC that never answers");
  assert.equal(await H.createDeleteAsk(async () => ({ deleted: true }), slow).wasDeleted(""), false);
});

await check("sidebar: wired to its own Delete, to coming back to the window, and to the other windows", async () => {
  assert.match(SIDE, /result\.waiting === true\) \{[\s\S]{0,500}followDelete\(id\);/);
  assert.match(SIDE, /root\.addEventListener\("focus", checkOnScreen\)/);
  const follow = cut(SIDE, "function followDelete(", "\n    }\n");
  assert.match(follow, /lsSet\(CHAT_GONE_KEY, JSON\.stringify\(\{ ids: \[id\], at: Date\.now\(\) \}\)\)/);
  assert.match(follow, /if \(inChat\(\) === id\)/);
  assert.match(SIDE, new RegExp(`CHAT_GONE_KEY = "${CH.CHAT_GONE_KEY.replace(/\./g, "\\.")}"`));
  assert.match(SIDE, new RegExp(`DELETE_ASK_MS = ${CH.DELETE_ASK_MS};[\\s\\S]*DELETE_ASK_MOST = ${CH.DELETE_ASK_MOST};`));
});

await check("both windows say it in the same words", async () => {
  assert.ok(PAGE.includes(`const CHAT_GONE_LINE = ${JSON.stringify(CH.CHAT_GONE)};`));
});

await check("the app's own doors: the command is granted to the bar and the Brain, the read to the main window", async () => {
  const toml = read("../src-tauri/permissions/surfaces.toml").split("[[set]]");
  const held = toml.filter((s) => s.includes('"allow-chat-delete-state"')).map((s) => s.match(/identifier = "([^"]+)"/)[1]);
  assert.deepEqual(held.sort(), ["brain-history", "quickbar-surface"]);
  assert.match(read("../src-tauri/src/lib.rs"), /brain::history::chat_delete_state,/);
  assert.match(read("../src-tauri/build.rs"), /"chat_delete_state"/);
  assert.match(read("../src-tauri/src/brain/history.rs"), /"\/api\/history\/conversation" \| DELETE_STATE_ROUTE => \{/);
});

console.log(fails.length ? `\n${fails.length} failed: ${fails.join(", ")}` : "\na deleted chat stays deleted: all checks passed");
process.exit(fails.length ? 1 : 0);
