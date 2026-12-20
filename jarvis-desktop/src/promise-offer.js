/* Reminder offers for a promise made in chat (2026-12-13; the PC's
 * jarvis_promise.py, POST /api/promise; JARVIS-API.md
 * "Reminder offers for a promise in chat").
 *
 * "I'll send Sam the file Friday": after the owner sends a TYPED line, the
 * bar asks the PC whether it holds a promise. The PC reads that one line with
 * plain code and proposes one reminder. This module only shows the question
 * and its two buttons: nothing is set up until "Remind me" is tapped, and
 * then it is ONE ordinary reminder (promise_remind, held on a stale link).
 *
 * Never asked for: a pasted line, a voice transcript, a picture's caption,
 * an Incognito chat or a temporary one. An offer never turns into an error:
 * an unreachable or older PC simply offers nothing.
 *
 * The phone says the same words (net/PromiseOffer.kt); tests/promise-offer.mjs
 * checks both.
 */

export const PROMISE_YES = "Remind me";
export const PROMISE_NO = "Not now";
export const PROMISE_SWITCH = "Offer a reminder when I promise something in chat";
export const PROMISE_SWITCH_HINT =
  "When you type something like \"I'll send Sam the file Friday\", Atlas asks whether you want a reminder. Nothing is set up until you tap Remind me.";

/** Only a line the owner typed, outside Incognito and temporary chats. */
export function mayAsk({ provenance, incognito, temporary, text }) {
  return provenance === "typed" && !incognito && !temporary && typeof text === "string" && text.trim() !== "";
}

/** The PC's offer, or null for anything that is not a whole one. */
export function readOffer(o) {
  if (!o || typeof o !== "object") return null;
  for (const k of ["title", "date", "time", "question"]) {
    if (typeof o[k] !== "string" || o[k] === "") return null;
  }
  return { title: o.title, date: o.date, time: o.time, question: o.question };
}

/** The switch's line under Coming up. */
export function switchLine(st) {
  if (!st || typeof st !== "object") return "";
  if (typeof st.why === "string" && st.why) return st.why;
  if (st.on === false) return "Off.";
  if (st.quiet_until && typeof st.quiet_words === "string") return `On, quiet until ${st.quiet_words} after a "Not now".`;
  return "On.";
}

/**
 * The offer line under the bar. `ask(text)` resolves the PC's offer (or null),
 * `remind(offer)` sets the reminder and resolves the PC's answer, `notNow()`
 * tells the PC. After a tap the same line says what happened, with no
 * buttons, until the next offer or `hide()`; `say(text)` also announces it.
 */
export function createPromiseOffer({ box, line, yes, no, ask, remind, notNow, say, onChange }) {
  const buttons = (show) => {
    yes.hidden = !show;
    no.hidden = !show;
  };
  const tell = (text) => {
    line.textContent = text;
    buttons(false);
    box.hidden = false;
    onChange();
    say(text);
  };
  const o = {
    pending: null,
    async consider(text, turn) {
      if (!mayAsk({ ...turn, text })) return;
      let offer = null;
      try {
        offer = readOffer(await ask(text));
      } catch {
        return;
      }
      if (!offer) return;
      o.pending = offer;
      line.textContent = offer.question;
      buttons(true);
      box.hidden = false;
      onChange();
    },
    hide() {
      o.pending = null;
      box.hidden = true;
      line.textContent = "";
      onChange();
    },
  };
  yes.addEventListener("click", async () => {
    const p = o.pending;
    o.pending = null;
    if (!p) return;
    try {
      const out = await remind(p);
      tell(out && typeof out.said === "string" && out.said ? out.said : `Reminder set: ${p.title}.`);
    } catch (e) {
      tell(String((e && e.message) || e || "The reminder could not be set."));
    }
  });
  no.addEventListener("click", async () => {
    const had = Boolean(o.pending);
    if (!had) return o.hide();
    o.pending = null;
    try {
      const out = await notNow();
      if (out && typeof out.said === "string" && out.said) return tell(out.said);
    } catch {
      /* a "Not now" that did not reach the PC only means the next offer may come sooner */
    }
    o.hide();
  });
  return o;
}
