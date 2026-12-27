/**
 * Settings -> Reading new things (2026-12-26; backend jarvis_reading_log.py;
 * src-tauri/src/reading_new.rs; docs/READING-ONLY-NEW-DESIGN.md).
 *
 * Four Rust commands, Settings only:
 *  - get_reading: the three settings with their choices, and one row per thing
 *    Atlas reads in the background - a read;
 *  - set_reading {change}: ONE change. A setting, or for one source: switch
 *    it on or off (chat topic notes: ON raises a card on the PC), pause, leave
 *    a folder out, look now, read older ones again, or forget what was made.
 *  - get_chat_notes: the topic notes made from saved chats - a read;
 *  - change_chat_note {change: {line, do, text}}: edit, remove or keep ONE
 *    note, or take the newer wording.
 *
 * The settings, their choices and the sources are drawn from the PC's own
 * lists, so a source the PC adds later appears without a change here. A PC
 * without the route gets MISSING, byte for byte Rust's `READING_MISSING`.
 *
 * The command names are written out at each call, so
 * tools/check_invoke_grants.py reads them at the call site.
 *
 * @module reading-new-settings
 */

import { announce } from "./jarvis-link.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const IN_WINDOW = typeof document !== "undefined";

export const MISSING =
  "Your PC's Atlas cannot show reading new things yet - run apply-patches.ps1 on the PC.";

/** An answer with nothing this page can draw, byte for byte Rust's UNREADABLE. */
const UNREADABLE =
  "Atlas answered, but not in a way this app can read. Update the backend by running apply-patches.ps1.";

/** How long "Press again to forget" waits before it gives up. */
const ARM_MS = 5000;

function words(v) {
  return typeof v === "string" ? v : "";
}

function count(v) {
  return Number.isFinite(v) && v > 0 ? Math.floor(v) : 0;
}

const FOLDER_HINT = "A folder to leave out, like Holidays/Private";

/**
 * The PC's answer, read. A setting needs a key and at least one choice; a
 * source needs an id and a true/false `on`. Half a row is dropped, never drawn.
 */
export function readReading(answer) {
  const a = answer && typeof answer === "object" ? answer : {};
  if (a.available === false) {
    return { available: false, why: words(a.why) || MISSING, settings: [], sources: [] };
  }
  if (a.ok === false) {
    return { available: false, why: words(a.error) || UNREADABLE, settings: [], sources: [] };
  }
  const settings = [];
  for (const s of Array.isArray(a.settings) ? a.settings : []) {
    const key = words(s && s.key).trim();
    const choices = [];
    for (const c of Array.isArray(s && s.choices) ? s.choices : []) {
      const id = words(c && c.id).trim();
      if (id) choices.push({ id, label: words(c.label).trim() || id, help: words(c.help) });
    }
    if (!key || !choices.length) continue;
    settings.push({ key, label: words(s.label).trim() || key, value: words(s.value), choices });
  }
  const sources = [];
  for (const r of Array.isArray(a.sources) ? a.sources : []) {
    const id = words(r && r.id).trim();
    if (!id || typeof (r && r.on) !== "boolean") continue;
    sources.push({
      id,
      label: words(r.label).trim() || id,
      things: words(r.things).trim() || "items",
      on: r.on,
      paused: r.paused === true,
      switchable: r.switch === true,
      read: count(r.read),
      couldNotRead: count(r.could_not_read),
      older: count(r.older),
      lastRead: Number.isFinite(r.last_read) ? r.last_read : 0,
      leaveOut: (Array.isArray(r.leave_out) ? r.leave_out : []).filter((f) => typeof f === "string" && f),
      // "" hides the box; a PC that sends no hint leaves out folders.
      leaveHint: typeof r.leave_hint === "string" ? r.leave_hint.trim() : FOLDER_HINT,
    });
  }
  return { available: true, settings, sources };
}

/**
 * The topic notes, read. A line needs an id and words; an empty topic is left
 * out. `hidden` means memory lists are hidden just now.
 */
export function readNotes(answer) {
  const a = answer && typeof answer === "object" ? answer : {};
  const topics = [];
  for (const g of Array.isArray(a.topics) ? a.topics : []) {
    const lines = (Array.isArray(g && g.lines) ? g.lines : [])
      .map((l) => ({
        id: words(l && l.id), text: words(l && l.text), newer: words(l && l.newer),
        held: l && l.held === true, yours: l && l.yours === true,
      }))
      .filter((l) => l.id && l.text);
    if (lines.length) topics.push({ topic: words(g.topic) || "Other", lines });
  }
  return { hidden: a.hidden === true, waiting: a.waiting === true, topics };
}

