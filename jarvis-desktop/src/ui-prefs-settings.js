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
import {
  PREFS, readPref, savePref,
  CALM_MINUTE_CHOICES, readCalmMinutes, saveCalmMinutes,
} from "./ui-prefs.js";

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
    if (key !== "calm_mode") return label;
    // Calm mode's wait (2026-12-12): one choice under its switch.
    const wrap = document.createElement("div");
    wrap.className = "ui-pref-calm";
    const pick = document.createElement("label");
    pick.className = "label";
    pick.textContent = "Go calm after ";
    const select = document.createElement("select");
    select.id = "calm-minutes";
    const now = readCalmMinutes();
    const choices = CALM_MINUTE_CHOICES.includes(now)
      ? CALM_MINUTE_CHOICES
      : [...CALM_MINUTE_CHOICES, now].sort((a, b) => a - b);
    for (const m of choices) {
      const option = document.createElement("option");
      option.value = String(m);
      option.textContent = m === 1 ? "1 minute" : `${m} minutes`;
      option.selected = m === now;
      select.appendChild(option);
    }
    select.addEventListener("change", () => {
      const m = saveCalmMinutes(Number(select.value));
      const said = `Calm mode now waits ${m === 1 ? "1 minute" : `${m} minutes`} on this computer.`;
      if (status) {
        status.textContent = said;
        status.dataset.tone = "ok";
      }
      announce(said);
    });
    pick.appendChild(select);
    wrap.appendChild(pick);
    const both = document.createElement("div");
    both.append(label, wrap);
    return both;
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
