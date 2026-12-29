/**
 * Brain -> Modes (2026-12-27; backend jarvis_modes.py, GET/POST /api/modes;
 * src-tauri/src/modes.rs).
 *
 * One mode for this PC and the phone: the PC keeps it, and a `modes` event
 * tells the other app to read again. Every line here is the PC's own answer.
 * A mode never makes Atlas ask less or do more, so nothing here needs a card
 * of its own; a mode that loads a model raises the model switch's card.
 *
 * Two commands: get_modes and modes_change {body}.
 *
 * @module modes
 */

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const $ = (id) => document.getElementById(id);

/** The editor's single-choice rows, in the order they are drawn. */
export const CHOICE_ROWS = [
  ["brevity", "Answer length"],
  ["style", "Long answers"],
  ["words", "Words"],
  ["formality", "Tone"],
  ["humor", "Humour"],
  ["layout", "Desktop screen"],
  ["face", "Face (both apps)"],
  ["preset", "Model (asks first)"],
  ["security", "Security (only goes up)"],
];

export const REMOVE_ASK = "Remove this mode? You can bring it back for 30 days.";

let view = null;
let editing = null; // { name, isNew, builtin } while the editor is open
let busy = false;

export function problemWords(error) {
  const said = String((error && error.message) || error || "").trim();
  if (!said || /[{}<>]|::|not allowed|undefined|null/i.test(said) || said.length > 400) {
    return "Try again in a moment, or restart Atlas Desktop.";
  }
  return said;
}

/** The values the editor's fields describe. An empty choice is "leave as is". */
export function editorValues(fields) {
  const values = {};
  for (const [key] of CHOICE_ROWS) {
    const picked = fields[key];
    if (picked === undefined || picked === null || picked === "") continue;
    values[key] = key === "humor" ? Number(picked) : picked;
  }
  if (fields.colour) values.colour = fields.colour;
  if (fields.tools_off && fields.tools_off.length) values.tools_off = [...fields.tools_off];
  return values;
}

/** The one line under a mode's name. */
export function summary(mode) {
  return (mode.lines && mode.lines.join(" · ")) || mode.about || "";
}

