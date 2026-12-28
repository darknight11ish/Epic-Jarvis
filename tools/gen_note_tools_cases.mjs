/**
 * What the desktop's note buttons and templates (jarvis-desktop/src/notes.js)
 * do, written down for the phone's test (NoteToolsTest.kt), so the two apps
 * change a note the same way.
 *
 *   node tools/gen_note_tools_cases.mjs            write the cases
 *   node tools/gen_note_tools_cases.mjs --check    fail if they are out of date
 */
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  TOOLBAR, BUILTIN_TEMPLATES, applyMarkdownEdit, fillTemplate, noteCounts, vaultTemplateFiles,
} from "../jarvis-desktop/src/notes.js";

const OUT = join(dirname(fileURLToPath(import.meta.url)), "..", "jarvis-client", "app", "src", "test",
  "resources", "contract", "note-tools-cases.json");

const TEXTS = [
  "", "word", "one two\nthree four\nfive", "- a\n- b", "> q\n> r", "1. a\n2. b", "## Head\nbody",
  "tail\n", "a\n\nb",
];
const NOW = new Date(2026, 9, 31, 17, 58);

const edits = [];
for (const text of TEXTS) {
  const n = text.length;
  const spots = [[0, 0], [n, n], [0, n], [1, 3], [Math.max(0, n - 2), n]];
  for (const [start, end] of spots) {
    if (start > n || end > n) continue;
    for (const { action } of TOOLBAR) {
      const r = applyMarkdownEdit(text, start, end, action, { now: NOW });
      edits.push([text, start, end, action, r.text, r.selectionStart, r.selectionEnd]);
    }
  }
}

const counts = [];
for (const text of ["", "one", "  two  words ", "a\u00a0b\tc\nd", "héllo wörld"]) {
  for (const [start, end] of [[0, 0], [0, text.length]]) {
    const c = noteCounts(text, start, end);
    counts.push([text, start, end, c.words, c.chars, c.selectedWords, c.selectedChars]);
  }
}

const listed = [
  ["Templates/Daily.md", "Daily"], ["a/templates/x.md", ""], ["Templates/pic.png", "pic"],
  ["notes/Templates.md", "Templates"], ["TEMPLATES/y.MD", "Why"], ["other/z.md", "z"],
].map(([path, title]) => ({ path, title }));

const cases = {
  now: "2026-10-31 17:58",
  toolbar: TOOLBAR.map((t) => [t.action, t.label, t.aria]),
  templates: BUILTIN_TEMPLATES.map((t) => [t.id, t.label, t.body]),
  filled: BUILTIN_TEMPLATES.map((t) => fillTemplate(t.body, { date: "2026-10-31 17:58", title: "Plan" })),
  edits,
  counts,
  listed: listed.map((n) => [n.path, n.title]),
  vault: vaultTemplateFiles(listed).map((n) => [n.path, n.label]),
};

const text = JSON.stringify(cases) + "\n";
if (process.argv.includes("--check")) {
  let have = "";
  try { have = readFileSync(OUT, "utf8"); } catch { /* missing */ }
  if (have !== text) {
    console.error("note-tools-cases.json is out of date: node tools/gen_note_tools_cases.mjs");
    process.exit(1);
  }
  console.log("note tool cases are up to date");
} else {
  writeFileSync(OUT, text);
  console.log(`wrote ${edits.length} edits`);
}
