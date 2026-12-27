/**
 * Settings -> "Backups" (the owner's decision of 2026-09-27, CLAUDE.md:
 * "one locked backup file into a folder the owner picks ... locked with a
 * recovery code only the owner has (shown once) ... Jarvis keeps only the
 * last few"; backend jarvis_backup.py, backup.patch; JARVIS-API.md section
 * 44).
 *
 * Rust commands (src-tauri/src/backup.rs), Settings only:
 *  - get_backup: GET /api/backup - the folder, a waiting card, the last
 *    backup and the last restore's outcome. A read.
 *  - set_backup_folder: the Windows folder picker (the same one "Folders
 *    Jarvis may look in" uses), then ONE approval card on the PC. Held on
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
 *  - list_backups: the files in the folder, newest first. A read.
 *  - preview_restore(name, code): decrypts to show counts and a date -
 *    never content. Changes nothing.
 *  - restore_backup(name, code): ONE approval card that always needs
 *    Windows Hello. Its answer may carry a SECOND one-time recovery code -
 *    for the safety backup Jarvis makes of the current state first, so
 *    the restore itself can be undone.
 *
 * The recovery code is never sent anywhere by this page, never written to
 * this app's own storage, and disappears from the screen once this panel
 * is left - Jarvis does not keep a second copy either.
 *
 * @module backup-settings
 */

import { onLink, onQueue, currentLink, linkWords } from "./jarvis-link.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const $ = (id) => document.getElementById(id);

const DETAIL = "Press Back up now to write one encrypted backup to a folder you pick, with " +
  "its own recovery code, shown once. Keeps the newest 5. Weekly snapshots go " +
  "there too, and those are not encrypted unless you seal them, so a " +
  "cloud-synced folder will upload them as plain files.";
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
  (at ? `${when(at)}` : "just now") + ". Every backup has its own code, so write the " +
  "date down next to it.";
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
  el.detail.textContent = DETAIL;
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
      ? `Last backup: ${ago(lastBackup.at)} (${when(lastBackup.at)}).`
      : `Last backup attempt failed: ${lastBackup.error}`)
    : keptWords(backups);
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
      say(String((out && (out.message || out.error)) || "Could not back up."),
        out && out.ok === false ? "bad" : "");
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
  if (!window.confirm(
    "Restore Atlas from this backup? This replaces your memory, chat history, settings " +
    "and notes with what was saved then. You will need to approve a card with Windows " +
    "Hello. Atlas backs up your current data first, so this can be undone.")) {
    return;
  }
  busy = true;
  out.textContent = "Waiting for your approval, with Windows Hello…";
  paint();
  try {
    const resp = await TAURI.core.invoke("restore_backup", { name, code });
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
