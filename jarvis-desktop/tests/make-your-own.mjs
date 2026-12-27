/**
 * "Make your own" (the owner's ask, 2026-12-27): the desktop plans every idea
 * exactly as the PC does, and the page and walkthrough are wired to it.
 *
 *     node tests/make-your-own.mjs
 *
 * No browser: make-match.js has no DOM, and the pages are read as text.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { plan } from "../src/make-match.js";

const read = (p) => readFileSync(fileURLToPath(new URL(`../${p}`, import.meta.url)), "utf8");
const data = JSON.parse(read("src/make-your-own.json"));
const { cases } = JSON.parse(read("tests/fixtures/make-cases.json"));

const fails = [];
const check = (name, fn) => {
  try { fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

check("every idea is planned exactly as the PC plans it", () => {
  assert.ok(cases.length > 15);
  for (const { idea, ...want } of cases) assert.deepEqual(plan(data, idea), want, idea);
});

check("the page draws every id its script reads, with no inline script or style", () => {
  const html = read("src/make.html").replace(/<!--[\s\S]*?-->/g, "");
  const js = read("src/make.js");
  for (const [, id] of js.matchAll(/\$\("([a-z-]+)"\)/g)) {
    assert.ok(html.includes(`id="${id}"`), `make.html has no #${id}`);
  }
  assert.equal([...html.matchAll(/<script\b([^>]*)>/g)].filter((m) => !/\bsrc\s*=/.test(m[1])).length, 0);
  assert.ok(!/style\s*=/.test(html), "a style attribute");
  assert.ok(!/innerHTML/.test(js + read("src/make-match.js")), "the idea must never be parsed as markup");
  assert.match(read("src/features.html"), /href="make\.html"/, "nothing leads to the page");
});

check("its one command is registered, granted to that window only, and only fills the box", () => {
  assert.match(read("src/make.js"), /invoke\("make_in_chat", \{ text: box \}\)/);
  assert.match(read("src-tauri/build.rs"), /"make_in_chat",/);
  assert.match(read("src-tauri/src/lib.rs"), /commands::make_in_chat,/);
  assert.ok(JSON.parse(read("src-tauri/capabilities/features.json")).permissions.includes("make-chat"));
  const rust = read("src-tauri/src/commands.rs");
  const body = rust.slice(rust.indexOf("pub async fn make_in_chat"),
    rust.indexOf("const MAKE_CHAT_MAX_CHARS"));
  assert.match(body, /PREFILL_CHAT/);
  assert.doesNotMatch(body, /\.post\(|jarvis_client/, "it must not send anything to the PC");
});

check("the walkthrough's three buttons are the PC's short labels", () => {
  const html = read("src/onboarding.html");
  assert.ok(html.includes(data.line), "the line is missing");
  data.chips.forEach((chip, i) => {
    assert.ok(html.includes(`data-n-example="${i}">${chip}</button>`), chip);
  });
  assert.match(html, /<script type="module" src="make-walkthrough\.js"><\/script>/);
});

if (fails.length) {
  console.log(`\n${fails.length} failed`);
  process.exit(1);
}
console.log("\nall passed");
