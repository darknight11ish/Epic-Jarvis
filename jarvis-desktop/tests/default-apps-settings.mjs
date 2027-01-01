/**
 * Settings, "Default apps" (src/default-apps-settings.js): the pure helper,
 * and that the page, the script and the Rust commands agree.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { linesOf, MODES } from "../src/default-apps-settings.js";

const here = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(here, "..", p), "utf8");

const view = {
  mode: "scan",
  categories: [
    { id: "browser", title: "Web browser", kept: "Firefox", yours: "" },
    { id: "maps", title: "Maps", kept: "", yours: "Waze" },
  ],
};
assert.deepEqual(linesOf(view).map((l) => l.text), [
  "Web browser: Firefox",
  "Maps: Waze (you told Atlas to use it)",
]);
assert.equal(linesOf({ ...view, mode: "ask" })[0].text, "Web browser: asked each time");
assert.deepEqual(linesOf({ available: false }), []);
assert.deepEqual(MODES.map((m) => m.id), ["ask", "scan"]);

const page = read("src/settings.html");
for (const id of ["da-mode", "da-list", "da-refresh", "da-delete", "da-status"]) {
  assert.ok(page.includes(`id="${id}"`), `settings.html has #${id}`);
}
assert.ok(page.includes('src="default-apps-settings.js"'), "settings.html loads the module");
const js = read("src/default-apps-settings.js");
assert.ok(js.includes('invoke("get_default_apps")') && js.includes('invoke("change_default_apps"'));
assert.ok(read("src-tauri/src/default_apps.rs").includes('"/api/default-apps"'));
console.log("default-apps-settings: ok");
