/**
 * Every element id in settings.html is used by ONE element.
 *
 * Why this exists (2026-12-03): the "Hands-free mode" card and the "When a
 * captcha stops Jarvis" card both used `hf-state`, `hf-body`, `hf-status` and
 * `hf-title`, and `document.getElementById` answers with the FIRST one in the
 * page. So the Hands-free code wrote into the captcha card, and the Hands-free
 * card sat on "Asking Jarvis…" for good. The Account secrets card and the Long
 * answers card shared `as-status` the same way.
 */
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";

const html = readFileSync(new URL("../src/settings.html", import.meta.url), "utf8")
  .replace(/<!--[\s\S]*?-->/g, "");
const seen = new Map();
for (const m of html.matchAll(/\sid="([^"]+)"/g)) seen.set(m[1], (seen.get(m[1]) || 0) + 1);
const twice = [...seen].filter(([, n]) => n > 1).map(([id]) => id);
assert.deepEqual(twice, [], `ids used by more than one element in settings.html: ${twice.join(", ")}`);
console.log("ok    every id in settings.html belongs to one element");
