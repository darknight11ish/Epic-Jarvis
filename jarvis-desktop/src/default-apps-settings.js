/**
 * Settings, "Default apps" (backend jarvis_default_apps.py,
 * GET/POST /api/default-apps; src-tauri/src/default_apps.rs).
 *
 * One setting with two choices: ask Windows each time, or keep a list (the PC
 * asks with one approval card before it looks anything up). The list can be
 * looked up again or deleted, and each exception the owner stated can be
 * forgotten. Painted from the PC's answer, never from the click.
 *
 * @module default-apps-settings
 */

import { liveRow } from "./settings-live.js";
import { problemWords } from "./live-cloud-settings.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const $ = (id) => document.getElementById(id);

export const MODES = [
  { id: "ask", words: "Ask Windows each time" },
  { id: "scan", words: "Keep a list (asks first)" },
];

/** One line per app kind, in the words the owner reads. */
export function linesOf(view) {
  if (!view || view.available === false || !Array.isArray(view.categories)) return [];
  return view.categories
    .filter((c) => c && typeof c.title === "string")
    .map((c) => {
      if (c.yours) return { id: c.id, text: `${c.title}: ${c.yours} (you told Atlas to use it)`, yours: true };
      if (view.mode === "scan") {
        return { id: c.id, text: `${c.title}: ${c.kept || "nothing Atlas can read"}`, yours: false };
      }
      return { id: c.id, text: `${c.title}: asked each time`, yours: false };
    });
}

let busy = false;
let view = null;

function say(message, mood) {
  const line = $("da-status");
  if (!line) return;
  line.textContent = message || "";
  line.dataset.mood = mood || "ok";
}

function paint(next) {
  view = next;
  const modes = $("da-mode");
  const list = $("da-list");
  if (!modes || !list) return;
  modes.replaceChildren();
  list.replaceChildren();
  const usable = Boolean(view && view.available !== false);
  for (const m of usable ? MODES : []) {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = m.words;
    b.disabled = busy;
    b.setAttribute("aria-pressed", String(view.mode === m.id));
    b.addEventListener("click", () => change(m.id === "scan" ? "keep" : "ask"));
    modes.append(b);
  }
  for (const line of linesOf(view)) {
    const li = document.createElement("li");
    li.textContent = line.text;
    if (line.yours) {
      const forget = document.createElement("button");
      forget.type = "button";
      forget.textContent = "Use my default again";
      forget.disabled = busy;
      forget.addEventListener("click", () => change("forget_exception", line.id));
      li.append(" ", forget);
    }
    list.append(li);
  }
  for (const id of ["da-refresh", "da-delete"]) {
    const b = $(id);
    if (b) {
      b.hidden = !(usable && view.mode === "scan");
      b.disabled = busy;
    }
  }
}

async function load() {
  try {
    if (!IS_TAURI) throw new Error("no desktop backend");
    paint(await TAURI.core.invoke("get_default_apps"));
  } catch (error) {
    paint({ available: false });
    say(problemWords(error), "bad");
  }
}

async function change(what, category = "") {
  if (busy) return;
  busy = true;
  paint(view);
  say(what === "keep" ? "Waiting for your approval card…" : "");
  try {
    const out = await TAURI.core.invoke("change_default_apps", { what, category });
    busy = false;
    paint(out);
    say(out.ok === false ? String(out.error || "Nothing changed.") : "", out.ok === false ? "bad" : "ok");
  } catch (error) {
    busy = false;
    paint(view);
    say(problemWords(error), "bad");
  }
}

if (typeof document !== "undefined" && $("da-mode")) {
  $("da-refresh").addEventListener("click", () => change("refresh"));
  $("da-delete").addEventListener("click", () => change("delete"));
  liveRow({ read: load, kinds: null });
}
