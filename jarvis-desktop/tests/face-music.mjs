/**
 * Moving to your music, on the PC (the owner, 2026-12-24: "make it a toggle
 * that is defaulted to on"; docs/CRITTERS.md "Moving to music").
 *
 *  - the window asks Rust for the beat only while the face in it says it could
 *    dance, and lets go when it stops saying so;
 *  - the face asks, and moves, only when it should: on unless switched off,
 *    never for an approval, an error, sleep, a serious moment, a video watched
 *    together, or when it is kept still; busy, only a foot keeps time;
 *  - it keeps to the beat at 30, 60 and 120 frames a second, and a face with no
 *    music is posed exactly as before.
 *
 * The finding of the beat is beat.rs's own tests. The page's clock is a made
 * one, so this takes seconds however slowly the browser draws.
 */
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { ASK_MS, BEAT, COMMAND, WANT, WORD_MS, beatOf, relayFaceMusic } from "../src/face-music.js";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SRC = path.join(HERE, "..", "src");
const require = createRequire(import.meta.url);
for (const f of ["critter-pose.js", "critter-council.js", "critter-music.js"]) require(path.join(SRC, f));
const C = globalThis.CritterPose, M = C.music;
const FIFTEEN = Object.keys(C.species).filter((k) => C.species[k].council);

const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

await check("all fifteen have a way of their own, and no animal has one", () => {
  assert.equal(FIFTEEN.length, 15);
  assert.deepEqual(Object.keys(M.HOW).sort(), [...FIFTEEN].sort());
  assert.equal(new Set(FIFTEEN.map((k) => M.HOW[k].dances)).size, 15);
});

await check("the options are on for both devices to start with", () => {
  const doc = JSON.parse(fs.readFileSync(path.join(HERE, "fixtures", "face-extras.json"), "utf8")), view = doc.view || doc;
  const of = (id) => view.options.find((o) => o.id === id);
  for (const id of ["music_pc", "music_phone"]) {
    assert.equal(of(id).default ?? of(id).value, true, id);
    assert.deepEqual(of(id).faces, FIFTEEN, id);
    assert.match(of(id).help ?? of(id).words ?? JSON.stringify(of(id)), /nothing is recorded, saved or sent/, id);
  }
});

await check("with no music the pose is untouched; at most the feet, hands and body move to it, and nothing leaves its place", () => {
  for (const id of FIFTEEN) {
    const sp = C.species[id], pose = (t) => sp.pose("idle", "idle", 1e9, t, 0, {}, {}, { variety: 1, cute_moments: 1 });
    const still = sp.uniforms(pose(40), 0);
    const rest = sp.uniforms(M.groove(id, pose(40), M.REST, M.beat(3.2, 120, 0.7), { turn: 0, notch: 0, size: 1 }), 0);
    for (const k of Object.keys(still)) assert.deepEqual(rest[k], still[k], `${id} ${k}`);
    for (let b = 0; b < 32; b += 0.37) {
      const u = sp.uniforms(M.groove(id, pose(40 + b / 2), { ...M.REST, dance: 1 }, M.beat(b, 120, 1), { turn: 0, notch: 0, size: 1 }), 0);
      for (const [k, v] of Object.entries(u)) for (const x of [].concat(v)) assert.ok(Number.isFinite(x), `${id} ${k} at beat ${b}`);
    }
  }
});

await check("what Rust says is read strictly: anything odd is no music", () => {
  assert.deepEqual(beatOf({ bpm: 120, ago: 0.2, energy: 0.7 }), { bpm: 120, ago: 0.2, energy: 0.7 });
  for (const odd of [null, "x", {}, { bpm: 0 }, { bpm: 9999, ago: 0 }, { bpm: 120, ago: -1 }, { bpm: "120", ago: 0 }, { bpm: NaN, ago: 0 }]) assert.equal(beatOf(odd).bpm, 0);
  assert.equal(beatOf({ bpm: 120, ago: 0, energy: 7 }).energy, 0.5);
});

