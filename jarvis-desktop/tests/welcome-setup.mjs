/**
 * The welcome setup on the desktop (2026-12-26; JARVIS-API section 275): the
 * bridge's verbs match the Rust command and the PC's routes, only a confirmed
 * verb carries `confirm: true`, the page names no route, sets text with
 * textContent only, and the card and its script are in Settings.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const SRC = join(HERE, "..", "src");
const RUST = join(HERE, "..", "src-tauri", "src", "welcome_setup.rs");
const PY = join(HERE, "..", "..", "backend", "jarvis_welcome.py");

let passed = 0;
function ok(name, fn) {
  return Promise.resolve()
    .then(fn)
    .then(() => { passed += 1; console.log(`ok    ${name}`); });
}

const sent = [];
globalThis.__TAURI__ = {
  core: {
    invoke: (cmd, args) => {
      sent.push({ cmd, args });
      return Promise.resolve({ ok: true, words: "fine" });
    },
  },
};

const B = await import(pathToFileURL(join(SRC, "welcome-bridge.js")).href);
const rust = readFileSync(RUST, "utf8");
const py = readFileSync(PY, "utf8");
const page = readFileSync(join(SRC, "welcome-settings.js"), "utf8");
const html = readFileSync(join(SRC, "settings.html"), "utf8");

await ok("the bridge's verbs are the Rust command's verbs", () => {
  const rustVerbs = [...rust.matchAll(/\("([a-z_]+)", "\/api\/welcome[a-z/-]*"\)/g)].map((m) => m[1]);
  assert.deepEqual(B.VERBS, rustVerbs);
});
await ok("every Rust route word is a PC verb", () => {
  const words = [...rust.matchAll(/\("[a-z_]+", "\/api\/welcome\/([a-z-]+)"\)/g)].map((m) => m[1]);
  const pyVerbs = py.match(/VERBS = \(([^)]*)\)/s)[1];
  for (const w of words) assert.ok(pyVerbs.includes(`"${w}"`), `${w} is not a PC verb`);
});
await ok("the confirmed verbs agree", () => {
  const rustConfirmed = rust.match(/CONFIRMED: &\[&str\] = &\[([^\]]*)\]/)[1];
  for (const v of B.CONFIRMED) assert.ok(rustConfirmed.includes(`"${v}"`));
});
await ok("only a confirmed verb carries confirm", async () => {
  sent.length = 0;
  await B.send("check");
  await B.confirmed("download", {});
  assert.equal(sent[0].args.confirm, undefined);
  assert.equal(sent[1].args.confirm, true);
  await assert.rejects(B.send("download", {}));
  await assert.rejects(B.confirmed("check", {}));
  await assert.rejects(B.send("approve_all"));
});
await ok("the page names no route and parses nothing as HTML", () => {
  assert.ok(!page.includes("/api/"), "a route in the page");
  assert.ok(!/innerHTML|insertAdjacentHTML|outerHTML/.test(page), "HTML parsing in the page");
  assert.ok(!page.includes("confirm: true"), "the page builds confirm itself");
});
await ok("Settings has the card and loads its script", () => {
  assert.ok(html.includes('<section class="card" id="welcome-setup">'));
  assert.ok(html.includes('<script type="module" src="welcome-settings.js"></script>'));
});
await ok("every question's options are drawn with their own words", () => {
  assert.ok(page.includes("opt.detail"));
  assert.ok(page.includes("All of the above"));
});

console.log(`\n${passed} passed`);
