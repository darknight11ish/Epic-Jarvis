/**
 * Settings -> "Coaching" (2026-12-12; jarvis_coaching.py, GET/POST
 * /api/coaching).
 *
 * The owner's ask: self-improvement features that are never overwhelming,
 * easy to switch off, and never push harder than they want. This is the
 * Settings half - the push dial (Off / Gentle / Firm, the PC's own labels and
 * reasons) and one switch that pauses every coaching nudge, for a chosen
 * number of days or until it is turned back on (a Pause button and a
 * length, then "Turn coaching back on"). Cardless either way.
 *
 * TWO Rust commands (src-tauri/src/coaching.rs), Settings window only:
 *  - get_coaching: the three positions with the PC's own words, the one in
 *    force, and whether coaching is paused (and until when);
 *  - set_coaching {push} | {pause: true, days?} | {pause: false}: ONE change.
 *
 * THE VALUE IS THE PC'S, NOT THIS WINDOW'S. There is no second copy: a chat or
 * Atlas Live sentence ("pause coaching for a week", "set coaching to firm",
 * "resume coaching") and the phone's own control change the SAME file this
 * card shows. Alarms, timers and reminders are never affected.
 *
 * The state is painted from the PC's answer, never from the click: a save that
 * did not happen reads as not saved, and the real state is read back. It
 * refreshes through the ONE rule in `settings-live.js`.
 *
 * @module coaching-settings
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

function paintChoices(state) {
  const box = $("co-choices");
  if (!box) return;
  box.replaceChildren();
  if (state.available === false) return;
  for (const c of state.choices || []) {
    const row = node("label", "theme-row");
    row.dataset.choice = c.id;
    const radio = document.createElement("input");
    radio.type = "radio";
    radio.name = "co-push";
    radio.value = c.id;
    radio.checked = c.id === state.push;
    radio.disabled = busy;
    radio.dataset.live = "true";
    radio.addEventListener("change", () => {
      if (radio.checked) save({ push: c.id });
    });
    const text = node("span", "theme-text");
    text.append(node("span", "theme-name", c.label), node("span", "theme-blurb", c.why));
    const tick = node("span", "theme-check", "✓");
    tick.setAttribute("aria-hidden", "true");
    row.append(radio, text, tick);
    box.append(row);
  }
}

function paint(state, message, mood) {
  view = state;
  const line = $("co-status");
  if ($("co-title") && state.title) $("co-title").textContent = state.title;
  if ($("co-detail") && state.detail) $("co-detail").textContent = state.detail;
  if ($("co-pause-title") && state.pause_title) $("co-pause-title").textContent = state.pause_title;
  if ($("co-pause-detail") && state.pause_detail) {
    $("co-pause-detail").textContent = state.pause_detail;
  }
  paintChoices(state);
  const usable = state.available !== false;
  const isPaused = usable && state.paused === true;
  const pauseBtn = $("co-pause");
  const resumeBtn = $("co-resume");
  const days = $("co-days");
  const pauseLine = $("co-pause-state");
  if (pauseBtn) {
    pauseBtn.hidden = isPaused;
    pauseBtn.disabled = busy || !usable;
  }
  if (resumeBtn) {
    resumeBtn.hidden = !isPaused;
    resumeBtn.disabled = busy || !usable;
  }
  if (days) days.disabled = busy || !usable || isPaused;
  if (pauseLine) {
    pauseLine.textContent = !usable
      ? ""
      : isPaused
        ? state.paused_until
          ? `Paused through ${state.paused_until}.`
          : "Paused until you turn it back on."
        : "Not paused.";
  }
  if (!line) return;
  if (!usable) {
    line.textContent = state.why || "Coaching settings are not available on this PC.";
    line.dataset.mood = "bad";
    return;
  }
  line.textContent = message || state.status || "";
  line.dataset.mood = mood || "ok";
}

async function load() {
  try {
    if (!IS_TAURI) throw new Error("no desktop backend");
    paint(await TAURI.core.invoke("get_coaching"));
  } catch (error) {
    paint({ available: false, why: problemWords(error) });
  }
}

async function save(change) {
  if (busy) return;
  busy = true;
  const fallback = view || { available: true, choices: [], push: "", paused: false };
  paint(fallback, "Sending…");
  try {
    const out = await TAURI.core.invoke("set_coaching", change);
    paint(out, String((out && out.said) || "Done."), "ok");
  } catch (error) {
    paint(fallback, problemWords(error), "bad");
    try {
      paint(await TAURI.core.invoke("get_coaching"));
    } catch (ignored) {
      paint({ available: false, why: problemWords(error) });
    }
  } finally {
    busy = false;
    if (view) paint(view, $("co-status") ? $("co-status").textContent : "");
  }
}

function pauseChange() {
  const raw = $("co-days") ? $("co-days").value : "";
  const days = raw === "" ? null : Number.parseInt(raw, 10);
  return Number.isInteger(days) ? { pause: true, days } : { pause: true };
}

if ($("co-choices")) {
  const pause = $("co-pause");
  const resume = $("co-resume");
  if (pause) pause.addEventListener("click", () => save(pauseChange()));
  if (resume) resume.addEventListener("click", () => save({ pause: false }));
  // The ONE refresh rule (settings-live.js). This setting publishes no event of
  // its own; the queue, the window coming back into view and the bounded poll
  // still cover a change made by a chat sentence or the phone.
  liveRow({ read: load, kinds: null });
}
