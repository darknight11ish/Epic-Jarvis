/**
 * The workout coach on the Brain's Work page (2026-12-12; JARVIS-API.md section
 * 243; backend jarvis_workout.py; src-tauri/src/brain/workout.rs).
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

/* ==========================================================================
   Step 2: the log (2026-12-12; JARVIS-API.md section 244). One entry is
   whatever the owner did - a lift, bag rounds, a run, a note - with only the
   numbers they gave. Chat takes the same entries by voice or text
   ("log 3 sets of 8 squats at 185", "I did 20 push ups").
   ========================================================================== */

export const LOG_TITLE = "Log a workout";
export const LOG_HINT = "What you did (bench press, bag rounds, a run...)";
export const LOG_NOTE_HINT = "A note for yourself (optional)";
export const LOG_EMPTY =
  'Nothing logged in the last week. Use the form above, or say "log 5 rounds on the bag" in chat.';
export const LOG_CHAT_TIP =
  'Mid-workout, just say it: "log 3 sets of 8 squats at 185", "I did 20 push ups".';
export const LOG_DAYS_SHOWN = 7;

/** The PC's own log limits, until `GET /api/workout/log` says otherwise. */
export const DEFAULT_LOG_LIMITS = {
  exercise: 80, note: 300, sets: 50, reps: 1000, weight: 2000, minutes: 600, rounds: 100,
  days_back: 366, feels: ["easy", "ok", "hard"],
};

/** How each feel reads in the picker. */
export const FEEL_LABELS = { easy: "Easy", ok: "OK", hard: "Hard" };

const numOrNull = (v) => (typeof v === "number" && Number.isFinite(v) ? v : null);

/** `GET /api/workout/log`, read. Entries newest first, as the PC sends them. */
export function readLog(raw) {
  if (!raw || typeof raw !== "object") return { available: false, why: WORKOUT_MISSING };
  if (raw.available === false) return { available: false, why: String(raw.why || WORKOUT_MISSING) };
  if (!Array.isArray(raw.entries)) return { available: false, why: WORKOUT_MISSING };
  const l = raw.limits && typeof raw.limits === "object" ? raw.limits : {};
  const limits = {};
  for (const k of ["exercise", "note", "sets", "reps", "weight", "minutes", "rounds", "days_back"]) {
    limits[k] = Number.isFinite(l[k]) && l[k] > 0 ? l[k] : DEFAULT_LOG_LIMITS[k];
  }
  limits.feels = Array.isArray(l.feels) && l.feels.length ? l.feels.map(String) : DEFAULT_LOG_LIMITS.feels;
  const entries = [];
  for (const e of raw.entries) {
    if (!e || typeof e !== "object" || !Number.isInteger(e.id) || typeof e.day !== "string") continue;
    entries.push({
      id: e.id,
      day: e.day,
      exercise: typeof e.exercise === "string" ? e.exercise : "",
      sets: numOrNull(e.sets), reps: numOrNull(e.reps), weight: numOrNull(e.weight),
      unit: typeof e.unit === "string" ? e.unit : null,
      minutes: numOrNull(e.minutes), rounds: numOrNull(e.rounds),
      feel: typeof e.feel === "string" ? e.feel : null,
      note: typeof e.note === "string" ? e.note : "",
      summary: typeof e.summary === "string" && e.summary ? e.summary : (e.exercise || "Workout"),
    });
  }
  return {
    available: true,
    hidden: raw.hidden === true,
    today: typeof raw.today === "string" ? raw.today : "",
    units: typeof raw.units === "string" ? raw.units : "lb",
    limits,
    entries,
  };
}

/**
 * The log form, checked against the PC's limits. `{ fields }` to send, or
 * `{ error }` in plain words. Empty boxes are left out; only a name or a note
 * is needed, the same rule the PC keeps.
 */
export function entryFields(view, form) {
  const lim = (view && view.limits) || DEFAULT_LOG_LIMITS;
  const out = {};
  const exercise = String(form.exercise ?? "").replace(/\s+/g, " ").trim();
  const note = String(form.note ?? "").replace(/\s+/g, " ").trim();
  if (!exercise && !note) return { error: "Say what you did first." };
  if (exercise.length > lim.exercise) return { error: `The name is longer than ${lim.exercise} characters.` };
  if (note.length > lim.note) return { error: `The note is longer than ${lim.note} characters.` };
  if (exercise) out.exercise = exercise;
  if (note) out.note = note;
  const whole = { sets: "Sets", reps: "Reps", rounds: "Rounds" };
  for (const [k, what] of Object.entries(whole)) {
    const raw = String(form[k] ?? "").trim();
    if (!raw) continue;
    const n = Number(raw);
    if (!(Number.isInteger(n) && n >= 1 && n <= lim[k])) {
      return { error: `${what} is a whole number from 1 to ${lim[k]}.` };
    }
    out[k] = n;
  }
  const amounts = { weight: "Weight", minutes: "Minutes" };
  for (const [k, what] of Object.entries(amounts)) {
    const raw = String(form[k] ?? "").trim();
    if (!raw) continue;
    const n = Number(raw);
    if (!(Number.isFinite(n) && n > 0 && n <= lim[k])) {
      return { error: `${what} is a number above 0 and up to ${lim[k]}.` };
    }
    out[k] = n;
  }
  if (form.feel) {
    if (!lim.feels.includes(form.feel)) return { error: "Pick easy, OK or hard." };
    out.feel = form.feel;
  }
  return { fields: out };
}

