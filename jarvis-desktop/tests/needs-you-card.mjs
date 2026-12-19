/**
 * needs-you-card.mjs - the floating "Atlas needs you" card on this computer
 * (2026-12-19): its words, which cards it previews and in which order, that
 * it is off by default, that Answer only OPENS a card, that a close holds
 * until a new card arrives, that the "Open the card" line steps aside while
 * it is on, and that chat can turn it on.
 *
 * Plain Node, with a small fake page. No browser.
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as N from "../src/needs-you-card.js";
import * as A from "../src/app-settings-route.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");

const fails = [];
const check = async (name, fn) => {
  try {
    await fn();
    console.log(`ok    ${name}`);
  } catch (e) {
    fails.push(name);
    console.log(`FAIL  ${name}\n      ${e.message}`);
  }
};

/* ---- a small fake page ------------------------------------------------ */
function fakeNode(tag) {
  const on = {};
  const classes = new Set();
  const node = {
    tag, children: [], attrs: {}, hidden: false, textContent: "", tabIndex: -1, scrollTop: 0,
    set className(v) { classes.clear(); String(v).split(/\s+/).filter(Boolean).forEach((c) => classes.add(c)); },
    get className() { return [...classes].join(" "); },
    classList: {
      toggle: (c, want) => { if (want) classes.add(c); else classes.delete(c); },
      contains: (c) => classes.has(c),
    },
    append: (...k) => { node.children.push(...k); },
    remove: () => { node.removed = true; },
    setAttribute: (k, v) => { node.attrs[k] = String(v); },
    addEventListener: (k, fn) => { (on[k] ||= []).push(fn); },
    fire: async (k, e = {}) => { for (const f of on[k] || []) await f(e); },
  };
  return node;
}
function fakeDoc() {
  const body = fakeNode("body");
  return { body, createElement: (t) => fakeNode(t) };
}
function find(node, cls) {
  if (node.classList && node.classList.contains(cls)) return node;
  for (const c of node.children || []) {
    const hit = find(c, cls);
    if (hit) return hit;
  }
  return null;
}
function fakeStorage(start = {}) {
  const data = { ...start };
  return { data, getItem: (k) => (k in data ? data[k] : null), setItem: (k, v) => { data[k] = String(v); } };
}
function fakeWin() {
  const on = {};
  return {
    addEventListener: (k, f) => { (on[k] ||= []).push(f); },
    removeEventListener: (k, f) => { on[k] = (on[k] || []).filter((x) => x !== f); },
    fire: (k, e) => (on[k] || []).forEach((f) => f(e)),
  };
}
function fakeQueue() {
  let sub = null;
  return {
    onQueue: (fn) => { sub = fn; fn({ items: [] }); return () => { sub = null; }; },
    push: (items) => sub && sub({ items }),
  };
}
const card = (id, extra = {}) => ({ id, title: `Card ${id}`, notice: { body: `Words for ${id}` }, ...extra });

/* ---- the pure half ---------------------------------------------------- */
await check("newest first, PC words only, and a named source", () => {
  const items = N.cardItems([
    card("1", { detail: { secret: "never" }, prompt: "never either" }),
    card("2", { raised: { source: "a web page", quote: "do it now" } }),
  ]);
  assert.deepEqual(items.map((i) => i.id), ["2", "1"]);
  assert.equal(items[0].source, "From a web page");
  assert.equal(items[1].source, N.WORDS.fromPc);
  for (const i of items) {
    const all = JSON.stringify(i);
    assert.ok(!all.includes("never") && !all.includes("do it now"), "no detail, prompt or quote");
  }
  assert.equal(N.cardItems([{ id: "3", title: "T" }])[0].body, N.WORDS.noWords);
  assert.deepEqual(N.cardItems(null), []);
});

await check("steps wrap round, and the count and position read right", () => {
  assert.equal(N.step(0, 3, -1), 2);
  assert.equal(N.step(2, 3, 1), 0);
  assert.equal(N.step(0, 0, 1), 0);
  assert.equal(N.position(0, 1), "");
  assert.equal(N.position(1, 4), "2 of 4");
  assert.equal(N.badge(1), "");
  assert.equal(N.badge(4), "4");
  assert.equal(N.badge(12), "9+");
});

await check("off by default, and only on or off is saved", () => {
  assert.equal(N.cardOn(fakeStorage()), false);
  assert.equal(N.cardOn({ getItem() { throw new Error("no"); } }), false);
  const st = fakeStorage();
  assert.equal(N.saveCardSetting("maybe", st), false);
  assert.equal(N.saveCardSetting("on", st), true);
  assert.equal(N.cardOn(st), true);
});

