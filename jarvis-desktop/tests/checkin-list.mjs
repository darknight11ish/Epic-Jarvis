/**
 * checkin-list.mjs - Settings -> Notifications -> "Check-ins you write yourself"
 * (src/checkin-list-settings.js).
 *
 *     node tests/checkin-list.mjs
 *
 * Plain Node over a tiny fake page. What is checked:
 *   - loading only reads; nothing is changed without a tap;
 *   - the switch, the "how often" choices and the rows are painted from the PC's
 *     own answer, and an item Atlas cannot check says so in the PC's words;
 *   - turning it ON sends exactly {action: "enabled", value: true} and, while the
 *     card waits, the switch is NOT painted as on;
 *   - add, remove, how often and "check now" each send one known change;
 *   - a refusal shows plain words; a PC without the route says so;
 *   - the page, the Rust commands, the build list and the permissions agree, and
 *     the route is /api/checkin-list.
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
  constructor(tag) { this.tag = tag; this.children = []; this.dataset = {}; this.textContent = ""; this.listeners = {}; this.className = ""; this.value = ""; this.checked = false; }
  append(...c) { this.children.push(...c); }
  replaceChildren(...c) { this.children = [...c]; }
  addEventListener(n, f) { this.listeners[n] = f; }
  setAttribute() {}
}
for (const id of ["cl-switch", "cl-detail", "cl-rows", "cl-every", "cl-add", "cl-add-text", "cl-run", "cl-status"]) els[id] = new El("div");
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

const list = (over = {}) => ({ enabled: false, waiting: false, every_hours: 6, every_choices: [1, 2, 6, 24],
  items: [
    { id: "a1b2c3", text: "email from Sam", can_check: true, what: "Atlas checks who your newest unread emails are from." },
    { id: "d4e5f6", text: "the weather", can_check: false, what: "Atlas can't check this yet. It is saved, but nothing reads it." },
  ], ...over });
answers.get_checkin_list = { ok: true, checkin_list: list() };

const L = await import("../src/checkin-list-settings.js");
let fails = 0;
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); } catch (e) { fails++; console.log(`FAIL  ${name}\n      ${e.message}`); }
};
const sent = (cmd) => calls.filter((c) => c[0] === cmd);
await new Promise((r) => setTimeout(r, 20));

await check("loading only reads: nothing is changed without a tap", () => {
  assert.deepEqual(calls.map((c) => c[0]).filter((c) => c !== "get_checkin_list"), []);
});
await check("the card is painted from the PC's answer", () => {
  assert.equal(els["cl-switch"].textContent, "Turn on…");
  assert.match(els["cl-detail"].textContent, /^Off\./);
  assert.equal(els["cl-every"].children.length, 4);
  assert.equal(els["cl-every"].children.find((o) => o.selected).value, "6");
  assert.equal(els["cl-rows"].children.length, 2);
  assert.match(els["cl-rows"].children[1].children[1].textContent, /can't check this yet/);
});
await check("turning it on sends one change and never paints it on while a card waits", async () => {
  answers.change_checkin_list = { ok: true, waiting: true, message: "Waiting for your approval on a card, on your PC or phone.",
    checkin_list: list({ waiting: true }) };
  await L.change("enabled", true);
  assert.deepEqual(sent("change_checkin_list").at(-1)[1], { action: "enabled", value: true });
  assert.equal(els["cl-switch"].dataset.on, "false", "still off until the card is approved");
  assert.equal(els["cl-switch"].textContent, "Waiting for your yes…");
  assert.equal(els["cl-switch"].disabled, true);
  assert.match(els["cl-detail"].textContent, /Waiting for your approval card/);
});
await check("add, remove, how often and check now each send one known change", async () => {
  answers.change_checkin_list = { ok: true, message: "Done.", checkin_list: list({ enabled: true }) };
  await L.change("add", "my habits");
  await L.change("remove", "a1b2c3");
  await L.change("every_hours", 2);
  await L.change("run", true);
  const actions = sent("change_checkin_list").slice(-4).map((c) => c[1]);
  assert.deepEqual(actions, [
    { action: "add", value: "my habits" }, { action: "remove", value: "a1b2c3" },
    { action: "every_hours", value: 2 }, { action: "run", value: true },
  ]);
  assert.match(els["cl-detail"].textContent, /^On\. Atlas looks every 6 hours/);
});
await check("the button turns it off at once when it is on, and asks to turn it on when it is off", async () => {
  assert.equal(els["cl-switch"].textContent, "Turn off");
  answers.change_checkin_list = { ok: true, message: "Check-ins are off.", checkin_list: list({ enabled: false }) };
  await els["cl-switch"].listeners.click();
  await new Promise((r) => setTimeout(r, 5));
  assert.deepEqual(sent("change_checkin_list").at(-1)[1], { action: "enabled", value: false });
  assert.equal(els["cl-switch"].textContent, "Turn on…");
});
await check("a refusal shows plain words", async () => {
  answers.change_checkin_list = new Error("the list is full (12 items); remove one first");
  await L.change("add", "one more");
  assert.match(els["cl-status"].textContent, /list is full/);
  assert.equal(els["cl-status"].dataset.mood, "bad");
  assert.match(L.problemWords(new Error("undefined {x}")), /Try again/);
});
await check("a PC without the route says so", async () => {
  answers.get_checkin_list = { available: false, why: "Your PC's Atlas has no check-in list yet." };
  await L.load();
  assert.match(els["cl-status"].textContent, /no check-in list yet/);
  assert.equal(els["cl-switch"].disabled, true);
});
await check("the page, Rust, build list and permissions agree", () => {
  const rs = read("src-tauri/src/checkin_list.rs");
  assert.match(rs, /"\/api\/checkin-list"/);
  for (const c of ["get_checkin_list", "change_checkin_list"]) {
    assert.ok(rs.includes(`pub async fn ${c}`), c);
    assert.ok(read("src-tauri/build.rs").includes(`"${c}"`), `build.rs ${c}`);
    assert.ok(read("src-tauri/src/lib.rs").includes(`checkin_list::${c}`), `lib.rs ${c}`);
    assert.ok(read(`src-tauri/permissions/autogenerated/${c}.toml`).includes(c));
    assert.ok(read("src-tauri/permissions/surfaces.toml").includes(`allow-${c.replaceAll("_", "-")}`), `surfaces ${c}`);
  }
  const html = read("src/settings.html");
  for (const id of ["checkin-list", "cl-switch", "cl-every", "cl-rows", "cl-add", "cl-run", "cl-status"]) {
    assert.ok(html.includes(`id="${id}"`), id);
  }
  assert.ok(html.includes('src="checkin-list-settings.js"'));
});
await check("nothing in the page keeps its own copy", () => {
  assert.doesNotMatch(read("src/checkin-list-settings.js"), /localStorage/);
});
if (fails) { console.log(`${fails} failed`); process.exit(1); }
console.log("all passed");
