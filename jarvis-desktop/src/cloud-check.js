/**
 * The local answer check and the "what leaves" words, for the Jarvis bar
 * (2026-12-11). A word-for-word port of backend/jarvis_cloud_check.py's
 * `answer_verdict` and `NOT_SENT`: the two must agree, and
 * tests/cloud-check.mjs runs the SHARED cases in backend/cloud_check_cases.json
 * through this file, as backend/test_cloud_check.py does through the Python.
 * The phone has the same port (net/CloudCheck.kt).
 *
 * Pure: no network, no storage, no DOM. The question and the answer are used
 * for the one call and kept nowhere.
 *
 * @module cloud-check
 */

const GAVE_UP = new RegExp(
  "\\b(?:i\\s+(?:do\\s*n[o']?t|don't|cannot|can't|can\\s+not|am\\s+unable\\s+to|" +
    "'m\\s+unable\\s+to|am\\s+not\\s+able\\s+to)\\s+(?:know|have\\s+(?:enough|access|that)|" +
    "help|answer|provide|find|see|tell)|" +
    "i'?m\\s+not\\s+sure|i\\s+am\\s+not\\s+sure|i'?m\\s+sorry,?\\s+but\\s+i\\s+(?:can|do)|" +
    "as\\s+an\\s+ai(?:\\s+language\\s+model)?,?\\s+i|no\\s+idea)\\b",
  "i",
);
const SHORT = 400;
const HEAD = 160;

/** What never goes with a cloud question, as the card reads it to the owner. */
export const NOT_SENT = [
  "your saved memory",
  "your earlier messages in this chat",
  "files, email, notes and the calendar",
  "your screen or any picture",
  "passwords, keys and account details",
  "anything the tools on this PC read",
];

function count(list) {
  const seen = new Map();
  let top = 0;
  for (const x of list) {
    const n = (seen.get(x) || 0) + 1;
    seen.set(x, n);
    if (n > top) top = n;
  }
  return top;
}

function loops(text) {
  const lines = text
    .split(/\r?\n/)
    .map((l) => l.trim().toLowerCase())
    .filter((l) => l.length >= 8);
  if (lines.length >= 4 && count(lines) >= 4) return true;
  const words = text.toLowerCase().split(/\s+/).filter(Boolean);
  if (words.length >= 40) {
    for (const size of [3, 4, 5]) {
      const grams = [];
      for (let i = 0; i + size <= words.length; i++) grams.push(words.slice(i, i + size).join(" "));
      if (grams.length && count(grams) >= 8) return true;
    }
  }
  return false;
}

/** `{ok, reason, words}` - never throws; an unreadable answer is a failed one. */
export function answerVerdict(question, answer, finishReason = "") {
  try {
    const text = String(answer ?? "").trim();
    const finish = String(finishReason ?? "").trim().toLowerCase();
    if (!text) return { ok: false, reason: "empty", words: "The local answer came back blank." };
    if (finish === "length")
      return { ok: false, reason: "cut_off", words: "The local answer was cut off before it finished." };
    if (loops(text))
      return { ok: false, reason: "loop", words: "The local answer got stuck repeating itself." };
    if (GAVE_UP.test(text.slice(0, HEAD)) || (text.length <= SHORT && GAVE_UP.test(text)))
      return { ok: false, reason: "gave_up", words: "The local model said it could not answer this one." };
    return { ok: true, reason: "ok", words: "The local answer looks complete." };
  } catch {
    return { ok: false, reason: "unreadable", words: "The local answer could not be checked." };
  }
}
