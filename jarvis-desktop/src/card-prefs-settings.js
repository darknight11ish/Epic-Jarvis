/**
 * Settings -> "Approval cards" (the owner's request of 2026-10-09;
 * backend/jarvis_card_summary.py, GET/POST /api/card-prefs). The phone's same
 * row is ui/screens/ApprovalCardsPlate.kt.
 *
 * The PC's own words for each: start short or always show everything, then
 * where the risk rating sits, the risk reasons, text size and the AI note, and
 * a reset. Nothing here can hide anything essential. Cosmetic, so no card and
 * no stale-link hold. TWO Rust commands (src-tauri/src/card_prefs.rs):
 * get_card_prefs and set_card_prefs {key, value}. The page paints the PC's answer,
 * never its own click.
 *
 * @module card-prefs-settings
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

function paint(state, message, mood) {
  view = state;
  const box = $("cp-choices");
  const line = $("cp-status");
  if (box) {
    box.replaceChildren();
    if (state.available !== false) {
      for (const c of state.choices || []) {
        const row = node("label", "theme-row");
        row.dataset.choice = c.id;
        const radio = document.createElement("input");
        radio.type = "radio";
        radio.name = "cp-mode";
        radio.value = c.id;
        radio.checked = c.id === state.mode;
        radio.disabled = busy;
        radio.dataset.live = "true";
        radio.addEventListener("change", () => {
          if (radio.checked) save("mode", c.id);
        });
        const text = node("span", "theme-text");
        text.append(node("span", "theme-name", c.label), node("span", "note", c.detail));
        const tick = node("span", "theme-check", "\u2713");
        tick.setAttribute("aria-hidden", "true");
        row.append(radio, text, tick);
        box.append(row);
      }
    }
  }
  paintOptions(state);
  if (!line) return;
  if (state.available === false) {
    line.textContent = state.why || "This setting is not available on this PC.";
    line.dataset.mood = "bad";
    return;
  }
  line.textContent = message || "";
  line.dataset.mood = mood || "ok";
}

/** The other card settings, one labelled list each, then the reset. */
function paintOptions(state) {
  const box = $("cp-options");
  if (!box) return;
  box.replaceChildren();
  if (state.available === false || !Array.isArray(state.options)) return;
  for (const o of state.options) {
    const label = node("label", "cp-option", `${o.title} `);
    const pick = document.createElement("select");
    pick.disabled = busy;
    pick.dataset.live = "true";
    pick.dataset.option = o.id;
    for (const c of o.choices || []) {
      const opt = node("option", "", c.label);
      opt.value = c.id;
      opt.selected = c.id === o.value;
      pick.append(opt);
    }
    pick.addEventListener("change", () => save(o.id, pick.value));
    label.append(pick);
    box.append(label);
  }
  if (state.essentials) box.append(node("p", "note", state.essentials));
  const reset = node("button", "btn ghost", state.reset_label || "Reset card settings");
  reset.type = "button";
  reset.disabled = busy;
  reset.dataset.live = "true";
  reset.addEventListener("click", () => save("reset", "true"));
  box.append(reset);
}

async function load() {
  try {
    if (!IS_TAURI) throw new Error("no desktop backend");
    paint(await TAURI.core.invoke("get_card_prefs"));
  } catch (error) {
    paint({ available: false, why: problemWords(error) });
  }
}

async function save(key, value) {
  if (busy) return;
  busy = true;
  paint(view || { available: true, choices: [] }, "Sending\u2026");
  try {
    const out = await TAURI.core.invoke("set_card_prefs", { key, value });
    const next = (out && out.view) || (await TAURI.core.invoke("get_card_prefs"));
    busy = false;
    paint(next, String((out && out.said) || "Done."), "ok");
  } catch (error) {
    busy = false;
    await load();
    if (view && view.available !== false) paint(view, problemWords(error), "bad");
  }
}

if ($("cp-choices")) {
  liveRow({ read: load, kinds: null });
}
