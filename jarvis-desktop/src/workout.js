/**
 * The workout coach on the Brain's Work page (2026-12-12; JARVIS-API.md section
 * 242; backend jarvis_workout.py; src-tauri/src/brain/workout.rs).
 *
 * Step 1 of the seven the owner asked for: the style profile. Chat answers the
 * same sentences with no model ("my workout style is ...", "rest 90 seconds
 * between sets"), so this card is the same row with a form on it.
 *
 * What this file will never do, on purpose:
 *  - offer a built-in plan or a list of "correct" exercises. The owner's own
 *    description is the plan, and the code never reads it to change a number.
 *  - push harder. The settings can only slow the coach down; "Off" stops
 *    next-session ideas completely.
 *  - raise an approval card. Writing down your own training style is personal
 *    logging, like ticking a to-do, and the store is never learned from.
 *
 * brain.js draws the card and calls the three Rust commands; this module holds
 * the words and reads what the PC sends.
 *
 * @module workout
 */

export const WORKOUT_TITLE = "Workout coach";
export const WORKOUT_DETAIL =
  "Your own way of training, in your words. Atlas keeps it on your PC, never learns from it, " +
  "and the coach's suggestions follow it. There is no built-in plan: whatever you do is the plan.";
export const WORKOUT_MISSING =
  "Your PC's Atlas does not have the workout coach yet - update the backend on the PC.";
export const WORKOUT_WORDS_HINT = "How you train, in your own words";
export const WORKOUT_AVOID_HINT = "Anything to stay away from (optional)";
export const WORKOUT_SAFETY =
  "Atlas is not a doctor or a trainer. If something hurts, stop, and check with a doctor or physio.";
export const WORKOUT_HIDDEN = "Hidden until Windows Hello confirms it is you.";
export const WORKOUT_CHAT_TIP =
  'You can also say "my workout style is ..." or "rest 90 seconds between sets" in chat.';

/** The PC's own limits and choices, until `GET /api/workout/profile` says otherwise. */
export const DEFAULT_LIMITS = {
  words: 1500, avoid: 300, rest_min: 15, rest_max: 600,
  units: ["lb", "kg"], progress: ["weight", "reps", "feel", "off"],
};

/** How each way of moving forward reads on a button. */
export const PROGRESS_LABELS = { weight: "Add weight", reps: "Add reps", feel: "By feel", off: "Off" };

/** What each way of moving forward means - the PC's own words win when it sends them. */
export const PROGRESS_WORDS = {
  weight: "Add a little weight when the last session went well.",
  reps: "Add a rep when the last session went well.",
  feel: "Keep it the same unless you say it felt easy.",
  off: "No next-session ideas.",
};

/** The starting profile, the same values the PC starts with. */
export const BLANK = {
  words: "", units: "lb", days_per_week: null, rest_seconds: 90, progress: "feel", avoid: "", set: false,
};

const intOr = (v, fallback) => (Number.isInteger(v) ? v : fallback);

/** `GET /api/workout/profile`, read. `available: false` is a PC without the coach. */
export function readProfile(raw) {
  if (!raw || typeof raw !== "object") return { available: false, why: WORKOUT_MISSING };
  if (raw.available === false) return { available: false, why: String(raw.why || WORKOUT_MISSING) };
  const p = raw.profile;
  if (!p || typeof p !== "object" || Array.isArray(p)) return { available: false, why: WORKOUT_MISSING };
  const l = raw.limits && typeof raw.limits === "object" ? raw.limits : {};
  const limits = {
    words: intOr(l.words, DEFAULT_LIMITS.words),
    avoid: intOr(l.avoid, DEFAULT_LIMITS.avoid),
    rest_min: intOr(l.rest_min, DEFAULT_LIMITS.rest_min),
    rest_max: intOr(l.rest_max, DEFAULT_LIMITS.rest_max),
    units: Array.isArray(l.units) && l.units.length ? l.units.map(String) : DEFAULT_LIMITS.units,
    progress: Array.isArray(l.progress) && l.progress.length
      ? l.progress.map(String) : DEFAULT_LIMITS.progress,
  };
  const choices = { ...PROGRESS_WORDS };
  if (raw.choices && typeof raw.choices === "object") {
    for (const [k, v] of Object.entries(raw.choices)) if (typeof v === "string" && v) choices[k] = v;
  }
  const days = Number.isInteger(p.days_per_week) && p.days_per_week >= 0 && p.days_per_week <= 7
    ? p.days_per_week : null;
  return {
    available: true,
    hidden: raw.hidden === true,
    limits,
    choices,
    profile: {
      words: typeof p.words === "string" ? p.words : "",
      units: limits.units.includes(p.units) ? p.units : BLANK.units,
      days_per_week: days,
      rest_seconds: intOr(p.rest_seconds, BLANK.rest_seconds),
      progress: limits.progress.includes(p.progress) ? p.progress : BLANK.progress,
      avoid: typeof p.avoid === "string" ? p.avoid : "",
      set: p.set === true,
    },
  };
}

