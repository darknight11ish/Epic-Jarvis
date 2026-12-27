/** The press-and-hold message menu: which rows a message gets, and Reply's quote. */
import assert from "node:assert/strict";
import { menuItems, replyDraft, darkenOn, REASONS, WORDS } from "../src/message-menu.js";

assert.deepEqual(menuItems({ own: true }), ["reply", "edit", "copyAll", "share"]);
assert.deepEqual(menuItems({ own: false, canFlag: true, selected: "two words" }),
  ["reply", "copy", "copyAll", "share", "flag"]);
assert.deepEqual(menuItems({ own: true, canFlag: true }).includes("flag"), false);
assert.equal(replyDraft("a\nb", "why?"), "> a\n> b\n\nwhy?");
assert.equal(darkenOn({ getItem: () => null }), false, "darkening starts off");
assert.equal(darkenOn({ getItem: () => "1" }), true);
assert.equal(REASONS.length, 5);
assert.ok(/does not retrain/.test(WORDS.howFar), "the menu says how far a mark goes");
console.log("message-menu: all passed");
