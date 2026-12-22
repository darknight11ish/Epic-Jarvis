/**
 * history-actions.js - ONE table of what a History row offers, the words it
 * says, and the request shapes those actions send.
 *
 * WHY THIS FILE EXISTS. The Gemini ruling of 2026-10-27 (after the owner asked
 * for "both should have pinnable chats, project organization by chat, and
 * more"): the Brain window's History tab and the HUD's History sidebar edit the
 * SAME chats through the SAME routes, so their row actions, their labels and
 * their delete confirmation are held here, once, and both windows read them -
 * the same shape as `hud-actions.js` for a reminder row. A second copy of
 * "Delete this conversation?" or of the keep-the-facts sentence in the HUD is
 * exactly how two windows come to say two things.
 *
 * ARCHIVING joined the table on 2026-10-29 (the owner: "make sure i can
 * archive and delete chats (with a confirm step)"). It is the REVERSIBLE half:
 * it puts one chat away from the live list and brings it back from "Archived",
 * so it asks NO question; deleting keeps its confirm, word for word. The
 * archived list is the same History read with `archived=1`, and an archived
 * chat is never opened or carried on by accident - the two windows say so with
 * the one `ARCHIVED_NOT_CONTINUED` sentence below.
 *
 * WHO READS IT.
 *   - `history-view.js` (the Brain's History tab, drawn by `brain.js`) - the
 *     delete question, the delete label, the Archive/Unarchive labels and the
 *     shared archived sentences.
 *   - `hud-history.js` (the HUD's sidebar, `jarvis_hud.html`) - the whole row
 *     menu, the confirm, the archived list, and the args/body the writes send.
 *
 * THE PC IS THE AUTHORITY, NOT THIS FILE. The routes, the bodies and the id
 * check are enforced in Rust (`src-tauri/src/brain/history.rs`): `hud_act_body`
 * builds the HUD's request and shares `tag_chat_body` / `archive_body` /
 * `delete_body` with the Brain's own commands. The shapes below are only what
 * this window hands that command; the command refuses anything else.
 *
 * NO DOM, NO IMPORTS. Pure data and pure functions, so a Node test (and, later,
 * a generated contract) can compare the two windows without a browser.
 *
 * @module history-actions
 */

/** The owner-facing words for each row action. One spelling, every window. */
export const ACTION_LABELS = Object.freeze({
  open: "Open",
  pin: "Pin chat",
  unpin: "Unpin chat",
  move: "Move to project",
  noTag: "No project",
  // ONE chat's own words, out of the panel (2026-11-15, the owner: "i also
  // want an export and copy button on the sub menu of each individual
  // chat"). Export writes a file; Copy fills the clipboard. Neither changes
  // the chat, so neither is archived or deleted by being used. They are here
  // rather than in `hud-history.js` because this is the one table of row
  // words - the same reason every other row action's label lives here.
  // A chat's own name, in the owner's words (2026-12-12, the owner: "dozens
  // upon dozens of conversations"). A title used to be the first words said,
  // forever; Rename changes only the name, never a message.
  rename: "Rename",
  save: "Save",
  cancel: "Cancel",
  // Merging (2026-12-12, the owner: "consolidate or merge them ... so they
  // don't pile up but don't get erased accidently"). A merge makes ONE new
  // chat and archives the originals; Undo merge puts them back.
  merge: "Merge with…",
  mergeGo: "Merge",
  unmerge: "Undo merge",
  // The undo window for deleting a chat (2026-12-13, the owner: "Undo window
  // for deleting a chat: a setting"). A deleted chat waits in Recently
  // deleted for 10 minutes or an hour, then is gone for good.
  restore: "Restore",
  export: "Export as Markdown",
  copy: "Copy transcript",
  archive: "Archive",
  unarchive: "Unarchive",
  delete: "Delete",
  keep: "Keep it",
  newChat: "New chat",
});

/** What a live row's menu offers, in the order it is drawn - New chat is the
 *  panel's own row below the separator, not an action on the chat, so it is
 *  not listed. Pinning and archiving are the two actions whose label depends
 *  on the row (`labelFor`); `move` opens the tag list, which is drawn from the
 *  PC's own tags and adds nothing here. Archive sits before Delete because it
 *  is the reversible one - the thing a row offers before the thing that cannot
 *  be undone. Export and Copy (2026-11-15) only read the chat, so they sit
 *  above Archive and change nothing about it. */
export const ROW_ACTIONS = Object.freeze(["open", "pin", "rename", "merge", "move", "export", "copy", "archive", "delete"]);

/** The most characters a chat title may have: the PC's own limit
 *  (`jarvis_chat_log.TITLE_CHARS`), checked again in Rust and on the PC. */
