/**
 * "Mic button while Atlas is busy" (2026-12-21) - the choices, the words and
 * the one press rule, with no DOM and no Tauri. The PC keeps the value
 * (`/api/mic-press`, jarvis_mic_press.py); the phone's MicPress.kt says the
 * same things.
 *
 * @module mic-press
 */

export const DEFAULT_MODE = "queue";

export const NAME = "Mic button while Atlas is busy";

export const MODES = [
  { id: "queue", label: "Queue my message" },
  { id: "stop", label: "Stop speaking and listen" },
  { id: "wait", label: "Do nothing until finished" },
];

export function modeOf(id) {
  return MODES.some((m) => m.id === id) ? id : DEFAULT_MODE;
}

export function describe(mode) {
  if (mode === "stop") {
    return "While Atlas is busy, holding the mic stops the reply and sends what you say " +
      "next as soon as it is heard.";
  }
  if (mode === "wait") {
    return "Holding the mic does nothing until the answer is finished. Press Stop, or wait, then talk.";
  }
  return "While Atlas is thinking or speaking, holding the mic records a new message without " +
    "stopping the answer. Atlas's voice pauses while you record, so it is not heard on the clip. " +
    "Your words wait in a list and go when the answer is finished.";
}

/** What a press means: "normal" | "queue" | "interrupt" | "refused". */
export function decide(mode, busy) {
  if (!busy) return "normal";
  if (mode === "stop") return "interrupt";
  if (mode === "wait") return "refused";
  return "queue";
}
