/**
 * Settings' "Security" section: the words, and nothing that decides.
 *
 * Every decision is made in Rust (src-tauri/src/lock.rs): which approvals ask
 * Windows Hello, whether a window may open, whether the Brain's memory lists
 * come back hidden, and whether a change is a loosening that has to pass
 * Windows Hello first. The settings are stored by the app where no window can
 * write them. This file only says what each choice means, so a page that
 * got something wrong here could mislabel a switch - never lower one.
 *
 * Kept apart from settings.js, like voice-settings.js, so tests/security.mjs
 * can hold the words and the loosen rule without a browser.
 */

/** What lock.rs stores when nothing has been chosen: the owner's defaults. */
export const DEFAULTS = Object.freeze({
  appLock: false,
  relockAfterSecs: 300,
  approvals: "risky",
  privateAnswers: false,
  hideFromCapture: false,
  unlockWith: "hello",
});

/** A stored record with no readable "Lock again after" (lock/rules.rs
 *  UNREADABLE_RELOCK): the stricter minute. */
const UNREADABLE_RELOCK = 60;

/** "Open Atlas with". The Atlas PIN is the PC's half of the phone's own PIN:
 *  Windows Hello still opens Atlas, so a forgotten PIN never locks him out. */
export const UNLOCK_CHOICES = Object.freeze([
  { id: "hello", label: "Windows Hello" },
  { id: "pin", label: "Atlas PIN" },
]);

export const PIN_MIN = 4;
export const PIN_MAX = 16;

/** Why these two typed PINs cannot be saved, or "" when they can. Rust checks
 *  the digits again (lock/pin.rs refuse). */
export function pinProblem(first, second) {
  if (!/^[0-9]*$/.test(first)) return "A PIN is digits only.";
  if (first.length < PIN_MIN) return `Use at least ${PIN_MIN} digits.`;
  if (first.length > PIN_MAX) return `Use at most ${PIN_MAX} digits.`;
  if (first !== second) return "Those PINs don't match. Type the new PIN again.";
  return "";
}

/** "Lock again after" - the only four values lock.rs accepts. */
export const RELOCK_CHOICES = Object.freeze([
  { id: 0, label: "Straight away" },
  { id: 60, label: "1 min" },
  { id: 300, label: "5 min" },
  { id: 900, label: "15 min" },
]);

/** "Windows Hello for approvals". There is no third choice below "Risky only". */
export const APPROVAL_CHOICES = Object.freeze([
  { id: "risky", label: "Risky only" },
  { id: "every", label: "Every approval" },
]);

/**
 * The phone's rule (BiometricGate.required), in plain words: not classified,
 * leaves this machine, cannot be undone, or rushed.
 */
export const RISKY_WORDS =
  "approvals that cannot be undone, that send something off this PC, that " +
  "Atlas has not sorted by risk, or that something tried to rush you into";

/**
 * A value as Rust sent it, read the way lock.rs reads its own file: anything
 * missing is the default, and an odd "Lock again after" becomes the longest
 * choice that is not longer than it (the stricter side).
 */
export function normalise(settings) {
  const s = settings && typeof settings === "object" ? settings : {};
  const secs = Number(s.relockAfterSecs);
  const relock = settings === null || typeof settings !== "object"
    ? DEFAULTS.relockAfterSecs
    : !Number.isFinite(secs) || s.relockAfterSecs === undefined
    ? UNREADABLE_RELOCK
    : Math.max(0, ...RELOCK_CHOICES.map((c) => c.id).filter((id) => id <= secs));
  return {
    appLock: s.appLock === true,
    relockAfterSecs: relock,
    approvals: s.approvals === "every" ? "every" : "risky",
    privateAnswers: s.privateAnswers === true,
    hideFromCapture: s.hideFromCapture === true,
    unlockWith: s.unlockWith === "pin" ? "pin" : "hello",
  };
}

/** Anything beyond the defaults - lock.rs `any_lock_on`. */
export function anyLockOn(s) {
  return s.appLock || s.privateAnswers || s.approvals === "every";
}

/**
 * True when going from `prev` to `next` will ask Windows Hello first -
 * lock.rs `change_needs_hello`, repeated here only to say "Waiting for
 * Windows Hello…" rather than "Saving…" while the prompt is up. Rust decides.
 */
export function needsHello(prev, next) {
  const loosens =
    (prev.appLock && !next.appLock) ||
    (prev.unlockWith !== "pin" && next.unlockWith === "pin") ||
    next.relockAfterSecs > prev.relockAfterSecs ||
    (prev.approvals === "every" && next.approvals === "risky") ||
    (prev.privateAnswers && !next.privateAnswers) ||
    (prev.hideFromCapture && !next.hideFromCapture);
  return (anyLockOn(prev) || prev.hideFromCapture) && loosens;
}

/** Where to set Windows Hello up, one way of saying it everywhere. */
export const SET_UP_HELLO =
  "Set it up in Windows Settings, Accounts, Sign-in options - a PIN is enough.";

/**
 * What this PC's Windows Hello is, from get_security_settings' `hello`.
 * With no Windows Hello, risky approvals are refused, lock or no lock (the
 * owner's "no lock, no risky approval", 2026-09-25; lock/rules.rs
 * NO_HELLO_NO_RISKY). They used to go through without a check.
 */
