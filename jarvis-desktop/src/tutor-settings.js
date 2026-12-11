/**
 * Settings -> "How Jarvis talks" -> "Teaching" (2026-12-09; jarvis_tutor_prefs.py,
 * GET/POST /api/tutor-settings).
 *
 * Four choices for "teach me": how big each piece is, how many hints before Atlas
 * tells you the answer, how deep it goes, and (2026-12-11) how much to cover - Quick,
 * Normal or Deep, which also sizes quizzes and study notes. TWO Rust commands
 * (src-tauri/src/tutor_settings.rs): get_tutor_settings and set_tutor_settings
 * {chunk | hints | depth | length}. The labels are the PC's own words, the value is the
 * PC's (no copy here), cardless both ways, and it never changes how strictly an
 * answer is marked. The state is painted from the PC's answer, never from the click.
 *
 * @module tutor-settings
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
  const box = $("ts-groups");
  const line = $("ts-status");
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
          radio.name = `ts-${setting.key}`;
          radio.value = c.id;
          radio.checked = c.id === setting.value;
          radio.disabled = busy;
          radio.dataset.live = "true";
          radio.addEventListener("change", () => {
            if (radio.checked) save({ [setting.key]: c.id });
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
    line.textContent = state.why || "Teaching settings are not available on this PC.";
    line.dataset.mood = "bad";
    return;
  }
  line.textContent = message || "";
  line.dataset.mood = mood || "ok";
}

async function load() {
  try {
    if (!IS_TAURI) throw new Error("no desktop backend");
    paint(await TAURI.core.invoke("get_tutor_settings"));
  } catch (error) {
    paint({ available: false, why: problemWords(error) });
  }
}

async function save(change) {
  if (busy) return;
  busy = true;
  paint(view || { available: true, settings: [] }, "Sending\u2026");
  try {
    const out = await TAURI.core.invoke("set_tutor_settings", change);
    paint(out, String((out && out.said) || "Done."), "ok");
  } catch (error) {
    paint(view || { available: true, settings: [] }, problemWords(error), "bad");
    try {
      paint(await TAURI.core.invoke("get_tutor_settings"));
    } catch (ignored) {
      paint({ available: false, why: problemWords(error) });
    }
  } finally {
    busy = false;
    if (view) paint(view);
  }
}

if ($("ts-groups")) {
  liveRow({ read: load, kinds: null });
}
