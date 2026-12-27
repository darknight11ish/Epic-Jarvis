/**
 * The "What's new in Atlas" pop-up (the owner, 2026-12-27): shown once after an
 * update, new features first and bug fixes below, with "Show more" under each.
 *
 * The words are the PC's own record (`GET /api/recent-changes`, the `days`
 * list). This page adds none and changes nothing on the PC: the only thing it
 * writes is which titles it has already shown, in this window's own storage.
 * The phone's `WhatsNewPopup.kt` follows the same rules.
 */
import { call } from "./invoke-budget.js";

export const SEEN_KEY = "jarvis.whatsnew.seen";
/** The first pop-up, with nothing remembered yet, shows only the newest few. */
export const FIRST_TIME = 5;
/** Lines per list before "and N more". */
export const PER_LIST = 8;
/** How many titles are remembered; the PC sends 160 at most. */
const REMEMBER = 400;

/** The PC's answer as a flat list, in the order it sent, without the owner's
 *  own skills and plug-ins: those are not an update to Atlas. */
export function changes(answer) {
  const out = [];
  for (const day of Array.isArray(answer?.days) ? answer.days : []) {
    for (const item of Array.isArray(day?.items) ? day.items : []) {
      const title = String(item?.title ?? "").trim();
      if (!title || item.kind !== "atlas") continue;
      out.push({ title, detail: String(item.detail ?? "").trim(), fix: item.fix === true });
    }
  }
  return out;
}

/** What has not been shown before. `seen` is null the first time. */
export function unseen(all, seen) {
  if (!Array.isArray(seen)) return all.slice(0, FIRST_TIME);
  const had = new Set(seen);
  return all.filter((change) => !had.has(change.title));
}

/** The two lists, features first. */
export function lists(fresh) {
  return [
    { heading: "New features", items: fresh.filter((c) => !c.fix) },
    { heading: "Bug fixes", items: fresh.filter((c) => c.fix) },
  ].filter((list) => list.items.length > 0);
}

/** What to remember after showing: everything on record now, newest first. */
export function remember(all, seen) {
  const titles = all.map((c) => c.title);
  const now = new Set(titles);
  const older = (Array.isArray(seen) ? seen : []).filter((t) => !now.has(t));
  return [...titles, ...older].slice(0, REMEMBER);
}

function readSeen() {
  try {
    const stored = JSON.parse(localStorage.getItem(SEEN_KEY));
    return Array.isArray(stored) ? stored : null;
  } catch {
    return null;
  }
}

function itemNode(doc, change) {
  const li = doc.createElement("li");
  li.append(change.title);
  if (change.detail) {
    const more = doc.createElement("button");
    more.type = "button";
    more.className = "wn-more";
    more.textContent = "Show more";
    more.setAttribute("aria-expanded", "false");
    const detail = doc.createElement("p");
    detail.className = "wn-detail";
    detail.textContent = change.detail;
    detail.hidden = true;
    more.addEventListener("click", () => {
      detail.hidden = !detail.hidden;
      more.textContent = detail.hidden ? "Show more" : "Show less";
      more.setAttribute("aria-expanded", String(!detail.hidden));
    });
    li.append(more, detail);
  }
  return li;
}

export function paint(doc, box, fresh) {
  box.replaceChildren();
  for (const { heading, items } of lists(fresh)) {
    const h2 = doc.createElement("h2");
    h2.textContent = heading;
    const ul = doc.createElement("ul");
    ul.append(...items.slice(0, PER_LIST).map((c) => itemNode(doc, c)));
    if (items.length > PER_LIST) {
      const rest = doc.createElement("li");
      rest.className = "wn-rest";
      rest.textContent = `And ${items.length - PER_LIST} more.`;
      ul.append(rest);
    }
    box.append(h2, ul);
  }
}

/** The PC part of Atlas may still be starting after an update: ask again for a
 *  while, then give up without a word. */
const TRIES = 30;
const WAIT_MS = 20_000;

async function ask() {
  for (let i = 0; i < TRIES; i += 1) {
    try {
      const answer = await call("get_recent_changes", {}, "read");
      if (answer && answer.available !== false) return answer;
      return null; // an older PC: it will not start answering by waiting
    } catch {
      await new Promise((done) => setTimeout(done, WAIT_MS));
    }
  }
  return null;
}

function applyTheme(name) {
  if (["deep-space", "paper", "high-contrast"].includes(name)) {
    document.documentElement.setAttribute("data-theme", name);
  } else {
    document.documentElement.removeAttribute("data-theme");
  }
}

async function start() {
  const tauri = globalThis.__TAURI__;
  if (!tauri?.window) return;
  const win = tauri.window.getCurrentWindow();
  const close = () => win.close().catch(() => {});

  call("get_theme", {}, "read").then(applyTheme).catch(() => {});

  const answer = await ask();
  const all = changes(answer);
  const seen = readSeen();
  const fresh = unseen(all, seen);
  if (!fresh.length) return close();

  paint(document, document.getElementById("wn-body"), fresh);
  document.getElementById("wn-close").addEventListener("click", close);
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") close();
  });
  await win.show();
  await win.setFocus().catch(() => {});
  // Remembered once it is on screen, so closing it any way is enough.
  try {
    localStorage.setItem(SEEN_KEY, JSON.stringify(remember(all, seen)));
  } catch { /* no storage: it shows again next start, which is harmless */ }
}

// Only in the real page: a test loads the rules above without one.
if (typeof document !== "undefined" && document.getElementById("wn-body")) start();
