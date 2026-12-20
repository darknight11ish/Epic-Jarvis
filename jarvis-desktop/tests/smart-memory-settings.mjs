/**
 * "Smart memory" - the five switches in the Learning card (2026-12-13).
 *
 *   node tests/smart-memory-settings.mjs
 *
 * Drives the REAL src/smart-memory-settings.js against a hand-made DOM and a
 * fake bridge (no browser): the switches are drawn from the PC's answer, a
 * click sends ONE switch, the tick follows the PC's reply and never the click,
 * a refused save reads the real state back, and a PC without the route says so
 * in words instead of drawing five unticked boxes.
 *
 * Run by CI's frontend shards (`tests/*.mjs`); needs no browser.
 */
import assert from "node:assert/strict";
import { test } from "node:test";

const MODULE = new URL("../src/smart-memory-settings.js", import.meta.url).href;
const settle = async () => {
  for (let i = 0; i < 6; i += 1) await new Promise((resolve) => setTimeout(resolve, 0));
};

function makeNode(tag, id) {
  return {
    tag, id, className: "", type: "", checked: false, disabled: false, hidden: false,
    textContent: "", dataset: {}, children: [], listeners: {},
    append(...kids) { this.children.push(...kids); },
    replaceChildren(...kids) { this.children = [...kids]; },
    addEventListener(kind, fn) { (this.listeners[kind] ||= []).push(fn); },
    fire(kind) { for (const fn of this.listeners[kind] || []) fn(); },
  };
}

const nodes = new Map(["sm-switches", "sm-status", "sm-tidy-note"].map((id) => [id, makeNode("div", id)]));
const calls = [];
const pc = {
  ok: true,
  switches: [
    { id: "skip_questions", title: "Skip passing questions", detail: "d1", on: true },
    { id: "quiet_recall", title: "Quieter recall", detail: "d2", on: false },
  ],
};
let refuse = false;

globalThis.document = {
  readyState: "complete", hidden: false, body: null,
  getElementById: (id) => nodes.get(id) || null,
  addEventListener() {},
  createElement: (tag) => makeNode(tag),
};
globalThis.__TAURI__ = {
  core: {
    invoke: async (command, args) => {
      calls.push([command, args]);
      if (command === "get_smart_memory") return structuredClone(pc);
      if (command === "set_smart_memory") {
        if (refuse) throw new Error("The PC refused that change.");
        const row = pc.switches.find((r) => r.id === args.switch);
        row.on = args.on;
        return { ...structuredClone(pc), id: args.switch, on: args.on, said: `${row.title} is ${args.on ? "on" : "off"}.` };
      }
      if (command === "get_link_state") return { connected: true, stale: false, base: "http://127.0.0.1:1", approvals: 0 };
      if (command === "get_pending_approvals") return { count: 0, items: [] };
      return null;
    },
    Channel: class {},
  },
  event: { listen: async () => () => {} },
};

const inputs = () => nodes.get("sm-switches").children.filter((n) => n.tag === "label")
  .map((label) => label.children[0]);

test("the switches are drawn from the PC's answer, and a click sends one switch", async () => {
  const mod = await import(MODULE);
  await settle();
  let boxes = inputs();
  assert.equal(boxes.length, 2);
  assert.equal(boxes[0].id, "sm-skip_questions");
  assert.equal(boxes[0].checked, true);
  assert.equal(boxes[1].checked, false);

  boxes[1].checked = true;
  boxes[1].fire("change");
  await settle();
  const sent = calls.filter(([c]) => c === "set_smart_memory");
  assert.deepEqual(sent.at(-1)[1], { switch: "quiet_recall", on: true });
  boxes = inputs();
  assert.equal(boxes[1].checked, true, "the tick follows the PC's reply");
  assert.equal(nodes.get("sm-status").textContent, "Quieter recall is on.");

  // A refused save reads the real state back: the box springs back.
  refuse = true;
  boxes[0].checked = false;
  boxes[0].fire("change");
  await settle();
  boxes = inputs();
  assert.equal(boxes[0].checked, true, "a save that did not happen reads as not saved");
  assert.equal(nodes.get("sm-status").dataset.mood, "bad");
  refuse = false;

  // A PC without the route says so in words, and draws no switch.
  mod.paint({ available: false, why: mod.MISSING });
  assert.equal(inputs().length, 0);
  assert.equal(nodes.get("sm-status").textContent, mod.MISSING);
});
