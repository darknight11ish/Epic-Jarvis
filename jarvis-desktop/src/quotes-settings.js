/**
 * Settings -> Notifications -> "Quotes" (2026-12-12; backend jarvis_quotes.py,
 * /api/quotes; src-tauri/src/quotes_settings.rs).
 *
 * The owner: "I also like insightful quotes and would like atlas to randomly
 * choose one and present it in a notification on my phone. I have a huge list",
 * then "Id like to choose the quote frequency".
 *
 * THREE Rust commands: get_quotes, get_quote_favorites and quotes_change
 * {action, body}, where action is one of plan, import, next, favorite, clear.
 *
 * There is NO default frequency. Ticking the switch with nothing chosen opens the
 * "how often?" choice instead of saving anything; the PC also refuses to turn
 * quotes on without a plan (needs_plan). Every line is the PC's own answer,
 * re-read after each change. No approval card: a quote changes nothing Atlas can do.
 *
 * @module quotes-settings
 */

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const $ = (id) => document.getElementById(id);

export const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
/** The PC's own cap on one import (jarvis_quotes.MAX_IMPORT_CHARS). */
export const MAX_FILE_BYTES = 4000000;

let view = null;
let busy = false;
let turnOnAfter = false;

export function problemWords(error) {
  const said = String((error && error.message) || error || "").trim();
  if (!said || /[{}<>]|::|not allowed|undefined|null/i.test(said) || said.length > 400) {
    return "Try again in a moment, or restart Atlas Desktop.";
  }
  return said;
}

function say(text, mood) {
  const line = $("qt-status");
  if (!line) return;
  line.textContent = text || "";
  line.dataset.mood = mood || "ok";
}

/** "8:00" -> "08:00"; null for anything the PC would refuse. */
export function cleanTime(raw) {
  const m = /^\s*([01]?\d|2[0-3]):([0-5]\d)\s*$/.exec(String(raw || ""));
  return m ? `${m[1].padStart(2, "0")}:${m[2]}` : null;
}

/** The plan body the chooser sends, from its fields. Only the fields its mode needs. */
export function planFrom(fields) {
  const days = (fields.days || []).slice().sort((a, b) => a - b);
  if (fields.mode === "times") {
    const times = String(fields.times || "").split(/[,\s]+/).map(cleanTime).filter(Boolean);
    return { mode: "times", days, times };
  }
  return {
    mode: fields.mode === "week" ? "week" : "random",
    days,
    count: Number.parseInt(fields.count, 10) || 0,
    start: cleanTime(fields.start) || String(fields.start || ""),
    end: cleanTime(fields.end) || String(fields.end || ""),
  };
}

function readFields() {
  const days = [];
  DAYS.forEach((_, i) => {
    const box = $(`qt-day-${i}`);
    if (box && box.checked) days.push(i);
  });
  return {
    mode: $("qt-mode") ? $("qt-mode").value : "random",
    count: $("qt-count") ? $("qt-count").value : "",
    start: $("qt-start") ? $("qt-start").value : "",
    end: $("qt-end") ? $("qt-end").value : "",
    times: $("qt-times") ? $("qt-times").value : "",
    days,
  };
}

function showMode(mode) {
  if ($("qt-times-row")) $("qt-times-row").hidden = mode !== "times";
  if ($("qt-count-row")) $("qt-count-row").hidden = mode === "times";
  if ($("qt-count-label")) $("qt-count-label").textContent = mode === "week" ? "How many a week" : "How many a day";
}

function openChooser(open) {
  if ($("qt-chooser")) $("qt-chooser").hidden = !open;
  if ($("qt-change")) $("qt-change").hidden = open;
  if (open) showMode($("qt-mode") ? $("qt-mode").value : "random");
}

function buildDays() {
  const box = $("qt-days");
  if (!box || box.children.length) return;
  DAYS.forEach((name, i) => {
    const label = document.createElement("label");
    const input = document.createElement("input");
    input.type = "checkbox";
    input.id = `qt-day-${i}`;
    input.checked = true;
    label.append(input, document.createTextNode(` ${name}`));
    box.append(label);
  });
}

