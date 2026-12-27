/**
 * modes.mjs - Brain -> Modes (src/modes.js) and the bar's mode label
 * (src/mode-chip.js).
 *
 *     node tests/modes.mjs
 *
 * Plain Node over a tiny fake page. What is checked:
 *   - loading only reads; nothing is written without a click;
 *   - the editor sends only what was chosen ("Leave as is" sends nothing);
 *   - a new mode needs a name; a built-in mode is never renamed;
 *   - the label shows only while a mode is on;
 *   - the pages, Rust, build list and permissions name the same two commands,
 *     and the colours match the PC's list.
 *
 * NOT proven here: the real bridge, a real PC, or how it looks.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");

globalThis.document = { getElementById: () => null };
const calls = [];
globalThis.__TAURI__ = { core: { invoke: async (cmd, args) => { calls.push([cmd, args]); return null; } } };

const M = await import("../src/modes.js");
const C = await import("../src/mode-chip.js");
let fails = 0;
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); } catch (e) { fails++; console.log(`FAIL  ${name}\n      ${e.message}`); }
};

await check("a page without the Modes block reads and writes nothing", () => {
  assert.deepEqual(calls, []);
});

await check("the editor sends only what was chosen", () => {
  assert.deepEqual(M.editorValues({ brevity: "concise", style: "", humor: "0", colour: "blue", tools_off: [] }),
    { brevity: "concise", humor: 0, colour: "blue" });
  assert.deepEqual(M.editorValues({ tools_off: ["web", "email"], preset: "coding" }),
    { preset: "coding", tools_off: ["web", "email"] });
});

await check("saving: a new mode needs a name, a built-in keeps its own", () => {
  assert.ok(M.saveBody({ isNew: true }, "  ", {}).why);
  assert.deepEqual(M.saveBody({ isNew: true }, " Gym ", { colour: "green" }).body,
    { action: "save", name: "gym", values: { colour: "green" } });
  assert.deepEqual(M.saveBody({ name: "study", builtin: true }, "other", {}).body,
    { action: "save", name: "study", values: {} });
  assert.equal(M.saveBody({ name: "gym", builtin: false }, "Lifting", {}).body.new_name, "lifting");
});

await check("the line under a mode's name", () => {
  assert.equal(M.summary({ lines: ["answer length: short", "model: the Coding model"] }),
    "answer length: short · model: the Coding model");
  assert.equal(M.summary({ lines: [], about: "your own" }), "your own");
});

await check("the bar label shows only while a mode is on", () => {
  assert.equal(C.chipFor({ active: null }), null);
  assert.equal(C.chipFor(null), null);
  assert.deepEqual(C.chipFor({ active: { title: "Work", colour: "green" } }), { label: "Work", colour: "green" });
});

await check("page, Rust, build list and permissions agree", () => {
  const brain = read("src/brain.html");
  for (const id of ["tab-modes", "view-modes", "modes-list", "modes-editor", "modes-new", "modes-status"]) {
    assert.ok(brain.includes(`id="${id}"`), id);
  }
  assert.ok(read("src/index.html").includes('id="mode-chip"'));
  for (const cmd of ["get_modes", "modes_change"]) {
    assert.ok(read("src-tauri/src/lib.rs").includes(`modes::${cmd}`), cmd);
    assert.ok(read("src-tauri/build.rs").includes(`"${cmd}"`), cmd);
    assert.ok(read("src-tauri/permissions/surfaces.toml").includes(`allow-${cmd.replace("_", "-")}`), cmd);
  }
  assert.ok(read("src-tauri/capabilities/brain.json").includes('"modes"'));
  assert.ok(read("src-tauri/capabilities/quickbar.json").includes('"modes-read"'));
  assert.ok(!read("src-tauri/capabilities/quickbar.json").includes('"modes"'));
});

await check("the colours are the PC's colours", () => {
  const py = readFileSync(join(HERE, "..", "..", "backend", "jarvis_modes.py"), "utf8");
  const colours = py.match(/^COLOURS = \(([^)]*)\)/m)[1].match(/"([a-z]+)"/g).map((s) => s.slice(1, -1));
  for (const css of ["src/brain.css", "src/style.css"]) {
    for (const c of colours) assert.ok(read(css).includes(`data-colour="${c}"`), `${css} ${c}`);
  }
});

if (fails) process.exit(1);
