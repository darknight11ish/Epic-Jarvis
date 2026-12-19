/**
 * Settings -> Hands off, you take over (2026-12-19; backend
 * jarvis_hands_off.py; src-tauri/src/hands_off.rs).
 *
 * Two Rust commands, Settings only:
 *  - get_hands_off: whether Hands off is on, and what happens after a
 *    takeover ("ask" or "resume") - a read;
 *  - set_hands_off {change: {enabled?, after?}}: one change. At once, NO card
 *    and never held on a stale link: ON only adds a way for the owner to stop
 *    Atlas, and "carry on by itself" only continues the job he approved.
 *
 * The listening is the PC backend's, only while a job runs. A PC without the
 * route gets MISSING, byte for byte Rust's `HANDS_OFF_MISSING`.
 *
 * The command names are written out at each call, so
 * tools/check_invoke_grants.py reads them at the call site.
 *
 * @module hands-off-settings
 */

import { announce } from "./jarvis-link.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const IN_WINDOW = typeof document !== "undefined";

export const MISSING =
  "Your PC's Atlas cannot do Hands off yet - run apply-patches.ps1 on the PC.";

/** An answer this page cannot draw, byte for byte Rust's UNREADABLE. */
const UNREADABLE =
  "Atlas answered, but not in a way this app can read. Update the backend by running apply-patches.ps1.";

export const SWITCH = "Hands off, you take over";

/** The two answers after a takeover, in the PC's own words. */
export const AFTER = [
  { id: "ask", label: "Ask me first" },
  { id: "resume", label: "Carry on by itself" },
];

function words(v) {
  return typeof v === "string" ? v : "";
}

/** The PC's answer, read. No `enabled` is never drawn as off. */
export function readHandsOff(answer) {
  const a = answer && typeof answer === "object" ? answer : {};
  if (a.available === false) {
    return { available: false, why: words(a.why) || MISSING, enabled: false, after: "ask" };
  }
  if (typeof a.enabled !== "boolean" || !AFTER.some((c) => c.id === a.after)) {
    return { available: false, why: UNREADABLE, enabled: false, after: "ask" };
  }
  return { available: true, enabled: a.enabled, after: a.after, said: words(a.said) };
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
    section: $("hands-off"),
    state: $("hof-state"),
    body: $("hof-body"),
    switchBox: $("hof-switch"),
    after: $("hof-after"),
    status: $("hof-status"),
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
  const buttons = AFTER.map((c) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "choice";
    b.textContent = c.label;
    b.disabled = busy;
    b.setAttribute("aria-pressed", String(view.after === c.id));
    b.addEventListener("click", () => {
      if (view.after !== c.id) send({ after: c.id });
    });
    return b;
  });
  pc.after.replaceChildren(...buttons);
}

async function load() {
  const pc = els();
  if (!pc.section || !IS_TAURI) return;
  try {
    view = readHandsOff(await TAURI.core.invoke("get_hands_off"));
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
    const out = readHandsOff(await TAURI.core.invoke("set_hands_off", { change }));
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
