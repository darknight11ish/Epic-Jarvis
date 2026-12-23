/**
 * Settings shows one short line and keeps the rest of an explanation behind
 * "More" (the owner found the screens wordy). Folding must never hide a
 * warning, lose words, or swallow something the page's own code fills in.
 */
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";

const html = readFileSync(new URL("../src/settings.html", import.meta.url), "utf8")
  .replace(/<!--[\s\S]*?-->/g, "");
const src = new URL("../src/", import.meta.url);
const js = readdirSync(src)
  .filter((f) => f.endsWith(".js") && f !== "three.min.js")
  .map((f) => readFileSync(new URL(f, src), "utf8"))
  .join("\n");

const words = (s) => s.replace(/<[^>]+>/g, "").replace(/\s+/g, " ").trim();
const FOLD = /<details class="more fold">\s*<summary>More<\/summary>([\s\S]*?)<\/details>/g;
const WHOLE = /<div class="folded">\s*<p class="(?:note|sub)[^"]*"[^>]*>([\s\S]*?)<\/p>\s*<details class="more fold">\s*<summary>More<\/summary>\s*<p class="note">([\s\S]*?)<\/p>\s*<\/details>\s*<\/div>/g;

const folds = [...html.matchAll(FOLD)];
const whole = [...html.matchAll(WHOLE)];
assert.ok(folds.length >= 30, `only ${folds.length} folds left`);
assert.equal(whole.length, folds.length,
  "every fold sits in .folded, straight after the short line it belongs to");
for (const [, shown, rest] of whole) {
  assert.ok(words(shown).length > 0 && words(rest).length > 0, "a fold with an empty half");
}

// Nothing the code fills in, hides or switches may sit behind "More".
for (const [, rest] of folds) {
  assert.doesNotMatch(rest, /\shidden\b|<input|<button|<select/, `a control is folded: ${words(rest)}`);
  for (const [, id] of rest.matchAll(/\sid="([^"]+)"/g)) {
    assert.ok(!js.includes(`"${id}"`), `#${id} is used by the page's code and is folded`);
  }
}

// Warnings and card sentences stay on screen without a tap.
const visible = words(html.replace(FOLD, ""));
for (const line of [
  "Nothing is removed until you confirm, and the removal asks on a card first.",
  "so read one before you send it to anybody.",
  "read them before you send them to anybody.",
  "Windows Hello asks first, and the key is shown once.",
  "that raises an approval card first",
  "Turning something off, or making it wait longer, asks Windows Hello first.",
  "nothing is set up until you approve the card.",
  "Adding a voice and switching to one each show you an approval card first.",
  "Nothing here installs, turns a skill on or saves an edit until you answer ONE card on this PC.",
  "so answers will not arrive again until you press Restart at the end.",
  "Running freely, or unblocking something, shows one approval card first.",
  "That raises one approval card plus Windows Hello",
  "Then quit Ollama",
  "because every service charges your account for each answer.",
]) {
  assert.ok(visible.includes(line), `folded out of sight: ${line}`);
}

console.log(`ok    ${folds.length} explanations are folded, and every warning is still on screen`);
