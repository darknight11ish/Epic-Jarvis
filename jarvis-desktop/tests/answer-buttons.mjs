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
  sideBySide, PICK_MARK, MAX_OPTIONS, SKIP_WORDS,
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

// ---- the quick bar's question card (2026-12-21) -----------------------------
const named = (box, cls) => box.all().filter((c) => new RegExp("\\b" + cls + "\\b").test(c.className));
const textOf = (e) => e.textContent + e.children.map(textOf).join("");
const byText = (box, t) => buttonsOf(box).find((b) => textOf(b).includes(t));
let sent = [];
let box = new El("div");
drawButtons(box, { kind: "choices", question: "Which day?", options: ["Tuesday", "Thursday"],
  descriptions: ["the quiet one", ""], other: "Type your answer" }, (w) => sent.push(w), doc);
assert.equal(named(box, "qc-question")[0].textContent, "Which day?");
assert.equal(named(box, "qc-desc")[0].textContent, "the quiet one", "the description sits under its choice");
const tick = () => named(box, "qc-send")[0];
assert.equal(tick().disabled, true, "nothing to send until something is picked");
byText(box, "Thursday").click();
assert.deepEqual(sent, [], "picking only selects - nothing is sent");
assert.equal(tick().disabled, false);
tick().click();
assert.deepEqual(sent, ["Thursday"], "the tick sends the picked words");
console.log("ok    a choice is selected, then the tick sends its words");

sent = []; box = new El("div");
drawButtons(box, { kind: "choices", options: ["Rome", "Paris"], other: "Type your answer" }, (w) => sent.push(w), doc);
named(box, "qc-skip")[0].click();
assert.deepEqual(sent, ["Skip that question."], "Skip sends plain words");
assert.equal(SKIP_WORDS, "Skip that question.");
console.log("ok    Skip sends plain words");

sent = []; box = new El("div");
drawButtons(box, { kind: "choices", question: "Toppings?", multi: true, options: ["Cheese", "Ham", "Olives"], other: "Type your answer" }, (w) => sent.push(w), doc);
byText(box, "Cheese").click(); byText(box, "Olives").click();
const own = named(box, "qc-type")[0];
own.value = "extra basil"; own.fire("input");
tick().click();
assert.deepEqual(sent, ["Cheese, Olives, extra basil"], "several picks and a typed line go as one answer");
console.log("ok    pick several, and the typed line, go together");

sent = []; box = new El("div");
drawButtons(box, { kind: "choices", options: ["Rome", "Paris"], other: "Type your answer" }, (w) => sent.push(w), doc);
byText(box, "Rome").click();
const own1 = named(box, "qc-type")[0];
own1.value = "Lisbon"; own1.fire("input");
tick().click();
assert.deepEqual(sent, ["Lisbon"], "typing your own answer replaces the pick when only one is allowed");
console.log("ok    typing your own answer replaces the pick");

sent = []; box = new El("div");
drawButtons(box, { kind: "confirm", question: "Send it?" }, (w) => sent.push(w), doc);
byText(box, "Do it").click(); tick().click();
assert.deepEqual(sent, ["Yes, go ahead."]);
assert.match(box.all().map((c) => c.textContent).join(" "), /still asks first/);
console.log("ok    Do it / Not now are choices to tick, in plain words, and say a card still asks");

sent = []; box = new El("div");
drawButtons(box, { kind: "number", min: 0, max: 100, step: 1, value: 50 }, (w) => sent.push(w), doc);
const slider = box.querySelector("input");
assert.equal(slider.type, "range");
slider.value = "72"; slider.fire("input");
assert.equal(box.querySelector("output").textContent, "72");
tick().click();
assert.deepEqual(sent, ["72"]);
console.log("ok    the slider's tick sends the number on it");

assert.equal(drawButtons(box, null, () => {}, doc), 0);
assert.equal(box.children.length, 0, "nothing to draw empties the box");
assert.deepEqual(normalizeButtons({ kind: "choices", options: ["a", "b"], multi: true, descriptions: ["x", ""], question: "Q?" }),
  { kind: "choices", options: ["a", "b"], descriptions: ["x", ""], multi: true, question: "Q?" });
console.log("ok    no buttons empties the box; description, multi and question are read");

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
const rowOf = (r) => r.msg.children.find((c) => /answer-buttons/.test(c.className));
let r = runHud({ kind: "choices", question: "Which day?", options: ["Tuesday", "Thursday"], descriptions: ["quiet", "busy"], other: "Type your answer" });
let row = rowOf(r);
assert.equal(named(row, "qc-desc").length, 2);
byText(row, "Tuesday").click();
assert.deepEqual(r.calls, [], "the main window only selects on a tap");
named(row, "qc-send")[0].click();
assert.deepEqual(r.calls, [["Tuesday", "typed"]]);
assert.equal(r.input.value, "half written", "a half written message is kept");
assert.ok(!r.msg.children.includes(row), "the card goes once answered");
r = runHud({ kind: "choices", options: ["a", "b"] });
named(rowOf(r), "qc-skip")[0].click();
assert.deepEqual(r.calls, [["Skip that question.", "typed"]]);
console.log("ok    the main window's card selects, then sends words, and Skip sends words");

r = runHud({ kind: "choices", multi: true, options: ["Cheese", "Ham"], other: "Type your answer" });
row = rowOf(r);
byText(row, "Cheese").click(); byText(row, "Ham").click();
named(row, "qc-send")[0].click();
assert.deepEqual(r.calls, [["Cheese, Ham", "typed"]]);
r = runHud({ kind: "confirm", yes: "Do it", no: "Not now", send_yes: "Yes, go ahead.", send_no: "No, not now." });
row = rowOf(r);
byText(row, "Not now").click(); named(row, "qc-send")[0].click();
assert.deepEqual(r.calls, [["No, not now.", "typed"]]);
r = runHud({ kind: "number", min: 1, max: 5, step: 1, value: 3 });
row = rowOf(r);
row.querySelector("input").value = "4";
named(row, "qc-send")[0].click();
assert.deepEqual(r.calls, [["4", "typed"]]);
r = runHud({ kind: "nope" });
assert.equal(r.msg.children.length, 1, "an unknown kind draws nothing in the main window");
console.log("ok    the main window sends several picks, Not now, and the slider as plain words");

assert.deepEqual(normalizeButtons({ kind: "choices", options: ["a", "b"], pick: 1, other: "Type your answer", layout: "row" }),
  { kind: "choices", options: ["a", "b"], pick: 1, other: "Type your answer", layout: "row" });
assert.equal(normalizeButtons({ kind: "choices", options: ["a", "b"], pick: 5 }).pick, undefined, "a pick out of range is dropped");
assert.equal(normalizeButtons({ kind: "choices", options: ["a", "b"], layout: "grid" }).layout, undefined, "an unknown layout is dropped");
sent = []; box = new El("div");
drawButtons(box, { kind: "choices", options: ["Rome", "Paris"], pick: 0 }, (w) => sent.push(w), doc);
assert.ok(byText(box, PICK_MARK + "Rome"), "the starred pick is marked");
byText(box, "Rome").click(); tick().click();
assert.deepEqual(sent, ["Rome"], "the starred pick sends only its own words");
console.log("ok    the starred pick and the layout are read and drawn");