/** 90 -> "1 minute 30 seconds", the PC's own wording (`jarvis_workout.rest_words`). */
export function restWords(seconds) {
  const s = Math.max(0, Math.trunc(Number(seconds) || 0));
  const m = Math.floor(s / 60);
  const r = s % 60;
  const parts = [];
  if (m) parts.push(`${m} minute${m === 1 ? "" : "s"}`);
  if (r) parts.push(`${r} second${r === 1 ? "" : "s"}`);
  return parts.join(" ") || "0 seconds";
}

/**
 * The fields that changed between what the PC holds and what the form holds,
 * checked against the PC's own limits. `{ fields }` to send, or `{ error }` in
 * plain words. Hidden words are never sent, so a blanked field cannot wipe
 * the real one.
 */
export function changedFields(view, form) {
  if (!view || !view.available) return { error: WORKOUT_MISSING };
  const now = view.profile;
  const lim = view.limits;
  const out = {};
  if (!view.hidden) {
    const words = String(form.words ?? "").replace(/\s+/g, " ").trim();
    if (words.length > lim.words) return { error: `Your style is longer than ${lim.words} characters.` };
    if (words !== now.words) out.words = words;
    const avoid = String(form.avoid ?? "").replace(/\s+/g, " ").trim();
    if (avoid.length > lim.avoid) return { error: `The things to avoid are longer than ${lim.avoid} characters.` };
    if (avoid !== now.avoid) out.avoid = avoid;
  }
  if (form.units !== undefined && form.units !== now.units) {
    if (!lim.units.includes(form.units)) return { error: "Units are lb or kg." };
    out.units = form.units;
  }
  if (form.days_per_week !== undefined) {
    const raw = form.days_per_week;
    const days = raw === null || raw === "" ? null : Number(raw);
    if (days !== null && !(Number.isInteger(days) && days >= 0 && days <= 7)) {
      return { error: "Days a week is a whole number from 0 to 7." };
    }
    if (days !== now.days_per_week) out.days_per_week = days;
  }
  if (form.rest_seconds !== undefined) {
    const rest = Number(form.rest_seconds);
    if (!(Number.isInteger(rest) && rest >= lim.rest_min && rest <= lim.rest_max)) {
      return { error: `Rest is a whole number of seconds from ${lim.rest_min} to ${lim.rest_max}.` };
    }
    if (rest !== now.rest_seconds) out.rest_seconds = rest;
  }
  if (form.progress !== undefined && form.progress !== now.progress) {
    if (!lim.progress.includes(form.progress)) return { error: "Pick how to move forward." };
    out.progress = form.progress;
  }
  return { fields: out };
}

/** One line under the card's title: whether a style is saved yet. */
export function summaryLine(view) {
  if (!view || !view.available) return "";
  const p = view.profile;
  if (!p.set) return 'No style saved yet. Describe how you train below, then press Save.';
  const days = p.days_per_week === null ? "" : `${p.days_per_week} days a week, `;
  return `Saved: ${days}${restWords(p.rest_seconds)} rest, weights in ${p.units}, ` +
    `moving forward ${PROGRESS_LABELS[p.progress].toLowerCase()}.`;
}
