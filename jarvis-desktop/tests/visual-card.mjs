/**
 * Visual cards on the desktop (2026-12-12; src/visual-card.js, src/visual-card.css;
 * backend jarvis_visuals.py; the shared contract tests/fixtures/visual-cards-cases.json,
 * written by tools/gen_visual_cases.py).
 *
 * What must hold:
 * - the menu, its limits and the words are the PC's and the phone's, word for word;
 * - every description the PC accepts, as the PC rebuilt it, is drawn unchanged, and
 *   every description the PC refuses is refused here too - and so is the PC's RAW
 *   input before it was cleaned (a stray "<", a tab, an over-long line);
 * - the four shared rules (flowchart rows and step order, how a step is said, the
 *   chart's scale, how a value is said) give the contract's worked answers;
 * - the drawing uses createElement / createElementNS / textContent only: no markup,
 *   no inline style, no link, no script, no library;
 * - every chart has its table, and says its numbers came from the model unless the
 *   caller says they are the owner's data; flashcards turn over and step; the
 *   flowchart steps in the shared order and lists every step in words;
 * - CONTROL: a description that is off the menu draws only the UNREADABLE line.
 *
 * Pure node with a tiny fake document, no browser; CI runs every tests/*.mjs.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as VC from "../src/visual-card.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");
const FIX = JSON.parse(read("tests/fixtures/visual-cards-cases.json"));

const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

/* ── A tiny document: enough of the DOM for drawVisual, and nothing that parses markup ── */

class Node {
  constructor(tag, ns) {
    this.tag = tag; this.ns = ns || null; this.attrs = {}; this.kids = []; this.listeners = {};
    this.textContent = ""; this.className = ""; this.dataset = {}; this.disabled = false; this.type = "";
    const cls = new Set();
    this.classList = {
      add: (c) => cls.add(c), remove: (c) => cls.delete(c), contains: (c) => cls.has(c),
      toggle: (c, on) => { if (on) cls.add(c); else cls.delete(c); return on; },
    };
    this._cls = cls;
  }
  setAttribute(k, v) {
    if (k === "style" || /^on/i.test(k) || k === "href" || k === "src") throw new Error(`set ${k}`);
    this.attrs[k] = String(v);
  }
  getAttribute(k) { return this.attrs[k]; }
  append(...kids) { this.kids.push(...kids); }
  replaceChildren(...kids) { this.kids = [...kids]; }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }
  click() { for (const fn of this.listeners.click || []) fn(); }
  set innerHTML(_) { throw new Error("innerHTML was set"); }
  get classes() { return [...this.className.split(" ").filter(Boolean), ...this._cls]; }
  *walk() { yield this; for (const k of this.kids) yield* k.walk(); }
  all(pred) { return [...this.walk()].filter(pred); }
  text() { return [...this.walk()].map((n) => n.textContent).join(" "); }
}
const doc = {
  createElement: (tag) => new Node(tag),
  createElementNS: (ns, tag) => new Node(tag, ns),
};
const byTag = (root, tag) => root.all((n) => n.tag === tag);
const byClass = (root, c) => root.all((n) => n.classes.includes(c) || (n.attrs.class || "").split(" ").includes(c));
const buttonNamed = (root, label) => byTag(root, "button").find((b) => b.textContent === label);

/* ── The contract ─────────────────────────────────────────────────────── */

await check("the menu and its limits are the PC's, word for word", () => {
  assert.deepEqual(JSON.parse(JSON.stringify(VC.MENU)), FIX.menu);
});

await check("the words are the shared words, word for word (the phone holds the same file)", () => {
  assert.deepEqual({ ...VC.WORDS }, FIX.words);
});

await check("every description the PC accepts is drawn exactly as the PC rebuilt it", () => {
  assert.ok(FIX.accepted.length >= 6);
  for (const c of FIX.accepted) {
    assert.deepEqual(VC.checkVisual(c.checked), c.checked, c.name);
    const card = VC.drawVisual(doc, c.checked);
    assert.ok(!card.classList.contains("is-unreadable"), c.name);
    assert.equal(byClass(card, "vc-title")[0].textContent, c.checked.title, c.name);
  }
});

