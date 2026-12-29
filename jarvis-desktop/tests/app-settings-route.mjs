/**
 * app-settings-route.mjs - "turn off the floating face", "switch to the light
 * theme" asked in the Atlas bar (typed or Live). The PC names the change in
 * X-Jarvis-Route's `app_setting`; this computer applies it
 * (src/app-settings-route.js, docs/JARVIS-API.md).
 *
 * Plain Node, no browser.
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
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

await check("text size moves one button, or to the nearest one", async () => {
  assert.equal(A.nextTextSize("bigger", 1), 1.15);
  assert.equal(A.nextTextSize("bigger", 1.75), null);
  assert.equal(A.nextTextSize("smaller", 1.75), 1.5);
  assert.equal(A.nextTextSize("smaller", 0.9), null);
  assert.equal(A.nextTextSize("130", 1), 1.3);
  assert.equal(A.nextTextSize("100", 1), null);
  const change = A.parseAppSetting({ app_setting: { key: "text_size", value: "bigger" } });
  let set = null;
  const deps = { textSize: () => 1, setTextSize: (z) => { set = z; } };
  assert.equal(await A.applyAppSetting(change, deps), "");
  assert.equal(set, 1.15);
  assert.match(await A.applyAppSetting(change, { ...deps, textSize: () => 1.5 }), /already that size/);
  const buttons = read("src/settings.js").match(/TEXT_SIZES = \[([^\]]+)\]/)[1].split(",").map(Number);
  assert.deepEqual([...A.TEXT_SIZES], buttons);
});

/** A fake Tauri: records each call, answers get_* from `state`. */
function fakeDeps(state = {}, refuse = "") {
  const calls = [];
  const saved = {};
  return {
    calls,
    saved,
    deps: {
      invoke: async (cmd, args) => {
        calls.push([cmd, args]);
        if (cmd === refuse) throw new Error("the PC refused it");
        if (cmd === "get_floating") return state.floating || { enabled: false, clickThrough: false };
        if (cmd === "get_theme_prefs") return state.theme || { follow_system: false };
        return null;
      },
      saveHeard: (on) => { saved.heard = on; return state.storage !== false; },
      saveOpenBarShown: (on) => { saved.openBar = on; return state.storage !== false; },
    },
  };
}

await check("only the PC app's own keys and values are acted on", () => {
  assert.deepEqual(A.parseAppSetting({ app_setting: { key: "theme", value: "daylight" } }),
    { key: "theme", value: "daylight" });
  assert.deepEqual(A.parseAppSetting({ app_setting: { key: "floating_face", value: "off" } }),
    { key: "floating_face", value: "off" });
  for (const bad of [
    null, {}, { app_setting: "theme" },
    { app_setting: { key: "app_lock", value: "off" } },        // the phone's
    { app_setting: { key: "floating_bubble", value: "on" } },  // the phone's
    { app_setting: { key: "theme", value: "deep-space" } },    // not a PC id
    { app_setting: { key: "progress_box", value: "maybe" } },
    { app_setting: { key: "__proto__", value: "on" } },
  ]) {
    assert.equal(A.parseAppSetting(bad), null, JSON.stringify(bad));
  }
});

await check("the floating face keeps the click-through half as it was", async () => {
  const f = fakeDeps({ floating: { enabled: true, clickThrough: true } });
  assert.equal(await A.applyAppSetting({ key: "floating_face", value: "off" }, f.deps), "");
  assert.deepEqual(f.calls.at(-1), ["set_floating", { enabled: false, clickThrough: true }]);
  const g = fakeDeps({ floating: { enabled: true, clickThrough: false } });
  await A.applyAppSetting({ key: "floating_click_through", value: "on" }, g.deps);
  assert.deepEqual(g.calls.at(-1), ["set_floating", { enabled: true, clickThrough: true }]);
});

await check("a named theme turns off following the system first", async () => {
  const f = fakeDeps({ theme: { follow_system: true } });
  await A.applyAppSetting({ key: "theme", value: "daylight" }, f.deps);
  assert.deepEqual(f.calls.slice(1), [
    ["set_theme_follow_system", { follow: false }],
    ["set_theme", { theme: "paper" }],
  ]);
  const g = fakeDeps({ theme: { follow_system: false } });
  await A.applyAppSetting({ key: "theme", value: "contrast" }, g.deps);
  assert.deepEqual(g.calls.slice(1), [["set_theme", { theme: "high-contrast" }]]);
});

await check("every PC theme name maps to a theme this app ships", () => {
  const shipped = ["deep-space", "paper", "high-contrast"];
  for (const name of A.PC_KEYS.theme) assert.ok(shipped.includes(A.THEME_IDS[name]), name);
});

