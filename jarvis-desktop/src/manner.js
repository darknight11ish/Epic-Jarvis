/**
 * "How Atlas talks": warm and brief (the default), or plain (the owner's
 * decision of 2026-09-25; JARVIS-API.md section 27; backend jarvis_manner.py).
 *
 * Manner changes only how Atlas words its answers - never what it does,
 * asks or remembers - so neither choice raises an approval card. The PC
 * sends its own words with every GET /api/manner and Settings shows those;
 * the copies below are the same words (tests/manner.mjs checks them against
 * tests/fixtures/plain-error-cases.json, made from the backend's own), used
 * only when an answer lacks them. The phone's net/Manner.kt has the same.
 *
 * Pure: manner-settings.js draws it.
 *
 * @module manner
 */

export const MANNERS = Object.freeze(["warm", "plain"]);
export const DEFAULT = "warm";
export const TITLE = "How Atlas talks";
export const DETAIL =
  "Changes only how Atlas words its answers. It never changes what Atlas does, what it asks you, or what it remembers.";
export const SPOKEN = "Spoken answers stay short and easy to listen to either way.";
export const LABEL = Object.freeze({
  warm: "Warm and brief (default)",
  plain: "Plain",
});
export const WHY = Object.freeze({
  warm: "Friendly and short, like a helpful person. No gushing, no filler and an emoji only now and then.",
  plain: "Neutral and businesslike: just the answer, with no small talk.",
});
export const SAID = Object.freeze({
  warm: "Atlas will now answer warmly and briefly.",
  plain: "Atlas will now answer plainly.",
});
export const MISSING =
  "Your PC's Atlas does not have this setting yet - run apply-patches.ps1 on the PC.";

// Humour (the owner's decision, 2026-09-27): "a switch in 'How Atlas talks',
// off to start; never on cards, errors or serious topics." A second,
// independent switch beside manner, on the same GET/POST /api/manner route
// (set_humor.rs), so it never resets the manner choice, and vice versa.
export const HUMOR_TITLE = "Humour";
export const HUMOR_DETAIL =
  "Off by default. Never as part of an approval, an error message, or a serious or sensitive topic.";
export const HUMOR_SAID = Object.freeze({
  true: "Atlas may now use a little humour, when it fits.",
  false: "Atlas will not use humour.",
});

/**
 * GET /api/manner (through get_manner), read: `{available, manner, title,
 * detail, spoken, choices: [{id, label, why}], humor, humor_title,
 * humor_detail}`, or `{available: false, why}`.
 */
export function readManner(raw) {
  const v = raw && typeof raw === "object" ? raw : {};
  if (v.available === false) return { available: false, why: String(v.why || MISSING) };
  // Not an answer this page can read (no choices at all): said plainly,
  // never drawn as if the PC had said "warm".
  if (!Array.isArray(v.choices)) return { available: false, why: MISSING };
  const given = Array.isArray(v.choices) ? v.choices : [];
  const choices = MANNERS.map((id) => {
    const c = given.find((x) => x && x.id === id) || {};
    return {
      id,
      label: typeof c.label === "string" && c.label ? c.label : LABEL[id],
      why: typeof c.why === "string" && c.why ? c.why : WHY[id],
    };
  });
  return {
    available: true,
    manner: MANNERS.includes(v.manner) ? v.manner : DEFAULT,
    title: typeof v.title === "string" && v.title ? v.title : TITLE,
    detail: typeof v.detail === "string" && v.detail ? v.detail : DETAIL,
    spoken: typeof v.spoken === "string" && v.spoken ? v.spoken : SPOKEN,
    choices,
    humor: v.humor === true,
    humorTitle: typeof v.humor_title === "string" && v.humor_title ? v.humor_title : HUMOR_TITLE,
    humorDetail:
      typeof v.humor_detail === "string" && v.humor_detail ? v.humor_detail : HUMOR_DETAIL,
    touches: readTouches(v.touches),
    skeptic: readSkeptic(v),
  };
}

/** Skepticism (2026-12-29): the level, the PC's three choices and the extra
 * switch - or null on a PC that does not send them, and the page hides it. */
export function readSkeptic(v) {
  const ids = ["off", "gentle", "firm"];
  const rows = Array.isArray(v?.skepticism_choices) ? v.skepticism_choices : [];
  const choices = rows
    .filter((c) => c && ids.includes(c.id) && typeof c.label === "string")
    .map((c) => ({ id: c.id, label: c.label, why: typeof c.why === "string" ? c.why : "" }));
  if (choices.length !== ids.length || !ids.includes(v.skepticism)) return null;
  const words = (x) => (typeof x === "string" ? x : "");
  return {
    level: v.skepticism,
    title: words(v.skepticism_title) || "Skepticism",
    detail: words(v.skepticism_detail),
    choices,
    check: v.skeptic_check === true,
    checkDetail: words(v.skeptic_check_detail),
  };
}

/** Personal touches (2026-12-12): the PC's own list of one-switch touches,
 * `[{id, title, detail, on, default}]`. Only well-formed rows are kept, so an
 * older PC that sends none yields `[]` and the page hides each touch's row. */
export function readTouches(raw) {
  if (!Array.isArray(raw)) return [];
  return raw
    .filter((t) => t && typeof t.id === "string" && /^[a-z_]{1,40}$/.test(t.id))
    .map((t) => ({
      id: t.id,
      title: typeof t.title === "string" ? t.title : "",
      detail: typeof t.detail === "string" ? t.detail : "",
      on: t.on === true,
    }));
}
