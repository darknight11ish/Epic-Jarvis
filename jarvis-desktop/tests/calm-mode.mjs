/**
 * Calm mode (2026-12-12, the owner's UI idea 6): after a few quiet minutes the
 * main window shows only its face, one line about what's next, and the fixed
 * Stop everything button. Any key or mouse move brings everything back.
 *
 * - calmMayStart and calmNextLine (between the CALM markers in
 *   jarvis_hud.html) are run for real here: when calm may start, and the one
 *   line it shows (soonest timer, alarm or reminder; never words the PC hid).
 * - ui-prefs.js keeps the wait, with the same limits as the sentence.
 * - The ways in are pinned: the Settings switch and its wait, "calm mode after
 *   10 minutes", "go calm", and the Atlas bar's hand-off.
 * - What it must never hide is pinned too: the Stop everything button stays
 *   visible, and a waiting card ends calm.
 *
 * Browser-free on purpose, like did-timeline.mjs.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  PREFS, CALM_MINUTES_KEY, CALM_MINUTES_DEFAULT, CALM_MINUTE_CHOICES,
  readCalmMinutes, saveCalmMinutes, fromRoute,
} from "../src/ui-prefs.js";

const root = new URL("../../", import.meta.url);
const read = (rel) => readFileSync(new URL(rel, root), "utf8");
const hud = read("jarvis-desktop/src/jarvis_hud.html");

for (const copy of ["backend/jarvis_hud.html", "jarvis-backend/jarvis_hud.html"]) {
  assert.equal(read(copy), hud, `${copy} is the same page`);
}

// ---- the pure rules -------------------------------------------------------------
const a = hud.indexOf("/*CALM-BEGIN*/");
const b = hud.indexOf("/*CALM-END*/");
assert.ok(a > 0 && b > a, "the main window carries the calm rules between their markers");
// eslint-disable-next-line no-new-func
const { calmMayStart, calmNextLine } = new Function(hud.slice(a, b) + "\nreturn { calmMayStart, calmNextLine };")();

const quiet = { state: "idle", cardWaiting: false, typing: false, editing: false, dialogOpen: false, online: true };
assert.equal(calmMayStart(quiet), true, "a quiet, idle window may go calm");
assert.equal(calmMayStart({ ...quiet, online: null }), true, "a page not yet told it is online may go calm");
for (const [what, now] of [
  ["listening", { ...quiet, state: "listening" }],
  ["thinking", { ...quiet, state: "thinking" }],
  ["speaking", { ...quiet, state: "speaking" }],
  ["a card waiting", { ...quiet, cardWaiting: true }],
  ["words in the box", { ...quiet, typing: true }],
  ["Edit HUD open", { ...quiet, editing: true }],
  ["a dialog open", { ...quiet, dialogOpen: true }],
  ["offline", { ...quiet, online: false }],
]) {
  assert.equal(calmMayStart(now), false, `no calm with ${what}`);
}
assert.equal(calmMayStart(null), false);
console.log("ok    calm starts only when nothing is going on");

const now = 1_800_000_000_000;
const t = now / 1000;
assert.equal(calmNextLine([], now), "Nothing coming up.");
assert.equal(calmNextLine(null, now), "Nothing coming up.");
assert.equal(calmNextLine([
  { kind: "reminder", state: "active", text: "Call the dentist", due: t + 7200, when: "today at 3 PM" },
  { kind: "alarm", state: "active", text: "Wake up", due: t + 3600, when: "today at 2 PM" },
], now), "Next: Wake up, today at 2 PM", "the soonest one wins");
assert.equal(calmNextLine([
  { kind: "timer", state: "active", text: "Pasta", left: 241 },
  { kind: "alarm", state: "active", text: "Wake up", due: t + 3600, when: "today at 2 PM" },
], now), "Next: Pasta, 5 minutes left", "a timer counts from its time left");
assert.equal(calmNextLine([{ kind: "timer", state: "active", text: "", left: 20 }], now),
  "Next: a timer, 1 minute left");
assert.equal(calmNextLine([
  { kind: "reminder", state: "active", text: "Private words", hidden: true, due: t + 60, when: "in 1 minute" },
], now), "Next: a reminder, in 1 minute", "words the PC hid are never shown");
assert.equal(calmNextLine([
  { kind: "reminder", state: "paused", text: "Paused one", due: t + 60, when: "soon" },
  { kind: "todo", state: "active", text: "Buy milk", due: t + 30 },
  { kind: "tellme", state: "active", text: "Watch", due: t + 30 },
  { kind: "reminder", state: "active", text: "Long gone", due: t - 3600, when: "earlier" },
], now), "Nothing coming up.", "paused, to-dos, watches and the past are not what's next");
const long = calmNextLine([{ kind: "reminder", state: "active", text: "x".repeat(200), due: t + 60, when: "soon" }], now);
assert.ok(long.length <= 80 && long.endsWith("…"), "the line stays one short line");
console.log("ok    the one line is the soonest timer, alarm or reminder, and never hidden words");

