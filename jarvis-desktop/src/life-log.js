/**
 * Habits and Mood on the Brain's Work page (2026-12-10; JARVIS-API.md section
 * 180; backend jarvis_habits.py and jarvis_mood.py; src-tauri/src/brain/
 * life_log.rs).
 *
 * Both already answer in chat, with no model ("I did stretching", "log my mood
 * as 4"). These two cards are the same stores with buttons on them, so a tick
 * made here and one made in chat are the same row.
 *
 * What this file will never do, on purpose:
 *  - show a score, a streak, a percentage or an average. The PC keeps rows (one
 *    per habit per day, one mood number per day) and this file only reads rows
 *    back. A missed day is a blank, never a red mark.
 *  - raise an approval card. Ticking a habit or logging a mood is personal
 *    logging, like ticking a to-do, and neither store is ever learned from.
 *  - decide which day it is. The PC picks "today" when a tick or a number
 *    arrives; the only use of this window's clock is to say which row on screen
 *    is today's, and a wrong guess there only moves a highlight.
 *
 * brain.js draws the cards and calls the eight Rust commands; this module holds
 * the words and reads what the PC sends.
 *
 * @module life-log
 */

export const HABITS_TITLE = "Habits";
export const HABITS_DETAIL =
  "Things you want to do most days. Tick one when you have done it. There is no score or " +
  "streak - just the days you ticked. Stopping a habit keeps every tick.";
export const HABITS_EMPTY = "No habits yet. Type one below, like Stretch for ten minutes.";
export const HABIT_PLACEHOLDER = "A habit, like Stretch for ten minutes";
export const HABITS_MISSING =
  "Your PC's Atlas does not have habit check-ins yet - update the backend on the PC.";
export const HABITS_HIDDEN = "Hidden until Windows Hello confirms it is you.";

export const MOOD_TITLE = "Mood";
export const MOOD_DETAIL =
  "One tap a day, 1 to 5 (1 is low, 5 is high), with a few words if you want. A second tap " +
  "the same day replaces the first. Kept on your PC and never learned from.";
export const MOOD_EMPTY = "Nothing logged yet. Tap a number for today.";
export const MOOD_MISSING =
  "Your PC's Atlas does not have the mood log yet - update the backend on the PC.";
export const MOOD_PLACEHOLDER = "A few words (optional)";
export const MOOD_SCALE = [1, 2, 3, 4, 5];

/** The PC's own limits, until `GET /api/habits` / `GET /api/mood` say otherwise. */
export const DEFAULT_HABIT_LIMITS = { text: 300, habits: 20, words: 200, days: 400 };
export const DEFAULT_MOOD_LIMITS = { min: 1, max: 5, words: 200, days: 400 };

/** How many recent days a habit's row of dots shows. */
export const DOTS = 14;

const DAY = /^\d{4}-\d{2}-\d{2}$/;

