// Long explanations fold to three lines with "Show more" (long-text.js). Words
// about deleting or paying are never folded. No browser needed.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { LIMIT, shouldFold } from "../src/long-text.js";

const long = "Atlas keeps this on your PC. ".repeat(20);
assert.ok(long.length > LIMIT);
assert.equal(shouldFold(long), true, "a long plain note folds");
assert.equal(shouldFold("Short note."), false, "a short note is left alone");
for (const words of ["This cannot be undone.", "Atlas deletes the files.",
                     "Brave charges your card.", "It costs money.", "Warning: the link stays."]) {
  assert.equal(shouldFold(long + words), false, `never folded: ${words}`);
}
for (const page of ["settings", "brain", "onboarding", "features"]) {
  const html = readFileSync(new URL(`../src/${page}.html`, import.meta.url), "utf8");
  assert.ok(html.includes('src="long-text.js"') && html.includes('href="long-text.css"'),
    `${page}.html does not load the fold`);
}
console.log("ok: long notes fold; losing and paying words never do");
