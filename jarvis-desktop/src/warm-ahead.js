/**
 * "Warm up while I type" (2026-12-21; backend jarvis_warm_ahead.py).
 *
 * When the owner starts typing, the PC is told the chat SO FAR - never what is
 * in the box - so its model is warm and has already read it by the time they
 * send. This module holds only the rule for WHEN: once per pause. The PC
 * decides whether to do anything (the switch is its own and off by default).
 *
 * @module warm-ahead
 */

/** A pause this long (no typing) arms the next warm-up. */
export const WARM_PAUSE_MS = 20_000;

/**
 * @param {{ send: (request: object) => unknown, now?: () => number }} io
 */
export function createWarmAhead({ send, now = () => Date.now() }) {
  let armed = true;
  let lastTyped = 0;
  return {
    /** The box changed. `context()` is called only when a warm-up is due. */
    typed(text, context) {
      const at = now();
      if (at - lastTyped > WARM_PAUSE_MS) armed = true;
      lastTyped = at;
      if (!armed || !String(text || "").trim()) return false;
      const request = context();
      if (!request) return false;
      armed = false;
      try {
        const done = send(request);
        if (done && typeof done.catch === "function") done.catch(() => {});
      } catch {
        // A warm-up is only ever a bonus: a failure is not shown.
      }
      return true;
    },
    /** A question was sent: the next typing warms again. */
    sent() {
      armed = true;
    },
  };
}
