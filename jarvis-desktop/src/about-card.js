/**
 * The "About you" card, in the Brain window's Memory tab - the owner's choice
 * of 2026-12-06 ("Finish the About-you card"; JARVIS-API.md `/api/about`).
 *
 * A short card of plain lines about the owner that Atlas reads before every
 * LOCAL chat. Lines are drafted by fixed rules from facts the owner already
 * approved, and only the owner's yes puts a draft on the card. Lines sit under
 * sections; "Health" stays on the PC by rule. Once a week Atlas asks "still
 * right?" about the few lines confirmed longest ago - one tap each.
 *
 * This module holds the words and reads what the PC sends; brain.js holds the
 * state and draws the card, and calls the two Rust commands
 * (src-tauri/src/brain/about.rs): brain_about (a read, with its words taken
 * out while the private lists are hidden) and brain_about_act (ONE action per
 * call, held on a stale link, no card - the owner's own tap).
 *
 * The phone says the same words (net/AboutCard.kt).
 *
 * @module about-card
 */

export const ABOUT_TITLE = "About you";
export const ABOUT_DETAIL =
  "A short card Atlas reads before every chat. Nothing changes on it without your yes. " +
  "Lines under Health never leave your PC.";

export const ABOUT_ON_NOTE = "The card is on. Atlas reads it before every chat.";
export const ABOUT_OFF_NOTE = "The card is off. Atlas does not read it. Your lines are kept.";
export const TURN_ON = "Turn on";
export const TURN_OFF = "Turn off";

export const MAKE_DRAFT = "Draft it from what I have told Atlas";
export const DRAFT_TITLE = "Atlas drafted a change";
export const DRAFT_ADD = "Add: ";
export const DRAFT_REMOVE = "Take off: ";
export const USE_IT = "Use it";
export const NOT_NOW = "Not now";

export const EMPTY_CARD =
  "Nothing on the card yet. Turn it on, then draft it from what you have told Atlas, " +
  "or write a line yourself.";

export const WHY = "Why?";
export const WHY_HIDE = "Hide";
export const REMOVE = "Remove";
export const LOCAL_ONLY = "Stays on your PC";
export const CONFIRMED_ON = "last confirmed ";
export const NEVER_CONFIRMED = "not confirmed yet";

export const ADD_PLACEHOLDER = "Write a line about you";
export const SECTION_PLACEHOLDER = "Section (optional, e.g. Career)";
export const ADD_LINE = "Add line";

export const CHECK_TITLE = "Still right?";
export const CHECK_DETAIL = "A quick look, once a week. One tap for each line.";
export const STILL_RIGHT = "Yes";
export const NOT_ANY_MORE = "Not any more";
export const CHECK_LATER = "Ask me tomorrow";
export const CHECK_DONE_NOTE = "Thanks. Atlas will ask again next week.";

/** Said after a change went through. */
export const SAID = {
  on: "The card is on.",
  off: "The card is off. Your lines are kept.",
  draftMade: "A draft is ready for you to look at.",
  draftNone: "Nothing new to add.",
  approved: "The card is updated.",
  rejected: "Draft thrown away. The card is as it was.",
  added: "Line added.",
  removed: "Line removed.",
  right: "Thanks.",
  gone: "Removed. Atlas will not use that any more.",
  later: "Atlas will ask again tomorrow.",
};

/** A PC without the card (Rust answers `{available: false}` for 404 / 501). */
export const ABOUT_MISSING =
  "Your PC's Atlas does not have the About-you card yet - use Settings, Updates, " +
  "Install/Update everything on the PC.";

const num = (v) => (typeof v === "number" && Number.isFinite(v) ? v : 0);
const text = (v) => (typeof v === "string" ? v : "");
const list = (v) => (Array.isArray(v) ? v : []);

/**
 * `brain_about`'s answer, read. A line without words is dropped, never
 * guessed. `hidden: true` with `hidden_count` while Windows Hello hides the
 * private lists (Rust took the words out).
 */
export function readAbout(answer) {
  const a = answer && typeof answer === "object" ? answer : {};
  const available = a.available !== false && Array.isArray(a.about);
  if (!available) {
    return { available: false, why: text(a.why) || ABOUT_MISSING, hidden: false,
      hiddenCount: 0, enabled: false, lines: [], sections: [], draft: null,
      check: { due: false, items: [] } };
  }
  const lines = list(a.lines).filter((l) => l && text(l.text)).map((l) => ({
    text: text(l.text),
    by: l.by === "you" ? "you" : "fact",
    section: text(l.section) || "Everyday",
    why: text(l.why),
    confirmed: num(l.confirmed),
    localOnly: l.local_only === true,
  }));
  const change = a.change && typeof a.change === "object" ? a.change : null;
  const draft = Array.isArray(a.draft) && change
    ? { added: list(change.added).map(text).filter(Boolean),
        removed: list(change.removed).map(text).filter(Boolean) }
    : null;
  const check = a.check && typeof a.check === "object" ? a.check : {};
  return {
    available: true,
    why: "",
    hidden: a.hidden === true,
    hiddenCount: num(a.hidden_count),
    enabled: a.enabled === true,
    lines,
    sections: list(a.sections).map(text).filter(Boolean),
    draft: draft && (draft.added.length || draft.removed.length) ? draft : null,
    check: {
      due: check.due === true,
      items: list(check.items).filter((i) => i && text(i.text)).slice(0, 5)
        .map((i) => ({ text: text(i.text), section: text(i.section) || "Everyday" })),
    },
  };
}

/** The lines under one section, in the card's own order. */
export function bySection(view) {
  const out = [];
  for (const name of view.sections) {
    out.push({ name, lines: view.lines.filter((l) => l.section === name) });
  }
  return out;
}

/** "last confirmed 3 Dec 2026", or "not confirmed yet" for a line never dated. */
export function confirmedWords(seconds) {
  if (!seconds || seconds <= 0) return NEVER_CONFIRMED;
  const d = new Date(seconds * 1000);
  return CONFIRMED_ON + d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}