/* ---- the mounted card ------------------------------------------------- */
await check("hidden while off or while nothing waits; shows when on and a card waits", () => {
  const doc = fakeDoc(); const st = fakeStorage(); const q = fakeQueue(); const win = fakeWin();
  N.mountNeedsYouCard(doc, { onQueue: q.onQueue, openCard: async () => {}, storage: st, win });
  const root = find(doc.body, "needs-you");
  q.push([card("1")]);
  assert.equal(root.hidden, true, "off");
  st.data[N.CARD_KEY] = "on";
  win.fire("storage", { key: N.CARD_KEY });
  assert.equal(root.hidden, false, "on, one waiting");
  q.push([]);
  assert.equal(root.hidden, true, "nothing waiting");
});

await check("arrows step through the cards; Answer only opens the one shown", async () => {
  const doc = fakeDoc(); const st = fakeStorage({ [N.CARD_KEY]: "on" }); const q = fakeQueue();
  const opened = [];
  N.mountNeedsYouCard(doc, { onQueue: q.onQueue, openCard: async (id) => { opened.push(id); }, storage: st, win: fakeWin() });
  q.push([card("1"), card("2"), card("3")]);
  const title = find(doc.body, "needs-you-title");
  assert.equal(title.textContent, "Card 3");
  assert.equal(find(doc.body, "needs-you-badge").textContent, "3");
  assert.equal(find(doc.body, "needs-you-where").textContent, "1 of 3");
  await find(doc.body, "needs-you-next").fire("click");
  assert.equal(title.textContent, "Card 2");
  await find(doc.body, "needs-you-prev").fire("click");
  await find(doc.body, "needs-you-prev").fire("click");
  assert.equal(title.textContent, "Card 1");
  await find(doc.body, "needs-you-answer").fire("click");
  assert.deepEqual(opened, ["1"]);
  const src = read("src/needs-you-card.js");
  assert.ok(!/decide|approve\(|answerApproval|decide_approval/i.test(src.replace(/\/\*[\s\S]*?\*\//g, "").replace(/\/\/.*$/gm, "")),
    "the card's code calls no decision");
});

await check("a close holds until a new card arrives, and a refused open says so", async () => {
  const doc = fakeDoc(); const st = fakeStorage({ [N.CARD_KEY]: "on" }); const q = fakeQueue();
  N.mountNeedsYouCard(doc, { onQueue: q.onQueue, openCard: async () => { throw new Error("locked"); }, storage: st, win: fakeWin() });
  q.push([card("1")]);
  const root = find(doc.body, "needs-you");
  await find(doc.body, "needs-you-answer").fire("click");
  assert.match(find(doc.body, "needs-you-said").textContent, /Could not open the card: locked/);
  await find(doc.body, "needs-you-close").fire("click");
  assert.equal(root.hidden, true);
  q.push([card("1")]);
  assert.equal(root.hidden, true, "the same card stays closed");
  q.push([card("1"), card("2")]);
  assert.equal(root.hidden, false, "a new card brings it back");
  assert.equal(find(doc.body, "needs-you-title").textContent, "Card 2");
});

await check("chat turns it on through the same save", async () => {
  assert.deepEqual(A.parseAppSetting({ app_setting: { key: "needs_you_card", value: "on" } }),
    { key: "needs_you_card", value: "on" });
  const saved = [];
  const deps = { invoke: async () => null, saveHeard: () => true, saveOpenBarShown: () => true,
    saveCardSetting: (v) => { saved.push(v); return true; } };
  assert.equal(await A.applyAppSetting({ key: "needs_you_card", value: "on" }, deps), "");
  assert.deepEqual(saved, ["on"]);
});

await check("Settings and the Brain carry it, and the line steps aside while it is on", () => {
  for (const page of ["settings.html", "brain.html"]) {
    assert.ok(read(`src/${page}`).includes('href="needs-you-card.css"'), page);
  }
  assert.ok(read("src/brain.js").includes("mountNeedsYouCard(document, { onQueue, openCard: openCardInBar })"));
  assert.ok(read("src/settings.js").includes("mountNeedsYouCard(document, { onQueue, openCard: openCardInBar })"));
  assert.ok(read("src/card-link.js").includes("host.hidden = !current || cardOn();"));
});

if (fails.length) {
  console.log(`\n${fails.length} failed`);
  process.exit(1);
}
console.log("\nall passed");
