/**
 * "Atlas reviews itself" - the Learning card's self-review block (2026-12-21).
 *
 *   node tests/self-review-settings.mjs
 *
 * Drives the REAL src/self-review-settings.js against a hand-made DOM and a
 * fake bridge: the modes and suggestions are drawn from the PC's answer, a
 * click sends ONE action, the screen follows the PC's reply and never the
 * click, a refused action reads the real state back, and a PC without the
 * route says so in words. There is no button that applies a suggestion.
 */
import assert from "node:assert/strict";
import { test } from "node:test";

const MODULE = new URL("../src/self-review-settings.js", import.meta.url).href;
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

const nodes = new Map(["sr-modes", "sr-actions", "sr-last", "sr-findings", "sr-status"]
  .map((id) => [id, makeNode("div", id)]));
const calls = [];
const pc = {
  ok: true, running: false, line: "No self-review has run yet.",
  auto: { keyboard_seen: true, switches: [
    { id: "quiet_idle", title: "In quiet hours, when the PC is idle", detail: "d1", on: false },
    { id: "any_idle", title: "Whenever the PC is idle", detail: "d2", on: false }] },
  findings: [{ id: "abc", title: "Chat may not understand \"my projects\"", detail: "d",
               suggestion: "Teach chat the sentence.", mark: "new" }],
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
      if (command === "get_self_review") return structuredClone(pc);
      if (command === "self_review_do") {
        if (refuse) throw new Error("The PC refused that change.");
        const a = args.action;
        if (a.do === "mode") pc.auto.switches.find((r) => r.id === a.mode).on = a.on;
        if (a.do === "mark") pc.findings[0].mark = a.mark;
        if (a.do === "run") pc.running = true;
        return structuredClone(pc);
      }
      if (command === "get_link_state") return { connected: true, stale: false, base: "http://127.0.0.1:1", approvals: 0 };
      if (command === "get_pending_approvals") return { count: 0, items: [] };
      return null;
    },
    Channel: class {},
  },
  event: { listen: async () => () => {} },
};

const boxes = () => nodes.get("sr-modes").children.filter((n) => n.tag === "label").map((l) => l.children[0]);
const labels = (id) => {
  const out = [];
  const walk = (n) => { if (n.tag === "button") out.push(n.textContent); (n.children || []).forEach(walk); };
  walk(nodes.get(id));
  return out;
};

test("modes and suggestions are drawn from the PC, and every click sends one action", async () => {
  const mod = await import(MODULE);
  await settle();
  assert.equal(boxes().length, 2);
  assert.equal(boxes()[0].checked, false);
  assert.deepEqual(labels("sr-actions"), ["Run now"]);
  assert.deepEqual(labels("sr-findings"), ["I want this", "Not for me"]);
  assert.ok(!labels("sr-findings").concat(labels("sr-actions")).some((t) => /apply|fix|install/i.test(t)));

  boxes()[1].checked = true;
  boxes()[1].fire("change");
  await settle();
  assert.deepEqual(calls.filter(([c]) => c === "self_review_do").at(-1)[1],
    { action: { do: "mode", mode: "any_idle", on: true } });
  assert.equal(boxes()[1].checked, true, "the box follows the PC's reply");

  nodes.get("sr-findings").children[0].children.find((n) => n.textContent === "I want this").fire("click");
  await settle();
  assert.equal(calls.filter(([c]) => c === "self_review_do").at(-1)[1].action.mark, "want");

  refuse = true;
  boxes()[1].checked = false;
  boxes()[1].fire("change");
  await settle();
  assert.equal(boxes()[1].checked, true, "a refused change reads as not saved");
  assert.equal(nodes.get("sr-status").dataset.mood, "bad");
  refuse = false;

  mod.paint({ available: false, why: mod.MISSING });
  assert.equal(boxes().length, 0);
  assert.equal(nodes.get("sr-status").textContent, mod.MISSING);
});
