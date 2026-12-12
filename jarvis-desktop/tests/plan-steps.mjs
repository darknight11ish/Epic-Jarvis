/**
 * The plan preview and the Chat helpers' switches (2026-12-12).
 *
 * - The main window's planSteps() must find exactly the steps
 *   contract/plan-steps-cases.json says - the same cases the phone's
 *   PlanStepsTest reads, so both apps split a message the same way.
 * - offerPlanPreview() is run for real against a small fake page: Run sends
 *   ONE typed message with the numbered steps, "Send as I wrote it" sends the
 *   words untouched, Cancel puts them back, and the switch turns it off.
 * - src/ui-prefs.js keeps the switches; its keys must be the backend's
 *   (backend/jarvis_ui_prefs.py PREFS) and the main window's defaults.
 *
 * Browser-free on purpose, like answer-buttons.mjs.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { PREFS, STORAGE_KEY, readPref, savePref, fromRoute } from "../src/ui-prefs.js";

const root = new URL("../../", import.meta.url);
const read = (rel) => readFileSync(new URL(rel, root), "utf8");
const hud = read("jarvis-desktop/src/jarvis_hud.html");
const cases = JSON.parse(read("contract/plan-steps-cases.json"));

// ---- the splitter -------------------------------------------------------------
const a = hud.indexOf("/*PLAN-STEPS-BEGIN*/");
const b = hud.indexOf("/*PLAN-STEPS-END*/");
assert.ok(a > 0 && b > a, "the main window carries the splitter between its markers");
const stepsSrc = hud.slice(a, b);
// eslint-disable-next-line no-new-func
const planSteps = new Function(stepsSrc + "\nreturn planSteps;")();
for (const c of cases.cases) {
  assert.deepEqual(planSteps(c.text), c.steps, `steps for ${JSON.stringify(c.text)}`);
}
assert.match(hud, new RegExp(`const PLAN_RUN_INTRO = ${JSON.stringify(cases.run_intro).replace(/[.?*+()]/g, "\\$&")};`));
assert.match(stepsSrc, new RegExp(`t\\.length > ${cases.max_chars}`));
assert.match(stepsSrc, new RegExp(`steps\\.length > ${cases.max_steps}`));
console.log(`ok    the main window splits all ${cases.cases.length} shared cases the same way`);

// ---- a tiny fake page -----------------------------------------------------------
class El {
  constructor(tag) {
    this.tagName = tag.toUpperCase(); this.children = []; this.parent = null; this.value = "";
    this.attrs = {}; this.listeners = {}; this.textContent = ""; this.className = ""; this.disabled = false;
    this.style = {};
    this.classList = { add: (c) => { this.className += " " + c; }, remove() {} };
  }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  addEventListener(t, f) { (this.listeners[t] ||= []).push(f); }
  appendChild(c) { c.parent = this; this.children.push(c); return c; }
  append(...cs) { cs.forEach((c) => this.appendChild(c)); }
  replaceChildren(...cs) { this.children = []; this.append(...cs); }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter((c) => c !== this); }
  all() { return this.children.flatMap((c) => [c, ...c.all()]); }
  querySelectorAll(sel) {
    const tag = sel.replace(/:last-child/, "").split(" ").pop().toUpperCase();
    return this.all().filter((c) => c.tagName === tag);
  }
  querySelector(sel) {
    const found = this.querySelectorAll(sel);
    return (/:last-child/.test(sel) ? found[found.length - 1] : found[0]) || null;
  }
  closest() { return this.parent; }
  focus() {}
  click() { (this.listeners.click || []).forEach((f) => f({})); }
  type(v) { this.value = v; (this.listeners.input || []).forEach((f) => f({})); }
}
const doc = { createElement: (t) => new El(t), querySelectorAll: () => [] };
const from = hud.indexOf("function offerPlanPreview(");
const fnSrc = hud.slice(from, hud.indexOf("\n}\n", from) + 2);
assert.match(hud, /if\(text && !SEND_INFLIGHT && !FQ\.running && offerPlanPreview\(text\)\) return;/,
  "the send button and Enter both reach the preview, and only when Atlas is not answering");

function page({ on = true, tag = "typed", attach = null } = {}) {
  const log = new El("div");
  const input = new El("textarea");
  const sent = [];
  const env = {
    $: (id) => (id === "input" ? input : log),
    S: { inputTag: tag },
    ATTACH: attach,
    document: doc,
    uiPref: (k) => (k === "plan_preview" ? on : true),
    planSteps,
    PLAN_SKIP_ONCE: false,
    planRunText: null,
    addMessage: () => {
      const msg = log.appendChild(new El("div"));
      return msg.appendChild(new El("div"));
    },
    sendOrQueue: async () => { sent.push([input.value, env.S.inputTag]); input.value = ""; },
  };
  const runSrc = hud.slice(hud.indexOf("function planRunText("), hud.indexOf("\n}\n", hud.indexOf("function planRunText(")) + 2);
  // eslint-disable-next-line no-new-func
  const make = new Function("PLAN_RUN_INTRO", ...Object.keys(env),
    "let PLAN_SKIP_ONCE_ = false;\n" + runSrc + "\n" + fnSrc.replace(/PLAN_SKIP_ONCE/g, "PLAN_SKIP_ONCE_") +
    "\nreturn offerPlanPreview;");
  const offer = make(cases.run_intro, ...Object.values(env));
  return { offer, log, input, sent, buttons: () => log.all().filter((c) => c.tagName === "BUTTON") };
}
const pick = (p, label) => p.buttons().find((x) => x.textContent === label);

