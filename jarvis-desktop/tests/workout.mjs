/**
 * The workout coach's style card on the Brain's Work tab (2026-12-12;
 * JARVIS-API.md section 243; src/workout.js, brain.js paintWorkout,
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

const LOG_RAW = {
  ok: true, days: 7, today: "2026-12-12", units: "kg",
  entries: [
    { id: 3, day: "2026-12-12", exercise: "bag", rounds: 5, feel: "hard", note: "left hook",
      summary: "Bag: 5 rounds, felt hard." },
    { id: 2, day: "2026-12-11", exercise: "squat", sets: 3, reps: 8, weight: 85, unit: "kg",
      summary: "Squat: 3 sets of 8 at 85 kg." },
    { id: "x", day: "2026-12-11" },
  ],
  limits: { exercise: 80, note: 300, sets: 50, reps: 1000, weight: 2000, minutes: 600, rounds: 100,
    days_back: 366, feels: ["easy", "ok", "hard"] },
};

await check("step 2: reading the log keeps the PC's entries and drops broken ones", async () => {
  const v = W.readLog(LOG_RAW);
  assert.equal(v.available, true);
  assert.equal(v.entries.length, 2);
  assert.equal(v.entries[0].summary, "Bag: 5 rounds, felt hard.");
  assert.equal(v.units, "kg");
  assert.equal(W.readLog({ available: false }).available, false);
  assert.equal(W.readLog({ ok: true }).why, W.WORKOUT_MISSING);
});

await check("step 2: days group newest first, with plain labels", async () => {
  const v = W.readLog(LOG_RAW);
  const days = W.byDay(v.entries);
  assert.deepEqual(days.map(([d]) => d), ["2026-12-12", "2026-12-11"]);
  assert.equal(W.dayLabel("2026-12-12", v.today), "Today");
  assert.equal(W.dayLabel("2026-12-11", v.today), "Yesterday");
});

await check("step 2: a log entry sends only what was filled in, checked in plain words", async () => {
  const v = W.readLog(LOG_RAW);
  assert.deepEqual(W.entryFields(v, { exercise: "  bag  ", rounds: "5", feel: "hard", weight: "" }).fields,
    { exercise: "bag", rounds: 5, feel: "hard" });
  assert.deepEqual(W.entryFields(v, { note: "easy walk" }).fields, { note: "easy walk" });
  assert.match(W.entryFields(v, {}).error, /what you did/);
  assert.match(W.entryFields(v, { exercise: "x", sets: "0" }).error, /1 to 50/);
  assert.match(W.entryFields(v, { exercise: "x", weight: "-5" }).error, /above 0/);
  assert.match(W.entryFields(v, { exercise: "x", feel: "max" }).error, /easy, OK or hard/);
});

await check("step 2: the log's words never praise, score or push", async () => {
  const all = [W.LOG_TITLE, W.LOG_HINT, W.LOG_NOTE_HINT, W.LOG_EMPTY, W.LOG_CHAT_TIP]
    .join(" ").toLowerCase();
  for (const bad of ["streak", "score", "great job", "well done", "push harder", "jarvis"]) {
    assert.ok(!all.includes(bad), bad);
  }
});

await check("step 2 CONTROL: log writes held, notes redacted, wiring agrees", async () => {
  const rs = read("src-tauri/src/brain/workout.rs");
  for (const cmd of ["brain_workout_log_add", "brain_workout_log_delete"]) {
    const f = rs.slice(rs.indexOf(`pub async fn ${cmd}(`));
    const body = f.slice(0, f.indexOf("\n}\n"));
    assert.ok(body.indexOf("require_link_live") >= 0
      && body.indexOf("require_link_live") < body.indexOf("post_to("), `${cmd} is not held`);
  }
  const f = rs.slice(rs.indexOf("pub async fn brain_workout_log("));
  assert.match(f.slice(0, f.indexOf("\n}\n")), /private_hidden[\s\S]*redact_log/);
  for (const cmd of ["brain_workout_log", "brain_workout_log_add", "brain_workout_log_delete"]) {
    assert.match(read("src-tauri/build.rs"), new RegExp(`"${cmd}"`));
    assert.match(read("src-tauri/src/lib.rs"), new RegExp(`brain::workout::${cmd},`));
    const sets = read("src-tauri/permissions/surfaces.toml").split("[[set]]").slice(1);
    const holders = sets.filter((s) => s.includes(`"allow-${cmd.replace(/_/g, "-")}"`))
      .map((s) => s.match(/identifier = "([^"]+)"/)[1]);
    assert.deepEqual(holders, ["brain-workout"], cmd);
  }
  const js = read("src/brain.js");
  assert.match(js, /lifeLogWrite\("brain_workout_log_add"/);
  assert.match(js, /lifeLogWrite\("brain_workout_log_delete"/);
});

const PROG_RAW = {
  ok: true, days: 90, today: "2026-12-12", days_trained: 5,
  exercises: [
    { key: "bench press", name: "Bench press", times: 3, first_day: "2026-11-20", last_day: "2026-12-12",
      best: {}, best_line: "heaviest 155 lb for 8",
      history: [{ id: 3, day: "2026-12-12", summary: "Bench press: 3 sets of 8 at 155 lb." }] },
    { key: "bag", name: "Bag", times: 1, first_day: "2026-12-05", last_day: "2026-12-05",
      best_line: "most rounds 5", history: [] },
    { name: "no key" },
  ],
};

await check("step 3: reading progress keeps the PC's exercises and drops broken ones", async () => {
  const v = W.readProgress(PROG_RAW);
  assert.equal(v.available, true);
  assert.equal(v.exercises.length, 2);
  assert.equal(v.exercises[0].bestLine, "heaviest 155 lb for 8");
  assert.equal(v.daysTrained, 5);
  assert.equal(W.readProgress({ ok: true }).why, W.WORKOUT_MISSING);
  assert.equal(W.readProgress({ available: false, why: "old" }).why, "old");
});

await check("step 3: one plain line per exercise, and a header that counts days, not streaks", async () => {
  const v = W.readProgress(PROG_RAW);
  assert.equal(W.progressLine(v.exercises[0], v.today), "Bench press - heaviest 155 lb for 8. 3 times, last Today.");
  assert.match(W.progressLine(v.exercises[1], v.today), /^Bag - most rounds 5\. 1 time, last .*Dec 5\.$/);
  assert.match(W.progressHeader(v), /^You trained on 5 days in the last 90\. Rest days count/);
  assert.equal(W.progressHeader(W.readProgress({ exercises: [] })), "");
  const all = [W.PROGRESS_TITLE, W.PROGRESS_EMPTY, W.PROGRESS_REST, W.progressHeader(v)].join(" ").toLowerCase();
  for (const bad of ["streak", "score", "great job", "well done", "push harder", "jarvis", "failed"]) {
    assert.ok(!all.includes(bad), bad);
  }
});

await check("step 3 CONTROL: progress is a read on the Brain window only", async () => {
  const rs = read("src-tauri/src/brain/workout.rs");
  const f = rs.slice(rs.indexOf("pub async fn brain_workout_progress("));
  const body = f.slice(0, f.indexOf("\n}\n"));
  assert.ok(!/post_to\(|require_link_live/.test(body), "progress must only read");
  assert.match(read("src-tauri/build.rs"), /"brain_workout_progress"/);
  assert.match(read("src-tauri/src/lib.rs"), /brain::workout::brain_workout_progress,/);
  const sets = read("src-tauri/permissions/surfaces.toml").split("[[set]]").slice(1);
  const holders = sets.filter((s) => s.includes('"allow-brain-workout-progress"'))
    .map((s) => s.match(/identifier = "([^"]+)"/)[1]);
  assert.deepEqual(holders, ["brain-workout"]);
});

const IDEAS_RAW = {
  ok: true, off: false, easier: false, progress: "weight",
  ideas: [
    { exercise: "Bench press", last: "Bench press: 3 sets of 8 at 155 lb, felt easy.",
      idea: "Bench press: 3 sets of 8 at 160 lb.", why: "It felt easy last time, and you chose to add weight then." },
    { exercise: "broken" },
  ],
  said: "", decide: "These are only ideas. You decide what you do.", rest: "",
};

await check("step 4: reading ideas keeps the PC's ideas, drops broken ones, and says you decide", async () => {
  const v = W.readIdeas(IDEAS_RAW);
  assert.equal(v.available, true);
  assert.equal(v.ideas.length, 1);
  assert.equal(v.ideas[0].idea, "Bench press: 3 sets of 8 at 160 lb.");
  assert.equal(v.decide, W.IDEAS_DECIDE);
  assert.equal(W.readIdeas({ ok: true, ideas: [] }).said, W.IDEAS_NONE, "no ideas says how to get some");
  assert.equal(W.readIdeas({ ok: true }).why, W.WORKOUT_MISSING, "no ideas list is an older PC");
  assert.equal(W.readIdeas({ available: false, why: "old" }).why, "old");
  const off = W.readIdeas({ ok: true, off: true, ideas: [], said: "Next-session ideas are off." });
  assert.equal(off.off, true);
  assert.equal(off.said, "Next-session ideas are off.");
  const all = [W.IDEAS_TITLE, W.IDEAS_DECIDE, W.IDEAS_NONE].join(" ").toLowerCase();
  for (const bad of ["streak", "score", "push harder", "jarvis", "you must"]) {
    assert.ok(!all.includes(bad), bad);
  }
});

await check("step 4 CONTROL: ideas are a read on the Brain window only", async () => {
  const rs = read("src-tauri/src/brain/workout.rs");
  const f = rs.slice(rs.indexOf("pub async fn brain_workout_ideas("));
  const body = f.slice(0, f.indexOf("\n}\n"));
  assert.ok(!/post_to\(|require_link_live/.test(body), "ideas must only read");
  assert.match(read("src-tauri/build.rs"), /"brain_workout_ideas"/);
  assert.match(read("src-tauri/src/lib.rs"), /brain::workout::brain_workout_ideas,/);
  const sets = read("src-tauri/permissions/surfaces.toml").split("[[set]]").slice(1);
  const holders = sets.filter((s) => s.includes('"allow-brain-workout-ideas"'))
    .map((s) => s.match(/identifier = "([^"]+)"/)[1]);
  assert.deepEqual(holders, ["brain-workout"]);
});

console.log(fails.length ? `\n${fails.length} failed: ${fails.join(", ")}`
  : "\nWorkout coach: the owner's own style, only changed fields sent, no card, held on a stale link");
process.exit(fails.length ? 1 : 0);
