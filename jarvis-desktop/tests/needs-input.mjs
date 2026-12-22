/** "Needs input" (2026-12-21): src/needs-input.js draws the PC's list and an
 *  answer from it carries the chat on with plain words. */
import assert from "node:assert/strict";
import { itemsOf, paintNeedsInput, NEEDS_INPUT } from "../src/needs-input.js";

class El {
  constructor(t) { this.tagName = t.toUpperCase(); this.children = []; this.listeners = {}; this.textContent = ""; this.className = ""; this.attrs = {};
    this.classList = { add() {}, remove() {}, toggle() {} }; }
  setAttribute(k, v) { this.attrs[k] = v; }
  addEventListener(t, f) { (this.listeners[t] ||= []).push(f); }
  appendChild(c) { this.children.push(c); return c; }
  append(...cs) { cs.forEach((c) => this.appendChild(c)); }
  replaceChildren(...cs) { this.children = []; this.append(...cs); }
  all() { return this.children.flatMap((c) => [c, ...c.all()]); }
  querySelectorAll(s) { return this.all().filter((c) => c.tagName === s.toUpperCase()); }
  click() { (this.listeners.click || []).forEach((f) => f({})); }
}
const doc = { createElement: (t) => new El(t) };

assert.deepEqual(itemsOf(null), []);
assert.deepEqual(itemsOf({ items: [{ id: 1 }, { id: "a", title: "Plan", buttons: { kind: "confirm" } }] }).map((i) => i.id), ["a"]);

let host = new El("div");
assert.equal(paintNeedsInput(host, { items: [] }, () => {}, doc), 0);
assert.equal(host.children[0].textContent, NEEDS_INPUT.none);
host = new El("div");
assert.equal(paintNeedsInput(host, { items: [], why: "Your private lists are hidden." }, () => {}, doc), 0);
assert.match(host.children[0].textContent, /hidden/);

const got = [];
host = new El("div");
const n = paintNeedsInput(host, { items: [{ id: "c1", title: "Plan my week",
  buttons: { kind: "choices", question: "Which day?", options: ["Tue", "Thu"] } }] }, (id, w) => got.push([id, w]), doc);
assert.equal(n, 1);
const btn = (t) => host.querySelectorAll("button").find((b) => (b.textContent + b.children.map((c) => c.textContent).join("")).includes(t));
btn("Thu").click();
assert.deepEqual(got, [], "picking only selects");
btn("Send").click();
assert.deepEqual(got, [["c1", "Thu"]], "the tick answers that chat with plain words");
console.log("ok    Needs input lists chats waiting on the owner and answers one in place");
