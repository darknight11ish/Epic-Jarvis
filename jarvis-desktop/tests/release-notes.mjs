/**
 * "What changed in the update?" - the release-notes half.
 *
 *     node tests/release-notes.mjs
 *
 * `scripts/release-notes.mjs` builds the one text that Settings -> Updates,
 * the chat answer and the release page all show. Pinned here: New, Fixed and
 * Known problems, whole lines only (left-out ones are counted), and short
 * enough that chat never cuts it.
 */
import assert from "node:assert/strict";
import { buildNotes, knownProblems, MAX_CHARS, NOTHING }
  from "../scripts/release-notes.mjs";

const fails = [];
const check = (name, fn) => {
  try {
    fn();
    console.log(`ok    ${name}`);
  } catch (e) {
    fails.push(name);
    console.log(`FAIL  ${name}\n      ${e.message}`);
  }
};
const base = { version: "0.2.320", commit: "0c15f81" };

check("the three lists, in order", () => {
  const notes = buildNotes({
    ...base, groups: { new: ["A new thing"], fixed: ["A mended thing"] },
    known: ["A known snag."],
  });
  assert.equal(notes, "Atlas Desktop 0.2.320\n\nNew\n- A new thing\n\n" +
    "Fixed\n- A mended thing\n\nKnown problems\n- A known snag.");
});

check("nothing new is said plainly", () => {
  assert.ok(buildNotes(base).includes(NOTHING));
});

check("a long list keeps whole lines, counts the rest, and fits", () => {
  const many = (w) => Array.from({ length: 30 }, (_, i) =>
    `${w} number ${i} with enough words to take up room`);
  const notes = buildNotes({
    ...base, groups: { new: many("New"), fixed: many("Fixed") },
    known: ["A known snag."],
  });
  assert.ok(notes.length <= MAX_CHARS, String(notes.length));
  for (const line of notes.split("\n").filter((l) => / number /.test(l))) {
    assert.match(line, /take up room$/);
  }
  assert.equal((notes.match(/- And \d+ more\./g) || []).length, 2);
  assert.ok(notes.endsWith("- A known snag."));
});

check("known problems are read from their own heading only", () => {
  const md = "# T\n- not this\n## Windows\n- one\n## Android\n- two\n";
  assert.deepEqual(knownProblems(md, "Windows"), ["one"]);
  assert.deepEqual(knownProblems(md, "Android"), ["two"]);
  assert.deepEqual(knownProblems("", "Windows"), []);
});

check("a bad version or commit is refused", () => {
  assert.throws(() => buildNotes({ ...base, version: "latest" }));
  assert.throws(() => buildNotes({ ...base, commit: "nope" }));
});

if (fails.length) {
  console.log(`\n${fails.length} failed`);
  process.exit(1);
}
console.log("\nall passed");