export const TITLE_MAX = 80;

/** The rename box's own words. */
export const RENAME_LABEL = "New name for this chat";
export const RENAME_BAD = "A title is 1 to 80 characters on one line.";

/** Said after a chat was renamed: the old name, so it can be put back. */
export function renameDone(title, was) {
  const now = String(title || "");
  const old = String(was || "");
  return old && old !== now ? `Renamed to "${now}". It was "${old}".` : `Renamed to "${now}".`;
}

/** A title as it is sent: spaces folded and trimmed. `null` when it cannot be
 *  one - empty, over 80 characters or holding a control character (a line
 *  break included). */
export function cleanTitle(value) {
  if (typeof value !== "string" || /[\r\n]/.test(value)) return null;
  const t = value.split(/\s+/).filter(Boolean).join(" ");
  if (!t || [...t].length > TITLE_MAX) return null;
  // eslint-disable-next-line no-control-regex
  if (/[\u0000-\u001f\u007f]/.test(t)) return null;
  return t;
}

/** The merge box's own words, and how many other chats it offers. */
export const MERGE_PICK = "Merge this chat with:";
export const MERGE_NONE = "There is no other chat to merge this one with.";
export const MERGE_CHOICES = 8;

/** Can this chat be merged? Only the owner's own chats and Live sessions, and
 *  never one kept as "A difficult moment" - the PC refuses the rest too. */
export function canMerge(kind, title) {
  return (kind === "chat" || kind === "live") && String(title || "") !== "A difficult moment";
}

/** The one question before a merge: what happens, and that nothing is lost. */
export function mergeQuestion(title, other) {
  return `Merge "${title || "(no title)"}" and "${other || "(no title)"}" into one new chat? ` +
    "Both are archived, not deleted, and Undo merge puts them back.";
}

/** Said after a merge, and after an undo. */
export function mergeDone(title) {
  return `Merged into "${String(title || "")}". The original chats are under Archived.`;
}
export const UNMERGE_DONE = "Merge undone. The original chats are back where they were.";

/** The undo window for deleting a chat (JARVIS-API section 18.11): the PC's
 *  `undo_minutes`, 0 (off), 10 or 60, starting at 10. */
export const UNDO_CHOICES = Object.freeze([
  Object.freeze({ minutes: 10, label: "10 minutes" }),
  Object.freeze({ minutes: 60, label: "1 hour" }),
  Object.freeze({ minutes: 0, label: "Off (delete at once)" }),
]);
export const UNDO_DEFAULT = 10;

/** The word for the list of chats still in their undo window. */
export const RECENTLY_DELETED = "Recently deleted";

/** The undo window as the PC said it, or the default for an older PC that did
 *  not say (it deletes at once, but the HUD cannot know that until it asks). */
export function undoMinutes(value) {
  return value === 0 || value === 10 || value === 60 ? value : UNDO_DEFAULT;
}

/** The delete confirm's second sentence for this window. With the window off
 *  it is the old "cannot be undone" sentence, word for word. */
export function deleteRemoves(minutes) {
  if (minutes !== 10 && minutes !== 60) return DELETE_REMOVES;
  const span = minutes === 60 ? "an hour" : "10 minutes";
  return `It is removed from your chats. For ${span} you can bring it back from ` +
    "Recently deleted; after that it is gone for good.";
}

/** How long a chat in Recently deleted has left, in plain words. */
export function timeLeft(seconds) {
  const s = Math.max(0, Math.floor(Number(seconds) || 0));
  if (s < 60) return "less than a minute left";
  const m = Math.ceil(s / 60);
  return m === 1 ? "1 minute left" : `${m} minutes left`;
}

/** Said after a deleted chat was brought back. */
export function restoreDone(title) {
  return `Restored "${String(title || "(no title)")}". It is back in your chats.`;
}

/** What Recently deleted says when it is empty, by the window. */
export function deletedEmpty(minutes) {
  return minutes === 0
    ? "The undo window is off, so a deleted chat is gone at once. You can turn it on in Settings."
    : "No chats were deleted recently.";
}

/** The word for the archived list, in both windows: the filter chip, the
 *  panel's heading and the "it is under Archived" sentence all say one word. */
export const ARCHIVED = "Archived";

/** Said after ONE chat was put away. Reversible, so it says where it went. */
export const ARCHIVE_DONE = "Archived. It is under Archived.";

/** Said after ONE chat was brought back. */
export const UNARCHIVE_DONE = "Unarchived. It is back in your chats.";

