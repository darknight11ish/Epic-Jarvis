/**
 * Atlas Live's cloud and speak-up options in Settings (2026-12-19;
 * src/live-cloud-settings.js). The module draws nothing outside a page, so
 * its two pure helpers are imported and checked, and the page and the Rust
 * commands are read to prove they agree.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { groupsOf, problemWords } from "../src/live-cloud-settings.js";

const here = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(here, "..", p), "utf8");

const state = {
  settings: [
    { id: "brain", label: "Live's cloud brain", choice: "local",
      choices: [{ id: "local", words: "This PC only" }, { id: "free", words: "Free cloud brain (words only)" }] },
    { id: "broken" },
  ],
  wired: false,
  wired_words: "Saved. Live turns don't use this yet: the next Atlas update connects it.",
};
assert.deepEqual(groupsOf(state).map((g) => g.id), ["brain"], "a group without choices is not drawn");
assert.deepEqual(groupsOf({ available: false }), [], "a missing module draws no groups");
assert.deepEqual(groupsOf(null), []);
assert.equal(problemWords(new Error("command set_live_cloud not allowed")),
  "Try again in a moment, or restart Atlas Desktop.", "a raw permission error is not shown");
assert.equal(problemWords("Not changed."), "Not changed.", "the PC's own sentence is shown");

const page = read("src/settings.html");
for (const id of ["lc-groups", "lc-status", "lc-wired"]) {
  assert.ok(page.includes(`id="${id}"`), `settings.html has #${id}`);
}
assert.ok(page.includes('src="live-cloud-settings.js"'), "settings.html loads the module");
const js = read("src/live-cloud-settings.js");
assert.ok(js.includes('invoke("get_live_cloud")') && js.includes('invoke("set_live_cloud"'),
  "the page uses the two commands");
const rs = read("src-tauri/src/live_cloud.rs");
assert.ok(rs.includes('"/api/live/cloud"'), "the Rust commands use the agreed route");
console.log("live-cloud-settings: ok");