/** YYYY-MM-DD for a Date in this window's own time zone. */
export function isoDay(date) {
  const d = date instanceof Date ? date : new Date();
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${mm}-${dd}`;
}

/** The last `n` days, oldest first, ending on `end` (a Date). */
export function lastDays(n = DOTS, end = new Date()) {
  const out = [];
  for (let i = n - 1; i >= 0; i -= 1) {
    const d = new Date(end.getFullYear(), end.getMonth(), end.getDate() - i);
    out.push(isoDay(d));
  }
  return out;
}

/** `GET /api/habits`, read. `available: false` is a PC without the feature. */
export function readHabits(raw) {
  if (!raw || typeof raw !== "object") return { available: false, why: HABITS_MISSING };
  if (raw.available === false) {
    return { available: false, why: String(raw.why || HABITS_MISSING) };
  }
  if (!Array.isArray(raw.habits)) return { available: false, why: HABITS_MISSING };
  const habits = (Array.isArray(raw.habits) ? raw.habits : [])
    .filter((h) => h && typeof h === "object" && typeof h.id === "string")
    .map((h) => ({
      id: h.id,
      text: String(h.text || ""),
      active: h.active !== false && !h.stopped,
      lastTick: DAY.test(String(h.last_tick || "")) ? String(h.last_tick) : "",
      // day -> "done" | "missed"; rows only, nothing computed from them.
      days: new Map((Array.isArray(h.history) ? h.history : [])
        .filter((t) => t && DAY.test(String(t.day || "")))
        .map((t) => [String(t.day), t.status === "missed" ? "missed" : "done"])),
    }));
  const limits = { ...DEFAULT_HABIT_LIMITS, ...((raw.limits && typeof raw.limits === "object") ? raw.limits : {}) };
  const words = (raw.words && typeof raw.words === "object") ? raw.words : {};
  return { available: true, hidden: raw.hidden === true, habits, limits, words };
}

/** How many habits are active right now (the PC refuses past `limits.habits`). */
export function activeCount(view) {
  return view && view.habits ? view.habits.filter((h) => h.active).length : 0;
}

/** True when this habit already has a "done" row for the given day. */
export function tickedOn(habit, day) {
  return !!habit && habit.days.get(day) === "done";
}

/** `GET /api/mood`, read. */
export function readMood(raw) {
  if (!raw || typeof raw !== "object") return { available: false, why: MOOD_MISSING };
  if (raw.available === false) {
    return { available: false, why: String(raw.why || MOOD_MISSING) };
  }
  if (!Array.isArray(raw.history)) return { available: false, why: MOOD_MISSING };
  const limits = { ...DEFAULT_MOOD_LIMITS, ...((raw.limits && typeof raw.limits === "object") ? raw.limits : {}) };
  const row = (r) => ({ day: String(r.day), value: Number(r.value), words: String(r.words || "") });
  const history = (Array.isArray(raw.history) ? raw.history : [])
    .filter((r) => r && typeof r === "object" && DAY.test(String(r.day || ""))
      && Number.isInteger(Number(r.value)) && Number(r.value) >= limits.min
      && Number(r.value) <= limits.max)
    .map(row);
  return { available: true, hidden: raw.hidden === true, history, limits };
}

/** Today's entry from a mood read, or null. */
export function moodOn(view, day) {
  return (view && view.history ? view.history.find((r) => r.day === day) : null) || null;
}

/** "Logged 4 of 5 today." - the number the owner chose, never a verdict. */
export function moodLine(entry, limits = DEFAULT_MOOD_LIMITS) {
  if (!entry) return MOOD_EMPTY;
  return `Today: ${entry.value} of ${limits.max}.`;
}

/** The ranges the mood grid can show (2026-12-11): the last 7, 30 or 365 days. */
export const MOOD_RANGES = [
  { id: "week", label: "Week", days: 7 },
  { id: "month", label: "Month", days: 30 },
  { id: "year", label: "Year", days: 365 },
];
export const DEFAULT_MOOD_RANGE = "year";

/** What each number means, for the legend and the hover words. Numbers always show too. */
export const MOOD_WORDS = { 1: "awful", 2: "bad", 3: "okay", 4: "good", 5: "great" };
export const MOOD_GRID_EMPTY = "Dotted square: nothing logged that day.";

/**
 * The grid for one range: one cell per day, oldest first, ending on `end`.
 * `value` is the owner's own number or null when nothing was logged - rows
 * only, nothing worked out from them. `lead` is how many blank cells to put
 * before the first day so each column is one week starting on Monday.
 */
export function moodGrid(view, rangeId = DEFAULT_MOOD_RANGE, end = new Date()) {
  const range = MOOD_RANGES.find((r) => r.id === rangeId) || MOOD_RANGES[MOOD_RANGES.length - 1];
  const byDay = new Map((view && view.history ? view.history : []).map((r) => [r.day, r]));
  const days = lastDays(range.days, end).map((day) => {
    const row = byDay.get(day);
    return { day, value: row ? row.value : null, words: row ? row.words : "" };
  });
  const [y, m, d] = days[0].day.split("-").map(Number);
  const lead = (new Date(y, m - 1, d).getDay() + 6) % 7;
  return { range, days, lead };
}
