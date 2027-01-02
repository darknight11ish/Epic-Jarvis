/**
 * Settings -> "Backups" (the owner's decision of 2026-09-27, CLAUDE.md:
 * "one locked backup file into a folder the owner picks ... locked with a
 * recovery code only the owner has (shown once) ... Atlas keeps only the
 * last few"; backend jarvis_backup.py, backup.patch; JARVIS-API.md section
 * 44).
 *
 * Rust commands (src-tauri/src/backup.rs), Settings only:
 *  - get_backup: GET /api/backup - the folder, a waiting card, the last
 *    backup and the last restore's outcome. A read.
 *  - set_backup_folder: the Windows folder picker (the same one "Folders
 *    Atlas may look in" uses), then ONE approval card on the PC. Held on
 *    a stale link.
 *  - backup_now: no card - the folder was already approved. Returns a
 *    fresh recovery code, shown here ONCE and never asked for again.
 *  - finish_phone_backup(code): "Write it" under the block a PHONE-started
 *    run puts here (2026-10-24). This is the FALLBACK: the phone's own
 *    finish press writes the file now, and this exists for a run the phone
 *    left waiting. Same existing commit route, no new route, and no card for
 *    the same reason as "Back up now": the write is the owner's own click,
 *    code in hand.
 *  - set_backup_stories(on): "also back up my story folders" (2026-12-27).
 *    On is ONE approval card and is held on a stale link; off is instant.
 *  - restore_stories(name, code): unpacks that backup's story copy into a NEW
 *    folder. No card: it changes nothing that is already there.
 *  - One recovery code, daily backups and extra places (2026-12-29, backend
 *    jarvis_backup_auto.py; the view's `one_code`, missing on an older PC, and
 *    then none of it is drawn). new_backup_code() shows a code once and
 *    confirm_backup_code(code, replacing) takes it typed back; replacing one is
 *    a card. set_backup_auto(on) and set_backup_place(place, path): ONE card,
 *    held on a stale link. Off, clear_backup_place(place),
 *    hide_backup_option(what, hide), set_backup_before_update(on) and
 *    keep_backup(name, on) are instant.
 *  - list_backups: the files in the folder, newest first. A read.
 *  - preview_restore(name, code): decrypts to show counts and a date -
 *    never content. Changes nothing.
 *  - check_backup_code(code) opens the newest backup to prove the code works,
 *    and accept_backup_shrink() lets old copies go again after data vanished
 *    (both 2026-12-30). accept_backup_loss(what) does the same for what has
 *    no key left or is damaged, naming only what the page showed (2027-01-01).
 *  - restore_backup(name, code, program, permissions): ONE approval card that always needs
 *    Windows Hello. Its answer may carry a SECOND one-time recovery code -
 *    for the safety backup Atlas makes of the current state first, so
 *    the restore itself can be undone.
 *
 * The recovery code is never sent anywhere by this page, never written to
 * this app's own storage, and disappears from the screen once this panel
 * is left - Atlas does not keep a second copy either.
 *
 * @module backup-settings
 */

import { onLink, onQueue, currentLink, linkWords } from "./jarvis-link.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const $ = (id) => document.getElementById(id);

const DETAIL = "Press Back up now to write one encrypted backup to a folder you pick, with " +
  "its own recovery code, shown once. Keeps the newest 5. Weekly snapshots go " +
  "there too, locked with a key kept on this PC.";
/** The same card once ONE code is set up: no code per backup, and the newest
 * five copies are kept. The weekly snapshots are a separate job with their own key. */
const DETAIL_ONE = (newest) => "Every backup is locked, and your one recovery code opens it. " +
  `Atlas keeps the newest ${newest} copies, and any you choose to keep. ` +
  "If story folders are backed up, their locked copy goes to the extra places too. " +
  "Weekly snapshots go to the main folder too, locked with a key kept on this PC.";
const SETUP_WARN = "Write this down or save it somewhere safe, then type it back within 15 " +
  "minutes. It opens every backup made from now on. Atlas will not show it again and cannot " +
  "recover it. Nothing is set until you type it back.";
const SETUP_REPLACING = " Backups made before still need the code they were made with.";
const OLD_AFTER_S = 3 * 24 * 3600;
/** The extras, in the order they are drawn. `idle` says what each one is for. */
const EXTRAS = [
  { id: "cloud", label: "Cloud folder", choose: "Choose a folder…",
    idle: "Off. Pick a folder that OneDrive, NordLocker or a similar program uploads." },
  { id: "usb", label: "USB drive", choose: "Choose the drive…",
    idle: "Off. A copy you can unplug and put away." },
  { id: "second_pc", label: "Second PC", choose: "Use this folder",
    idle: "Off. A shared folder on your other PC, over Tailscale or Meshnet." },
  { id: "before_update", label: "Before every update", choose: "Turn on",
    idle: "Off. A backup just before Atlas updates, so you can go back." },
];
/** The folder the picker cannot accept, in the owner's words. The words
 * themselves come from Rust (backup.rs destination_problem), because that is
 * where the rule is checked - this only decides how they are shown. */
