/**
 * "Reading new things" on the desktop (2026-12-26; src/reading-new-settings.js,
 * src-tauri/src/reading_new.rs, backend/jarvis_reading_log.py).
 *
 * What must hold:
 * - the card draws the PC's own settings, choices and sources, and drops half
 *   a row;
 * - a PC without the route shows MISSING, byte for byte the Rust copy;
 * - the one write call sends ONE nested `change` object;
 * - "Forget" takes two presses;
 * - CONTROL: both commands sit with the Settings window only.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { readReading, readNotes, sourceLine, MISSING } from "../src/reading-new-settings.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");

const fails = [];
const check = (name, fn) => {
  try { fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

const VIEW = {
  ok: true,
  settings: [
    {
      key: "how_often",
      label: "How often Atlas looks for new things",
      value: "nightly",
      choices: [
        { id: "nightly", label: "Once a night, and when I ask", help: "Looks at night." },
        { id: "ask", label: "Only when I ask", help: "Nothing is read on its own." },
      ],
    },
  ],
  sources: [
    { id: "photos", label: "Photos", things: "photos", on: true, paused: false, read: 12,
      could_not_read: 1, older: 3, last_read: 100, leave_out: ["Holidays/Private"] },
  ],
};

check("the PC's own settings and sources are read", () => {
  const v = readReading(VIEW);
  assert.equal(v.available, true);
  assert.equal(v.settings[0].value, "nightly");
  assert.equal(v.settings[0].choices.length, 2);
  assert.deepEqual(v.sources[0].leaveOut, ["Holidays/Private"]);
});

check("half a row is dropped, never drawn", () => {
  const v = readReading({ settings: [{ key: "x", choices: [] }], sources: [{ id: "photos" }, { on: true }] });
  assert.deepEqual(v.settings, []);
  assert.deepEqual(v.sources, []);
});

check("an older PC shows the same sentence as Rust", () => {
  const v = readReading({ available: false });
  assert.equal(v.available, false);
  assert.equal(v.why, MISSING);
  assert.ok(read("src-tauri/src/reading_new.rs").includes(`"${MISSING}"`));
});

check("the PC's own sentence shows when its log cannot be opened", () => {
  const v = readReading({ ok: false, error: "The reading log has no key." });
  assert.equal(v.available, false);
  assert.equal(v.why, "The reading log has no key.");
});

check("a source's line says what was read", () => {
  const src = readReading(VIEW).sources[0];
  assert.equal(sourceLine(src, () => "today"),
    "12 photos read, 1 could not be read, 3 read with an older reader, last read today.");
  assert.equal(sourceLine({ ...src, on: false }), "Photos is off, so Atlas reads nothing from it.");
});

check("topic notes are read, and half a line is dropped", () => {
  const v = readNotes({ topics: [{ topic: "Garden", lines: [{ id: "a1", text: "Beds.", held: true }, { id: "" }] },
    { topic: "Empty", lines: [] }] });
  assert.equal(v.topics.length, 1);
  assert.equal(v.topics[0].lines.length, 1);
  assert.equal(v.topics[0].lines[0].held, true);
});

check("what to leave out is the PC's own words, and can be hidden", () => {
  const sources = [
    { id: "photos", on: true },
    { id: "email", on: false, leave_hint: "A sender to leave out, like news@shop.com" },
    { id: "chats", on: false, leave_hint: "" },
  ];
  const got = readReading({ settings: VIEW.settings, sources }).sources.map((s) => s.leaveHint);
  assert.deepEqual(got, [
    "A folder to leave out, like Holidays/Private",
    "A sender to leave out, like news@shop.com",
    "",
  ]);
  const js = read("src/reading-new-settings.js");
  assert.ok(js.includes('const NOTE_LISTS = ["chats", "email"];'));
  assert.ok(read("src-tauri/src/reading_new.rs").includes('"/api/email-notes"'));
});

check("one write call, one nested change, and forgetting takes two presses", () => {
  const js = read("src/reading-new-settings.js");
  assert.ok(js.includes('invoke("set_reading", { change: one })'));
  assert.ok(js.includes('invoke("change_chat_note", { change: one })'));
  assert.equal(js.split('"set_reading"').length - 1, 1, "exactly one write call site");
  assert.ok(js.includes("Press again to forget"));
  assert.equal(js.split('action: "forget"').length - 1, 1, "forget is sent from one place only");
});

check("both commands are granted to the Settings window, in build.rs and lib.rs", () => {
  const surfaces = read("src-tauri/permissions/surfaces.toml");
  const lib = read("src-tauri/src/lib.rs");
  const build = read("src-tauri/build.rs");
  for (const c of ["get_reading", "set_reading", "get_chat_notes", "change_chat_note"]) {
    assert.ok(surfaces.includes(`"allow-${c.replace(/_/g, "-")}"`), c);
    assert.ok(lib.includes(`reading_new::${c},`), c);
    assert.ok(build.includes(`"${c}",`), c);
  }
  const html = read("src/settings.html");
  assert.ok(html.includes('<section class="card" id="reading-new">'));
  assert.ok(html.includes('src="reading-new-settings.js"'));
});

if (fails.length) {
  console.log(`\n${fails.length} failed`);
  process.exit(1);
}
console.log("\nall passed");
