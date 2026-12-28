/**
 * Settings -> Show me where to click (2026-12-13; backend jarvis_show_where.py;
 * src-tauri/src/show_where.rs).
 *
 * Two Rust commands, Settings only:
 *  - get_show_where: whether "Show me where to click" is on - a read;
 *  - set_show_where {change: {enabled}}: the switch. At once, NO card and
 *    never held on a stale link: it only reads one window when the owner asks,
 *    and it never clicks (the prompt coach's shape, written down so "no card"
 *    stays a decision).
 *
 * Finding and outlining a button is asked in chat or Atlas Live, never here.
 * A PC without the route gets MISSING, byte for byte Rust's
 * `SHOW_WHERE_MISSING`.
 *
 * The command names are written out at each call, so
 * tools/check_invoke_grants.py reads them at the call site.
 *
 * @module show-where-settings
 */

import { announce } from "./jarvis-link.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const IN_WINDOW = typeof document !== "undefined";

export const MISSING =
  "Your PC's Atlas cannot show where to click yet - run apply-patches.ps1 on the PC.";

/** An answer this page cannot draw, byte for byte Rust's UNREADABLE. */
const UNREADABLE =
  "Atlas answered, but not in a way this app can read. Update the backend by running apply-patches.ps1.";

export const SWITCH = "Show me where to click";
export const POINT_SWITCH = "Pointing and notes on screen";
export const TARGETS_SWITCH = "Show targets before clicking";

function words(v) {
  return typeof v === "string" ? v : "";
}

/** The PC's answer, read. No `enabled` is never drawn as off. */
export function readShowWhere(answer) {
  const a = answer && typeof answer === "object" ? answer : {};
  if (a.available === false) {
    return { available: false, why: words(a.why) || MISSING, enabled: false };
  }
  if (typeof a.enabled !== "boolean") {
    return { available: false, why: UNREADABLE, enabled: false };
  }
  // A PC from before pointing has no `point`: that switch is then not drawn.
  const point = typeof a.point === "boolean" ? a.point : null;
  const targets = typeof a.targets === "boolean" ? a.targets : null;
  return { available: true, enabled: a.enabled, point, targets, said: words(a.said) };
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
    section: $("show-where"),
    state: $("sw-state"),
    body: $("sw-body"),
    switchBox: $("sw-switch"),
    status: $("sw-status"),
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
  // The switches are drawn here from the PC's answer, like the routines card's.
  const rows = [toggle(SWITCH, view.enabled, (on) => send({ enabled: on }))];
  if (view.point !== null) {
    rows.push(toggle(POINT_SWITCH, view.point, (on) => send({ point: on })));
  }
  if (view.targets !== null) {
    rows.push(toggle(TARGETS_SWITCH, view.targets, (on) => send({ targets: on })));
  }
  pc.switchBox.replaceChildren(...rows);
}

function toggle(name, on, change) {
  const label = document.createElement("label");
  label.className = "toggle";
  const box = document.createElement("input");
  box.type = "checkbox";
  box.checked = on;
  box.disabled = busy;
  box.addEventListener("change", () => change(box.checked));
  const text = document.createElement("span");
  text.textContent = name;
  label.append(box, text);
  return label;
}

async function load() {
  const pc = els();
  if (!pc.section || !IS_TAURI) return;
  try {
    view = readShowWhere(await TAURI.core.invoke("get_show_where"));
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
    const out = readShowWhere(await TAURI.core.invoke("set_show_where", { change }));
    const said = out.said || "Saved.";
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
