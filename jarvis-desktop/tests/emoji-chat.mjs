/** Emojis in chats (src/emoji-chat.js). Run: node tests/emoji-chat.mjs */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { emojiFromLine, drawReactions, withoutEmoji, STREAM_MARK } from "../src/emoji-chat.js";

const main = readFileSync(new URL("../src/main.js", import.meta.url), "utf8");

assert.deepEqual(emojiFromLine(`${STREAM_MARK}{"mark":"🎉","react":["❤️","👍"]}`), { mark: "🎉", react: ["❤️"] },
  "only the known emoji are drawn");
assert.deepEqual(emojiFromLine(`${STREAM_MARK}{"mark":"<b>"}`), { mark: "", react: [] });
assert.equal(emojiFromLine(": jarvis-buttons {}"), null);
assert.equal(emojiFromLine(`${STREAM_MARK}not json`), null);

assert.equal(withoutEmoji("Well done 🎉! That is great ❤️."), "Well done! That is great.");
assert.equal(withoutEmoji("It is 20°C, 3 > 2 → yes."), "It is 20°C, 3 > 2 → yes.");

const made = [];
const doc = { createElement: () => {
  const el = { attrs: {}, listeners: {}, setAttribute(k, v) { this.attrs[k] = v; }, addEventListener(k, f) { this.listeners[k] = f; } };
  made.push(el);
  return el;
} };
const box = { hidden: true, replaceChildren() {}, append() {} };
let sent = null;
assert.equal(drawReactions(box, ["❤️", "🤔"], "❤️", (e) => { sent = e; }, doc), 2);
assert.equal(box.hidden, false);
made[0].listeners.click();
assert.equal(sent, "", "tapping the chosen one takes it back");
made[1].listeners.click();
assert.equal(sent, "🤔");
assert.equal(drawReactions(box, null, "", () => {}, doc), 0);
assert.equal(box.hidden, true);

assert.ok(main.includes('invokeStrict("react_answer"'), "a reaction goes through its own command");
assert.ok(main.includes("return withoutEmoji(text)"), "emoji are never spoken");
console.log("emoji-chat: ok");
