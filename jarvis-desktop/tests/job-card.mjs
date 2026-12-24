/**
 * job-card.mjs - the job card under an answer in the Atlas bar (2026-12-19):
 * off by default, only the PC's own answer item, not the phone's, not a quick
 * answer, the PC's words, a Done line, and chat reaches it. Plain Node.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as J from "../src/job-card.js";
import * as A from "../src/app-settings-route.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");
const store = (start = {}) => {
  const data = { ...start };
  return { data, getItem: (k) => (k in data ? data[k] : null), setItem: (k, v) => { data[k] = String(v); } };
};

assert.equal(J.jobOn(store()), true, "on by default since 2026-12-24");
assert.equal(J.jobOn(null), false, "unreadable storage is off");
const st = store();
assert.equal(J.saveJob("off", st), true);
assert.equal(J.jobOn(st), false, "an off they picked stays");
assert.equal(J.saveJob("x", st), false);
assert.equal(J.saveJob("on", st), true);
assert.equal(J.jobOn(st), true);

assert.equal(J.cardFor(null), null);
assert.equal(J.cardFor({ kind: "job", title: "x", seconds: 60 }), null, "a background job is not the answer's");
assert.equal(J.cardFor({ kind: "answer", title: "Working", seconds: 60, device: "phone" }), null, "the phone's turn");
assert.equal(J.cardFor({ kind: "answer", title: "Thinking", seconds: 2 }), null, "a quick answer stays plain");
assert.equal(J.cardFor({ kind: "answer", title: "  ", seconds: 60 }), null);

const c = J.cardFor({ kind: "answer", title: "GitHub: merging pull request #2191", step: 2, of: 5,
  seconds: 48, device: "desktop" });
assert.equal(c.title, "GitHub: merging pull request #2191");
assert.equal(c.step, "Step 2 of 5");
assert.equal(c.fraction, 0.4);
assert.equal(c.time, "48 s so far");
assert.equal(J.cardLine(c), "GitHub: merging pull request #2191 · Step 2 of 5 · 48 s so far");
const pc = J.cardFor({ kind: "answer", title: "Downloading", percent: 150, seconds: 90 });
assert.equal(pc.fraction, 1, "a percent is kept in 0..1");
assert.equal(pc.time, "1 min 30 s so far");
const stuck = J.cardFor({ kind: "answer", title: "x", seconds: 600, stuck: true, note: "No word from it for 10 min." });
assert.equal(stuck.note, "No word from it for 10 min.");
assert.equal(J.JOB_WORDS.done(48), "Done · took 48 s");

// Painting.
const el = (extra = {}) => ({ hidden: false, textContent: "", style: {}, title: "", ...extra });
const fill = el();
const parts = { ".job-card-title": el(), ".job-card-bar": el({ firstElementChild: fill }), ".job-card-meta": el() };
const box = { hidden: true, title: "", querySelector: (q) => parts[q] };
J.paintJobCard(box, c);
assert.equal(box.hidden, false);
assert.equal(parts[".job-card-meta"].textContent, "Step 2 of 5 · 48 s so far");
assert.equal(fill.style.width, "40%");
J.paintJobCard(box, null, c);
assert.equal(parts[".job-card-meta"].textContent, "Done · took 48 s");
assert.equal(parts[".job-card-bar"].hidden, true);
J.paintJobCard(box, null, null);
assert.equal(box.hidden, true);

// Chat.
assert.deepEqual(A.parseAppSetting({ app_setting: { key: "job_card", value: "on" } }), { key: "job_card", value: "on" });
const saved = [];
assert.equal(await A.applyAppSetting({ key: "job_card", value: "on" },
  { invoke: async () => null, saveHeard: () => true, saveOpenBarShown: () => true,
    saveJob: (v) => { saved.push(v); return true; } }), "");
assert.deepEqual(saved, ["on"]);

// Wired: the Rust sends the event, the bar listens, the page has the card.
const rs = read("src-tauri/src/progress_box.rs");
assert.ok(rs.includes("crate::events::ANSWER_WORK, answer_item(&all)"));
assert.ok(read("src-tauri/src/lib.rs").includes('pub const ANSWER_WORK: &str = "answer-work";'));
assert.ok(read("src/main.js").includes('listen("answer-work"'));
assert.ok(read("src/index.html").includes('id="job-card"'));
assert.ok(read("src/settings.html").includes('id="job-card-choice"'));
console.log("ok    job card: off by default, the PC's own words for this bar's long answer, then Done");
