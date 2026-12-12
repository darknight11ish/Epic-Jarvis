/**
 * The workout coach's style card on the Brain's Work tab (2026-12-12;
 * JARVIS-API.md section 242; src/workout.js, brain.js paintWorkout,
 * src-tauri/src/brain/workout.rs).
 *
 * What must hold:
 * - the card is in the Work view with its own menu id;
 * - the pure reading keeps what the PC sends, falls back to the PC's own
 *   starting values, and says when the PC has no coach;
 * - a save sends only the fields that changed, checked against the PC's
 *   limits, and never sends a blanked (hidden) word field;
 * - no sentence praises, scores or pushes, and nothing says "Jarvis";
 * - CONTROL: every write is held on a stale link, the read is redacted, and the
 *   Rust/JS/permissions wiring agrees, on the Brain window only.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as W from "../src/workout.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");

const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

const RAW = {
  ok: true,
  profile: { words: "Bag rounds then pull-ups", units: "kg", days_per_week: 4, rest_seconds: 120,
    progress: "reps", avoid: "deep squats", changed: 1, set: true },
  limits: { words: 1500, avoid: 300, rest_min: 15, rest_max: 600, units: ["lb", "kg"],
    progress: ["weight", "reps", "feel", "off"] },
  choices: { reps: "Add a rep when the last session went well." },
};

await check("the card is in the Work view with its own menu id", async () => {
  const html = read("src/brain.html");
  const work = html.slice(html.indexOf('id="view-work"'), html.indexOf("<!-- ── Projects"));
  assert.match(work, /id="workout-card"[^>]*data-menu-id="brain\.work\.workout"/);
  assert.match(work, /<h2>Workout coach<\/h2>/);
  assert.match(W.WORKOUT_DETAIL, /no built-in plan/i);
});

await check("reading the profile keeps what the PC sent", async () => {
  const v = W.readProfile(RAW);
  assert.equal(v.available, true);
  assert.equal(v.profile.words, "Bag rounds then pull-ups");
  assert.equal(v.profile.units, "kg");
  assert.equal(v.profile.days_per_week, 4);
  assert.equal(v.profile.rest_seconds, 120);
  assert.equal(v.profile.progress, "reps");
  assert.equal(v.profile.set, true);
  assert.equal(v.choices.reps, RAW.choices.reps);
});

await check("a PC without the coach, or a broken answer, reads as unavailable", async () => {
  assert.equal(W.readProfile(null).available, false);
  assert.equal(W.readProfile({ available: false, why: "old" }).why, "old");
  assert.equal(W.readProfile({ profile: [] }).available, false);
  assert.equal(W.readProfile({ ok: true }).why, W.WORKOUT_MISSING);
});

await check("unknown values fall back to the PC's own starting values", async () => {
  const v = W.readProfile({ profile: { units: "stone", days_per_week: 9, progress: "max" } });
  assert.equal(v.profile.units, "lb");
  assert.equal(v.profile.days_per_week, null);
  assert.equal(v.profile.progress, "feel");
  assert.equal(v.profile.rest_seconds, 90);
  assert.equal(v.profile.set, false);
});

await check("a save sends only the fields that changed", async () => {
  const v = W.readProfile(RAW);
  const same = W.changedFields(v, { words: "Bag rounds then pull-ups", avoid: "deep squats",
    units: "kg", days_per_week: "4", rest_seconds: "120", progress: "reps" });
  assert.deepEqual(same.fields, {});
  const out = W.changedFields(v, { words: "  Bag   rounds then pull-ups ", avoid: "deep squats",
    units: "lb", days_per_week: "", rest_seconds: "90", progress: "reps" });
  assert.deepEqual(out.fields, { units: "lb", days_per_week: null, rest_seconds: 90 });
});

await check("a save is checked against the PC's limits, in plain words", async () => {
  const v = W.readProfile(RAW);
  assert.match(W.changedFields(v, { rest_seconds: "5" }).error, /15 to 600/);
  assert.match(W.changedFields(v, { days_per_week: "8" }).error, /0 to 7/);
  assert.match(W.changedFields(v, { units: "stone" }).error, /lb or kg/);
  assert.match(W.changedFields(v, { words: "x".repeat(1501) }).error, /1500/);
});

await check("a hidden profile never sends its blanked words", async () => {
  const v = W.readProfile({ ...RAW, hidden: true, profile: { ...RAW.profile, words: "", avoid: "" } });
  const out = W.changedFields(v, { words: "", avoid: "", units: "lb" });
  assert.deepEqual(out.fields, { units: "lb" });
});

await check("rest reads in plain words, the PC's own way", async () => {
  assert.equal(W.restWords(90), "1 minute 30 seconds");
  assert.equal(W.restWords(120), "2 minutes");
  assert.equal(W.restWords(45), "45 seconds");
});

await check("no sentence praises, scores or pushes, and none says Jarvis", async () => {
  const all = [W.WORKOUT_DETAIL, W.WORKOUT_MISSING, W.WORKOUT_SAFETY, W.WORKOUT_CHAT_TIP,
    ...Object.values(W.PROGRESS_WORDS), W.summaryLine(W.readProfile(RAW)),
    W.summaryLine(W.readProfile({ profile: {} }))].join(" ").toLowerCase();
  for (const bad of ["streak", "score", "great job", "well done", "push harder", "jarvis"]) {
    assert.ok(!all.includes(bad), bad);
  }
  assert.match(W.WORKOUT_SAFETY, /stop/);
});

await check("CONTROL: writes held on a stale link, the read redacted, the wiring agrees", async () => {
  const rs = read("src-tauri/src/brain/workout.rs");
  for (const cmd of ["brain_workout_save", "brain_workout_clear"]) {
    const f = rs.slice(rs.indexOf(`pub async fn ${cmd}(`));
    const body = f.slice(0, f.indexOf("\n}\n"));
    assert.ok(body.indexOf("require_link_live") >= 0
      && body.indexOf("require_link_live") < body.indexOf("post("), `${cmd} is not held`);
  }
  const f = rs.slice(rs.indexOf("pub async fn brain_workout("));
  assert.match(f.slice(0, f.indexOf("\n}\n")), /private_hidden/);
  const caps = JSON.parse(read("src-tauri/capabilities/brain.json")).permissions;
  assert.ok(caps.includes("brain-workout"));
  for (const cmd of ["brain_workout", "brain_workout_save", "brain_workout_clear"]) {
    assert.match(read("src-tauri/build.rs"), new RegExp(`"${cmd}"`));
    assert.match(read("src-tauri/src/lib.rs"), new RegExp(`brain::workout::${cmd},`));
    const sets = read("src-tauri/permissions/surfaces.toml").split("[[set]]").slice(1);
    const holders = sets.filter((s) => s.includes(`"allow-${cmd.replace(/_/g, "-")}"`))
      .map((s) => s.match(/identifier = "([^"]+)"/)[1]);
    assert.deepEqual(holders, ["brain-workout"], cmd);
  }
  for (const other of ["quickbar", "widget", "hud", "settings", "faces", "floating", "onboarding"]) {
    assert.ok(!read(`src-tauri/capabilities/${other}.json`).includes("brain-workout"),
      `${other} holds brain-workout`);
  }
});

console.log(fails.length ? `\n${fails.length} failed: ${fails.join(", ")}`
  : "\nWorkout coach: the owner's own style, only changed fields sent, no card, held on a stale link");
process.exit(fails.length ? 1 : 0);