await check("the window asks only while the face says it could dance", async () => {
  const real = { window: globalThis.window, location: globalThis.location, now: performance.now, set: globalThis.setInterval, clear: globalThis.clearInterval };
  let t = 0, tick = null, hear = null;
  const asked = [], sent = [], inner = { postMessage: (m, to) => sent.push([m, to]) }, frame = { contentWindow: inner };
  globalThis.window = { addEventListener: (kind, fn) => { if (kind === "message") hear = fn; } };
  globalThis.location = { origin: "app://atlas" };
  performance.now = () => t;
  globalThis.setInterval = (fn, ms) => { assert.equal(ms, ASK_MS); tick = fn; return 1; };
  globalThis.clearInterval = () => { tick = null; };
  let broken = false;
  const pass = async (ms) => { for (const end = t + ms; t < end;) { t += ASK_MS; if (tick) await tick(); } };
  const say = async (on, from = inner, origin = "app://atlas") => { hear({ source: from, origin, data: { type: WANT, on } }); await Promise.resolve(); await Promise.resolve(); };
  try {
    relayFaceMusic(frame, null);
    assert.equal(hear, null, "a browser has no such command");
    relayFaceMusic(frame, async (c) => { asked.push(c); if (broken) throw new Error("no such command"); return { bpm: 120, ago: 0.1, energy: 0.5 }; });
    await pass(3000);
    assert.equal(asked.length, 0, "asked before the face did");
    await say(true, {});
    await say(true, inner, "https://elsewhere.example");
    assert.equal(asked.length, 0, "another page's word was taken");
    await say(true);
    await pass(2000);
    assert.ok(asked.length >= 2 && asked.every((c) => c === COMMAND));
    assert.deepEqual(sent[0], [{ type: BEAT, bpm: 120, ago: 0.1, energy: 0.5 }, "/"]);
    const n = asked.length;
    await say(false);
    await pass(5000);
    assert.ok(asked.length <= n, "went on asking after the face let go");
    await say(true);
    const at = asked.length;
    await pass(WORD_MS + 20 * ASK_MS);
    assert.ok(asked.length - at <= WORD_MS / ASK_MS + 1, "went on asking a face that had gone quiet");
    broken = true;
    await say(true);
    const b = asked.length;
    await pass(30_000);
    await say(true);
    await pass(30_000);
    assert.ok(asked.length - b <= 3, "kept asking an app that has no such command");
  } finally {
    Object.assign(globalThis, { window: real.window, location: real.location, setInterval: real.set, clearInterval: real.clear });
    performance.now = real.now;
  }
});

