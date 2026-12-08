/**
 * "Folders Jarvis may look in" (the owner's decisions of 2026-09-26: asking
 * about PDFs and Word files, and bringing in a Notion export; JARVIS-API.md
 * section 35; backend jarvis_documents.py, documents.patch) - the words, and
 * how to read what the PC sends. No DOM.
 *
 * ONE list, empty by default. Adding a folder is the PC's only: the Windows
 * folder picker, then ONE approval card on the PC - held while the event
 * stream is stale, because it lets Jarvis see more. Removing one is at once,
 * never held - it only lets Jarvis see less. "Bring in a Notion export"
 * unzips the owner's export into a new folder inside a listed one (the PC
 * only, no card: the owner picked the file and the folder here).
 *
 * "Send a file to your phone…" (2026-11-14, the SEND-TO-PHONE-2GB-DESIGN
 * sections 6 and 8) is the other direction and the one path outside the list:
 * the owner picks ONE file in the Windows open-file dialog, the PC registers
 * it and raises the same `send_file_to_phone` card the chat route uses, and
 * nothing is fetchable before that yes. The button sends no path - the page
 * has none to send.
 *
 * The PC writes the words (title, detail, the empty line, the phone's line);
 * the page shows them as they are. The phone shows the same list, with
 * Remove only (FoldersPlate.kt, net/Folders.kt). Used by Settings
 * (folders-settings.js; src-tauri/src/folders.rs).
 *
 * @module folders
 */

export const TITLE = "Folders Jarvis may look in";
/** What a PC without jarvis_documents.py / documents.patch says (Rust FOLDERS_MISSING). */
export const MISSING =
  "Your PC's Jarvis cannot look in folders yet - run apply-patches.ps1 on the PC.";
export const STALE =
  "The connection to Jarvis is catching up, so nothing can be sent until it does.";
export const ADD_LABEL = "Add a folder…";
export const REMOVE_LABEL = "Remove";
export const NOTION_LABEL = "Choose the .zip…";
/** "Update your vault from a later Notion export" (2026-12-06). */
export const SYNC_LABEL = "Update from a later export…";
export const SYNC_APPLY_LABEL = "Update my vault";
export const SYNC_CANCEL_LABEL = "Cancel";
export const SYNC_TITLE = "Update your vault from a later Notion export";
export const SYNC_DETAIL =
  "Export your Notion workspace again, choose the new .zip, and Atlas adds only the notes "
  + "your vault does not have. A note that changed waits for your answer, and nothing is "
  + "written until you approve one card on the PC.";
/** The answers a changed note can be given, in the words the page shows. */
export const SYNC_ANSWERS = [
  { value: "", words: "Leave it for now" },
  { value: "vault", words: "Keep mine" },
  { value: "notion", words: "Take Notion's (a backup is kept)" },
  { value: "both", words: "Keep both" },
];
/** The button the send-to-phone card draws, and the one line under it. */
export const SEND_LABEL = "Send a file to your phone…";
export const SEND_NOTE =
  'Your phone finds it in Settings → "File from your PC". An approval card comes first.';
export const NOT_HERE = "Not found on this PC any more.";

function text(v) {
  return typeof v === "string" ? v : "";
}

/** A count from the PC, or 0: never "NaN" in a sentence. */
function num(v) {
  return typeof v === "number" && Number.isFinite(v) && v > 0 ? v : 0;
}

