/**
 * Settings -> Notifications -> "Check-ins you write yourself" (2026-12-12;
 * jarvis_checkin_list.py, GET/POST /api/checkin-list).
 *
 * A short list, in the owner's own words, of things for Atlas to keep an eye on
 * ("email from Sam", "my habits", "approval cards waiting"). Every few hours Atlas
 * looks at the ones it knows how to check and leaves a note in its inbox when one
 * comes up. TWO Rust commands (src-tauri/src/checkin_list.rs): get_checkin_list
 * and change_checkin_list {action, value}.
 *
 * THE VALUE IS THE PC'S, NOT THIS WINDOW'S. A chat or Atlas Live sentence ("add
 * my habits to my check-in list", "turn off my check-in list") changes the SAME
 * list this card shows. The switch is painted from the PC's answer, never from
 * the click: turning it ON raises ONE approval card on the PC and the switch
 * stays off until a person says yes, so this card says "waiting" and re-reads
 * (settings-live.js) until the PC answers. Turning it OFF is at once.
 *
 * @module checkin-list-settings
 */

import { liveRow } from "./settings-live.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const $ = (id) => document.getElementById(id);

/** How often, in the words the choice list shows. The PC's own choices win. */
export function everyWords(n) {
  return n === 1 ? "Every hour" : n === 24 ? "Once a day" : `Every ${n} hours`;
}

export function problemWords(error) {
  const said = String((error && error.message) || error || "").trim();
  if (!said || /[{}<>]|::|not allowed|undefined|null/i.test(said) || said.length > 400) {
    return "Try again in a moment, or restart Atlas Desktop.";
  }
  return said;
}

/** The line under the switch, from the PC's own state. */
export function stateWords(list) {
  if (!list || typeof list !== "object") return "";
  if (list.waiting === true) {
    return "Waiting for your approval card in the Atlas bar. The list stays off until you say yes.";
  }
  if (list.enabled === true) {
    return `On. Atlas looks ${everyWords(list.every_hours).toLowerCase()}, except in your quiet hours and during Lockdown.`;
  }
  return "Off. Nothing on the list is checked. Turning it on asks you once on a card.";
}

function node(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined) el.textContent = text;
  return el;
}

let busy = false;
let view = null;
let live = null;

/** Paint the whole card from the PC's answer. */
export function paint(state, message, mood) {
  view = state;
  const list = state && state.checkin_list;
  const sw = $("cl-switch");
  const detail = $("cl-detail");
  const rows = $("cl-rows");
  const every = $("cl-every");
  const line = $("cl-status");
  const unavailable = !list || state.available === false;
  if (sw) {
    const on = Boolean(list && list.enabled === true);
    const waiting = Boolean(list && list.waiting === true);
    sw.textContent = on ? "Turn off" : waiting ? "Waiting for your yes…" : "Turn on…";
    sw.dataset.on = on ? "true" : "false";
    sw.disabled = busy || unavailable || (waiting && !on);
  }
  if (detail) detail.textContent = unavailable ? "" : stateWords(list);
  if (every) {
    every.replaceChildren();
    for (const n of (list && list.every_choices) || []) {
      const opt = node("option", "", everyWords(n));
      opt.value = String(n);
      opt.selected = n === list.every_hours;
      every.append(opt);
    }
    every.disabled = busy || unavailable;
  }
  if (rows) {
    rows.replaceChildren();
    for (const item of (list && list.items) || []) {
      const row = node("div", "row");
      row.dataset.item = item.id;
      const name = node("span", "label", item.text);
      const what = node("span", "note", item.what || "");
      const button = node("button", "btn", "Remove");
      button.type = "button";
      button.disabled = busy;
      button.addEventListener("click", () => change("remove", item.id));
      row.append(name, what, button);
      rows.append(row);
    }
    if (list && (list.items || []).length === 0) {
      rows.append(node("p", "note", "Nothing on the list yet."));
    }
  }
  for (const id of ["cl-add", "cl-add-text", "cl-run"]) {
    const el = $(id);
    if (el) el.disabled = busy || unavailable;
  }
  if (!line) return;
  if (unavailable) {
    line.textContent = (state && state.why) || "The check-in list is not available on this PC.";
    line.dataset.mood = "bad";
    return;
  }
  line.textContent = message || "";
  line.dataset.mood = mood || "ok";
}

export async function load() {
  try {
    if (!IS_TAURI) throw new Error("no desktop backend");
    paint(await TAURI.core.invoke("get_checkin_list"));
  } catch (error) {
    paint({ available: false, why: problemWords(error) });
  }
}

/** ONE change through the PC. Nothing here decides; the PC answers. */
export async function change(action, value) {
  if (busy) return;
  busy = true;
  if (view) paint(view, action === "run" ? "Looking…" : "Saving…");
  try {
    const out = await TAURI.core.invoke("change_checkin_list", { action, value });
    const list = out && out.checkin_list;
    paint({ checkin_list: list }, String((out && out.message) || "Done."), "ok");
    if (out && out.waiting === true && live) live.hold();
  } catch (error) {
    if (view) paint(view, problemWords(error), "bad");
  } finally {
    busy = false;
    const line = $("cl-status");
    if (view) paint(view, line && line.textContent, line && line.dataset.mood);
  }
}

if ($("cl-switch")) {
  $("cl-switch").addEventListener("click", () => {
    const list = view && view.checkin_list;
    change("enabled", !(list && list.enabled === true));
  });
  $("cl-every").addEventListener("change", (e) => change("every_hours", Number(e.target.value)));
  $("cl-add").addEventListener("click", () => {
    const box = $("cl-add-text");
    const text = String((box && box.value) || "").trim();
    if (!text) return;
    if (box) box.value = "";
    change("add", text);
  });
  $("cl-run").addEventListener("click", () => change("run", true));
  live = liveRow({ read: load, kinds: null });
}
