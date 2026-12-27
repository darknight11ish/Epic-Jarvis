/**
 * Settings -> "Devices" (docs/PAIRING-DESIGN.md, phase 1, section 7.1):
 * pairing a phone by QR code, with a key per device.
 *
 * Seven Rust commands (src-tauri/src/devices.rs), Settings only:
 *  - pair_phone_address: the name to put in the QR code - remembered, else
 *    this PC's Tailscale name, else the name this PC's own mesh address
 *    proves by a local lookup (which is how a PC on NordVPN Meshnet fills it
 *    in by itself), else typed once here.
 *  - pair_start({address, browser}): `browser` is "Sign in a browser", whose
 *    code is this PC's web address. The QR code as a PICTURE (drawn in Rust - this
 *    page never holds the text inside it), the typed backup code, the
 *    countdown. Rust hides this window from screen capture before it
 *    answers. Held on a stale link (it ends in an approval card).
 *  - pair_session: read every 2 s for the first minute a pairing is open,
 *    then every 15 s (2026-10-08 cohesion audit, finding 1) - the state, the
 *    phone's name and the four words, and the PC's own sentence. See
 *    [`POLL_MS_HOT`] for why the first minute is not the whole session.
 *  - pair_cancel: ends it; never held.
 *  - devices_cut_off: a lost phone - every phone removed and the old shared
 *    key retired (immediate, after "are you sure?").
 *  - devices_list / devices_remove({id}) / devices_shared({retired}):
 *    the list; Remove ONE device (immediate, after "are you sure?"); Retire
 *    the old shared key for other devices (immediate), or Bring it back
 *    (one card plus Windows Hello; held on a stale link).
 *  - devices_cleanup({dryRun}) (2026-11-21): the "clean up duplicate/inactive
 *    devices" door. A dry run is a READ and answers the would-remove list
 *    (names + `last_seen_days`); the confirm is an ACTION that ends in the PC's
 *    own `devices_cleanup` card and answers the removed/kept counts (or
 *    `waiting`, when the card has just been raised). See the section below the
 *    device list: the page never removes a device without that confirm.
 *
 * The approval card itself - "Atlas wants to connect a new device" - is
 * never answered here. It shows in the Jarvis bar and the widget like every
 * other card, and the "Open the card" line at the top of this page links to
 * it (card-link.js).
 *
 * @module devices
 */

import { onLink, onEvent, currentLink, linkWords } from "./jarvis-link.js";
import { pairWaitMs } from "./devices-pair-poll.js";
import { call } from "./invoke-budget.js";
import {
  BROWSER_CODE_GONE,
  CODE_GONE,
  codeSay,
  LABEL_BUTTON,
  LABEL_PROMPT,
  NEEDS_ADDRESS,
  STALE,
  countdown,
  cutOffQuestion,
  deviceLine,
  isActive,
  labelDone,
  ABILITIES_TITLE,
  ABILITIES_HINT,
  batteryLine,
  abilityDone,
  CLIP_SENT,
  CLIP_COPIED,
  CLIP_FORGOTTEN,
  clipHeldLine,
  problemWords,
  removeQuestion,
  sessionLine,
  sharedSignedLine,
  sharedView,
  signedLine,
  wordsLine,
} from "./devices-words.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const $ = (id) => document.getElementById(id);

const el = {
  section: $("devices"),
  state: $("dv-state"),
  body: $("dv-body"),
  addressRow: $("dv-address-row"),
  address: $("dv-address"),
  addressKnown: $("dv-address-known"),
  addressShown: $("dv-address-shown"),
  addressProblem: $("dv-address-problem"),
  addressChange: $("dv-address-change"),
  pair: $("dv-pair"),
  browser: $("dv-browser"),
  codeSay: $("dv-code-say"),
  pairStatus: $("dv-pair-status"),
  pairWhy: $("dv-pair-why"),
  panel: $("dv-panel"),
  codeBox: $("dv-code-box"),
  qr: $("dv-qr"),
  code: $("dv-code"),
  countdown: $("dv-countdown"),
  words: $("dv-words"),
  session: $("dv-session"),
  wrongTries: $("dv-wrong-tries"),
  cancel: $("dv-cancel"),
  close: $("dv-close"),
  list: $("dv-list"),
  status: $("dv-status"),
  clean: $("dv-clean"),
  cleanStatus: $("dv-clean-status"),
  cleanPanel: $("dv-clean-panel"),
  cleanWords: $("dv-clean-words"),
  cleanList: $("dv-clean-list"),
  cleanApply: $("dv-clean-apply"),
  cleanCancel: $("dv-clean-cancel"),
  sharedLine: $("dv-shared-line"),
  sharedSigned: $("dv-shared-signed"),
  retire: $("dv-retire"),
  bringBack: $("dv-bring-back"),
  sharedStatus: $("dv-shared-status"),
  oldKeySlot: $("dv-old-key-slot"),
  clipSend: $("dv-clip-send"),
  clipStatus: $("dv-clip-status"),
  clipHeld: $("dv-clip-held"),
  clipHeldWords: $("dv-clip-held-words"),
  clipText: $("dv-clip-text"),
  clipCopy: $("dv-clip-copy"),
  cutOff: $("dv-cut-off"),
  clipShow: $("dv-clip-show"),
  clipClear: $("dv-clip-clear"),
};

