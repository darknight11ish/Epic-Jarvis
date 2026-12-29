/**
 * The floating progress box (progress_box.rs). Draws the PC's "now" list:
 * a title, a line of plain facts, and a bar only when the PC gave a percent.
 *
 * Since 2026-12-18 the PC's turn item also names the real work and whose
 * turn it is (backend jarvis_task_control._turn_items): its `title` is the
 * task label ("GitHub: merging pull request #2191"), `device: "phone"` is
 * drawn as "from Android", and `conversation_id` turns the item into a
 * one-click way to open that conversation. Nothing is invented here: no id,
 * no label, no origin is ever made up by this page.
 *
 * The box is otherwise read-only. It may read the theme and open ONE existing
 * conversation window through `open_conversation_window` (the same navigation
 * command the HUD already holds; capabilities/progress-box.json grants it
 * through the narrow `progress-box-open` set). It cannot send, approve, change
 * a setting or ask for a different route.
 */
const TAURI = globalThis.__TAURI__;
const list = globalThis.document ? document.getElementById("list") : null;

/** A conversation id the PC may send: the same shape jarvis_chat_log keeps. */
const VALID_ID = /^[A-Za-z0-9_-]{8,64}$/;

export function span(seconds) {
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return `${s} s`;
  if (s < 3600) return `${Math.floor(s / 60)} min ${s % 60} s`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ${Math.floor((s % 3600) / 60)} min`;
  const days = Math.floor(s / 86400);
  return `${days} ${days === 1 ? "day" : "days"} ${Math.floor((s % 86400) / 3600)} h`;
}

/** "from Android" for a turn whose source was the phone; "" otherwise.
 *  Desktop/hud turns are on this PC already, so they get no origin suffix. */
export function fromWords(device) {
  return String(device || "").trim().toLowerCase() === "phone" ? "from Android" : "";
}

// The line under a title is never blank (2026-12-13: the owner's box said only
// "A background job" with nothing under it). When the PC gave no step and no
// time, it still says the work is going on. A phone-sourced turn says where it
// came from first (2026-12-18), so the line reads "from Android · 12 s so far".
export function line(item) {
  const parts = [];
  const from = fromWords(item.device);
  if (from) parts.push(from);
  if (item.step) parts.push(item.of ? `${item.step} of ${item.of}` : String(item.step));
  if (Number.isFinite(item.seconds)) parts.push(`${span(item.seconds)} so far`);
  if (Number.isFinite(item.seconds_left) && item.seconds_left >= 1) {
    parts.push(`about ${span(item.seconds_left)} left${item.estimated ? " (estimate)" : ""}`);
  }
  // A waiting card is not running: say where to answer it.
  if (item.kind === "approval") return "Not running yet. Answer the card in the Atlas bar.";
  return parts.join(" · ") || "Running now";
}

// 2026-12-14 ("the atlas background job window even when blank remains open
// ... even though nothing is running"): the box is now shown only while
// something is really running, unless the owner chose "Keep the progress box
// on screen". In that case an empty list says so in words, never a blank box.
export const NOTHING = "Nothing is running right now.";

/** Can this item's conversation be opened? Only a real id the PC sent. */
export function openable(item) {
  return Boolean(item && typeof item.conversation_id === "string"
    && VALID_ID.test(item.conversation_id));
}

/**
 * Open ONE conversation in a chat window, through the desktop's own
 * `open_conversation_window` (the same navigation command the HUD uses:
 * it cleans the id again, focuses a window already showing that chat, and
 * obeys App lock). `invoke` is only for tests; the page uses the Tauri core.
 *
 * Returns "opened", "invalid", "unavailable" or "failed" so the caller can
 * say something honest instead of a silent no-op.
 */
export async function openConversation(id, invoke) {
  const conv = typeof id === "string" ? id : "";
  if (!VALID_ID.test(conv)) return "invalid";
  try {
    if (typeof invoke === "function") {
      await invoke("open_conversation_window", { conversation: conv });
    } else if (TAURI && TAURI.core && typeof TAURI.core.invoke === "function") {
      await TAURI.core.invoke("open_conversation_window", { conversation: conv });
    } else {
      return "unavailable";
    }
    return "opened";
  } catch (error) {
    return "failed";
  }
}

/** A short sentence in the box's own status line, or "" to clear it. */
function say(text) {
  if (!globalThis.document) return;
  const node = document.getElementById("say");
  if (!node) return;
  node.textContent = String(text || "");
  node.hidden = !node.textContent;
}

/**
 * The list items as real nodes - pure apart from the document it is handed,
 * so tests can drive the click without a browser. A clickable item carries
 * a real <button>: keyboard Enter/Space work, and it sits inside the item
 * without a `data-tauri-drag-region`, so a press is a press and not a drag.
 */
export function itemNodes(items, doc) {
  return items.slice(0, 2).map((item) => {
    const li = doc.createElement("li");
    const head = doc.createElement("div");
    head.className = "head";
    const title = doc.createElement("span");
    title.className = "title";
    title.textContent = String(item.title || "Working");
    head.append(title);
    const canOpen = openable(item);
    if (canOpen) {
      const open = doc.createElement("button");
      open.type = "button";
      open.className = "open";
      open.textContent = "Open conversation";
      open.title = "Open this conversation in an Atlas window";
      open.addEventListener("click", async (event) => {
        if (event && typeof event.preventDefault === "function") event.preventDefault();
        if (event && typeof event.stopPropagation === "function") event.stopPropagation();
        open.disabled = true;
        const result = await openConversation(item.conversation_id);
        if (result === "opened") {
          say("");
          return;
        }
        open.disabled = false;
        say(result === "unavailable"
          ? "Opening a conversation needs the Atlas desktop app."
          : "That conversation could not be opened. It may not be saved yet.");
      });
      head.append(open);
    }
    li.append(head);
    const detail = doc.createElement("span");
    detail.className = "line";
    detail.textContent = line(item);
    li.append(detail);
    if (item.note) {
      // A job that has gone quiet says it may be stuck (backend _job_items).
      const note = doc.createElement("span");
      note.className = item.stuck ? "line stuck" : "line";
      note.textContent = String(item.note);
      li.append(note);
    }
    if (Number.isFinite(item.percent)) {
      const bar = doc.createElement("progress");
      bar.max = 100;
      bar.value = item.percent;
      li.append(bar);
    }
    return li;
  });
}

function render(items) {
  if (!list) return;
  if (!items.length) {
    const li = document.createElement("li");
    const title = document.createElement("span");
    title.className = "line";
    title.textContent = NOTHING;
    li.append(title);
    list.replaceChildren(li);
    say("");
    return;
  }
  list.replaceChildren(...itemNodes(items, document));
}

function applyTheme(name) {
  if (["deep-space", "paper", "high-contrast"].includes(name)) {
    document.documentElement.setAttribute("data-theme", name);
  } else {
    document.documentElement.removeAttribute("data-theme");
  }
}

if (TAURI && TAURI.event) {
  TAURI.event.listen("progress-box", (event) => render(Array.isArray(event.payload) ? event.payload : []));
  TAURI.event.listen("theme-changed", (event) => applyTheme(event.payload));
  TAURI.core.invoke("get_theme").then(applyTheme).catch(() => {});
}
