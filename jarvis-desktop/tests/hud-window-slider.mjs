/**
 * The window slider on the desktop (2026-12-02) - a plain Node test.
 *
 * The real contract is `backend/fixtures/work_presets.json`: General carries a
 * `windows` block (measured stops, the PC's own chosen one). This reads that
 * file itself, so the desktop cannot drift from what the PC sends.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

import * as H from "../src/hud-presets.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const FIXTURE = JSON.parse(
  readFileSync(join(HERE, "..", "..", "backend", "fixtures", "work_presets.json"), "utf8"),
);
const js = readFileSync(join(HERE, "..", "src", "hud-presets.js"), "utf8");
let failed = 0;
function check(name, fn) {
  try { fn(); console.log(`ok   ${name}`); } catch (e) { failed += 1; console.log(`FAIL ${name}\n     ${e.message}`); }
}

check("General's row carries the PC's own measured stops, 64K chosen by default", () => {
  const rows = H.modelPresetRows(FIXTURE);
  const general = rows.find((r) => r.id === "general");
  assert.ok(general && general.windows, "General has no slider");
  assert.deepEqual(general.windows.stops.map((s) => s.label), ["32K", "64K", "128K"]);
  assert.equal(general.windows.chosen, 65536);
  assert.deepEqual(general.windows.stops.filter((s) => s.chosen).map((s) => s.ctx), [65536]);
  assert.ok(general.windows.stops.every((s) => s.words.length > 20), "a stop has no plain words");
});

check("a preset with no slider has no stops, and the PC's list is not guessed", () => {
  const rows = H.modelPresetRows(FIXTURE);
  const withSlider = ["general", "pictures", "general_uncensored", "coding"];
  for (const r of rows.filter((x) => !withSlider.includes(x.id))) assert.equal(r.windows, null, r.id);
  const labels = (id) => rows.find((x) => x.id === id).windows.stops.map((s) => s.label);
  assert.deepEqual(labels("coding"), ["32K", "48K", "64K", "96K", "128K"]);
  assert.deepEqual(labels("pictures"), ["32K", "48K", "64K", "128K", "256K"]);
  assert.deepEqual(labels("general_uncensored"), ["32K", "48K", "64K", "96K"]);
  assert.equal(H.windowStops({ windows: { rungs: [] } }), null);
  assert.equal(H.windowStops({ windows: { rungs: [{ label: "x" }, { ctx: "big" }] } }), null);
  assert.equal(H.windowStops({}), null);
});

check("the apply body adds ONE number only when a stop is picked", () => {
  assert.deepEqual(H.modelApplyBody("general"), { preset: "general" });
  assert.deepEqual(H.modelApplyBody("general", "", 65536), { preset: "general", context: 65536 });
  assert.deepEqual(H.modelApplyBody("general", undefined, 0), { preset: "general" });
  assert.deepEqual(H.modelApplyBody("general", undefined, "65536"), { preset: "general" });
  assert.deepEqual(H.modelApplyBody("cloud", "deepseek_api"), { preset: "cloud", provider: "deepseek_api" });
});

check("the click sends the stop's own number and the mark comes from the PC", () => {
  assert.match(js, /pickModelPreset\(row\.id, row\.title, "", stop\.ctx, stop\.label\)/);
  assert.match(js, /if \(stop\.chosen\) markChosen\(button, stop\.words\)/);
  assert.match(js, /applyFocusPresetOnPc\(win, id, provider, context\)/);
});

console.log(`\n${4 - failed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