await check("every description the PC refuses is refused here too", () => {
  assert.ok(FIX.refused.length >= 20);
  for (const c of FIX.refused) assert.equal(VC.checkVisual(c.input), null, c.name);
});

await check("the PC's raw input is not drawn before the PC has cleaned it", () => {
  const raw = FIX.accepted.find((c) => c.name.startsWith("text the checker cleans")).input;
  assert.equal(VC.checkVisual(raw), null);
  const fc = FIX.accepted[0].checked;
  for (const bad of ["a\tb", "a  b", " a", "a<b", "a\u200bb", "x".repeat(61), "see www.example"]) {
    assert.equal(VC.checkVisual({ ...fc, title: bad }), null, JSON.stringify(bad));
  }
  assert.notEqual(VC.checkVisual({ ...fc, title: "\u{1F600}".repeat(60) }), null, "60 emoji is 60 characters");
  const flow = FIX.accepted.find((c) => c.checked.type === "flowchart").checked;
  const noShape = { ...flow, nodes: flow.nodes.map(({ shape, ...n }) => n) };
  assert.equal(VC.checkVisual(noShape), null, "the PC always fills a shape in");
});

await check("flowRows and stepLine give the contract's worked answers", () => {
  for (const c of FIX.accepted.filter((x) => x.flow)) {
    assert.deepEqual(VC.flowRows(c.checked), c.flow, c.name);
    for (const [id, line] of Object.entries(c.step_lines)) assert.equal(VC.stepLine(c.checked, id), line, c.name);
  }
});

await check("chartScale and valueWords give the contract's worked answers", () => {
  for (const c of FIX.accepted.filter((x) => x.scale)) {
    assert.deepEqual(VC.chartScale(c.checked), c.scale, c.name);
    c.checked.points.forEach((p, i) =>
      assert.equal(VC.valueWords(p.value, c.checked.unit || ""), c.value_words[i], c.name));
  }
  for (const c of FIX.value_words) assert.equal(VC.valueWords(c.value, c.unit), c.words, JSON.stringify(c));
});

/* ── The drawing ──────────────────────────────────────────────────────── */

await check("flashcards: one card at a time, Turn over shows the back, and the steps stop at the ends", () => {
  const c = FIX.accepted.find((x) => x.checked.type === "flashcards").checked;
  const card = VC.drawVisual(doc, c);
  const face = byClass(card, "vc-face")[0];
  const count = byClass(card, "vc-count")[0];
  assert.equal(face.textContent, c.cards[0].front);
  assert.equal(count.textContent, `Card 1 of ${c.cards.length}`);
  assert.equal(buttonNamed(card, "Previous card").disabled, true);
  buttonNamed(card, "Turn over").click();
  assert.equal(face.textContent, c.cards[0].back);
  assert.equal(byClass(card, "vc-side")[0].textContent, "Back");
  buttonNamed(card, "Next card").click();
  assert.equal(face.textContent, c.cards[1].front, "a new card starts on its front");
  for (let i = 0; i < 10; i += 1) buttonNamed(card, "Next card").click();
  assert.equal(count.textContent, `Card ${c.cards.length} of ${c.cards.length}`);
  assert.equal(buttonNamed(card, "Next card").disabled, true);
});