export function paint(state) {
  view = state;
  const words = $("qt-plan-words");
  const box = $("qt-enabled");
  if (state.available === false) {
    say(state.why || "Quotes are not available on this PC.", "bad");
    if (box) box.disabled = true;
    return;
  }
  if (box) {
    box.checked = state.enabled === true;
    box.disabled = busy;
  }
  if (words) {
    const quiet = state.quiet_hours ? ` Never during quiet hours (${state.quiet_hours.start} to ${state.quiet_hours.end}).` : "";
    words.textContent = `How often: ${state.plan_words || "not chosen yet"}.${quiet}`;
  }
  const count = $("qt-count-line");
  if (count) {
    count.textContent = state.using === "mine"
      ? `Your list: ${state.mine} quotes.`
      : `Your list is empty, so Atlas uses its ${state.built_in} built-in quotes.`;
  }
  if ($("qt-clear")) $("qt-clear").hidden = !(state.mine > 0);
  const plan = state.plan;
  if (plan) {
    if ($("qt-mode")) $("qt-mode").value = plan.mode;
    if (plan.count && $("qt-count")) $("qt-count").value = String(plan.count);
    if (plan.start && $("qt-start")) $("qt-start").value = plan.start;
    if (plan.end && $("qt-end")) $("qt-end").value = plan.end;
    if (Array.isArray(plan.times) && plan.times.length && $("qt-times")) $("qt-times").value = plan.times.join(", ");
    DAYS.forEach((_, i) => { const d = $(`qt-day-${i}`); if (d) d.checked = (plan.days || []).includes(i); });
  }
  if (state.file_unreadable) {
    say("Your PC could not read its saved list, so it is keeping the file as it is and changing nothing.", "bad");
  }
}

function paintFavorites(list) {
  const box = $("qt-favorites");
  if (!box) return;
  box.replaceChildren();
  if (!list.length) return;
  const head = document.createElement("h3");
  head.className = "subhead";
  head.textContent = "Favorites";
  box.append(head);
  for (const fav of list) {
    const row = document.createElement("div");
    row.className = "row";
    const text = document.createElement("span");
    text.className = "note";
    text.textContent = fav.line || "";
    const button = document.createElement("button");
    button.className = "btn";
    button.type = "button";
    button.textContent = "Unfavorite";
    button.addEventListener("click", () => change("favorite", { id: fav.id }));
    row.append(text, button);
    box.append(row);
  }
}

export async function load() {
  try {
    if (!IS_TAURI) throw new Error("no desktop backend");
    const state = await TAURI.core.invoke("get_quotes");
    paint(state);
    if (state.favorites > 0) {
      const favs = await TAURI.core.invoke("get_quote_favorites");
      paintFavorites(Array.isArray(favs.favorites) ? favs.favorites : []);
    } else {
      paintFavorites([]);
    }
  } catch (error) {
    paint({ available: false, why: problemWords(error) });
  }
}

/** ONE write. Returns the PC's answer, or null when it failed. */
export async function change(action, body) {
  if (busy) return null;
  busy = true;
  say("Saving…");
  let out = null;
  try {
    out = await TAURI.core.invoke("quotes_change", { action, body });
    const ok = out && out.ok !== false;
    say(String((out && (out.said || out.error)) || (ok ? "Saved." : "Not changed.")), ok ? "ok" : "bad");
    if (out && out.needs_plan) {
      turnOnAfter = true;
      openChooser(true);
    }
  } catch (error) {
    say(problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await load();
  return out;
}

export async function toggle(on) {
  if (on && view && !view.plan) {
    // No default: ask how often first.
    turnOnAfter = true;
    if ($("qt-enabled")) $("qt-enabled").checked = false;
    openChooser(true);
    say("How often would you like a quote?");
    return;
  }
  await change("plan", { enabled: on });
}

export async function save() {
  const body = { plan: planFrom(readFields()) };
  if (turnOnAfter) body.enabled = true;
  const out = await change("plan", body);
  if (out && out.ok !== false) {
    turnOnAfter = false;
    openChooser(false);
  }
}

export async function addText(text) {
  if (!String(text || "").trim()) return null;
  const out = await change("import", { text });
  if (out && out.ok !== false && $("qt-paste")) $("qt-paste").value = "";
  return out;
}

async function addFile(file) {
  if (!file) return;
  if (file.size > MAX_FILE_BYTES) {
    say("That file is too big. A text or CSV file under 4 MB works.", "bad");
    return;
  }
  try {
    await addText(await file.text());
  } catch (error) {
    say(problemWords(error), "bad");
  }
}

function wire() {
  buildDays();
  $("qt-enabled")?.addEventListener("change", (e) => toggle(e.target.checked));
  $("qt-change")?.addEventListener("click", () => { turnOnAfter = false; openChooser(true); });
  $("qt-cancel")?.addEventListener("click", () => { turnOnAfter = false; openChooser(false); say(""); });
  $("qt-mode")?.addEventListener("change", (e) => showMode(e.target.value));
  $("qt-save")?.addEventListener("click", () => save());
  $("qt-add")?.addEventListener("click", () => addText($("qt-paste") ? $("qt-paste").value : ""));
  $("qt-file")?.addEventListener("change", (e) => addFile(e.target.files && e.target.files[0]));
  $("qt-next")?.addEventListener("click", () => change("next", {}));
  $("qt-clear")?.addEventListener("click", () => {
    if (globalThis.confirm && globalThis.confirm("Remove every quote on your list? This cannot be undone.")) {
      change("clear", { confirm: true });
    }
  });
  load();
}

if ($("quotes")) wire();
