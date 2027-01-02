/**
 * "Free up space" - the pure part (the words and what starts ticked), shared by
 * nothing else and tested in tests/free-space.mjs. The phone's twin is
 * `FreeSpace` in jarvis-client (net/FreeSpace.kt); keep the two in step.
 */

/** In the order drawn. `on` starts ticked: only the two that rebuild themselves. */
export const ROWS = Object.freeze([
  { key: "temp_files", safe: true, on: true, title: "Temporary files",
    detail: "Scratch files Atlas made over a week ago. Deleted." },
  { key: "pycache", safe: true, on: true, title: "Rebuildable cache",
    detail: "Comes back by itself. Deleted." },
  { key: "logs", safe: false, on: false, title: "Old logs",
    detail: "Moved aside, not deleted." },
  { key: "old_deploy_snapshots", safe: false, on: false, title: "Copies left by updates",
    detail: "Newest 3 are always kept. Moved aside, not deleted." },
  { key: "set_aside", safe: false, on: false, title: "Set-aside files",
    detail: "What earlier clean-ups moved aside. Deleted for good - cannot be put back." },
  { key: "old_update_backups", safe: false, on: false, title: "Old update backups",
    detail: "Newest 3 are always kept. Deleted for good - cannot be put back." },
  { key: "duplicate_call_audio", safe: false, on: false, title: "Extra copy of call sound",
    detail: "The recording itself stays. The spare copy is deleted for good." },
]);

export const NEVER = "Never touched: your memory, chats and recordings.";
export const AFTER = "Then one approval card. Nothing goes until you say yes.";

/** 0 B, 12 KB, 3.4 MB, 1.2 GB. */
export function sizeWords(bytes) {
  const n = Number(bytes);
  if (!Number.isFinite(n) || n <= 0) return "0 MB";
  if (n < 1024 * 1024) return "under 1 MB";
  if (n < 1024 * 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(1)} MB`;
  return `${(n / (1024 * 1024 * 1024)).toFixed(1)} GB`;
}

/** One row's size line from the PC's `rows`. */
export function rowSize(rows, key) {
  const row = rows && rows[key];
  if (!row) return "";
  return row.count ? `${sizeWords(row.bytes)} now.` : "Nothing to clear now.";
}

/** The ticked categories to send, in drawn order. */
export function picked(ticked) {
  return ROWS.filter((row) => ticked.has(row.key)).map((row) => row.key);
}

/** The line after the PC answered the request. */
export function answerWords(out) {
  if (!out || typeof out !== "object") return "Atlas did not answer. Try again.";
  if (out.nothing_to_clear) return "There is nothing safe to clear in what you ticked.";
  if (out.waiting) {
    const more = Number(out.remaining_count) > 0
      ? ` A card can list only so much: ${out.remaining_count} more are left for next time.`
      : "";
    return `Waiting for your approval on the PC.${more}`;
  }
  return String(out.message || "Done.");
}
