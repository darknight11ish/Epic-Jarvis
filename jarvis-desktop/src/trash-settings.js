/**
 * Settings -> "Trash" (2026-12-13; jarvis_trash.py, GET/POST /api/trash).
 *
 * The owner's ask: anything Atlas deletes, notes or files, goes to a trash bin
 * first and is kept for a set time - 30 days unless he changes it, for
 * everything, for one type of item, or for one item.
 *
 * What this page shows, all of it the PC's own words:
 *   - the keep times: the default, and one line per type (notes, documents,
 *     pictures, other files) that either follows the default or has its own;
 *   - one row per item: its name, type, size, age, where it came from and when
 *     it goes, with Restore, a keep-time choice for that item, and
 *     "Delete for good...";
 *   - "Empty trash...".
 *
 * TWO Rust commands (src-tauri/src/trash_settings.rs): get_trash and
 * trash_change {action, id, ids, keep, defaultKeep, types}. Restoring and a
 * LONGER keep time happen at once. Deleting for good, emptying and a SHORTER
 * keep time only ASK: the PC raises ONE approval card that lists what would be
 * deleted, and nothing happens without a person's yes - so this page never
 * shows a change because of a click; it paints the PC's own answer, and while a
 * card waits it re-reads (settings-live.js) until the PC answers.
 *
 * @module trash-settings
 */

import { liveRow } from "./settings-live.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const $ = (id) => document.getElementById(id);

/** The keep times offered in every choice, in days, then "forever". */
export const CHOICES = [7, 14, 30, 60, 90, 180, 365, "forever"];

export function problemWords(error) {
  const said = String((error && error.message) || error || "").trim();
  if (!said || /[{}<>]|::|not allowed|undefined|null/i.test(said) || said.length > 400) {
    return "Try again in a moment, or restart Atlas Desktop.";
  }
  return said;
}

export function keepWords(value) {
  if (value === "forever") return "Forever";
  const n = Number(value);
  if (!Number.isInteger(n) || n < 1) return "";
  if (n % 365 === 0) return n === 365 ? "1 year" : `${n / 365} years`;
  if (n % 7 === 0) return n === 7 ? "1 week" : `${n / 7} weeks`;
  return n === 1 ? "1 day" : `${n} days`;
}

/** A choice's value as the PC reads it: a number of days, "forever" or "default". */
export function choiceValue(raw) {
  if (raw === "forever" || raw === "default") return raw;
  const n = Number(raw);
  return Number.isInteger(n) && n >= 1 && n <= 3650 ? n : undefined;
}

function node(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined) el.textContent = text;
  return el;
}

function option(value, text, selected) {
  const o = node("option", "", text);
  o.value = String(value);
  if (selected) o.selected = true;
  return o;
}

/**
 * The options of one keep-time choice. `first` is the leading "follow" option
 * ({value, text}) or null; `current` is the value now in force, added when it is
 * not one of the usual choices, so the page never shows a time the PC does not have.
 * The "follow" option is chosen when `current` is null (the PC's word for "no
 * keep time of its own").
 */
export function choicePlan(current, first) {
  const out = [];
  if (first) out.push({ value: first.value, text: first.text, selected: current === null || current === undefined });
  const list = [...CHOICES];
  if (current !== null && current !== undefined && !list.includes(current)) list.push(current);
  for (const c of list.sort((a, b) => (a === "forever" ? 1 : b === "forever" ? -1 : a - b))) {
    out.push({ value: c, text: keepWords(c), selected: c === current });
  }
  return out;
}

function select(id, plan, onPick, disabled) {
  const sel = node("select", "");
  if (id) sel.id = id;
  for (const p of plan) sel.append(option(p.value, p.text, p.selected));
  sel.disabled = disabled;
  sel.addEventListener("change", () => onPick(sel.value));
  return sel;
}

let busy = false;
let view = null;
let live = null;

/** What one item's row says and offers, from the PC's own row. */
export function rowPlan(item) {
  const age = item.age_days === 0 ? "deleted today" : item.age_days === 1 ? "1 day old" : `${item.age_days} days old`;
  return {
    title: `${item.name} – ${item.type_words}, ${item.size_words}, ${age}`,
    said: [item.said, item.from ? `From ${item.from}.` : ""].filter(Boolean).join(" "),
    canKeep: item.by_atlas === true,
  };
}

