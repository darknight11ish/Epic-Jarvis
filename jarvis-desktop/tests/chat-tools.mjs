/**
 * The quiet chat tools on the PC main screen (2026-12-26): Try again, Shorter,
 * Simpler, More detail, Reply and "Side chat from here" - what each sends, and
 * that each one's switch really takes it away.
 *
 *   node tests/chat-tools.mjs
 *
 * Pure Node: the page's own block is run against stand-ins. Not here: the real
 * window.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const SRC = join(dirname(fileURLToPath(import.meta.url)), "..", "src");
const PAGE = readFileSync(join(SRC, "jarvis_hud.html"), "utf8").replace(/\r\n/g, "\n");
const start = PAGE.indexOf("const CHAT_TOOLS = {");
const end = PAGE.indexOf("function addMessage(role, text, at){", start);
assert.ok(start > 0 && end > start, "the page's chat-tools block");
const BLOCK = PAGE.slice(start, end);

const FOLLOW_UPS = [
  { id: "again", label: "Try again", send: "again words" },
  { id: "shorter", label: "Shorter", send: "shorter words" },
];

function world(settings, turns) {
  const sent = [], quoted = [], invoked = [], opened = [], said = [];
  const input = { value: "half typed" };
  const classes = new Set();
  const answers = [];
  const log = {
    classList: { toggle: (c, on) => (on ? classes.add(c) : classes.delete(c)) },
    querySelectorAll: () => answers,
  };
  const S = { conversationId: "conv-1", inputTag: "pasted" };
  const env = {
    S,
    SEND_INFLIGHT: null,
    FQ: { running: false },
    ANSWER_SAID: new WeakMap(),
    $: (id) => (id === "log" ? log : input),
    document: { querySelectorAll: () => [], createElement: () => ({}) },
    send: () => { sent.push({ words: input.value, tag: S.inputTag }); input.value = ""; },
    quoteIntoBox: (t) => quoted.push(t),
    addMessage: (role, text) => said.push([role, text]),
    jfetch: async (path) => ({
      ok: true,
      json: async () => {
        if (path === "/api/answer-buttons") return settings;
        return { id: decodeURIComponent(path.split("id=")[1]), turns };
      },
    }),
    window: {
      chatStarts: { answered() {} },
      hudHistoryHost: { open: (c) => opened.push(c.id) },
      __TAURI__: { core: { invoke: async (cmd, args) => { invoked.push([cmd, args]); return { ok: true, id: "fork-9" }; } } },
    },
  };
  const names = Object.keys(env);
  const api = new Function(...names,
    `${BLOCK}\nreturn { loadChatTools, ANSWER_TEXT, tools: window.__jarvisChatTools };`)(
    ...names.map((n) => env[n]));
  function answer(text) {
    const node = { classList: { contains: (c) => c === "jarvis" || c === "msg" } };
    api.ANSWER_TEXT.set(node, text);
    answers.push(node);
    return node;
  }
  return { ...api, answer, sent, quoted, invoked, opened, said, input, classes, S };
}

const ALL_ON = { again: "on", follow: "off", reply: "on", side: "on", follow_ups: FOLLOW_UPS };
const labels = (items) => items.map((i) => i.label);
const TURNS = [
  { idx: 0, role: "user", text: "q" },
  { idx: 1, role: "assistant", text: "first answer" },
  { idx: 2, role: "user", text: "q2" },
  { idx: 3, role: "assistant", text: "second  answer" },
];

{
  const w = world(ALL_ON, TURNS);
  const first = w.answer("first answer");
  const second = w.answer("second answer");
  assert.deepEqual(labels(w.tools(second)), [], "nothing before the PC has said what is on");
  await w.loadChatTools();
  assert.deepEqual(labels(w.tools(second)), ["Try again", "Shorter", "Reply", "Side chat from here"]);
  assert.deepEqual(labels(w.tools(first)), ["Reply", "Side chat from here"],
    "asking again is only for the newest answer");

  w.tools(second)[1].run();
  assert.deepEqual(w.sent, [{ words: "shorter words", tag: "typed" }]);
  assert.equal(w.input.value, "half typed", "a half-typed message is never lost");
  assert.equal(w.S.inputTag, "pasted");

  assert.equal(await w.tools(first)[1].run(), "");
  assert.deepEqual(w.invoked, [["hud_history_act", { action: "fork", id: "conv-1", other: "1" }]]);
  assert.deepEqual(w.opened, ["fork-9"]);
}

{
  const w = world(ALL_ON, []);
  const only = w.answer("not kept");
  await w.loadChatTools();
  assert.match(await w.tools(only).at(-1).run(), /not kept in History/);
  assert.equal(w.invoked.length, 0, "nothing is branched");
}

{
  const w = world({ again: "off", follow: "off", reply: "off", side: "off", follow_ups: FOLLOW_UPS }, TURNS);
  const only = w.answer("first answer");
  await w.loadChatTools();
  assert.deepEqual(labels(w.tools(only)), []);
  assert.ok(w.classes.has("no-edit-reply"), "Edit and Reply to this part are hidden too");
}

{
  const w = world({ title: "Answer buttons", show: "on" }, TURNS);
  const only = w.answer("first answer");
  await w.loadChatTools();
  assert.deepEqual(labels(w.tools(only)), [], "an older PC shows none of them");
  assert.equal(w.classes.size, 0, "and keeps Edit");
}

assert.match(PAGE, /loadChatTools\(\)\.then\(\(\) => offerFollowUps\(answeredNode\)\);/);
console.log("ok   chat-tools");