let view = null; // the last GET /api/devices answer
let address = { value: "", editing: true };
let busy = false;
let pollTimer = null;
let tickTimer = null;
let codeShownAt = 0; // when the code went on screen - see pairWaitMs
let secondsLeft = 0;
let showingCode = false;

function live() {
  return linkWords(currentLink()).canAct;
}

function node(tag, className, text) {
  const n = document.createElement(tag);
  if (className) n.className = className;
  if (text !== undefined) n.textContent = text;
  return n;
}

function say(target, text, tone) {
  if (!target) return;
  target.textContent = text || "";
  if (tone) target.dataset.tone = tone;
  else delete target.dataset.tone;
}

/* ── The old "Show the token for my phone" (design 7.1) ─────────────── */

// Where the Connection card's reveal lives until this page knows pairing is
// there. Moved (never copied - settings.js keeps its own listeners on the
// same elements) into the shared-key row while the old key still works for
// other devices, and hidden once it is retired. A PC without pairing keeps
// it where it always was.
const oldKey = {
  field: $("pairing"),
  home: null,
  label: null,
  button: $("reveal-token"),
  hide: $("hide-token"),
  labelWords: null,
  buttonWords: null,
};
if (oldKey.field) {
  oldKey.home = { parent: oldKey.field.parentNode, next: oldKey.field.nextSibling };
  oldKey.label = oldKey.field.querySelector(".label");
  oldKey.labelWords = oldKey.label ? oldKey.label.textContent : "";
  oldKey.buttonWords = oldKey.button ? oldKey.button.textContent : "";
}

function placeOldKey(where) {
  if (!oldKey.field) return;
  if (where === "home") {
    if (oldKey.field.parentNode !== oldKey.home.parent) {
      oldKey.home.parent.insertBefore(oldKey.field, oldKey.home.next);
    }
    oldKey.field.hidden = false;
    if (oldKey.label) oldKey.label.textContent = oldKey.labelWords;
    if (oldKey.button) oldKey.button.textContent = oldKey.buttonWords;
    return;
  }
  if (el.oldKeySlot && oldKey.field.parentNode !== el.oldKeySlot) {
    el.oldKeySlot.append(oldKey.field);
  }
  if (oldKey.label) oldKey.label.textContent = "The old shared key";
  if (oldKey.button) {
    oldKey.button.textContent = "Show the old shared key (not needed with QR pairing)";
  }
  if (where === "hidden") {
    // Put away a key that is on screen before hiding the row it is in.
    if (oldKey.hide && oldKey.button && oldKey.button.hidden) oldKey.hide.click();
    oldKey.field.hidden = true;
  } else {
    oldKey.field.hidden = false;
  }
}

/* ── The device list ─────────────────────────────────────────────────── */

/** Only when the backend says it has signed approvals (older: nothing extra). */
function signedOn() {
  return Boolean(view && view.signed_approvals === true);
}

