/**
 * "Routines" on the desktop (2026-12-13; src/routines-settings.js,
 * src-tauri/src/routines.rs, backend/jarvis_routines.py).
 *
 * What must hold:
 * - the card draws each routine the PC sent, with its steps in order, and
 *   drops one with no name or no steps list;
 * - a PC without the route shows MISSING, byte for byte the Rust copy;
 * - a change sends ONE nested `change` - the switch or one delete - and the
 *   page never saves a routine;
 * - CONTROL: both commands sit with the Settings window only.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { readRoutines, routineLine, MISSING } from "../src/routines-settings.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");

const fails = [];
const check = (name, fn) => {
  try { fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

const VIEW = {
  ok: true,
  enabled: true,
  routines: [{ name: "movie night", steps: ["turn on quiet hours", "set a timer for 2 hours"] }],
};

check("the routines and the switch are read as the PC sent them", () => {
  const v = readRoutines(VIEW);
  assert.equal(v.available, true);
  assert.equal(v.enabled, true);
  assert.equal(v.routines[0].name, "movie night");
  assert.equal(routineLine(v.routines[0]), '"movie night": turn on quiet hours, then set a timer for 2 hours');
});

check("half a routine is dropped, never drawn", () => {
  const v = readRoutines({ enabled: false, routines: [{ name: "x" }, { steps: [] }, { name: "", steps: ["a"] }] });
  assert.deepEqual(v.routines, []);
  assert.equal(v.enabled, false);
});

check("an answer with no switch is not drawn as off", () => {
  assert.equal(readRoutines({ routines: [] }).available, false);
});

check("an older PC shows the same sentence as Rust", () => {
  const v = readRoutines({ available: false });
  assert.equal(v.available, false);
  assert.equal(v.why, MISSING);
  assert.ok(read("src-tauri/src/routines.rs").includes(`"${MISSING}"`));
});

check("a change sends ONE nested change object, and nothing saves a routine", () => {
  const js = read("src/routines-settings.js");
  assert.ok(js.includes('invoke("set_routines", { change })'));
  assert.equal(js.split('"set_routines"').length - 1, 1, "exactly one write call site");
  assert.ok(!/save|steps:\s*\[/.test(js.replace(/\/\*\*[\s\S]*?\*\//g, "").replace(/\/\/.*$/gm, "")), "the page never saves");
});

check("both commands are granted to the Settings window, in build.rs and lib.rs", () => {
  const surfaces = read("src-tauri/permissions/surfaces.toml");
  const lib = read("src-tauri/src/lib.rs");
  const build = read("src-tauri/build.rs");
  for (const c of ["get_routines", "set_routines"]) {
    assert.ok(surfaces.includes(`"allow-${c.replace(/_/g, "-")}"`), c);
    assert.ok(lib.includes(`routines::${c},`), c);
    assert.ok(build.includes(`"${c}",`), c);
  }
  const html = read("src/settings.html");
  assert.ok(html.includes('<section class="card" id="routines" aria-label="Routines settings">'));
  assert.ok(html.includes('src="routines-settings.js"'));
});

if (fails.length) {
  console.log(`\n${fails.length} failed`);
  process.exit(1);
}
console.log("\nall passed");
