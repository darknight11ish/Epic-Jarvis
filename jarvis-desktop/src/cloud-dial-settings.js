/**
 * Settings -> "Cloud dial" (2026-12-08; jarvis_presets.py, GET/POST
 * /api/cloud-dial).
 *
 * Four positions, each with the PC's own name and words, and under them the
 * newest sends: when, which service and model, why it was allowed and how long
 * it was. Never the text.
 *
 * TWO Rust commands (src-tauri/src/cloud_dial.rs), Settings window only:
 * get_cloud_dial and set_cloud_dial {mode}. A looser position raises the PC's
 * ONE approval card; a tighter one is instant.
 *
 * The dot is painted from the PC's answer, never from the click: a refused or
 * expired card leaves it where the PC says it is.
 *
 * @module cloud-dial-settings
 */

import { liveRow } from "./settings-live.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const $ = (id) => document.getElementById(id);

function problemWords(error) {
  const said = String((error && error.message) || error || "").trim();
  if (!said || /[{}<>]|::|not allowed|undefined|null/i.test(said) || said.length > 400) {
    return "Try again in a moment, or restart Atlas Desktop.";
  }
  return said;
}

function node(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined) el.textContent = text;
  return el;
}

let busy = false;
let view = null;

function sendLine(row) {
  const when = new Date(Number(row.at || 0) * 1000).toLocaleString();
  const where = [row.service, row.model].filter(Boolean).join(", ");
  const length = row.words ? `${row.words} words`
    : row.chars ? `${row.chars} characters` : "";
  return [when, where, row.what, row.how, length].filter(Boolean).join(" - ");
}

function paintSends(state) {
  const list = $("cd-sends");
  const none = $("cd-sends-none");
  if (!list || !none) return;
  list.replaceChildren();
  const rows = Array.isArray(state.sends) ? state.sends : [];
  for (const row of rows) list.append(node("li", "note", sendLine(row)));
  none.hidden = rows.length > 0 || state.available === false;
}

function paint(state, message, mood) {
  view = state;
  paintSends(state);
  const box = $("cd-choices");
  const line = $("cd-status");
  if (box) {
    box.replaceChildren();
    for (const c of state.available === false ? [] : state.modes || []) {
      const row = node("label", "theme-row");
      row.dataset.choice = c.mode;
      const radio = document.createElement("input");
      radio.type = "radio";
      radio.name = "cd-mode";
      radio.value = c.mode;
      radio.checked = c.mode === state.mode;
      radio.disabled = busy;
      radio.dataset.live = "true";
      radio.addEventListener("change", () => {
        if (radio.checked) save(c.mode);
      });
      const text = node("span", "theme-text");
      text.append(node("span", "theme-name", c.name), node("span", "theme-blurb", c.words));
      const tick = node("span", "theme-check", "✓");
      tick.setAttribute("aria-hidden", "true");
      row.append(radio, text, tick);
      box.append(row);
    }
  }
  if (!line) return;
  if (state.available === false) {
    line.textContent = state.why || "The cloud dial is not available on this PC.";
    line.dataset.mood = "bad";
    return;
  }
  line.textContent = message || state.why || `Now: ${state.name}`;
  line.dataset.mood = mood || "ok";
}

async function load() {
  // A change waiting on its card keeps its own words until the PC answers.
  if (busy) return;
  try {
    if (!IS_TAURI) throw new Error("no desktop backend");
    paint(await TAURI.core.invoke("get_cloud_dial"));
  } catch (error) {
    paint({ available: false, why: problemWords(error) });
  }
}

async function save(mode) {
  if (busy) return;
  busy = true;
  paint(view, "Sending. A looser position waits for you to answer its approval card.");
  let message = "";
  let mood = "ok";
  try {
    const out = await TAURI.core.invoke("set_cloud_dial", { mode });
    message = String((out && (out.message || out.error)) || "Done.");
    mood = out && out.ok === false ? "bad" : "ok";
  } catch (error) {
    message = problemWords(error);
    mood = "bad";
  }
  busy = false;
  try {
    paint(await TAURI.core.invoke("get_cloud_dial"), message, mood);
  } catch (error) {
    paint({ available: false, why: problemWords(error) });
  }
}

if ($("cd-choices")) {
  liveRow({ read: load, kinds: null });
}