const REFUSED_TITLE = "That folder cannot be used for backups.";
const ASKING_ABOUT_DRIVE = "Back up into this folder?";
const LOST_CODE_WARN = "Write this down or save it somewhere safe now. Atlas will not " +
  "show it again, and cannot recover it. If it is lost, this backup can never be " +
  "opened again - there is no other way in.";
/** Said next to every code (setup/recovery audit 2026-09-27): each backup is
 * locked with its OWN code (jarvis_backup.backup_now makes a fresh one every
 * time), which nothing else on this panel said - one code per backup is not
 * what "a recovery code" suggests to someone who has not read the design. */
const WHICH_BACKUP = (at) => "This code opens only the backup made " +
  (at ? `${when(at)}` : "just now") + ". It is not your everyday recovery code, so write " +
  "the date down next to it.";
const NO_FOLDER_WHY = "Choose a folder before backing up.";
const STALE = "The connection to Atlas is catching up, so nothing can be sent until it does.";
/** The block a run the PHONE started puts here (2026-10-24). The deadline is
 * the backend's own `expires_at`, so the owner knows how long the code has;
 * and it says plainly that NOTHING has been written yet - the same line the
 * phone draws before its own finish press, so the two screens agree. */
const PHONE_WAITING = (until) => "It waits until " + (until || "it expires") +
  ". Nothing has been written yet - the file appears when you press Write it. " +
  "The code your phone showed is the only thing that opens it.";
const PHONE_NO_CODE = "Type the recovery code your phone showed first.";
const MISSING = "Your PC's Atlas cannot make backups yet - run apply-patches.ps1 on this PC.";

/** Never trusts the bridge's raw answer blindly (the same defence
 * folders.js's readFolders uses): a missing, malformed or unavailable
 * answer becomes one honest shape, never a thrown error. */
function readBackup(answer) {
  if (!answer || typeof answer !== "object" || answer.available === false) {
    const why = answer && typeof answer.why === "string" && answer.why.trim()
      ? answer.why.trim() : MISSING;
    return { available: false, why };
  }
  return answer;
}

const el = {
  section: $("backup"),
  detail: $("bk-detail"),
  state: $("bk-state"),
  body: $("bk-body"),
  folder: $("bk-folder"),
  chooseFolder: $("bk-choose-folder"),
  folderWhy: $("bk-folder-why"),
  now: $("bk-now"),
  last: $("bk-last"),
  warn: $("bk-warn"),
  notInside: $("bk-not-inside"),
  card: $("bk-card"),
  autoRow: $("bk-auto-row"),
  autoLine: $("bk-auto-line"),
  auto: $("bk-auto"),
  oneRow: $("bk-one-row"),
  oneLine: $("bk-one-line"),
  one: $("bk-one"),
  setup: $("bk-setup"),
  setupWarn: $("bk-setup-warn"),
  setupCode: $("bk-setup-code"),
  setupCopy: $("bk-setup-copy"),
  setupTyped: $("bk-setup-typed"),
  setupConfirm: $("bk-setup-confirm"),
  setupCancel: $("bk-setup-cancel"),
  extras: $("bk-extras"),
  hiddenRow: $("bk-hidden-row"),
  hiddenLine: $("bk-hidden-line"),
  showHidden: $("bk-show-hidden"),
  oldCodes: $("bk-old-codes"),
  programRow: $("bk-program-row"),
  program: $("bk-program"),
  permissionsRow: $("bk-permissions-row"),
  permissions: $("bk-permissions"),
  shrunkRow: $("bk-shrunk-row"),
  shrunk: $("bk-shrunk"),
  shrunkLine: $("bk-shrunk-line"),
  lostRow: $("bk-lost-row"),
  lost: $("bk-lost"),
  lostLine: $("bk-lost-line"),
  checkRow: $("bk-check-row"),
  checkLine: $("bk-check-line"),
  checkCode: $("bk-check-code"),
  check: $("bk-check"),
  checkHide: $("bk-check-hide"),
  stories: $("bk-stories"),
  storiesLine: $("bk-stories-line"),
  phone: $("bk-phone"),
  phoneWhen: $("bk-phone-when"),
  phoneCode: $("bk-phone-code"),
  phoneWrite: $("bk-phone-write"),
  codeBox: $("bk-code-box"),
  codeTitle: $("bk-code-title"),
  codeWarn: $("bk-code-warn"),
  code: $("bk-code"),
  codeCopy: $("bk-code-copy"),
  codeDone: $("bk-code-done"),
  empty: $("bk-empty"),
  list: $("bk-list"),
  eraseLimit: $("bk-erase-limit"),
  deleteOlder: $("bk-delete-older"),
  status: $("bk-status"),
};

let view = null;
let backups = [];
let busy = false;
/** Whether the code on screen would replace one that is already set. */
let replacing = false;
/** What is typed for the second PC, kept across a repaint of its row. */
let shareTyped = "";

function node(tag, className, text) {
  const n = document.createElement(tag);
  if (className) n.className = className;
  if (text !== undefined) n.textContent = text;
  return n;
}

function live() {
  return linkWords(currentLink()).canAct;
}