/** Said when the chat this window was IN is archived (the HUD's own case): the
 *  window starts a new conversation rather than keep writing into a chat the
 *  live list no longer shows, and says where the old one went. */
export const ARCHIVE_CURRENT_DONE =
  "Archived, and this window started a new conversation. The chat is under Archived.";

/** Why an archived chat is not opened or carried on here - said in the HUD's
 *  sidebar and in the Brain's History tab, word for word. Archiving does not
 *  delete anything, so the way on is Unarchive, not a second copy. */
export const ARCHIVED_NOT_CONTINUED = "This chat is archived. Unarchive it to continue it.";

/** The Brain's question before deleting ONE chat, in pieces so both windows
 *  can say it: `deleteWords` joins them for a `window.confirm`, and the HUD's
 *  menu box reads the same three sentences (it cannot use `window.confirm` - a
 *  webview may not draw one, and a dialog the page cannot see is a delete with
 *  no question at all). */
export const DELETE_QUESTION = "Delete this conversation?";
export const DELETE_REMOVES = "It is removed from this PC. This cannot be undone.";

/** Said with Delete, in both apps (ease-of-use audit 2026-09-27, #7), when
 *  there is nothing to offer: the chat taught no fact still in use, or this PC
 *  cannot list them. The phone's ChatLog.DELETE_KEEPS_FACTS. Since the chat
 *  audit (2026-09-28) it points to "Forget a time frame", not to forgetting
 *  "one by one". */
export const DELETE_KEEPS_FACTS =
  "Deleting a chat does not forget facts Jarvis learned from it. To forget what Jarvis learned " +
  "over some days, use Forget a time frame. Copies in older backups stay until they age out.";

/** The label for one action on one row - "Pin chat" or "Unpin chat" by what the
 *  row already is, "Archive" or "Unarchive" by whether it is put away, and
 *  everything else fixed. Every caller may pass both row flags; a row that does
 *  not know one is read as "not pinned" / "not archived", which is what a live
 *  list row always is. */
export function labelFor(action, pinned, archived) {
  if (action === "pin") return pinned === true ? ACTION_LABELS.unpin : ACTION_LABELS.pin;
  if (action === "archive") {
    return archived === true ? ACTION_LABELS.unarchive : ACTION_LABELS.archive;
  }
  return ACTION_LABELS[action] || "";
}

/** The Brain's whole confirm for deleting one chat, word for word: what is
 *  being deleted, that it cannot be undone, and what it does not forget. */
export function deleteWords(title, note = "", minutes = 0) {
  return (
    `${DELETE_QUESTION}\n\n${title || "(no title)"}\n\n` +
    `${deleteRemoves(minutes)}\n\n${note || DELETE_KEEPS_FACTS}`
  );
}

/** The args ONE write hands `hud_history_act` (the Rust command): the action,
 *  the one chat, and that action's own value - never a route or a body, so a
 *  script in the page cannot aim it at anything else. `null` for anything this
 *  window may not send. */
export function actArgs(action, id, value) {
  const args = { action: String(action || ""), id: String(id || "") };
  if (action === "pin") {
    if (value !== true && value !== false) return null;
    args.pinned = value;
  } else if (action === "archive") {
    // One flag, both ways: true puts the chat away, false brings it back.
    if (value !== true && value !== false) return null;
    args.archived = value;
  } else if (action === "rename") {
    const title = cleanTitle(value);
    if (title === null) return null;
    args.title = title;
  } else if (action === "merge") {
    // The OTHER chat: a second, different id. Never a list - the HUD merges
    // two at a time; a bigger merge is the phone's or the chat's.
    const other = typeof value === "string" ? value : "";
    if (!other || other === args.id) return null;
    args.other = other;
  } else if (action === "unmerge" || action === "restore") {
    if (value !== null && value !== undefined) return null;
  } else if (action === "tag") {
    if (!(value === null || (typeof value === "number" && Number.isFinite(value) && value > 0))) {
      return null;
    }
    args.tag = value;
  } else if (action !== "delete") {
    return null;
  }
  if (!args.id) return null;
  return args;
}

/** The POST body for the SAME action in a plain browser (no Tauri command to
 *  hand it to) - the routes this page already reads, so a browser HUD pins,
 *  files and archives through the documented shapes rather than a second set
 *  of them. */
export function actBody(action, id, value) {
  const args = actArgs(action, id, value);
  if (!args) return null;
  if (action === "merge") return { ids: [args.id, args.other] };
  const body = { id: args.id };
  if (action === "pin") body.pinned = args.pinned;
  if (action === "archive") body.archived = args.archived;
  if (action === "tag") body.tag_id = args.tag;
  if (action === "rename") body.title = args.title;
  return body;
}