export function helloLine(hello, settings) {
  const s = normalise(settings);
  switch (hello) {
    case "ready":
      return "Windows Hello is set up on this PC.";
    case "not-set-up":
      return anyLockOn(s)
        ? "Windows Hello is not set up on this PC, and a lock is on, so risky " +
          "approvals here are refused and locked windows will not open. " + SET_UP_HELLO
        : "Windows Hello is not set up on this PC. Until it is, risky approvals " +
          "here are refused, and no lock can be turned on. " + SET_UP_HELLO;
    case "blocked":
      return "Windows Hello is switched off on this PC by a policy, so risky " +
        "approvals here are refused and no lock can be turned on.";
    case "busy":
      return "Windows Hello did not answer just now. It is asked again when you " +
        "change something here.";
    case "not-windows":
      return "Windows Hello is a Windows feature, and this copy of Atlas is not " +
        "running on Windows.";
    default:
      return "Could not check Windows Hello on this PC.";
  }
}

export function appLockDetail(settings) {
  const opens = normalise(settings).unlockWith === "pin"
    ? "your Atlas PIN (Windows Hello works too)"
    : "Windows Hello";
  return "Opening the Atlas bar, the Brain, Settings or the HUD window needs " +
    `${opens}. The widget stays on the desktop, but while this is on it ` +
    "shows only a short title for an approval, and its Approve opens the " +
    "Atlas bar to approve there. Notes to Atlas are added in the Atlas bar " +
    "too. Deny still works from the widget.";
}

export function relockNote(settings) {
  const s = normalise(settings);
  const asked = s.unlockWith === "pin" ? "Atlas asks for your PIN again" : "Windows Hello is asked again";
  const base = "How long you can be away from the Atlas bar, the Brain, " +
    `Settings and the HUD window before ${asked}.`;
  return s.appLock || s.privateAnswers
    ? base
    : `${base} It matters once App lock, or Windows Hello for memory lists and chat history, is on.`;
}

/** Under "Open Atlas with". */
export function unlockNote(settings) {
  return normalise(settings).unlockWith === "pin"
    ? "The PIN only opens Atlas. Windows Hello still opens it too (your way back " +
      "if you forget the PIN), and it still checks approvals. So anyone who knows " +
      "your Windows PIN can open Atlas."
    : "An Atlas PIN is a separate PIN that only opens Atlas. Windows Hello still " +
      "works, so you can never be locked out.";
}

/** `where` is APPROVE_WHERE (jarvis-link.js), the one phrase for it. */
export function approvalsNote(where) {
  return `Risky only asks for ${RISKY_WORDS} - the same rule as the phone's ` +
    "fingerprint check. Small things (searches, lights, email drafts, sending a " +
    "file to your phone) are approved by the card alone; say \"check the small " +
    `approvals too\" to change that. Cards are approved ${where}; Windows Hello ` +
    "checks it is you, and risky approvals are refused without it. Deny never " +
    "asks, and a notification can deny but never approve.";
}

/**
 * What "Hide memory lists and chat history" hides - the SAME sentence as the
 * phone's `SecurityRules.PRIVATE_HIDES` (continuity audit 2026-09-26, #1;
 * tests/security.mjs and SecurityRulesTest check each other's copy).
 */
export const PRIVATE_HIDES = "Your memory lists, chat history and deep questions, the " +
  "words of your timers, reminders and lists, the morning briefing's lines and what a " +
  "focus session is on stay hidden until you confirm it is you. Their notifications say " +
  "only what kind of thing is due.";

export function privateDetail() {
  return `${PRIVATE_HIDES} Show, in the Brain, asks Windows Hello first. ` +
    "The Galaxy picture and answers in the Atlas bar are not hidden.";
}

/** One sentence for what is now stored. */
export function savedLine(prev, next) {
  const a = normalise(prev);
  const b = normalise(next);
  if (a.appLock !== b.appLock) return b.appLock ? "App lock is on." : "App lock is off.";
  if (a.unlockWith !== b.unlockWith) {
    return b.unlockWith === "pin"
      ? "Atlas now opens with your Atlas PIN."
      : "Atlas now opens with Windows Hello. The old PIN was removed.";
  }
  if (a.relockAfterSecs !== b.relockAfterSecs) {
    const choice = RELOCK_CHOICES.find((c) => c.id === b.relockAfterSecs);
    return b.relockAfterSecs === 0
      ? "Atlas locks again as soon as you leave it."
      : `Atlas locks again after ${choice.label} away.`;
  }
  if (a.approvals !== b.approvals) {
    return b.approvals === "every"
      ? "Every approval now asks Windows Hello."
      : "Only risky approvals ask Windows Hello now.";
  }
  if (a.privateAnswers !== b.privateAnswers) {
    return b.privateAnswers
      ? "The Brain's memory lists and chat history are hidden until you press Show."
      : "The Brain's memory lists and chat history are shown without asking.";
  }
  if (a.hideFromCapture !== b.hideFromCapture) {
    return b.hideFromCapture
      ? "Atlas now hides from screen capture while a pairing code or hidden list needs it."
      : "Atlas stays visible to screen capture and remote screens.";
  }
  return "Nothing changed.";
}