/** An error in words, never a bridge error or JSON. */
function problemWords(error) {
  const said = String((error && error.message) || error || "").trim();
  if (!said || /[{}<>]|::|not allowed|undefined|null/i.test(said) || said.length > 400) {
    return "Could not ask Atlas. Try again in a moment, or restart Atlas Desktop.";
  }
  return said;
}

function say(text, tone) {
  if (!el.status) return;
  el.status.textContent = text;
  if (tone) el.status.dataset.tone = tone;
  else delete el.status.dataset.tone;
}

function ago(seconds) {
  const secs = Math.max(0, Math.floor(Date.now() / 1000 - seconds));
  if (secs < 90) return "just now";
  const mins = Math.floor(secs / 60);
  if (mins < 90) return `${mins} minute${mins === 1 ? "" : "s"} ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 36) return `${hours} hour${hours === 1 ? "" : "s"} ago`;
  const days = Math.floor(hours / 24);
  return `${days} day${days === 1 ? "" : "s"} ago`;
}

function when(seconds) {
  try {
    return new Date(seconds * 1000).toLocaleString();
  } catch {
    return "";
  }
}

/** Shows a recovery code once, with the standard warning and which backup
 * it opens. Cleared only by leaving the panel (reload) or pressing "I've
 * saved it" - never re-shown. */
function showCode(title, code, at) {
  el.codeTitle.textContent = title;
  el.codeWarn.textContent = `${LOST_CODE_WARN} ${WHICH_BACKUP(at)}`;
  el.code.textContent = code;
  el.codeBox.hidden = false;
}

function hideCode() {
  el.codeBox.hidden = true;
  el.code.textContent = "";
}

// No run recorded (a reinstall, or backups copied in) is not "no backup":
// the list below is newest first, so say what is in it.
function keptWords(kept) {
  return kept.length
    ? `Newest kept backup: ${ago(kept[0].at)} (${when(kept[0].at)}).`
    : "No backup has been made yet.";
}

/** The one line beside the Story folders button. */
function storiesLine(info) {
  if (info.waiting) return "Waiting for your approval on the PC.";
  const size = info.desk
    ? `${info.files} file${info.files === 1 ? "" : "s"}, ${info.words}`
    : "no Story desk folder yet";
  return info.on
    ? `Backed up in a second locked file (${size}), kept for the newest ${info.keep} backups.`
    : `Not backed up (${size}).`;
}

function paintStories() {
  if (!el.stories) return;
  const info = view.stories;
  el.stories.closest(".row").hidden = !info;
  if (!info) return;
  el.storiesLine.textContent = storiesLine(info);
  el.stories.textContent = info.on ? "Stop backing them up" : "Also back them up";
  el.stories.disabled = busy || Boolean(info.waiting);
}

/** Whatever needs saying first, or "". The PC's own warning wins; this adds the
 * plain "too old" one, which the PC only says while daily backups are on. */
function warningWords(one, last) {
  if (!one || one.lost_warning || one.shrunk_warning) return ""; // said beside its own button
  if (one.warning) return String(one.warning);
  const good = Math.max(Number(one.last_ok_at) || 0, last && last.ok ? Number(last.at) || 0 : 0);
  return good && Date.now() / 1000 - good > OLD_AFTER_S
    ? "Your last backup is more than 3 days old." : "";
}

/** " Checked 2 hours ago..." when a later look found nothing new to save. */
function checkedWords(one, last) {
  const ok = Number(one && one.last_ok_at) || 0;
  return ok && last && last.ok && ok > last.at + 60
    ? ` Checked ${ago(ok)}: nothing had changed.` : "";
}

/** A card waiting, or one just answered with anything but yes. */
function cardWords(one) {
  if (!one) return "";
  if (one.card_waiting) return `Waiting for your approval on the PC: ${one.card_waiting}.`;
  const last = one.last_card;
  if (!last || last.outcome === "approved") return "";
  if (last.at && Date.now() / 1000 - last.at > 600) return "";
  const how = { denied: "you said no", timed_out: "the card ran out of time" }[last.outcome]
    || "the approval did not go through";
  return `Nothing changed for "${last.what}": ${how}.`;
}

/** The one line beside an extra. */
function extraLine(extra, one) {
  if (extra.id === "before_update") {
    if (one.before_update) return "On. If that backup fails, Atlas does not update.";
    return one.one_code ? extra.idle : `${extra.idle} Set up your recovery code first.`;
  }
  const place = (one.places || {})[extra.id] || {};
  if (!place.set) return extra.idle;
  const where = place.path ? `Copied to ${place.path}.` : "On.";
  if (place.status === "ok") {
    return place.stories === false
      ? `${where} The last copy worked. Story recordings are not included: choose the folder again to include them.`
      : `${where} The last copy worked.`;
  }
  if (extra.id === "usb" && place.status === "not there right now") {
    return `${where} Not plugged in right now. Atlas copies when it is back.`;
  }
  return place.status ? `${where} The last copy did not work: ${place.status}.`
    : `${where} Nothing copied yet.`;
}

function extraOn(extra, one) {
  return extra.id === "before_update" ? Boolean(one.before_update)
    : Boolean(((one.places || {})[extra.id] || {}).set);
}

function extraRow(extra, one) {
  const on = extraOn(extra, one);
  const row = node("div", "row");
  row.dataset.extra = extra.id;
  row.append(node("span", "label", extra.label), node("span", "sc-line", extraLine(extra, one)));
  if (extra.id === "second_pc" && !on) {
    const input = document.createElement("input");
    input.type = "text";
    input.placeholder = "\\\\my-pc.tail1234.ts.net\\backups";
    input.autocomplete = "off";
    input.spellcheck = false;
    input.value = shareTyped;
    input.setAttribute("aria-label", "The other PC's shared folder");
    input.addEventListener("input", () => { shareTyped = input.value; });
    row.append(input);
  }
  const main = node("button", "btn small",
    on ? (extra.id === "before_update" ? "Turn off" : "Stop copying") : extra.choose);
  main.type = "button";
  // Stopping never waits; adding one does, for the one card there can be.
  main.disabled = busy || (!on && (extra.id === "before_update"
    ? !one.one_code : Boolean(one.card_waiting)));
  main.addEventListener("click", () => pressExtra(extra, on));
  const hide = node("button", "btn small", "Don't show me this");
  hide.type = "button";
  hide.disabled = busy;
  hide.setAttribute("aria-label", `Don't show me this: ${extra.label}`);
  hide.addEventListener("click", () => hideExtra(extra, on));
  row.append(main, hide);
  return row;
}

