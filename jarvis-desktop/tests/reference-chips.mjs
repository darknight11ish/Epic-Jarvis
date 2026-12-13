/**
 * Reference chips (2026-12-12, the owner's UI idea 7): the files, remembered
 * names and reminders the last few messages mentioned show as small buttons
 * above the typing box; a tap adds the thing to what is being typed.
 *
 * - refChips (between the REF-CHIPS markers in jarvis_hud.html) is run for real
 *   against contract/reference-chips-cases.json, the same cases the phone's
 *   ReferenceChipsTest reads, so both apps make the same chips.
 * - The wiring is pinned: the chip row sits above the box, chips refresh after
 *   each answer, a tap only fills the box (nothing is sent), names come only
 *   from the brain map's "entity" dots and never while the private lists are
 *   hidden, and hiding clears the row.
 *
 * Browser-free on purpose, like calm-mode.mjs.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { PREFS } from "../src/ui-prefs.js";

const root = new URL("../../", import.meta.url);
const read = (rel) => readFileSync(new URL(rel, root), "utf8");
const hud = read("jarvis-desktop/src/jarvis_hud.html");
const cases = JSON.parse(read("contract/reference-chips-cases.json"));

for (const copy of ["backend/jarvis_hud.html", "jarvis-backend/jarvis_hud.html"]) {
  assert.equal(read(copy), hud, `${copy} is the same page`);
}

// ---- the pure rule, against the shared cases ------------------------------------
const a = hud.indexOf("/*REF-CHIPS-BEGIN*/");
const b = hud.indexOf("/*REF-CHIPS-END*/");
assert.ok(a > 0 && b > a, "the main window carries the chip rule between its markers");
// eslint-disable-next-line no-new-func
const got = new Function(hud.slice(a, b) +
  "\nreturn { refChips, REF_LOOK_BACK, REF_MAX_CHIPS, REF_LABEL_MAX };")();
assert.equal(got.REF_LOOK_BACK, cases.look_back, "same look-back as the cases");
assert.equal(got.REF_MAX_CHIPS, cases.max_chips, "same chip limit as the cases");
assert.equal(got.REF_LABEL_MAX, cases.label_max, "same label limit as the cases");
assert.ok(cases.cases.length >= 10, "the case file is not empty");
for (const c of cases.cases) {
  assert.deepEqual(got.refChips(c.texts, c.names, c.reminders), c.chips, c.name);
}
console.log(`ok    ${cases.cases.length} shared cases make the same chips`);

// ---- the switch ------------------------------------------------------------------
const row = PREFS.reference_chips;
assert.ok(row && row.on === true, "Reference chips has its own switch, on by default");
assert.match(hud, /reference_chips: true/, "the main window knows the switch's default");
assert.match(hud, /if\(!uiPref\("reference_chips"\)\)\{ refHide\(\); return; \}/,
  "with the switch off, the row stays empty");
console.log("ok    the switch turns the chips off");

// ---- the wiring ------------------------------------------------------------------
const box = hud.indexOf('id="ref-chips"');
const input = hud.indexOf('<textarea id="input"');
assert.ok(box > 0 && box < input, "the chip row sits right above the typing box");
assert.match(hud, /offerAnswerButtons\(shownNode, turnButtons\);\n\s+refreshRefChips\(\);/,
  "the chips refresh after each answer");
const wire = hud.slice(hud.indexOf("async function refreshRefChips"), hud.indexOf("/*PLAN-STEPS-BEGIN*/"));
assert.match(wire, /n\.group === "entity"/, "names come only from remembered names, not facts or documents");
assert.match(wire, /g\.hidden !== true/, "no names while the private lists are hidden");
assert.match(wire, /data\.hidden !== true/, "no reminder words while the schedule is hidden");
assert.match(wire, /!j\.hidden/, "a reminder the PC hid gives no chip");
assert.match(wire, /j\.state === "active"/, "only reminders still to come");
const ins = hud.slice(hud.indexOf("function refInsert"), hud.indexOf("async function refreshRefChips"));
assert.doesNotMatch(ins, /send\(|click\(\)|submit/, "a tap only fills the box; nothing is sent");
assert.match(hud, /S\.graph = \{ nodes: \[\], links: \[\], hidden: true \};\n\s+\$\("gsearch"\)\.value = "";\n\s+refHide\(\);/,
  "hiding the private lists clears the chips too");
console.log("ok    the chips sit above the box, refresh after answers, and never send");
