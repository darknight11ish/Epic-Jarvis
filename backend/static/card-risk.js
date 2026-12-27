/**
 * The risk rating on an approval card (the owner's request of 2026-12-27;
 * backend/jarvis_card_risk.py). The PC decides the level and the words; this
 * only draws them. The phone's copy is `net/CardRisk.kt`.
 *
 * The rating is always a word ("High risk") with a shape, never colour alone.
 * Reasons the PC marks `keep` cannot be folded away by any card setting.
 * An older PC sends no `rating`, and nothing is drawn.
 *
 * @module card-risk
 */

export const SHAPES = Object.freeze({ low: "\u25CF", medium: "\u25C6", high: "\u25B2" });
const LEVELS = ["low", "medium", "high"];
export const MAX_SHORT = 3;

const text = (v) => (typeof v === "string" ? v.trim() : "");

function reason(r) {
  const words = text(r && r.words);
  if (!words) return null;
  return {
    code: text(r.code),
    words,
    more: text(r.more),
    level: LEVELS.includes(r.level) ? r.level : "high",
    keep: r.keep === true,
  };
}

/** A pending row's `rating`, or null. A level this app does not know reads as
 *  High: an unknown rating must never look safe. */
export function readRating(raw) {
  if (!raw || typeof raw !== "object") return null;
  const level = LEVELS.includes(raw.level) ? raw.level : "high";
  const note = raw.note && typeof raw.note === "object" ? raw.note : {};
  return {
    level,
    label: text(raw.label) || `${level.replace(/^./, (c) => c.toUpperCase())} risk`,
    reasons: (Array.isArray(raw.reasons) ? raw.reasons : []).map(reason).filter(Boolean),
    note: {
      state: text(note.state) || "off",
      found: (Array.isArray(note.found) ? note.found : []).map(reason).filter(Boolean),
    },
  };
}

/** The reasons drawn on the card itself. `keep` ones always; with reasons set
 *  to "show on the card", others fill up to three, the most serious first. */
export function shortReasons(rating, prefs) {
  if (!rating) return [];
  const all = rating.reasons;
  const kept = all.filter((r) => r.keep);
  if (prefs && prefs.reasons === "tap") return kept.map((r) => r.words);
  const rest = all.filter((r) => !r.keep && (rating.level === "low" || r.level !== "low"));
  const room = Math.max(0, MAX_SHORT - kept.length);
  const chosen = new Set([...kept, ...rest.slice(0, room)]);
  return all.filter((r) => chosen.has(r)).map((r) => r.words);
}

/** The AI note's line on the card, or "". Only what it found, or that it is
 *  still looking; a model that is off says nothing here. */
export function noteLine(rating) {
  if (!rating) return "";
  const found = rating.note.found.map((r) => r.words);
  if (found.length) return `AI note: ${found.join(", ").toLowerCase()}`;
  return rating.note.state === "checking" ? "AI note: checking the content\u2026" : "";
}

/** One line for screen readers and the widget. */
export function ratingLine(rating, prefs) {
  if (!rating) return "";
  const short = shortReasons(rating, prefs);
  return [`${rating.label}${short.length ? `: ${short.join(", ")}` : ""}`, noteLine(rating)]
    .filter(Boolean)
    .join(". ");
}

function el(doc, tag, cls, words) {
  const node = doc.createElement(tag);
  if (cls) node.className = cls;
  if (words !== undefined) node.textContent = words;
  return node;
}

/**
 * Draws into `box` (a <details class="card-risk">). A repaint of the same card
 * keeps it open if the person opened it. `why` is the gate's own sentence
 * about the action, shown with the reasons.
 */
export function drawRating(box, rating, prefs, { why = "" } = {}) {
  if (!box) return;
  const doc = box.ownerDocument;
  box.hidden = !rating;
  if (!rating) {
    box.replaceChildren();
    delete box.dataset.level;
    return;
  }
  box.dataset.level = rating.level;
  const summary = el(doc, "summary", "card-risk-summary");
  const chip = el(doc, "span", "card-risk-chip");
  const shape = el(doc, "span", "card-risk-shape", SHAPES[rating.level]);
  shape.setAttribute("aria-hidden", "true");
  chip.append(shape, el(doc, "span", "", rating.label));
  summary.append(chip);
  const short = shortReasons(rating, prefs);
  if (short.length) summary.append(el(doc, "span", "card-risk-short", short.join(" \u00B7 ")));
  const note = noteLine(rating);
  if (note) summary.append(el(doc, "span", "card-risk-note", note));

  const list = el(doc, "ul", "card-risk-list");
  for (const r of [...rating.reasons, ...rating.note.found]) {
    const item = el(doc, "li", "");
    item.append(el(doc, "strong", "", `${r.words}${r.code.startsWith("ai_") ? " (AI note)" : ""}: `));
    item.append(doc.createTextNode(r.more));
    list.append(item);
  }
  if (why) list.append(el(doc, "li", "card-risk-why", `What this does: ${why}`));
  if (rating.note.state === "unavailable") {
    list.append(el(doc, "li", "card-risk-why",
      "AI note: the local model was not available, so the content was not checked."));
  }
  box.replaceChildren(summary, list);
}
