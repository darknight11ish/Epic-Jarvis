/**
 * lock-settings.mjs - Settings -> "Lock private files" (src/lock-settings.js).
 *
 *     node tests/lock-settings.mjs
 *
 * Plain Node over a tiny fake page. What is checked:
 *   - one row per file the PC lists, with ITS words; a locked file offers "Unlock",
 *     a plain one "Lock", and a button the PC says cannot act is disabled;
 *   - a tap sends exactly {file, change} to request_lock_change and nothing else,
 *     and says "waiting" - it never paints a file as locked because of a click;
 *   - nothing is sent without a tap (loading the page only reads);
 *   - a PC without the route says so, a refusal shows plain words;
 *   - the page, the Rust commands, the build list and the permissions all name
 *     the same two commands, and the route is /api/lock.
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
  constructor(tag) { this.tag = tag; this.children = []; this.dataset = {}; this.textContent = ""; this.listeners = {}; this.className = ""; }
  append(...c) { this.children.push(...c); }
  replaceChildren(...c) { this.children = [...c]; }
  addEventListener(n, f) { this.listeners[n] = f; }
  setAttribute() {}
  walk(out = []) { out.push(this); this.children.forEach((c) => c.walk(out)); return out; }
}
for (const id of ["lf-rows", "lf-status", "lf-notes"]) els[id] = new El("div");
globalThis.document = { hidden: false, getElementById: (id) => els[id] || null, createElement: (t) => new El(t), addEventListener() {} };
globalThis.window = globalThis;
const calls = [];
let answers = {};
globalThis.__TAURI__ = { core: { invoke: async (cmd, args) => {
  calls.push([cmd, args]);
  const a = answers[cmd];
  if (a instanceof Error) throw a;
  return a;
} }, event: { listen: async () => () => {} } };

const file = (over = {}) => ({ id: "memory", title: "Memory", state: "plain", locked: false,
  said: "Not locked.", can_lock: true, can_unlock: false, ...over });
const view = (files) => ({ ok: true, library: true, files });
answers.get_lock_settings = view([
  file(),
  file({ id: "mood", title: "Mood log", state: "locked", locked: true, said: "Locked.", can_lock: false, can_unlock: true }),
  file({ id: "receipts", title: "Receipts", state: "missing", said: "No file yet.", can_lock: false }),
]);

const L = await import("../src/lock-settings.js");
let fails = 0;
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); } catch (e) { fails++; console.log(`FAIL  ${name}\n      ${e.message}`); }
};
const buttons = () => els["lf-rows"].children.map((r) => r.children[2]);
const texts = () => els["lf-rows"].children.map((r) => r.children.map((c) => c.textContent).join(" | "));
await new Promise((r) => setTimeout(r, 20));

await check("loading only reads: nothing is requested without a tap", () => {
  assert.deepEqual(calls.map((c) => c[0]).filter((c) => c !== "get_lock_settings"), []);
});
await check("one row per file, with the PC's own words and the right button", () => {
  assert.equal(els["lf-rows"].children.length, 3);
  assert.match(texts()[0], /Memory .* Not locked/);
  assert.equal(buttons()[0].textContent, "Lock…");
  assert.equal(buttons()[1].textContent, "Unlock…");
  assert.equal(buttons()[0].disabled, false);
  assert.equal(buttons()[2].disabled, true, "a file that does not exist cannot be locked");
  assert.match(texts()[2], /Not created yet/);
});
await check("a tap sends exactly {file, change} and never paints 'locked'", async () => {
  answers.request_lock_change = { ok: true, waiting: true, message: "Waiting for your approval. Nothing changes unless you say yes.",
    view: view([file({ said: "Waiting for your yes on the card (lock).", can_lock: false }), file({ id: "mood", locked: true, state: "locked", can_unlock: true })]) };
  await L.ask("memory", "lock");
  const sent = calls.filter((c) => c[0] === "request_lock_change");
  assert.equal(sent.length, 1);
  assert.deepEqual(sent[0][1], { file: "memory", change: "lock" });
  assert.match(els["lf-status"].textContent, /Waiting for your approval/);
  assert.doesNotMatch(texts()[0], /\| Locked\b/);
  assert.equal(buttons()[0].disabled, true, "no second tap while a card waits");
});
await check("a refusal shows plain words and the row stays as the PC had it", async () => {
  answers.request_lock_change = new Error("The lock library is not installed on this PC.");
  await L.ask("memory", "lock");
  assert.match(els["lf-status"].textContent, /lock library/);
  assert.equal(els["lf-status"].dataset.mood, "bad");
});
await check("the PC's notes are drawn as they came, and a PC without them draws none", () => {
  const drawn = () => els["lf-notes"].children.map((c) => c.textContent);
  L.paint({ ...view([file()]), notes: ["Make a backup first.", "", 7, "Drive encryption is off."] });
  assert.deepEqual(drawn(), ["Make a backup first.", "Drive encryption is off."]);
  L.paint(view([file()]));
  assert.deepEqual(drawn(), []);
});
await check("jargon in an error is replaced by a plain sentence", async () => {
  assert.match(L.problemWords(new Error("undefined {x}")), /Try again/);
});
await check("a PC without the route says so", async () => {
  answers.get_lock_settings = { available: false, why: "Your PC's Atlas has no file lock yet." };
  await L.load();
  assert.match(els["lf-status"].textContent, /no file lock yet/);
  assert.equal(els["lf-rows"].children.length, 0);
});
await check("the page, Rust, build list and permissions agree", () => {
  const rs = read("src-tauri/src/lock_settings.rs");
  assert.match(rs, /"\/api\/lock"/);
  for (const c of ["get_lock_settings", "request_lock_change"]) {
    assert.ok(rs.includes(`pub async fn ${c}`), c);
    assert.ok(read("src-tauri/build.rs").includes(`"${c}"`), `build.rs ${c}`);
    assert.ok(read("src-tauri/src/lib.rs").includes(`lock_settings::${c}`), `lib.rs ${c}`);
    assert.ok(read(`src-tauri/permissions/autogenerated/${c}.toml`).includes(c));
    assert.ok(read("src-tauri/permissions/surfaces.toml").includes(`allow-${c.replaceAll("_", "-")}`), `surfaces ${c}`);
  }
  const html = read("src/settings.html");
  for (const id of ["lf-rows", "lf-status", "lf-notes", "lock-files"]) assert.ok(html.includes(`id="${id}"`), id);
  assert.ok(html.includes('src="lock-settings.js"'));
});
await check("nothing in the page locks by itself", () => {
  const js = read("src/lock-settings.js");
  assert.equal((js.match(/request_lock_change/g) || []).length, 2, "only the one ask (code + doc line)");
  assert.doesNotMatch(js, /localStorage/);
});
if (fails) { console.log(`${fails} failed`); process.exit(1); }
console.log("all passed");
