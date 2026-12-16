/**
 * trash-settings.mjs - Settings -> "Trash" (src/trash-settings.js).
 *
 *     node tests/trash-settings.mjs
 *
 * Plain Node over a tiny fake page. What is checked:
 *   - the keep times: the default, one choice per type that can follow the
 *     default, and a value the PC has that is not a usual choice is still shown;
 *   - one row per item with the PC's own words, Restore, a keep choice (only for
 *     what Atlas put there) and "Delete for good...";
 *   - each tap sends exactly one trash_change with only its own fields;
 *   - a waiting card is said in words and never painted as done;
 *   - nothing is sent without a tap (loading the page only reads);
 *   - a PC without the route says so, a refusal shows plain words;
 *   - the page, the Rust commands, the build list and the permissions all name
 *     the same two commands, and the route is /api/trash.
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
  constructor(tag) { this.tag = tag; this.children = []; this.dataset = {}; this.textContent = ""; this.listeners = {}; this.className = ""; this.value = ""; this.disabled = false; }
  append(...c) { this.children.push(...c); if (this.tag === "select") { const s = c.find((o) => o.selected); if (s) this.value = s.value; else if (!this.value && c[0]) this.value = c[0].value; } }
  replaceChildren(...c) { this.children = [...c]; }
  addEventListener(n, f) { this.listeners[n] = f; }
  setAttribute() {}
}
for (const id of ["tr-keep", "tr-rows", "tr-status", "tr-summary", "tr-empty"]) els[id] = new El(id === "tr-empty" ? "button" : "div");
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

const item = (over = {}) => ({ id: "t0a1b2c3d4e5f", name: "Shopping.md", type: "notes", type_words: "Notes",
  from: "your Obsidian vault: Shopping.md", where: "vault", bytes: 120, size_words: "120 bytes",
  deleted_at: 1, age_days: 3, by_atlas: true, keep: null, keep_words: "follows notes (30 days)",
  goes_at: 2, said: "Goes in 27 days.", heads_up_sent: false, ...over });
const types = (over = {}) => ["notes", "documents", "pictures", "other"].map((t) => ({ type: t,
  words: { notes: "Notes", documents: "Documents", pictures: "Pictures", other: "Other files" }[t],
  keep: over[t] ?? null, keep_words: "" }));
const view = (items, over = {}) => ({ ok: true, title: "Trash", count: items.length, bytes: 1, size_words: "120 bytes",
  items, truncated: false, vault: "", keep: { default: 30, default_words: "30 days", types: types(over.types || {}), min: 1, max: 3650 },
  waiting: false, waiting_what: "", last: null, ...over.top });
answers.get_trash = view([item(), item({ id: "v0123456789ab", name: "Old.md", by_atlas: false, said: "Not put here by Atlas, so never deleted on its own." })],
  { types: { pictures: 45 } });

const T = await import("../src/trash-settings.js");
let fails = 0;
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); } catch (e) { fails++; console.log(`FAIL  ${name}\n      ${e.message}`); }
};
const rows = () => els["tr-rows"].children;
const keepRows = () => els["tr-keep"].children;
const sentNow = () => calls.filter((c) => c[0] === "trash_change");
await new Promise((r) => setTimeout(r, 20));

await check("loading only reads: nothing is changed without a tap", () => {
  assert.deepEqual(calls.map((c) => c[0]).filter((c) => c !== "get_trash"), []);
});
await check("the keep times: the default and one line per type", () => {
  assert.equal(keepRows().length, 5);
  const def = keepRows()[0].children[1];
  assert.equal(def.value, "30");
  const notes = keepRows()[1].children[1];
  assert.equal(notes.value, "default", "a type with no keep time of its own follows the default");
  assert.match(notes.children[0].textContent, /Same as the default \(30 days\)/);
  const pictures = keepRows()[3].children[1];
  assert.equal(pictures.value, "45", "a value that is not a usual choice is still shown");
  assert.ok(pictures.children.some((o) => o.value === "forever"));
});
await check("one row per item with the PC's own words and the right controls", () => {
  assert.equal(rows().length, 2);
  assert.match(rows()[0].children[0].textContent, /Shopping\.md – Notes, 120 bytes, 3 days old/);
  assert.match(rows()[0].children[1].textContent, /Goes in 27 days\. From your Obsidian vault/);
  assert.equal(rows()[0].children.length, 5, "words, Restore, a keep choice and Delete for good");
  assert.equal(rows()[1].children.length, 4, "no keep choice for what Atlas did not put there");
  assert.equal(rows()[0].children[2].textContent, "Restore");
  assert.equal(rows()[0].children[4].textContent, "Delete for good…");
  assert.equal(els["tr-empty"].disabled, false);
  assert.match(els["tr-summary"].textContent, /2 items, 120 bytes/);
});
await check("Restore sends only its id", async () => {
  answers.trash_change = { ok: true, message: "Shopping.md is back where it was.", view: view([]) };
  await rows()[0].children[2].listeners.click();
  const sent = sentNow();
  assert.equal(sent.length, 1);
  assert.deepEqual(sent[0][1], { action: "restore", id: "t0a1b2c3d4e5f" });
  assert.match(els["tr-status"].textContent, /is back/);
  assert.equal(els["tr-empty"].disabled, true, "nothing left to empty");
});
await check("Delete for good only asks, and a waiting card is not painted as done", async () => {
  T.paint(answers.get_trash);
  calls.length = 0;
  answers.trash_change = { ok: true, waiting: true, message: "Waiting for your yes on the card. Nothing changes unless you say yes.",
    view: { ...answers.get_trash, waiting: true } };
  await rows()[0].children[4].listeners.click();
  assert.deepEqual(sentNow()[0][1], { action: "delete", ids: ["t0a1b2c3d4e5f"] });
  assert.match(els["tr-status"].textContent, /Waiting for your yes/);
  assert.equal(rows().length, 2, "the item is still listed until the PC says otherwise");
});
await check("Empty trash sends only {action: empty}", async () => {
  calls.length = 0;
  await els["tr-empty"].listeners.click();
  assert.deepEqual(sentNow()[0][1], { action: "empty" });
});
await check("the keep choices send the PC's own values", async () => {
  T.paint(answers.get_trash);
  calls.length = 0;
  answers.trash_change = { ok: true, message: "Done.", view: answers.get_trash };
  const def = keepRows()[0].children[1];
  def.value = "60";
  await def.listeners.change();
  const notes = keepRows()[1].children[1];
  notes.value = "forever";
  await notes.listeners.change();
  const pictures = keepRows()[3].children[1];
  pictures.value = "default";
  await pictures.listeners.change();
  const one = rows()[0].children[3];
  one.value = "365";
  await one.listeners.change();
  assert.deepEqual(sentNow().map((c) => c[1]), [
    { action: "settings", defaultKeep: 60 },
    { action: "settings", types: { notes: "forever" } },
    { action: "settings", types: { pictures: "default" } },
    { action: "keep", id: "t0a1b2c3d4e5f", keep: 365 },
  ]);
});
await check("a refusal shows plain words", async () => {
  answers.trash_change = new Error("Too many files called Shopping.md are already there, so it was not restored.");
  await T.change({ action: "restore", id: "t0a1b2c3d4e5f" });
  assert.match(els["tr-status"].textContent, /not restored/);
  assert.equal(els["tr-status"].dataset.mood, "bad");
  assert.match(T.problemWords(new Error("undefined {x}")), /Try again/);
});
await check("the words for keep times", () => {
  assert.equal(T.keepWords(7), "1 week");
  assert.equal(T.keepWords(14), "2 weeks");
  assert.equal(T.keepWords(30), "30 days");
  assert.equal(T.keepWords(365), "1 year");
  assert.equal(T.keepWords("forever"), "Forever");
  assert.equal(T.choiceValue("abc"), undefined);
});
await check("a PC without the route says so", async () => {
  answers.get_trash = { available: false, why: "Your PC's Atlas has no trash bin yet." };
  await T.load();
  assert.match(els["tr-status"].textContent, /no trash bin yet/);
  assert.equal(rows().length, 0);
  assert.equal(els["tr-empty"].disabled, true);
});
await check("the page, Rust, build list and permissions agree", () => {
  const rs = read("src-tauri/src/trash_settings.rs");
  assert.match(rs, /"\/api\/trash"/);
  for (const c of ["get_trash", "trash_change"]) {
    assert.ok(rs.includes(`pub async fn ${c}`), c);
    assert.ok(read("src-tauri/build.rs").includes(`"${c}"`), `build.rs ${c}`);
    assert.ok(read("src-tauri/src/lib.rs").includes(`trash_settings::${c}`), `lib.rs ${c}`);
    assert.ok(read(`src-tauri/permissions/autogenerated/${c}.toml`).includes(c));
    assert.ok(read("src-tauri/permissions/surfaces.toml").includes(`allow-${c.replaceAll("_", "-")}`), `surfaces ${c}`);
  }
  const html = read("src/settings.html");
  for (const id of ["trash-bin", "tr-keep", "tr-rows", "tr-status", "tr-empty"]) assert.ok(html.includes(`id="${id}"`), id);
  assert.ok(html.includes('src="trash-settings.js"'));
});
await check("nothing in the page deletes by itself", () => {
  const js = read("src/trash-settings.js");
  assert.equal((js.match(/invoke\("trash_change"/g) || []).length, 1, "the one change call");
  assert.doesNotMatch(js, /localStorage|fetch\(/);
});
if (fails) { console.log(`${fails} failed`); process.exit(1); }
console.log("all passed");
