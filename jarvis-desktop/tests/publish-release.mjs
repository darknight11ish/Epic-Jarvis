// scripts/publish-release.sh against a stand-in `gh`: whatever fails, the
// previous build must still be downloadable (audit, 2027-01-01).
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync, mkdirSync, chmodSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const SCRIPT = join(HERE, "..", "scripts", "publish-release.sh");
const WORKFLOW = readFileSync(join(HERE, "..", "..", ".github", "workflows",
  "desktop-release.yml"), "utf8");

// A release kept in one JSON file: { assets: {id: name} }. FAIL names the
// call that fails, e.g. "upload:latest.next.json" or "rename".
const FAKE_GH = `#!/usr/bin/env node
const fs = require("fs"), path = require("path");
const a = process.argv.slice(2), file = process.env.STATE;
const s = JSON.parse(fs.readFileSync(file, "utf8"));
const save = () => fs.writeFileSync(file, JSON.stringify(s));
const die = () => process.exit(1);
const fail = (what) => (process.env.FAIL || "").split(",").includes(what);
const add = (f) => { const n = path.basename(f);
  for (const [id, name] of Object.entries(s.assets)) if (name === n) delete s.assets[id];
  s.assets[++s.next] = n; };
if (a[0] === "release") {
  const files = a.slice(3).filter((x, i, l) => x.includes("/") && !x.startsWith("--") && l[i - 1] !== "--repo");
  if (a[1] === "view") { if (!s.exists) die(); }
  else if (a[1] === "download") { console.log(process.env.LIVE || ""); }
  else if (a[1] === "upload" || a[1] === "create") {
    for (const f of files) { if (fail("upload:" + path.basename(f))) { save(); die(); } add(f); }
    s.exists = true; save();
  } else if (a[1] === "delete") { s.assets = {}; s.exists = false; save(); }
} else if (a[0] === "api") {
  const url = a.find((x) => x.startsWith("repos/"));
  const method = a.includes("-X") ? a[a.indexOf("-X") + 1] : "GET";
  const asset = /releases\\/assets\\/(\\d+)/.exec(url);
  if (method === "DELETE") { delete s.assets[asset[1]]; save(); }
  else if (asset) { const n = a[a.indexOf("-f") + 1].slice(5);
    if (fail("rename") && n === "latest.json" && s.assets[asset[1]] === "latest.next.json") die();
    s.assets[asset[1]] = n; save(); }
  else if (url.includes("/releases/tags/")) console.log("7");
  else if (url.includes("/assets?")) for (const [id, n] of Object.entries(s.assets)) console.log(id + "\\t" + n);
}
`;

const OLD = ["latest.json", "jarvis-desktop_0.2.1_x64-setup.exe"];
const NEW = ["latest.json", "jarvis-desktop_0.2.2_x64-setup.exe", "notes.txt"];

function publish(fail = "", live = "") {
  const dir = mkdtempSync(join(tmpdir(), "publish-"));
  const dist = join(dir, "dist"), bin = join(dir, "bin"), state = join(dir, "state.json");
  mkdirSync(dist); mkdirSync(bin);
  for (const n of NEW) writeFileSync(join(dist, n), n);
  writeFileSync(join(bin, "gh"), FAKE_GH); chmodSync(join(bin, "gh"), 0o755);
  writeFileSync(state, JSON.stringify({ exists: true, next: 2, assets: { 1: OLD[0], 2: OLD[1] } }));
  const run = spawnSync("bash", [SCRIPT], { encoding: "utf8", env: { ...process.env,
    PATH: `${bin}:${process.env.PATH}`, STATE: state, FAIL: fail, LIVE: live, RETRY_SECONDS: "0",
    TAG: "desktop-latest", TITLE: "t", NOTES: "n", DIST: dist,
    GITHUB_REPOSITORY: "o/r", GITHUB_SHA: "abc" } });
  return { code: run.status, err: run.stderr,
    names: Object.values(JSON.parse(readFileSync(state, "utf8")).assets).sort() };
}

if (process.platform === "win32") {
  console.log("SKIPPED: publish-release.sh is exercised on the Linux runner");
  process.exit(0);
}
const good = publish();
assert.equal(good.code, 0, good.err);
assert.deepEqual(good.names, [...NEW].sort(), "only the new build is left");
for (const fail of ["upload:jarvis-desktop_0.2.2_x64-setup.exe", "upload:latest.next.json"]) {
  const got = publish(fail);
  assert.notEqual(got.code, 0, fail);
  for (const n of OLD) assert.ok(got.names.includes(n), `${fail}: ${n} is still there`);
}
const noRename = publish("rename");
assert.equal(noRename.code, 0, noRename.err);
assert.ok(noRename.names.includes("latest.json"), "the feed is never left missing");
const dead = publish("rename,upload:latest.json");
assert.notEqual(dead.code, 0);
assert.ok(dead.names.includes("latest.json"), "the old feed is put back");
const again = publish("", `{"url": "https://x/${NEW[1]}"}`);
assert.equal(again.code, 0, again.err);
assert.deepEqual(again.names, [...OLD].sort(), "a re-run of the live build changes nothing");
assert.match(WORKFLOW, /bash scripts\/publish-release\.sh/);
assert.doesNotMatch(WORKFLOW, /gh release delete /, "nothing deletes the live release");
console.log("a failed publish keeps the previous build");
