/**
 * "Search everywhere" on the desktop (2026-12-13; src/search-everywhere-settings.js,
 * src-tauri/src/search_everywhere.rs, backend/jarvis_search_everywhere.py).
 *
 * What must hold:
 * - the card draws one switch per place the PC sent, with the PC's own label,
 *   and drops a row with no id or no true/false `on`;
 * - a PC without the route shows MISSING, byte for byte the Rust copy;
 * - a change sends ONE nested `change: {source, on}`;
 * - CONTROL: both commands sit with the Settings window only.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { readSearchEverywhere, changedLine, MISSING } from "../src/search-everywhere-settings.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");

const fails = [];
const check = (name, fn) => {
  try { fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

const VIEW = {
  ok: true,
  sources: [
    { id: "chats", label: "Old chats", on: true },
    { id: "facts", label: "Saved facts", on: true },
    { id: "files", label: "Files", on: false },
    { id: "notes", label: "Notes", on: true },
  ],
};

check("the four places are read in the PC's order, with its labels", () => {
  const v = readSearchEverywhere(VIEW);
  assert.equal(v.available, true);
  assert.deepEqual(v.sources.map((s) => s.id), ["chats", "facts", "files", "notes"]);
  assert.equal(v.sources[2].on, false);
  assert.equal(v.sources[0].label, "Old chats");
});

check("half a row is dropped, never drawn", () => {
  const v = readSearchEverywhere({ sources: [{ id: "chats" }, { on: true }, { id: "notes", on: "yes" }] });
  assert.deepEqual(v.sources, []);
});

check("an older PC shows the same sentence as Rust", () => {
  const v = readSearchEverywhere({ available: false });
  assert.equal(v.available, false);
  assert.equal(v.why, MISSING);
  assert.ok(read("src-tauri/src/search_everywhere.rs").includes(`"${MISSING}"`));
});

check("the line after a change is the PC's own when it sent one", () => {
  assert.equal(changedLine({ said: "Files are left out.", sources: [] }, "files", false), "Files are left out.");
  const out = readSearchEverywhere(VIEW);
  assert.match(changedLine(out, "files", false), /^Files: left out/);
});

check("a change sends ONE nested change object", () => {
  const js = read("src/search-everywhere-settings.js");
  assert.ok(js.includes('invoke("set_search_everywhere", { change: { source, on } })'));
  assert.equal(js.split('"set_search_everywhere"').length - 1, 1, "exactly one write call site");
});

check("both commands are granted to the Settings window, in build.rs and lib.rs", () => {
  const surfaces = read("src-tauri/permissions/surfaces.toml");
  const lib = read("src-tauri/src/lib.rs");
  const build = read("src-tauri/build.rs");
  for (const c of ["get_search_everywhere", "set_search_everywhere"]) {
    assert.ok(surfaces.includes(`"allow-${c.replace(/_/g, "-")}"`), c);
    assert.ok(lib.includes(`search_everywhere::${c},`), c);
    assert.ok(build.includes(`"${c}",`), c);
  }
  const html = read("src/settings.html");
  assert.ok(html.includes('<section class="card" id="search-everywhere">'));
  assert.ok(html.includes('src="search-everywhere-settings.js"'));
});

if (fails.length) {
  console.log(`\n${fails.length} failed`);
  process.exit(1);
}
console.log("\nall passed");
