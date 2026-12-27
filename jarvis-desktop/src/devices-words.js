/**
 * Settings -> Devices: the words, with no page attached, so a plain node
 * test can check them (tests/devices.mjs). docs/PAIRING-DESIGN.md sections
 * 3, 6.1, 6.4 and 7.1 are the source of every sentence here; where the PC
 * sends its own sentence (a session's `message`, a refusal's `error`) that
 * sentence wins, and these are only what is said when it sends none.
 *
 * @module devices-words
 */

/** The session states in which a code or the four words are on screen. */
export const ACTIVE_STATES = ["waiting_for_phone", "waiting_for_card", "approved"];

/** What each state says when the PC's answer carries no `message`. */
export const SESSION_WORDS = {
  waiting_for_phone: "Waiting for your phone…",
  waiting_for_card: "Your phone asked. Check the card - the words must match:",
  approved: "Approved. Waiting for the phone to collect its key…",
  done: "{name} is connected.",
  denied: "You said no on the card. Nothing changed.",
  timed_out: "The card ran out of time. Press Pair a phone to start again.",
  expired: "This code ran out of time. Press Pair a phone to start again.",
  burnt: "Three wrong tries - this code no longer works. Start again.",
  cancelled: "Pairing was cancelled.",
  refused: "Your PC could not show the approval card. Start again.",
  none: "",
};

/** A session that is waiting, but whose code this page no longer holds
 * (the window was reloaded): the code is never read back from the PC. */
export const CODE_GONE = "A pairing is still waiting, but its code is no longer shown " +
  "here. Cancel it, or press Pair a phone for a new code.";

/** The same, for "Sign in a browser". */
export const BROWSER_CODE_GONE = "A browser sign-in is still waiting, but its code is no " +
  "longer shown here. Cancel it, or press Sign in a browser for a new code.";

/** Under the QR code: what to do with it, by kind of session. `page` is the
 * browser's sign-in address, without the secret. */
export function codeSay(browser, page) {
  if (!browser) return "Can't scan? Type this code on the phone:";
  return `Point the iPad's camera at it and tap the link. Can't scan? Open ${page} on it ` +
    "and type this code:";
}

export const NEEDS_ADDRESS = "Type the name your phone reaches this PC at first - it ends " +
  "in .ts.net (Tailscale) or .nord (NordVPN Meshnet).";

export const STALE = "The connection to Jarvis is catching up, so nothing can be sent " +
  "until it does.";

/** The two sentences for a request that never answered live in ONE place:
 * `invoke-budget.js`, the module that gives every command its budget and so is
 * what produces them. They are re-exported from here because this file is the
 * Devices card's flat word list, and `devices.js`, `tests/devices.mjs` and
 * `tests/settings-devices-late.mjs` import them from it.
 *
 * They used to be DECLARED here - and `invoke-budget.js` declared them too - so
 * the same sentence existed twice and the two copies had already drifted apart
 * ("Check your phone and the list…" against "Check before pressing it again.").
 * One definition, one home, both callers; `tests/invoke-budget.mjs` fails if a
 * second copy ever appears. */
export { LATE_ACTION, LATE_READ } from "./invoke-budget.js";

/** Whether a session in `state` still shows a code or the words. */
export function isActive(state) {
  return ACTIVE_STATES.includes(state);
}

/** The four words, spaced for reading aloud: "tulip · anchor · mellow · crane". */
export function wordsLine(words) {
  return Array.isArray(words) ? words.filter((w) => typeof w === "string").join(" · ") : "";
}

/** The status line for one `GET /api/pair/session` answer. */
export function sessionLine(view) {
  if (!view || typeof view !== "object") return "";
  const said = typeof view.message === "string" ? view.message.trim() : "";
  if (said) return said;
  const words = SESSION_WORDS[view.state];
  if (words === undefined) return "";
  return words.replace("{name}", view.device_name || "Your phone");
}

/** "Works for 9:41 more", from seconds left. */
export function countdown(secondsLeft) {
  const s = Math.max(0, Math.floor(Number(secondsLeft) || 0));
  if (s === 0) return "This code has run out of time.";
  const m = Math.floor(s / 60);
  const r = String(s % 60).padStart(2, "0");
  return `Works for ${m}:${r} more`;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct",
  "Nov", "Dec"];

/** "3 Sep" - the design's short date. Spelled out here rather than asked of
 * the browser, whose English month names differ by version ("Sept"). */
export function shortDate(seconds) {
  const d = new Date(seconds * 1000);
  return Number.isNaN(d.getTime()) ? "" : `${d.getDate()} ${MONTHS[d.getMonth()]}`;
}

