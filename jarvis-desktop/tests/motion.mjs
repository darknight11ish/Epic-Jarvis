/**
 * motion.mjs - the one Motion setting (2026-12-21): src/motion.js, what it does
 * to switches, the pages that wear it, and the chat route that changes it.
 * Plain Node, no browser: it does not see anything move.
 */
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as M from "../src/motion.js";
import * as S from "../src/switch-style.js";
import * as P from "../src/status-art.js";
import * as A from "../src/app-settings-route.js";

const SRC = join(dirname(fileURLToPath(import.meta.url)), "..", "src");
const read = (f) => readFileSync(join(SRC, f), "utf8");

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
const store = (start = {}) => {
  const d = { ...start };
  return { getItem: (k) => d[k] ?? null, setItem: (k, v) => { d[k] = String(v); }, d };
};
const root = () => {
  const attrs = {};
  return {
    attrs,
    setAttribute: (k, v) => { attrs[k] = v; },
    removeAttribute: (k) => { delete attrs[k]; },
  };
};
const windows = (reduced) => ({ matchMedia: () => ({ matches: reduced }) });

await check("unreadable or unknown storage is Standard", () => {
  assert.equal(M.readMotion(store({ [M.MOTION_KEY]: "nonsense{" })).style, "standard");
  assert.equal(M.readMotion(store({ [M.MOTION_KEY]: '{"style":"wild"}' })).style, "standard");
});
await check("Standard leaves the page untouched; others mark it", () => {
  const r = root();
  M.saveMotionStyle("calm", store(), r);
  assert.equal(r.attrs["data-motion"], "calm");
  M.saveMotionStyle("standard", store(), r);
  assert.deepEqual(r.attrs, {});
  assert.equal(M.saveMotionStyle("warp", store(), r), false);
});
await check("turning an area off picks Custom and marks it", () => {
  const st = store();
  const r = root();
  M.saveMotionArea("cards", false, st, r);
  M.saveMotionArea("faces", false, st, r);
  assert.equal(r.attrs["data-motion"], "custom");
  assert.equal(r.attrs["data-motion-off"], "faces cards");
  M.saveMotionArea("cards", true, st, r);
  assert.deepEqual(M.readMotion(st),
    { style: "custom", off: ["faces"], speed: "half", rate: "screen", themeColours: true });
});
await check("Windows' own setting always wins", () => {
  for (const style of M.MOTION_STYLES) {
    const st = store({ [M.MOTION_KEY]: JSON.stringify({ style }) });
    assert.equal(S.isStill(windows(true), st), true, style);
  }
});
await check("Still and Custom hold switches; the styles pick their animation", () => {
  const still = store({ [M.MOTION_KEY]: '{"style":"still"}' });
  assert.equal(S.isStill(windows(false), still), true);
  assert.equal(S.isStill(windows(false), store()), false);
  assert.equal(M.switchModeFor({ style: "calm" }, "importance"), "plain");
  assert.equal(M.switchModeFor({ style: "liquid" }, "importance"), "drop");
  assert.equal(M.switchModeFor({ style: "scifi" }, "drop"), "charge");
  assert.equal(M.switchModeFor({ style: "scifi" }, "plain"), "plain");
});
await check("chat changes it through app_setting", async () => {
  const saved = [];
  const deps = {
    saveMotionStyle: (v) => { saved.push(v); return true; },
    saveMotionArea: (a, on) => { saved.push(`${a}:${on}`); return true; },
  };
  for (const [key, value] of [["motion", "lively"], ["motion_cards", "off"]]) {
    const change = A.parseAppSetting({ app_setting: { key, value } });
    assert.equal(await A.applyAppSetting(change, deps), "");
  }
  assert.deepEqual(saved, ["lively", "cards:false"]);
});
await check("every page with its own theme wears the setting", () => {
  for (const f of readdirSync(SRC).filter((n) => n.endsWith(".html"))) {
    if (f === "jarvis_hud.html" || !read(f).includes('href="theme.css"')) continue;
    assert.ok(read(f).includes('href="motion.css"'), `${f} has no motion.css`);
    assert.ok(read(f).includes('src="motion-on.js"'), `${f} has no motion-on.js`);
  }
});
await check("the main window wears it after its own styles, and Still stops the map", () => {
  const hud = read("jarvis_hud.html");
  // Its own copy: the page's server is asked for nothing new.
  const last = [...hud.matchAll(/<style[^>]*>\r?\n([\s\S]*?)<\/style>/g)].at(-1)[1];
  assert.equal(last.replace(/\r/g, ""), read("motion.css").replace(/\r/g, ""));
  assert.ok(hud.includes(`"${M.MOTION_KEY}"`));
  assert.match(hud, /get reduced\(\)\{[^}]*data-motion[^}]*"still"/);
});
await check("no page writes a speed the Motion setting cannot reach", () => {
  for (const f of ["style.css", "widget.css", "jarvis_hud.html"]) {
    const css = f.endsWith(".html")
      ? [...read(f).matchAll(/<style[^>]*>([\s\S]*?)<\/style>/g)].map((m) => m[1]).join("\n") : read(f);
    for (const m of css.replace(/\/\*[\s\S]*?\*\//g, "")
      .matchAll(/(?:^|[;{\s])((?:transition|animation)(?:-duration)?):([^;{}]*)[;}]/g)) {
      if (/!important|\bnone\b/.test(m[2])) continue;
      const bare = m[2].replace(/calc\([\d.]+m?s \* var\(--(?:loop-)?pace, 1\)\)/g, "")
        .match(/(?<![\w.])\d*\.?\d+m?s\b/);
      assert.equal(bare, null, `${f}: ${m[1]}:${m[2].trim()} ignores the Motion setting`);
    }
  }
});
await check("each status picture has its own Custom part, held still on its own", () => {
  for (const [kind, area] of Object.entries(P.ART_AREA)) {
    assert.ok(M.MOTION_AREAS.includes(area), area);
    const custom = { style: "custom", off: [area] };
    assert.equal(P.artMoves(kind, custom, false), false);
    assert.equal(P.artMoves(kind, M.normaliseMotion(null), false), true);
    assert.equal(P.artMoves(kind, M.normaliseMotion(null), true), false);
  }
});
await check("a one-off picture is not played while it is held still", () => {
  const added = [];
  const doc = {
    body: { append: (n) => added.push(n) },
    createElement: () => ({}), createElementNS: () => ({}), querySelector: () => null,
  };
  const still = { style: "still", off: [] };
  assert.equal(P.playMoment("approve", { doc, motion: still, systemStill: false }), false);
  assert.equal(P.playMoment("wait", { doc }), false);
  assert.equal(added.length, 0);
});
await check("quiet hours: the start is quiet, the end is not, midnight is crossed", () => {
  const at = (h, m = 0) => h * 60 + m;
  assert.equal(P.quietNow(true, "22:00", "07:00", at(22)), true);
  assert.equal(P.quietNow(true, "22:00", "07:00", at(3)), true);
  assert.equal(P.quietNow(true, "22:00", "07:00", at(7)), false);
  assert.equal(P.quietNow(false, "22:00", "07:00", at(23)), false);
  assert.equal(P.quietNow(true, "09:00", "09:00", at(9)), false);
  assert.equal(P.quietNow(true, "", "07:00", at(3)), false);
});
await check("the face page reads the same key", () => {
  assert.ok(read("faces.html").includes(`"${M.MOTION_KEY}"`));
});

await check("half speed is the start; faster and slower stop at the ends", () => {
  assert.equal(M.readMotion(store()).speed, "half");
  assert.equal(M.speedNow(store()), 0.5);
  const st = store();
  M.saveAnimationSpeed("faster", st, root());
  assert.equal(M.readMotion(st).speed, "three_quarters");
  M.saveAnimationSpeed("faster", st, root());
  M.saveAnimationSpeed("faster", st, root());
  assert.equal(M.readMotion(st).speed, "full");
  assert.equal(M.saveAnimationSpeed("warp", st, root()), false);
  M.saveMotionStyle("scifi", st, root());
  assert.equal(M.readMotion(st).speed, "full", "a style keeps the speed");
  assert.equal(M.scaledMs(200, store()), 400);
});
await check("the screen's rate unless 60 is picked or energy saver is on", () => {
  assert.equal(M.capsAt60(M.normaliseMotion(null)), false);
  assert.equal(M.capsAt60(M.normaliseMotion(null), true), true);
  const st = store();
  M.saveFrameRate("60", st, root());
  assert.equal(M.capsAt60(M.readMotion(st)), true);
});
await check("theme colours on by default; off marks the page Atlas blue", () => {
  const r = root();
  const st = store();
  M.saveThemeColours(false, st, r);
  assert.equal(r.attrs["data-anim-colours"], "atlas");
  M.saveThemeColours(true, st, r);
  assert.equal(r.attrs["data-anim-colours"], undefined);
});
await check("sci-fi draws one line round the whole group, not one per box", () => {
  const box = (left, top) => ({ left, top, width: 100, height: 40 });
  assert.deepEqual(M.groupBox([box(10, 10), box(120, 10), box(10, 60)], 800, 600),
    { left: 10, top: 10, width: 210, height: 90 });
  assert.equal(M.groupBox([], 800, 600), null);
});

if (fails.length) process.exit(1);
