/**
 * quotes-settings.mjs - Settings -> Notifications -> "Quotes" (src/quotes-settings.js).
 *
 *     node tests/quotes-settings.mjs
 *
 * Plain Node over a tiny fake page. What is checked:
 *   - loading only reads; nothing is written without a click;
 *   - ticking the switch with no plan saves NOTHING and opens "how often?" -
 *     the owner chooses the frequency, Atlas never picks one;
 *   - Save sends the plan the chooser shows, only the fields its mode needs,
 *     and turns quotes on when the switch asked for it;
 *   - a pasted list goes to "import" as it was typed;
 *   - the page, Rust, build list and permissions name the same three commands.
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
const ids = ["quotes", "qt-enabled", "qt-plan-words", "qt-chooser", "qt-mode", "qt-count", "qt-count-label", "qt-count-row",
  "qt-start", "qt-end", "qt-times", "qt-times-row", "qt-days", "qt-save", "qt-cancel", "qt-change", "qt-count-line",
  "qt-paste", "qt-add", "qt-file", "qt-next", "qt-clear", "qt-favorites", "qt-status"];
for (const id of ids) els[id] = new El("div");
els["qt-chooser"].hidden = true;
els["qt-mode"].value = "random";
els["qt-count"].value = "3";
els["qt-start"].value = "09:00";
els["qt-end"].value = "21:00";
els["qt-times"].value = "08:00, 18:00";
globalThis.document = {
  getElementById: (id) => els[id] || null,
  createElement: (t) => { const e = new El(t); return e; },
  createTextNode: (t) => ({ textContent: t }),
};
// Day boxes are created by the page; register them so getElementById finds them.
const realCreate = globalThis.document.createElement;
globalThis.document.createElement = (t) => {
  const e = realCreate(t);
  return new Proxy(e, { set(o, k, v) { o[k] = v; if (k === "id") els[v] = o; return true; } });
};
const calls = [];
let answers = {};
globalThis.__TAURI__ = { core: { invoke: async (cmd, args) => {
  calls.push([cmd, args]);
  const a = typeof answers[cmd] === "function" ? answers[cmd](args) : answers[cmd];
  if (a instanceof Error) throw a;
  return a;
} } };

const off = { ok: true, enabled: false, plan: null, plan_words: "not chosen yet", needs_plan: true, mine: 0,
  using: "built_in", built_in: 108, favorites: 0, today: [], quiet_hours: null };
answers.get_quotes = off;

const Q = await import("../src/quotes-settings.js");
await new Promise((r) => setTimeout(r, 20));
let fails = 0;
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); } catch (e) { fails++; console.log(`FAIL  ${name}\n      ${e.message}`); }
};
const writes = () => calls.filter((c) => c[0] === "quotes_change");

await check("loading only reads", () => {
  assert.deepEqual(writes(), []);
  assert.match(els["qt-plan-words"].textContent, /not chosen yet/);
  assert.match(els["qt-count-line"].textContent, /108 built-in/);
  assert.equal(els["qt-days"].children.length, 7);
});
await check("turning on with no plan saves nothing and asks how often", async () => {
  await Q.toggle(true);
  assert.deepEqual(writes(), [], "no write: there is no default frequency");
  assert.equal(els["qt-chooser"].hidden, false);
  assert.match(els["qt-status"].textContent, /How often/);
  assert.equal(els["qt-enabled"].checked, false);
});
await check("Save sends the chosen plan and turns quotes on", async () => {
  answers.quotes_change = { ok: true, said: "Quote notifications are on: 3 a day." };
  els["qt-count"].value = "4";
  await Q.save();
  const w = writes();
  assert.equal(w.length, 1);
  assert.equal(w[0][1].action, "plan");
  assert.deepEqual(w[0][1].body, { plan: { mode: "random", days: [0, 1, 2, 3, 4, 5, 6], count: 4, start: "09:00", end: "21:00" }, enabled: true });
  assert.equal(els["qt-chooser"].hidden, true);
});
await check("set times send only times", () => {
  assert.deepEqual(Q.planFrom({ mode: "times", times: "8:00, 18:30 99:00", days: [5, 6] }),
    { mode: "times", days: [5, 6], times: ["08:00", "18:30"] });
});
await check("a refusal that needs a plan opens the chooser", async () => {
  answers.quotes_change = { ok: false, needs_plan: true, error: "Choose how often first." };
  await Q.change("plan", { enabled: true });
  assert.equal(els["qt-chooser"].hidden, false);
  assert.equal(els["qt-status"].dataset.mood, "bad");
});
await check("a pasted list goes to import as typed", async () => {
  calls.length = 0;
  answers.quotes_change = { ok: true, said: "Added 2 quotes." };
  await Q.addText("Be kind. - Ann\nStay hungry");
  assert.deepEqual(writes()[0][1], { action: "import", body: { text: "Be kind. - Ann\nStay hungry" } });
  assert.match(els["qt-status"].textContent, /Added 2/);
});
await check("the page, Rust, build list and permissions agree", () => {
  const rs = read("src-tauri/src/quotes_settings.rs");
  for (const c of ["get_quotes", "get_quote_favorites", "quotes_change"]) {
    assert.ok(rs.includes(`pub async fn ${c}`), c);
    assert.ok(read("src-tauri/build.rs").includes(`"${c}"`), `build.rs ${c}`);
    assert.ok(read("src-tauri/src/lib.rs").includes(`quotes_settings::${c}`), `lib.rs ${c}`);
    assert.ok(read(`src-tauri/permissions/autogenerated/${c}.toml`).includes(c));
    assert.ok(read("src-tauri/permissions/surfaces.toml").includes(`allow-${c.replaceAll("_", "-")}`), `surfaces ${c}`);
  }
  const html = read("src/settings.html");
  for (const id of ["quotes", "qt-enabled", "qt-chooser", "qt-status"]) assert.ok(html.includes(`id="${id}"`), id);
  assert.ok(html.includes('src="quotes-settings.js"'));
  assert.doesNotMatch(read("src/quotes-settings.js"), /localStorage/);
});
if (fails) { console.log(`${fails} failed`); process.exit(1); }
console.log("all passed");
