/**
 * Settings -> "Lock private files" (2026-12-11, DEF-055; jarvis_lock_card.py,
 * GET/POST /api/lock).
 *
 * One row per lockable file (memory, reminders, habits, mood, receipts, the
 * corrections notebook): its name, the PC's own sentence about its state and ONE
 * button, "Lock" or "Unlock". TWO Rust commands (src-tauri/src/lock_settings.rs):
 * get_lock_settings and request_lock_change {file, change}.
 *
 * A button only ASKS. The PC raises ONE approval card and changes nothing unless a
 * person says yes, and even then makes the change the next time Atlas starts - so
 * this page never says "locked" because of a click: it paints the PC's own answer,
 * and while a card waits it re-reads (settings-live.js) until the PC answers.
 *
 * Above the rows it draws the PC's `notes`: whether there is a fresh backup (a lock
 * is refused without one) and whether Windows drive encryption is on.
 *
 * @module lock-settings
 */

import { liveRow } from "./settings-live.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const $ = (id) => document.getElementById(id);

export function problemWords(error) {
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
let live = null;

/** The words and the one button a row shows, from the PC's own row. */
export function rowPlan(file) {
  const change = file.locked ? "unlock" : "lock";
  const canAct = file.locked ? file.can_unlock === true : file.can_lock === true;
  return {
    change,
    label: file.locked ? "Unlock…" : "Lock…",
    enabled: canAct,
    state: file.locked ? "Locked" : file.state === "missing" ? "Not created yet" : "Not locked",
  };
}

export function paint(state, message, mood) {
  view = state;
  const box = $("lf-rows");
  const line = $("lf-status");
  const notes = $("lf-notes");
  if (notes) {
    // The PC's own sentences (a backup first, drive encryption): drawn as they came.
    const said = state.available !== false && Array.isArray(state.notes) ? state.notes : [];
    notes.replaceChildren(...said.filter((n) => typeof n === "string" && n).map((n) => node("p", "note", n)));
  }
  if (box) {
    box.replaceChildren();
    if (state.available !== false) {
      for (const file of state.files || []) {
        const plan = rowPlan(file);
        const row = node("div", "row");
        row.dataset.file = file.id;
        const name = node("span", "label", `${file.title} – ${plan.state}`);
        const said = node("span", "note", file.said || "");
        const button = node("button", "btn", plan.label);
        button.type = "button";
        button.disabled = busy || !plan.enabled;
        button.addEventListener("click", () => ask(file.id, plan.change));
        row.append(name, said, button);
        box.append(row);
      }
    }
  }
  if (!line) return;
  if (state.available === false) {
    line.textContent = state.why || "Locking files is not available on this PC.";
    line.dataset.mood = "bad";
    return;
  }
  const library = state.library === false
    ? "The lock library is not installed on this PC yet, so nothing can be locked. "
    : "";
  line.textContent = message || library;
  line.dataset.mood = message ? mood || "ok" : library ? "bad" : "ok";
}

export async function load() {
  try {
    if (!IS_TAURI) throw new Error("no desktop backend");
    paint(await TAURI.core.invoke("get_lock_settings"));
  } catch (error) {
    paint({ available: false, why: problemWords(error) });
  }
}

export async function ask(file, change) {
  if (busy) return;
  busy = true;
  paint(view || { available: true, files: [] }, "Asking…");
  try {
    const out = await TAURI.core.invoke("request_lock_change", { file, change });
    paint(out.view || view, String((out && out.message) || "Done."), "ok");
    // A card is waiting on the PC: re-read every few seconds until it is answered.
    if (out && out.waiting === true && live) live.hold();
  } catch (error) {
    paint(view || { available: true, files: [] }, problemWords(error), "bad");
  } finally {
    busy = false;
    if (view) paint(view, $("lf-status") && $("lf-status").textContent, $("lf-status") && $("lf-status").dataset.mood);
  }
}

if ($("lf-rows")) {
  live = liveRow({ read: load, kinds: null });
}