/** The line under a source: what has been read, in plain words. */
export function sourceLine(src, when = (ts) => new Date(ts * 1000).toLocaleString()) {
  if (!src.on) return `${src.label} is off, so Atlas reads nothing from it.`;
  const parts = [src.read ? `${src.read} ${src.things} read` : "Nothing read yet"];
  if (src.couldNotRead) parts.push(`${src.couldNotRead} could not be read`);
  if (src.older) parts.push(`${src.older} read with an older reader`);
  if (src.lastRead) parts.push(`last read ${when(src.lastRead)}`);
  return `${parts.join(", ")}.`;
}

function problemWords(error) {
  const said = String((error && error.message) || error || "").trim();
  if (!said || /[{}<>]|::|not allowed|undefined|null/i.test(said) || said.length > 400) {
    return "Try again in a moment, or restart Atlas Desktop.";
  }
  return said;
}

let view = null;
/** The sources whose notes are listed under them. */
const NOTE_LISTS = ["chats", "email"];
/** source id -> its notes, read. */
let notes = new Map();
/** The note being edited, and its half-typed words. */
let editing = { id: "", text: "" };
let busy = false;
let armed = "";
let armTimer = 0;
/** What is half-typed in a source's "leave out" box, kept across a redraw. */
const drafts = new Map();

function els() {
  const $ = (id) => document.getElementById(id);
  return {
    section: $("reading-new"),
    state: $("rn-state"),
    body: $("rn-body"),
    settings: $("rn-settings"),
    sources: $("rn-sources"),
    status: $("rn-status"),
  };
}

function say(target, line, tone) {
  if (!target) return;
  target.textContent = line;
  if (tone) target.dataset.tone = tone;
  else delete target.dataset.tone;
}

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

function button(label, onPress, disabled) {
  const b = el("button", label);
  b.type = "button";
  b.disabled = busy || Boolean(disabled);
  b.addEventListener("click", onPress);
  return b;
}

function paintSetting(s) {
  const box = el("div", "", "rn-setting");
  const row = el("label", "", "row");
  row.append(el("span", s.label));
  const pick = document.createElement("select");
  for (const c of s.choices) {
    const option = el("option", c.label);
    option.value = c.id;
    pick.append(option);
  }
  pick.value = s.value;
  pick.disabled = busy;
  pick.addEventListener("change", () => change({ setting: s.key, value: pick.value }));
  row.append(pick);
  const chosen = s.choices.find((c) => c.id === s.value);
  box.append(row, el("p", chosen ? chosen.help : "", "note"));
  return box;
}

function paintSource(src) {
  const box = el("div", "", "rn-source");
  box.append(el("h3", src.label), el("p", sourceLine(src), "note"));

  if (src.switchable) box.append(paintSwitch(src));

  const toggle = el("label", "", "toggle");
  const check = document.createElement("input");
  check.type = "checkbox";
  check.checked = !src.paused;
  check.disabled = busy;
  check.addEventListener("change", () => change({ source: src.id, paused: !check.checked }));
  toggle.append(check, el("span", `Read new ${src.things}`));
  box.append(toggle);

  const acts = el("div", "", "row");
  acts.append(button("Look now", () => change({ source: src.id, action: "read" }), !src.on));
  if (src.older) {
    acts.append(button("Read older ones again", () => change({ source: src.id, action: "redo" }), !src.on));
  }
  acts.append(button(armed === src.id ? "Press again to forget" : "Forget what it read",
    () => forget(src.id), !src.read && !src.couldNotRead));
  box.append(acts);

  for (const folder of src.leaveOut) {
    const row = el("div", "", "row");
    row.append(el("span", `Left out: ${folder}`),
      button("Read it again", () => change({ source: src.id, leave_out: folder, add: false })));
    box.append(row);
  }

  const add = el("div", "", "row");
  const input = document.createElement("input");
  input.type = "text";
  input.placeholder = src.leaveHint;
  input.setAttribute("aria-label", `${src.label}: what to leave out`);
  input.value = drafts.get(src.id) || "";
  input.addEventListener("input", () => drafts.set(src.id, input.value));
  const leave = () => {
    const folder = input.value.trim();
    if (folder) change({ source: src.id, leave_out: folder, add: true }, () => drafts.delete(src.id));
  };
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") leave();
  });
  add.append(input, button("Leave out", leave));
  if (src.leaveHint) box.append(add);
  if (notes.has(src.id)) box.append(paintNotes(src.id));
  return box;
}

