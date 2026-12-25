/**
 * The faces on this computer's screens (the owner, 2026-12-24: "Make sure
 * that the face models in general adapt properly to the screen of the PC as
 * well"), and the fifteen characters in them.
 *
 *  - every face is whole and square in a wide, a tall or a tiny window, and
 *    drawn on the screen's own pixels at 100, 125, 150 and 200 per cent;
 *  - dragged to a monitor with another scale it is redrawn for that one,
 *    though the window keeps its size and the browser sends no `resize`;
 *  - the screen's refresh rate is read right however often a face is drawn
 *    (it ran on to "958 Hz" when every second refresh was skipped);
 *  - a character closes in when it is small, and holds no orb until asked.
 *
 * The page's own clock is slowed, so nothing here waits for a picture to be
 * traced: this is about sizes and rules, and `faces.mjs` looks at the faces.
 */
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SRC = path.join(HERE, "..", "src");
const require = createRequire(import.meta.url);
for (const f of ["critter-pose.js", "critter-council.js"]) require(path.join(SRC, f));
const C = globalThis.CritterPose;
const FIFTEEN = ["steward", "archivist", "navigator", "oracle", "prism", "knight", "breakwater", "keystone", "diver", "whiz",
  "moonherald", "rainmaker", "headliner", "olympian", "vanguard"];

const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

