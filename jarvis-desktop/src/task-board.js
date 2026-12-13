/**
 * Brain -> Work -> "Tasks board" (2026-12-12; jarvis_task_board.py, GET/POST
 * /api/task-board).
 *
 * Every job, background job and running task Atlas has, in four columns:
 * Working, Ready for you, Stopped, Done. TWO Rust commands
 * (src-tauri/src/task_board.rs): get_task_board and close_task_board_item {id}.
 *
 * EVERY WORD IS THE PC'S. The board carries no job's own text (no title, goal,
 * note or question); each item says what kind of work it is and where it can be
 * steered, in fixed words the PC wrote. Pause, Resume, Cancel, Retry and
 * answers stay where they already are (the job list, Background jobs, the
 * approval cards). This card only shows, and closes.
 *
 * ONLY A PERSON CLOSES. A finished or stopped item stays on the board until
 * someone presses Close here or on the phone. Closing takes it off the board;
 * it cancels, undoes and approves nothing, and the PC refuses an item that is
 * still Working or Ready for you.
 *
 * @module task-board
 */

import { liveRow } from "./settings-live.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const $ = (id) => document.getElementById(id);

export function problemWords(error) {
  const said = String((error && error.message) || error || "").trim();
  if (!said || /[{}<>]|::|not allowed|undefined|null/i.test(said) || said.length > 400) {
    return "Try again in a moment, or restart Atlas Desktop.";
  }
  return said;
}

/** One item's second line: its state, its step and where to steer it. */
export function itemDetail(item) {
  const parts = [String(item.state_words || "")];
  if (item.step && item.steps) parts.push(`step ${item.step} of ${item.steps}`);
  if (typeof item.percent === "number") parts.push(`${item.percent}%`);
  if (item.where) parts.push(`in ${item.where}`);
  return parts.filter(Boolean).join(" · ");
}

function node(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined) el.textContent = text;
  return el;
}

let busy = false;
let view = null;

/** Paint the whole board from the PC's answer. */
export function paint(state, message, mood) {
  view = state;
  const board = state && state.task_board;
  const root = $("tb-columns");
  const line = $("tb-status");
  const unavailable = !board || state.available === false;
  if (root) {
    root.replaceChildren();
    for (const column of (board && board.columns) || []) {
      const box = node("div", "tb-column");
      box.dataset.column = column.key;
      box.append(node("h3", "subhead", `${column.title} (${column.count})`));
      if (!column.items || column.items.length === 0) {
        box.append(node("p", "note", "Nothing here."));
      }
      for (const item of column.items || []) {
        const row = node("div", "row tb-item");
        row.dataset.item = item.id;
        const words = node("div", "tb-words");
        words.append(node("span", "label", String(item.what || "")));
        words.append(node("span", "note", itemDetail(item)));
        row.append(words);
        if (item.can_close === true) {
          const button = node("button", "btn small", "Close");
          button.type = "button";
          button.disabled = busy;
          button.addEventListener("click", () => closeItem(item.id));
          row.append(button);
        }
        box.append(row);
      }
      if (column.count > (column.items || []).length) {
        box.append(node("p", "note", `And ${column.count - column.items.length} older.`));
      }
      root.append(box);
    }
  }
  if (!line) return;
  if (unavailable) {
    line.textContent = (state && state.why) || "The Tasks board is not available on this PC.";
    line.dataset.mood = "bad";
    return;
  }
  const unread = (board.unread || []).length
    ? `Could not read: ${board.unread.join(", ")}.`
    : "";
  line.textContent = message || unread;
  line.dataset.mood = message ? (mood || "ok") : unread ? "bad" : "ok";
}

export async function load() {
  try {
    if (!IS_TAURI) throw new Error("no desktop backend");
    paint(await TAURI.core.invoke("get_task_board"));
  } catch (error) {
    paint({ available: false, why: problemWords(error) });
  }
}

/** Close ONE finished or stopped item. The PC decides; this only asks. */
export async function closeItem(id) {
  if (busy) return;
  busy = true;
  if (view) paint(view, "Closing…");
  try {
    const out = await TAURI.core.invoke("close_task_board_item", { id });
    paint({ task_board: out && out.task_board }, String((out && out.message) || "Closed."), "ok");
  } catch (error) {
    if (view) paint(view, problemWords(error), "bad");
  } finally {
    busy = false;
    const line = $("tb-status");
    if (view) paint(view, line && line.textContent, line && line.dataset.mood);
  }
}

if ($("tb-columns")) {
  liveRow({ read: load, kinds: null });
}
