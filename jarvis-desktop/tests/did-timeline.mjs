/**
 * "What Atlas did" (2026-12-12): one list, newest first, of what was approved
 * and what changed in the last day, with Undo ONLY where the PC says a change
 * can be undone.
 *
 * - The main window's didRows() must build exactly the rows
 *   contract/did-timeline-cases.json says - the same cases the phone's
 *   DidTimelineTest reads, so both apps list the same things.
 * - showDidPanel() is run for real against a small fake page: it reads the two
 *   lists, Undo posts the shelf's own id, a stale link blocks Undo (rule 4),
 *   and a change that cannot be undone shows why instead of a button.
 * - The button, the chat sentence and the quick bar all reach it.
 *
 * Browser-free on purpose, like plan-steps.mjs.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const root = new URL("../../", import.meta.url);
const read = (rel) => readFileSync(new URL(rel, root), "utf8");
const hud = read("jarvis-desktop/src/jarvis_hud.html");
const cases = JSON.parse(read("contract/did-timeline-cases.json"));

// ---- the rows ----------------------------------------------------------------
const a = hud.indexOf("/*DID-ROWS-BEGIN*/");
const b = hud.indexOf("/*DID-ROWS-END*/");
assert.ok(a > 0 && b > a, "the main window carries the row builder between its markers");
const rowsSrc = hud.slice(a, b);
// eslint-disable-next-line no-new-func
const didRows = new Function(rowsSrc + "\nreturn didRows;")();
for (const c of cases.cases) {
  assert.deepEqual(didRows(c.history, c.shelf, c.now_ms), c.rows, `rows for "${c.name}"`);
}
assert.match(rowsSrc, new RegExp(`const DID_WINDOW_HOURS = ${cases.window_hours};`));
assert.match(rowsSrc, new RegExp(`const DID_MAX_ROWS = ${cases.max_rows};`));
const many = Array.from({ length: 40 }, (_, i) => ({ id: `u${i}`, label: `Change ${i}`, reversible: true, at_ms: 1000 + i }));
assert.equal(didRows([], many, 2000).length, cases.max_rows, "the list stops at its limit");
assert.deepEqual(didRows(null, "nope", 0), [], "odd input is an empty list, not a crash");
console.log(`ok    the main window builds all ${cases.cases.length} shared cases the same way`);

// ---- a tiny fake page -----------------------------------------------------------
class El {
  constructor(tag) {
    this.tagName = tag.toUpperCase(); this.children = []; this.parent = null;
    this.attrs = {}; this.listeners = {}; this.textContent = ""; this.className = "";
    this.disabled = false; this.hidden = false; this.type = "";
    this.classList = { add: (c) => { this.className += " " + c; } };
  }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  addEventListener(t, f) { (this.listeners[t] ||= []).push(f); }
  appendChild(c) { c.parent = this; this.children.push(c); return c; }
  append(...cs) { cs.forEach((c) => this.appendChild(c)); }
  replaceChildren(...cs) { this.children = []; this.append(...cs); }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter((c) => c !== this); }
  all() { return this.children.flatMap((c) => [c, ...c.all()]); }
  closest() { return this.parent; }
  async click() { for (const f of this.listeners.click || []) await f({}); }
  text() { return [this.textContent, ...this.children.map((c) => c.text())].join(" ").trim(); }
}

const from = hud.indexOf("async function showDidPanel(");
const panelSrc = hud.slice(from, hud.indexOf("\n}\n", from) + 2);
const whenSrc = hud.slice(hud.indexOf("function didWhen("), hud.indexOf("\n}\n", hud.indexOf("function didWhen(")) + 2);

