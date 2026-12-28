/**
 * Emojis in chats (backend/jarvis_emoji.py): Atlas's mark on your message, and
 * your reaction to its answer. The PC decides both - this only draws them.
 *
 * The answer carries one SSE comment, `: jarvis-emoji {"mark":"…","react":[…]}`.
 * A reaction is sent as one emoji and the chat's id (`react_answer`); it types
 * nothing, approves nothing and is never a yes. Only the emoji below are ever
 * drawn, whatever a line says.
 *
 * @module emoji-chat
 */

export const STREAM_MARK = ": jarvis-emoji ";
export const MARKS = Object.freeze(["🎉", "😂", "😊", "💡"]);
export const REACTIONS = Object.freeze({
  "❤️": "Love it",
  "😂": "Funny",
  "🎉": "Great",
  "🤔": "Not sure",
  "😕": "Did not help",
});

/** `{mark, react}` from one stream line, or null when it is not this line. */
export function emojiFromLine(line) {
  const text = String(line || "");
  if (!text.startsWith(STREAM_MARK)) return null;
  let got;
  try {
    got = JSON.parse(text.slice(STREAM_MARK.length));
  } catch {
    return null;
  }
  if (!got || typeof got !== "object") return null;
  const mark = MARKS.includes(got.mark) ? got.mark : "";
  const react = Array.isArray(got.react)
    ? got.react.filter((e) => Object.prototype.hasOwnProperty.call(REACTIONS, e))
    : [];
  return { mark, react };
}

/** The row of reaction buttons; the chosen one is pressed. Returns how many. */
export function drawReactions(box, react, picked, onPick, doc = globalThis.document) {
  if (!box) return 0;
  box.replaceChildren();
  const list = Array.isArray(react) ? react : [];
  box.hidden = !list.length;
  for (const emoji of list) {
    const button = doc.createElement("button");
    button.type = "button";
    button.className = "text-button emoji-button";
    button.textContent = emoji;
    button.title = REACTIONS[emoji];
    button.setAttribute("aria-label", `React: ${REACTIONS[emoji]}`);
    button.setAttribute("aria-pressed", String(emoji === picked));
    button.addEventListener("click", () => onPick(emoji === picked ? "" : emoji));
    box.append(button);
  }
  return list.length;
}

/** `text` without its emoji, for the voice: they are shown, never said. */
export function withoutEmoji(text) {
  return String(text || "")
    .replace(/(?:\p{Extended_Pictographic}[\uFE0F\uFE0E\u{1F3FB}-\u{1F3FF}\u20E3]*\u200D?)+/gu, "")
    .replace(/[\u{1F1E6}-\u{1F1FF}]/gu, "")
    .replace(/ +([.,!?;:])/g, "$1")
    .replace(/[ \t]{2,}/g, " ");
}