let K = null;
try { await import("playwright"); K = await import("./uikit.mjs"); } catch { K = null; }
if (!K) {
  console.log("skip  the page checks: Playwright is not installed (tests/README.md)");
} else {
  const { base, close } = await K.serve();
  const browser = await K.launch();
  const doc = JSON.parse(fs.readFileSync(path.join(HERE, "fixtures", "face-extras.json"), "utf8")), view = doc.view || doc;
  const start = Object.fromEntries(view.options.map((o) => [o.id, o.default ?? o.value]));

  /** The page a window embeds, inside a page that notes what it asks for. */
  async function open(face, set = {}, animal = {}, ctx = {}) {
    const page = await browser.newPage({ viewport: { width: 40, height: 40 }, ...ctx });
    page.errors = [];
    page.on("pageerror", (e) => page.errors.push(e.message));
    await page.addInitScript(([v, a]) => {
      // No graphics card: nothing here looks at a picture, and a traced one is slow.
      const get = HTMLCanvasElement.prototype.getContext;
      HTMLCanvasElement.prototype.getContext = function (kind, ...a) { return /webgl/.test(kind) ? null : get.call(this, kind, ...a); };
      let now = 1000, id = 1;
      const due = new Map();
      performance.now = () => now;
      window.requestAnimationFrame = (f) => { due.set(id, f); return id++; };
      window.cancelAnimationFrame = (i) => due.delete(i);
      window.__step = (s) => { now += s * 1000; const all = [...due.values()]; due.clear(); for (const f of all) f(now); };
      localStorage.setItem("jarvis.animal.v1", JSON.stringify({ still: false, nods: true, focus_buddy: true, acks: true, petting: true, cute_moments: true, seasonal: false, dozing: false, ...a,
        extras: { v, now: { place: "none", item: "none", why: "", holiday: "" }, coming: {}, away_until: 0, trick: { n: 0, at: 0 } } }));
    }, [{ ...start, ...set }, animal]);
    await page.route("**/face-music-parent", (r) => r.fulfill({ contentType: "text/html", body:
      `<iframe id="f" style="width:40px;height:40px;border:0" src="faces.html?mode=display&feed=parent&face=${face}"></iframe>
       <script>window.wants=[];addEventListener("message",(e)=>{if(e.data&&e.data.type==="${WANT}")wants.push(e.data.on)})</script>` }));
    await page.goto(`${base}/face-music-parent`);
    page.face = await (await page.waitForSelector("#f")).contentFrame();
    await page.face.waitForFunction(() => document.documentElement.getAttribute("data-hud-face") === "ready");
    page.tell = (m) => page.evaluate((m) => new Promise((done) => { document.getElementById("f").contentWindow.postMessage(m, "/"); setTimeout(done, 15); }), m);
    page.wants = () => page.evaluate(() => wants.splice(0));
    /** `s` seconds of a song at `bpm` (0: none), at `fps`; how it stands after. */
    page.play = (s, bpm = 120, fps = 20, energy = 0.8) => page.face.evaluate(([s, bpm, fps, energy]) => {
      const n = Math.round(s * fps);
      for (let i = 0; i < n; i++) {
        const now = performance.now() / 1000;
        if (bpm && i % fps === 0) MUSIC.heard = { bpm, at: now - (now % (60 / bpm)), e: energy, heard: now };
        if (!bpm) MUSIC.heard = null;
        __step(1 / fps);
      }
      const now = performance.now() / 1000, m = window.__faceMusic || {};
      let off = bpm ? now * bpm / 60 - m.b : 0; off -= Math.round(off);
      return { ...m, off, moves: { ...MUSIC.moves } };
    }, [s, bpm, fps, energy]);
    return page;
  }

  await check("a song on: it asks to hear, dances on the beat, and stops soon after the song does", async () => {
    const page = await open("headliner", { music_do: "dance" });
    await page.tell({ type: "jarvis-hud-face", state: "idle" });
    for (const fps of [30, 60, 120]) {
      const m = await page.play(3, 120, fps);
      assert.ok(m.may && m.on && m.moves.dance > 0.99, `${fps}: ${JSON.stringify(m)}`);
      assert.ok(Math.abs(m.off) < 0.02, `${fps} fps: ${m.off} of a beat off`);
    }
    assert.ok((await page.wants()).includes(true), "it never asked");
    const after = await page.play(9, 0);
    assert.ok(!after.on && after.k < 0.001, JSON.stringify(after));
    assert.deepEqual(page.errors, []);
    await page.close();
  });

  await check("a beat from the window around it is taken; one from anywhere else is not", async () => {
    const page = await open("headliner");
    await page.tell({ type: BEAT, bpm: 100, ago: 0.2, energy: 0.6 });
    assert.equal(await page.face.evaluate(() => MUSIC.heard && MUSIC.heard.bpm), 100);
    await page.tell({ type: BEAT, bpm: 0, ago: 0, energy: 0 });
    assert.equal(await page.face.evaluate(() => MUSIC.heard), null);
    await page.face.evaluate((t) => new Promise((done) => { postMessage({ type: t, bpm: 90, ago: 0, energy: 1 }, "/"); setTimeout(done, 30); }), BEAT);
    assert.equal(await page.face.evaluate(() => MUSIC.heard), null, "its own page's word was taken");
    await page.close();
  });

  await check("it rests, and asks for nothing, whenever it should", async () => {
    const rests = [
      ["an approval", {}, { type: "jarvis-hud-face", state: "approval" }], ["an error", {}, { type: "jarvis-hud-face", state: "error" }],
      ["asleep", {}, { type: "jarvis-hud-face", state: "standby" }], ["a serious moment", {}, { type: "jarvis-hud-face", state: "idle", serious: true }],
      ["a video watched together", {}, { type: "jarvis-face-moment", kind: "video", on: true }],
      ["the screen being watched", {}, { type: "jarvis-hud-face", state: "idle", watch: { state: "watching" } }],
      ["the switch off", { music_pc: false }, { type: "jarvis-hud-face", state: "idle" }],
      ["kept still", {}, { type: "jarvis-hud-face", state: "idle" }, { still: true }],
      ["reduced motion", {}, { type: "jarvis-hud-face", state: "idle" }, {}, { reducedMotion: "reduce" }],
    ];
    await Promise.all([0, 1, 2].map(async (w) => {
      for (const [name, set, message, animal, ctx] of rests.filter((_, i) => i % 3 === w)) {
        const page = await open("headliner", { music_do: "dance", ...set }, animal, ctx);
        await page.tell(message);
        await page.play(0.2, 0);
        await page.wants();
        const m = await page.play(3);
        assert.ok(!m.may && m.k < 0.001, `${name}: ${JSON.stringify(m)}`);
        assert.ok(!(await page.wants()).includes(true), `${name}: it asked to hear`);
        await page.close();
      }
    }));
  });

  await check("the phone's switch is not the PC's, an animal does not dance, and Gentle takes smaller steps", async () => {
    const on = await open("steward", { music_do: "dance", music_phone: false, movement: "gentle" });
    await on.tell({ type: "jarvis-hud-face", state: "idle" });
    assert.ok((await on.play(3)).moves.dance > 0.99);
    assert.equal(await on.face.evaluate(() => musicStep("steward", "idle", false, () => true).size), 0.6);
    await on.close();
    const cat = await open("redpanda");
    await cat.play(2);
    assert.ok(!(await cat.wants()).includes(true));
    await cat.close();
  });

  await check("busy, or in a focus session, only a foot keeps time; a trick comes first; an approval stops it at once", async () => {
    const page = await open("whiz", { music_do: "dance" });
    for (const m of [{ state: "thinking" }, { state: "speaking" }, { state: "listening" }]) {
      await page.tell({ type: "jarvis-hud-face", ...m });
      const r = await page.play(3);
      assert.ok(r.moves.tap > 0.99 && r.moves.dance < 0.001, `${m.state}: ${JSON.stringify(r.moves)}`);
    }
    await page.tell({ type: "jarvis-hud-face", state: "idle" });
    assert.ok((await page.play(3)).moves.dance > 0.99);
    await page.tell({ type: "jarvis-hud-face", state: "approval" });
    const r = await page.play(0.6);
    assert.ok(r.k < 0.001 && !r.may, JSON.stringify(r));
    assert.ok((await page.wants()).at(-1) === false, "it did not let go");
    await page.close();
  });

  await browser.close();
  close();
}

console.log(fails.length ? `\n${fails.length} FAILED: ${fails.join("; ")}` : "\nall passed");
process.exit(fails.length ? 1 : 0);
