/**
 * Every stylesheet closes what it opens. One missing "}" in brain.css put every
 * rule after it inside `.mode-rule`, so the Tasks buttons and more drew as
 * plain browser buttons (field test, 2026-12-28).
 */
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";

const dir = new URL("../src/", import.meta.url);
for (const name of readdirSync(dir).filter((f) => f.endsWith(".css"))) {
  const bare = readFileSync(new URL(name, dir), "utf8")
    .replace(/\/\*[\s\S]*?\*\/|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'/g, "");
  let depth = 0;
  for (const c of bare) {
    if (c === "{") depth += 1;
    else if (c === "}") depth -= 1;
    assert.ok(depth >= 0, `${name}: a "}" with nothing open`);
  }
  assert.equal(depth, 0, `${name}: ${depth} block(s) never closed`);
}
console.log("css-blocks: every stylesheet is balanced");
