/**
 * Settings -> "Chat helpers": one switch per helper the apps draw in the chat
 * (buttons inside answers, the plan preview, ...). A local choice for this
 * computer, kept by ui-prefs.js: it changes at once, raises no card and sends
 * nothing. Saying "turn off the plan preview" in chat or in Atlas Live changes
 * the same switch in the window that heard it.
 *
 * @module ui-prefs-settings
 */

import { announce } from "./jarvis-link.js";
import { PREFS, readPref, savePref } from "./ui-prefs.js";

const box = document.getElementById("chat-helpers-list");
const status = document.getElementById("chat-helpers-status");

function paint() {
  if (!box) return;
  box.replaceChildren(...Object.entries(PREFS).map(([key, row]) => {
    // class order matters: tools/gen_settings_cases.py counts rows that START
    // with "toggle" as PC settings. These are local, so "ui-pref-toggle" leads.
    const label = document.createElement("label");
    label.className = "ui-pref-toggle toggle";
    label.dataset.pref = key;
    const input = document.createElement("input");
    input.type = "checkbox";
    input.checked = readPref(key);
    input.addEventListener("change", () => {
      const on = savePref(key, input.checked);
      const said = `${row.title} is ${on ? "on" : "off"} on this computer.`;
      if (status) {
        status.textContent = said;
        status.dataset.tone = "ok";
      }
      announce(said);
    });
    const text = document.createElement("span");
    text.textContent = row.title;
    const detail = document.createElement("span");
    detail.className = "toggle-detail";
    detail.textContent = row.detail;
    text.appendChild(detail);
    label.append(input, text);
    return label;
  }));
}

if (box) {
  paint();
  // A sentence in chat may have changed a switch while this window was hidden.
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) paint();
  });
  window.addEventListener("storage", paint);
}
