/**
 * Settings -> "Allow, ask or block" (the owner's "Start all 5" of
 * 2026-12-19, item 5). The DOM half; the words and every decision are in
 * action-rules.js, which is pure and tested on plain Node.
 *
 * Both go through the shared budget (invoke-budget.js `call`), so a command
 * that never answers is said, not waited on for ever.
 *
 * One read and one write, both through the "What asks first" commands
 * (src-tauri/src/asks_first.rs) - no new route on the PC, no new command:
 *  - get_asks_first: the same answer the "What asks first" card draws; every
 *    row carries its allow / ask / block choice from the PC.
 *  - set_asks_first {action, ask, choice}: one press. `ask: false` marks a
 *    press that shows an approval card (running freely, or unblocking), which
 *    Rust holds on a stale link as it always has; "Never" and plain "Ask first"
 *    are at once and never held.
 *
 * The phone's Mind shows the same screen (ActionRulesPlate.kt) in the same
 * words (net/ActionRules.kt).
 *
 * @module action-rules-settings
 */

import { announce, currentLink, linkWords, onEvent, onLink, onQueue } from "./jarvis-link.js";
import { choicesView, pressBody, readRules } from "./action-rules.js";
import { call } from "./invoke-budget.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const $ = (id) => document.getElementById(id);

const el = {
  section: $("action-rules"),
  state: $("ar-state"),
  body: $("ar-body"),
  groups: $("ar-groups"),
  status: $("ar-status"),
};

let screen = null;
let busy = false;

function node(tag, className, text) {
  const n = document.createElement(tag);
  if (className) n.className = className;
  if (text !== undefined) n.textContent = text;
  return n;
}

function live() {
  return linkWords(currentLink()).canAct;
}

/** An error in words, never a bridge error or JSON. */
function problemWords(error) {
  const said = String((error && error.message) || error || "").trim();
  if (!said || /[{}<>]|::|not allowed|undefined|null/i.test(said) || said.length > 400) {
    return "Could not ask Atlas. Try again in a moment, or restart Atlas Desktop.";
  }
  return said;
}

function say(text, tone) {
  if (!el.status) return;
  el.status.textContent = text;
  if (tone) el.status.dataset.tone = tone;
  else delete el.status.dataset.tone;
}

function paintRow(row) {
  const li = node("li", "sc-gpu");
  li.dataset.rule = row.id;
  li.append(node("span", "sc-gpu-name", row.title));
  const box = node("div", "choices");
  box.setAttribute("role", "group");
  box.setAttribute("aria-label", row.title);
  const lines = [];
  for (const c of choicesView(row, screen, live())) {
    const b = node("button", "choice", c.label);
    b.type = "button";
    b.dataset.choice = c.choice;
    b.setAttribute("aria-pressed", c.checked ? "true" : "false");
    b.disabled = busy || c.disabled;
    if (c.line) {
      b.title = c.line;
      if (!lines.includes(c.line)) lines.push(c.line);
    }
    if (!c.checked) b.addEventListener("click", () => press(row, c.choice, c.card));
    box.append(b);
  }
  li.append(box);
  for (const line of lines) li.append(node("span", "sc-gpu-role", line));
  return li;
}

function paint() {
  if (!el.section || !screen) return;
  if (!screen.available) {
    el.state.textContent = screen.why;
    el.body.hidden = true;
    return;
  }
  el.state.textContent = "";
  el.body.hidden = false;
  el.groups.replaceChildren(...screen.groups.map((g) => {
    const box = node("div", "af-group");
    box.append(node("h3", "subhead", g.title));
    const ul = node("ul", "sc-cards");
    ul.append(...g.rows.map(paintRow));
    box.append(ul);
    return box;
  }));
  if (screen.waiting) say(`Waiting for your approval card: ${screen.waiting.title}.`);
}

async function load() {
  if (!el.section) return;
  if (!IS_TAURI) {
    el.state.textContent = "Open this in Atlas Desktop to choose what Atlas may do.";
    return;
  }
  try {
    screen = readRules(await call("get_asks_first"));
  } catch (error) {
    el.state.textContent = problemWords(error);
    return;
  }
  paint();
}

async function press(row, choice, card) {
  if (busy) return;
  busy = true;
  paint();
  say(card ? "Asking for your approval…" : "Changing it…");
  try {
    const out = await call("set_asks_first", pressBody(row, choice, card), "action");
    const words = String((out && (out.message || out.error)) || "Done.");
    say(words, out && out.ok === false ? "bad" : "ok");
    announce(words);
  } catch (error) {
    say(problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await load();
}

onLink(() => paint());
// A card answered (or expired): a line may have changed. onQueue also
// delivers the current queue at once - the first read.
onQueue(() => load());
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) load();
});
onEvent((frame) => {
  if (frame && frame.kind === "lockdown") load();
});