await check("a chart: one bar per point, a tap says its value, the table and the model line", () => {
  const c = FIX.accepted.find((x) => x.name === "bar chart");
  const card = VC.drawVisual(doc, c.checked);
  const bars = byClass(card, "vc-bar");
  assert.equal(bars.length, c.checked.points.length);
  const svg = byTag(card, "svg")[0];
  assert.equal(svg.attrs["aria-hidden"], "true");
  byClass(card, "vc-mark")[1].click();
  assert.equal(byClass(card, "vc-value")[0].textContent, `${c.checked.points[1].label}: ${c.value_words[1]}`);
  const cells = byTag(card, "td").map((n) => n.textContent);
  assert.deepEqual(cells, c.value_words);
  assert.equal(byTag(card, "caption")[0].textContent, FIX.words.table_caption);
  assert.match(card.text(), /came from the model's answer/);
  const own = VC.drawVisual(doc, c.checked, { source: "data" });
  assert.doesNotMatch(own.text(), /came from the model's answer/, "the owner's own data is not called the model's");
});

await check("a bar below zero grows down from the zero line, never past the picture", () => {
  const c = FIX.accepted.find((x) => x.name.startsWith("line chart")).checked;
  const g = VC.chartGeometry({ ...c, kind: "bar" });
  const neg = g.marks[0];
  assert.ok(Math.abs(neg.by - g.zero) < 1e-9, "the negative bar starts at the zero line");
  for (const m of g.marks) {
    assert.ok(m.by >= 0 && m.by + m.bh <= g.height, `bar ${m.i} inside the picture`);
    assert.ok(m.x >= 0 && m.x + m.w <= g.width, `bar ${m.i} inside the width`);
  }
  const line = VC.drawVisual(doc, c);
  assert.equal(byClass(line, "vc-dot").length, c.points.length);
  assert.equal(byClass(line, "vc-line").length, 1);
});

await check("a flowchart: Next step walks the shared order and the list says every step", () => {
  const c = FIX.accepted.find((x) => x.name === "flowchart with a loop back");
  const card = VC.drawVisual(doc, c.checked);
  const step = byClass(card, "vc-step")[0];
  assert.equal(step.textContent, c.step_lines[c.flow.order[0]]);
  for (const id of c.flow.order.slice(1)) {
    buttonNamed(card, "Next step").click();
    assert.equal(step.textContent, c.step_lines[id]);
  }
  assert.equal(buttonNamed(card, "Next step").disabled, true);
  const current = byClass(card, "vc-node").filter((n) => n.classList.contains("is-current"));
  assert.equal(current.length, 1, "exactly one step is the current one");
  assert.deepEqual(byTag(card, "li").map((n) => n.textContent), c.flow.order.map((id) => c.step_lines[id]));
  assert.equal(byClass(card, "vc-arrow").length, c.checked.edges.length);
  assert.equal(byClass(card, "vc-arrow").filter((n) => n.attrs.class.includes("is-back")).length, 1,
    "the one arrow back up goes round the side");
});

await check("a checklist and a plan: a box per item, and the count follows the ticks", () => {
  for (const type of ["checklist", "plan"]) {
    const c = FIX.accepted.find((x) => x.checked.type === type).checked;
    const card = VC.drawVisual(doc, c);
    const boxes = byTag(card, "input");
    assert.equal(boxes.length, c.items.length, type);
    assert.ok(boxes.every((b) => b.type === "checkbox" && !b.checked), "nothing arrives ticked");
    const count = byClass(card, "vc-count")[0];
    assert.equal(count.textContent, `0 of ${c.items.length} done`);
    boxes[0].checked = true;
    for (const fn of boxes[0].listeners.change) fn();
    assert.equal(count.textContent, `1 of ${c.items.length} done`);
    assert.deepEqual(byClass(card, "vc-item-text").map((n) => n.textContent), c.items.map((i) => i.text));
    assert.deepEqual(byClass(card, "vc-when").map((n) => n.textContent),
      c.items.filter((i) => i.when).map((i) => i.when));
    assert.match(card.text(), /are not saved/);
  }
});

await check("quizLine gives the contract's worked answer for every possible tap", () => {
  const quizzes = FIX.accepted.filter((x) => x.quiz_lines);
  assert.ok(quizzes.length >= 2);
  for (const c of quizzes) {
    c.checked.questions.forEach((q, i) =>
      q.choices.forEach((_, j) => assert.equal(VC.quizLine(q, j), c.quiz_lines[i][j], `${c.name} ${i}/${j}`)));
  }
});

await check("quiz: one question at a time, a tap is marked in words, and the score adds up", () => {
  const c = FIX.accepted.find((x) => x.checked.type === "quiz" && x.checked.questions.length > 1);
  const q = c.checked.questions;
  const card = VC.drawVisual(doc, c.checked);
  const count = byClass(card, "vc-count")[0];
  const said = byClass(card, "vc-step")[0];
  const choices = () => byTag(byClass(card, "vc-choices")[0], "button");
  assert.equal(count.textContent, `Question 1 of ${q.length}`);
  assert.equal(byClass(card, "vc-face")[0].textContent, q[0].question);
  assert.ok(buttonNamed(card, "Next question").disabled, "no moving on before a tap");
  assert.equal(said.textContent, "");
  // A wrong tap on the first question.
  const wrong = q[0].answer === 0 ? 1 : 0;
  choices()[wrong].click();
  assert.equal(said.textContent, c.quiz_lines[0][wrong]);
  assert.equal(choices()[wrong].textContent, `${q[0].choices[wrong]} (${FIX.words.your_answer})`);
  assert.equal(choices()[q[0].answer].textContent, `${q[0].choices[q[0].answer]} (${FIX.words.right_answer})`);
  assert.ok(choices().every((b) => b.disabled), "one tap per question");
  choices()[q[0].answer].click();
  assert.equal(said.textContent, c.quiz_lines[0][wrong], "a second tap changes nothing");
  // Right on every other question.
  for (let i = 1; i < q.length; i += 1) {
    buttonNamed(card, "Next question").click();
    assert.equal(count.textContent, `Question ${i + 1} of ${q.length}`);
    assert.equal(said.textContent, "", "a new question starts unanswered");
    choices()[q[i].answer].click();
    assert.equal(said.textContent, c.quiz_lines[i][q[i].answer]);
    assert.equal(choices()[q[i].answer].textContent,
      `${q[i].choices[q[i].answer]} (${FIX.words.your_answer}, ${FIX.words.right_answer})`);
  }
  buttonNamed(card, FIX.words.see_score).click();
  assert.equal(byClass(card, "vc-value")[0].textContent, `You got ${q.length - 1} of ${q.length} right.`);
  assert.ok(card.text().includes(FIX.words.not_saved));
  buttonNamed(card, "Try again").click();
  assert.equal(count.textContent, `Question 1 of ${q.length}`);
  assert.equal(said.textContent, "");
  choices()[q[0].answer].click();
  for (let i = 1; i < q.length; i += 1) {
    buttonNamed(card, "Next question").click();
    choices()[q[i].answer].click();
  }
  buttonNamed(card, FIX.words.see_score).click();
  assert.equal(byClass(card, "vc-value")[0].textContent, `You got ${q.length} of ${q.length} right.`,
    "Try again starts the score from nothing");
});

await check("quiz: the answer is a whole number inside the choices, and an explanation is never empty", () => {
  const q0 = { question: "q", choices: ["a", "b"], answer: 0 };
  const quiz = (q) => ({ type: "quiz", title: "T", questions: [q] });
  assert.ok(VC.checkVisual(quiz(q0)));
  assert.ok(VC.checkVisual(quiz({ ...q0, explain: "because" })));
  for (const bad of [{ ...q0, answer: 2 }, { ...q0, answer: -1 }, { ...q0, answer: 0.5 }, { ...q0, answer: "0" },
    { ...q0, answer: true }, { ...q0, answer: null }, { ...q0, explain: "" }, { ...q0, choices: ["a", "A"] },
    { ...q0, choices: ["a", 1] }]) {
    assert.equal(VC.checkVisual(quiz(bad)), null, JSON.stringify(bad));
  }
});

await check("steps: one step at a time with its detail, and all the steps in one list", () => {
  const c = FIX.accepted.find((x) => x.checked.type === "steps" && x.checked.steps.some((s) => s.detail));
  const steps = c.checked.steps;
  const card = VC.drawVisual(doc, c.checked);
  const count = byClass(card, "vc-count")[0];
  const line = byClass(card, "vc-step")[0];
  const detail = byClass(card, "vc-detail")[0];
  assert.equal(count.textContent, `Step 1 of ${steps.length}`);
  assert.equal(line.textContent, steps[0].text);
  assert.ok(buttonNamed(card, "Previous step").disabled);
  steps.forEach((s, i) => {
    if (i > 0) buttonNamed(card, "Next step").click();
    assert.equal(line.textContent, s.text);
    assert.equal(detail.textContent, s.detail || "");
    assert.equal(detail.hidden, !s.detail);
  });
  assert.ok(buttonNamed(card, "Next step").disabled, "the steps stop at the end");
  assert.deepEqual(byTag(card, "li").map((n) => n.textContent),
    steps.map((s) => (s.detail ? `${s.text}. ${s.detail}` : s.text)));
  assert.equal(VC.checkVisual({ ...c.checked, steps: [{ text: "a" }, { text: "b", detail: "" }] }), null);
});

await check("every flowchart box sits inside the picture and no two overlap", () => {
  for (const c of FIX.accepted.filter((x) => x.flow)) {
    const g = VC.flowGeometry(c.checked);
    for (const b of g.boxes) assert.ok(b.x >= 0 && b.x + b.w <= g.width && b.y + b.h <= g.height, c.name);
    for (const a of g.boxes) for (const b of g.boxes) {
      if (a === b) continue;
      const apart = a.x + a.w <= b.x || b.x + b.w <= a.x || a.y + a.h <= b.y || b.y + b.h <= a.y;
      assert.ok(apart, `${c.name}: ${a.id} and ${b.id} overlap`);
    }
  }
  const twelve = { type: "flowchart", title: "Wide", edges: [],
    nodes: Array.from({ length: 12 }, (_, i) => ({ id: `n${i + 1}`, text: "a step", shape: "step" })) };
  assert.ok(VC.checkVisual(twelve));
  const g = VC.flowGeometry(twelve);
  assert.equal(new Set(g.boxes.map((b) => b.row)).size, 1, "twelve starts share one row");
  for (const b of g.boxes) assert.ok(b.w > 20, "a box stays wide enough to see");
});

await check("CONTROL: anything off the menu draws only the UNREADABLE line", () => {
  for (const bad of [null, "text", [1], { type: "html" }, FIX.refused[0].input]) {
    const card = VC.drawVisual(doc, bad);
    assert.ok(card.classList.contains("is-unreadable"));
    assert.equal(card.text().trim(), FIX.words.unreadable);
    assert.equal(byTag(card, "svg").length, 0);
  }
});

/* ── The source, read as text ─────────────────────────────────────────── */

await check("the module sets no markup, no inline style, no link and loads nothing", () => {
  const code = read("src/visual-card.js").replace(/\/\*[\s\S]*?\*\//g, "").replace(/^\s*\/\/.*$/gm, "");
  for (const bad of [/innerHTML/, /outerHTML/, /insertAdjacentHTML/, /document\.write/, /\.style\b/,
    /setAttribute\(\s*["'](?:style|href|src|on\w+)/, /\bimport\s*\(/, /\bfetch\s*\(/, /\beval\s*\(/,
    /new Function/, /\bimport\s.+from/]) {
    assert.doesNotMatch(code, bad, String(bad));
  }
});

await check("the stylesheet uses theme tokens only and is checked by check-tokens.py", () => {
  const css = read("src/visual-card.css").replace(/\/\*[\s\S]*?\*\//g, "");
  assert.doesNotMatch(css, /#[0-9a-f]{3,8}\b|rgba?\(|hsla?\(/i);
  assert.match(read("scripts/check-tokens.py"), /"visual-card\.css"/);
});

console.log(fails.length ? `\n${fails.length} failed` : "\nall passed");
process.exit(fails.length ? 1 : 0);
