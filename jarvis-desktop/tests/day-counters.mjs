/**
 * day-counters.mjs - Brain -> Work -> Habits -> "Day counters" (src/day-counters.js).
 *
 *     node tests/day-counters.mjs
 *
 * Plain Node over a tiny fake page. What is checked:
 *   - loading only reads; nothing is written without a click;
 *   - each counter shows its days plainly ("1 day", "30 days to go", "today");
 *   - a new counter sends the name, the kind and the day the form shows;
 *   - a countdown with no day is refused here, before anything is sent;
 *   - Remove asks first, and sends nothing when the answer is no;
 *   - no judging word in the page's own sentences;
 *   - the page, Rust, build list and permissions name the same two commands.
 *
 * NOT proven here: the real bridge, a real PC, or how it looks.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");

const els = {};
class El {
  constructor(tag) { this.tag = tag; this.children = []; this.dataset = {}; this.textContent = ""; this.listeners = {}; this.className = ""; this.value = ""; this.checked = false; this.hidden = false; this.disabled = false; }
  append(...c) { this.children.push(...c); }
  replaceChildren(...c) { this.children = [...c]; }
  addEventListener(n, f) { this.listeners[n] = f; }
  setAttribute() {}
}
for (const id of ["day-counters", "dc-list", "dc-new-form", "dc-mode", "dc-name", "dc-date", "dc-add", "dc-status"]) els[id] = new El("div");
els["dc-mode"].value = "since";
globalThis.document = {
  getElementById: (id) => els[id] || null,
  createElement: (t) => new El(t),
  createTextNode: (t) => ({ textContent: t }),
};
const calls = [];
const answers = {};
globalThis.__TAURI__ = { core: { invoke: async (cmd, args) => {
  calls.push([cmd, args]);
  const a = answers[cmd];
  if (a instanceof Error) throw a;
  return a;
} } };
let confirmAnswer = false;
globalThis.confirm = () => confirmAnswer;

answers.get_day_counters = { ok: true, today: "2026-12-12", counters: [
  { id: "d1", name: "No soda", mode: "since", date: "2026-12-11", days: 1, said: "No soda: 1 day.", milestones: true, runs: [11] },
  { id: "d2", name: "Trip", mode: "until", date: "2027-01-11", days: 30, said: "Trip: 30 days to go.", milestones: true, runs: [] },
], file_unreadable: false, limits: { counters: 50 } };

const D = await import("../src/day-counters.js");
await new Promise((r) => setTimeout(r, 20));
let fails = 0;
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); } catch (e) { fails++; console.log(`FAIL  ${name}\n      ${e.message}`); }
};
const writes = () => calls.filter((c) => c[0] === "day_counters_change");
const text = (el) => [el.textContent, ...(el.children || []).map(text)].join(" ");

await check("loading only reads", () => {
  assert.deepEqual(writes(), []);
  assert.equal(els["dc-list"].children.length, 2);
  assert.match(text(els["dc-list"]), /1 day since 2026-12-11/);
  assert.match(text(els["dc-list"]), /30 days to go/);
  assert.match(text(els["dc-list"]), /Earlier runs: 11 days/);
});
await check("the headline words", () => {
  assert.deepEqual(D.headline({ mode: "until", days: 0, date: "2026-12-12" }), ["today", "2026-12-12"]);
  assert.deepEqual(D.headline({ mode: "until", days: -3, date: "2026-12-09" }), ["3 days ago", "2026-12-09"]);
  assert.deepEqual(D.headline({ mode: "since", days: -2, date: "2026-12-14" }), ["starts in 2 days", "on 2026-12-14"]);
});
await check("a new counter sends what the form shows", async () => {
  answers.day_counters_change = { ok: true, said: "Started. Walks: 0 days." };
  els["dc-name"].value = " Walks ";
  els["dc-mode"].value = "since";
  els["dc-date"].value = "";
  await D.add();
  assert.deepEqual(writes()[0][1], { action: "create", body: { name: "Walks", mode: "since", milestones: true } });
  assert.equal(els["dc-name"].value, "");
  assert.match(els["dc-status"].textContent, /Started/);
});
await check("a countdown with no day is refused before anything is sent", async () => {
  calls.length = 0;
  els["dc-name"].value = "Trip";
  els["dc-mode"].value = "until";
  els["dc-date"].value = "";
  await D.add();
  assert.deepEqual(writes(), []);
  assert.match(els["dc-status"].textContent, /needs the day/);
});
await check("Remove asks first", async () => {
  calls.length = 0;
  const block = els["dc-list"].children[0];
  const row = block.children[3];
  const remove = row.children.find((c) => c.textContent === "Remove");
  confirmAnswer = false;
  remove.listeners.click();
  await new Promise((r) => setTimeout(r, 10));
  assert.deepEqual(writes(), [], "no is no");
  confirmAnswer = true;
  answers.day_counters_change = { ok: true, said: "Removed." };
  remove.listeners.click();
  await new Promise((r) => setTimeout(r, 10));
  assert.deepEqual(writes()[0][1], { action: "remove", body: { id: "d1" } });
});
await check("no judging word in the page's own sentences", () => {
  const src = read("src/day-counters.js").toLowerCase();
  for (const bad of ["streak", "great job", "well done", "you failed", "keep it up"]) assert.ok(!src.includes(bad), bad);
});
await check("the page, Rust, build list and permissions agree", () => {
  const rs = read("src-tauri/src/day_counters.rs");
  for (const c of ["get_day_counters", "day_counters_change"]) {
    assert.ok(rs.includes(`pub async fn ${c}`), c);
    assert.ok(read("src-tauri/build.rs").includes(`"${c}"`), `build.rs ${c}`);
    assert.ok(read("src-tauri/src/lib.rs").includes(`day_counters::${c}`), `lib.rs ${c}`);
    assert.ok(read(`src-tauri/permissions/autogenerated/${c}.toml`).includes(c));
    assert.ok(read("src-tauri/permissions/surfaces.toml").includes(`allow-${c.replaceAll("_", "-")}`), `surfaces ${c}`);
  }
  const html = read("src/brain.html");
  for (const id of ["day-counters", "dc-list", "dc-new-form", "dc-status"]) assert.ok(html.includes(`id="${id}"`), id);
  // Loaded by brain.js, not a script tag of its own: galaxy-panel.mjs keeps brain.html to one script src.
  assert.ok(!html.includes('src="day-counters.js"'), "brain.html gained a script src");
  assert.ok(read("src/brain.js").includes('import "./day-counters.js";'), "brain.js imports day-counters.js");
  assert.doesNotMatch(read("src/day-counters.js"), /localStorage/);
});
if (fails) { console.log(`${fails} failed`); process.exit(1); }
console.log("all passed");
