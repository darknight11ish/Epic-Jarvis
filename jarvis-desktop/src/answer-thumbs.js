/**
 * Thumbs on answers in the Atlas bar (2026-12-19, one of the Claude Duet
 * ideas the owner chose). The bar has always put "Was this answer right?
 * Right / Wrong" under a finished answer (feedback.patch). With this on, the
 * same two marks are drawn as a thumbs up and a thumbs down - the same marks,
 * the same answer id, tap again to take it back. Off by default.
 *
 * This computer's own choice, localStorage `jarvis.answerThumbs`. By chat:
 * "turn on thumbs under answers" (`answer_thumbs`, app-settings-route.js).
 * The phone keeps its own (Look.answerThumbs), where the thumbs also come out
 * of the answer's menu to sit under every answer.
 */

export const THUMBS_KEY = "jarvis.answerThumbs";

export const THUMBS_WORDS = Object.freeze({
  label: "Thumbs under answers",
  line: "Shows Right and Wrong under an answer as a thumbs up and a thumbs down. Off keeps the words.",
});

/** Whether thumbs are on. Unreadable storage is off. */
export function thumbsOn(storage = globalThis.localStorage) {
  try {
    return Boolean(storage) && storage.getItem(THUMBS_KEY) === "on";
  } catch {
    return false;
  }
}

/** Saves "on" or "off". Returns whether it saved. */
export function saveThumbs(value, storage = globalThis.localStorage) {
  if (value !== "on" && value !== "off") return false;
  try {
    if (!storage) return false;
    storage.setItem(THUMBS_KEY, value);
    return true;
  } catch {
    return false;
  }
}

/** What the mark row shows: the words, or thumbs with their words for a screen reader. */
export function markLabels(on) {
  return on
    ? { question: "", right: "👍", wrong: "👎", rightName: "Mark this answer right", wrongName: "Mark this answer wrong" }
    : { question: "Was this answer right?", right: "Right", wrong: "Wrong", rightName: "", wrongName: "" };
}
