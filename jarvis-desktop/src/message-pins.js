/**
 * Pinned messages (JARVIS-API.md section 18.8; the owner's ask of
 * 2026-12-15: "Can atlas pin messages within a conversation? And have a list
 * of pinned messages I can view that puts all of the pinned messages from a
 * variety of conversations?").
 *
 * The pins live on the PC, beside the chat they belong to (chat-history.db),
 * so the phone and this PC show the same list. This module is the pure part:
 * the words, the request text, and the reading of what the PC sends. brain.js
 * draws the list and the per-message buttons; hud_bootstrap.js adds "Pin
 * message" to an answer's menu on the bar. Plain node can import it.
 *
 * @module message-pins
 */

export const PIN = "Pin";
export const UNPIN = "Unpin";
export const PIN_MESSAGE = "Pin message";
export const UNPIN_MESSAGE = "Unpin message";
export const PINNED_MARK = "Pinned";
export const PIN_BUSY = "Saving...";
export const PINS_TITLE = "Pinned messages";
export const PINS_LEAD = "Messages you pinned, from every chat, newest pin first. "
  + "They are kept on this PC with the chat, so your phone shows the same list. "
  + "You can pin up to 200.";
export const PINS_EMPTY = "Nothing pinned yet. Open a chat below and choose Pin on a message, "
  + "or choose Pin message in an answer's menu on the bar.";
export const PINS_HIDDEN = "Pinned messages are hidden while the private lists are locked.";
export const PINS_OPEN = "Open chat";
export const PIN_DONE = "Pinned. It is in Pinned messages.";
export const UNPIN_DONE = "Unpinned.";
export const PIN_ERROR_FALLBACK = "That message could not be pinned. Try again.";
export const PIN_NO_CHAT = "This answer is not in a kept chat yet, so it cannot be pinned.";

/** The cap the PC keeps to (MESSAGE_PIN_MAX in jarvis_chat_log.py). */
export const PIN_CAP = 200;
/** How many characters of a message identify it when pinned by its words
 *  (MESSAGE_PIN_MATCH on the PC, MESSAGE_PIN_TEXT_MAX in history.rs). */
export const PIN_MATCH = 2000;

const PIN_ROLES = new Set(["user", "assistant", "support", "chatbot"]);

/** The PC compares words with runs of space squeezed to one. Doing the same
 *  here, then cutting, means the PC sees exactly the prefix it compares. */
export function pinWords(text) {
  return String(text ?? "").split(/\s+/).filter(Boolean).join(" ");
}

export function pinRequestText(text) {
  return pinWords(text).slice(0, PIN_MATCH);
}

/** Can this turn carry a Pin button? Only a turn the PC kept and numbered. */
export function pinOffered(role, idx) {
  return PIN_ROLES.has(role) && Number.isInteger(idx) && idx >= 0;
}

/** `pinned_turns` of a read conversation: whole numbers only, no repeats. */
export function readPinnedTurns(raw) {
  if (!Array.isArray(raw)) return [];
  return [...new Set(raw.filter((n) => Number.isInteger(n) && n >= 0))].sort((a, b) => a - b);
}

/** The PC's list (GET /api/history/message-pins, through brain_message_pins):
 *  `{available, hidden, pins:[{id, idx, role, text, title, at, pinnedAt}],
 *  count, cap, why}`. Anything malformed is dropped, never drawn. */
export function readPinList(raw) {
  if (!raw || typeof raw !== "object") return { available: false, hidden: false, pins: [], count: 0, cap: PIN_CAP, why: "" };
  if (raw.available === false) {
    return { available: false, hidden: false, pins: [], count: 0, cap: PIN_CAP, why: typeof raw.why === "string" ? raw.why : "" };
  }
  const pins = [];
  for (const p of Array.isArray(raw.pins) ? raw.pins : []) {
    if (!p || typeof p !== "object" || typeof p.id !== "string" || !p.id) continue;
    if (!Number.isInteger(p.idx) || p.idx < 0) continue;
    pins.push({
      id: p.id,
      idx: p.idx,
      role: typeof p.role === "string" ? p.role : "",
      text: typeof p.text === "string" ? p.text : "",
      title: typeof p.title === "string" ? p.title : "",
      at: typeof p.at === "number" ? p.at : null,
      pinnedAt: typeof p.pinned_at === "number" ? p.pinned_at : null,
    });
  }
  return {
    available: true,
    hidden: raw.hidden === true,
    hiddenCount: Number.isInteger(raw.hidden_count) ? raw.hidden_count : 0,
    pins,
    count: Number.isInteger(raw.count) ? raw.count : pins.length,
    cap: Number.isInteger(raw.cap) && raw.cap > 0 ? raw.cap : PIN_CAP,
    why: typeof raw.why_not === "string" ? raw.why_not : "",
  };
}

/** "Atlas" or "You" for a row, the same names the transcript uses. */
export function pinWho(role) {
  if (role === "user") return "You";
  if (role === "support") return "Support chat";
  if (role === "chatbot") return "Chatbot";
  return "Atlas";
}

/** "12 of 200 pinned", and the full line once at the cap. */
export function pinCountWords(count, cap = PIN_CAP) {
  if (count >= cap) return `${count} of ${cap} pinned. Unpin one to pin another.`;
  return `${count} of ${cap} pinned`;
}

/** The PC's own words when it refused, else a plain fallback. */
export function pinErrorWords(out) {
  if (out && typeof out.message === "string" && out.message.trim()) return out.message.trim();
  if (out && typeof out.why === "string" && out.why.trim()) return out.why.trim();
  return PIN_ERROR_FALLBACK;
}
