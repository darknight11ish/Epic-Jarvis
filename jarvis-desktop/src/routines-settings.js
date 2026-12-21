/**
 * Settings -> Routines (2026-12-13; backend jarvis_routines.py;
 * src-tauri/src/routines.rs).
 *
 * Two Rust commands, Settings only:
 *  - get_routines: the routines the owner saved by chat or Atlas Live, and
 *    whether "Run routines by name" is on - a read;
 *  - set_routines {change: {enabled}} or {change: {delete}}: the switch, or
 *    ONE routine deleted. At once, NO card and never held on a stale link: each
 *    step of a routine still raises its own card when it runs, and off keeps
 *    every routine (the prompt coach's shape, written down so "no card" stays
 *    a decision).
 *
 * Nothing here saves a routine: a routine is made by saying it, so every step
 * is a sentence the owner wrote. A PC without the route gets MISSING, byte for
 * byte Rust's `ROUTINES_MISSING`.
 *
 * The command names are written out at each call, so
 * tools/check_invoke_grants.py reads them at the call site.
 *
 * @module routines-settings
 */

import { announce } from "./jarvis-link.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const IN_WINDOW = typeof document !== "undefined";

export const MISSING =
  "Your PC's Atlas cannot show routines yet - run apply-patches.ps1 on the PC.";

/** An answer this page cannot draw, byte for byte Rust's UNREADABLE. */
const UNREADABLE =
  "Atlas answered, but not in a way this app can read. Update the backend by running apply-patches.ps1.";

export const SWITCH = "Run routines by name";

export const EMPTY =
  'No routines yet. Say "when I say movie night, turn on quiet hours, then set a timer for 2 hours" to make one.';

function words(v) {
  return typeof v === "string" ? v : "";
}

/**
 * The PC's answer, read. A routine needs a name and a list of steps; one
 * without them is dropped rather than drawn as a row that says nothing.
 */
export function readRoutines(answer) {
  const a = answer && typeof answer === "object" ? answer : {};
  if (a.available === false) {
    return { available: false, why: words(a.why) || MISSING, enabled: false, routines: [] };
  }
  if (typeof a.enabled !== "boolean" || !Array.isArray(a.routines)) {
    return { available: false, why: UNREADABLE, enabled: false, routines: [] };
  }
  const routines = [];
  for (const r of a.routines) {
    const name = words(r && r.name).trim();
    if (!name || !Array.isArray(r.steps)) continue;
    routines.push({ name, steps: r.steps.map(words).filter(Boolean) });
  }
  return { available: true, enabled: a.enabled, routines, said: words(a.said) };
}

/** One routine's line: its name and its steps, in order. */
export function routineLine(r) {
  return `"${r.name}": ${r.steps.join(", then ")}`;
}

function problemWords(error) {
  const said = String((error && error.message) || error || "").trim();
  if (!said || /[{}<>]|::|not allowed|undefined|null/i.test(said) || said.length > 400) {
    return "Try again in a moment, or restart Atlas Desktop.";
  }
  return said;
}

let view = null;
let busy = false;

function els() {
  const $ = (id) => document.getElementById(id);
  return {
    section: $("routines"),
    state: $("rt-state"),
    body: $("rt-body"),
    switchBox: $("rt-switch"),
    rows: $("rt-rows"),
    status: $("rt-status"),
  };
}

function say(target, line, tone) {
  if (!target) return;
  target.textContent = line;
  if (tone) target.dataset.tone = tone;
  else delete target.dataset.tone;
}

function paint() {
  const pc = els();
  if (!pc.section || !view) return;
  if (!view.available) {
    say(pc.state, view.why);
    pc.body.hidden = true;
    return;
  }
  pc.state.textContent = "";
  pc.body.hidden = false;
  // The switch is drawn here, like search everywhere's, from the PC's answer.
  const label = document.createElement("label");
  label.className = "toggle";
  const box = document.createElement("input");
  box.type = "checkbox";
  box.checked = view.enabled;
  box.disabled = busy;
  box.addEventListener("change", () => send({ enabled: box.checked }));
  const text = document.createElement("span");
  text.textContent = SWITCH;
  label.append(box, text);
  pc.switchBox.replaceChildren(label);
  pc.rows.replaceChildren();
  if (!view.routines.length) {
    const p = document.createElement("p");
    p.className = "note";
    p.textContent = EMPTY;
    pc.rows.append(p);
    return;
  }
  for (const r of view.routines) {
    const row = document.createElement("div");
    row.className = "row";
    const text = document.createElement("span");
    text.textContent = routineLine(r);
    const del = document.createElement("button");
    del.type = "button";
    del.className = "btn ghost small";
    del.textContent = "Delete";
    del.disabled = busy;
    del.setAttribute("aria-label", `Delete the ${r.name} routine`);
    del.addEventListener("click", () => send({ delete: r.name }));
    row.append(text, del);
    pc.rows.append(row);
  }
}

async function load() {
  const pc = els();
  if (!pc.section || !IS_TAURI) return;
  try {
    view = readRoutines(await TAURI.core.invoke("get_routines"));
  } catch (error) {
    say(pc.state, `Could not read it: ${problemWords(error)}`, "bad");
    return;
  }
  paint();
}

async function send(change) {
  const pc = els();
  if (busy || !pc.section) return;
  busy = true;
  paint();
  say(pc.status, "Sending…");
  try {
    const out = readRoutines(await TAURI.core.invoke("set_routines", { change }));
    const said = out.said || (change.delete ? `Deleted the "${change.delete}" routine.` : "Saved.");
    say(pc.status, said, "ok");
    announce(said);
    view = out;
  } catch (error) {
    // The PC did not take it: the page goes back to what the PC last said.
    say(pc.status, problemWords(error), "bad");
    announce(pc.status.textContent, "assertive");
  } finally {
    busy = false;
  }
  await load();
}

if (IN_WINDOW) {
  load();
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) load();
  });
}
