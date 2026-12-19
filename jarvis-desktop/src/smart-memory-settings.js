/**
 * Settings -> "Learning" -> "Smart memory" (2026-12-13;
 * jarvis_smart_memory.py, GET/POST /api/memory/smart).
 *
 * The owner's ask: "atlas shouldnt remember things like I've asked what 2+2 is
 * in the past", then "build all of them with the ability to turn them off".
 * Five switches, each one yes/no value on the PC:
 *  - skip_questions: a passing question is never saved as a fact;
 *  - worth_cards: the nightly tidy asks "Worth keeping?" about old trivia;
 *  - quiet_recall: a fact joins an answer only when it really fits;
 *  - fade_unused: the tidy asks about facts Atlas never uses;
 *  - merge_repeats: the tidy asks about facts said twice.
 *
 * TWO Rust commands (src-tauri/src/smart_memory.rs), Settings window only:
 *  - get_smart_memory: the five switches with the PC's own titles and details;
 *  - set_smart_memory {switch, on}: ONE switch, cardless either way. No switch
 *    removes a fact by itself; a tidy question still asks first.
 *
 * THE VALUES ARE THE PC'S, NOT THIS WINDOW'S. A chat or Atlas Live sentence
 * ("turn on quieter recall") changes the same value this page shows. The state
 * is painted from the PC's answer, never from the click: a save that did not
 * happen reads as not saved, and the real state is read back.
 *
 * @module smart-memory-settings
 */

import { liveRow } from "./settings-live.js";
import { call } from "./invoke-budget.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const $ = (id) => document.getElementById(id);

/** What this page says when the PC has no smart memory switches. The Rust
 *  side carries the same sentence (smart_memory.rs SMART_MEMORY_MISSING). */
export const MISSING =
  "Your PC's Atlas has no smart memory switches yet - run apply-patches.ps1 on the PC.";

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

/** Draw the five switches from the PC's answer. Exported for the page test. */
export function paint(state, message, mood) {
  view = state;
  const box = $("sm-switches");
  const line = $("sm-status");
  const tidy = $("sm-tidy-note");
  if (box) {
    box.replaceChildren();
    if (state && state.available !== false) {
      for (const row of state.switches || []) {
        const label = node("label", "toggle");
        const input = document.createElement("input");
        input.type = "checkbox";
        input.id = `sm-${row.id}`;
        input.checked = row.on === true;
        input.disabled = busy;
        input.dataset.live = "true";
        input.addEventListener("change", () => save(row.id, input.checked));
        label.append(input, node("span", "", row.title || row.id));
        box.append(label, node("p", "note", row.detail || ""));
      }
    }
  }
  if (tidy) {
    const note = state && state.tidy_note;
    tidy.textContent = note || "";
    tidy.hidden = !note;
  }
  if (!line) return;
  if (!state || state.available === false) {
    line.textContent = (state && state.why) || MISSING;
    line.dataset.mood = "bad";
    return;
  }
  line.textContent = message || "";
  line.dataset.mood = mood || "ok";
}

async function load() {
  try {
    if (!IS_TAURI) throw new Error("no desktop backend");
    paint(await call("get_smart_memory"));
  } catch (error) {
    paint({ available: false, why: problemWords(error) });
  }
}

async function save(id, on) {
  if (busy) return;
  busy = true;
  paint(view || { switches: [] }, "Sending…");
  try {
    const out = await call("set_smart_memory", { switch: id, on }, "action");
    busy = false;
    paint(out, String((out && out.said) || "Done."), "ok");
  } catch (error) {
    busy = false;
    try {
      paint(await call("get_smart_memory"), problemWords(error), "bad");
    } catch (ignored) {
      paint({ available: false, why: problemWords(error) });
    }
  } finally {
    busy = false;
  }
}

if ($("sm-switches")) {
  // The ONE refresh rule (settings-live.js), plus the PC's own `smart_memory`
  // event, so a chat sentence moves the switch on an open page.
  liveRow({ read: load, kinds: ["smart_memory"] });
}
