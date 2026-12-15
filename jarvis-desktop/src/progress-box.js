/**
 * The floating progress box (progress_box.rs). Draws the PC's "now" list:
 * a title, a line of plain facts, and a bar only when the PC gave a percent.
 * Nothing is invented here and the page can do nothing but read the theme.
 */
const TAURI = globalThis.__TAURI__;
const list = globalThis.document ? document.getElementById("list") : null;

export function span(seconds) {
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return `${s} s`;
  if (s < 3600) return `${Math.floor(s / 60)} min ${s % 60} s`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ${Math.floor((s % 3600) / 60)} min`;
  const days = Math.floor(s / 86400);
  return `${days} ${days === 1 ? "day" : "days"} ${Math.floor((s % 86400) / 3600)} h`;
}

// The line under a title is never blank (2026-12-13: the owner's box said only
// "A background job" with nothing under it). When the PC gave no step and no
// time, it still says the work is going on.
export function line(item) {
  const parts = [];
  if (item.step) parts.push(item.of ? `${item.step} of ${item.of}` : String(item.step));
  if (Number.isFinite(item.seconds)) parts.push(`${span(item.seconds)} so far`);
  if (Number.isFinite(item.seconds_left) && item.seconds_left >= 1) {
    parts.push(`about ${span(item.seconds_left)} left${item.estimated ? " (estimate)" : ""}`);
  }
  return parts.join(" · ") || "Running now";
}

// 2026-12-14 ("the atlas background job window even when blank remains open
// ... even though nothing is running"): the box is now shown only while
// something is really running, unless the owner chose "Keep the progress box
// on screen". In that case an empty list says so in words, never a blank box.
export const NOTHING = "Nothing is running right now.";

function render(items) {
  if (!items.length) {
    const li = document.createElement("li");
    const title = document.createElement("span");
    title.className = "line";
    title.textContent = NOTHING;
    li.append(title);
    list.replaceChildren(li);
    return;
  }
  list.replaceChildren(
    ...items.slice(0, 2).map((item) => {
      const li = document.createElement("li");
      const title = document.createElement("span");
      title.className = "title";
      title.textContent = String(item.title || "Working");
      const detail = document.createElement("span");
      detail.className = "line";
      detail.textContent = line(item);
      li.append(title, detail);
      if (item.note) {
        // A job that has gone quiet says it may be stuck (backend _job_items).
        const note = document.createElement("span");
        note.className = item.stuck ? "line stuck" : "line";
        note.textContent = String(item.note);
        li.append(note);
      }
      if (Number.isFinite(item.percent)) {
        const bar = document.createElement("progress");
        bar.max = 100;
        bar.value = item.percent;
        li.append(bar);
      }
      return li;
    }),
  );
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