function deviceRow(d) {
  const li = node("li", "sc-gpu dv-device");
  li.dataset.id = d.id;
  // The owner's label when he gave one, else the name the phone sent at
  // pairing. `shown` comes off the PC (jarvis_devices.row_shown), so the list
  // here and the list on the phone can never word one device differently.
  const name = node("span", "sc-gpu-name", d.shown || d.name || d.id);
  if (d.this_device) name.append(node("span", "hint", " (this app)"));
  li.append(name, node("span", "sc-gpu-role", deviceLine(d)));
  if (d.label && d.name && d.name !== d.label) {
    // The device's own name stays reachable, so the owner can see what he is
    // going back to by clearing the label. Never a key, and never on a row
    // whose label IS the name it sent (there it would say the same thing
    // twice).
    const source = node("span", "sc-gpu-role dv-source", `The phone calls itself ${d.name}.`);
    li.dataset.dvSource = d.name;
    li.append(source);
  }
  const power = batteryLine(d.battery, Math.floor(Date.now() / 1000));
  if (power) {
    const line = node("span", "sc-gpu-role dv-battery", power);
    line.dataset.battery = String(d.battery.percent);
    li.append(line);
  }
  const signed = signedLine(d, signedOn());
  if (signed) {
    const line = node("span", "sc-gpu-role dv-signed", signed);
    line.dataset.approvalKey = String(d.approval_key === true ? "on" : d.approval_key === "waiting" ? "waiting" : "off");
    li.append(line);
  }
  if (d.removable && Array.isArray(d.abilities) && d.abilities.length) {
    // The per-phone abilities page (2026-12-11): one switch per thing a phone
    // may do, ON until the owner turns it off. Immediate, no card (everything
    // starts on, and only this PC can change it), never held on a stale link.
    const box = node("div", "dv-abilities");
    box.append(node("span", "sc-gpu-role dv-abilities-title", ABILITIES_TITLE));
    for (const a of d.abilities) {
      const line = node("label", "dv-ability");
      const check = node("input");
      check.type = "checkbox";
      check.checked = a.on === true;
      check.disabled = busy || !(view && view.can_set_abilities === true);
      check.dataset.ability = a.id;
      check.addEventListener("change", () => setAbility(d, a.id, check.checked));
      line.append(check, node("span", "", ` ${a.what}`));
      box.append(line);
    }
    box.append(node("span", "hint dv-abilities-hint", ABILITIES_HINT));
    li.append(box);
  }
  if (d.removable) {
    const row = node("div", "row");
    // "Name this device…" (docs/MULTI-DEVICE-DESIGN.md, the first slice):
    // the name the owner types, beside the key. No card - it grants nothing
    // and revokes nothing - and it is never held on a stale link, exactly
    // like Remove beside it. A device's own key never appears here.
    const label = node("button", "btn ghost small dv-label", LABEL_BUTTON);
    label.type = "button";
    label.disabled = busy;
    label.title = d.label ? `Currently called ${d.label}` : "";
    label.addEventListener("click", () => labelDevice(d));
    const remove = node("button", "btn small dv-remove", "Remove…");
    remove.type = "button";
    remove.disabled = busy;
    remove.addEventListener("click", () => removeDevice(d));
    row.append(label, remove);
    li.append(row);
  }
  return li;
}

/** The freshest row for `id` off the PC's own list, or `d` itself. A row is
 * rebuilt from `GET /api/devices` after every change, so this is what the
 * owner is looking at right now - and reading the label from the CURRENT list
 * (never from the row that was on screen when the button was built) is what
 * keeps "press OK without changing anything" from sending a second rename. */
function freshRow(d) {
  const rows = view && Array.isArray(view.devices) ? view.devices : [];
  return rows.find((r) => r && r.id === d.id) || d;
}