/** "2 minutes ago", "3 days ago". */
export function ago(seconds, now = Date.now()) {
  const secs = Math.max(0, Math.floor(now / 1000 - seconds));
  if (secs < 90) return "just now";
  const mins = Math.floor(secs / 60);
  if (mins < 90) return `${mins} minute${mins === 1 ? "" : "s"} ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 36) return `${hours} hour${hours === 1 ? "" : "s"} ago`;
  const days = Math.floor(hours / 24);
  return `${days} day${days === 1 ? "" : "s"} ago`;
}

/** Remove's "are you sure?" (design 7.1), like Forget's. */
export function removeQuestion(name) {
  return `Remove ${name}? It stops reaching Jarvis at once. To use it again, pair it ` +
    "again with the QR code.";
}

/** The question before a lost phone is cut off: the PC's own sentence
 * (`DEVICES_WORDS["cut_off_question"]` in backend/jarvis_devices.py). */
export function cutOffQuestion(names) {
  const list = Array.isArray(names) ? names.filter(Boolean) : [];
  const said = [...new Set(list)].map((name) => {
    const count = list.filter((other) => other === name).length;
    return count > 1 ? `${name} (${count} pairings)` : name;
  });
  const who = said.length === 0 ? "your phone"
    : said.length === 1 ? said[0]
      : `${said.slice(0, -1).join(", ")} and ${said[said.length - 1]}`;
  return `Cut off ${who}? It stops reaching Atlas at once, and the old shared ` +
    "key stops working on every device but this PC. To use a phone again, " +
    "pair it again with the QR code. Nothing on the phone is erased.";
}

/* ── Naming a device (docs/MULTI-DEVICE-DESIGN.md, the first slice) ────────
 *
 * The owner's own name for a device he already paired, kept beside its key on
 * the PC and shown in both apps. Three sentences, shared with the phone so
 * one device is never called one thing on the PC and another on the phone:
 * the same treatment `removeQuestion` above gets. Each is the PC's own string
 * (`DEVICES_WORDS` in backend/jarvis_devices.py), checked word for word by
 * backend/test_devices.py - so a reworded backend sentence fails there rather
 * than silently leaving the two apps behind.
 */

/** The button on a device's row. Plain ASCII "..." on purpose - the PC's own
 * string is compared word for word by backend/test_devices.py, which reads
 * the app files as UTF-8 while devices.rs is read under the machine's own
 * encoding. */
export const LABEL_BUTTON = "Name this device...";

/** What the box asks. */
export const LABEL_PROMPT = "What should Jarvis call this device? Leave it empty to go " +
  "back to the name it gave itself.";

/** What is said once the PC has taken it: "{name} is what this device is called now." */
export function labelDone(name) {
  return `${name} is what this device is called now.`;
}

/** The heading over a phone's switches (the per-phone abilities page, 2026-12-11). */
export const ABILITIES_TITLE = "What this phone may do";

/** The sentence under the heading: what a switch does, and what it does not. */
export const ABILITIES_HINT =
  "Everything is on until you switch it off. A switch you turn off stops that one thing for this phone only, at once. Turning it back on is only possible here, on the PC.";

/**
 * One phone's battery, in words, from the row's `battery` ({percent, charging,
 * at}); "" when the phone has not said (or said too long ago for the PC to
 * keep it). A number and a yes/no only.
 */
export function batteryLine(battery, nowSec) {
  if (!battery || !Number.isInteger(battery.percent)) return "";
  const where = battery.charging === true ? " and charging" : "";
  const age = Number.isFinite(nowSec) && Number.isInteger(battery.at) ? Math.max(0, nowSec - battery.at) : null;
  const when = age === null ? "" : age < 90 ? ", just now" : `, ${Math.round(age / 60)} minutes ago`;
  return `Battery ${battery.percent}%${where}${when}`;
}

/** The clipboard push's words (2026-12-12). */
export const CLIP_SENT = "Sent. Your phone can copy it for the next ten minutes.";
export const CLIP_COPIED = "Copied to this PC's clipboard.";
export const CLIP_FORGOTTEN = "Forgotten.";

/** "Your Garden phone sent 15 characters." for the held slot, or "" when nothing waits. */
export function clipHeldLine(held) {
  if (!held || held.has !== true || !Number.isInteger(held.chars)) return "";
  const from = typeof held.from === "string" && held.from ? held.from : "Your phone";
  const n = held.chars === 1 ? "1 character" : `${held.chars} characters`;
  return `${from} sent ${n}. It waits here for a few minutes.`;
}

/** What is said once the PC has taken a switch: the PC's own sentence, else this. */
export function abilityDone(said) {
  return String(said || "That is changed.");
}

/**
 * The PC's own sentence for a label it could not accept, from
 * `DEVICES_WORDS["bad_label"]`. Used when the PC is the one that refused;
 * Rust refuses the same label first with the same words
 * (`devices::LABEL_BAD`), so this is only the sentence for a refusal that
 * got past it.
 */
export const LABEL_BAD = "Use a shorter label, with letters, numbers, spaces and " +
  "- _ . ' ( ) only. Leave it empty to go back to the name the device gave itself.";

/** One device's second line: "Phone · paired 3 Sep · last used 2 minutes ago". */
export function deviceLine(d, now = Date.now()) {
  if (d.kind === "pc") return "This PC - it cannot be removed.";
  const bits = [d.kind === "phone" ? "Phone" : "Device"];
  if (typeof d.created === "number") bits.push(`paired ${shortDate(d.created)}`);
  bits.push(typeof d.last_seen === "number" ? `last used ${ago(d.last_seen, now)}` : "not used yet");
  return bits.join(" · ");
}

/**
 * A paired device's signed-approvals line (design section 11), or "" when
 * nothing should be said: the PC's own row, an older backend (`enabled`
 * false - the list carries `signed_approvals` only when the backend reports
 * the capability), or a row that is not a phone or other paired device.
 * `approval_key` is "waiting", true, or false (absent counts as false).
 */
export function signedLine(d, enabled) {
  if (!enabled || !d || d.kind === "pc") return "";
  if (d.approval_key === true) return "Signed approvals: on";
  if (d.approval_key === "waiting") {
    return "Signed approvals: waiting for your yes (approve the card)";
  }
  return "Signed approvals: off - risky approvals from this phone are refused until it " +
    "turns them on";
}

/** The design's own sentence (11.4) for the old shared key's row: a device
 * still on the shared key cannot sign. Only while the key is not retired
 * and another device has used it. */
export const SHARED_UNSIGNED = "Risky approvals from this device are not yet signed - " +
  "pair it and turn on signed approvals.";

export const SHARED_PROMPT_RETIRE = "Your phone now signs risky approvals. Retire the old shared key now so unverified devices cannot approve risky actions.";

/**
 * The row's line once the first device holds a key of its own, so the old
 * shared key now works from this PC only - even though the owner never pressed
 * Retire (backend, 2026-10-05). The PC's own words: `DEVICES_WORDS[
 * "shared_first_pair_row"]` in backend/jarvis_devices.py.
 */
export const SHARED_FIRST_PAIR_ROW = "The first device has its own key, so the old shared key now works on this PC only.";

export function sharedSignedLine(shared, enabled, anySigned = false) {
  const s = shared && typeof shared === "object" ? shared : {};
  if (!enabled || s.retired) return "";
  // Nothing left to retire: a device of its own already keeps the shared key
  // on this PC, so asking the owner to press Retire would ask for a no-op.
  if (s.first_pair_only === true) return "";
  if (anySigned) return SHARED_PROMPT_RETIRE;
  if (typeof s.last_other_seen !== "number") return "";
  return SHARED_UNSIGNED;
}

const THIRTY_DAYS = 30 * 24 * 3600;

/**
 * The old shared key's row (design 7.1), from `GET /api/devices`' `shared`:
 * `{ line, retire, retireQuestion, bringBack }` - the sentence, whether
 * Retire and Bring it back are offered, and the confirm Retire asks first
 * (only when another device used the key in the last 30 days).
 *
 * Neither button is offered once `first_pair_only` is true (2026-10-05): the
 * shared key already works from this PC only, so Retire would change nothing,
 * and "Bring it back" could not work while a device holds its own key.
 */
export function sharedView(shared, now = Date.now()) {
  const s = shared && typeof shared === "object" ? shared : {};
  if (s.retired) {
    const when = typeof s.retired_at === "number" ? ` on ${shortDate(s.retired_at)}` : "";
    return {
      line: `Retired${when} - it now works on this PC only.`,
      retire: false,
      retireQuestion: null,
      bringBack: s.can_bring_back_here === true,
    };
  }
  if (s.first_pair_only === true) {
    return {
      line: SHARED_FIRST_PAIR_ROW,
      retire: false,
      retireQuestion: null,
      bringBack: false,
    };
  }
  const seen = typeof s.last_other_seen === "number" ? s.last_other_seen : null;
  const recent = seen !== null && now / 1000 - seen <= THIRTY_DAYS;
  if (recent) {
    const where = s.last_other_address ? ` (${s.last_other_address})` : "";
    return {
      line: `Last used from another device${where} ${ago(seen, now)}. Pair that device first.`,
      retire: true,
      retireQuestion: "Retire the old shared key for other devices? The device" +
        `${where} that used it ${ago(seen, now)} will stop reaching Jarvis until it is ` +
        "paired with the QR code. This PC keeps working.",
      bringBack: false,
    };
  }
  return {
    line: seen === null
      ? "No other device has used it."
      : `No other device has used it since ${shortDate(seen)}.`,
    retire: true,
    retireQuestion: null,
    bringBack: false,
  };
}

/** The Brain-style "answer we can't read" guard: an error in words, never
 * a bridge error or JSON. */
export function problemWords(error) {
  const said = String((error && error.message) || error || "").trim();
  if (!said || /[{}<>]|::|not allowed|undefined|null/i.test(said) || said.length > 400) {
    return "Could not ask Jarvis. Try again in a moment, or restart Jarvis Desktop.";
  }
  return said;
}
