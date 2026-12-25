/**
 * When Atlas speaks up by itself (2026-12-24; the PC's jarvis_offers.py,
 * POST /api/offers; docs/JARVIS-API.md, "When Atlas speaks up").
 *
 * A few seconds after an answer has finished, and only while the owner is not
 * typing and nothing is being said, the bar asks the PC once whether it has
 * one thing to bring up: a short question about a feature they have been using,
 * or a tool that fits what they just said. The PC decides everything - one a day
 * for all of it, never at a wrong moment - and nearly always answers with
 * nothing. This file only draws the small card and, in Atlas Live, says it.
 *
 * A BUTTON ONLY TYPES WORDS into the chat, exactly as if they had written them,
 * so every setting, card and refusal behind those words is the ordinary one.
 * Saying it in their own words works the same ("yeah keep it", "a bit calmer").
 *
 * KEPT ON THIS COMPUTER: one switch, whether these show here at all. It is the
 * old "Gentle tips" switch, so a computer where tips were off stays quiet.
 * The tips themselves, which matched one bare word, are gone.
 *
 * The phone has the same rules in net/Offers.kt; keep them in step.
 *
 * @module offers
 */

/** localStorage key: one JSON document, `enabled` is the switch. */
export const HERE_KEY = "atlas.ability-tips.v1";

/** How long after an answer the PC is asked, typed and in Live. */
export const PAUSE_MS = 6000;
export const LIVE_PAUSE_MS = 3000;
/** Looked at again this often while Atlas is still talking, this many times. */
export const AGAIN_MS = 2000;
export const AGAIN_AT_MOST = 30;

/** The words on screen. One place, so the apps and the tests agree. */
export const WORDS = Object.freeze({
  LABEL: "Atlas has a question",
  SETTINGS_TITLE: "When Atlas speaks up",
  SETTINGS_NOTE:
    "Now and then, after an answer, Atlas may ask whether you like a new feature or point out "
    + "a tool that fits what you're doing. It waits for a quiet moment, and never does it in a private chat.",
  SETTINGS_SWITCH: "Show these on this computer",
  SETTINGS_QUESTIONS: "Ask whether I like new features",
  SETTINGS_IDEAS: "Suggest a tool when it clearly fits",
  MISSING: "Your PC's Atlas can't do this yet. Update Atlas on the PC.",
});

/** Whether these show on this computer. Anything odd reads as yes. */
export function shownHere(storage = globalThis.localStorage) {
  try {
    const o = JSON.parse(storage.getItem(HERE_KEY) || "null");
    return !(o && typeof o === "object" && o.enabled === false);
  } catch {
    return true;
  }
}

/** Saves the switch. Returns whether it saved. */
export function setShownHere(on, storage = globalThis.localStorage) {
  try {
    storage.setItem(HERE_KEY, JSON.stringify({ enabled: Boolean(on) }));
    return true;
  } catch {
    return false;
  }
}

/** "Up to one thing a day", from the PC's own number. */
export function perDayLine(n) {
  if (n === 0) return "Atlas suggests nothing on its own right now. Say \"more suggestions\" to start.";
  if (n === 1) return "At most one thing a day, everything together. Say \"no suggestions\" to stop them.";
  return Number.isInteger(n) ? `At most ${n} things a day, everything together. Say "fewer suggestions" for less.` : "";
}

/** The PC's offer as this card needs it, or null for anything that is not a whole one. */
export function readOffer(o) {
  if (!o || typeof o !== "object") return null;
  const text = typeof o.text === "string" ? o.text.trim().slice(0, 400) : "";
  const buttons = (Array.isArray(o.buttons) ? o.buttons : [])
    .filter((b) => b && typeof b.label === "string" && b.label.trim() && typeof b.send === "string" && b.send.trim())
    .slice(0, 4)
    .map((b) => ({ label: b.label.trim().slice(0, 80), send: b.send.trim().slice(0, 200) }));
  if (!text || !buttons.length) return null;
  return { text, say: typeof o.say === "string" && o.say.trim() ? o.say.trim().slice(0, 500) : text, buttons };
}

/**
 * The card. `box` holds `line` (the words) and `row` (the buttons).
 *   ask({conversation, live, on, tipsOff}) - the PC's offer, or null;
 *   send(words)  - puts words in the chat as typed by the owner;
 *   speak(words) - says one line aloud (Live only);
 *   moment()     - {conversation, live, talking, typing, busy} right now;
 *   looks()      - the looks this window shows, by their ids.
 */
export function createOffers({ box, line, row, ask, send, speak, moment, looks, shown = shownHere, onChange = () => {},
  timer = setTimeout, clear = clearTimeout }) {
  let waiting = 0;
  let turn = 0;
  const hide = () => {
    if (box.hidden) return;
    box.hidden = true;
    line.textContent = "";
    row.replaceChildren();
    onChange();
  };
  const draw = (offer) => {
    line.textContent = offer.text;
    row.replaceChildren(...offer.buttons.map((b, i) => {
      const el = row.ownerDocument.createElement("button");
      el.type = "button";
      el.className = i === 0 ? "text-button offer-first" : "text-button";
      el.textContent = b.label;
      el.addEventListener("click", () => {
        hide();
        send(b.send);
      });
      return el;
    }));
    box.hidden = false;
    onChange();
  };
  async function look(mine, conversation, tries) {
    if (mine !== turn) return;
    const now = moment();
    // They went on by themselves, or moved to another chat: this answer's moment has gone.
    if (now.busy || now.typing || now.conversation !== conversation) return;
    if (now.talking) {
      if (tries < AGAIN_AT_MOST) waiting = timer(() => look(mine, conversation, tries + 1), AGAIN_MS);
      return;
    }
    let offer = null;
    try {
      offer = readOffer(await ask({ conversation, live: Boolean(now.live), on: looks(), tipsOff: !shown() }));
    } catch {
      return;                 // an offer nobody asked for never turns into an error
    }
    if (!offer || mine !== turn) return;
    draw(offer);
    if (now.live) speak(offer.say);
  }
  return {
    /** An answer has finished, and it was a real one. */
    answered() {
      clear(waiting);
      const mine = ++turn;
      const { conversation, live } = moment();
      if (!conversation) return;
      waiting = timer(() => look(mine, conversation, 0), live ? LIVE_PAUSE_MS : PAUSE_MS);
    },
    /** They said something, or the chat was left: the card has had its chance. */
    hide() {
      turn += 1;
      clear(waiting);
      hide();
    },
  };
}