function paint() {
  if (!el.section) return;
  if (!view || view.available === false) {
    say(el.state, (view && view.why) || "Asking Atlas…");
    el.state.hidden = false;
    el.body.hidden = true;
    placeOldKey("home");
    return;
  }
  el.state.hidden = true;
  el.body.hidden = false;

  // Pairing: available, and the link is live (rule 4 - it ends in a card).
  const pairing = view.pairing || {};
  const why = pairing.available === false
    ? (pairing.why_not || "Pairing is not possible on this PC right now.")
    : "";
  el.pair.disabled = busy || Boolean(why) || !live() || showingCode;
  // "Sign in a browser" shows only when the PC knows it, and can be switched
  // off there ("Ways a new key may be made").
  const scan = view.mint ? view.mint.scan : undefined;
  el.browser.hidden = typeof scan !== "boolean";
  el.browser.disabled = el.pair.disabled || scan !== true;
  el.browser.title = scan === false
    ? "Switched off under Ways a new key may be made, below." : "";
  el.pairWhy.textContent = why || (!live() ? STALE : "");
  el.pairWhy.hidden = !el.pairWhy.textContent;

  el.addressRow.hidden = !address.editing;
  el.addressKnown.hidden = address.editing;
  el.addressShown.textContent = address.value;
  el.addressProblem.textContent = addressProblem;
  el.addressProblem.hidden = !addressProblem;

  const devices = Array.isArray(view.devices) ? view.devices : [];
  el.list.replaceChildren(...devices.map(deviceRow));

  const shared = sharedView(view.shared);
  el.sharedLine.textContent = shared.line;
  const anySigned = devices.some((d) => d.approval_key === true);
  const sharedSigned = sharedSignedLine(view.shared, signedOn(), anySigned);
  el.sharedSigned.textContent = sharedSigned;
  el.sharedSigned.hidden = !sharedSigned;
  if (el.cutOff) el.cutOff.disabled = busy;
  el.retire.hidden = !shared.retire;
  el.retire.disabled = busy;
  el.bringBack.hidden = !shared.bringBack;
  el.bringBack.disabled = busy || !live();
  // The old reveal ("Show the old shared key") is hidden once the shared key
  // works from this PC only - retired by the owner, or (2026-10-05) kept here
  // because a device holds a key of its own. It can no longer pair anything.
  const sharedGone = Boolean(view.shared && (view.shared.retired || view.shared.first_pair_only));
  placeOldKey(sharedGone ? "hidden" : "moved");

  // The cleanup buttons: the dry run is a read, the confirm is an action that
  // ends in the PC's own card - so the confirm waits for a live link, exactly
  // like "Bring it back" does, and neither can be pressed during another
  // device action.
  if (el.clean) el.clean.disabled = busy;
  if (el.cleanCancel) el.cleanCancel.disabled = busy;
  if (el.cleanApply) el.cleanApply.disabled = busy || !live();
}

async function loadList() {
  if (!el.section || !IS_TAURI) return;
  try {
    view = await call("devices_list");
  } catch (error) {
    view = { available: false, why: problemWords(error) };
  }
  paint();
  // The key button (devices-mint.js) reads its `mint` part from THIS read, so
  // one devices event is still one devices_list call.
  window.dispatchEvent(new CustomEvent("atlas-devices-view", { detail: view }));

  loadClip();
}

/* ── Clipboard push (2026-12-12) ─────────────────────────────────────────
 * One button each way. Nothing here runs by itself: Send reads this PC's
 * clipboard (in Rust, so the text never passes through this page) only when
 * pressed, and what a phone sent waits until Copy is pressed. The held text
 * comes with the read but is put on screen only after "Show" is pressed. */
let clipShown = false;

async function loadClip() {
  if (!el.clipHeld || !IS_TAURI || !view || view.available === false) return;
  let held = null;
  try {
    held = await call("devices_clip", { action: "held" });
  } catch (_error) {
    held = null;
  }
  const line = clipHeldLine(held);
  el.clipHeld.hidden = !line;
  el.clipHeldWords.textContent = line;
  if (!line || !clipShown) {
    el.clipText.hidden = true;
    el.clipText.textContent = "";
    el.clipShow.textContent = "Show";
    if (!line) clipShown = false;
  } else {
    el.clipText.textContent = held.text || "";
    el.clipText.hidden = false;
  }
}

