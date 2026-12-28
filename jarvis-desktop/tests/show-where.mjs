/**
 * "Show me where to click" on the desktop (2026-12-13; src/show-where-settings.js,
 * src/show-where.html, src-tauri/src/show_where.rs, backend/jarvis_show_where.py).
 *
 * What must hold:
 * - the card draws the switch the PC sent, and an answer with no switch is
 *   never drawn as off;
 * - a PC without the route shows MISSING, byte for byte the Rust copy;
 * - a change sends ONE nested `change` with the switch, and the page never asks
 *   for a find;
 * - the outline page has no script and no words, and stream.rs hands the PC's
 *   `show_where` event to show_where.rs, which makes the frame click-through;
 * - CONTROL: both commands sit with the Settings window only.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { readShowWhere, MISSING } from "../src/show-where-settings.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");

const fails = [];
const check = (name, fn) => {
  try { fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

check("the switch is read as the PC sent it", () => {
  assert.deepEqual(readShowWhere({ ok: true, enabled: false, seconds: 8 }),
                   { available: true, enabled: false, point: null, targets: null, said: "" });
  assert.equal(readShowWhere({ enabled: true, said: "On." }).said, "On.");
});

check("an answer with no switch is not drawn as off", () => {
  assert.equal(readShowWhere({ ok: true }).available, false);
  assert.equal(readShowWhere(null).available, false);
});

check("an older PC shows the same sentence as Rust", () => {
  const v = readShowWhere({ available: false });
  assert.equal(v.why, MISSING);
  assert.ok(read("src-tauri/src/show_where.rs").includes(`"${MISSING}"`));
});

check("a change sends ONE nested change object, and the page never finds", () => {
  const js = read("src/show-where-settings.js");
  assert.ok(js.includes('invoke("set_show_where", { change })'));
  assert.equal(js.split('"set_show_where"').length - 1, 1, "exactly one write call site");
  assert.ok(!/what:|"find"/.test(js), "the page never asks for a find");
});

check("the outline page has no script and no words", () => {
  const html = read("src/show-where.html");
  assert.ok(!/<script/i.test(html));
  const body = html.split("<body>")[1].split("</body>")[0].replace(/<[^>]+>/g, "").trim();
  assert.equal(body, "");
});

check("the event reaches the frame, which clicks go through and captures skip", () => {
  const stream = read("src-tauri/src/stream.rs");
  assert.ok(stream.includes('"show_where" => crate::show_where::on_event(app, &event.data),'));
  const rs = read("src-tauri/src/show_where.rs");
  assert.ok(rs.includes("set_ignore_cursor_events(true)"));
  assert.ok(rs.includes(".content_protected(true)"));
  assert.ok(rs.includes(".focused(false)"));
  assert.ok(!/invoke|click\(/i.test(rs.replace(/\/\/.*$/gm, "")), "nothing is pressed");
});

check("both commands are granted to the Settings window, in build.rs and lib.rs", () => {
  const surfaces = read("src-tauri/permissions/surfaces.toml");
  const lib = read("src-tauri/src/lib.rs");
  const build = read("src-tauri/build.rs");
  for (const c of ["get_show_where", "set_show_where"]) {
    assert.ok(surfaces.includes(`"allow-${c.replace(/_/g, "-")}"`), c);
    assert.ok(lib.includes(`show_where::${c},`), c);
    assert.ok(build.includes(`"${c}",`), c);
  }
  const html = read("src/settings.html");
  assert.ok(html.includes('<section class="card" id="show-where" aria-label="Show me where to click settings">'));
  assert.ok(html.includes('src="show-where-settings.js"'));
});

const { layout } = await import("../src/screen-notes.js");

check("the notes page draws every note as text and places arrows", () => {
  const under = layout({ x: 200, y: 100, w: 80, h: 40, shape: "box" }, 2, 600);
  assert.deepEqual(under.box, { left: 100, top: 50, width: 40, height: 20 });
  assert.equal(under.arrow, null);
  assert.ok(under.note.top > 70);
  const over = layout({ x: 10, y: 560, w: 40, h: 30, shape: "arrow" }, 1, 600);
  assert.ok(over.note.top < 560 && over.arrow.up === false);
  assert.ok(!read("src/screen-notes.js").includes("innerHTML"));
});

check("the screen_notes event reaches Rust, and pointing has its own switch", () => {
  assert.ok(read("src-tauri/src/stream.rs").includes('"screen_notes" => crate::show_where::on_notes_event'));
  assert.equal(readShowWhere({ enabled: true }).point, null);
  assert.equal(readShowWhere({ enabled: true, point: false }).point, false);
});

if (fails.length) {
  console.log(`\n${fails.length} failed`);
  process.exit(1);
}
console.log("\nall passed");
