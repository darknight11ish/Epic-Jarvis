/**
 * Settings -> "How Jarvis talks" -> "Warm up while I type" (2026-12-21;
 * jarvis_warm_ahead.py, GET/POST /api/warm-ahead). Off or On, in the PC's own
 * words. The value is the PC's: a chat sentence changes the same one.
 *
 * @module warm-ahead-settings
 */

import { liveRow } from "./settings-live.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const $ = (id) => document.getElementById(id);

let busy = false;
let view = null;

function problemWords(error) {
  const said = String((error && error.message) || error || "").trim();
  if (!said || /[{}<>]|::|not allowed|undefined|null/i.test(said) || said.length > 400) {
    return "Try again in a moment, or restart Atlas Desktop.";
  }
  return said;
}

const CHOICES = [
  { on: false, label: "Off" },
  { on: true, label: "On" },
];

function node(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined) el.textContent = text;
  return el;
}

function paint(state, message, mood) {
  view = state;
  const box = $("wa-choices");
  const line = $("wa-status");
  const detail = $("wa-detail");
  if (detail && state.detail) detail.textContent = state.detail;
  if (box) {
    box.replaceChildren();
    if (state.available !== false) {
      for (const c of CHOICES) {
        const row = node("label", "theme-row");
        const radio = document.createElement("input");
        radio.type = "radio";
        radio.name = "wa-on";
        radio.checked = (state.on === true) === c.on;
        radio.disabled = busy;
        radio.dataset.live = "true";
        radio.addEventListener("change", () => {
          if (radio.checked) save(c.on);
        });
        const text = node("span", "theme-text");
        text.append(node("span", "theme-name", c.label));
        const tick = node("span", "theme-check", "✓");
        tick.setAttribute("aria-hidden", "true");
        row.append(radio, text, tick);
        box.append(row);
      }
    }
  }
  if (!line) return;
  if (state.available === false) {
    line.textContent = state.why || "This setting is not available on this PC.";
    line.dataset.mood = "bad";
    return;
  }
  line.textContent = message || "";
  line.dataset.mood = mood || "ok";
}

async function load() {
  try {
    if (!IS_TAURI) throw new Error("no desktop backend");
    paint(await TAURI.core.invoke("get_warm_ahead"));
  } catch (error) {
    paint({ available: false, why: problemWords(error) });
  }
}

async function save(on) {
  if (busy) return;
  busy = true;
  paint(view || { on: !on }, "Sending…");
  try {
    const out = await TAURI.core.invoke("set_warm_ahead", { on });
    paint(out, String((out && out.said) || "Done."));
  } catch (error) {
    try {
      paint(await TAURI.core.invoke("get_warm_ahead"), problemWords(error), "bad");
    } catch (ignored) {
      paint({ available: false, why: problemWords(error) });
    }
  } finally {
    busy = false;
    if (view) paint(view, $("wa-status")?.textContent, $("wa-status")?.dataset.mood);
  }
}

if ($("wa-choices")) {
  liveRow({ read: load, kinds: null });
}
