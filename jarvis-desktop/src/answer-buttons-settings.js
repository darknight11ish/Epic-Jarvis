/**
 * Settings -> "How Jarvis talks" -> "Answer buttons" (2026-12-15;
 * jarvis_answer_buttons.py, GET/POST /api/answer-buttons).
 *
 * Eight choices for the tap-to-answer buttons Atlas puts under an answer that
 * asks you to choose: on or off, how many options, how much each option says,
 * whether Atlas marks its own pick, how often it offers choices, the
 * "Something else" button, which questions get buttons, and the layout. TWO
 * Rust commands (src-tauri/src/answer_buttons_settings.rs): get_answer_buttons
 * and set_answer_buttons {key, value}. The labels and values are the PC's own,
 * cardless both ways; a button only ever types an answer, it never approves.
 * The state is painted from the PC's answer, never from the click.
 *
 * @module answer-buttons-settings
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
  const box = $("ab-groups");
  const line = $("ab-status");
  if (box) {
    box.replaceChildren();
    if (state.available !== false) {
      for (const setting of state.settings || []) {
        const set = node("fieldset", "theme-list");
        set.append(node("legend", "label", setting.title));
        for (const c of setting.choices || []) {
          const row = node("label", "theme-row");
          row.dataset.choice = c.id;
          const radio = document.createElement("input");
          radio.type = "radio";
          radio.name = `ab-${setting.key}`;
          radio.value = c.id;
          radio.checked = c.id === setting.value;
          radio.disabled = busy;
          radio.dataset.live = "true";
          radio.addEventListener("change", () => {
            if (radio.checked) save({ key: setting.key, value: c.id });
          });
          const text = node("span", "theme-text");
          text.append(node("span", "theme-name", c.label));
          const tick = node("span", "theme-check", "\u2713");
          tick.setAttribute("aria-hidden", "true");
          row.append(radio, text, tick);
          set.append(row);
        }
        box.append(set);
      }
    }
  }
  if (!line) return;
  if (state.available === false) {
    line.textContent = state.why || "Answer button settings are not available on this PC.";
    line.dataset.mood = "bad";
    return;
  }
  line.textContent = message || "";
  line.dataset.mood = mood || "ok";
}

async function load() {
  try {
    if (!IS_TAURI) throw new Error("no desktop backend");
    paint(await TAURI.core.invoke("get_answer_buttons"));
  } catch (error) {
    paint({ available: false, why: problemWords(error) });
  }
}

async function save(change) {
  if (busy) return;
  busy = true;
  paint(view || { available: true, settings: [] }, "Sending\u2026");
  try {
    const out = await TAURI.core.invoke("set_answer_buttons", change);
    paint(out, String((out && out.said) || "Done."), "ok");
  } catch (error) {
    paint(view || { available: true, settings: [] }, problemWords(error), "bad");
    try {
      paint(await TAURI.core.invoke("get_answer_buttons"));
    } catch (ignored) {
      paint({ available: false, why: problemWords(error) });
    }
  } finally {
    busy = false;
    if (view) paint(view);
  }
}

if ($("ab-groups")) {
  liveRow({ read: load, kinds: null });
}
