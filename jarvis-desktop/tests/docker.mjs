/**
 * Settings -> Docker on the desktop (src/docker-rules.js, src/docker.js,
 * src-tauri/src/docker.rs; backend/jarvis_docker.py).
 *
 * What must hold: only a container the PC calls its own gets buttons; Start and
 * Stop both wait for a live link; turning "start by itself" OFF is never held;
 * an answer that is not the PC's shape is never read as an empty healthy list;
 * and the card is wired to the one Rust command.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { autoEnabled, dockerView, rowButtons, stateWord } from "../src/docker-rules.js";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const read = (p) => readFileSync(join(ROOT, p), "utf8");

const ANSWER = {
  docker: true,
  words: { detail: "d", auto_title: "Start web search by itself" },
  auto_start: { on: false, waiting: false, last: null },
  services: [
    { service: "searxng", ours: true, present: true, running: false, can_start: true, can_stop: false },
  ],
};

const view = dockerView(ANSWER);
assert.equal(view.available, true);
assert.equal(view.services.length, 1);
assert.equal(stateWord(view.services[0]), "Stopped");
assert.deepEqual(rowButtons(view.services[0], { live: true, busy: false }), { start: true, stop: false });
assert.deepEqual(rowButtons(view.services[0], { live: false, busy: false }), { start: false, stop: false });
const running = { ...view.services[0], running: true, canStop: true };
assert.deepEqual(rowButtons(running, { live: false, busy: false }), { start: false, stop: false });
assert.deepEqual(rowButtons(running, { live: true, busy: false }), { start: false, stop: true });
assert.equal(rowButtons({ ...running, ours: false }, { live: true, busy: false }), null);
assert.equal(rowButtons({ ...running, present: false }, { live: true, busy: false }), null);

assert.equal(autoEnabled({ on: true }, { live: false, busy: false }), true, "off is never held");
assert.equal(autoEnabled({ on: false }, { live: false, busy: false }), false);
assert.equal(autoEnabled({ on: false, waiting: true }, { live: true, busy: false }), false);
assert.equal(autoEnabled({ on: false }, { live: true, busy: false }), true);

for (const bad of [null, {}, { docker: "true" }]) {
  assert.equal(dockerView(bad).available, false);
}

const html = read("src/settings.html");
for (const id of ["docker", "dk-body", "dk-rows", "dk-auto-box", "dk-state"]) {
  assert.match(html, new RegExp(`id="${id}"`), id);
}
assert.match(html, /src="docker\.js"/);
const js = read("src/docker.js");
assert.match(js, /invoke\("docker_containers", \{ action: "read" \}\)/);
assert.doesNotMatch(js, /innerHTML/);
assert.match(read("src-tauri/src/lib.rs"), /docker::docker_containers,/);
assert.match(read("src-tauri/capabilities/settings.json"), /"docker-containers"/);

console.log("docker: ok");
