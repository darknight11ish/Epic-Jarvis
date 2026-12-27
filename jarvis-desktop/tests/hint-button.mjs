// The "?" button (hint-button.js): every page that asks for one has words for
// it, "off" hides it, and the page sets no inline style.
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { hintFor, hintsShown } from "../src/hint-button.js";

const src = new URL("../src/", import.meta.url);
const read = (f) => readFileSync(new URL(f, src), "utf8");
const hints = JSON.parse(read("hints.json"));

let pages = 0;
for (const f of readdirSync(src).filter((n) => n.endsWith(".html"))) {
  const m = read(f).match(/src="hint-button\.js" data-hint="([a-z]+)"/);
  if (!m) continue;
  pages += 1;
  assert.ok(hintFor(hints, m[1]), `${f}: no hint for "${m[1]}"`);
  assert.ok(read(f).includes('href="hint-button.css"'), `${f}: no stylesheet`);
}
assert.equal(pages, 5, "settings, brain, faces, features and make");

for (const h of hints) assert.ok(h.text && h.try && h.id, "a whole hint");
assert.equal(hintFor(hints, "nowhere"), null);
assert.equal(hintsShown("off", "daily"), false);
assert.equal(hintsShown("ask", "off"), true);
assert.equal(hintsShown(undefined, "off"), false, "the PC away keeps the last word");
assert.equal(hintsShown(undefined, null), true);
assert.ok(!/\.style\b|innerHTML/.test(read("hint-button.js")), "text only, no inline style");

console.log("hint button: passed");
