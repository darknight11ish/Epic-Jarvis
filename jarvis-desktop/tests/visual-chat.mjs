/**
 * Picture cards in chat on the desktop (2026-12-26; src/visual-chat.js; JARVIS-API.md
 * section 269): the stream's mark, the fetch, the drawing, the "Save as" row, and
 * the bar's wiring.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import * as C from "../src/visual-chat.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8").replace(/\r\n/g, "\n");
const FIX = JSON.parse(read("tests/fixtures/visual-cards-cases.json"));
const ID = "0123456789abcdef0123456789abcdef";

const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

class Node {
  constructor(tag) {
    this.tag = tag; this.kids = []; this.listeners = {}; this.attrs = {}; this.textContent = "";
    this.className = ""; this.dataset = {}; this.disabled = false; this.hidden = false;
    this.classList = { add() {}, remove() {}, toggle() {}, contains: () => false };
  }
  get ownerDocument() { return doc; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  append(...kids) { this.kids.push(...kids); }
  replaceChildren(...kids) { this.kids = [...kids]; }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }
  async click() { for (const fn of this.listeners.click || []) await fn(); }
  set innerHTML(_) { throw new Error("innerHTML was set"); }
  *walk() { yield this; for (const k of this.kids) yield* k.walk(); }
  text() { return [...this.walk()].map((n) => n.textContent).join(" "); }
  buttons() { return [...this.walk()].filter((n) => n.tag === "button"); }
}
const doc = { createElement: (t) => new Node(t), createElementNS: (_ns, t) => new Node(t) };
const tick = () => new Promise((r) => setTimeout(r, 0));
const chart = FIX.accepted.find((c) => c.checked.type === "chart").checked;

function mounted(answers) {
  const calls = [];
  const said = [];
  const box = new Node("section");
  box.hidden = true;
  const view = C.mountVisualCard(box, {
    doc,
    announce: (t) => said.push(t),
    invoke: async (command, args) => {
      calls.push([command, args]);
      const a = answers[command];
      if (a instanceof Error) throw a;
      return typeof a === "function" ? a(args) : a;
    },
  });
  return { box, view, calls, said };
}

await check("the stream's mark and a whole body name the card, and nothing else does", () => {
  assert.equal(C.visualIdFromLine(`: jarvis-visual ${ID}`), ID);
  assert.equal(C.visualIdFromLine(`: jarvis-table ${ID}`), null);
  assert.equal(C.visualIdFromLine(`: jarvis-visual ${ID}&x=1`), null);
  assert.equal(C.visualIdFromBody({ jarvis_visual: ID }), ID);
  assert.equal(C.visualIdFromBody({ jarvis_visual: "../x" }), null);
  assert.equal(C.visualIdFromBody({}), null);
});

await check("an announced card is fetched, drawn and offered in the PC's formats", async () => {
  const m = mounted({ chat_visual: { visual: chart, formats: ["text", "page", "exe"] } });
  await m.view.arrived(ID);
  assert.deepEqual(m.calls, [["chat_visual", { id: ID }]]);
  assert.equal(m.box.hidden, false);
  assert.ok(m.box.text().includes(chart.title));
  const save = m.box.buttons().map((b) => b.textContent)
    .filter((t) => Object.values(C.WORDS).includes(t));
  assert.deepEqual(save, [C.WORDS.page, C.WORDS.text]);
  assert.deepEqual(m.said, [`${chart.title}. Card shown.`]);
});

await check("Save sends the card shown and says where it went", async () => {
  const m = mounted({
    chat_visual: { visual: chart, formats: ["page"] },
    save_visual: { saved: "C:\\Users\\me\\Sleep.html" },
  });
  await m.view.arrived(ID);
  await m.box.buttons().find((b) => b.textContent === C.WORDS.page).click();
  await tick();
  assert.deepEqual(m.calls[1], ["save_visual", { visual: chart, format: "page" }]);
  assert.ok(m.box.text().includes("Saved to C:\\Users\\me\\Sleep.html"));
});

await check("a cancelled save says nothing; a failed one says why", async () => {
  const m = mounted({ chat_visual: { visual: chart, formats: ["page"] }, save_visual: { cancelled: true } });
  await m.view.arrived(ID);
  const b = m.box.buttons().find((x) => x.textContent === C.WORDS.page);
  await b.click();
  await tick();
  assert.ok(!m.box.text().includes("Saved to"));
  assert.equal(b.disabled, false);
  const f = mounted({ chat_visual: { visual: chart, formats: ["page"] }, save_visual: new Error("Show the private lists first.") });
  await f.view.arrived(ID);
  await f.box.buttons().find((x) => x.textContent === C.WORDS.page).click();
  await tick();
  assert.ok(f.box.text().includes("Show the private lists first."));
});

await check("a gone card says so; a card that fails the check has nothing to save", async () => {
  const gone = mounted({ chat_visual: { gone: true, message: "No longer kept." } });
  await gone.view.arrived(ID);
  assert.ok(gone.box.text().includes("No longer kept."));
  const bad = mounted({ chat_visual: { visual: { ...chart, extra: 1 }, formats: ["page"] } });
  await bad.view.arrived(ID);
  assert.ok(!bad.box.buttons().some((b) => b.textContent === C.WORDS.page));
});

await check("a new question drops the card, even one still on its way", async () => {
  let done;
  const m = mounted({ chat_visual: () => new Promise((r) => { done = r; }) });
  const waiting = m.view.arrived(ID);
  m.view.clear();
  done({ visual: chart, formats: ["page"] });
  await waiting;
  assert.equal(m.box.kids.length, 0);
  assert.equal(m.box.hidden, true);
});

await check("the bar is wired: the mark, the body, clearing, the box and its two commands", () => {
  const main = read("src/main.js");
  for (const part of ["visualIdFromLine(line)", "visualIdFromBody(chunk)", "visualView.clear()",
    'mountVisualCard(dom.visualCard']) assert.ok(main.includes(part), part);
  assert.match(read("src/index.html"), /<section class="visual-host" id="visual-card" hidden><\/section>/);
  assert.match(read("src/index.html"), /href="visual-card\.css"/);
  const surfaces = read("src-tauri/permissions/surfaces.toml");
  const set = surfaces.slice(surfaces.indexOf('identifier = "chat-visual"'));
  for (const c of ["allow-chat-visual", "allow-save-visual"]) assert.ok(set.slice(0, 400).includes(c), c);
  assert.ok(JSON.parse(read("src-tauri/capabilities/quickbar.json")).permissions.includes("chat-visual"));
});

console.log(fails.length ? `\n${fails.length} failed` : "\nall passed");
process.exit(fails.length ? 1 : 0);