/** Thousands, the way the PC writes its own counts ("12,340"). */
function count(n) {
  return String(Math.trunc(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
}

/** Bytes in the words Windows uses: "276 MB", "4 GB", "1.5 GB". */
function sizeWords(n) {
  const bytes = num(n);
  const gb = bytes / (1024 ** 3);
  if (gb >= 1) {
    const v = Math.round(gb * 10) / 10;
    return Number.isInteger(v) ? `${v} GB` : `${v.toFixed(1)} GB`;
  }
  return `${Math.round(bytes / (1024 ** 2))} MB`;
}

/**
 * The line under the import while it runs, from the PC's REAL counts
 * (`jarvis_documents.importing()`): "Unzipping the export: 4,231 of 12,340
 * files, 1.2 GB of 3.4 GB so far." Empty when nothing is importing, so a page
 * that never sees this key behaves exactly as before.
 */
export function importLine(importing) {
  if (!importing || typeof importing !== "object") return "";
  const files = num(importing.files);
  const ofFiles = num(importing.ofFiles);
  const bytes = num(importing.bytes);
  const ofBytes = num(importing.ofBytes);
  const parts = [];
  if (files) parts.push(ofFiles ? `${count(files)} of ${count(ofFiles)} files`
    : `${count(files)} files`);
  if (bytes) parts.push(ofBytes ? `${sizeWords(bytes)} of ${sizeWords(ofBytes)}`
    : `${sizeWords(bytes)}`);
  if (!parts.length) return "Unzipping the export…";
  return `Unzipping the export: ${parts.join(", ")} so far.`;
}

/**
 * What the page says after "Send a file to your phone…", read from the
 * command's own answer (folders.rs `send_file_answer`): the PC's `said`
 * sentence when it wrote one - the waiting line after the card is raised, or
 * its refusal - otherwise the file's name and size. Empty when there is
 * nothing to say, so a caller can leave its line alone.
 */
export function sendWords(result) {
  if (!result || typeof result !== "object") return "";
  const said = text(result.said).trim();
  if (said) return said;
  const name = text(result.name).trim();
  if (!name) return "";
  const bytes = num(result.size);
  // Below a megabyte the shared size words would read "0 MB", so a small file
  // is named with no size rather than with a wrong one.
  return bytes >= 1024 * 1024 ? `${name} (${sizeWords(bytes)})` : name;
}

/** One listed folder, from the PC's answer. */
function folder(f) {
  return {
    path: text(f.path),
    name: text(f.name) || text(f.path),
    exists: f.exists !== false,
  };
}

/**
 * GET /api/folders (through get_folders), read. `available: false` with
 * `why` for a PC without it.
 */
export function readFolders(answer) {
  if (!answer || typeof answer !== "object" || answer.available === false) {
    const why = answer && text(answer.why).trim() ? text(answer.why).trim() : MISSING;
    return { available: false, why, folders: [] };
  }
  const docs = answer.documents && typeof answer.documents === "object" ? answer.documents : {};
  const notion = answer.notion && typeof answer.notion === "object" ? answer.notion : {};
  const last = answer.last && typeof answer.last === "object" ? answer.last : null;
  const live = answer.importing && typeof answer.importing === "object" ? answer.importing : null;
  return {
    available: true,
    title: text(answer.title) || TITLE,
    detail: text(answer.detail),
    empty: text(answer.empty),
    why: text(answer.why),
    folders: Array.isArray(answer.folders) ? answer.folders.map(folder).filter((f) => f.path) : [],
    canAdd: answer.can_add === true,
    phoneAdd: text(answer.phone_add),
    waiting: answer.waiting && text(answer.waiting.path) ? text(answer.waiting.path) : "",
    waitingWords: text(answer.waiting_words),
    lastWords: last ? text(last.message) : "",
    documentsReady: docs.ready === true,
    documentsSaid: text(docs.said),
    notionTitle: text(notion.title),
    notionDetail: text(notion.detail),
    canImport: notion.can_import === true,
    importing: live ? {
      files: num(live.files),
      ofFiles: num(live.of_files),
      bytes: num(live.bytes),
      ofBytes: num(live.of_bytes),
    } : null,
    removeLabel: text(answer.remove_label) || REMOVE_LABEL,
    max: Number.isInteger(answer.max) ? answer.max : 20,
  };
}

/**
 * What the page can offer now. Adding (a card) and importing wait for a
 * live link and for the PC to say this request may; removing never waits.
 * "Send a file to your phone…" raises a card too, so it waits for a live
 * link as well - and for nothing else: it is the owner's own pick, and the
 * PC has the last word on the file itself.
 */
export function actions(view, live) {
  const full = view.folders.length >= view.max;
  return {
    add: view.available && view.canAdd && live && !view.waiting && !full,
    addWhy: !view.available ? view.why
      : !view.canAdd ? view.phoneAdd
        : !live ? STALE
          : view.waiting ? view.waitingWords
            : full ? `The list already has ${view.max} folders - remove one first.` : "",
    remove: view.available,
    notion: view.available && view.canImport && live && view.folders.some((f) => f.exists),
    send: view.available && live,
    sync: view.available && view.canImport && live,
  };
}

/** The lines under a folder's name. */
export function folderLines(f) {
  return f.exists ? [f.path] : [f.path, NOT_HERE];
}

/**
 * The PC's comparison for a later Notion export (`POST /api/notion/sync-preview`,
 * through `notion_sync_check`, the zip's path already taken off by Rust).
 * `ok: false` carries `reason` in the PC's words. Changed notes the PC could
 * not match with certainty (`ambiguous`) are listed but get no answer: they are
 * never written.
 */
export function readSync(answer) {
  if (!answer || typeof answer !== "object") {
    return { ok: false, reason: "Atlas did not answer. Try again in a moment." };
  }
  const plan = answer.plan && typeof answer.plan === "object" ? answer.plan : null;
  if (answer.ok !== true || !plan) {
    return { ok: false, reason: text(answer.reason).trim() || "Atlas could not compare that export." };
  }
  const counts = plan.counts && typeof plan.counts === "object" ? plan.counts : {};
  const refused = text(plan.refused).trim();
  const differing = Array.isArray(plan.differing) ? plan.differing : [];
  return {
    ok: !refused,
    reason: refused,
    said: text(answer.said).trim(),
    vaultName: text(plan.vault_name),
    digest: text(plan.digest),
    counts: {
      new: num(counts.new),
      same: num(counts.same),
      differs: num(counts.differs),
      ambiguous: num(counts.ambiguous),
    },
    newFiles: num(plan.new_files),
    total: num(plan.differing_total),
    items: differing
      .filter((i) => i && typeof i === "object" && text(i.key))
      .map((i) => ({
        key: text(i.key),
        title: text(i.title) || text(i.key),
        said: text(i.said),
        // Only a note the PC matched for certain can be given an answer.
        canAnswer: text(i.status) === "differs",
      })),
  };
}

/** `{key: word}` for the notes the owner answered; "Leave it" is not sent. */
export function syncChoices(picked) {
  const out = {};
  if (!picked || typeof picked !== "object") return out;
  for (const [key, value] of Object.entries(picked)) {
    if (value === "vault" || value === "notion" || value === "both") out[key] = value;
  }
  return out;
}

/** The one line under the comparison: what will happen if the owner goes on. */
export function syncSummary(view) {
  if (!view || !view.ok) return "";
  const c = view.counts;
  const parts = [];
  if (c.new) parts.push(`${count(c.new)} new ${c.new === 1 ? "note" : "notes"} to add`);
  if (view.newFiles) parts.push(`${count(view.newFiles)} new ${view.newFiles === 1 ? "file" : "files"}`);
  if (c.differs) parts.push(`${count(c.differs)} changed ${c.differs === 1 ? "note" : "notes"} waiting for your answer`);
  if (c.ambiguous) parts.push(`${count(c.ambiguous)} the PC could not match for certain (left alone)`);
  if (c.same) parts.push(`${count(c.same)} already the same`);
  const where = view.vaultName ? ` Your vault: ${view.vaultName}.` : "";
  return (parts.length ? `${parts.join(", ")}.` : "Nothing to add: your vault already has everything.") + where;
}

/** What the page says after the sync, in the PC's words. */
export function syncWords(out) {
  if (!out || typeof out !== "object") return "Done.";
  return text(out.said).trim() || text(out.reason).trim() || (out.ok === false ? "Nothing was changed." : "Done.");
}
