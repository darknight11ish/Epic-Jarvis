/* Deleting a chat on the desktop raises the PC's approval card (2026-12-08).
 * The answer to the delete is 202 `waiting`: the chat is NOT gone yet, so no
 * window may say "deleted", drop the row, or forget a ticked fact for it.
 * Pure source and word checks - no browser. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { deleteDoneWords, deleteWaitingWords } from "../src/history-view.js";

const SRC = join(dirname(fileURLToPath(import.meta.url)), "..", "src");
const BRAIN = readFileSync(join(SRC, "brain.js"), "utf8");
const HUD = readFileSync(join(SRC, "hud-history.js"), "utf8");
const fails = [];
function check(name, fn) {
  try { fn(); console.log(`ok   ${name}`); } catch (e) { fails.push(name); console.log(`FAIL ${name}\n     ${e.message}`); }
}

check("the waiting words never say it was deleted", () => {
  const w = deleteWaitingWords();
  assert.match(w, /Waiting for your OK/);
  assert.ok(!/Deleted from this PC/.test(w));
  assert.notEqual(w, deleteDoneWords({}));
});

check("the Brain keeps the row and forgets nothing while the card waits", () => {
  const at = BRAIN.indexOf("out.waiting === true");
  assert.ok(at > 0, "the Brain does not read `waiting`");
  const branch = BRAIN.slice(at, BRAIN.indexOf("let forgot = 0;", at));
  assert.match(branch, /deleteWaitingWords\(/);
  // The ticked facts went with the delete; the PC forgets them on the yes
  // (chat-delete-facts.mjs). So this branch stops before the loop below.
  assert.match(branch, /return;/, "the waiting branch must stop before forgetting facts");
  assert.ok(!/brain_memory_forget|chats\.rows\s*=/.test(branch));
});

check("the HUD sidebar says waiting, refreshes, and starts no new chat", () => {
  const at = HUD.indexOf('action === "delete" && result && result.waiting === true');
  assert.ok(at > 0, "the sidebar does not read `waiting`");
  const branch = HUD.slice(at, at + 400);
  assert.match(branch, /return false;/);
  assert.match(branch, /refresh\(\);/);
});

check("both windows post the carded route, not the uncarded one", () => {
  assert.ok(HUD.includes('delete: "/api/conversations/clear"'));
  assert.ok(!HUD.includes("/api/history/delete"));
});

console.log(fails.length ? `\n${fails.length} failed: ${fails.join(", ")}` : "\nchat delete asks for the card and never claims a delete early");
process.exit(fails.length ? 1 : 0);
