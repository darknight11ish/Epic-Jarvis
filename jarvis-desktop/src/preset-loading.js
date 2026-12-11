/**
 * "Loading the General preset" in the command bar (progress_box.rs sends the
 * PC's own `now` item for a preset; this file only words it).
 *
 * The words are the PC's: its title (`Loading the "General" preset`, or
 * `Waiting for your approval card ("General" preset)`), the seconds so far and,
 * only when the PC has an estimate from last time, the seconds left. The phone
 * says the same sentence the same way (net/PresetLoading.kt). Nothing is
 * invented here: no item, no line.
 */

export const LOADING_TITLE_FALLBACK = "Loading a preset";

/** "23 s", "1 min 5 s" - the same spans the floating progress box prints. */
export function span(seconds) {
  const s = Math.max(0, Math.round(seconds));
  return s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${s % 60} s`;
}

/** The sentence for one `now` item, or "" when there is nothing to say. */
export function loadingLine(item) {
  if (!item || typeof item !== "object" || item.kind !== "preset") return "";
  const parts = [String(item.title || "").trim() || LOADING_TITLE_FALLBACK];
  if (Number.isFinite(item.seconds)) parts.push(`${span(item.seconds)} so far`);
  if (Number.isFinite(item.seconds_left) && item.seconds_left >= 1) {
    parts.push(`about ${span(item.seconds_left)} left${item.estimated ? " (estimate)" : ""}`);
  }
  return parts.join(" · ");
}
