/**
 * Tokens and speed under an answer in the Atlas bar (the owner's ask,
 * 2026-12-22): "812 tokens in · 143 out · 42 tokens per second", from the
 * PC's `: jarvis-usage {json}` line. Off by default. A count the PC did not
 * send is left out, never shown as 0, and an answer made without the model
 * sends no line, so shows nothing.
 *
 * This computer's own choice, localStorage `jarvis.answerUsage`. By chat:
 * "turn on tokens and speed under answers" (`answer_usage`). The phone keeps
 * its own and words the line the same way (net/AnswerUsage.kt).
 */

export const USAGE_KEY = "jarvis.answerUsage";
export const USAGE_LABEL = "Tokens and speed under answers";

export function usageOn(storage = globalThis.localStorage) {
  try {
    return Boolean(storage) && storage.getItem(USAGE_KEY) === "on";
  } catch {
    return false;
  }
}

export function saveUsage(value, storage = globalThis.localStorage) {
  if (value !== "on" && value !== "off") return false;
  try {
    if (!storage) return false;
    storage.setItem(USAGE_KEY, value);
    return true;
  } catch {
    return false;
  }
}

/** The numbers in a `: jarvis-usage {json}` stream line, or null. */
export function usageFromLine(line) {
  const match = /^:\s*jarvis-usage\s+(\{.*\})\s*$/.exec(String(line));
  if (!match) return null;
  try {
    const got = JSON.parse(match[1]);
    const out = {};
    for (const key of ["in", "out", "per_second"]) {
      if (Number.isFinite(got[key]) && got[key] > 0) out[key] = got[key];
    }
    return Object.keys(out).length ? out : null;
  } catch {
    return null;
  }
}

export function usageText(usage) {
  if (!usage) return "";
  const parts = [];
  if (usage.in) parts.push(`${Math.round(usage.in)} tokens in`);
  if (usage.out) parts.push(usage.in ? `${Math.round(usage.out)} out` : `${Math.round(usage.out)} tokens out`);
  if (usage.per_second) parts.push(`${Math.round(usage.per_second)} tokens per second`);
  return parts.join(" · ");
}

export function paintUsage(box, usage, on) {
  if (!box) return;
  const text = on ? usageText(usage) : "";
  box.textContent = text;
  box.hidden = !text;
}
