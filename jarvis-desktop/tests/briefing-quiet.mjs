/**
 * briefing-quiet.mjs - "Less of this" on a morning briefing section
 * (2026-12-13; jarvis_briefing_quiet.py, POST /api/briefing/quiet;
 * src/briefing.js, brain.js lessActions/setQuiet, src-tauri/src/brain/briefing.rs).
 *
 *     node tests/briefing-quiet.mjs
 *
 * Plain Node. What is checked:
 *   - the three lengths are 1, 7 and 30 days, the PC's own;
 *   - the approvals section and "What did I miss?" are never offered;
 *   - the PC's "quiet" list is read, bad rows dropped, and worded plainly;
 *   - readBriefing carries the list, and an older PC's briefing reads as none;
 *   - the page, the Rust command, the build list, the permission and the
 *     Brain window's set agree, and the route is /api/briefing/quiet;
 *   - the phone uses the same words.
 *
 * NOT proven here: the real bridge, a real PC, or how it looks (field-test row).
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");

const B = await import("../src/briefing.js");
let fails = 0;
const check = (name, fn) => {
  try { fn(); console.log(`ok    ${name}`); } catch (e) { fails++; console.log(`FAIL  ${name}\n      ${e.message}`); }
};

check("the three lengths are the PC's 1, 7 and 30 days", () => {
  assert.deepEqual(B.LESS_CHOICES.map((c) => c.days), [1, 7, 30]);
  assert.deepEqual(B.LESS_CHOICES.map((c) => c.label), ["For a day", "For a week", "For a month"]);
});

check("the approvals and What did I miss? are never offered", () => {
  assert.equal(B.canQuiet({ key: "news" }, { source: "now" }), true);
  assert.equal(B.canQuiet({ key: "approvals" }, { source: "now" }), false);
  assert.equal(B.canQuiet({ key: "news" }, { source: "missed" }), false);
  assert.equal(B.canQuiet({ key: "" }, {}), false);
  assert.equal(B.canQuiet(null, {}), false);
});

check("the PC's quiet list is read and bad rows are dropped", () => {
  const got = B.readQuiet([
    { key: "news", title: "News feeds", until: 1, until_words: "Saturday 19 December" },
    null, "x", { title: "no key" }, { key: "clashes" },
  ]);
  assert.deepEqual(got, [
    { key: "news", title: "News feeds", untilWords: "Saturday 19 December" },
    { key: "clashes", title: "clashes", untilWords: "" },
  ]);
  assert.deepEqual(B.readQuiet(undefined), []);
});

check("a hidden section is worded plainly", () => {
  assert.equal(B.quietLine({ title: "News feeds", untilWords: "tomorrow at 07:00" }),
    "News feeds, back tomorrow at 07:00");
  assert.equal(B.quietLine({ title: "News feeds", untilWords: "" }), "News feeds");
});

check("readBriefing carries the list; an older PC's briefing has none", () => {
  const with_ = B.readBriefing({ available: true, briefing: { id: "b1", sections: [],
    quiet: [{ key: "news", title: "News feeds", until_words: "tomorrow at 07:00" }] } });
  assert.equal(with_.briefing.quiet.length, 1);
  const without = B.readBriefing({ available: true, briefing: { id: "b1", sections: [] } });
  assert.deepEqual(without.briefing.quiet, []);
});

check("the page, the command, the build list and the permission agree", () => {
  const brain = read("src/brain.js");
  const rust = read("src-tauri/src/brain/briefing.rs");
  const lib = read("src-tauri/src/lib.rs");
  const build = read("src-tauri/build.rs");
  const surfaces = read("src-tauri/permissions/surfaces.toml");
  const caps = read("src-tauri/capabilities/brain.json");
  assert.ok(brain.includes('invoke("set_briefing_quiet"'), "brain.js asks set_briefing_quiet");
  assert.ok(rust.includes("pub async fn set_briefing_quiet("), "the Rust command exists");
  assert.ok(rust.includes('"/api/briefing/quiet"'), "it posts to /api/briefing/quiet");
  assert.ok(lib.includes("brain::briefing::set_briefing_quiet"), "it is registered");
  assert.ok(build.includes('"set_briefing_quiet"'), "it is on the build list");
  const set = surfaces.slice(surfaces.indexOf('identifier = "brain-briefing"'));
  assert.ok(set.slice(0, set.indexOf("]")).includes('"allow-set-briefing-quiet"'),
    "the brain-briefing set allows it");
  assert.ok(caps.includes('"brain-briefing"'), "the Brain window has that set");
});

check("the phone says the same words", () => {
  const kt = read("../jarvis-client/app/src/main/java/com/jarvis/client/net/Briefing.kt");
  for (const words of [B.LESS_LABEL, B.LESS_CANCEL, B.QUIET_HEADING, B.QUIET_SHOW,
    ...B.LESS_CHOICES.map((c) => c.label)]) {
    assert.ok(kt.includes(`"${words}"`), `Briefing.kt has "${words}"`);
  }
});

if (fails) {
  console.log(`\n${fails} failed`);
  process.exit(1);
}
console.log("\nall passed");
