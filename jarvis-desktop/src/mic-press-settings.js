/**
 * Settings -> Voice: "Mic button while Atlas is busy" (2026-12-21). The PC
 * holds the value (mic_press.rs, /api/mic-press), the same one the phone
 * shows; a chat sentence changes it too, with a card. So this row is painted
 * from the PC's answer and re-read when the PC says it changed.
 *
 * @module mic-press-settings
 */

import { describe, modeOf, MODES } from "./mic-press.js";
import { liveRow } from "./settings-live.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const $ = (id) => document.getElementById(id);

let busy = false;

function paint(mode, why) {
  const pick = $("mic-press");
  const line = $("mic-press-status");
  if (pick) {
    if (mode) pick.value = mode;
    pick.disabled = busy || !mode;
  }
  if (line) line.textContent = why || (mode ? describe(mode) : "");
}

function problem(error) {
  const said = String((error && error.message) || error || "").trim();
  if (!said || /[{}<>]|::|not allowed|undefined|null/i.test(said) || said.length > 400) {
    return "Try again in a moment, or restart Atlas Desktop.";
  }
  return said;
}

async function load() {
  try {
    if (!IS_TAURI) throw new Error("no desktop backend");
    const reply = await TAURI.core.invoke("get_mic_press");
    paint(modeOf(reply && reply.mode));
  } catch (error) {
    paint("", problem(error));
  }
}

async function save(mode) {
  if (busy) return;
  busy = true;
  try {
    const reply = await TAURI.core.invoke("set_mic_press", { mode });
    busy = false;
    paint(modeOf(reply && reply.mode));
  } catch (error) {
    busy = false;
    await load();
    paint($("mic-press")?.value, `That was not saved. ${problem(error)}`);
  }
}

const pick = $("mic-press");
if (pick) {
  pick.replaceChildren(
    ...MODES.map((m) => {
      const option = document.createElement("option");
      option.value = m.id;
      option.textContent = m.label;
      return option;
    }),
  );
  pick.addEventListener("change", () => save(pick.value));
  liveRow({ read: load, kinds: ["mic_press"] });
}
