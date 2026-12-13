/**
 * task-board.mjs - Brain -> Work -> "Tasks board" (src/task-board.js).
 *
 *     node tests/task-board.mjs
 *
 * Plain Node over a tiny fake page. What is checked:
 *   - loading only reads; nothing is closed without a tap;
 *   - the four columns and their items are painted from the PC's own answer,
 *     and only an item the PC marks closable gets a Close button;
 *   - Close sends exactly {id} for that one item and repaints from the PC;
 *   - a refusal shows plain words; a PC without the route says so;
 *   - the page, the Rust commands, the build list, the permissions and the
 *     Brain window's capability agree, and the route is /api/task-board.
 *
 * NOT proven here: the real bridge, a real PC, or how it looks (field-test row).
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");

const els = {};
class El {
  constructor(tag) { this.tag = tag; this.children = []; this.dataset = {}; this.textContent = ""; this.listeners = {}; this.className = ""; this.disabled = false; }
  append(...c) { this.children.push(...c); }
  replaceChildren(...c) { this.children = [...c]; }
  addEventListener(n, f) { this.listeners[n] = f; }
  setAttribute() {}
}
for (const id of ["tb-columns", "tb-status"]) els[id] = new El("div");
globalThis.document = { hidden: false, getElementById: (id) => els[id] || null, createElement: (t) => new El(t), addEventListener() {} };
globalThis.window = globalThis;
const calls = [];
const answers = {};
globalThis.__TAURI__ = { core: { invoke: async (cmd, args) => {
  calls.push([cmd, args]);
  const a = answers[cmd];
  if (a instanceof Error) throw a;
  return a;
} }, event: { listen: async () => () => {} } };

const item = (id, column, over = {}) => ({ id, column, what: "A job with several steps",
  state_words: column === "done" ? "Finished" : "Running", where: "The job list",
  can_close: column === "done" || column === "stopped", ...over });
const board = (done = [item("plan:t1", "done")]) => ({ total: 2, unread: [], columns: [
  { key: "working", title: "Working", count: 1, items: [item("job:j1", "working", { what: "A background job", percent: 40 })] },
  { key: "ready", title: "Ready for you", count: 0, items: [] },
  { key: "stopped", title: "Stopped", count: 0, items: [] },
  { key: "done", title: "Done", count: done.length, items: done },
] });
answers.get_task_board = { ok: true, task_board: board() };

const T = await import("../src/task-board.js");
let fails = 0;
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); } catch (e) { fails++; console.log(`FAIL  ${name}\n      ${e.message}`); }
};
const sent = (cmd) => calls.filter((c) => c[0] === cmd);
await new Promise((r) => setTimeout(r, 20));
const col = (key) => els["tb-columns"].children.find((c) => c.dataset.column === key);
const button = (row) => row.children.find((c) => c.tag === "button");

await check("loading only reads: nothing is closed without a tap", () => {
  assert.ok(sent("get_task_board").length >= 1);
  assert.equal(sent("close_task_board_item").length, 0);
});
await check("four columns are painted from the PC's answer, in its words", () => {
  assert.deepEqual(els["tb-columns"].children.map((c) => c.dataset.column), ["working", "ready", "stopped", "done"]);
  assert.equal(col("ready").children[0].textContent, "Ready for you (0)");
  assert.equal(col("ready").children[1].textContent, "Nothing here.");
  const working = col("working").children[1];
  assert.equal(working.children[0].children[0].textContent, "A background job");
  assert.match(working.children[0].children[1].textContent, /Running · 40% · in The job list/);
});
await check("only a closable item gets a Close button", () => {
  assert.equal(button(col("working").children[1]), undefined);
  assert.equal(button(col("done").children[1]).textContent, "Close");
});
await check("Close sends one id and repaints from the PC", async () => {
  answers.close_task_board_item = { ok: true, message: "Closed. It is off the board; nothing was cancelled or undone.", task_board: board([]) };
  await button(col("done").children[1]).listeners.click();
  await new Promise((r) => setTimeout(r, 5));
  assert.deepEqual(sent("close_task_board_item").at(-1)[1], { id: "plan:t1" });
  assert.equal(col("done").children[1].textContent, "Nothing here.");
  assert.match(els["tb-status"].textContent, /nothing was cancelled/);
});
await check("a refusal shows plain words", async () => {
  answers.get_task_board = { ok: true, task_board: board() };
  await T.load();
  answers.close_task_board_item = new Error("That one is still going, so it cannot be closed.");
  await T.closeItem("plan:t1");
  assert.match(els["tb-status"].textContent, /still going/);
  assert.equal(els["tb-status"].dataset.mood, "bad");
  assert.match(T.problemWords(new Error("undefined {x}")), /Try again/);
});
await check("a list the PC could not read is named", async () => {
  answers.get_task_board = { ok: true, task_board: { ...board(), unread: ["Background jobs"] } };
  await T.load();
  assert.match(els["tb-status"].textContent, /Could not read: Background jobs/);
});
await check("a PC without the route says so", async () => {
  answers.get_task_board = { available: false, why: "Your PC's Atlas has no Tasks board yet." };
  await T.load();
  assert.match(els["tb-status"].textContent, /no Tasks board yet/);
});
await check("the page, Rust, build list, permissions and Brain capability agree", () => {
  const rs = read("src-tauri/src/task_board.rs");
  assert.match(rs, /"\/api\/task-board"/);
  for (const c of ["get_task_board", "close_task_board_item"]) {
    assert.ok(rs.includes(`pub async fn ${c}`), c);
    assert.ok(read("src-tauri/build.rs").includes(`"${c}"`), `build.rs ${c}`);
    assert.ok(read("src-tauri/src/lib.rs").includes(`task_board::${c}`), `lib.rs ${c}`);
    assert.ok(read(`src-tauri/permissions/autogenerated/${c}.toml`).includes(c));
    assert.ok(read("src-tauri/permissions/surfaces.toml").includes(`allow-${c.replaceAll("_", "-")}`), `surfaces ${c}`);
  }
  assert.ok(read("src-tauri/capabilities/brain.json").includes('"brain-task-board"'));
  const html = read("src/brain.html");
  for (const id of ["task-board", "tb-columns", "tb-status"]) assert.ok(html.includes(`id="${id}"`), id);
  assert.ok(html.includes('src="task-board.js"'));
});
await check("nothing in the page keeps its own copy or closes on its own", () => {
  const src = read("src/task-board.js");
  assert.doesNotMatch(src, /localStorage/);
  assert.equal((src.match(/closeItem\(/g) || []).length, 2, "defined once, called only from the button");
});
if (fails) { console.log(`${fails} failed`); process.exit(1); }
console.log("all passed");