export function paint(state, message, mood) {
  view = state;
  const keepBox = $("tr-keep");
  const box = $("tr-rows");
  const line = $("tr-status");
  const summary = $("tr-summary");
  const empty = $("tr-empty");
  const off = state.available === false;
  if (keepBox) {
    keepBox.replaceChildren();
    if (!off && state.keep) {
      const row = node("div", "row");
      row.append(node("span", "label", "Keep deleted things for"));
      row.append(select("tr-default", choicePlan(state.keep.default, null),
        (v) => change({ action: "settings", defaultKeep: choiceValue(v) }), busy));
      keepBox.append(row);
      for (const t of state.keep.types || []) {
        const r = node("div", "row");
        r.dataset.type = t.type;
        r.append(node("span", "label", t.words));
        r.append(select("", choicePlan(t.keep, { value: "default", text: `Same as the default (${keepWords(state.keep.default)})` }),
          (v) => change({ action: "settings", types: { [t.type]: choiceValue(v) } }), busy));
        keepBox.append(r);
      }
    }
  }
  if (summary) {
    summary.textContent = off ? "" : state.count
      ? `${state.count} item${state.count === 1 ? "" : "s"}, ${state.size_words}.`
      : "The trash is empty.";
  }
  if (box) {
    box.replaceChildren();
    if (!off) {
      for (const item of state.items || []) {
        const plan = rowPlan(item);
        const row = node("div", "row");
        row.dataset.id = item.id;
        row.append(node("span", "label", plan.title), node("span", "note", plan.said));
        const restore = node("button", "btn small", "Restore");
        restore.type = "button";
        restore.disabled = busy;
        restore.addEventListener("click", () => change({ action: "restore", id: item.id }));
        row.append(restore);
        if (plan.canKeep) {
          row.append(select("", choicePlan(item.keep, { value: "default", text: `Same as its type` }),
            (v) => change({ action: "keep", id: item.id, keep: choiceValue(v) }), busy));
        }
        const forGood = node("button", "btn small danger", "Delete for good…");
        forGood.type = "button";
        forGood.disabled = busy;
        forGood.addEventListener("click", () => change({ action: "delete", ids: [item.id] }));
        row.append(forGood);
        box.append(row);
      }
      if (state.truncated) box.append(node("p", "note", "Only the newest 500 are listed here."));
    }
  }
  if (empty) empty.disabled = busy || off || !state.count;
  if (!line) return;
  if (off) {
    line.textContent = state.why || "The trash bin is not available on this PC.";
    line.dataset.mood = "bad";
    return;
  }
  const waiting = state.waiting ? "A trash card is waiting for your yes on the PC. " : "";
  const vault = state.vault ? `${state.vault} ` : "";
  line.textContent = message || `${waiting}${vault}`.trim();
  line.dataset.mood = message ? mood || "ok" : vault ? "bad" : "ok";
}

export async function load() {
  try {
    if (!IS_TAURI) throw new Error("no desktop backend");
    paint(await TAURI.core.invoke("get_trash"));
  } catch (error) {
    paint({ available: false, why: problemWords(error) });
  }
}

/** ONE change. `args` is exactly what trash_change takes, nothing more. */
export async function change(args) {
  if (busy) return;
  if (args.keep === undefined && args.action === "keep") return;
  busy = true;
  paint(view || { available: true, items: [] }, "Asking…");
  try {
    const out = await TAURI.core.invoke("trash_change", args);
    paint(out.view || view, String((out && out.message) || "Done."), "ok");
    // A card is waiting on the PC: re-read every few seconds until it is answered.
    if (out && out.waiting === true && live) live.hold();
  } catch (error) {
    paint(view || { available: true, items: [] }, problemWords(error), "bad");
  } finally {
    busy = false;
    if (view) paint(view, $("tr-status") && $("tr-status").textContent, $("tr-status") && $("tr-status").dataset.mood);
  }
}

if ($("tr-rows")) {
  const empty = $("tr-empty");
  if (empty) empty.addEventListener("click", () => change({ action: "empty" }));
  live = liveRow({ read: load, kinds: null });
}