/** Everything the 2026-12-29 backend added. An older PC has no `one_code`. */
function paintOne(lastBackup) {
  const one = view.one_code || null;
  const code = Boolean(one && one.one_code);
  el.autoRow.hidden = el.oneRow.hidden = el.extras.hidden = !one;
  el.programRow.hidden = !one || backups.length === 0;
  el.permissionsRow.hidden = el.programRow.hidden;
  el.notInside.textContent = String((view && view.not_inside) || "");
  el.notInside.hidden = !el.notInside.textContent;
  // Each button sits under its own message, also when both are there.
  el.shrunkRow.hidden = !(one && one.data_shrunk);
  el.shrunkLine.textContent = String((one && one.shrunk_warning) || "");
  el.shrunkLine.hidden = !el.shrunkLine.textContent;
  el.lostRow.hidden = !(one && one.lost_warning);
  el.lostLine.textContent = String((one && one.lost_warning) || "");
  el.shrunk.disabled = el.lost.disabled = busy;
  const hiddenCheck = Boolean(one && (one.hidden || []).includes("code_check"));
  el.checkRow.hidden = !code || hiddenCheck;
  el.checkLine.textContent = one && one.code_check_due
    ? "It has been three months. Type your code to check a backup opens."
    : "Every three months, type your code to check a backup opens.";
  el.check.disabled = el.checkHide.disabled = busy;
  el.oldCodes.hidden = !code || backups.length === 0;
  el.detail.textContent = code ? DETAIL_ONE(one.keep_newest || 5) : DETAIL;
  el.warn.textContent = warningWords(one, lastBackup);
  el.warn.hidden = !el.warn.textContent;
  el.card.textContent = cardWords(one);
  el.card.hidden = !el.card.textContent;
  const hidden = one && Array.isArray(one.hidden)
    ? [...EXTRAS, { id: "code_check", label: "Check my code" }]
      .filter((x) => one.hidden.includes(x.id)) : [];
  el.hiddenRow.hidden = hidden.length === 0;
  if (!one) return;
  el.autoLine.textContent = one.auto
    ? "On. Once a day, only if something changed."
    : (!code ? "Off. Set up your recovery code first."
      : (!view.folder ? "Off. Choose a folder first."
        : "Off. Atlas asks you once, then backs up once a day if something changed."));
  el.auto.textContent = one.auto ? "Turn off" : "Turn on";
  el.auto.disabled = busy || (!one.auto && (!code || !view.folder || Boolean(one.card_waiting)));
  el.oneLine.textContent = code ? "Set. One code opens every new backup."
    : "Not set. Set one up once, and it opens every new backup.";
  el.one.textContent = code ? "Replace the code" : "Set up a code";
  el.one.disabled = busy || Boolean(one.card_waiting);
  el.setupConfirm.disabled = busy;
  // Drawn again only when a press is not in the middle of being typed: the
  // second PC's box would lose the cursor on every approval-queue update.
  const typing = el.extras.contains(document.activeElement)
    && document.activeElement.tagName === "INPUT";
  if (!typing || busy) {
    el.extras.replaceChildren(...EXTRAS.filter((x) => !hidden.includes(x))
      .map((x) => extraRow(x, one)));
  }
  el.hiddenLine.textContent = `Hidden: ${hidden.map((x) => x.label.toLowerCase()).join(", ")}.`;
  el.showHidden.disabled = busy;
}