await check("the fifteen are in the spec, the pose code and the Face studio's options, in one order", () => {
  const spec = JSON.parse(fs.readFileSync(path.join(SRC, "jarvis-visual-spec.json"), "utf8"));
  assert.deepEqual(spec.faces.map((f) => f.id).slice(-15), FIFTEEN);
  assert.deepEqual(Object.keys(C.species).filter((k) => C.species[k].council), FIFTEEN);
  const studio = JSON.parse(fs.readFileSync(path.join(HERE, "fixtures", "face-extras.json"), "utf8"));
  const view = studio.view || studio;
  const orb = view.options.find((o) => o.id === "orb");
  assert.equal(orb.value, false, "the orb starts off");
  assert.deepEqual(orb.faces, FIFTEEN);
  const animals = view.options.find((o) => o.id === "orb_animals");
  assert.equal(animals.value, true, "an animal's orb starts on");
  assert.deepEqual(animals.faces, ["redpanda", "pygmyowl", "seaotter", "cat", "penguin", "axolotl", "dragon"]);
  // Put away, the screen hands the drawing an orb with no size and no light (faces.html orbAway).
  const page = fs.readFileSync(path.join(SRC, "faces.html"), "utf8");
  const orbAway = new Function(`${page.match(/function orbAway\(U, a\)\{[\s\S]*?\n\}/)[0]}; return orbAway;`)();
  const U = orbAway({ uOrb: [0.1, 0.2, 0.3, 0.09], uOrbGlow: [0.55] }, 0);
  assert.ok(U.uOrb[3] < 0 && U.uOrbGlow[0] === 0 && U.uOrb[0] === 0.1, JSON.stringify(U));
  const skins = view.options.filter((o) => o.id.startsWith("skin_"));
  assert.equal(skins.length, 7, "the seven people");
  for (const o of skins) assert.equal(o.choices.filter((c) => /^#[0-9a-f]{6}$/i.test(c.swatch || "")).length, 30, o.id);
});

await check("the Face studio has four tabs, and picks skin in two steps (the owner, 2026-12-24)", () => {
  const source = fs.readFileSync(path.join(SRC, "face-studio.js"), "utf8").replace(/\r\n/g, "\n");
  const groups = new Function(`return ${source.match(/const GROUPS = (\[.*\]);/)[1]};`)();
  assert.deepEqual(groups.map((g) => g[1]), ["Face", "Look", "Orb and skin", "More"]);
  const parts = new Function(`return ${source.match(/const TABS = (\[[\s\S]*?\n\]);/)[1]};`)();
  for (const t of parts) assert.ok(groups.some((g) => g[0] === t.group), t.id);
  const skinSteps = new Function(`${source.match(/function skinSteps\(choices, value\) \{[\s\S]*?\n\}/)[0]}; return skinSteps;`)();
  const studio = JSON.parse(fs.readFileSync(path.join(HERE, "fixtures", "face-extras.json"), "utf8"));
  const { choices } = (studio.view || studio).options.find((o) => o.id === "skin_steward");
  const own = skinSteps(choices, "own");
  assert.deepEqual(own.shades.map((c) => c.id), Array.from({ length: 10 }, (_, i) => `${i + 1}n`));
  assert.equal(own.tones.length, 0, "no second step until a shade is picked");
  const warm = skinSteps(choices, "8w");
  assert.equal(warm.shades.filter((c) => c.on).map((c) => c.id).join(), "8w");
  assert.deepEqual(warm.tones.map((c) => [c.id, c.label, c.on]), [["8w", "Warm", true], ["8n", "Neutral", false], ["8c", "Cool", false]]);
});

await check("in every move, an elbow never jumps in one frame while its hand moves slowly", () => {
  // Found 2026-12-24 in six places: an arm going straight, or pointing the way its elbow hangs.
  const far = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
  for (const id of FIFTEEN) {
    const sp = C.species[id];
    sp.tricks.forEach((name, mv) => {
      let was = null;
      for (let i = 0; i < sp.trickLens[mv] * 120; i++) {
        const U = sp.uniforms(sp.pose("idle", "idle", 1e9, 40 + i / 120, 0, {}, {}, { trick: [mv, i / 120], variety: 1, cute_moments: 1 }), 0);
        if (was) for (const s of ["L", "R"]) {
          const hand = far(U["uHand" + s], was["uHand" + s]), elbow = far(U["uEl" + s], was["uEl" + s]);
          assert.ok(hand > 0.010 || elbow < 1.5 * hand + 0.008,
            `${id}, "${name}", ${s} at ${(i / 120).toFixed(2)} s: elbow ${elbow.toFixed(3)}, hand ${hand.toFixed(3)}`);
        }
        was = U;
      }
    });
  }
});

await check("a character is whole from 200 px up, and closes in below that without losing the top of its head", () => {
  assert.deepEqual(C.councilFrame(320), [1, 0]);
  let last = 1;
  for (const size of [180, 120, 88, 60, 44, 28]) {
    const [zoom, up] = C.councilFrame(size);
    assert.ok(zoom >= last && zoom <= 2.6, `${size}: ${zoom}`);
    assert.ok(up + 1 / zoom >= 0.94, `${size}: the top edge is at ${up + 1 / zoom}`);
    last = zoom;
  }
});

let K = null;
try { await import("playwright"); K = await import("./uikit.mjs"); } catch { K = null; }
if (!K) {
  console.log("skip  the page checks: Playwright is not installed (tests/README.md)");
} else {
  const { base, close } = await K.serve();
  const browser = await K.launch();
  const open = async (url, width, height, scale, ms = 400) => {
    const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: scale });
    await page.addInitScript((wait) => {
      window.requestAnimationFrame = (f) => setTimeout(() => f(performance.now()), wait);
    }, ms);
    await page.goto(`${base}/${url}`);
    return page;
  };
  const shown = (page) => page.evaluate(() => {
    const c = document.getElementById("display-canvas"), r = c.getBoundingClientRect();
    return { w: c.width, h: c.height, box: [r.width, r.height], fit: getComputedStyle(c).objectFit };
  });

  await check("the widget, the HUD, the bar and the floating face: square, whole and on the screen's pixels", async () => {
    for (const [w, h, scale] of [[40, 40, 1], [120, 120, 1.25], [232, 232, 1.5], [480, 480, 2], [320, 200, 1], [200, 360, 1.5]]) {
      const page = await open("faces.html?mode=display&feed=parent&face=steward", w, h, scale);
      for (const face of ["steward", "redpanda", "orbit"]) {
        if (face !== "steward") await page.goto(`${base}/faces.html?mode=display&feed=parent&face=${face}`);
        const c = await shown(page), at = `${face} in ${w}x${h} at ${scale}`;
        assert.equal(c.w, c.h, `${at}: not square`);
        assert.equal(c.fit, "contain", `${at}: stretched to the window`);
        assert.deepEqual(c.box, [w, h], at);
        assert.ok(c.w >= Math.round(Math.min(w, h) * scale), `${at}: ${c.w} pixels`);
      }
      await page.close();
    }
  });

  await check("one face alone, and the Face studio's picture, fit every window: 880x600 to 4K", async () => {
    for (const [w, h, scale] of [[880, 600, 1], [1180, 820, 1.25], [1180, 820, 1.5], [1920, 1080, 2], [2560, 1440, 1.5], [1080, 1920, 1]]) {
      const page = await open("faces.html", w, h, scale, 5000);
      const r = await page.evaluate(() => {
        const box = (e) => { const q = e.getBoundingClientRect(); return { x: q.left, y: q.top, w: q.width, h: q.height }; };
        openSolo(THEME.knight);
        const c = document.getElementById("solo-canvas"), out = { solo: box(c), px: c.width, most: SOLO.f.render.max_px };
        closeSolo();
        out.studio = box(document.getElementById("studio-preview"));
        out.wide = document.documentElement.scrollWidth - innerWidth;
        return out;
      });
      const at = `${w}x${h} at ${scale}: ${JSON.stringify(r)}`;
      assert.ok(Math.abs(r.solo.w - r.solo.h) < 1, at);
      assert.ok(r.solo.x >= 0 && r.solo.y >= 0 && r.solo.x + r.solo.w <= w + 1 && r.solo.y + r.solo.h <= h + 1, `cut off, ${at}`);
      assert.ok(Math.abs(r.px - Math.min(r.most, r.solo.w * scale)) < 3, `not the screen's pixels, ${at}`);
      assert.ok(Math.abs(r.studio.w - r.studio.h) < 3 && r.studio.w >= 260, at);
      assert.ok(r.wide <= 0, `scrolls sideways, ${at}`);
      await page.close();
    }
  });

  await check("moved to a monitor with another scale, the same size: redrawn on its pixels", async () => {
    const page = await open("faces.html?mode=display&feed=parent&face=orbit", 232, 232, 1, 120);
    // (Orbit: a face of lines, drawn at twice the screen's pixels, so nothing waits for a shader.)
    assert.equal((await shown(page)).w, 464);
    const cdp = await page.context().newCDPSession(page);
    await page.evaluate(() => { window.__resizes = 0; window.addEventListener("resize", (e) => { window.__resizes++; e.stopImmediatePropagation(); }, true); });
    await cdp.send("Emulation.setDeviceMetricsOverride", { width: 232, height: 232, deviceScaleFactor: 1.5, mobile: false });
    await page.waitForFunction(() => document.getElementById("display-canvas").width === 696, null, { timeout: 15000, polling: 100 });
    await page.close();
  });

  await check("a move asked for by name is that one; \"do a trick\" and a tap are the next in turn", async () => {
    const page = await open("faces.html", 300, 300, 1, 1e6);
    const r = await page.evaluate(() => {
      const say = (trick) => { applyFaceExtras({ v: {}, now: {}, coming: {}, trick }); return FACE_TRICK.pick; };
      const at = Date.now() / 1000;
      return [say({ n: 1, at }), say({ n: 2, at, move: 1 }), FACE_TRICK.n, say({ n: 3, at }), FACE_TRICK.n];
    });
    assert.deepEqual(r, [-1, 1, 1, -1, 2]);
    await page.close();
  });
  await check("following the day and weather: the face wears and visits what the PC says, and the grid's cards stay plain", async () => {
    const page = await open("faces.html", 300, 300, 1, 1e6);
    // The fixture's calendar lists real dates, so on 25 December the face would
    // wear its holiday hat instead of the scarf. This test is about the weather,
    // so it gets a calendar with no holidays in it.
    const follow = JSON.parse(fs.readFileSync(path.join(HERE, "fixtures", "face-extras.json"), "utf8")).follow;
    const cold = { ...follow.cold, coming: {} }, ownHat = { ...follow.own_hat, coming: {} };
    const r = await page.evaluate(([cold, ownHat]) => {
      const g = document.createElement("canvas").getContext("2d");
      const seen = (s) => { paintPlace(s, g, 300, 300, "idle"); return s.placeMem.id; };
      const card = (id) => ({ theme: THEME[id], view: {} });
      applyFaceExtras(cold);
      const worn = faceLook("redpanda").item, grid = seen(card("redpanda"));
      openSolo(THEME.redpanda);
      SOLO.placeMem = null;
      const alone = seen(SOLO);
      closeSolo();
      applyFaceExtras({ ...cold, v: { ...cold.v, place: "beach" }, now: { ...cold.now, place: "beach" } });
      const picked = seen(card("redpanda"));
      applyFaceExtras(ownHat);
      return { worn, grid, alone, picked, hat: faceLook("whiz").item };
    }, [cold, ownHat]);
    assert.deepEqual(r, { worn: "scarf", grid: "", alone: "bamboo", picked: "beach", hat: "party" });
    await page.close();
  });
  await check("mini agents: one for each really at work, still during an approval, gone on an error, and never when switched off", async () => {
    const page = await open("faces.html?mode=display&feed=parent&face=orbit", 400, 400, 1, 120);
    const at = (state, agents, v = {}) => page.evaluate(([state, agents, v]) => {
      applyFaceExtras({ v: { helpers: "1", ...v }, now: {}, coming: {}, trick: { n: 0, at: 0 } });
      LIVE_STATE = state; FACE_AGENTS = agents;
    }, [state, agents, v]);
    const life = (want) => page.waitForFunction((w) => {
      const f = window.__faceLife; return f && JSON.stringify([f.agents, f.still]) === w;
    }, JSON.stringify(want), { timeout: 60000, polling: 100 });
    const two = [{ look: "fox", state: "working" }, { look: "moth", state: "needs_you" }];
    await at("thinking", two); await life([["working", "needs_you"], false]);
    await at("approval", two); await life([["working", "needs_you"], true]);
    await at("error", two); await life([[], true]);
    await at("idle", two, { agents: "gentle" }); await life([["working", "needs_you"], true]);
    await at("idle", two, { agents: "off" }); await life([[], false]);
    await page.close();
  });

  await check("the screen's own rate, however many refreshes are skipped, and again on another screen", async () => {
    const page = await open("faces.html", 900, 700, 1, 1e6);
    const r = await page.evaluate(() => {
      const run = (ms, n) => { for (let i = 0; i < n; i++) measureClock(ms); return CLOCK.hz; };
      CLOCK.probed = true; CLOCK.hz = 60; CLOCK.stride = 4; CLOCK.samples.length = 0; CLOCK.settled = false;
      const same = run(1000 / 60, 400);
      const faster = (CLOCK.samples.length = 0, CLOCK.settled = false, run(1000 / 144, 400));
      CLOCK.samples.length = 0; CLOCK.settled = false; CLOCK.moved = true;
      return { same, faster, slower: run(1000 / 60, 400) };
    });
    assert.deepEqual(r, { same: 60, faster: 144, slower: 60 });
    await page.close();
  });

  await browser.close();
  close();
}

console.log(fails.length ? `\n${fails.length} failed: ${fails.join(", ")}` : "\nthe faces fit this computer's screens");
process.exit(fails.length ? 1 : 0);
