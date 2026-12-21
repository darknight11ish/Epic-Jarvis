/**
 * Brain -> Work -> Habits -> "Day counters" (2026-12-12; backend
 * jarvis_day_counters.py, /api/counters; src-tauri/src/day_counters.rs).
 *
 * The owner: "can atlas keep track of days with a day counter?"
 *
 * TWO Rust commands: get_day_counters and day_counters_change {action, body},
 * where action is one of create, edit, reset, remove. Every line is the PC's own
 * answer, re-read after each change; the PC's own date decides today. No score,
 * no run-length ranking and no approval card: a counter changes nothing Atlas can do.
 * Remove asks first, because a removed count cannot be brought back.
 *
 * @module day-counters
 */

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const $ = (id) => document.getElementById(id);

export const REMOVE_ASK = "Remove this day counter? Its count cannot be brought back.";

let busy = false;

export function problemWords(error) {
  const said = String((error && error.message) || error || "").trim();
  if (!said || /[{}<>]|::|not allowed|undefined|null/i.test(said) || said.length > 400) {
    return "Try again in a moment, or restart Atlas Desktop.";
  }
  return said;
}

function say(text, mood) {
  const line = $("dc-status");
  if (!line) return;
  line.textContent = text || "";
  line.dataset.mood = mood || "ok";
}

const days = (k) => (k === 1 ? "1 day" : `${k} days`);

/** The big number and the words under it, for one counter from the PC. */
export function headline(c) {
  const n = Number(c.days) || 0;
  if (c.mode === "since") {
    return n >= 0 ? [days(n), `since ${c.date}`] : [`starts in ${days(-n)}`, `on ${c.date}`];
  }
  if (n > 0) return [`${days(n)} to go`, `until ${c.date}`];
  if (n === 0) return ["today", c.date];
  return [`${days(-n)} ago`, c.date];
}

/** The body a new counter sends, from the form's fields. */
export function createBody(fields) {
  const body = { name: String(fields.name || "").trim(), mode: fields.mode === "until" ? "until" : "since", milestones: true };
  const date = String(fields.date || "").trim();
  if (/^\d{4}-\d{2}-\d{2}$/.test(date)) body.date = date;
  return body;
}

function button(text, onClick) {
  const b = document.createElement("button");
  b.className = "btn small";
  b.type = "button";
  b.textContent = text;
  b.addEventListener("click", onClick);
  return b;
}

export function paint(state) {
  const list = $("dc-list");
  if (!list) return;
  list.replaceChildren();
  if (state.available === false) {
    say(state.why || "Day counters are not available on this PC.", "bad");
    if ($("dc-add")) $("dc-add").disabled = true;
    return;
  }
  if ($("dc-add")) $("dc-add").disabled = busy;
  const counters = Array.isArray(state.counters) ? state.counters : [];
  if (!counters.length) {
    const none = document.createElement("p");
    none.className = "note";
    none.textContent = "No day counters yet.";
    list.append(none);
  }
  for (const c of counters) {
    const [big, under] = headline(c);
    const block = document.createElement("div");
    block.className = "dc-block";
    block.dataset.counter = c.id;
    const name = document.createElement("div");
    name.className = "dc-name";
    name.textContent = c.name;
    const count = document.createElement("div");
    count.className = "dc-count";
    count.textContent = big;
    const note = document.createElement("div");
    note.className = "note";
    const runs = c.mode === "since" && Array.isArray(c.runs) && c.runs.length
      ? ` Earlier runs: ${c.runs.slice(-3).reverse().map(days).join(", ")}.` : "";
    note.textContent = under + "." + runs;
    const row = document.createElement("div");
    row.className = "row";
    if (c.mode === "since") row.append(button("Start again", () => change("reset", { id: c.id })));
    const notes = document.createElement("label");
    const box = document.createElement("input");
    box.type = "checkbox";
    box.checked = c.milestones !== false;
    box.addEventListener("change", () => change("edit", { id: c.id, milestones: box.checked }));
    notes.append(box, document.createTextNode(" Milestone notes"));
    row.append(notes, button("Remove", () => {
      if (globalThis.confirm && globalThis.confirm(REMOVE_ASK)) change("remove", { id: c.id });
    }));
    block.append(name, count, note, row);
    list.append(block);
  }
  if (state.file_unreadable) {
    say("Your PC could not read its saved counters, so it is keeping the file as it is and changing nothing.", "bad");
  }
}

export async function load() {
  try {
    if (!IS_TAURI) throw new Error("no desktop backend");
    paint(await TAURI.core.invoke("get_day_counters"));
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
    out = await TAURI.core.invoke("day_counters_change", { action, body });
    const ok = out && out.ok !== false;
    say(String((out && (out.said || out.error)) || (ok ? "Saved." : "Not changed.")), ok ? "ok" : "bad");
  } catch (error) {
    say(problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await load();
  return out;
}

export async function add() {
  const body = createBody({
    name: $("dc-name") ? $("dc-name").value : "",
    mode: $("dc-mode") ? $("dc-mode").value : "since",
    date: $("dc-date") ? $("dc-date").value : "",
  });
  if (!body.name) {
    say("Give the counter a name, like no soda or trip to Japan.", "bad");
    return null;
  }
  if (body.mode === "until" && !body.date) {
    say("A countdown needs the day it counts down to.", "bad");
    return null;
  }
  const out = await change("create", body);
  if (out && out.ok !== false) {
    if ($("dc-name")) $("dc-name").value = "";
    if ($("dc-date")) $("dc-date").value = "";
  }
  return out;
}

function wire() {
  $("dc-new-form")?.addEventListener("submit", (e) => { e.preventDefault(); add(); });
  load();
}

if ($("day-counters")) wire();