function restoreRow(b) {
  const li = node("li", "sc-gpu");
  li.append(node("span", "sc-gpu-name", when(b.at)));
  li.append(node("span", "sc-gpu-role", `${(b.size / 1024).toFixed(0)} KB`));
  const codeInput = document.createElement("input");
  codeInput.type = "text";
  codeInput.placeholder = "Recovery code";
  codeInput.autocomplete = "off";
  codeInput.spellcheck = false;
  const preview = node("button", "btn small", "Preview…");
  preview.type = "button";
  const restore = node("button", "btn small", "Restore…");
  restore.type = "button";
  const out = node("p", "note", "");
  const getStories = node("button", "btn small", "Get stories back");
  getStories.type = "button";
  getStories.hidden = true;
  getStories.addEventListener("click", () => doGetStories(b.name, codeInput.value, out));
  preview.addEventListener("click",
    () => doPreview(b.name, codeInput.value, out, getStories));
  restore.addEventListener("click", () => doRestore(b.name, codeInput.value, out));
  const row = node("div", "row");
  row.append(codeInput, preview, restore, getStories);
  const one = view.one_code;
  if (one && one.one_code) {
    const kept = Array.isArray(one.kept) && one.kept.includes(b.name);
    if (kept) li.append(node("span", "sc-gpu-role", "Kept until you say otherwise"));
    const keep = node("button", "btn small", kept ? "Stop keeping" : "Keep this one");
    keep.type = "button";
    keep.disabled = busy;
    keep.addEventListener("click", () => act("keep_backup", { name: b.name, on: !kept }));
    row.append(keep);
  }
  li.append(row, out);
  return li;
}

function paint() {
  if (!el.section || !view) return;
  if (!view.available) {
    el.state.textContent = view.why;
    el.state.hidden = false;
    el.body.hidden = true;
    return;
  }
  el.state.hidden = true;
  el.body.hidden = false;
  el.folder.textContent = view.folder || "Not set";
  el.chooseFolder.disabled = busy;
  const pendingFolder = view.pending_folder_card;
  el.folderWhy.textContent = pendingFolder
    ? "Waiting for your approval on the PC."
    : (!view.folder ? NO_FOLDER_WHY : "");
  el.folderWhy.hidden = !el.folderWhy.textContent;
  el.now.disabled = busy || !view.folder;
  paintStories();
  // A run the PHONE started, waiting for this PC to write it. The read carries
  // only `{at, expires_at}` - never the code or the run id - so the code can
  // only be typed by someone holding it, which is the point: the write proves
  // the code is in the owner's hands, not just in the PC's memory.
  const prepared = view.prepared;
  if (el.phone) {
    el.phone.hidden = !prepared;
    if (prepared) {
      el.phoneWhen.textContent = PHONE_WAITING(prepared.expires_at
        ? when(prepared.expires_at) : "");
      el.phoneCode.disabled = busy;
      el.phoneWrite.disabled = busy;
    }
  }
  // The PC only remembers its own runs until a restart, so the newest kept
  // file in the folder counts too (field test of 2026-12-22).
  const newest = backups.find((b) => b.complete !== false && b.at);
  const lastBackup = view.last_backup || (newest ? { ok: true, at: newest.at } : null);
  el.last.textContent = lastBackup
    ? (lastBackup.ok
      ? `Last backup: ${ago(lastBackup.at)} (${when(lastBackup.at)}).` +
        checkedWords(view.one_code, lastBackup)
      : `Last backup attempt failed: ${lastBackup.error}`)
    : keptWords(backups);
  paintOne(lastBackup);
  const pendingRestore = view.pending_restore_card;
  const lastRestore = view.last_restore;
  const pendingDelete = view.pending_delete_older_card;
  const lastDelete = view.last_delete_older;
  if (pendingRestore) {
    say("Waiting for your approval, with Windows Hello.");
  } else if (pendingDelete) {
    say("Waiting for your approval on the PC.");
  } else if (lastRestore && lastRestore.message && !el.status.textContent) {
    say(lastRestore.message, lastRestore.outcome === "restored" ? "ok" : "");
  } else if (lastDelete && lastDelete.message && !el.status.textContent) {
    say(lastDelete.message, lastDelete.outcome === "deleted" ? "ok" : "");
  }
  if (lastRestore && lastRestore.safety_backup && lastRestore.safety_backup.recovery_code) {
    showCode(
      "Your data just before the restore",
      lastRestore.safety_backup.recovery_code,
      lastRestore.safety_backup.at,
    );
  }
  if (lastDelete && lastDelete.fresh_backup && lastDelete.fresh_backup.recovery_code) {
    showCode(
      "Your new backup's recovery code",
      lastDelete.fresh_backup.recovery_code,
      lastDelete.fresh_backup.at,
    );
  }
  el.empty.hidden = backups.length > 0;
  el.list.replaceChildren(...backups.map(restoreRow));
  el.eraseLimit.textContent = view.erase_limit || "";
  if (el.deleteOlder) {
    el.deleteOlder.disabled = busy || !view.folder || backups.length <= 1;
  }
}

async function load() {
  if (!el.section) return;
  if (!IS_TAURI) {
    el.state.textContent = "Open this in Atlas Desktop to set up backups.";
    el.state.hidden = false;
    return;
  }
  try {
    view = readBackup(await TAURI.core.invoke("get_backup"));
  } catch (error) {
    el.state.textContent = problemWords(error);
    el.state.hidden = false;
    return;
  }
  if (view.available && view.folder) {
    try {
      const out = await TAURI.core.invoke("list_backups");
      backups = (out && out.backups) || [];
    } catch {
      backups = [];
    }
  } else {
    backups = [];
  }
  paint();
}