function say(text, mood) {
  const line = $("modes-status");
  if (!line) return;
  line.textContent = text || "";
  line.dataset.mood = mood || "ok";
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function button(text, onClick, extra = "") {
  const b = el("button", `btn small ${extra}`.trim(), text);
  b.type = "button";
  b.addEventListener("click", onClick);
  return b;
}

function dot(colour) {
  const d = el("span", "mode-dot");
  d.dataset.colour = colour || "grey";
  d.setAttribute("aria-hidden", "true");
  return d;
}

function modeCard(mode, on) {
  const card = el("div", "mode-card");
  card.dataset.colour = mode.colour;
  if (on) card.dataset.on = "true";
  const head = el("div", "mode-head");
  head.append(dot(mode.colour), el("strong", "", mode.title));
  if (on) head.append(el("span", "row-tag", "On"));
  card.append(head, el("p", "note", summary(mode)));
  const row = el("div", "row-actions");
  row.append(
    on ? button("Turn off", () => change({ action: "off" }))
       : button("Use", () => change({ action: "start", name: mode.name })),
    button("Edit", () => openEditor(mode), "ghost"),
    button("Hide", () => change({ action: "hide", name: mode.name }), "ghost"),
  );
  card.append(row);
  return card;
}

export function paint(data) {
  view = data;
  const list = $("modes-list");
  if (!list) return;
  list.textContent = "";
  const now = $("modes-now");
  if (data.available === false) {
    now.textContent = data.why || "Modes are not available.";
    return;
  }
  const on = data.active;
  // A "Study mode is on" left from earlier must not sit under "No mode is on".
  if (!busy && !on && / mode is on/i.test($("modes-status")?.textContent || "")) say("");
  now.textContent = "";
  if (on) {
    now.append(dot(on.colour), document.createTextNode(`${on.title} mode is on`));
    now.append(button("Turn off", () => change({ action: "off" }), "ghost"));
  } else {
    now.textContent = "No mode is on: your own settings.";
  }
  for (const mode of data.modes.filter((m) => !m.hidden)) {
    list.append(modeCard(mode, on && on.name === mode.name));
  }
  const gone = $("modes-hidden");
  gone.textContent = "";
  const hidden = data.modes.filter((m) => m.hidden);
  const removed = data.removed || [];
  for (const m of [...hidden, ...removed]) {
    gone.append(button(`Bring back ${m.title}`, () => change({ action: "show", name: m.name }), "ghost"));
  }
  $("modes-hidden-block").hidden = hidden.length + removed.length === 0;
  const rules = $("modes-rules");
  rules.textContent = "";
  for (const rule of data.rules || []) {
    const line = el("div", "mode-rule");
    line.append(el("span", "", rule.words),
      button("Remove", () => change({ action: "unrule", name: rule.mode }), "ghost"));
    rules.append(line);
  }
  $("modes-rules-block").hidden = !(data.rules || []).length;
}

function labelled(text, control) {
  const label = el("label", "mode-field");
  label.append(el("span", "", text), control);
  return label;
}

/** The editor for one mode, or a new one when `mode` is null. */
export function openEditor(mode) {
  if (!view || view.available === false) return;
  editing = mode ? { name: mode.name, builtin: mode.builtin } : { name: "", isNew: true };
  const form = $("modes-editor");
  form.textContent = "";
  form.hidden = false;
  const values = (mode && mode.values) || {};
  form.append(el("h3", "subhead", mode ? `Edit ${mode.title}` : "New mode"));

  if (!mode || !mode.builtin) {
    const name = el("input", "field");
    name.id = "modes-name";
    name.maxLength = 24;
    name.value = mode ? mode.name : "";
    name.placeholder = "A name, like Gym or Trip";
    form.append(labelled("Name", name));
  }

  const colours = el("div", "mode-swatches");
  colours.setAttribute("role", "radiogroup");
  colours.setAttribute("aria-label", "Colour");
  for (const c of view.choices.colour) {
    const box = el("input");
    box.type = "radio";
    box.name = "mode-colour";
    box.value = c.id;
    box.checked = (values.colour || "grey") === c.id;
    const swatch = el("label", "mode-swatch");
    swatch.title = c.name;
    swatch.append(box, dot(c.id), el("span", "sr-only", c.name));
    colours.append(swatch);
  }
  form.append(labelled("Colour", colours));

  for (const [key, text] of CHOICE_ROWS) {
    const options = view.choices[key] || [];
    if (!options.length) continue;
    const select = el("select", "field");
    select.dataset.key = key;
    select.append(new Option("Leave as is", ""));
    for (const o of options) select.append(new Option(o.name, String(o.id)));
    select.value = values[key] === undefined ? "" : String(values[key]);
    form.append(labelled(text, select));
  }

  const tools = el("fieldset", "mode-tools");
  tools.append(el("legend", "", "Tools the AI leaves alone in this mode"));
  for (const group of view.choices.tools_off) {
    const label = el("label");
    const box = el("input");
    box.type = "checkbox";
    box.value = group.id;
    box.checked = (values.tools_off || []).includes(group.id);
    label.append(box, document.createTextNode(` ${group.name}`));
    tools.append(label);
  }
  form.append(tools);

  const row = el("div", "row-actions");
  const save = el("button", "btn small", "Save");
  save.type = "submit";
  row.append(save, button("Cancel", closeEditor, "ghost"));
  if (mode && mode.builtin && mode.changed) {
    row.append(button("Reset to original", async () => {
      if (await change({ action: "reset", name: mode.name })) closeEditor();
    }, "ghost"));
  }
  if (mode && !mode.builtin) {
    row.append(button("Remove", async () => {
      if (globalThis.confirm && !globalThis.confirm(REMOVE_ASK)) return;
      if (await change({ action: "remove", name: mode.name })) closeEditor();
    }, "ghost"));
  }
  form.append(row);
  form.scrollIntoView({ block: "nearest" });
}

export function closeEditor() {
  editing = null;
  const form = $("modes-editor");
  if (form) {
    form.hidden = true;
    form.textContent = "";
  }
}

/** The editor's fields as they stand. */
function readEditor() {
  const form = $("modes-editor");
  const fields = {};
  for (const select of form.querySelectorAll("select[data-key]")) {
    fields[select.dataset.key] = select.value;
  }
  const colour = form.querySelector('input[name="mode-colour"]:checked');
  fields.colour = colour ? colour.value : "";
  fields.tools_off = [...form.querySelectorAll(".mode-tools input:checked")].map((b) => b.value);
  return fields;
}

/** The body Save sends, or a sentence saying what is missing. */
export function saveBody(edit, typedName, fields) {
  const values = editorValues(fields);
  const name = String(typedName || "").trim().toLowerCase();
  if (edit.isNew) {
    if (!name) return { why: "Give the mode a name." };
    return { body: { action: "save", name, values } };
  }
  const body = { action: "save", name: edit.name, values };
  if (!edit.builtin && name && name !== edit.name) body.new_name = name;
  return { body };
}

async function submit(event) {
  event.preventDefault();
  if (!editing) return;
  const typed = $("modes-name");
  const { body, why } = saveBody(editing, typed ? typed.value : "", readEditor());
  if (why) {
    say(why, "bad");
    return;
  }
  if (editing.isNew && view.modes.some((m) => m.name === body.name)) {
    say("There is already a mode by that name. Edit that one instead.", "bad");
    return;
  }
  if (await change(body)) closeEditor();
}

export async function load() {
  if (!$("modes-list")) return;
  try {
    if (!IS_TAURI) throw new Error("no desktop backend");
    paint(await TAURI.core.invoke("get_modes"));
  } catch (error) {
    paint({ available: false, why: problemWords(error) });
  }
}

/** One change. True when the PC said it did it. */
export async function change(body) {
  if (busy) return false;
  busy = true;
  say("Saving…");
  let ok = false;
  try {
    const out = await TAURI.core.invoke("modes_change", { body });
    ok = Boolean(out && out.ok);
    say(String((out && (out.said || out.error)) || (ok ? "Saved." : "Not changed.")), ok ? "ok" : "bad");
    if (out && out.modes) paint(out);
  } catch (error) {
    say(problemWords(error), "bad");
  } finally {
    busy = false;
  }
  return ok;
}

function wire() {
  $("modes-new")?.addEventListener("click", () => openEditor(null));
  $("modes-editor")?.addEventListener("submit", submit);
  $("tab-modes")?.addEventListener("click", load);
  window.addEventListener("focus", load);
  const listen = TAURI && TAURI.event && TAURI.event.listen;
  if (listen) {
    listen("jarvis-event", (event) => {
      if (event && event.payload && event.payload.kind === "modes") load();
    });
    listen("jarvis-resync", load);
  }
  load();
}

if ($("modes-list")) wire();