await check("undo that puts the theme from before back, once", async () => {
  const mem = new Map();
  const storage = { getItem: (k) => mem.get(k) ?? null,
    setItem: (k, v) => mem.set(k, v), removeItem: (k) => mem.delete(k) };
  const change = A.parseAppSetting({ app_setting: { key: "theme", value: "previous" } });
  assert.deepEqual(change, { key: "theme", value: "previous" });
  const run = async (theme, value) => {
    const f = fakeDeps({ theme });
    f.deps.storage = storage;
    return { line: await A.applyAppSetting({ key: "theme", value }, f.deps), calls: f.calls.slice(1) };
  };
  assert.equal((await run({ theme: "deep-space", follow_system: false }, "previous")).line,
    A.NO_THEME_BEFORE);
  await run({ theme: "deep-space", follow_system: true }, "daylight");
  // Changed by hand since: left alone.
  const moved = await run({ theme: "high-contrast", follow_system: false }, "previous");
  assert.equal(moved.line, A.THEME_MOVED_ON);
  assert.deepEqual(moved.calls, []);
  const back = await run({ theme: "paper", follow_system: false }, "previous");
  assert.equal(back.line, "");
  assert.deepEqual(back.calls, [
    ["set_theme", { theme: "deep-space" }],
    ["set_theme_follow_system", { follow: true }],
  ]);
  assert.equal((await run({ theme: "deep-space", follow_system: true }, "previous")).line,
    A.NO_THEME_BEFORE);
});

await check("progress box, following the system, sound and open-bar button", async () => {
  const f = fakeDeps();
  await A.applyAppSetting({ key: "progress_box", value: "on" }, f.deps);
  await A.applyAppSetting({ key: "follow_system", value: "off" }, f.deps);
  assert.deepEqual(f.calls, [
    ["set_progress_box", { on: true }],
    ["set_theme_follow_system", { follow: false }],
  ]);
  await A.applyAppSetting({ key: "heard_sound", value: "on" }, f.deps);
  await A.applyAppSetting({ key: "open_bar_button", value: "off" }, f.deps);
  assert.deepEqual(f.saved, { heard: true, openBar: false });
});

await check("a refusal is said out loud, and says nothing changed", async () => {
  const f = fakeDeps({}, "set_progress_box");
  const line = await A.applyAppSetting({ key: "progress_box", value: "on" }, f.deps);
  assert.match(line, /could not be changed on this computer: the PC refused it/);
  assert.match(line, /Nothing changed/);
  const g = fakeDeps({ storage: false });
  assert.match(await A.applyAppSetting({ key: "heard_sound", value: "on" }, g.deps), /could not be changed/);
});

await check("the floating face's size: named steps, one step bigger or smaller, and the ends", async () => {
  assert.deepEqual(A.parseAppSetting({ app_setting: { key: "floating_size", value: "bigger" } }),
    { key: "floating_size", value: "bigger" });
  assert.equal(A.parseAppSetting({ app_setting: { key: "floating_size", value: "500" } }), null);
  assert.equal(A.nextFloatingSize("small", 240), 160);
  assert.equal(A.nextFloatingSize("huge", 160), 300);
  assert.equal(A.nextFloatingSize("bigger", 200), 240);
  assert.equal(A.nextFloatingSize("smaller", 200), 160);
  assert.equal(A.nextFloatingSize("bigger", 300), null, "already the biggest");
  assert.equal(A.nextFloatingSize("smaller", 160), null, "already the smallest");
  assert.equal(A.nextFloatingSize("bigger", 999), 240, "an unknown size reads as the default");
  const f = fakeDeps({ floating: { enabled: true, clickThrough: true, size: 200 } });
  assert.equal(await A.applyAppSetting({ key: "floating_size", value: "bigger" }, f.deps), "");
  assert.deepEqual(f.calls.at(-1), ["set_floating", { enabled: true, size: 240 }]);
  const off = fakeDeps({ floating: { enabled: false, clickThrough: false, size: 160 } });
  assert.equal(await A.applyAppSetting({ key: "floating_size", value: "large" }, off.deps), "");
  assert.deepEqual(off.calls.at(-1), ["set_floating", { enabled: false, size: 240 }],
    "a size asked for while the face is off is kept, and the face stays off");
  const top = fakeDeps({ floating: { enabled: true, clickThrough: false, size: 300 } });
  assert.match(await A.applyAppSetting({ key: "floating_size", value: "bigger" }, top.deps),
    /already as big as it goes/);
  assert.ok(!top.calls.some(([c]) => c === "set_floating"), "nothing is set at the end");
});

