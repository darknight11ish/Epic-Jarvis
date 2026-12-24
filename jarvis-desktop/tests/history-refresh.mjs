/**
 * The History tab keeps itself up to date (field test of 2026-12-21: a chat
 * started on the phone never appeared until Refresh was pressed). Nothing
 * pushes chat writes to this window, so brain.js must re-read on a timer and
 * when the window is looked at again. A source check: brain.js needs a real
 * browser to run.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const brain = readFileSync(new URL("../src/brain.js", import.meta.url), "utf8").replace(/\r\n/g, "\n");
assert.match(brain, /function rereadHistoryIfShowing\(\) \{\n {2}if \(state\.view === "history" && !document\.hidden\) renderHistory\(\);/);
assert.match(brain, /setInterval\(rereadHistoryIfShowing, HISTORY_READ_MS\)/);
assert.match(brain, /window\.addEventListener\("focus", rereadHistoryIfShowing\)/);
assert.match(brain, /document\.addEventListener\("visibilitychange", rereadHistoryIfShowing\)/);
console.log("history-refresh: 4 checks passed");
