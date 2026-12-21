/**
 * "How full is this chat" (2026-12-13; backend jarvis_chat_fullness.py;
 * JARVIS-API.md "How full is this chat").
 *
 * The PC re-reads only the owner's own number of earlier questions ("Earlier
 * questions Atlas re-reads", 30 unless changed; the PC's GET answer carries it
 * as `max_exchanges`), and the quickbar re-sends at most MAX_CHARS characters
 * (chat-history.js); past either, the oldest pairs go without a word, so a
 * long chat quietly forgets how it began. "Full" is counted against the
 * owner's number, never the app's MAX_EXCHANGES ceiling (the owner's pick of
 * 2026-12-20). This module turns this window's OWN
 * history into one short line under the chat - only once it is half full - and,
 * once it is nearly full, a "Start fresh with a summary" button.
 *
 * The words are the PC's own, byte for byte (jarvis_chat_fullness.py; the
 * phone's ChatFullness.kt holds the same; backend/test_chat_fullness.py checks
 * all three). Nothing here is sent anywhere: the line is counted from the
 * window, and the switch is read by main.js through `get_chat_fullness`.
 *
 * The summary carried into the new chat is the model's own answer to
 * SUMMARY_ASK. It is seeded as ONE pair, SEED_QUESTION and that answer, with
 * NO provenance tag - so the PC reads the question as "unknown", never as the
 * owner's own words (fail closed, chat-history.js).
 *
 * @module chat-fullness
 */

import { MAX_CHARS, MAX_EXCHANGES, historyChars } from "./chat-history.js";

export const SHOW_AT = 50;
/** The PC's own default for "Earlier questions Atlas re-reads", used until
 *  the PC has said the owner's number (jarvis_chat_fullness.DEFAULT_EXCHANGES). */
export const DEFAULT_EXCHANGES = 30;
export const NEAR_AT = 80;

export const SWITCH = "Show how full the chat is";
export const DETAIL =
  "A short line under the chat once it is half full. Atlas re-reads only as many earlier questions as Earlier questions Atlas re-reads says, so near the end it offers to start fresh and carry a summary.";
export const LINE = "This chat is about {pct}% full.";
export const LINE_NEAR = "This chat is about {pct}% full. Soon Atlas starts forgetting how it began.";
export const BUTTON = "Start fresh with a summary";
export const SUMMARY_ASK =
  "Sum up our chat so far in a few short lines, so I can carry it into a new chat. Only what we said, nothing new.";
export const SEED_QUESTION = "What did we talk about in the last chat?";
export const CARRIED = "New chat started. Atlas carried a short summary of the last one.";

/** The owner's number of earlier questions from the PC's answer, kept between
 *  1 and the app's ceiling; DEFAULT_EXCHANGES when the PC says none. */
export function exchangesLimit(answer) {
  const n = answer && typeof answer === "object" ? answer.max_exchanges : undefined;
  if (!Number.isInteger(n) || n < 1) return DEFAULT_EXCHANGES;
  return Math.min(n, MAX_EXCHANGES);
}

/** How full, 0-100: whichever limit is nearer, rounded. `limit` is the
 *  owner's own number of earlier questions. */
export function percent(exchanges, chars, limit = DEFAULT_EXCHANGES) {
  const n = Math.max(0, Number(exchanges) || 0);
  const c = Math.max(0, Number(chars) || 0);
  const lim = Math.max(1, Math.min(MAX_EXCHANGES, Number(limit) || DEFAULT_EXCHANGES));
  const raw = Math.max(n / lim, c / MAX_CHARS);
  return Math.max(0, Math.min(100, Math.floor(raw * 100 + 0.5)));
}

/** This window's history, measured. */
export function windowPercent(window, limit = DEFAULT_EXCHANGES) {
  const w = Array.isArray(window) ? window : [];
  return percent(w.length, historyChars(w), limit);
}

/**
 * What to draw under the chat: `{line, button}` - `line` null while the chat
 * is under half full (and when the switch is off), `button` true once it is
 * nearly full.
 */
export function fullnessView(window, on = true, limit = DEFAULT_EXCHANGES) {
  if (!on) return { line: null, button: false, pct: 0 };
  const pct = windowPercent(window, limit);
  if (pct < SHOW_AT) return { line: null, button: false, pct };
  const near = pct >= NEAR_AT;
  return { line: (near ? LINE_NEAR : LINE).replace("{pct}", String(pct)), button: near, pct };
}

/** The new chat's history after a summary came back: one pair, no tag. */
export function seededWindow(summary) {
  const text = typeof summary === "string" ? summary.trim() : "";
  return text ? [{ question: SEED_QUESTION, answer: text }] : [];
}

/** The switch's answer, read: ON unless the PC says exactly false, so an older
 *  PC (no route) still shows the line - it is drawn from this window alone. */
export function switchOn(answer) {
  return !(answer && typeof answer === "object" && answer.enabled === false);
}