let p = page();
p.input.value = "Check the weather, then email Sam the forecast";
assert.equal(p.offer(p.input.value), true, "a two-step message becomes a preview");
assert.equal(p.input.value, "", "the box is emptied while the steps are shown");
let fields = p.log.all().filter((c) => c.tagName === "INPUT");
assert.deepEqual(fields.map((f) => f.value), ["Check the weather", "Email Sam the forecast"]);
fields[1].type("Email Sam and Mia the forecast");
pick(p, "Run these steps").click();
assert.deepEqual(p.sent, [[`${cases.run_intro}\n1. Check the weather\n2. Email Sam and Mia the forecast`, "typed"]]);
assert.equal(p.log.children.length, 0, "the preview goes once it runs");
console.log("ok    Run sends ONE typed message with the edited, numbered steps");

p = page();
p.offer("Open the budget sheet; add a row for rent; total the column");
pick(p, "↓").click(); // the first step moves down
pick(p, "✕").click(); // remove what is now first
fields = p.log.all().filter((c) => c.tagName === "INPUT");
assert.deepEqual(fields.map((f) => f.value), ["Open the budget sheet", "Total the column"]);
pick(p, "Add a step").click();
p.log.all().filter((c) => c.tagName === "INPUT").pop().type("Save it");
pick(p, "Run these steps").click();
assert.equal(p.sent[0][0], `${cases.run_intro}\n1. Open the budget sheet\n2. Total the column\n3. Save it`);
console.log("ok    steps can be moved, removed and added before running");

p = page();
p.offer("Look up flights to Denver and then text Mia the cheapest one.");
pick(p, "Send as I wrote it").click();
assert.deepEqual(p.sent, [["Look up flights to Denver and then text Mia the cheapest one.", "typed"]]);
p = page();
p.offer("Look up flights to Denver and then text Mia the cheapest one.");
pick(p, "Cancel").click();
assert.equal(p.input.value, "Look up flights to Denver and then text Mia the cheapest one.");
assert.equal(p.sent.length, 0, "Cancel sends nothing");
console.log("ok    'Send as I wrote it' sends the words untouched, and Cancel puts them back");

assert.equal(page({ on: false }).offer("Check the weather, then email Sam"), false, "switched off: no preview");
assert.equal(page({ tag: "voice" }).offer("Check the weather, then email Sam"), false, "spoken words go straight out");
assert.equal(page({ attach: { name: "a.txt" } }).offer("Check the weather, then email Sam"), false, "a file goes straight out");
assert.equal(page().offer("What's the weather like?"), false, "one question goes straight out");
console.log("ok    the switch, a spoken message, a file and a single ask all skip the preview");

// ---- the switches -----------------------------------------------------------------
class Store { constructor() { this.m = {}; } getItem(k) { return k in this.m ? this.m[k] : null; } setItem(k, v) { this.m[k] = String(v); } }
const st = new Store();
assert.equal(readPref("plan_preview", st), true, "on by default");
assert.equal(savePref("plan_preview", false, st), false);
assert.equal(readPref("plan_preview", st), false);
assert.equal(readPref("answer_buttons", st), true, "one switch leaves the others alone");
assert.equal(readPref("not_a_switch", st), false);
st.setItem(STORAGE_KEY, "{broken");
assert.equal(readPref("plan_preview", st), true, "damaged storage reads as the default");
assert.deepEqual(fromRoute({ ui_pref: { key: "plan_preview", on: false } }), { key: "plan_preview", on: false });
assert.equal(fromRoute({ ui_pref: { key: "launch", on: true } }), null);
assert.equal(fromRoute({ ui_pref: { key: "plan_preview", on: "yes" } }), null);
assert.equal(STORAGE_KEY, "jarvis.ui.prefs");
assert.match(hud, /const UI_PREF_KEY = "jarvis\.ui\.prefs";/, "the main window reads the same storage");
console.log("ok    the switches save, read back, and ignore anything odd");

const pyAll = read("backend/jarvis_ui_prefs.py");
const py = pyAll.slice(pyAll.indexOf("PREFS = {"), pyAll.indexOf("\n}\n", pyAll.indexOf("PREFS = {")));
const pyKeys = [...py.matchAll(/^    "([a-z_]+)": \(\n        "([^"]+)",/gm)].map((m) => [m[1], m[2]]);
assert.deepEqual(pyKeys.map((k) => k[0]), Object.keys(PREFS), "the desktop's switches are the backend's, in order");
for (const [k, title] of pyKeys) assert.equal(PREFS[k].title, title, `${k}'s title matches`);
const hudDefaults = /const UI_PREF_DEFAULTS = (\{[^}]*\});/.exec(hud)[1].replace(/(\w+):/g, '"$1":');
assert.deepEqual(JSON.parse(hudDefaults), Object.fromEntries(Object.entries(PREFS).map(([k, v]) => [k, v.on])));
assert.match(hud, /saveUiPref\(String\(route\.ui_pref\.key \|\| ""\), route\.ui_pref\.on\);/, "a sentence in chat changes this computer's switch");
const settings = read("jarvis-desktop/src/settings.html");
assert.match(settings, /<section class="card" id="chat-helpers">/);
assert.match(settings, /src="ui-prefs-settings\.js"/);
console.log("ok    the backend, the main window and Settings list the same switches");

const main = read("jarvis-desktop/src/main.js");
assert.match(main, /state\.answerButtons && readPref\("answer_buttons"\)/, "the quick bar obeys the answer-buttons switch");
assert.match(main, /const uiPref = uiPrefFromRoute\(state\.turnRoute\);\n  if \(uiPref\) savePref\(uiPref\.key, uiPref\.on\);/,
  "a sentence asked in the quick bar changes this computer's switch");
console.log("ok    the quick bar obeys the switches and applies a sentence's change");
