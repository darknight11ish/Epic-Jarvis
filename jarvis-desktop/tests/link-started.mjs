/**
 * link-started.mjs - every window that LISTENS to jarvis-link.js also STARTS it.
 *
 * WHY (Atlas 0.2.682 field test, 2026-12-08): jarvis-link.js's `onEvent`,
 * `onLink` and `onQueue` only record a subscriber. Nothing is delivered until
 * the module's `start()` has registered the shell's event listeners. The HUD
 * page subscribed (for the `ui` doorbell that applies "move the calendar card
 * left" said in chat) and never called `start()`, so layout commands were read
 * once at page load and never again while the window stayed open.
 *
 * WHAT IT PROVES, without a browser: for each window's page, follow its local
 * imports (static ones from the page's inline and external module scripts, and
 * dynamic `import("./x.js")` ones); if anything in that closure subscribes to
 * the link, something in it must call `start()` on it. A page with no
 * subscriber is not asked to.
 */
import assert from "node:assert/strict";
import { readFileSync, readdirSync, existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const SRC = join(dirname(fileURLToPath(import.meta.url)), "..", "src");
const SUB = /\b(onEvent|onLink|onQueue)\s*\(/;
const SUB_IMPORT = /\b(onEvent|onLink|onQueue)\b/;
const read = (f) => readFileSync(join(SRC, f), "utf8");
const strip = (t) => t.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:\\])\/\/.*$/gm, "$1");

function localImports(text) {
  const out = new Set();
  const re = /(?:\bfrom\s*|\bimport\s*\(\s*|\bimport\s+)["']\.\/([\w.-]+\.js)["']/g;
  for (let m; (m = re.exec(text));) out.add(m[1]);
  const sc = /<script[^>]*\ssrc=["']\.?\/?([\w.-]+\.js)["']/g;
  for (let m; (m = sc.exec(text));) out.add(m[1]);
  return out;
}
function closure(page) {
  const seen = new Map();
  const todo = [page];
  while (todo.length) {
    const f = todo.pop();
    if (seen.has(f) || !existsSync(join(SRC, f))) continue;
    const text = strip(read(f));
    seen.set(f, text);
    for (const n of localImports(text)) todo.push(n);
  }
  return seen;
}
// `start` is only the link's when this file got it from jarvis-link.js: a
// named import or destructuring that includes `start` (then a bare `start()`),
// or a name bound to the whole module (then `name.start(`).
function startsLink(text) {
  const L = String.raw`["']\.\/jarvis-link\.js["']`;
  const named = new RegExp(String.raw`\{[^}]*\bstart\b[^}]*\}\s*(?:from\s*|=\s*await\s+import\(\s*)` + L);
  const alias = text.match(/\bstart\s+as\s+(\w+)/);
  const local = alias ? alias[1] : "start";
  if (named.test(text) && new RegExp(String.raw`(^|[^.\w])${local}\(`).test(text)) return true;
  const names = new Set();
  for (const re of [
    new RegExp(String.raw`import\(\s*` + L + String.raw`\s*\)\s*\.then\(\s*\(?\s*(\w+)`, "g"),
    new RegExp(String.raw`import\s*\*\s*as\s+(\w+)\s+from\s*` + L, "g"),
    new RegExp(String.raw`(\w+)\s*=\s*await\s+import\(\s*` + L, "g"),
  ]) for (let m; (m = re.exec(text));) names.add(m[1]);
  return [...names].some((n) => new RegExp(String.raw`\b${n}\.start\(\)`).test(text));
}

let passed = 0;
const bad = [];
for (const page of readdirSync(SRC).filter((f) => f.endsWith(".html"))) {
  const files = closure(page);
  if (!files.has("jarvis-link.js")) continue;
  const subscribers = [...files].filter(([f, t]) => f !== "jarvis-link.js"
    && /\b(onEvent|onLink|onQueue)\b/.test(t)).map(([f]) => f);
  if (!subscribers.length) continue;
  const starters = [...files].filter(([f, t]) => f !== "jarvis-link.js" && startsLink(t)).map(([f]) => f);
  if (starters.length) passed += 1;
  else bad.push(`${page} (subscribers: ${subscribers.slice(0, 4).join(", ")})`);
}
assert.ok(passed > 0, "the scan found no window that uses the link - the scan itself is broken");
if (bad.length) {
  console.log("FAIL  these windows subscribe to jarvis-link.js and never call start():\n  " + bad.join("\n  "));
  process.exit(1);
}
console.log(`ok    ${passed} windows that listen to the link also start it`);
