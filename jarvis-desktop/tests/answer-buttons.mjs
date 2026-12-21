/**
 * Buttons inside answers (2026-12-12): src/answer-buttons.js for the quick
 * bar, and jarvis_hud.html's offerAnswerButtons() for the main window.
 * `: jarvis-buttons {json}` comes from backend/jarvis_answer_buttons.py; a
 * tap only types words and sends them - it never approves anything.
 *
 * Browser-free on purpose: a small fake document is enough to press the
 * buttons and read what they send, so this runs anywhere node does.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  STREAM_MARK, normalizeButtons, buttonsFromLine, buttonsFromBody, drawButtons,
  sideBySide, PICK_MARK, MAX_OPTIONS,
} from "../src/answer-buttons.js";

// ---- a tiny fake document -------------------------------------------------
class El {
  constructor(tag) {
    this.tagName = tag.toUpperCase(); this.children = []; this.parent = null;
    this.attrs = {}; this.listeners = {}; this.textContent = ""; this.className = "";
    this.classList = { add: (c) => { this.className += " " + c; }, toggle() {}, remove: (c) => { this.className = this.className.split(" ").filter((x) => x && x !== c).join(" "); } };
  }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  addEventListener(t, f) { (this.listeners[t] ||= []).push(f); }
  appendChild(c) { c.parent = this; this.children.push(c); return c; }
  append(...cs) { cs.forEach((c) => this.appendChild(c)); }
  replaceChildren(...cs) { this.children = []; this.append(...cs); }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter((c) => c !== this); }
  all() { return this.children.flatMap((c) => [c, ...c.all()]); }
  querySelectorAll(sel) { return this.all().filter((c) => c.tagName === sel.toUpperCase()); }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  closest() { return this.parent ? this.parent : this; }
  click() { (this.listeners.click || []).forEach((f) => f({ stopImmediatePropagation() {} })); }
  fire(t) { (this.listeners[t] || []).forEach((f) => f({})); }
  focus() { this.focused = true; }
}
const doc = { createElement: (t) => new El(t) };
const buttonsOf = (box) => box.querySelectorAll("button");

// ---- reading ----------------------------------------------------------------
assert.deepEqual(buttonsFromLine(': jarvis-buttons {"kind":"choices","options":["Tuesday","Thursday"]}'),
  { kind: "choices", options: ["Tuesday", "Thursday"] });
assert.equal(buttonsFromLine(": jarvis-status working"), null);
assert.equal(buttonsFromLine(": jarvis-buttons {not json"), null);
assert.equal(buttonsFromLine('data: {"kind":"confirm"}'), null, "only the comment line counts");
assert.deepEqual(buttonsFromBody({ jarvis_buttons: { kind: "confirm" } }),
  { kind: "confirm", yes: "Do it", no: "Not now", sendYes: "Yes, go ahead.", sendNo: "No, not now." });
assert.equal(normalizeButtons({ kind: "choices", options: ["only"] }), null, "one option is no choice");
assert.equal(normalizeButtons({ kind: "choices", options: ["a", "b", "c", "d", "e", "f", "g"] }).options.length, 6);
assert.equal(MAX_OPTIONS, 6);
assert.equal(normalizeButtons({ kind: "number", min: 5, max: 2 }), null);
assert.equal(normalizeButtons({ kind: "number", min: 0, max: 10, value: 99 }).value, 10);
assert.equal(normalizeButtons({ kind: "launch_rockets" }), null, "an unknown kind draws nothing");
assert.equal(STREAM_MARK, ": jarvis-buttons ");
console.log("ok    the line and the body are read, and anything odd is dropped");

// ---- the quick bar's drawing --------------------------------------------------
let sent = [];
let box = new El("div");
assert.equal(drawButtons(box, { kind: "choices", options: ["Rome", "Paris"] }, (w) => sent.push(w), doc), 2);
assert.deepEqual(buttonsOf(box).map((b) => b.textContent), ["Rome", "Paris"]);
buttonsOf(box)[1].click();
assert.deepEqual(sent, ["Paris"]);
console.log("ok    a choice button sends its own words");

sent = []; box = new El("div");
drawButtons(box, { kind: "confirm" }, (w) => sent.push(w), doc);
assert.deepEqual(buttonsOf(box).map((b) => b.textContent), ["Do it", "Not now"]);
buttonsOf(box)[0].click(); buttonsOf(box)[1].click();
assert.deepEqual(sent, ["Yes, go ahead.", "No, not now."]);
assert.match(buttonsOf(box)[0].title, /still asks first/);
console.log("ok    Do it and Not now send plain words, and say a card still asks");

sent = []; box = new El("div");
drawButtons(box, { kind: "number", min: 0, max: 100, step: 1, value: 50 }, (w) => sent.push(w), doc);
const slider = box.querySelector("input");
assert.equal(slider.type, "range");
assert.equal(slider.value, "50");
slider.value = "72"; slider.fire("input");
assert.equal(box.querySelector("output").textContent, "72");
buttonsOf(box)[0].click();
assert.deepEqual(sent, ["72"]);
console.log("ok    the slider's Send sends the number on it");

assert.equal(drawButtons(box, null, () => {}, doc), 0);
assert.equal(box.children.length, 0, "nothing to draw empties the box");
console.log("ok    no buttons empties the box");

// ---- the quick bar's wiring -----------------------------------------------------
const main = readFileSync(new URL("../src/main.js", import.meta.url), "utf8");
assert.match(main, /buttonsFromLine\(line\)/, "consumeLine reads the comment");
assert.match(main, /buttonsFromBody\(chunk\)/, "a stream:false body is read too");
assert.match(main, /state\.answerButtons = null;\n  paintChoices\(\);/, "a new question drops the last answer's buttons");
console.log("ok    the quick bar reads the line and drops old buttons on a new question");

// ---- the main window: its own offerAnswerButtons(), run for real ------------------
const hud = readFileSync(new URL("../src/jarvis_hud.html", import.meta.url), "utf8");
const from = hud.indexOf("function offerAnswerButtons(");
assert.ok(from > 0, "the main window has offerAnswerButtons()");
const fnSrc = hud.slice(from, hud.indexOf("\n}\n", from) + 2);
assert.match(hud, /offerAnswerButtons\(shownNode, turnButtons\);/);
assert.match(hud, /s\.startsWith\(": jarvis-buttons "\)/);
assert.match(hud, /turnButtons = j\.jarvis_buttons \|\| null;/);
assert.match(hud, /turnRoute = null;\n  turnButtons = null;/);

function runHud(buttons) {
  const log = new El("div");
  const msg = log.appendChild(new El("div"));
  const body = msg.appendChild(new El("div"));
  const input = new El("textarea"); input.value = "half written";
  const calls = [];
  const env = {
    $: (id) => (id === "input" ? input : log),
    S: {},
    send: () => { calls.push([input.value, env.S.inputTag]); input.value = ""; },
    document: doc,
    setTimeout: () => 0,
  };
  // eslint-disable-next-line no-new-func
  const offer = new Function(...Object.keys(env), fnSrc + "\nreturn offerAnswerButtons;")(...Object.values(env));
  offer(body, buttons);
  return { msg, input, calls };
}
let r = runHud({ kind: "choices", options: ["Tuesday", "Thursday"] });
let row = r.msg.children.find((c) => /answer-buttons/.test(c.className));
assert.deepEqual(buttonsOf(row).map((b) => b.textContent), ["Tuesday", "Thursday"]);
buttonsOf(row)[0].click();
assert.deepEqual(r.calls, [["Tuesday", "typed"]]);
assert.equal(r.input.value, "half written", "a half written message is kept");
assert.ok(!r.msg.children.includes(row), "the row goes once tapped");
console.log("ok    the main window's choice sends its words and keeps the draft");

r = runHud({ kind: "confirm", yes: "Do it", no: "Not now", send_yes: "Yes, go ahead.", send_no: "No, not now." });
row = r.msg.children.find((c) => /answer-buttons/.test(c.className));
buttonsOf(row)[0].click();
assert.deepEqual(r.calls, [["Yes, go ahead.", "typed"]]);
r = runHud({ kind: "number", min: 1, max: 5, step: 1, value: 3 });
row = r.msg.children.find((c) => /answer-buttons/.test(c.className));
row.querySelector("input").value = "4";
buttonsOf(row)[0].click();
assert.deepEqual(r.calls, [["4", "typed"]]);
r = runHud({ kind: "nope" });
assert.equal(r.msg.children.length, 1, "an unknown kind draws nothing in the main window");
console.log("ok    the main window's Do it and slider send plain words; an unknown kind draws nothing");

// ---- the owner's choices (2026-12-15): pick, "Something else", layout -------------
assert.deepEqual(normalizeButtons({ kind: "choices", options: ["a", "b"], pick: 1, other: "Something else", layout: "row" }),
  { kind: "choices", options: ["a", "b"], pick: 1, other: "Something else", layout: "row" });
assert.equal(normalizeButtons({ kind: "choices", options: ["a", "b"], pick: 5 }).pick, undefined, "a pick out of range is dropped");
assert.equal(normalizeButtons({ kind: "choices", options: ["a", "b"], layout: "grid" }).layout, undefined, "an unknown layout is dropped");
assert.equal(sideBySide({ kind: "choices", options: ["a", "b"] }), false);
assert.equal(sideBySide({ kind: "choices", options: ["a", "b"], layout: "row" }), true);
assert.equal(sideBySide({ kind: "confirm", layout: "list" }), false);
assert.equal(sideBySide({ kind: "confirm" }), true);
sent = []; box = new El("div");
let typedOwn = 0;
assert.equal(drawButtons(box, { kind: "choices", options: ["Rome", "Paris"], pick: 0, other: "Something else" },
  (w) => sent.push(w), doc, () => { typedOwn += 1; }), 3);
assert.deepEqual(buttonsOf(box).map((b) => b.textContent), [PICK_MARK + "Rome", "Paris", "Something else"]);
buttonsOf(box)[0].click();
assert.deepEqual(sent, ["Rome"], "the starred pick sends only its own words");
buttonsOf(box)[2].click();
assert.deepEqual(sent, ["Rome"], "Something else sends nothing");
assert.equal(typedOwn, 1, "Something else hands over to the message box");
box = new El("div");
assert.equal(drawButtons(box, { kind: "choices", options: ["Rome", "Paris"], other: "Something else" }, () => {}, doc), 2,
  "without a way to type, no Something else button");
console.log("ok    the starred pick, Something else and the layout are read and drawn");

r = runHud({ kind: "choices", options: ["Tuesday", "Thursday"], pick: 1, other: "Something else", layout: "row" });
row = r.msg.children.find((c) => /answer-buttons/.test(c.className));
assert.deepEqual(buttonsOf(row).map((b) => b.textContent), ["Tuesday", "\u2605 Thursday", "Something else"]);
assert.match(row.className, /answer-buttons-row/);
buttonsOf(row)[2].click();
assert.deepEqual(r.calls, [], "the main window's Something else sends nothing");
assert.ok(r.input.focused, "...and puts the cursor in the message box");
assert.ok(!r.msg.children.includes(row), "...and the row goes");
r = runHud({ kind: "confirm", layout: "list" });
row = r.msg.children.find((c) => /answer-buttons/.test(c.className));
assert.doesNotMatch(row.className, /answer-buttons-row/, "list stacks even Do it / Not now");
console.log("ok    the main window draws the pick, Something else and the layout too");
