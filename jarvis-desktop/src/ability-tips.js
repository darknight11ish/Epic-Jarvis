/**
 * Gentle ability tips - the pure half (desktop).
 *
 * The owner's choice, 2026-12-11, on a decision card: "Tip only when it fits
 * what I'm doing". Atlas shows ONE short tip about something it can do, only
 * when the words you just sent are close to that ability, at most one a day,
 * and never the same tip twice. Each tip has "Got it" and "Not for me"; both
 * are remembered on THIS computer only. A switch in Settings turns tips off.
 *
 * WHAT IS KEPT. Tip ids and a day number - never a word you typed. Nothing
 * here touches the network, the PC's backend, a card or the model: the
 * catalogue is `ability-tips.json` (one file, `features/ability-tips.json`,
 * copied verbatim into both apps and held equal by tests), written by hand,
 * and every tip names a real row of the feature list.
 *
 * The phone has the same rules in `net/AbilityTips.kt`; keep them in step.
 *
 * @module ability-tips
 */

/** localStorage key. One JSON document: { enabled, seen, gotIt, notForMe, lastDay }. */
export const TIPS_KEY = "atlas.ability-tips.v1";

/** At most this many tips are shown on one local day. */
export const MAX_PER_DAY = 1;

/** The words on screen. One place, so the apps and the tests agree. */
export const WORDS = {
  GOT_IT: "Got it",
  NOT_FOR_ME: "Not for me",
  KICKER: "A thing Atlas can do",
  SETTINGS_TITLE: "Gentle tips",
  SETTINGS_SWITCH: "Show a short tip now and then",
  SETTINGS_DETAIL:
    "On: when what you just asked is close to something else Atlas can do, " +
    "it may show ONE short tip, at most once a day, and never the same tip " +
    "twice. Off: no tips. Your answers (Got it, Not for me) are kept on this " +
    "computer only, and no word you type is stored.",
  SETTINGS_RESET: "Show tips from the start again",
};

/** A fresh, empty state: tips ON (the owner chose "tip when it fits"). */
export function emptyState() {
  return { enabled: true, seen: [], gotIt: [], notForMe: [], lastDay: "" };
}

const asIds = (v) => (Array.isArray(v) ? v.filter((x) => typeof x === "string").slice(0, 500) : []);

/** Reads a stored document defensively; anything odd reads as a fresh state. */
export function parseState(raw) {
  try {
    const o = typeof raw === "string" ? JSON.parse(raw) : raw;
    if (!o || typeof o !== "object") return emptyState();
    return {
      enabled: o.enabled !== false,
      seen: asIds(o.seen),
      gotIt: asIds(o.gotIt),
      notForMe: asIds(o.notForMe),
      lastDay: typeof o.lastDay === "string" ? o.lastDay.slice(0, 10) : "",
    };
  } catch {
    return emptyState();
  }
}

/** The local calendar day as YYYY-MM-DD (the day "once a day" counts in). */
export function dayKey(date) {
  const d = date instanceof Date ? date : new Date();
  const p = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

/** Lower-case whole words (letters and digits) from what the owner wrote. */
export function wordsOf(text) {
  return new Set(String(text || "").toLowerCase().match(/[a-z0-9]+/g) || []);
}

/** How many of a tip's trigger words are in the owner's words. */
export function score(tip, said) {
  let n = 0;
  for (const w of tip.words || []) if (said.has(String(w).toLowerCase())) n += 1;
  return n;
}

/**
 * The tip to show now, or null. Rules, in order: tips are off -> none; a tip
 * was already shown today -> none; otherwise the best-matching tip the owner
 * has never been shown (ties go to the earlier one in the file). No match at
 * all -> none: a tip is never shown just because there is room for one.
 */
export function pickTip(catalogue, state, said, now) {
  if (!state || state.enabled === false) return null;
  if (state.lastDay === dayKey(now)) return null;
  const tips = (catalogue && catalogue.tips) || [];
  const heard = said instanceof Set ? said : wordsOf(said);
  let best = null;
  let bestScore = 0;
  for (const tip of tips) {
    if (state.seen.includes(tip.id)) continue;
    const s = score(tip, heard);
    if (s > bestScore) {
      best = tip;
      bestScore = s;
    }
  }
  return best;
}

/** Records that a tip was shown (today, and for ever). Returns a new state. */
export function markShown(state, id, now) {
  const seen = state.seen.includes(id) ? state.seen : [...state.seen, id];
  return { ...state, seen, lastDay: dayKey(now) };
}

/** "Got it" or "Not for me" - remembered; the tip is already in `seen`. */
export function answer(state, id, how) {
  const key = how === "notForMe" ? "notForMe" : "gotIt";
  if (state[key].includes(id)) return state;
  return { ...state, [key]: [...state[key], id] };
}

/** The Settings switch. Turning it off never forgets what was answered. */
export function setEnabled(state, on) {
  return { ...state, enabled: Boolean(on) };
}

/** "Show tips from the start again": forgets what was shown and answered. */
export function startOver(state) {
  return { ...emptyState(), enabled: state.enabled };
}

/** How many of the catalogue's tips have been shown, for the Settings line. */
export function progressLine(catalogue, state) {
  const total = ((catalogue && catalogue.tips) || []).length;
  const shown = state.seen.length;
  return total ? `${Math.min(shown, total)} of ${total} tips shown so far.` : "";
}

/* ---- Storage: tiny, guarded, never throws ------------------------------- */

export function loadState(storage) {
  try {
    return parseState(storage && storage.getItem(TIPS_KEY));
  } catch {
    return emptyState();
  }
}

export function saveState(storage, state) {
  try {
    if (storage) storage.setItem(TIPS_KEY, JSON.stringify(state));
    return true;
  } catch {
    return false;
  }
}

/** Reads the catalogue file; null when it cannot be read (then no tips). */
export async function loadCatalogue(fetchFn = globalThis.fetch) {
  try {
    const r = await fetchFn("ability-tips.json", { cache: "no-store" });
    if (!r.ok) return null;
    const o = await r.json();
    return o && Array.isArray(o.tips) ? o : null;
  } catch {
    return null;
  }
}
