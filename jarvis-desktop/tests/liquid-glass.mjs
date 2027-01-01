/**
 * liquid-glass.mjs - the Liquid Glass theme on this computer (2026-12-30):
 * off to start, what it saves, the refraction map, and text contrast at every
 * step of the slider on Reactor and Daylight.
 *
 * Plain Node, no browser.
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as L from "../src/liquid.js";
import * as A from "../src/app-settings-route.js";
import * as C from "../src/glass-choice.js";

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

const fakeStorage = (start = {}) => {
  const data = { ...start };
  return { data, getItem: (k) => (k in data ? data[k] : null), setItem: (k, v) => { data[k] = String(v); } };
};

const fakeRoot = () => {
  const attrs = {};
  const vars = {};
  return {
    attrs, vars,
    setAttribute: (k, v) => { attrs[k] = v; },
    removeAttribute: (k) => { delete attrs[k]; },
    style: { setProperty: (k, v) => { vars[k] = v; }, removeProperty: (k) => { delete vars[k]; } },
  };
};

await check("off to start, and off leaves nothing on the page", () => {
  assert.equal(L.readLiquid(fakeStorage()), "off");
  assert.equal(L.readClear(fakeStorage()), 50);
  const root = fakeRoot();
  L.saveLiquid("aurora", fakeStorage(), root);
  assert.equal(root.attrs["data-liquid"], "aurora");
  L.paintLiquid("off", 50, root);
  assert.deepEqual(root.attrs, {});
  assert.deepEqual(root.vars, {});
});

await check("the slider is 0 to 100, and more or less move a step", () => {
  assert.equal(L.normaliseClear("300"), 100);
  assert.equal(L.normaliseClear(-4), 0);
  assert.equal(L.normaliseClear("x"), 50);
  assert.equal(L.stepClear(90, "more"), 100);
  assert.equal(L.stepClear(50, "less"), 25);
  for (const s of Object.keys(L.LIQUID_RANGES)) assert.ok(L.keepAt(s, 100) < L.keepAt(s, 0), s);
});

await check("chat turns it on, off, and moves the slider", async () => {
  const s = fakeStorage();
  const deps = { applyGlass: (k, v) => C.applyGlassChange(k, v, s, fakeRoot()) };
  for (const value of ["on", "off", "more"]) {
    const change = A.parseAppSetting({ app_setting: { key: "liquid_glass", value } });
    assert.deepEqual(change, { key: "liquid_glass", value });
    assert.equal(await A.applyAppSetting(change, deps), "");
  }
  assert.equal(C.readGlassChoice(s), "liquid");
  assert.equal(C.readSeeThrough(s), 75);
  // Turning off the glass that is not showing changes nothing.
  await A.applyAppSetting({ key: "aurora_glass", value: "on" }, deps);
  await A.applyAppSetting({ key: "liquid_glass", value: "off" }, deps);
  assert.equal(C.readGlassChoice(s), "aurora");
  await A.applyAppSetting({ key: "aurora_glass", value: "off" }, deps);
  assert.equal(C.readGlassChoice(s), "frosted");
  await A.applyAppSetting({ key: "glass", value: "off" }, deps);
  assert.equal(C.readGlassChoice(s), "off");
});

await check("what was picked before the controls became one carries over", () => {
  const s = fakeStorage();
  assert.equal(C.readGlassChoice(s), "frosted", "the old default");
  s.setItem("jarvis.glassLevel", "high");
  assert.equal(C.readSeeThrough(s), 80);
  s.setItem("jarvis.liquid", "liquid");
  s.setItem("jarvis.liquidClear", "30");
  assert.equal(C.readGlassChoice(s), "liquid");
  assert.equal(C.readSeeThrough(s), 30, "a glass theme's own slider wins");
  C.saveSeeThrough(10, s, fakeRoot());
  assert.equal(s.getItem("jarvis.glassLevel"), "low");
});

await check("the refraction map bends only the edge, and always inward", () => {
  const w = 200;
  const h = 80;
  const map = L.displacementMap(w, h, 20);
  const at = (x, y) => [map[(y * w + x) * 4], map[(y * w + x) * 4 + 1]];
  assert.deepEqual(at(100, 40), [128, 128], "the middle is flat");
  assert.ok(at(0, 40)[0] > 200, "the left edge looks rightwards");
  assert.ok(at(w - 1, 40)[0] < 56, "the right edge looks leftwards");
  assert.ok(at(100, 0)[1] > 200, "the top edge looks down");
  assert.ok(at(100, h - 1)[1] < 56, "the bottom edge looks up");
});

await check("every page wears it, and the desktop app's main window too", () => {
  for (const page of ["index.html", "widget.html", "settings.html", "brain.html"]) {
    const html = read(`src/${page}`);
    assert.ok(html.includes('href="liquid.css"'), page);
    assert.ok(html.includes('src="liquid-follow.js"'), page);
  }
  const boot = read("src-tauri/src/hud_bootstrap.js");
  assert.ok(boot.includes('"liquid.css"') && boot.includes('"liquid-follow.js"'));
});

await check("the slider runs from tinted and frosted to ultra clear", () => {
  assert.ok(L.frostAt(0) > L.frostAt(50) && L.frostAt(50) > L.frostAt(100));
  assert.ok(L.tintAt(0) > L.tintAt(100) && L.tintAt(100) === 0);
  const root = fakeRoot();
  L.paintLiquid("liquid", 50, root);
  assert.ok(root.vars["--lg-frost"] && root.vars["--lg-tint"]);
  L.paintLiquid("off", 50, root);
  assert.deepEqual(root.vars, {});
});

await check("one variable slows every glass movement, and nothing caps the frame rate", async () => {
  const doc = (v) => ({ documentElement: {}, defaultView: { getComputedStyle: () => ({ getPropertyValue: () => v }) } });
  assert.equal(L.slowness(doc("")), 1);
  assert.equal(L.slowness(doc(" 2 ")), 2);
  assert.equal(L.slowness(doc("0")), 1);
  const drop = await import("../src/liquid-drop.js");
  assert.ok(drop.DROP_MS >= 1200, "a calm pace");
  for (const f of ["src/liquid.js", "src/liquid-drop.js"]) {
    assert.ok(!/setInterval|1000 \/ (30|60)/.test(read(f)), f);
  }
});

await check("nothing the glass draws goes over a face", () => {
  for (const s of [".reactor", ".face-wrap", ".now-face", ".rail-mark"]) assert.ok(L.FACE_SELECTOR.includes(s), s);
  const js = read("src/liquid.js");
  assert.ok(js.includes("event.target.closest(FACE_SELECTOR)") && js.includes("el.querySelector(FACE_SELECTOR)"));
  assert.ok(!/(\.reactor|\.face-wrap|\.now-face|\.rail-mark)/.test(read("src/liquid.css")));
});

/* ---- contrast -------------------------------------------------------- */

