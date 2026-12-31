/**
 * glass-look.mjs - the optional glass look on this computer (2026-12-19):
 * the choice and where it is kept (src/glass-look.js), the stylesheet that
 * paints it (src/glass.css), the four pages that wear it, the chat route that
 * changes it (src/app-settings-route.js), and text contrast on the result.
 *
 * Plain Node, no browser.
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as G from "../src/glass-look.js";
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

function fakeRoot() {
  const attrs = {};
  return {
    attrs,
    getAttribute: (k) => (k in attrs ? attrs[k] : null),
    hasAttribute: (k) => k in attrs,
    setAttribute: (k, v) => { attrs[k] = String(v); },
    removeAttribute: (k) => { delete attrs[k]; },
  };
}

function fakeWindow() {
  const on = {};
  return {
    on,
    addEventListener: (k, fn) => { (on[k] ||= []).push(fn); },
    removeEventListener: (k, fn) => { on[k] = (on[k] || []).filter((f) => f !== fn); },
    fire: (k, e) => (on[k] || []).forEach((f) => f(e)),
  };
}

await check("on is the default since 2026-12-24, and only the two choices are kept", () => {
  assert.deepEqual([...G.GLASS_MODES], ["off", "on"]);
  assert.equal(G.GLASS_DEFAULT, "on");
  assert.equal(G.readGlass(fakeStorage()), "on");
  assert.equal(G.readGlass(fakeStorage({ "jarvis.glass": "frosted" })), "on");
  assert.equal(G.readGlass(fakeStorage({ "jarvis.glass": "off" })), "off", "an off they picked stays");
  assert.equal(G.readGlass(null), "off");
  assert.equal(G.readGlass({ getItem() { throw new Error("no"); } }), "off");
  for (const m of G.GLASS_MODES) assert.ok(G.GLASS_INFO[m].label && G.GLASS_INFO[m].line);
});

await check("an older full or lite choice reads as on", () => {
  for (const old of ["full", "lite"]) {
    assert.equal(G.readGlass(fakeStorage({ "jarvis.glass": old })), "on");
  }
});

await check("saving paints the window, and an unknown value is never stored", () => {
  const st = fakeStorage();
  const root = fakeRoot();
  assert.equal(G.saveGlass("on", st, root), true);
  assert.equal(st.data["jarvis.glass"], "on");
  assert.equal(root.attrs["data-glass"], "on");
  assert.equal(G.saveGlass("off", st, root), true);
  assert.equal("data-glass" in root.attrs, false, "off leaves the page exactly as it was");
  assert.equal(G.saveGlass("blur", st, root), false);
  assert.equal(st.data["jarvis.glass"], "off");
  assert.equal(G.saveGlass("on", fakeStorage({}, true), fakeRoot()), false, "refused storage says so");
});

await check("an open window follows another window's change, and on focus", () => {
  const st = fakeStorage({ "jarvis.glass": "on" });
  const root = fakeRoot();
  const win = fakeWindow();
  const stop = G.followGlass(win, st, root);
  assert.equal(root.attrs["data-glass"], "on", "painted at once");
  st.data["jarvis.glass"] = "off";
  win.fire("storage", { key: "jarvis.theme" });
  assert.equal(root.attrs["data-glass"], "on", "another key changes nothing");
  win.fire("storage", { key: "jarvis.glass" });
  assert.equal("data-glass" in root.attrs, false);
  st.data["jarvis.glass"] = "on";
  win.fire("focus");
  assert.equal(root.attrs["data-glass"], "on");
  stop();
  st.data["jarvis.glass"] = "off";
  win.fire("focus");
  assert.equal(root.attrs["data-glass"], "on", "stopped means stopped");
});

await check("asking by chat sets it through the same save", async () => {
  assert.deepEqual(A.parseAppSetting({ app_setting: { key: "glass", value: "on" } }),
    { key: "glass", value: "on" });
  assert.equal(A.parseAppSetting({ app_setting: { key: "glass", value: "lite" } }), null,
    "the PC sends on or off");
  const saved = [];
  const deps = { invoke: async () => null, saveHeard: () => true, saveOpenBarShown: () => true,
    applyGlass: (k, v) => { saved.push([k, v]); return true; } };
  assert.equal(await A.applyAppSetting({ key: "glass", value: "on" }, deps), "");
  assert.deepEqual(saved, [["glass", "on"]]);
  const refused = await A.applyAppSetting({ key: "glass", value: "off" },
    { ...deps, applyGlass: () => false });
  assert.match(refused, /could not be changed on this computer/);
});

const css = read("src/glass.css");

await check("the stylesheet uses the same numbers glass-look.js gives the test", () => {
  const n = G.GLASS_NUMBERS;
  const pct = (x) => `${Math.round(x * 100)}%`;
  const rule = (sel) => css.slice(css.indexOf(`${sel} {`), css.indexOf("\n}", css.indexOf(`${sel} {`)));
  const skip = ':not([data-theme="high-contrast"])';
  const base = rule(`html[data-glass]${skip}`);
  assert.ok(base.includes(`--glass-board: ${pct(n.board.medium)};`), "board medium");
  assert.ok(base.includes(`--glass-bar: ${pct(n.bar.medium)};`), "bar medium");
  for (const level of ["low", "high"]) {
    const r = rule(`html[data-glass][data-glass-level="${level}"]${skip}`);
    assert.ok(r.includes(`--glass-board: ${pct(n.board[level])};`), `board ${level}`);
    assert.ok(r.includes(`--glass-bar: ${pct(n.bar[level])};`), `bar ${level}`);
    assert.ok(rule(`html[data-glass][data-theme="paper"][data-glass-level="${level}"]`)
      .includes(`--glass-bar: ${pct(n.barDaylight[level])};`), `Daylight bar ${level}`);
  }
  assert.ok(css.includes(`--glass-bar: ${pct(n.barDaylight.medium)};`), "Daylight bar medium");
  assert.ok(css.includes("var(--glass-board), transparent)"), "panel mix");
  assert.ok(css.includes("var(--glass-bar), transparent)"), "bar mix");
  assert.ok(css.includes(`blur(${n.blurPx}px)`), "blur");
});

await check("approval cards stay solid: the bar keeps its own panel while one is up", () => {
  assert.ok(css.includes(".shell:not(:has(.approval:not([hidden])))"));
  assert.ok(read("src/index.html").includes('class="approval"'));
});

await check("a strength is kept, stepped and painted", () => {
  const st = fakeStorage();
  const root = fakeRoot();
  assert.equal(G.readGlassLevel(st), "medium");
  assert.equal(G.saveGlassLevel("high", st, root), true);
  assert.equal(root.attrs["data-glass-level"], "high");
  assert.equal(G.saveGlassLevel("medium", st, root), true);
  assert.equal("data-glass-level" in root.attrs, false);
  assert.equal(G.saveGlassLevel("max", st, root), false);
  assert.equal(G.nextGlassLevel("more", "medium"), "high");
  assert.equal(G.nextGlassLevel("more", "high"), "high");
  assert.equal(G.nextGlassLevel("less", "medium"), "low");
  assert.equal(G.nextGlassLevel("low", "high"), "low");
});

await check("asking for a strength by chat turns the glass on at that strength", async () => {
  const kept = new Map([[G.GLASS_KEY, "off"]]);
  const storage = { getItem: (k) => kept.get(k) ?? null, setItem: (k, v) => kept.set(k, v) };
  const deps = { applyGlass: (k, v) => C.applyGlassChange(k, v, storage, null) };
  assert.equal(await A.applyAppSetting({ key: "glass", value: "more" }, deps), "");
  assert.equal(C.readGlassChoice(storage), "frosted");
  assert.equal(C.readSeeThrough(storage), 75);
  assert.equal(G.readGlassLevel(storage), "high");
});

await check("High Contrast is left alone", () => {
  const bare = css.replace(/\/\*[\s\S]*?\*\//g, "");
  const media = bare.indexOf("@media");
  const main = media < 0 ? bare : bare.slice(0, media);
  const rules = [...main.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map((m) => [m[1].trim(), m[2]]);
  assert.ok(rules.length >= 4, "the rules were read");
  for (const [sel, body] of rules) {
    if (sel.includes('[data-theme="paper"]')) continue;
    for (const one of sel.split(/,(?![^(]*\))/)) {
      assert.ok(one.includes(':not([data-theme="high-contrast"])'), `${one.trim()} must skip High Contrast`);
    }
  }
  assert.ok(media > 0 && bare.slice(media).includes("backdrop-filter: none"),
    "a PC asking for less motion drops the blur");
});

await check("only the floating windows paint it, before first paint, and follow it", () => {
  for (const page of ["index.html", "widget.html"]) {
    const html = read(`src/${page}`);
    assert.ok(html.includes('<link rel="stylesheet" href="glass.css" />'), `${page} links glass.css`);
    assert.ok(html.includes('localStorage.getItem("jarvis.glass")'), `${page} paints before first paint`);
    assert.ok(html.includes('<script type="module" src="glass-follow.js"></script>'),
      `${page} follows other windows, from a file rather than an inline script`);
    assert.ok(html.indexOf("glass.css") > html.indexOf("theme.css"), `${page}: glass.css after theme.css`);
  }
  for (const page of ["settings.html", "brain.html"]) {
    assert.doesNotMatch(read(`src/${page}`), /glass\.css|glass-follow\.js/, `${page} stays solid`);
  }
});

/* ---- Contrast on the result ---------------------------------------------
   Every text tier is measured on a panel at its see-through mix, over
   over the window's own ground, over BOTH a
   black and a white desktop - the same worst case theme.css holds every pair
   to, because these windows can be see-through. */

