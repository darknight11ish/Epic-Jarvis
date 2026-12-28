/**
 * hud-answer-links.mjs - a link in a finished answer never takes the HUD
 * window off its own page (2026-12-27). Browser-free: `tameLinks` is lifted out
 * of the page and run on small stand-in nodes.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const src = (name) => readFileSync(new URL(`../src/${name}`, import.meta.url), "utf8");
const page = src("jarvis_hud.html");
const from = page.indexOf("function tameLinks(node){");
assert.ok(from > 0, "tameLinks is gone from the page");
const body = page.slice(from, page.indexOf("\n}\n", from) + 2);

function run(tauri) {
  const link = (href, label) => ({ textContent: label, getAttribute: () => href, said: null,
    replaceWith(n) { this.said = n; } });
  const links = [link("https://a.example/x", "the page"), link("https://a.example/x", "https://a.example/x")];
  new Function("window", "document", `${body}; return tameLinks;`)(
    tauri ? { __TAURI__: {} } : {}, { createTextNode: (t) => t })({ querySelectorAll: () => links });
  return links;
}

const shell = run(true);
assert.deepEqual(shell.map((l) => l.said), ["the page (https://a.example/x)", "https://a.example/x"]);
console.log("ok    in the app's window an answer's links are words, address and all");

const web = run(false);
assert.deepEqual(web.map((l) => [l.said, l.target, l.rel]),
  [[null, "_blank", "noopener noreferrer"], [null, "_blank", "noopener noreferrer"]]);
console.log("ok    in a plain browser they open a new tab");

assert.match(page, /node\.innerHTML = renderMarkdown\(text\);\s*\n\s*tameLinks\(node\);/);
assert.doesNotMatch(src("chatbot-api-keys-settings.js"), /target = "_blank"/,
  "Settings opens links through settings.js's a[data-external] handler, never a new window");
console.log("ok    every answer goes through it, and Settings' key links use the real browser");
