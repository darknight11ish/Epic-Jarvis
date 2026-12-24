/**
 * Settings -> "Learning" -> "Atlas reviews itself" (2026-12-21;
 * jarvis_review_runner.py, GET/POST /api/self_review).
 *
 * Atlas looks over its own tools and features and lists SUGGESTIONS. It never
 * applies one: the only buttons here are Run now, Stop, "I want this" and
 * "Not for me", and the last two only record your answer. Three ways to start
 * it, which can be combined: only when you ask (always), in quiet hours when the
 * PC is idle, or whenever it is idle. The titles are the PC's own words.
 *
 * TWO Rust commands (src-tauri/src/self_review.rs): get_self_review and
 * self_review_do {action}. Cardless. The page paints the PC's answer, never the
 * click, and re-reads every few seconds while a run is going.
 *
 * @module self-review-settings
 */

import { liveRow } from "./settings-live.js";
import { call } from "./invoke-budget.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const $ = (id) => document.getElementById(id);

export const MISSING =
  "Your PC's Atlas has no self-review yet - run apply-patches.ps1 on the PC.";
const POLL_MS = 3000;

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
let pollTimer = null;

function button(label, onClick) {
  const b = node("button", "btn", label);
  b.type = "button";
  b.disabled = busy;
  b.addEventListener("click", onClick);
  return b;
}

/** Draw everything from the PC's answer. Exported for the page test. */
export function paint(state, message, mood) {
  view = state;
  const modes = $("sr-modes");
  const list = $("sr-findings");
  const bar = $("sr-actions");
  const line = $("sr-status");
  const last = $("sr-last");
  const ok = state && state.available !== false;
  if (modes) {
    modes.replaceChildren();
    if (ok) {
      modes.append(node("p", "note", "Only when I ask is always on. Add more if you like:"));
      for (const row of (state.auto && state.auto.switches) || []) {
        const label = node("label", "toggle");
        const input = document.createElement("input");
        input.type = "checkbox";
        input.id = `sr-${row.id}`;
        input.checked = row.on === true;
        input.disabled = busy;
        input.dataset.live = "true";
        input.addEventListener("change", () => act({ do: "mode", mode: row.id, on: input.checked }));
        label.append(input, node("span", "", row.title || row.id));
        modes.append(label, node("p", "note", row.detail || ""));
      }
      if (state.auto && state.auto.keyboard_seen === false) {
        modes.append(node("p", "note", (state.auto.words && state.auto.words.keyboard_unseen) || ""));
      }
    }
  }
  if (bar) {
    bar.replaceChildren();
    if (ok) {
      bar.append(state.running
        ? button("Stop", () => act({ do: "stop" }))
        : button("Run now", () => act({ do: "run" })));
    }
  }
  if (last) last.textContent = ok ? (state.running ? "Running now…" : state.line || "") : "";
  if (list) {
    list.replaceChildren();
    if (ok) {
      for (const row of state.findings || []) {
        const item = node("div", "self-review-item");
        item.dataset.mark = row.mark || "new";
        item.append(node("strong", "", row.title || ""));
        if (row.detail) item.append(node("p", "note", row.detail));
        if (row.suggestion) item.append(node("p", "note", row.suggestion));
        if (row.mark === "want") item.append(node("p", "note", "You want this."));
        else item.append(button("I want this", () => act({ do: "mark", id: row.id, mark: "want" })));
        item.append(button("Not for me", () => act({ do: "mark", id: row.id, mark: "no" })));
        list.append(item);
      }
      if (!(state.findings || []).length) list.append(node("p", "note", "No suggestions right now."));
    }
  }
  if (!line) return;
  if (!ok) {
    line.textContent = (state && state.why) || MISSING;
    line.dataset.mood = "bad";
  } else {
    line.textContent = message || "";
    line.dataset.mood = mood || "ok";
  }
  schedulePoll(ok && state.running === true);
}

function schedulePoll(running) {
  if (pollTimer !== null) {
    clearTimeout(pollTimer);
    pollTimer = null;
  }
  if (running) pollTimer = setTimeout(load, POLL_MS);
}

async function load() {
  try {
    if (!IS_TAURI) throw new Error("no desktop backend");
    paint(await call("get_self_review"));
  } catch (error) {
    paint({ available: false, why: problemWords(error) });
  }
}

async function act(action) {
  if (busy) return;
  busy = true;
  paint(view || { findings: [], running: false }, "Sending…");
  try {
    const out = await call("self_review_do", { action }, "action");
    busy = false;
    paint(out, action.do === "run" ? "Started. It only suggests things." : "Done.", "ok");
  } catch (error) {
    busy = false;
    try {
      paint(await call("get_self_review"), problemWords(error), "bad");
    } catch (ignored) {
      paint({ available: false, why: problemWords(error) });
    }
  } finally {
    busy = false;
  }
}

if ($("sr-modes")) {
  liveRow({ read: load });
}
