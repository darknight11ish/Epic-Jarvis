/**
 * card-fold.js - "Approval cards read short" on the desktop (the owner's
 * request of 2026-10-09; backend/jarvis_card_summary.py, GET /api/card-prefs).
 * The same rule the phone follows (net/CardSummary.kt).
 *
 * Under "start short" a card shows the PC's short words (`notice.summary`)
 * and an "Explain more" button that opens the whole card. Under "always show
 * everything", on an older PC, or on a row with no short words, the card is
 * drawn whole and there is no button. It changes which words are drawn and
 * nothing about the decision.
 *
 * @module card-fold
 */

export const START_SHORT = "start_short";
export const ALWAYS_FULL = "always_full";
export const MORE_LABEL = "Explain more";
export const LESS_LABEL = "Show less";

/** What the app assumes before the PC has answered: the owner's default. */
export const DEFAULT_PREFS = Object.freeze({
  mode: START_SHORT, moreLabel: MORE_LABEL, lessLabel: LESS_LABEL,
});

/** The PC's `GET /api/card-prefs` answer, read. An older PC (`available:
 *  false`) draws whole cards, as before. */
export function readPrefs(body) {
  if (!body || typeof body !== "object") return DEFAULT_PREFS;
  if (body.available === false) return { ...DEFAULT_PREFS, mode: ALWAYS_FULL };
  const words = (v, or) => (typeof v === "string" && v.trim() ? v : or);
  return {
    mode: body.mode === ALWAYS_FULL ? ALWAYS_FULL : START_SHORT,
    moreLabel: words(body.more_label, MORE_LABEL),
    lessLabel: words(body.less_label, LESS_LABEL),
  };
}

/**
 * What ONE card draws.
 *
 * - `control`: is there an "Explain more"/"Show less" button at all
 * - `folded`: is the whole card hidden right now
 * - `summary`: the short line, or "" when none is drawn
 */
export function foldPlan(prefs, summary, opened) {
  const short = typeof summary === "string" ? summary.trim() : "";
  const p = prefs || DEFAULT_PREFS;
  const control = p.mode !== ALWAYS_FULL && short !== "";
  return {
    control,
    folded: control && !opened,
    summary: control ? short : "",
    label: opened ? p.lessLabel : p.moreLabel,
  };
}
