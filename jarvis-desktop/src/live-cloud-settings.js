/**
 * Settings -> Voice -> "Atlas Live and the cloud" (2026-12-19;
 * jarvis_live_cloud.py, GET/POST /api/live/cloud).
 *
 * The owner's picks: every Live choice is a setting, and all four free cloud
 * routes are options. Four groups, each drawn from the PC's own words:
 *  - where Live thinks: this PC only, a free cloud brain (words only), or the
 *    free brain plus a few cents per hard question;
 *  - who hears and answers: this PC's voice, or Gemini's free Live voice;
 *  - how a cloud question is approved: a tap every time, one tap per Live
 *    session, or a standing setting;
 *  - when Atlas may speak up: never, only at your pauses, or mid-sentence for
 *    something urgent.
 *
 * TWO Rust commands (src-tauri/src/live_cloud.rs), Settings window only:
 * get_live_cloud and set_live_cloud {setting, choice}. Toward more cloud the
 * PC raises its ONE approval card and writes nothing before the yes, so a
 * change can take as long as the owner takes to answer; toward less is
 * instant. The value is the PC's: a chat sentence changes the same one.
 *
 * The state is painted from the PC's answer, never from the click. Live turns
 * do not use these settings yet, and the PC's own sentence (`wired_words`)
 * says so under the groups.
 *
 * @module live-cloud-settings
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

/** The groups the PC sent, or [] for a state this page cannot draw. */
export function groupsOf(state) {
  if (!state || state.available === false || !Array.isArray(state.settings)) return [];
  return state.settings.filter((g) => g && typeof g.id === "string" && Array.isArray(g.choices));
}

function paint(state, message, mood) {
  view = state;
  const box = $("lc-groups");
  const line = $("lc-status");
  const wired = $("lc-wired");
  if (box) {
    box.replaceChildren();
    for (const g of groupsOf(state)) {
      const set = node("fieldset", "theme-list");
      set.append(node("legend", "label", g.label || g.id));
      for (const c of g.choices) {
        const row = node("label", "theme-row");
        row.dataset.choice = c.id;
        const radio = document.createElement("input");
        radio.type = "radio";
        radio.name = `lc-${g.id}`;
        radio.value = c.id;
        radio.checked = c.id === g.choice;
        radio.disabled = busy;
        radio.dataset.live = "true";
        radio.addEventListener("change", () => {
          if (radio.checked) save(g.id, c.id);
        });
        const text = node("span", "theme-text");
        text.append(node("span", "theme-name", c.words || c.id));
        const tick = node("span", "theme-check", "✓");
        tick.setAttribute("aria-hidden", "true");
        row.append(radio, text, tick);
        set.append(row);
      }
      box.append(set);
    }
  }
  if (wired) {
    wired.textContent = state && state.wired === false ? String(state.wired_words || "") : "";
  }
  if (!line) return;
  if (!state || state.available === false) {
    line.textContent = (state && state.why) || "Live's cloud settings are not available on this PC.";
    line.dataset.mood = "bad";
    return;
  }
  line.textContent = message || "";
  line.dataset.mood = mood || "ok";
}

async function load() {
  try {
    if (!IS_TAURI) throw new Error("no desktop backend");
    paint(await TAURI.core.invoke("get_live_cloud"));
  } catch (error) {
    paint({ available: false, why: problemWords(error) });
  }
}

async function save(setting, choice) {
  if (busy) return;
  busy = true;
  paint(view || { settings: [] }, "Sending… a change toward more cloud waits for your approval card.");
  try {
    const out = await TAURI.core.invoke("set_live_cloud", { setting, choice });
    const said = String((out && (out.said || out.error)) || "Done.");
    paint((out && out.state) || view, said, out && out.ok === false ? "bad" : "ok");
  } catch (error) {
    paint(view || { settings: [] }, problemWords(error), "bad");
    try {
      paint(await TAURI.core.invoke("get_live_cloud"));
    } catch (ignored) {
      paint({ available: false, why: problemWords(error) });
    }
  } finally {
    busy = false;
    if (view) paint(view, $("lc-status") ? $("lc-status").textContent : "");
  }
}

if (typeof document !== "undefined" && $("lc-groups")) {
  liveRow({ read: load, kinds: null });
}
