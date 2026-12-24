/**
 * The "Change it" row under the Settings search box (settings-ask.js): a typed
 * change is shown, then pressed. Run against a small fake page, with no browser.
 */
import assert from "node:assert/strict";
import { changeWords, mountSettingsAsk, worthAsking, SENT } from "../src/settings-ask.js";

const el = () => {
  const on = {};
  const classes = new Set();
  return {
    value: "",
    hidden: false,
    disabled: false,
    textContent: "",
    classList: { add: (c) => classes.add(c), remove: (c) => classes.delete(c), has: (c) => classes.has(c) },
    addEventListener: (name, fn) => { on[name] = fn; },
    fire: (name) => on[name]?.(),
  };
};
const tick = () => new Promise((done) => setTimeout(done, 5));

assert.equal(worthAsking("volume"), false);
assert.equal(worthAsking("turn off web search"), true);
assert.equal(changeWords({ what: "Web search", to: "off", now: "on" }), "Change it: Web search, on → off");
assert.equal(changeWords({ what: "Theme", to: "light", now: null }), "Change it: Theme, light");
assert.equal(changeWords({ what: "Web search", to: "off", now: "off" }), "Web search is already off.");

const parts = {};
for (const id of ["settings-search-input", "settings-ask", "settings-ask-words", "settings-ask-change", "settings-search-clear"]) {
  parts[id] = el();
}
const section = el();
parts["settings-ask"].parentElement = section;
parts["settings-ask"].hidden = true;
const calls = [];
let answer = { what: "Web search", to: "off", now: "on" };
let refuse = null;
const invoke = async (command, args) => {
  calls.push([command, args.text]);
  if (command === "preview_setting") return answer;
  if (refuse) throw new Error(refuse);
  return null;
};
mountSettingsAsk({ getElementById: (id) => parts[id] }, invoke, 0);
const input = parts["settings-search-input"];
const row = parts["settings-ask"];
const words = parts["settings-ask-words"];
const button = parts["settings-ask-change"];
const type = async (text) => { input.value = text; input.fire("input"); await tick(); };

await type("volume");
assert.equal(calls.length, 0, "one word is only a search");

await type("turn off web search");
assert.equal(row.hidden, false);
assert.equal(section.classList.has("has-change"), true);
assert.deepEqual(calls.map((c) => c[0]), ["preview_setting"], "showing changes nothing");

refuse = "Your PC is not connected.";
await button.fire("click");
assert.equal(words.textContent, "Your PC is not connected.");
assert.equal(button.disabled, false);

refuse = null;
await button.fire("click");
assert.equal(words.textContent, SENT);
assert.deepEqual(calls.at(-1), ["apply_setting", "turn off web search"]);

answer = null;
await type("what is the weather");
assert.equal(row.hidden, true, "no row when it is not a change");
assert.equal(section.classList.has("has-change"), false);

console.log("ok    settings-ask: shown, then pressed");