/** A source switched here: chat or email notes. ON raises a card on the PC. */
function paintSwitch(src) {
  const toggle = el("label", "", "toggle");
  const check = document.createElement("input");
  check.type = "checkbox";
  check.checked = src.on;
  check.disabled = busy;
  check.addEventListener("change", () => change({ source: src.id, on: check.checked }));
  toggle.append(check, el("span", `${src.label} on`));
  return toggle;
}

function paintNotes(id) {
  const shown = notes.get(id);
  const box = el("div", "", "rn-notes");
  if (shown.waiting) box.append(el("p", "Waiting for your yes on the approval card.", "note"));
  if (shown.hidden) {
    box.append(el("p", "The notes are hidden while your memory lists are hidden.", "note"));
    return box;
  }
  for (const group of shown.topics) {
    box.append(el("h4", group.topic));
    for (const line of group.lines) box.append(paintLine(id, line));
  }
  return box;
}

function paintLine(list, line) {
  const note = (one, done) => noteChange({ ...one, list }, done);
  const row = el("div", "", "row");
  if (editing.id === line.id) {
    const input = document.createElement("input");
    input.type = "text";
    input.setAttribute("aria-label", "What this note should say");
    input.value = editing.text;
    input.addEventListener("input", () => { editing.text = input.value; });
    const save = () => {
      const text = input.value.trim();
      if (text) note({ line: line.id, do: "edit", text }, () => { editing = { id: "", text: "" }; });
    };
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") save(); });
    row.append(input, button("Save", save), button("Cancel", () => {
      editing = { id: "", text: "" };
      paint();
    }));
    return row;
  }
  row.append(el("span", line.held ? `${line.text} (sensitive: waiting for your yes)` : line.text));
  if (line.held) row.append(button("Keep", () => note({ line: line.id, do: "keep" })));
  if (line.newer) {
    row.append(el("span", `Newer: ${line.newer}`, "note"),
      button("Use the newer one", () => note({ line: line.id, do: "use_newer" })),
      button("Keep mine", () => note({ line: line.id, do: "keep" })));
  }
  row.append(
    button("Edit", () => {
      editing = { id: line.id, text: line.text };
      paint();
    }),
    button("Remove", () => note({ line: line.id, do: "remove" })),
  );
  return row;
}

function paint() {
  const pc = els();
  if (!pc.section || !view) return;
  if (!view.available || !view.settings.length) {
    say(pc.state, view.available ? UNREADABLE : view.why);
    pc.body.hidden = true;
    return;
  }
  pc.state.textContent = "";
  pc.body.hidden = false;
  pc.settings.replaceChildren(...view.settings.map(paintSetting));
  pc.sources.replaceChildren(...view.sources.map(paintSource));
}

async function load() {
  const pc = els();
  if (!pc.section || !IS_TAURI) return;
  try {
    view = readReading(await TAURI.core.invoke("get_reading"));
  } catch (error) {
    say(pc.state, `Could not read it: ${problemWords(error)}`, "bad");
    return;
  }
  const read = new Map();
  for (const id of NOTE_LISTS) {
    if (!view.sources.some((s) => s.id === id)) continue;
    try {
      read.set(id, readNotes(await TAURI.core.invoke("get_chat_notes", { list: id })));
    } catch {
      read.set(id, readNotes(null));
    }
  }
  notes = read;
  paint();
}

/** ONE change to one note, then read again. */
async function noteChange(one, done) {
  await send(() => TAURI.core.invoke("change_chat_note", { change: one }), done);
}

/** "Forget" takes two presses: it also drops any correction the owner made. */
function forget(source) {
  clearTimeout(armTimer);
  if (armed !== source) {
    armed = source;
    armTimer = setTimeout(() => {
      armed = "";
      paint();
    }, ARM_MS);
    paint();
    announce("Press again to forget what was read, and any corrections you made.");
    return;
  }
  armed = "";
  change({ source, action: "forget" });
}

async function change(one, done) {
  await send(() => TAURI.core.invoke("set_reading", { change: one }), done);
}

async function send(call, done) {
  const pc = els();
  if (busy || !pc.section) return;
  busy = true;
  paint();
  say(pc.status, "Sending…");
  try {
    const out = await call();
    const said = words(out && out.words) || "Saved.";
    say(pc.status, said, "ok");
    announce(said);
    if (done) done();
  } catch (error) {
    // The PC did not take it: the next read puts the control back.
    say(pc.status, problemWords(error), "bad");
    announce(pc.status.textContent, "assertive");
  } finally {
    busy = false;
  }
  await load();
}

if (IN_WINDOW) {
  load();
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) load();
  });
}
