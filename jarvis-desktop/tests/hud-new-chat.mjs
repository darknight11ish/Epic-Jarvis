/**
 * The PC main screen's new conversations (2026-12-25): the button, Esc in an
 * empty box, a new chat after a long quiet, and "Carry on the last chat".
 *
 *   node tests/hud-new-chat.mjs
 *
 * Pure Node: the page's own block is run against stand-ins. Not here: the real
 * window.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const SRC = join(dirname(fileURLToPath(import.meta.url)), "..", "src");
const PAGE = readFileSync(join(SRC, "jarvis_hud.html"), "utf8").replace(/\r\n/g, "\n");
const bar = await import(pathToFileURL(join(SRC, "chat-history.js")).href);

const start = PAGE.indexOf("const chatStarts = (function(){");
const end = PAGE.indexOf("/* ── Chat about a project", start);
assert.ok(start > 0 && end > start, "the page's new-conversation block");
const BLOCK = PAGE.slice(start, end);

function world(stored) {
  let now = 1_000_000;
  const said = [], carried = [], handlers = {};
  const input = { value: "", focus() {}, addEventListener: (n, f) => (handlers.key = f) };
  const button = { addEventListener: (n, f) => (handlers.click = f) };
  const S = { messages: [], conversationId: "chat-1" };
  const made = [];
  const env = {
    S,
    SEND_INFLIGHT: null,
    Date: { now: () => now },
    localStorage: { getItem: () => stored ?? null },
    $: () => input,
    document: {
      getElementById: () => button,
      querySelector: () => null,
      createElement: () => ({ addEventListener(n, f) { this.click = f; } }),
      createTextNode: (t) => t,
    },
    window: {
      hudHistoryHost: {
        newChat() { S.messages = []; S.conversationId = "chat-" + (made.push(1) + 1); },
      },
      hudHistory: { carryOn: (id) => carried.push(id) },
    },
    addMessage: (role, text) => {
      const node = { role, text, parts: [], appendChild(p) { this.parts.push(p); } };
      said.push(node);
      return node;
    },
  };
  const names = Object.keys(env);
  const make = new Function(...names, `${BLOCK}\nreturn chatStarts;`);
  const starts = make(...names.map((n) => env[n]));
  return { starts, S, said, carried, handlers, input, made, tick: (ms) => (now += ms) };
}

function answeredOnce(w) {
  w.S.messages.push({ role: "user", content: "zib" }, { role: "assistant", content: "zob" });
  w.starts.answered();
}

const MIN = 60_000;

// The quiet wait: the bar's own five choices, key and line.
for (const c of bar.IDLE_NEW_CHOICES) {
  const w = world(c.id);
  answeredOnce(w);
  if (Number.isFinite(c.ms)) {
    w.tick(c.ms);
    assert.equal(w.starts.ifQuiet(), false, `${c.id}: not yet at the limit`);
    w.tick(1);
    assert.equal(w.starts.ifQuiet(), true, `${c.id}: past the limit`);
    assert.equal(w.said.at(-1).text, bar.IDLE_NEW_LINE);
    const back = w.said.at(-1).parts.at(-1);
    assert.equal(back.textContent, bar.CARRY_ON_LAST);
    back.click();
    assert.deepEqual(w.carried, ["chat-1"], "carries on the chat that ended");
  } else {
    w.tick(10 * 365 * 86400 * 1000);
    assert.equal(w.starts.ifQuiet(), false, "never means never");
  }
}
assert.ok(PAGE.includes(`"${bar.IDLE_NEW_KEY}"`), "the same stored key");

// A chat opened from History since the last answer has not been quiet.
{
  const w = world();
  answeredOnce(w);
  w.S.conversationId = "opened-from-history";
  w.tick(60 * MIN);
  assert.equal(w.starts.ifQuiet(), false);
}

// The button, and Esc only in an empty box.
{
  const w = world();
  w.handlers.click();
  assert.equal(w.made.length, 0, "an empty chat is not replaced");
  answeredOnce(w);
  w.handlers.click();
  assert.equal(w.made.length, 1);
  answeredOnce(w);
  w.input.value = "half typed";
  w.handlers.key({ key: "Escape", preventDefault() {} });
  assert.equal(w.made.length, 1, "Esc never throws away typed words");
  w.input.value = "";
  w.handlers.key({ key: "Escape", preventDefault() {} });
  assert.equal(w.made.length, 2);
}

assert.match(PAGE, /id="new-chat"/);
assert.match(PAGE, /chatStarts\.ifQuiet\(\);/);
assert.match(PAGE, /chatStarts\.answered\(\);/);
console.log("ok   hud-new-chat");
