/**
 * The job card under an answer (2026-12-19, one of the Claude Duet ideas the
 * owner chose): while a long answer is being worked on, a small card under it
 * in the Atlas bar says what the PC is doing for it - the PC's own title
 * ("GitHub: merging pull request #2191"), "Step 2 of 5" with a bar when the
 * PC counts steps, and the time so far - and when the answer ends it closes
 * to "Done · took 48 s". On by default since 2026-12-24 (the owner: visual
 * extras start on).
 *
 * The words are the PC's: the `answer` item of `GET /api/task`'s `now` list
 * (jarvis_task_control.py), the same list the floating "Atlas is working" box
 * reads. progress_box.rs sends the bar that one item, and only one that is
 * not marked as the phone's turn. Nothing here asks the PC for anything, and
 * the card has no buttons: Stop is the bar's own Stop, as always.
 *
 * This computer's own choice, localStorage `jarvis.jobCard`. By chat:
 * "turn on job cards" (`job_card`, app-settings-route.js). The phone builds
 * the same card from the same item (net/JobCard.kt).
 */

import { span } from "./preset-loading.js";

export const JOB_KEY = "jarvis.jobCard";

/** A card only for work that has run this long, so a quick answer stays plain. */
export const JOB_MIN_SECONDS = 5;

export const JOB_WORDS = Object.freeze({
  label: "Job cards under answers",
  done: (s) => (Number.isFinite(s) ? `Done · took ${span(s)}` : "Done"),
  stuck: "It may be stuck",
});

/** Whether job cards are on: unless turned off here. Unreadable storage is off. */
export function jobOn(storage = globalThis.localStorage) {
  try {
    return Boolean(storage) && storage.getItem(JOB_KEY) !== "off";
  } catch {
    return false;
  }
}

/** Saves "on" or "off". Returns whether it saved. */
export function saveJob(value, storage = globalThis.localStorage) {
  if (value !== "on" && value !== "off") return false;
  try {
    if (!storage) return false;
    storage.setItem(JOB_KEY, value);
    return true;
  } catch {
    return false;
  }
}

/**
 * What the card shows for one `now` item, or null for none: not an answer
 * item, the phone's turn, no title, or not long enough yet.
 * `{ title, step, fraction, time, note }` - `fraction` 0..1 or null.
 */
export function cardFor(item) {
  if (!item || typeof item !== "object" || item.kind !== "answer") return null;
  if (item.device === "phone") return null;
  const title = String(item.title || "").trim();
  if (!title) return null;
  const seconds = Number.isFinite(item.seconds) ? item.seconds : null;
  if (seconds === null || seconds < JOB_MIN_SECONDS) return null;
  const counted = Number.isInteger(item.step) && Number.isInteger(item.of) && item.of > 0;
  return {
    title,
    step: counted ? `Step ${Math.min(item.step, item.of)} of ${item.of}` : "",
    fraction: Number.isFinite(item.percent)
      ? Math.max(0, Math.min(1, item.percent / 100))
      : counted ? Math.max(0, Math.min(1, item.step / item.of)) : null,
    time: `${span(seconds)} so far`,
    seconds,
    note: item.stuck ? String(item.note || JOB_WORDS.stuck) : "",
  };
}

/** The one line a screen reader hears, and the card's tooltip. */
export function cardLine(card) {
  if (!card) return "";
  return [card.title, card.step, card.time, card.note].filter(Boolean).join(" · ");
}

/**
 * Paints the card into `box` (title, bar, meta), or hides it. `done` is the
 * last card seen once the answer ended: it closes to one "Done" line.
 */
export function paintJobCard(box, card, done = null) {
  if (!box) return;
  const title = box.querySelector(".job-card-title");
  const bar = box.querySelector(".job-card-bar");
  const fill = bar && bar.firstElementChild;
  const meta = box.querySelector(".job-card-meta");
  const shown = card || done;
  box.hidden = !shown;
  if (!shown) return;
  if (title) title.textContent = shown.title;
  if (card) {
    if (bar) bar.hidden = card.fraction === null;
    if (fill && card.fraction !== null) fill.style.width = `${Math.round(card.fraction * 100)}%`;
    if (meta) meta.textContent = [card.step, card.time, card.note].filter(Boolean).join(" · ");
    box.title = cardLine(card);
  } else {
    if (bar) bar.hidden = true;
    if (meta) meta.textContent = JOB_WORDS.done(done.seconds);
    box.title = `${done.title} · ${JOB_WORDS.done(done.seconds)}`;
  }
}