async function chooseFolder() {
  if (!live()) {
    say("The connection to Atlas is catching up, so nothing can be sent until it does.", "bad");
    return;
  }
  busy = true;
  say("Choose a folder…");
  paint();
  try {
    let out = await TAURI.core.invoke("set_backup_folder");
    if (out && out.cancelled) {
      say("");
    } else if (out && out.confirm) {
      // Checked in Rust before anything is sent: the folder is on a drive that
      // is not the one Windows is on. The path is shown in full, and "yes"
      // confirms the folder the picker returned - the page cannot name one.
      say("");
      if (window.confirm(`${ASKING_ABOUT_DRIVE}\n\n${out.path}\n\n${out.message}\n\n` +
        "A backup on a drive that gets unplugged is a backup that stops happening.")) {
        out = await TAURI.core.invoke("set_backup_folder", { confirm: true });
      } else {
        say("Left where it was - nothing was changed.");
        busy = false;
        paint();
        return;
      }
    }
    if (out && out.refused) {
      say(`${REFUSED_TITLE} ${out.error}`, "bad");
    } else if (out && !out.cancelled && !out.confirm) {
      const words = String((out && (out.message || out.error)) || "Done.");
      say(words, out && out.ok === false ? "bad" : "ok");
    }
  } catch (error) {
    say(problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await load();
}

async function backupNow() {
  busy = true;
  say("Backing up…");
  paint();
  try {
    const out = await TAURI.core.invoke("backup_now");
    if (out && out.ok && out.recovery_code) {
      showCode("Your new backup's recovery code", out.recovery_code, out.at);
      say(out.message || "Backed up.", "ok");
    } else {
      // No code of its own once ONE code is set up: just the PC's sentence.
      say(String((out && (out.message || out.error)) || "Could not back up."),
        out && out.ok === false ? "bad" : (out && out.ok ? "ok" : ""));
    }
  } catch (error) {
    say(problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await load();
}

/** "Write it": finishes the run the PHONE started, with the code it showed.
 *
 * The FALLBACK for a run left waiting (phone unavailable): since the owner's
 * one-tap decision the phone's own finish press normally writes the file.
 * The route is the existing commit - no new route was added and the gate on it
 * is untouched - and no approval card is raised: rule 4 governs approvals, and
 * the write is the owner's own click with the code in his hand, exactly like
 * "Back up now". Not held on a stale link either, for the same reason
 * (`backup.rs`'s `held_on_stale`).
 *
 * A wrong code is refused 400 and the run STAYS OPEN, so a typo is fixable; a
 * dead run is refused 409 with the backend's own sentence, and the block
 * disappears on the read that follows. Either way nothing was written. */
async function finishPhone() {
  const code = (el.phoneCode.value || "").trim();
  if (!code) {
    say(PHONE_NO_CODE, "bad");
    return;
  }
  busy = true;
  say("Writing the backup…");
  paint();
  try {
    const out = await TAURI.core.invoke("finish_phone_backup", { code });
    if (out && out.ok && out.recovery_code) {
      el.phoneCode.value = "";
      // The SAME code the phone showed, shown once more here: this is the
      // machine codes are kept on (design note, 2026-10-24).
      showCode("Your new backup's recovery code", out.recovery_code, out.at);
      say(out.message || "Backed up.", "ok");
    } else {
      say(String((out && (out.message || out.error)) || "Could not write the backup."),
        out && out.ok === false ? "bad" : "");
    }
  } catch (error) {
    say(problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await load();
}

/** One change, the PC's own sentence back, and a fresh read. `card` marks the
 * direction that raises an approval card: only that one waits for the link. */
async function act(command, args, { card = false, busyWords = "" } = {}) {
  if (card && !live()) {
    say(STALE, "bad");
    return null;
  }
  busy = true;
  if (busyWords) say(busyWords);
  paint();
  let out = null;
  try {
    out = await TAURI.core.invoke(command, args);
    if (out && out.cancelled) {
      say("");
    } else if (out && out.refused) {
      say(`${REFUSED_TITLE} ${out.error}`, "bad");
    } else {
      say(String((out && (out.message || out.error)) || "Done."),
        out && out.ok === false ? "bad" : (out && out.waiting ? "" : "ok"));
    }
  } catch (error) {
    say(problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await load();
  return out;
}

function hideSetup() {
  el.setup.hidden = true;
  el.setupCode.textContent = "";
  el.setupTyped.value = "";
}

async function newCode() {
  const out = await act("new_backup_code");
  if (!out || !out.ok || !out.recovery_code) return;
  replacing = Boolean(out.replacing);
  el.setupWarn.textContent = SETUP_WARN + (replacing ? SETUP_REPLACING : "");
  el.setupCode.textContent = out.recovery_code;
  el.setupTyped.value = "";
  el.setup.hidden = false;
  say("");
  el.setupTyped.focus();
}

/** A wrong code leaves the box up, so a slip can be fixed. */
async function confirmCode() {
  const code = el.setupTyped.value.trim();
  if (!code) {
    say("Type the code back first.", "bad");
    return;
  }
  const out = await act("confirm_backup_code", { code, replacing }, { card: replacing });
  if (out && out.ok) hideSetup();
}

async function toggleAuto() {
  const on = !(view && view.one_code && view.one_code.auto);
  await act("set_backup_auto", { on }, { card: on });
}

async function pressExtra(extra, on) {
  if (extra.id === "before_update") {
    await act("set_backup_before_update", { on: !on });
  } else if (on) {
    await act("clear_backup_place", { place: extra.id });
  } else if (extra.id === "second_pc") {
    const path = shareTyped.trim();
    if (!path) {
      say("Type the other PC's shared folder first.", "bad");
      return;
    }
    const out = await act("set_backup_place", { place: extra.id, path },
      { card: true, busyWords: "Looking for that folder…" });
    if (out && out.ok) shareTyped = "";
  } else {
    await act("set_backup_place", { place: extra.id },
      { card: true, busyWords: "Choose a folder…" });
  }
}

async function hideExtra(extra, on) {
  if (on && !window.confirm(`${extra.label} is on. Hiding it turns it off too. ` +
    "Backups already made stay where they are.")) {
    return;
  }
  await act("hide_backup_option", { what: extra.id, hide: true });
}

async function showHidden() {
  const hidden = (view && view.one_code && view.one_code.hidden) || [];
  for (const what of [...hidden]) {
    const out = await act("hide_backup_option", { what, hide: false });
    if (!out || out.ok === false) return;
  }
  say("Every option is shown again.", "ok");
}

async function checkCode() {
  const code = el.checkCode.value.trim();
  if (!code) {
    say("Type your recovery code first.", "bad");
    return;
  }
  const out = await act("check_backup_code", { code }, { busyWords: "Opening your backup…" });
  if (out && out.ok) el.checkCode.value = "";
}

async function toggleStories() {
  const on = !(view && view.stories && view.stories.on);
  if (on && !live()) {
    say(STALE, "bad");
    return;
  }
  busy = true;
  paint();
  try {
    const out = await TAURI.core.invoke("set_backup_stories", { on });
    say(String((out && (out.message || out.error)) || "Done."),
      out && out.ok === false ? "bad" : (out && out.waiting ? "" : "ok"));
  } catch (error) {
    say(problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await load();
}

async function doGetStories(name, code, out) {
  if (!code) {
    out.textContent = "Type the recovery code first.";
    return;
  }
  out.textContent = "Unpacking your stories. This can take a while.";
  try {
    const resp = await TAURI.core.invoke("restore_stories", { name, code });
    out.textContent = resp && resp.ok
      ? String(resp.message)
      : problemWords(resp && resp.error);
  } catch (error) {
    out.textContent = problemWords(error);
  }
}

async function doPreview(name, code, out, getStories) {
  if (getStories) getStories.hidden = true;
  if (!code) {
    out.textContent = "Type the recovery code first.";
    return;
  }
  out.textContent = "Checking…";
  try {
    const resp = await TAURI.core.invoke("preview_restore", { name, code });
    if (resp && resp.ok) {
      const counts = resp.counts || {};
      const dbs = Object.entries(counts.databases || {})
        .map(([db, tables]) => `${db}: ${Object.values(tables).reduce((a, b) => a + b, 0)} rows`)
        .join(", ");
      // WHAT THE BACKUP DOES NOT HAVE IS SAID HERE TOO (data-integrity audit
      // F1/F4, 2026-10-28). The backend names every database this PC has and
      // the archive does not (`excluded_dbs`, each entry carrying its own
      // reason); a preview that listed only what went in would repeat the claim
      // those fixes removed. It is the same field the backup's own result
      // sentence uses, so the panel and the backend cannot disagree.
      const leftOut = Array.isArray(counts.excluded_dbs)
        ? counts.excluded_dbs.filter(Boolean)
        : [];
      for (const name of Array.isArray(counts.damaged_settings) ? counts.damaged_settings : []) {
        leftOut.push(`${name} (it was damaged)`);
      }
      const warns = [];
      if (leftOut.length) {
        warns.push(`${leftOut.join(", ")} ${leftOut.length === 1 ? "is" : "are"} NOT in this ` +
          "backup.");
      }
      // The story copy is a second file beside the backup (2026-12-27): say
      // whether this one has it, and offer it only when it does.
      const stories = counts.stories;
      if (stories && stories.left_out) {
        warns.push(`Your story folder is NOT backed up with it: ${stories.left_out}.`);
      } else if (stories && stories.files) {
        warns.push(`It also has a copy of your story folder (${stories.files} files), ` +
          "which a restore does not touch.");
        if (getStories) getStories.hidden = false;
      }
      // What no backup holds yet, in the PC's own words (2027-01-01).
      if (resp.not_inside) warns.push(String(resp.not_inside));
      out.textContent = `Made ${when(resp.created_at)}. ${dbs ? dbs + ". " : ""}` +
        `${counts.settings_files || 0} settings files, ${counts.notes_files || 0} notes.` +
        (warns.length ? ` ${warns.join(" ")}` : "");
    } else {
      out.textContent = problemWords(resp && resp.error);
    }
  } catch (error) {
    out.textContent = problemWords(error);
  }
}

async function doRestore(name, code, out) {
  if (!code) {
    out.textContent = "Type the recovery code first.";
    return;
  }
  if (!live()) {
    out.textContent = "The connection to Atlas is catching up, so nothing can be sent " +
      "until it does.";
    return;
  }
  const program = !el.programRow.hidden && el.program.checked;
  const permissions = !el.permissionsRow.hidden && el.permissions.checked;
  if (!window.confirm(
    "Restore Atlas from this backup? This replaces your memory, chat history, settings " +
    "and notes with what was saved then. You will need to approve a card with Windows " +
    "Hello. Atlas backs up your current data first, so this can be undone." +
    (program ? "\n\nYou also ticked Atlas's program files, so those go back to that day's " +
      "version too." : "") +
    (permissions ? "\n\nYou also ticked the permission settings, so what Atlas may do " +
      "without asking goes back to that day's, with that day's skills, plug-ins and saved " +
      "yeses." : ""))) {
    return;
  }
  busy = true;
  out.textContent = "Waiting for your approval, with Windows Hello…";
  paint();
  try {
    const resp = await TAURI.core.invoke("restore_backup",
      { name, code, program, permissions });
    out.textContent = String((resp && resp.message) || "Waiting for your approval.");
  } catch (error) {
    out.textContent = problemWords(error);
  } finally {
    busy = false;
  }
  await load();
}

async function deleteOlder() {
  if (!live()) {
    say(STALE, "bad");
    return;
  }
  if (backups.length <= 1) {
    say("There are no older backups in the folder to delete.");
    return;
  }
  busy = true;
  say("Asking Atlas to delete older backups…");
  paint();
  try {
    const out = await TAURI.core.invoke("delete_older_backups");
    if (out && out.waiting) {
      say("Waiting for your approval on the PC.");
    } else if (out && out.message) {
      say(out.message, out.outcome === "deleted" ? "ok" : "");
    }
  } catch (error) {
    say(problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await load();
}

if (el.section) {
  el.chooseFolder.addEventListener("click", chooseFolder);
  el.now.addEventListener("click", backupNow);
  if (el.phoneWrite) el.phoneWrite.addEventListener("click", finishPhone);
  if (el.phoneCode) {
    // Enter finishes the run, the same as pressing the button - and the field
    // holds the code only until the panel is left (`showCode` keeps its own
    // copy on screen, never in storage).
    el.phoneCode.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !busy) finishPhone();
    });
  }
  if (el.deleteOlder) el.deleteOlder.addEventListener("click", deleteOlder);
  if (el.stories) el.stories.addEventListener("click", toggleStories);
  el.codeCopy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(el.code.textContent || "");
      say("Copied. Paste it somewhere safe now.", "ok");
    } catch {
      say("Could not copy - select the code and copy it by hand.", "bad");
    }
  });
  el.codeDone.addEventListener("click", hideCode);
  el.auto.addEventListener("click", toggleAuto);
  el.one.addEventListener("click", newCode);
  el.setupConfirm.addEventListener("click", confirmCode);
  el.setupTyped.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !busy) confirmCode();
  });
  el.setupCancel.addEventListener("click", () => {
    hideSetup();
    say("Nothing was changed.");
  });
  el.setupCopy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(el.setupCode.textContent || "");
      say("Copied. Paste it somewhere safe now.", "ok");
    } catch {
      say("Could not copy - select the code and copy it by hand.", "bad");
    }
  });
  el.showHidden.addEventListener("click", showHidden);
  el.check.addEventListener("click", checkCode);
  el.checkHide.addEventListener("click",
    () => act("hide_backup_option", { what: "code_check", hide: true }));
  el.shrunk.addEventListener("click", () => {
    if (window.confirm("Did you remove that on purpose? Atlas will then remove older " +
      "backups as usual, including ones that still hold it.")) {
      act("accept_backup_shrink");
    }
  });
  el.lost.addEventListener("click", () => {
    const what = (view && view.one_code && view.one_code.lost) || [];
    if (window.confirm("Let it go? Atlas will then remove older backups as usual, and one of " +
      "them may be the only thing that can still bring this back. To be safe, press " +
      "\"Keep this one\" beside an older backup first. Nothing else is deleted.")) {
      act("accept_backup_loss", { what });
    }
  });
}
onLink(() => paint());
// A card answered (or expired): the folder or the last outcome may have
// changed. onQueue also delivers the current queue at once - the first read.
// A HIDDEN page must NOT make that read: the first PC read after a restore
// hands over the safety backup's one-time recovery code (shown once), so a
// hidden panel would consume it without showing it. The visibility listener
// below does the read when the owner actually looks (audit 2026-10-21,
// LOW-6); the PC-side dismiss rule (M2) relies on the same "PC has read it"
// state.
onQueue(() => {
  if (!document.hidden) load();
});
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) load();
});