// ---- the wait ------------------------------------------------------------------
class Store {
  constructor() { this.m = new Map(); }
  getItem(k) { return this.m.has(k) ? this.m.get(k) : null; }
  setItem(k, v) { this.m.set(k, String(v)); }
}
const store = new Store();
assert.equal(readCalmMinutes(store), CALM_MINUTES_DEFAULT);
assert.equal(saveCalmMinutes(10, store), 10);
assert.equal(readCalmMinutes(store), 10);
assert.equal(saveCalmMinutes(0, store), 10, "an odd wait keeps what was saved");
assert.equal(saveCalmMinutes(61, store), 10);
assert.equal(saveCalmMinutes("abc", store), 10);
store.setItem(CALM_MINUTES_KEY, "banana");
assert.equal(readCalmMinutes(store), CALM_MINUTES_DEFAULT);
assert.ok(CALM_MINUTE_CHOICES.includes(CALM_MINUTES_DEFAULT));
assert.equal(PREFS.calm_mode.on, true, "on by default, as the owner asked for it");
assert.deepEqual(fromRoute({ ui_pref: { key: "calm_mode", on: true, minutes: 10 } }), { key: "calm_mode", on: true, minutes: 10 });
assert.deepEqual(fromRoute({ ui_pref: { key: "calm_mode", on: true, minutes: 99 } }), { key: "calm_mode", on: true });
assert.deepEqual(fromRoute({ ui_pref: { key: "plan_preview", on: true, minutes: 10 } }), { key: "plan_preview", on: true });
assert.match(hud, /const CALM_MINUTES_KEY = "jarvis\.ui\.calm\.minutes";/, "the main window reads the same wait");
assert.match(hud, new RegExp(`const CALM_MINUTES_DEFAULT = ${CALM_MINUTES_DEFAULT};`));
console.log("ok    the wait saves, reads back and refuses anything odd");

// ---- ways in, and what calm never hides -----------------------------------------
const py = read("backend/jarvis_ui_prefs.py");
assert.match(py, new RegExp(`CALM_MINUTES_DEFAULT = ${CALM_MINUTES_DEFAULT}\\b`), "the backend's default wait is the same");
assert.match(py, new RegExp(`CALM_MINUTE_CHOICES = \\(${CALM_MINUTE_CHOICES.join(", ")}\\)`), "and the same choices");
assert.match(hud, /if\(route\.ui_pref\.key === "calm_mode"\) saveCalmMinutes\(route\.ui_pref\.minutes\);/);
assert.match(hud, /if\(route\.ui_show === "calm"\) calmNow\(\);/, "\"go calm\" in the main window");
const main = read("jarvis-desktop/src/main.js");
assert.match(main, /if \(uiPref && uiPref\.minutes\) saveCalmMinutes\(uiPref\.minutes\);/, "the bar saves the wait");
assert.match(main, /localStorage\.setItem\("jarvis\.ui\.calm\.now", String\(Date\.now\(\)\)\)/, "the bar hands \"go calm\" to the main window");
assert.match(hud, /e\.key !== "jarvis\.ui\.calm\.now"/, "and the main window hears it");
const settings = read("jarvis-desktop/src/ui-prefs-settings.js");
assert.match(settings, /select\.id = "calm-minutes";/, "Settings offers the wait under the switch");
assert.match(hud, /html\[data-calm="on"\] #hud-stop,/, "Stop everything stays visible in calm");
assert.match(hud, /cardWaiting: !!\(approvals && !approvals\.hidden && approvals\.childElementCount > 0\)/, "a waiting card is seen");
assert.match(hud, /if\(!calmMayStart\(now\)\) calmEnd\(\);/, "and ends calm at once");
for (const ev of ["pointermove", "pointerdown", "keydown", "wheel", "touchstart"]) {
  assert.ok(hud.includes(`"${ev}"`), `${ev} brings everything back`);
}
assert.match(hud, /<div id="calm-view" role="status" aria-live="polite"><\/div>/);
console.log("ok    the switch, the wait, \"go calm\" and the bar all reach it; Stop stays visible");