const css = read("src/theme.css");
function block(selector) {
  const from = css.indexOf(selector);
  const body = css.slice(css.indexOf("{", from) + 1, css.indexOf("\n}", from));
  const tokens = {};
  for (const m of body.matchAll(/(--[a-z0-9-]+):\s*([^;]+);/g)) tokens[m[1]] = m[2].trim();
  return tokens;
}
function colour(value) {
  if (value.startsWith("#")) return [1, 3, 5].map((i) => parseInt(value.slice(i, i + 2), 16)).concat(1);
  const n = value.match(/[\d.]+/g).map(Number);
  return n.length === 4 ? n : [...n, 1];
}
const over = (top, under, a) => [0, 1, 2].map((i) => top[i] * a + under[i] * (1 - a));
const lum = (c) => [0.2126, 0.7152, 0.0722].reduce((sum, w, i) => {
  const v = c[i] / 255;
  return sum + w * (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
}, 0);
const ratio = (a, b) => {
  const [x, y] = [lum(a) + 0.05, lum(b) + 0.05].sort((p, q) => q - p);
  return x / y;
};
const inks = (t, clear) => {
  const full = clear >= L.LIQUID_FULL_TEXT_AT;
  return { text: t["--text"], muted: full ? t["--text"] : t["--text-muted"], faint: full ? t["--text"] : t["--text-muted"] };
};

for (const theme of ["deep-space", "paper"]) {
  const t = block(`[data-theme="${theme}"] {`);
  const rgb = (name) => t[name].split(/\s+/).map(Number);
  const bg = colour(t["--bg-window"]);
  const surface = colour(t["--surface-1"]);
  const sheets = read("src/liquid.css");
  // The strongest point of each pool in the stylesheet, both under one card.
  const field = over(rgb("--info-rgb"), over(rgb("--accent-rgb"), bg, 0.28), 0.26);
  assert.ok(sheets.includes("rgb(var(--accent-rgb) / 0.28)") && sheets.includes("rgb(var(--info-rgb) / 0.26)"));

  await check(`${theme}: words on cards and rails stay readable at every step`, () => {
    for (let clear = 0; clear <= 100; clear += 5) {
      for (const surfaceName of ["card", "nav"]) {
        const ground = over(surface, field, L.keepAt(surfaceName, clear) * surface[3]);
        for (const [name, ink] of Object.entries(inks(t, clear))) {
          const r = ratio(colour(ink), ground);
          assert.ok(r >= 4.5, `${surfaceName} at ${clear}: ${name} is ${r.toFixed(2)}`);
        }
      }
    }
  });

  await check(`${theme}: words on Liquid Glass tabs stay readable from tinted to ultra clear`, () => {
    const under = over(rgb("--info-rgb"), over(rgb("--accent-rgb"), bg, 0.2), 0.22);
    for (let clear = 0; clear <= 100; clear += 5) {
      const tinted = over(rgb("--accent-rgb"), surface, L.tintAt(clear) / 100);
      const ground = over(tinted, under, L.keepAt("clearNav", clear) * surface[3]);
      for (const [name, ink] of Object.entries(inks(t, clear))) {
        const r = ratio(colour(ink), ground);
        assert.ok(r >= 4.5, `clearNav at ${clear}: ${name} is ${r.toFixed(2)}`);
      }
    }
  });

  await check(`${theme}: words on the bar and widget stay readable over a black or white desktop`, () => {
    for (let clear = 0; clear <= 100; clear += 5) {
      for (const desktop of [[0, 0, 0], [255, 255, 255]]) {
        for (const surfaceName of theme === "paper" ? ["barDaylight"] : ["bar", "board"]) {
          const ground = over(bg, desktop, L.keepAt(surfaceName, clear) * bg[3]);
          for (const [name, ink] of Object.entries(inks(t, clear))) {
            const r = ratio(colour(ink), ground);
            assert.ok(r >= 4.5, `${surfaceName} at ${clear} over ${desktop[0]}: ${name} is ${r.toFixed(2)}`);
          }
        }
      }
    }
  });
}

if (fails.length) {
  console.log(`\n${fails.length} failed: ${fails.join(", ")}`);
  process.exit(1);
}