function parseColour(v) {
  v = v.trim();
  let m = v.match(/^#([0-9a-f]{6})$/i);
  if (m) {
    const n = parseInt(m[1], 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255, 1];
  }
  m = v.match(/^rgba?\(\s*(\d+)[ ,]+(\d+)[ ,]+(\d+)(?:\s*[,/]\s*([\d.]+))?\s*\)$/i);
  if (m) return [Number(m[1]), Number(m[2]), Number(m[3]), m[4] === undefined ? 1 : Number(m[4])];
  return null;
}

function block(sheet, selector) {
  const at = sheet.indexOf(`${selector} {`);
  if (at < 0) return "";
  return sheet.slice(at, sheet.indexOf("\n}", at));
}

function token(blockText, fallbackText, name) {
  for (const t of [blockText, fallbackText]) {
    const m = t.match(new RegExp(`\\n\\s*--${name}:\\s*([^;]+);`));
    if (m) {
      const c = parseColour(m[1]);
      if (c) return c;
    }
  }
  throw new Error(`no --${name}`);
}

const over = (top, under) => {
  const a = top[3];
  return [0, 1, 2].map((i) => top[i] * a + under[i] * (1 - a)).concat(1);
};
const lum = (c) => {
  const ch = (v) => {
    v /= 255;
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * ch(c[0]) + 0.7152 * ch(c[1]) + 0.0722 * ch(c[2]);
};
const ratio = (a, b) => {
  const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
};

const theme = read("src/theme.css");
const root = block(theme, ":root");

const mixInk = { text: "text", "text-muted": "text-muted", "text-faint": "text-faint" };
/* What each tier is really drawn in at a level (glass.css): faint as muted,
   and at High muted (so faint too) as full text. */
const drawnAs = (tier, level) => {
  const t = tier === "text-faint" ? "text-muted" : mixInk[tier];
  return level === "high" && t === "text-muted" ? "text" : t;
};
const COLOURED = ["accent", "ok", "warn", "bad-text"];
const DESKTOPS = [[0, 0, 0, 1], [255, 255, 255, 1]];

for (const [label, selector, bar] of [["Reactor", '[data-theme="deep-space"]', "bar"],
  ["Daylight", '[data-theme="paper"]', "barDaylight"]]) {
  for (const level of G.GLASS_LEVELS) {
    await check(`${label}, ${level}: text stays readable on the widget and the bar`, () => {
      const b = block(theme, selector);
      const bg = token(b, root, "bg-window");
      const surface = token(b, root, "surface-1");
      const n = G.GLASS_NUMBERS;
      const faded = (c, m) => [c[0], c[1], c[2], c[3] * m];
      let worst = Infinity;
      for (const desk of DESKTOPS) {
        const panels = [
          over(faded(surface, n.board[level]), over(bg, desk)),
          over(faded(bg, n[bar][level]), desk),
        ];
        for (const panel of panels) {
          const tiers = ["text", "text-muted", "text-faint"].map((t) => drawnAs(t, level));
          for (const tier of [...tiers, ...COLOURED]) {
            worst = Math.min(worst, ratio(token(b, root, tier), panel));
          }
        }
      }
      assert.ok(worst >= 4.5, `worst text contrast ${worst.toFixed(2)}:1, needs 4.5:1`);
      console.log(`      worst text contrast ${worst.toFixed(2)}:1`);
    });
  }
}

if (fails.length) {
  console.log(`\n${fails.length} failed`);
  process.exit(1);
}
console.log("\nall passed");
