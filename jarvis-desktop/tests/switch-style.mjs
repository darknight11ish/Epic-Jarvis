/**
 * switch-style.mjs - real switches and how they move (2026-12-20): the choice
 * and where it is kept (src/switch-style.js), the stylesheet (src/switches.css),
 * the pages that wear it, and the chat route that changes it.
 *
 * Plain Node, no browser. It does not see the animation on a screen.
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as S from "../src/switch-style.js";
import * as A from "../src/app-settings-route.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");

const fails = [];
const check = async (name, fn) => {
  try {
    await fn();
    console.log(`ok    ${name}`);
  } catch (e) {
    fails.push(name);
    console.log(`FAIL  ${name}\n      ${e.message}`);
  }
};

function fakeStorage(start = {}, refuse = false) {
  const data = { ...start };
  return {
    data,
    getItem: (k) => (k in data ? data[k] : null),
    setItem: (k, v) => {
      if (refuse) throw new Error("quota");
      data[k] = String(v);
    },
  };
}

await check("by importance is the default, and only the four choices are kept", () => {
  assert.deepEqual([...S.SWITCH_MODES], ["importance", "charge", "drop", "plain"]);
  assert.equal(S.readSwitchStyle(fakeStorage()), "importance");
  assert.equal(S.readSwitchStyle(fakeStorage({ "jarvis.switches": "disco" })), "importance");
  assert.equal(S.readSwitchStyle({ getItem() { throw new Error("no"); } }), "importance");
  const st = fakeStorage();
  assert.equal(S.saveSwitchStyle("plain", st), true);
  assert.equal(S.readSwitchStyle(st), "plain");
  assert.equal(S.saveSwitchStyle("disco", st), false);
  assert.equal(S.saveSwitchStyle("drop", fakeStorage({}, true)), false);
  for (const m of S.SWITCH_MODES) assert.ok(S.SWITCH_INFO[m].label && S.SWITCH_INFO[m].line);
});

await check("big switches charge only when turned on; everyday ones are a drop", () => {
  assert.equal(S.effectFor("importance", true, true), "charge");
  assert.equal(S.effectFor("importance", true, false), "plain", "off is quiet");
  assert.equal(S.effectFor("importance", false, true), "drop");
  assert.equal(S.effectFor("importance", false, false), "drop");
  assert.equal(S.effectFor("charge", false, true), "charge");
  assert.equal(S.effectFor("charge", false, false), "plain");
  assert.equal(S.effectFor("drop", true, true), "drop");
  assert.equal(S.effectFor("plain", true, true), "plain");
});

await check("with animation off in Windows nothing moves, whatever is picked", () => {
  for (const m of S.SWITCH_MODES) assert.equal(S.effectFor(m, true, true, true), "none");
  assert.equal(S.isStill({ matchMedia: () => ({ matches: true }) }), true);
  assert.equal(S.isStill({}), false);
  const css = read("src/switches.css");
  const still = css.slice(css.indexOf("@media (prefers-reduced-motion: reduce)"));
  assert.match(still, /animation: none !important/);
  assert.match(still, /transition: none !important/);
});

await check("a card that is still waiting, or a held box, is not celebrated", () => {
  assert.equal(S.reallyOn({ checked: true }), true);
  assert.equal(S.reallyOn({ checked: true, indeterminate: true }), false);
  assert.equal(S.reallyOn({ checked: true, disabled: true }), false);
  assert.equal(S.reallyOn({ checked: false }), false);
});

await check("the stylesheet draws exactly the switches the script moves", () => {
  const css = read("src/switches.css").replace(/\s+/g, " ");
  const list = `${S.SWITCH_PARENTS.map((p) => `${p} > input`).join(", ")}, .switch, [role="switch"]`;
  assert.ok(css.includes(`input[type="checkbox"]:is(${list}):not(.tick)`), "selector");
  assert.match(css, /forced-colors: active/);
});

await check("the pages with switches wear them, and the big ones exist", () => {
  for (const page of ["settings.html", "brain.html", "index.html"]) {
    const html = read(`src/${page}`);
    assert.ok(html.includes('<link rel="stylesheet" href="switches.css" />'), `${page} css`);
    assert.ok(html.includes('<script type="module" src="switches-on.js"></script>'), `${page} js`);
  }
  const settings = read("src/settings.html");
  for (const id of S.BIG_SWITCHES) assert.ok(settings.includes(`id="${id}"`), id);
  const bar = read("src/index.html");
  for (const id of S.BIG_BUTTONS) assert.ok(bar.includes(`id="${id}"`), id);
});

await check("asking by chat sets it through the same save", async () => {
  assert.deepEqual(A.parseAppSetting({ app_setting: { key: "toggle_style", value: "charge" } }),
    { key: "toggle_style", value: "charge" });
  assert.equal(A.parseAppSetting({ app_setting: { key: "toggle_style", value: "on" } }), null);
  const saved = [];
  const deps = { invoke: async () => null, saveSwitchStyle: (m) => { saved.push(m); return true; } };
  assert.equal(await A.applyAppSetting({ key: "toggle_style", value: "plain" }, deps), "");
  assert.deepEqual(saved, ["plain"]);
  assert.match(await A.applyAppSetting({ key: "toggle_style", value: "drop" },
    { ...deps, saveSwitchStyle: () => false }), /could not be changed/);
});

if (fails.length) {
  console.log(`\n${fails.length} failed`);
  process.exit(1);
}
console.log("\nall passed");
