/**
 * Live errands on this PC (2026-12-19; backend/jarvis_live_errands.py): a job
 * asked for in Atlas Live ("in the background, research ...") keeps running
 * on the PC after the owner stops talking, with a clear status.
 *
 * The errand is the PC's. What this app decides for itself is small, and the
 * phone (voice/LiveErrands.kt) decides it the same way - both are held to
 * tests/fixtures/live-errand-cases.json, which tools/gen_live_errand_cases.py
 * writes from the backend:
 *
 *   liveWork          the status line: "Listening", "Listening - working on
 *                     1 errand", "Waiting for you: an errand needs your tap on
 *                     its card", "Your errand is done - the answer is in the
 *                     chat", and once Live has ended "Atlas is still working
 *                     on 1 errand from Live" - with whether "Stop errand"
 *                     belongs beside it. Shown only where Live's own sign has
 *                     nothing else to say.
 *   liveErrandAction  a Live reply the PC marked `live_errand` is an ERRAND:
 *                     the bar starts it and keeps listening; every other reply
 *                     is what live-rules.js `liveReply` says it is.
 *
 * The fixed words are the PC's own, word for word. Nothing heard is ever put
 * in one of them. Pure: no DOM, no Tauri - node runs it (tests/live-errands.mjs).
 */
import { liveReply } from "./live-rules.js";

/** What Atlas SAYS (jarvis_live_errands.SAY). */
export const ERRAND_SAY = Object.freeze({
  started: "On it. I'll keep working on that while we talk, and tell you when it's done.",
  busy: "I'm already working on two errands. Ask again when one of them is done.",
  not_live: "Errands start from Atlas Live. Start Live and ask again.",
  empty: "Tell me what the errand is, too.",
  done: "Your errand is done. The answer is in the chat.",
  failed: "Sorry, your errand didn't finish. Try asking again.",
  stopped: "Okay, I stopped that errand.",
  gone: "That errand isn't here any more.",
});

/** What the apps SHOW as the status line (jarvis_live_errands.SEEN). */
export const ERRAND_SEEN = Object.freeze({
  listening: "Listening",
  working_one: "Listening - working on 1 errand",
  working_many: "Listening - working on {n} errands",
  waiting: "Waiting for you: an errand needs your tap on its card",
  waiting_card: "Waiting for you: tap the card",
  ready: "Your errand is done - the answer is in the chat",
  after_one: "Atlas is still working on 1 errand from Live",
  after_many: "Atlas is still working on {n} errands from Live",
  after_waiting: "An errand from Live is waiting for your tap on its card",
});

/** A finished errand's notification (jarvis_live_errands.NOTICE; stream.rs). */
export const ERRAND_NOTICE = Object.freeze({
  title: "Atlas",
  done: "Your errand from Live is done. The answer is in your chat.",
  failed: "Your errand from Live didn't finish.",
  locked_done: "An errand finished.",
  locked_failed: "An errand stopped.",
});

/** The button beside a working errand. */
export const ERRAND_STOP = "Stop errand";
/** The PC's event when one starts or ends: `{id, state, device}`, no words. */
export const ERRAND_EVENT = "live_errand";
/** The states an errand ends in. */
export const ERRAND_ENDED = Object.freeze(["done", "failed", "stopped"]);
/** How the bar heads a finished errand in its chat (the question follows). */
export const ERRAND_HEAD = "Errand: ";

const obj = (v) => (v && typeof v === "object" && !Array.isArray(v) ? v : {});
const count = (e, key) => {
  const v = e[key];
  return Number.isInteger(v) && v > 0 ? v : 0;
};

/**
 * `{state, words, stop}` on `me`. `status` is GET /api/voice/live (its
 * `errands`); `thinking` / `cardShown` as live-rules.js `liveSign` has them.
 */
export function liveWork(status, me, { thinking = false, cardShown = false } = {}) {
  const s = obj(status);
  const e = obj(s.errands);
  const working = count(e, "working");
  const waiting = count(e, "waiting");
  const ready = count(e, "ready");
  const onHere = s.on === true && s.device === me;
  const none = { state: "", words: "", stop: false };
  if (!onHere) {
    if (waiting) return { state: "waiting", words: ERRAND_SEEN.after_waiting, stop: true };
    if (working) {
      const words = (working === 1 ? ERRAND_SEEN.after_one : ERRAND_SEEN.after_many)
        .replace("{n}", String(working));
      return { state: "working", words, stop: true };
    }
    return none;
  }
  if (waiting) return { state: "waiting", words: ERRAND_SEEN.waiting, stop: true };
  if (cardShown) return { state: "waiting", words: ERRAND_SEEN.waiting_card, stop: false };
  if (thinking) return { state: "working", words: "", stop: false };
  if (working) {
    const words = (working === 1 ? ERRAND_SEEN.working_one : ERRAND_SEEN.working_many)
      .replace("{n}", String(working));
    return { state: "working", words, stop: true };
  }
  if (ready) return { state: "ready", words: ERRAND_SEEN.ready, stop: false };
  return { state: "listening", words: ERRAND_SEEN.listening, stop: false };
}

/** "errand" for a Live reply the PC marked as one; else `liveReply`'s action.
 *  Reads both the PC's name (`live_errand`) and voice.rs's (`liveErrand`). */
export function liveErrandAction(heard) {
  const action = liveReply(heard).action;
  if (action !== "answer") return action;
  const h = obj(heard);
  const marked = h.live_errand !== undefined ? h.live_errand : h.liveErrand;
  return marked === true ? "errand" : "answer";
}

/** The ids in `status.errands.items` that ended on `me` and are not shown yet:
 *  what the bar fetches after a missed event (a sleep, a reconnect). */
export function errandsToFetch(status, me) {
  const items = Array.isArray(obj(obj(status).errands).items) ? obj(status).errands.items : [];
  return items
    .filter((i) => i && i.device === me && i.state === "done" && i.heard !== true
      && typeof i.id === "string" && /^[0-9a-f]{1,32}$/.test(i.id))
    .map((i) => i.id);
}
