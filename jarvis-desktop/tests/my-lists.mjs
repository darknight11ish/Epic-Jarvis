/**
 * "Subscriptions and posts" on the PC (src/my-lists.js, src-tauri/src/my_lists.rs;
 * backend/jarvis_my_lists.py holds the rules and test_my_lists.py proves them).
 *
 * What must hold here: nothing is read until asked; a change sends only the
 * verb, the id and the value; removing takes two presses; words reach the
 * screen as text only; only the Brain window holds the two commands.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { MY_LISTS, leadName, mountMyLists } from "../src/my-lists.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const file = (p) => readFileSync(join(HERE, "..", p), "utf8");
const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

function node(tag) {
  return {
    tag, children: [], textContent: "", className: "", value: "", hidden: false, handlers: {},
    append(...c) { this.children.push(...c); },
    appendChild(c) { this.children.push(c); return c; },
    replaceChildren(...c) { this.children = c; },
    setAttribute() {},
    addEventListener(event, fn) { this.handlers[event] = fn; },
  };
}
const doc = { createElement: node };
const all = (n) => [n, ...n.children.flatMap(all)];
const find = (n, tag, text) => all(n).find((x) => x.tag === tag && x.textContent === text);
const tick = () => new Promise((r) => setTimeout(r, 0));

const VIEW = {
  ok: true, default_lead: 3,
  subscriptions: [{ id: "s1", name: "Netflix", line: "Netflix: £10.99 a month", price: "£10.99",
    lead: 3, renews: "2027-01-20", cancel: "", website: "", cancelled: false, signin: "" }],
  posts: [{ id: "p1", group: "Garden Club", body: "<b>Plants</b>", when: "tomorrow at 09:00", picture: "" }],
};

await check("how early reads plainly", () => {
  assert.equal(leadName(-1), "Off");
  assert.equal(leadName(0), "On the day");
  assert.equal(leadName(1), "1 day before");
});

await check("read on asking; one change; removing takes two presses", async () => {
  const sent = [];
  const toasts = [];
  const invoke = async (command, args) => { sent.push([command, args]); return { body: { ...VIEW, said: "Saved." } }; };
  const host = node("div");
  mountMyLists(host, { invoke, toast: (m, tone) => toasts.push([m, tone]) }, doc);
  assert.equal(sent.length, 0);
  find(host, "button", MY_LISTS.open).handlers.click();
  await tick();
  find(host, "button", "Save price").handlers.click();
  await tick();
  assert.deepEqual(sent[1], ["my_lists_do", { body: { do: "sub_price", id: "s1", value: "£10.99" } }]);
  assert.deepEqual(toasts[0], ["Saved.", "good"]);
  const remove = find(host, "button", "Remove");
  remove.handlers.click();
  await tick();
  assert.equal(sent.length, 2, "the first press only asks");
  assert.equal(remove.textContent, MY_LISTS.again);
  remove.handlers.click();
  await tick();
  assert.equal(sent[2][1].body.do, "sub_remove");
  // A post's words are only ever text.
  assert.ok(all(host).some((x) => x.tag === "textarea" && x.value === "<b>Plants</b>"));
});

await check("a refusal is said in the PC's own words", async () => {
  const toasts = [];
  const host = node("div");
  mountMyLists(host, { invoke: async () => ({ body: { ok: false, said: "Press Show first." } }),
    toast: (m, tone) => toasts.push([m, tone]) }, doc);
  find(host, "button", MY_LISTS.open).handlers.click();
  await tick();
  assert.deepEqual(toasts[0], ["Press Show first.", "bad"]);
});

await check("text only, and only the Brain holds the commands", () => {
  const src = file("src/my-lists.js");
  assert.ok(!/innerHTML|insertAdjacentHTML|outerHTML|localStorage|console\./.test(src));
  assert.ok(file("src/brain.html").includes('<div id="my-lists"></div>'));
  assert.ok(file("src/brain.js").includes("mountMyLists("));
  assert.ok(JSON.parse(file("src-tauri/capabilities/brain.json")).permissions.includes("my-lists"));
});

if (fails.length) { console.log(`\n${fails.length} failed`); process.exit(1); }
console.log("\nall passed");
