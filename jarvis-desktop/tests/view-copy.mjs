/**
 * "Make a view copy" on the PC (src/view-copy.js, brain.js, src-tauri/src/view_copy.rs;
 * backend/jarvis_view_copy.py holds the rules and test_view_copy.py proves them).
 *
 * What must hold here:
 * - nothing is ticked until the person ticks it, and there is no "select all";
 * - a locked row has no tick and none of its words;
 * - what is sent is only the verb, the name, the one source and its ticks;
 * - the passphrase is shown once and goes when "I have them" is pressed;
 * - words reach the screen as text only;
 * - only the Brain window holds the two commands.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { VIEW_COPY, bodyOf, mountViewCopy, paintRows, read, rowsOf } from "../src/view-copy.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const file = (p) => readFileSync(join(HERE, "..", p), "utf8");

const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

/* A page small enough to draw into. */
function node(tag) {
  return {
    tag, children: [], textContent: "", className: "", value: "", hidden: false, checked: false, handlers: {},
    append(...c) { this.children.push(...c); },
    appendChild(c) { this.children.push(c); return c; },
    replaceChildren(...c) { this.children = c; },
    setAttribute() {},
    addEventListener(event, fn) { this.handlers[event] = fn; },
  };
}
const doc = { createElement: node };
const all = (n) => [n, ...n.children.flatMap(all)];
const texts = (n) => all(n).map((x) => x.textContent).filter(Boolean);
const find = (n, tag, text) => all(n).find((x) => x.tag === tag && (text === undefined || x.textContent === text));
const tick = () => new Promise((r) => setTimeout(r, 0));

const CHAT = { ok: true, lines: [
  { n: 0, who: "You", text: "tomatoes", locked: "", warnings: [] },
  { n: 1, who: "Atlas", text: "SECRET", locked: "This answer used a tool.", warnings: [] },
] };

await check("a locked row has no tick and none of its words; nothing starts ticked", () => {
  const host = node("div");
  const picks = new Set();
  paintRows(host, rowsOf("chat", CHAT), picks, doc);
  const boxes = all(host).filter((x) => x.tag === "input");
  assert.equal(boxes.length, 1);
  assert.equal(boxes[0].checked, false);
  assert.equal(picks.size, 0);
  assert.ok(!texts(host).includes("SECRET"));
  assert.ok(texts(host).some((t) => t.includes("not allowed in a copy")));
  boxes[0].checked = true;
  boxes[0].handlers.change();
  assert.deepEqual([...picks], [0]);
});

await check("what is sent: the verb, the name, one source and its ticks", () => {
  const picks = new Set([0]);
  assert.deepEqual(bodyOf("make", { kind: "chat", id: "c", forName: " Sam ", picks, toThem: true, agreed: true }),
    { do: "make", for: "Sam", kind: "chat", id: "c", picks: [0] });
  assert.equal(bodyOf("preview", { kind: "person", id: "p", forName: "Sam", picks, agreed: true }).agreed, true);
  assert.equal(bodyOf("make", { kind: "person", id: "p", forName: "Rosa", picks, toThem: true }).to_them, true);
});

await check("a refusal is said in the PC's own words", () => {
  assert.throws(() => read({ status: 409, body: { ok: false, said: "Tick something." } }), /Tick something/);
});

await check("from choosing to the six words, shown once", async () => {
  const sent = [];
  let results = 0;
  const invoke = async (command, args) => {
    sent.push([command, args]);
    if (command === "view_copy_do") return { body: { ok: true, said: "Look for the card." } };
    const what = args.query.what;
    if (what === "home") return { body: { ok: true, chats: [{ id: "c-1", title: "Garden" }], people: [], copies: [], notes: [] } };
    if (what === "chat") return { body: CHAT };
    results += 1;
    return { body: { ok: true, busy: results < 2, said: "Made it.", passphrase: "one two three four five six", folder: "F" } };
  };
  const host = node("div");
  mountViewCopy(host, { invoke, toast: (m) => assert.fail(m), showing: () => true, wait: async () => {} }, doc);
  assert.equal(sent.length, 0, "nothing is read until asked");
  find(host, "button", VIEW_COPY.open).handlers.click();
  await tick();
  const select = find(host, "select");
  select.value = "chat:c-1";
  select.handlers.change();
  await tick();
  const boxes = all(host).filter((x) => x.tag === "input" && x.type === "checkbox");
  boxes[0].checked = true;
  boxes[0].handlers.change();
  find(host, "button", VIEW_COPY.make).handlers.click();
  await tick();
  await tick();
  assert.ok(texts(host).includes("one two three four five six"));
  assert.deepEqual(sent.find((s) => s[0] === "view_copy_do")[1].body.picks, [0]);
  find(host, "button", VIEW_COPY.done).handlers.click();
  assert.ok(!texts(host).includes("one two three four five six"));
});

await check("words are only ever drawn as text, and there is no select all", () => {
  const src = file("src/view-copy.js");
  assert.ok(!/innerHTML|insertAdjacentHTML|outerHTML/.test(src));
  assert.ok(!/localStorage|sessionStorage|console\./.test(src));
  assert.ok(!Object.values(VIEW_COPY).some((v) => /(select|tick) all/i.test(String(v))));
});

await check("the card is on History, and only the Brain holds the commands", () => {
  assert.ok(file("src/brain.html").includes('<div id="view-copy"></div>'));
  assert.ok(file("src/brain.js").includes("mountViewCopy("));
  assert.ok(JSON.parse(file("src-tauri/capabilities/brain.json")).permissions.includes("view-copy"));
  for (const other of ["hud", "widget", "stories"]) {
    let text = "";
    try { text = file(`src-tauri/capabilities/${other}.json`); } catch { continue; }
    assert.ok(!text.includes('"view-copy"'), other);
  }
});

if (fails.length) { console.log(`\n${fails.length} failed`); process.exit(1); }
console.log("\nall passed");
