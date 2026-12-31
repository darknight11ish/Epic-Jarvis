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
  slow_ask: "This is taking a while. Should I keep working on it in the background while we talk?",
  slow_moved: "This is taking a while, so I'll keep working on it in the background and tell you when it's done.",
  slow_wait: "Okay, I'll keep working on it here.",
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

/* Slow Live answers (the owner's pick of 2026-12-26: "All of them should be
   built with ask me as the default"; jarvis_live_errands.slow_step and
   slow_reply, jarvis_live_cloud's `slow` setting). After SLOW_SECONDS with no
   words of the answer yet, "ask" asks ERRAND_SAY.slow_ask and "hand_off" says
   ERRAND_SAY.slow_moved and moves it: the bar stops waiting for that answer
   and starts an errand with the same question. "said" leaves it as it was. */

export const SLOW_SECONDS = 10;
export const SLOW_CHOICES = Object.freeze(["said", "ask", "hand_off"]);
export const SLOW_DEFAULT = "ask";
const MAX_WORKING = 2;

/** The PC's choice and seconds, from Live's status (`errands.slow`). */
export function liveSlow(status) {
  const e = status && typeof status === "object" ? status.errands : null;
  const got = e && typeof e === "object" && !Array.isArray(e) ? e.slow : null;
  const secs = e && typeof e === "object" && Number.isInteger(e.slow_s) && e.slow_s > 0 ? e.slow_s : SLOW_SECONDS;
  return { choice: SLOW_CHOICES.includes(got) ? got : SLOW_DEFAULT, seconds: secs };
}

/** "none", "ask" or "hand_off" for an answer still not started. */
export function liveSlowStep(choice, waitedS, { wordsCame = false, offered = false, cardShown = false, working = 0, unverified = false } = {}) {
  const c = SLOW_CHOICES.includes(choice) ? choice : SLOW_DEFAULT;
  const waited = Number(waitedS);
  if (!Number.isFinite(waited)) return "none";
  // A voice nobody checked has no background errands (the PC refuses them), so
  // moving would only cancel the answer: nothing is offered or done.
  if (unverified) return "none";
  if (c === "said" || wordsCame || offered || cardShown || waited < SLOW_SECONDS ||
      (Number(working) || 0) >= MAX_WORKING) return "none";
  return c === "ask" ? "ask" : "hand_off";
}

const FILLER = "(?:hey|hi|ok|okay|so|alright|all right|um|uh|please|atlas|and)";
const SLOW_FILLER = new RegExp(`^(?:${FILLER}\\b[\\s,.:;!-]*)+`, "i");
const SLOW_YES = new RegExp("^(?:yes|yeah|yep|yup|sure|ok|okay|please|go ahead|do it|do that|" +
  "please do|yes please|sure thing|sounds good|that's fine|that is fine|" +
  "background|in the background|the background|keep going|carry on|" +
  "keep working|keep working on it|move it|hand it off|do it in the background|" +
  "yes in the background|yes do it in the background|yes keep going|" +
  "yes please do|yeah go ahead|yes go ahead|okay go ahead|ok go ahead)$");
const SLOW_NO = new RegExp("^(?:no|nope|nah|no thanks|no thank you|wait|i'll wait|i will wait|" +
  "wait here|stay|stay here|keep it here|not now|no i'll wait|no wait|" +
  "no keep it here|i can wait|no i can wait)$");
const SLOW_TAIL = /\s*\b(?:atlas|please|thanks|thank you)$/;

const squash = (t) => t.split(/\s+/).filter(Boolean).join(" ");

/** The owner's answer to ERRAND_SAY.slow_ask: "move", "wait" or null. */
export function liveSlowReply(text) {
  let t = squash(String(text ?? "").toLowerCase().replace(/\u2019/g, "'"));
  t = squash(t.replace(/[.!?,;:]+/g, " "));
  if (!t || t.split(" ").length > 7) return null;
  for (let cand of [t, t.replace(SLOW_FILLER, "").trim()]) {
    cand = cand.replace(SLOW_TAIL, "").trim();
    if (SLOW_YES.test(cand)) return "move";
    if (SLOW_NO.test(cand)) return "wait";
  }
  return null;
}