await check("the JS sizes are the Rust sizes", () => {
  const rs = read("src-tauri/src/windows.rs");
  const m = rs.match(/pub const FLOATING_SIZES: \[f64; 4\] = \[([^\]]+)\]/);
  assert.ok(m, "windows.rs FLOATING_SIZES");
  assert.deepEqual(m[1].split(",").map((x) => Number(x.trim())), [...A.FLOATING_SIZES]);
});

await check("the bar holds exactly the commands it calls, and no more", () => {
  const caps = JSON.parse(read("src-tauri/capabilities/quickbar.json"));
  assert.ok(caps.permissions.includes("bar-appearance"));
  assert.ok(!caps.permissions.includes("theme-write"), "the picker's set stays Settings' and the Brain's");
  const toml = read("src-tauri/permissions/surfaces.toml");
  const set = toml.slice(toml.indexOf('identifier = "bar-appearance"'));
  const perms = set.slice(set.indexOf("permissions = ["), set.indexOf("]") + 1);
  const listed = [...perms.matchAll(/"(allow-[a-z-]+)"/g)].map((m) => m[1]).sort();
  assert.deepEqual(listed, [
    "allow-get-floating", "allow-get-theme-prefs", "allow-set-floating",
    "allow-set-progress-box", "allow-set-theme", "allow-set-theme-follow-system",
    "allow-set-tidy-speech",
  ]);
  // One more, in the bar's own set: one shortcut at a time, when asked
  // (hotkeys.rs set_shortcut; never Stop everything).
  const src = read("src/app-settings-route.js");
  const called = [...new Set([...src.matchAll(/invoke\("([a-z_]+)"/g)].map((m) => m[1]))].sort();
  const bar = toml.slice(toml.indexOf('identifier = "quickbar-surface"'));
  assert.match(bar.slice(0, bar.indexOf("[[set]]")), /"allow-set-shortcut"/);
  assert.deepEqual(called.map((c) => `allow-${c.replace(/_/g, "-")}`).sort(),
    [...listed, "allow-set-shortcut"].sort());
});

await check("a shortcut change is one shortcut and one plain state", async () => {
  const route = (value) => ({ app_setting: { key: "shortcut", value } });
  assert.deepEqual(A.parseShortcut("toggle_quickbar:Control-Shift-Space"),
    { id: "toggle_quickbar", keys: "Control+Shift+Space" });
  assert.ok(A.parseAppSetting(route("quick_note:off")));
  // Never Stop everything, never a bare key, never an unknown word.
  for (const bad of ["stop_everything:off", "toggle_quickbar:Space", "toggle_quickbar:Control-Shift",
    "other:on", "toggle_quickbar:off:x", "toggle_quickbar"]) {
    assert.equal(A.parseAppSetting(route(bad)), null, bad);
  }
  const calls = [];
  let shown = 0;
  const deps = { invoke: async (...a) => { calls.push(a); }, showShortcutCheck: () => { shown += 1; } };
  assert.equal(await A.applyAppSetting({ key: "shortcut", value: "quick_note:off" }, deps), "");
  assert.deepEqual(calls, [["set_shortcut", { id: "quick_note", keys: "off" }]]);
  assert.equal(shown, 0);
  await A.applyAppSetting({ key: "shortcut_check", value: "run" }, deps);
  assert.equal(shown, 1);
  // A refused key says so and shows what else uses it.
  deps.invoke = async () => { throw new Error("another program holds it"); };
  const line = await A.applyAppSetting({ key: "shortcut", value: "quick_note:on" }, deps);
  assert.match(line, /another program holds it/);
  assert.equal(shown, 2);
});

await check("when a new conversation starts is saved through chat-history's own saver", async () => {
  assert.deepEqual(A.parseAppSetting({ app_setting: { key: "idle_new", value: "1h" } }),
    { key: "idle_new", value: "1h" });
  assert.equal(A.parseAppSetting({ app_setting: { key: "idle_new", value: "2h" } }), null);
  const f = fakeDeps();
  let saved = null;
  f.deps.saveIdleNew = (id) => { saved = id; return id; };
  assert.equal(await A.applyAppSetting({ key: "idle_new", value: "4h" }, f.deps), "");
  assert.equal(saved, "4h");
  assert.deepEqual(f.calls, []);
  f.deps.saveIdleNew = () => "30m";   // a storage that would not take it
  assert.match(await A.applyAppSetting({ key: "idle_new", value: "4h" }, f.deps), /could not be changed/);
  const main = read("src/main.js");
  assert.match(main, /saveIdleNew: saveIdleNewChoice/);
});

await check("the bar applies it from every answer's route", () => {
  const main = read("src/main.js");
  assert.match(main, /applyFaceTuningFromRoute\(state\.turnRoute\);\n\s*applyAppSettingFromRoute\(state\.turnRoute\);/);
});

if (fails.length) {
  console.log(`\n${fails.length} failed`);
  process.exit(1);
}
