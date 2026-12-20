/**
 * "Hands off, you take over" on the desktop (2026-12-19; src/hands-off-settings.js,
 * src-tauri/src/hands_off.rs, backend/jarvis_hands_off.py).
 *
 * What must hold:
 * - the card draws the switch and the after-takeover choice the PC sent, and an
 *   answer with no switch, or an after word this app does not know, is never
 *   drawn as off;
 * - a PC without the route shows MISSING, byte for byte the Rust copy;
 * - a change sends ONE nested `change`, and the page offers exactly the two
 *   after-takeover words Rust accepts;
 * - CONTROL: both commands sit with the Settings window only.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { readHandsOff, MISSING, AFTER } from "../src/hands-off-settings.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");

const fails = [];
const check = (name, fn) => {
  try { fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

check("the switch and the choice are read as the PC sent them", () => {
  assert.deepEqual(readHandsOff({ ok: true, enabled: false, after: "ask" }),
                   { available: true, enabled: false, after: "ask", said: "" });
  assert.equal(readHandsOff({ enabled: true, after: "resume", said: "On." }).said, "On.");
});

check("an answer with no switch, or an unknown after word, is not drawn", () => {
  assert.equal(readHandsOff({ ok: true, after: "ask" }).available, false);
  assert.equal(readHandsOff({ ok: true, enabled: true, after: "later" }).available, false);
  assert.equal(readHandsOff(null).available, false);
});

check("an older PC shows the same sentence as Rust", () => {
  const v = readHandsOff({ available: false });
  assert.equal(v.why, MISSING);
  assert.ok(read("src-tauri/src/hands_off.rs").includes(`"${MISSING}"`));
});

check("a change sends ONE nested change object, with the two words Rust knows", () => {
  const js = read("src/hands-off-settings.js");
  assert.ok(js.includes('invoke("set_hands_off", { change })'));
  assert.equal(js.split('"set_hands_off"').length - 1, 1, "exactly one write call site");
  assert.deepEqual(AFTER.map((c) => c.id), ["ask", "resume"]);
  assert.ok(read("src-tauri/src/hands_off.rs").includes('const AFTER_CHOICES: [&str; 2] = ["ask", "resume"];'));
});

check("both commands are granted to the Settings window, in build.rs and lib.rs", () => {
  const surfaces = read("src-tauri/permissions/surfaces.toml");
  const lib = read("src-tauri/src/lib.rs");
  const build = read("src-tauri/build.rs");
  for (const c of ["get_hands_off", "set_hands_off"]) {
    assert.ok(surfaces.includes(`"allow-${c.replace(/_/g, "-")}"`), c);
    assert.ok(lib.includes(`hands_off::${c},`), c);
    assert.ok(build.includes(`"${c}",`), c);
  }
  const html = read("src/settings.html");
  assert.ok(html.includes('<section class="card" id="hands-off" aria-label="Hands off, you take over settings">'));
  assert.ok(html.includes('src="hands-off-settings.js"'));
});

if (fails.length) {
  console.log(`\n${fails.length} failed`);
  process.exit(1);
}
console.log("\nall passed");