/** The entries grouped by day, newest day first: `[[day, [entry...]], ...]`. */
export function byDay(entries) {
  const groups = new Map();
  for (const e of entries || []) {
    if (!groups.has(e.day)) groups.set(e.day, []);
    groups.get(e.day).push(e);
  }
  return [...groups.entries()].sort((a, b) => (a[0] < b[0] ? 1 : a[0] > b[0] ? -1 : 0));
}

/** "2026-12-12" -> "Today", "Yesterday", or "Thu Dec 10". */
export function dayLabel(day, today) {
  if (day === today) return "Today";
  const d = new Date(`${day}T12:00:00`);
  const t = new Date(`${today}T12:00:00`);
  if (!Number.isNaN(d.getTime()) && !Number.isNaN(t.getTime())) {
    if (Math.round((t - d) / 86400000) === 1) return "Yesterday";
    return d.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
  }
  return day;
}

/* ==========================================================================
   Step 3: progress (2026-12-12; JARVIS-API.md section 245). History and
   bests per exercise, read from the log only. A best is a number the owner
   logged - nothing is estimated, scored or compared with anyone - and a quiet
   week is never called a failure.
   ========================================================================== */

export const PROGRESS_TITLE = "Progress";
export const PROGRESS_DAYS = 90;
export const PROGRESS_EMPTY =
  "Nothing to show yet. Log a few workouts first, and your bests and history appear here.";
export const PROGRESS_REST = "Rest days count as progress too.";

/** `GET /api/workout/progress`, read. Exercises newest first, as the PC sends them. */
export function readProgress(raw) {
  if (!raw || typeof raw !== "object") return { available: false, why: WORKOUT_MISSING };
  if (raw.available === false) return { available: false, why: String(raw.why || WORKOUT_MISSING) };
  if (!Array.isArray(raw.exercises)) return { available: false, why: WORKOUT_MISSING };
  const exercises = [];
  for (const g of raw.exercises) {
    if (!g || typeof g !== "object" || typeof g.key !== "string" || !g.key) continue;
    const history = Array.isArray(g.history)
      ? g.history.filter((h) => h && typeof h.day === "string" && typeof h.summary === "string")
        .map((h) => ({ day: h.day, summary: h.summary }))
      : [];
    exercises.push({
      key: g.key,
      name: typeof g.name === "string" && g.name ? g.name : g.key,
      times: Number.isInteger(g.times) ? g.times : history.length,
      lastDay: typeof g.last_day === "string" ? g.last_day : "",
      firstDay: typeof g.first_day === "string" ? g.first_day : "",
      bestLine: typeof g.best_line === "string" ? g.best_line : "",
      history,
    });
  }
  return {
    available: true,
    days: Number.isInteger(raw.days) ? raw.days : PROGRESS_DAYS,
    today: typeof raw.today === "string" ? raw.today : "",
    daysTrained: Number.isInteger(raw.days_trained) ? raw.days_trained : 0,
    exercises,
  };
}

/** One line per exercise: "Bench press - heaviest 155 lb for 8. 3 times, last Today." */
export function progressLine(g, today) {
  const best = g.bestLine ? ` - ${g.bestLine}` : "";
  const times = `${g.times} time${g.times === 1 ? "" : "s"}`;
  const last = g.lastDay ? `, last ${dayLabel(g.lastDay, today)}` : "";
  return `${g.name}${best}. ${times}${last}.`;
}

/** The line over the list: days trained, in plain words, never a streak. */
export function progressHeader(view) {
  if (!view || !view.available || !view.exercises.length) return "";
  const d = view.daysTrained;
  return `You trained on ${d} day${d === 1 ? "" : "s"} in the last ${view.days}. ${PROGRESS_REST}`;
}

/* ==========================================================================
   Step 4: next-session ideas (2026-12-12; JARVIS-API.md section 245). Ideas
   only, from the owner's own last sessions and the progress setting they
   picked. The owner decides; nothing here logs or changes anything.
   ========================================================================== */

export const IDEAS_TITLE = "Ideas for next time";
export const IDEAS_DECIDE = "These are only ideas. You decide what you do.";
export const IDEAS_NONE = 'No ideas yet. Log a workout first, then ask "what should I do next workout".';

/** `GET /api/workout/ideas`, read. */
export function readIdeas(raw) {
  if (!raw || typeof raw !== "object") return { available: false, why: WORKOUT_MISSING };
  if (raw.available === false) return { available: false, why: String(raw.why || WORKOUT_MISSING) };
  if (!Array.isArray(raw.ideas)) return { available: false, why: WORKOUT_MISSING };
  const ideas = raw.ideas
    .filter((i) => i && typeof i === "object" && typeof i.idea === "string" && i.idea)
    .map((i) => ({
      exercise: typeof i.exercise === "string" ? i.exercise : "",
      last: typeof i.last === "string" ? i.last : "",
      idea: i.idea,
      why: typeof i.why === "string" ? i.why : "",
    }));
  return {
    available: true,
    off: raw.off === true,
    easier: raw.easier === true,
    ideas,
    said: typeof raw.said === "string" && raw.said ? raw.said : (ideas.length ? "" : IDEAS_NONE),
    decide: typeof raw.decide === "string" && raw.decide ? raw.decide : IDEAS_DECIDE,
    rest: typeof raw.rest === "string" ? raw.rest : "",
  };
}