async function clipAction(action, done) {
  busy = true;
  say(el.clipStatus, "…");
  try {
    await call("devices_clip", { action }, "action");
    say(el.clipStatus, done, "ok");
  } catch (error) {
    say(el.clipStatus, problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await loadClip();
}

if (el.clipSend) {
  el.clipSend.addEventListener("click", () => clipAction("send", CLIP_SENT));
  el.clipCopy.addEventListener("click", () => clipAction("copy", CLIP_COPIED));
  el.clipClear.addEventListener("click", () => {
    clipShown = false;
    clipAction("clear_held", CLIP_FORGOTTEN);
  });
  el.clipShow.addEventListener("click", async () => {
    clipShown = !clipShown;
    el.clipShow.textContent = clipShown ? "Hide" : "Show";
    el.clipText.hidden = !clipShown;
    if (clipShown) await loadClip();
    else el.clipText.textContent = "";
  });
}

// Why Tailscale cannot carry the phone right now, in Rust's own sentence.
let addressProblem = "";

async function loadAddress() {
  if (!IS_TAURI) return;
  try {
    const out = await call("pair_phone_address");
    addressProblem = out && typeof out.note === "string" ? out.note : "";
    if (out && typeof out.address === "string" && out.address) {
      address = { value: out.address, editing: out.source !== "remembered" };
      el.address.value = out.address;
    }
  } catch {
    // Typed once instead.
  }
  paint();
}

async function removeDevice(d) {
  if (!window.confirm(removeQuestion(d.shown || d.name || d.id))) return;
  busy = true;
  say(el.status, "Removing…");
  paint();
  try {
    const out = await call("devices_remove", { id: d.id }, "action");
    say(el.status, `${(out && out.name) || d.name} was removed.`, "ok");
  } catch (error) {
    say(el.status, problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await loadList();
}

/** A lost or stolen phone: every paired phone removed and the old shared key
 * retired, in one step on the PC. Asks first, like Remove. */
async function cutOffPhone() {
  const rows = view && Array.isArray(view.devices) ? view.devices : [];
  const names = rows.filter((d) => d.kind === "phone").map((d) => d.shown || d.name || d.id);
  if (!window.confirm(cutOffQuestion(names))) return;
  busy = true;
  say(el.status, "Cutting off…");
  paint();
  try {
    const out = await call("devices_cut_off", {}, "action");
    say(el.status, (out && out.said) || "Cut off.", "ok");
  } catch (error) {
    say(el.status, problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await loadList();
}

/**
 * Naming a device (docs/MULTI-DEVICE-DESIGN.md, the first slice): the owner's
 * own name for a device he already paired, kept beside its key on the PC.
 *
 * Immediate, no approval card, and never held on a stale link - the same
 * treatment Remove gets, for the opposite reason: a label grants nothing and
 * revokes nothing, it only changes what the list on the PC and the phone call
 * that device. A device can never approve another device from here; the
 * pairing card that does stays PC-only with Windows Hello.
 *
 * The box starts at the name the device is called NOW, so pressing OK
 * unchanged changes nothing, and clearing it goes back to the name the device
 * gave itself at pairing. A label the PC refuses (empty is fine; too long or
 * the wrong characters is not) says so in the PC's own words, above.
 */
async function labelDevice(d) {
  const row = freshRow(d);
  const now = String(row.label || "");
  const typed = window.prompt(LABEL_PROMPT, now);
  if (typed === null) return;                       // Cancel: nothing sent
  const next = typed.trim();
  if (next === now) return;                         // unchanged: nothing sent
  busy = true;
  say(el.status, "Naming…");
  paint();
  try {
    const out = await call("devices_label", { id: d.id, label: next }, "action");
    say(el.status, labelDone((out && out.shown) || next || row.name || d.id), "ok");
  } catch (error) {
    say(el.status, problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await loadList();
}

/** One switch, one phone. The page re-reads the list afterwards, so what is on
 * screen is what the PC holds, never what the box last looked like. */
async function setAbility(d, ability, on) {
  busy = true;
  say(el.status, "Changing…");
  paint();
  try {
    const out = await call("devices_abilities", { id: d.id, ability, on }, "action");
    say(el.status, abilityDone(out && out.said), "ok");
  } catch (error) {
    say(el.status, problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await loadList();
}

async function retire() {
  const shared = sharedView(view && view.shared);
  if (shared.retireQuestion && !window.confirm(shared.retireQuestion)) return;
  busy = true;
  say(el.sharedStatus, "Retiring…");
  paint();
  try {
    await call("devices_shared", { retired: true }, "action");
    say(el.sharedStatus, "Retired. It now works on this PC only.", "ok");
  } catch (error) {
    say(el.sharedStatus, problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await loadList();
}

async function bringBack() {
  if (!live()) {
    say(el.sharedStatus, STALE, "bad");
    return;
  }
  busy = true;
  say(el.sharedStatus, "Asking…");
  paint();
  try {
    const out = await call("devices_shared", { retired: false }, "action");
    say(el.sharedStatus, out && out.waiting
      ? "Waiting for your approval on the card, with Windows Hello."
      : "Done.", "ok");
  } catch (error) {
    say(el.sharedStatus, problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await loadList();
}

/* ── Cleaning up duplicate/inactive devices (2026-11-21) ───────────────
 *
 * The owner's housekeeping ask, kept owner-first: pressing the button asks the
 * PC what it WOULD remove (`devices_cleanup {dryRun: true}` ->
 * `POST /api/devices/cleanup {"dry_run": true}`) and shows that answer here -
 * names and how long ago each was last seen. A device active in the last 30
 * days is a KEEP the PC makes, never a choice this page re-derives: the list it
 * draws is `would_remove` exactly, and `keep_active_30d` is said as the reason
 * nothing else is offered. Only the confirm applies it, and that press is held
 * on a live link because it ends in the PC's own `devices_cleanup` approval
 * card; the answer is either the card waiting (nothing has been removed yet) or
 * the removed/kept counts. This page never removes a device of its own accord,
 * never loops over `devices_remove`, and never prunes on a timer or on load.
 */

/** The last dry-run answer on screen, or null. */
let cleanupPlan = null;

/** One row of `would_remove`, in words. The PC sends `last_seen_days`; this page
 *  never re-derives the 30-day preservation itself (the PC's `keep_active_30d`
 *  is the decision, and the rows it offers are the whole "would remove" list). */
function cleanupRowWords(row) {
  const name = String((row && row.name) || (row && row.id) || "a device");
  const days = row && Number.isFinite(row.last_seen_days) ? row.last_seen_days : null;
  if (days === null) return `${name} - never seen`;
  if (days <= 0) return `${name} - last seen today`;
  return `${name} - last seen ${days} day${days === 1 ? "" : "s"} ago`;
}

function paintCleanupPlan(plan) {
  const rows = plan && Array.isArray(plan.would_remove) ? plan.would_remove : [];
  const total = plan && Number.isFinite(plan.total) ? plan.total : rows.length;
  const keep = plan && Number.isFinite(plan.keep_active_30d) ? plan.keep_active_30d : 0;
  if (el.cleanWords) {
    el.cleanWords.textContent = rows.length
      ? `${total} device${total === 1 ? "" : "s"} paired. ${keep} active in the last ` +
        `30 day${keep === 1 ? "" : "s"} ${keep === 1 ? "is" : "are"} kept. ` +
        `${rows.length} would be removed after you confirm - and the removal ` +
        `asks on a card first:`
      : `Nothing to clean up: ${total} device${total === 1 ? "" : "s"} paired, and ` +
        `every one has been active in the last 30 days.`;
  }
  if (el.cleanList) {
    el.cleanList.replaceChildren(...rows.map((row) => {
      const li = node("li", "sc-gpu dv-clean-row", cleanupRowWords(row));
      return li;
    }));
  }
  if (el.cleanApply) {
    el.cleanApply.hidden = rows.length === 0;
    el.cleanApply.textContent = rows.length
      ? `Remove ${rows.length} device${rows.length === 1 ? "" : "s"}…`
      : "Remove them…";
    el.cleanApply.disabled = busy || !live();
  }
  if (el.cleanPanel) el.cleanPanel.hidden = false;
}

function clearCleanupPlan() {
  cleanupPlan = null;
  if (el.cleanPanel) el.cleanPanel.hidden = true;
  if (el.cleanWords) el.cleanWords.textContent = "";
  if (el.cleanList) el.cleanList.replaceChildren();
  if (el.cleanApply) el.cleanApply.hidden = true;
}

/** The dry run: read-only, says exactly what the PC would do. */
async function cleanupDryRun() {
  if (busy) return;
  busy = true;
  say(el.cleanStatus, "Asking your PC what it would remove…");
  paint();
  try {
    const plan = await call("devices_cleanup", { dryRun: true });
    if (!plan || plan.ok === false) {
      say(el.cleanStatus, problemWords(plan || "The PC did not answer."), "bad");
      clearCleanupPlan();
    } else {
      cleanupPlan = plan;
      say(el.cleanStatus, "");
      paintCleanupPlan(plan);
    }
  } catch (error) {
    say(el.cleanStatus, problemWords(error), "bad");
    clearCleanupPlan();
  } finally {
    busy = false;
    paint();
  }
}

/** The PC's own words for a cleanup that did NOT happen (2026-11-21).
 *
 *  A card the owner denied, a card nobody answered and a refusal all answer
 *  `ok: false` with the reason in `error` - the card's own sentence, or the
 *  gate's. All three mean the same thing, and none of them is a success: the
 *  page says the card's words and never a "Removed ..." line. A refusal's
 *  `error` is the gate's bare reason (it does not say "nothing was removed"),
 *  so the page says that half itself rather than trust the PC's sentence to
 *  carry it. */
function cleanupRefusalWords(out) {
  const why = String((out && out.error) || "").trim();
  if (!why) return "Nothing was removed, and the PC did not say why.";
  if (/nothing (?:was|has been) removed/i.test(why)) return why;
  return `Nothing was removed. ${why}`;
}

/** The confirm: the only press that changes anything. The PC raises its own
 *  card, so the answer may be "waiting" - and then nothing has been removed.
 *  Any other `ok: false` answer is the card's refusal, never a success. */
async function cleanupApply() {
  const rows = cleanupPlan && Array.isArray(cleanupPlan.would_remove)
    ? cleanupPlan.would_remove : [];
  if (!cleanupPlan || rows.length === 0 || busy) return;
  if (!live()) {
    say(el.cleanStatus, STALE, "bad");
    return;
  }
  busy = true;
  say(el.cleanStatus,
    `Asking your PC to remove ${rows.length} device${rows.length === 1 ? "" : "s"}. ` +
    `It will ask on a card first; nothing is removed until you answer.`);
  paint();
  try {
    const out = await call("devices_cleanup", { dryRun: false }, "action");
    if (out && out.ok === false) {
      // The owner said no, nobody answered the card, or the gate refused it.
      // That is the card's answer, not a success: never green, and never a
      // made-up "Removed N".
      say(el.cleanStatus, cleanupRefusalWords(out), "bad");
    } else if (out && out.waiting) {
      say(el.cleanStatus,
        "Waiting for your approval on the card. Nothing has been removed yet.", "warn");
    } else {
      // The PC's own counts. A missing `removed` is "not reported" - never
      // `rows.length`, which would report rows the owner was only shown as a
      // plan as if they had gone.
      const removed = out && Number.isFinite(out.removed) ? out.removed : null;
      const kept = out && Number.isFinite(out.kept) ? out.kept : null;
      if (removed === null) {
        say(el.cleanStatus,
          "The cleanup finished, but the PC did not say how many devices were " +
          "removed.", "warn");
      } else {
        const still = kept === null ? "" : `; kept ${kept}`;
        say(el.cleanStatus,
          `Removed ${removed} device${removed === 1 ? "" : "s"}${still}.`, "ok");
      }
    }
    clearCleanupPlan();
  } catch (error) {
    say(el.cleanStatus, problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await loadList();
}

/* ── Pairing a phone ─────────────────────────────────────────────────── */

function stopTimers() {
  if (pollTimer) clearTimeout(pollTimer);
  if (tickTimer) clearInterval(tickTimer);
  pollTimer = null;
  tickTimer = null;
}

/** Takes the code and the QR picture off the page. */
function dropCode() {
  showingCode = false;
  el.qr.removeAttribute("src");
  el.code.textContent = "";
  el.countdown.textContent = "";
  el.codeBox.hidden = true;
}

function paintSession(s) {
  const state = (s && s.state) || "none";
  secondsLeft = typeof s.expires_in === "number" ? s.expires_in : secondsLeft;
  if (showingCode) el.countdown.textContent = countdown(secondsLeft);
  const words = wordsLine(s.words);
  el.words.textContent = words;
  el.words.hidden = !words || !isActive(state);
  const line = sessionLine(s);
  const gone = s.browser ? BROWSER_CODE_GONE : CODE_GONE;
  say(el.session, !showingCode && state === "waiting_for_phone" ? gone : line,
    state === "done" ? "ok" : (isActive(state) ? "" : (state === "none" ? "" : "bad")));
  const wrong = Array.isArray(s.wrong_tries_from) ? s.wrong_tries_from : [];
  el.wrongTries.textContent = wrong.length
    ? `Wrong tries came from: ${wrong.join(", ")}.`
    : "";
  el.wrongTries.hidden = !wrong.length;
  if (!isActive(state)) {
    stopTimers();
    dropCode();
    el.cancel.hidden = true;
    el.close.hidden = false;
    if (state === "done") loadList();
  } else {
    el.cancel.hidden = false;
    el.close.hidden = true;
  }
  paint();
}

async function poll() {
  try {
    const s = await call("pair_session");
    if (s && s.state === "none" && !showingCode && el.panel.hidden) return;
    el.panel.hidden = false;
    paintSession(s || { state: "none" });
  } catch (error) {
    // One missed read is not the end of the pairing; say so and keep going.
    say(el.session, problemWords(error), "bad");
  }
}

function startTimers() {
  stopTimers();
  codeShownAt = Date.now();
  armPoll();
  // The countdown under the code: 1 s while the code is on screen. It needs
  // no self-aligning tick, unlike the approval clocks - it is repainted by
  // the same second it counts, so it drifts by nothing a reader can see.
  tickTimer = setInterval(() => {
    if (!showingCode) return;
    secondsLeft = Math.max(0, secondsLeft - 1);
    el.countdown.textContent = countdown(secondsLeft);
  }, 1000);
}

/**
 * One read of the pairing state, then the next one at the wait
 * [`pairWaitMs`] asks for (2026-10-08 cohesion audit, finding 1). `setTimeout`
 * rather than a flat 2 s `setInterval`, so the wait can follow the session -
 * 2 s while the phone is still likely to be pointed at the code, 15 s after
 * that, which is the cadence `brain.js` polls its own panels at.
 *
 * The DEVICE LIST is not polled at all: it is re-read by the `devices` event
 * below (`loadList()` on every `devices` frame), which is the freshness this
 * page actually needs. This timer only carries the pairing panel, where the
 * phone's four words arrive with the PC's approval card.
 */
function armPoll() {
  pollTimer = setTimeout(runPoll, pairWaitMs(codeShownAt, Date.now()));
}

function runPoll() {
  pollTimer = null;
  poll().finally(armPoll);
}

async function pairPhone(browser) {
  const typed = address.editing ? el.address.value.trim() : address.value;
  if (!typed) {
    say(el.pairStatus, NEEDS_ADDRESS, "bad");
    el.address.focus();
    return;
  }
  if (!live()) {
    say(el.pairStatus, STALE, "bad");
    return;
  }
  busy = true;
  say(el.pairStatus, "Asking your PC for a code…");
  paint();
  try {
    const out = await call("pair_start",
      browser ? { address: typed, browser: true } : { address: typed }, "action");
    address = { value: typed, editing: false };
    say(el.pairStatus, "");
    el.qr.src = out.qr_svg;
    el.qr.alt = browser
      ? "The sign-in code. Scan it with the camera of the iPad or other device."
      : "The pairing code. Scan it with the Atlas app on your phone.";
    el.codeSay.textContent = codeSay(browser, out.page);
    el.code.textContent = out.code;
    secondsLeft = out.expires_in;
    showingCode = true;
    el.codeBox.hidden = false;
    el.countdown.textContent = countdown(secondsLeft);
    el.panel.hidden = false;
    paintSession({ state: "waiting_for_phone", browser, expires_in: out.expires_in,
                   tries_left: out.tries_left });
    startTimers();
  } catch (error) {
    say(el.pairStatus, problemWords(error), "bad");
  } finally {
    busy = false;
    paint();
  }
}

async function cancelPairing() {
  stopTimers();
  dropCode();
  el.panel.hidden = true;
  el.words.textContent = "";
  say(el.session, "");
  try {
    await call("pair_cancel", {}, "action");
    say(el.pairStatus, "Cancelled.");
  } catch (error) {
    say(el.pairStatus, problemWords(error), "bad");
  }
  paint();
}

function closePanel() {
  stopTimers();
  dropCode();
  el.panel.hidden = true;
  el.words.textContent = "";
  say(el.session, "");
  paint();
}

if (el.section) {
  if (!IS_TAURI) {
    say(el.state, "Open this in Atlas Desktop to pair a phone.");
  } else {
    el.pair.addEventListener("click", () => pairPhone(false));
    el.browser.addEventListener("click", () => pairPhone(true));
    el.cancel.addEventListener("click", cancelPairing);
    el.close.addEventListener("click", closePanel);
    el.retire.addEventListener("click", retire);
    if (el.cutOff) el.cutOff.addEventListener("click", cutOffPhone);
    el.bringBack.addEventListener("click", bringBack);
    // "Clean up duplicate/inactive devices": dry run first, then the confirm.
    // Nothing here runs on load, on a timer or on an event - it is the owner's
    // press, once, and the PC's own card still has the last word.
    if (el.clean) el.clean.addEventListener("click", cleanupDryRun);
    if (el.cleanCancel) {
      el.cleanCancel.addEventListener("click", () => {
        clearCleanupPlan();
        say(el.cleanStatus, "");
      });
    }
    if (el.cleanApply) el.cleanApply.addEventListener("click", cleanupApply);
    el.addressChange.addEventListener("click", () => {
      address = { ...address, editing: true };
      el.address.value = address.value;
      paint();
      el.address.focus();
    });
    loadList().then(async () => {
      if (!view || view.available === false) return;
      await loadAddress();
      // A pairing already open (this window was reloaded): its state and
      // words are shown, but never its code again.
      const s = await call("pair_session").catch(() => null);
      if (s && isActive(s.state)) {
        el.panel.hidden = false;
        paintSession(s);
        startTimers();
      }
    });
    onLink(() => paint());
    // The other app removed or paired a device: re-read the list.
    onEvent((frame) => {
      if (frame && frame.kind === "devices") loadList();
    });
  }
}