const NOW = Date.now();
function page({ history = [], shelf = [], stale = false, down = false, refuse = null } = {}) {
  const log = new El("div");
  const posts = [];
  const answer = (body, ok = true, status = 200) => ({ ok, status, json: async () => body });
  const env = {
    document: { createElement: (t) => new El(t), querySelectorAll: () => [] },
    addMessage: () => {
      const msg = log.appendChild(new El("div"));
      return msg.appendChild(new El("div"));
    },
    memoryDoorLinkStale: () => stale,
    jfetch: async (path, opts = {}) => {
      if (down) throw new Error("offline");
      if (path === "/api/pending") return answer({ available: true, pending: [], history });
      if (path === "/api/undo") return answer({ shelf });
      if (path === "/api/undo/revert") {
        posts.push({ path, method: opts.method, body: JSON.parse(opts.body), client: opts.headers["X-Jarvis-Client"] });
        return refuse ? answer({ error: refuse }, false, 409) : answer({ ok: true });
      }
      throw new Error("unexpected " + path);
    },
    didRows,
  };
  // eslint-disable-next-line no-new-func
  const show = new Function(...Object.keys(env), whenSrc + "\n" + panelSrc + "\nreturn showDidPanel;")(...Object.values(env));
  return { show, log, posts, buttons: () => log.all().filter((c) => c.tagName === "BUTTON") };
}
const pick = (p, label) => p.buttons().find((x) => x.textContent === label);

const recent = (minsAgo) => NOW - minsAgo * 60_000;
let p = page({
  history: [{ id: "a1", action: "email_send", state: "approved", decided: recent(30) / 1000, notice: { title: "Send the email to Sam" } }],
  shelf: [
    { id: "u1", label: "Moved 12 emails to Receipts", reversible: true, at_ms: recent(10) },
    { id: "u2", label: "Deleted the old draft", revertible: false, reason: "It was emptied from the bin.", at_ms: recent(5) },
  ],
});
await p.show();
const text = p.log.text();
assert.match(text, /What Atlas did in the last day/);
assert.match(text, /Send the email to Sam \(you approved it\)/);
assert.match(text, /Can't be undone: It was emptied from the bin\./);
assert.deepEqual(p.buttons().map((x) => x.textContent).sort(), ["Close", "Refresh", "Undo"],
  "ONE Undo, on the one change that can be undone");
await pick(p, "Undo").click();
assert.deepEqual(p.posts, [{ path: "/api/undo/revert", method: "POST", body: { id: "u1" }, client: "hud" }],
  "Undo posts the shelf's own id, once");
assert.match(p.log.text(), /Undone: Moved 12 emails to Receipts\./);
assert.equal(pick(p, "Undo"), undefined, "the button goes once it worked");
console.log("ok    the panel lists both kinds, and Undo posts the shelf's own id once");

p = page({ shelf: [{ id: "u1", label: "Moved 12 emails", reversible: true, at_ms: recent(1) }], stale: true });
await p.show();
await pick(p, "Undo").click();
assert.equal(p.posts.length, 0, "a stale link sends nothing (rule 4)");
assert.match(p.log.text(), /stale, so nothing was undone/);
console.log("ok    a stale link blocks Undo and says so");

p = page({ shelf: [{ id: "u1", label: "Moved 12 emails", reversible: true, at_ms: recent(1) }], refuse: "That change is too old to undo." });
await p.show();
await pick(p, "Undo").click();
assert.match(p.log.text(), /That change is too old to undo\./, "the PC's own refusal is shown");
assert.ok(pick(p, "Undo") && !pick(p, "Undo").disabled, "a refused Undo can be tried again");
console.log("ok    a refused Undo shows the PC's words and keeps the button");

p = page({ down: true });
await p.show();
assert.match(p.log.text(), /couldn't reach your PC/);
p = page();
await p.show();
assert.match(p.log.text(), /Nothing in the last day\./);
await pick(p, "Close").click();
assert.equal(p.log.children.length, 0, "Close removes the panel");
console.log("ok    an unreachable PC and an empty day each say so plainly");

// ---- the ways in ------------------------------------------------------------------
assert.match(hud, /<button class="ghost history-open" id="hud-did-open" type="button"[^>]*>What Atlas did<\/button>/,
  "a button in the chat's bar opens it");
assert.match(hud, /if\(route\.ui_show === "did"\) showDidPanel\(\);/, "the chat sentence opens it");
const main = read("jarvis-desktop/src/main.js");
assert.match(main, /if \(state\.turnRoute\?\.ui_show === "did"\) invoke\("open_fix_place", \{ place: "work" \}\);/,
  "the quick bar opens the Brain at Work, where the Undo shelf is");
const py = read("backend/jarvis_ui_prefs.py");
assert.match(py, /"did": \(\s*"What Atlas did",/, "the backend names the same panel");
console.log("ok    the button, the chat sentence and the quick bar all reach it");
