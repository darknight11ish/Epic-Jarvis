// Run one shard of the desktop page suites, several at a time (CI only).
//
//   cd jarvis-desktop && node ../tools/run_desktop_suites.mjs --shard I/N --jobs K
//
// Every suite is still `node tests/<name>.mjs`, run from jarvis-desktop/, and
// every tests/*.mjs file except the four below runs in exactly one shard. What
// changed on 2026-12-27, from the shell loop this replaced: K suites run at
// once (a GitHub runner has 4 processors and the loop used one), and the shards
// are balanced by measured time instead of by position.

import { spawn } from "node:child_process";
import { readdirSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

// Not suites (ci.yml says why, beside the step that runs this).
export const NOT_SUITES = new Set([
  "uikit.mjs", "shots.mjs", "poll-hygiene-measure.mjs", "make-before-overlay.mjs",
]);

// Each of these runs with nothing beside it. bar-face.mjs and home-cards.mjs
// write a temporary file into src/ while they run, and other suites read every
// page and script in src/. hud.mjs times the Galaxy's frame work against a
// 16.7 ms budget, which it cannot meet while other suites use the processors.
export const ALONE = new Set(["bar-face.mjs", "home-cards.mjs", "hud.mjs"]);

// The face and animal suites draw in software on a GitHub runner, and one of
// them takes most of its processors. Three at once left pages still loading
// after 30 seconds, so they take turns: never two of them at the same time.
// a11y.mjs opens the Faces picker (20+ animated cards): beside a face suite its
// page load passed 30 s twice on 2026-12-27.
export const takesTurns = (name) => /^(a11y\.mjs$|faces\.mjs$|face-|animal-)/.test(name);

// Seconds each slow suite took on ubuntu-latest (measured 2026-12-26). Only
// used to share the work out and to start the long ones first: a stale or
// missing number never drops or repeats a suite.
const SECONDS = {
  "a11y.mjs": 58, "animal-behaviours.mjs": 77, "animal-lids.mjs": 91,
  "animal-motion.mjs": 133, "animal-options.mjs": 181, "antislop-settings.mjs": 30,
  "asks-first.mjs": 46, "auto-learn.mjs": 62, "big-model.mjs": 56,
  "brain-producers.mjs": 31, "briefing.mjs": 30, "chat-stream.mjs": 30,
  "chatbot.mjs": 46, "coming-up.mjs": 49, "csp.mjs": 34, "custom-voices.mjs": 76,
  "decks.mjs": 101, "deep.mjs": 32, "devices.mjs": 71, "face-bounds.mjs": 44,
  "face-pace.mjs": 45, "face-screens.mjs": 128, "face-watchdog.mjs": 224,
  "faces.mjs": 741, "folders.mjs": 42, "forget-range.mjs": 43,
  "galaxy-dots.mjs": 41, "galaxy-panel.mjs": 42, "galaxy.mjs": 34,
  "goals.mjs": 51, "history.mjs": 72, "hud-presets.mjs": 79,
  "hud-web-bridge.mjs": 31, "hud.mjs": 437, "invoke-budget.mjs": 51,
  "jarvis-live.mjs": 37, "memory.mjs": 46, "personality-settings.mjs": 30,
  "private-speech.mjs": 42, "progress.mjs": 36, "projects.mjs": 137,
  "quiz.mjs": 35, "retirement.mjs": 50, "second-card.mjs": 74,
  "settings-devices-late.mjs": 51, "settings-open-budget.mjs": 32,
  "settings-search.mjs": 36, "tag-suggest.mjs": 52, "timers.mjs": 71,
  "topics.mjs": 49, "update-both.mjs": 57, "updates.mjs": 84,
  "voice-flow.mjs": 47, "voice-speech.mjs": 35, "voice-training.mjs": 98,
  "widget-board.mjs": 32, "youtube.mjs": 48,
};
const DEFAULT_SECONDS = 5;
const weight = (name) => SECONDS[name] ?? DEFAULT_SECONDS;
const heaviestFirst = (a, b) => weight(b) - weight(a) || (a < b ? -1 : a > b ? 1 : 0);

// Shard `index` of `total`, run `jobs` at a time. The deal is over total*jobs
// workers, slowest suite first to the least loaded worker, and each shard takes
// `jobs` of them - so the two longest suites land in one shard and run side by
// side. Every suite is in exactly one shard, and the split never changes
// between runs.
export function shardOf(names, index, total, jobs) {
  const load = new Array(total * jobs).fill(0);
  const picked = [];
  for (const name of [...names].sort(heaviestFirst)) {
    let slot = 0;
    for (let i = 1; i < load.length; i++) if (load[i] < load[slot]) slot = i;
    load[slot] += weight(name);
    if (Math.floor(slot / jobs) === index - 1) picked.push(name);
  }
  return picked;
}

function runOne(name) {
  return new Promise((done) => {
    const started = Date.now();
    const chunks = [];
    console.log(`start ${name}`);
    const child = spawn(process.execPath, [`tests/${name}`], { stdio: ["ignore", "pipe", "pipe"] });
    child.stdout.on("data", (c) => chunks.push(c));
    child.stderr.on("data", (c) => chunks.push(c));
    child.on("error", (err) => chunks.push(Buffer.from(`${err}\n`)));
    child.on("close", (code) => {
      const ok = code === 0;
      const secs = Math.round((Date.now() - started) / 1000);
      const text = Buffer.concat(chunks).toString("utf8").trimEnd();
      // One write per suite, so two suites' logs are never mixed.
      process.stdout.write(`::group::${name}  (${secs}s)\n${text}\n${ok ? `ok  ${name}` : `FAIL ${name} (exit ${code})`}\n::endgroup::\n`);
      done(ok);
    });
  });
}

export async function run(names, jobs) {
  const failed = [];
  const go = async (name) => { if (!(await runOne(name))) failed.push(name); };
  const queue = names.filter((n) => !ALONE.has(n)).sort(heaviestFirst);
  let drawing = false;
  const worker = async () => {
    for (;;) {
      const next = queue.findIndex((n) => !(drawing && takesTurns(n)));
      // Nothing left, or only drawing suites: the worker drawing one takes them.
      if (next < 0) return;
      const [name] = queue.splice(next, 1);
      if (takesTurns(name)) drawing = true;
      await go(name);
      if (takesTurns(name)) drawing = false;
    }
  };
  await Promise.all(Array.from({ length: jobs }, worker));
  for (const name of names.filter((n) => ALONE.has(n))) await go(name);
  return failed.sort();
}

async function main(argv) {
  const value = (flag) => argv[argv.indexOf(flag) + 1] ?? "";
  const [index, total] = value("--shard").split("/").map(Number);
  const jobs = Number(value("--jobs"));
  if (!(Number.isInteger(index) && Number.isInteger(total) && index >= 1 && index <= total
        && Number.isInteger(jobs) && jobs >= 1)) {
    console.log("::error::usage: run_desktop_suites.mjs --shard I/N --jobs K");
    return 2;
  }
  const all = readdirSync("tests").filter((n) => n.endsWith(".mjs") && !NOT_SUITES.has(n));
  const names = shardOf(all, index, total, jobs);
  if (names.length === 0) {
    console.log(`::error::shard ${index}/${total} ran no suites - the split is broken`);
    return 1;
  }
  console.log(`Shard ${index}/${total}: ${names.length} of ${all.length} desktop suites, ${jobs} at a time`);
  const failed = await run(names, jobs);
  if (failed.length) {
    console.log(`::error::${failed.length} desktop suite(s) failed in shard ${index}/${total}: ${failed.join(" ")}`);
    return 1;
  }
  console.log(`Shard ${index}/${total}: every one of its ${names.length} suites passed.`);
  return 0;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  process.exitCode = await main(process.argv.slice(2));
}
