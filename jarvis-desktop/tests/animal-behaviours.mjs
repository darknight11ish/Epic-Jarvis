/**
 * The new animal behaviours, as the desktop feeds them (the owner's decisions
 * of 2026-09-28; docs/CRITTERS.md "What each app feeds them"). The pose code
 * that plays them is checked against the phone's by CritterPoseTest; this is
 * the host's side:
 *
 *  - face-moments.js: a fact saved, a long answer ready, a to-do ticked off and a focus session
 *    reach the face frames, and a fact's nod NEVER while App lock or "Hide
 *    memory lists and chat history" is on - or before it is known (fails
 *    closed); a replayed event never nods twice; the Widget, the floating
 *    face and the HUD all relay them, and may read the two lock answers;
 *  - faces.html hands the pose every input: variety, the owner's switches
 *    (eased), the pauses in the owner's talking (listening) and in Jarvis's
 *    real voice (speaking - only when a real voice starts the answer), the
 *    moments as "seconds since", a focus session and its stretch once idle,
 *    being stroked (a press that moves, or is held), and the frame pacer's
 *    cute moments;
 *  - switching faces: the leaving animal's goodbye, then the new one's
 *    hello; a face that is not a character fades on its side; under calm
 *    motion a character cross-fades; two instruments switch at once.
 *
 * Part 1 needs no browser; part 2 opens the real faces.html in display
 * mode (the Widget's face).
 *
 *     node tests/animal-behaviours.mjs
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};
const src = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const M = await import("../src/face-moments.js");

// ---- Part 1: the relay's rules ----------------------------------------------------

await check("a saved fact nods only when both locks are known to be off", () => {
  const frame = { kind: "memory_saved", data: { ids: [11] } };
  assert.equal(M.quietOf(null), true, "not known yet: quiet");
  assert.equal(M.quietOf({ appLock: true, privateAnswers: false }), true);
  assert.equal(M.quietOf({ appLock: false, privateAnswers: true }), true);
  assert.equal(M.quietOf({ appLock: false, privateAnswers: false }), false);
  assert.deepEqual(M.momentOf(frame, false, new Set()), { kind: "fact" });
  assert.equal(M.momentOf(frame, true, new Set()), null);
  // A replayed event (a reconnect) never nods twice - even one heard while quiet.
  const seen = new Set();
  assert.equal(M.momentOf({ kind: "memory_saved", data: { ids: [5] } }, true, seen), null);
  assert.equal(M.momentOf({ kind: "memory_saved", data: { ids: [5] } }, false, seen), null);
  assert.deepEqual(M.momentOf({ kind: "memory_saved", data: { ids: [5, 6] } }, false, seen), { kind: "fact" });
  assert.equal(M.momentOf({ kind: "memory_saved", data: {} }, false, new Set()), null);
});

await check("a long answer ready glows; a focus session starts and ends; nothing else is a moment", () => {
  assert.deepEqual(M.momentOf({ kind: "deep", data: { id: "d", state: "done" } }, true), { kind: "glow" });
  assert.equal(M.momentOf({ kind: "deep", data: { id: "d", state: "failed" } }, true), null);
  assert.deepEqual(M.momentOf({ kind: "focus", data: { state: "started" } }, true), { kind: "focus", on: true });
  assert.deepEqual(M.momentOf({ kind: "focus", data: { state: "changed" } }, true), { kind: "focus", on: true });
  assert.deepEqual(M.momentOf({ kind: "focus", data: { state: "ended" } }, true), { kind: "focus", on: false });
  assert.equal(M.momentOf({ kind: "focus", data: { state: "callout", seq: 2 } }, true), null);
  assert.equal(M.momentOf({ kind: "activity", data: {} }, false), null);
  // A to-do ticked off cheers once (2026-12-12) - lock or not, it is not memory.
  const todoSeen = new Set();
  const ticked = { kind: "schedule", data: { id: "s1", kind: "todo", state: "changed", done: true } };
  assert.deepEqual(M.momentOf(ticked, true, todoSeen), { kind: "cheer" });
  assert.equal(M.momentOf(ticked, true, todoSeen), null, "a replayed tick never cheers twice");
  assert.equal(M.momentOf({ kind: "schedule", data: { id: "s2", kind: "todo", state: "changed" } }, false, new Set()), null);
  assert.equal(M.momentOf({ kind: "schedule", data: { id: "s3", kind: "timer", state: "changed", done: true } }, false, new Set()), null);
  assert.equal(M.momentOf({ kind: "schedule", data: { id: "s4", kind: "todo", state: "fired", done: true } }, false, new Set()), null);
  assert.equal(M.momentOf(null, false), null);
});

await check("a video's moment carries its kind and strength; anything else about the video lets go", () => {
  const at = (data) => M.momentOf({ kind: "watch_along", data }, true);
  assert.deepEqual(at({ state: "moment", kind: "laugh", react: "cheer", level: 3 }), { kind: "cheer", watch: "laugh", level: 3 });
  assert.deepEqual(at({ state: "moment", kind: "question", react: "fact", level: 9 }), { kind: "fact", watch: "question", level: 1 });
  assert.equal(at({ state: "moment", kind: "wow", react: "cheer", level: 0 }).level, 0);
  assert.equal(at({ state: "moment", kind: "dance", react: "cheer" }), null);
  for (const state of ["changed", "ended"]) assert.deepEqual(at({ state, on: false }), { kind: "watch-end" });
});

await check("a chat's moment is one of three words and how strong; nothing else about a chat is one", () => {
  const at = (data) => M.momentOf({ kind: "chat_react", data }, true);
  assert.deepEqual(at({ state: "moment", kind: "laugh", level: 1 }), { kind: "chat", chat: "laugh", level: 1 });
  assert.deepEqual(at({ state: "moment", kind: "cheer", level: 2 }), { kind: "chat", chat: "cheer", level: 2 });
  assert.equal(at({ state: "moment", kind: "soft", level: 0 }).level, 0, "kept small");
  assert.equal(at({ state: "moment", kind: "laugh", level: 3 }).level, 1, "never as strong as a video's");
  for (const bad of [{ state: "over" }, { state: "moment", kind: "wow", level: 1 }, { kind: "laugh" }, {}]) assert.equal(at(bad), null);
});

// The fifteen characters' reactions (critter-council.js WATCH), without a browser.
{
  const { createRequire } = await import("node:module");
  const need = createRequire(import.meta.url);
  for (const f of ["pose", "owl", "otter", "monkey", "robot", "cubs", "council"]) need(`../src/critter-${f}.js`);
  const C = globalThis.CritterPose, W = C.WATCH, ids = Object.keys(W.ways);
  const at = (id, x, watch, more, state = "idle") =>
    C.species[id].pose(state, state, 900, 720 + x, 0, {}, {}, { variety: 1, attention: 0, watch, ...more });
  const KEYS = ["headYaw", "headPitch", "headRoll", "lean", "bodyRoll", "brow", "slant", "wide", "glow", "y", "yaw", "f0", "f1", "f2", "f3",
                "Lx", "Ly", "Lz", "Rx", "Ry", "Rz", "qL0", "qR0", "cL", "cR"];
  const gap = (a, b, keys = KEYS) => Math.max(...keys.map((k) => { const d = Math.abs(a[k] - b[k]); return /^f\d/.test(k) ? Math.abs(d - 2 * Math.PI * Math.round(d / (2 * Math.PI))) : d; }));

  await check("each of the fifteen has a reaction of its own to each of the PC's moments but music", () => {
    assert.deepEqual([...W.kinds, "music"].sort(), [...M.WATCH_KINDS, "soft"].sort(), "\"soft\" is a chat's alone");
    assert.equal(ids.length, 15);
    const seen = new Set();
    for (const id of ids) W.kinds.forEach((k, i) => {
      const own = JSON.stringify([id, W.ways[id][i]]);
      assert.ok(W.ways[id][i].length >= 9, `${id} ${k}: nothing of its own`);
      seen.add(own);
      const g = gap(at(id, 1.5, [i, 1.5, 3, -1]), at(id, 1.5));
      assert.ok(g > 0.05, `${id} ${k}: too small to be seen (${g})`);
    });
    // No two characters do the same thing for a kind.
    W.kinds.forEach((k, i) => assert.equal(new Set(ids.map((id) => JSON.stringify(W.ways[id][i]))).size, 15, k));
  });

  await check("a reaction is over when it says, and leaves the pose exactly as it was", () => {
    for (const id of ids) W.kinds.forEach((k, i) => {
      const len = W.times[i][0];
      assert.equal(gap(at(id, len + 0.01, [i, len + 0.01, 3, -1]), at(id, len + 0.01)) < 1e-9, true, `${id} ${k}`);
      assert.ok(gap(at(id, len - 0.03, [i, len - 0.03, 3, -1]), at(id, len - 0.03)) < 0.03, `${id} ${k}: does not come to rest`);
      // (Its own small moves at rest still wait their moment, so both are held against one let go long before.)
      assert.ok(gap(at(id, 2, [i, 2, 3, 0.5]), at(id, 2, [i, 2, 3, 1.9])) < 1e-9, `${id} ${k}: let go, it is gone in half a second`);
    });
  });

  await check("nothing under still, a serious moment, the acknowledgements switch, waiting on you, an error or asleep", () => {
    for (const id of ids) W.kinds.forEach((k, i) => {
      for (const o of [{ still: 1 }, { serious: 1 }, { acks: 0 }]) assert.ok(gap(at(id, 1.5, [i, 1.5, 3, -1], o), at(id, 1.5, null, o)) < 1e-9, `${id} ${k} ${JSON.stringify(o)}`);
      for (const s of ["approval", "error", "standby", "banked"]) assert.ok(gap(at(id, 1.5, [i, 1.5, 3, -1], {}, s), at(id, 1.5, null, {}, s)) < 1e-9, `${id} ${k} ${s}`);
    });
  });

  // (On Gentle the 0.03 is the idle sway giving way, not the reaction.)
  await check("busy, calm or on Gentle the hands stay where they are; the mouth is never touched", () => {
    const HANDS = ["Lx", "Ly", "Lz", "Rx", "Ry", "Rz"], carries = new Set(["archivist", "knight", "whiz", "headliner", "olympian"]);
    for (const id of ids) W.kinds.forEach((k, i) => {
      const w = [i, 1.5, 3, -1];
      for (const s of ["listening", "thinking", "speaking"]) assert.ok(gap(at(id, 1.5, w, {}, s), at(id, 1.5, null, {}, s), HANDS) < 1e-9, `${id} ${k} ${s}`);
      assert.ok(gap(at(id, 1.5, w, { calm: 1 }), at(id, 1.5, null, { calm: 1 }), HANDS) < 1e-9, `${id} ${k} calm`);
      if (!carries.has(id)) assert.ok(gap(at(id, 1.5, [i, 1.5, 0, -1]), at(id, 1.5), HANDS) < 0.06, `${id} ${k} asked to be small`);
      if (!carries.has(id)) assert.ok(gap(at(id, 1.5, w, { life: 0.5 }), at(id, 1.5, null, { life: 0.5 }), HANDS) < 0.03, `${id} ${k} gentle`);
      assert.equal(C.species[id].uniforms(at(id, 1.5, w), null).uFace[0], 0, `${id} ${k}: the mouth opened with no voice`);
    });
  });

  await check("what each holds stays in its hands: the sums are its own pose's", () => {
    for (const [id, k] of [["archivist", 0], ["knight", 3], ["whiz", 3], ["headliner", 1]]) {
      const a = at(id, 1.5), b = at(id, 1.5, [k, 1.5, 3, -1]);
      const apart = (P) => Math.hypot(P.Rx - P.Lx, P.Ry - P.Ly, P.Rz - P.Lz);
      if (id === "whiz") assert.ok(Math.abs(apart(a) - apart(b)) < 1e-6, "the gadget keeps its width");
      assert.ok(gap(a, b, ["Ly", "Ry"]) > 0.005, `${id}: its hands did not go with it`);
    }
  });

  // ---- What you talk about (jarvis_chat_react.py) ----
  const animals = Object.keys(C.species).filter((id) => !ids.includes(id));
  const ALL = (id) => Object.keys(at(id, 1)).filter((k) => typeof at(id, 1)[k] === "number");

  await check("every animal laughs, cheers and looks softer, a little, and comes back to exactly where it was", () => {
    assert.equal(animals.length, 9);
    for (const id of animals) for (const [i, len] of [[0, 2.8], [1, 3], [7, 7]]) {
      const keys = ALL(id), g = gap(at(id, 1.4, [i, 1.4, 1, -1]), at(id, 1.4), keys);
      assert.ok(g > 0.03 && g < 0.6, `${id} ${i}: ${g}`);
      assert.ok(gap(at(id, len + 0.01, [i, len + 0.01, 1, -1]), at(id, len + 0.01), keys) < 1e-9, `${id} ${i} is over`);
      assert.ok(gap(at(id, 0.02, [i, 0.02, 1, -1]), at(id, 0.02), keys) < 0.02 && gap(at(id, len - 0.03, [i, len - 0.03, 1, -1]), at(id, len - 0.03), keys) < 0.02, `${id} ${i} comes and goes softly`);
      for (const o of [{ still: 1 }, { serious: 1 }, { acks: 0 }]) assert.ok(gap(at(id, 1.4, [i, 1.4, 1, -1], o), at(id, 1.4, null, o), keys) < 1e-9, `${id} ${i} ${JSON.stringify(o)}`);
      for (const s of ["approval", "error", "standby", "banked"]) assert.ok(gap(at(id, 1.4, [i, 1.4, 1, -1], {}, s), at(id, 1.4, null, {}, s), keys) < 1e-9, `${id} ${i} ${s}`);
      const size = (w, o, s) => gap(at(id, 1.4, w, o, s), at(id, 1.4, null, o, s), keys);
      assert.ok(size([i, 1.4, 0, -1]) < size([i, 1.4, 1, -1]) && size([i, 1.4, 1, -1], { life: 0.5 }) < size([i, 1.4, 1, -1]), `${id} ${i}: small and Gentle are smaller`);
      assert.ok(Math.abs(at(id, 1.4, [i, 1.4, 1, -1]).speak - at(id, 1.4).speak) < 1e-9, `${id}: the mouth is Atlas's voice's`);
    }
  });

  await check("the soft look is never bright: no glow, no lift, no wider eyes, no quick move", () => {
    for (const id of [...animals, ...ids]) {
      let was = null;
      for (let x = 0.05; x < 7; x += 1 / 60) {
        const P = at(id, x, [7, x, 1, -1]), Q = at(id, x);
        const lit = "orbGlow" in P ? "orbGlow" : "glow", up = "bob" in P ? "bob" : "posY";
        assert.ok(P[lit] <= Q[lit] + 1e-9 && P.eyeL <= Q.eyeL + 1e-9 && (!(up in P) || P[up] <= Q[up] + 1e-9), `${id} at ${x}`);
        const d = P.headRoll - Q.headRoll;
        if (was !== null) assert.ok(Math.abs(d - was) < 0.004, `${id}: the head jumps at ${x}`);
        was = d;
      }
    }
  });

  await check("a laugh waits until Atlas has stopped talking; the soft look does not; a late, unseen or overtaken one is dropped", () => {
    const go = (kind, steps) => {
      const d = { kind, level: 1, at: 10, quiet: -1, seen: false };
      for (const [st, t] of steps) { const w = C.chatStep(d, st, t); if (w !== "wait") return [w, t]; }
      return ["wait"];
    };
    assert.deepEqual(go("laugh", [["speaking", 10], ["speaking", 30], ["idle", 31], ["idle", 31.2], ["idle", 31.5]]), ["play", 31.5]);
    assert.deepEqual(go("cheer", [["listening", 10], ["listening", 10.5]]), ["play", 10.5]);
    assert.deepEqual(go("laugh", [["idle", 10], ["speaking", 10.2], ["idle", 20], ["idle", 20.2]]), ["wait"], "the voice came late");
    assert.deepEqual(go("soft", [["speaking", 10]]), ["play", 10]);
    for (const s of ["approval", "error", "standby", "banked"]) for (const k of ["laugh", "soft"]) assert.equal(go(k, [[s, 10]])[0], "drop", s);
    assert.equal(go("laugh", [["thinking", 10.1], ["thinking", 12]])[0], "drop", "the next question");
    assert.equal(go("laugh", [["idle", 14]])[0], "drop", "no face was showing");
    assert.equal(go("laugh", [["speaking", 10], ["speaking", 101]])[0], "drop");
  });

  await check("a new moment lets the one before go first; a pause lets go; other kinds change nothing", () => {
    let r = C.watchTell(null, 10, "laugh", 3);
    assert.deepEqual(C.watchNow(r, 11), [0, 1, 3, -1]);
    assert.equal(C.watchTell(r, 11, "music", 1), r);
    r = C.watchTell(r, 11, "wow", 2);
    const n = (t) => C.watchNow(C.watchStep(r, t), t);
    assert.deepEqual(n(11.25), [0, 1.25, 3, 0.25]);
    assert.deepEqual(n(12), [2, 0.5, 2, -1]);
    r = C.watchEnd(r, 12.5);
    assert.deepEqual(n(12.75), [2, 1.25, 2, 0.25]);
    assert.equal(C.watchNow(r, 30), null);
    assert.equal(C.watchEnd(null, 1), null);
    assert.equal(C.watchTell(r, 20, "sad", 7).level, 1);
  });

  await check("it is drawn at the full rate while it moves, not while a held breath is held", () => {
    const busy = (w, o) => C.species.steward.busy("idle", 5, 900, { attention: 0, cute_moments: 0, ...o, watch: w });
    const at0 = busy(null);
    assert.equal(at0, false, "(a moment with no happening of its own)");
    assert.equal(busy([0, 1, 3, -1]), true);
    assert.equal(busy([0, 5, 3, -1]), false, "over");
    assert.equal(busy([3, 1, 3, -1]), true);
    assert.equal(busy([3, 5, 3, -1]), false, "held");
    assert.equal(busy([3, 8, 3, -1]), true, "going");
    assert.equal(busy([0, 1, 3, -1], { acks: 0 }), false);
  });
}

await check("the relay: the lock answer first, then security-changed; only the kind is posted", async () => {
  const posted = [];
  const handlers = {};
  let loaded = null;
  const frame = { contentWindow: { postMessage: (m) => posted.push(m) },
                  addEventListener: (e, fn) => { if (e === "load") loaded = fn; } };
  let asked = null;
  M.relayFaceMoments(frame, (name, fn) => { handlers[name] = fn; },
    async (cmd) => { asked = cmd; return { appLock: false, privateAnswers: false }; });
  handlers[M.BUS_EVENT]({ payload: { kind: "memory_saved", data: { ids: [1] } } });
  assert.equal(posted.length, 0, "before the lock answer arrives: no nod");
  await new Promise((r) => setTimeout(r, 10));
  assert.equal(asked, "get_lock_flags");
  handlers[M.BUS_EVENT]({ payload: { kind: "memory_saved", data: { ids: [2] } } });
  assert.deepEqual(posted.at(-1), { type: M.FACE_MOMENT_MESSAGE, kind: "fact" });
  handlers[M.SECURITY_EVENT]({ payload: { appLock: true, privateAnswers: false, approvals: "risky" } });
  handlers[M.BUS_EVENT]({ payload: { kind: "memory_saved", data: { ids: [3] } } });
  assert.equal(posted.length, 1, "App lock on: no nod");
  handlers[M.SECURITY_EVENT]({ payload: { appLock: false, privateAnswers: true } });
  handlers[M.BUS_EVENT]({ payload: { kind: "memory_saved", data: { ids: [4] } } });
  assert.equal(posted.length, 1, "Hide memory lists on: no nod");
  handlers[M.BUS_EVENT]({ payload: { kind: "focus", data: { state: "started" } } });
  loaded();
  assert.deepEqual(posted.slice(-2), [{ type: M.FACE_MOMENT_MESSAGE, kind: "focus", on: true },
                                      { type: M.FACE_MOMENT_MESSAGE, kind: "focus", on: true }],
    "a frame that loads is told a focus session is on");
  for (const m of posted) assert.deepEqual(Object.keys(m).sort().filter((k) => !["type", "kind", "on"].includes(k)), []);
});

await check("every window with a face relays them, and may read the two lock answers", () => {
  for (const f of ["src/widget.js", "src/floating.js", "src/jarvis_hud.html"]) {
    assert.match(src(f), /relayFaceMoments\(/, f);
  }
  const toml = src("src-tauri/permissions/surfaces.toml");
  for (const set of ["jarvis-link", "hud-link"]) {
    const at = toml.slice(toml.indexOf(`identifier = "${set}"`));
    assert.match(at.slice(0, at.indexOf("]")), /"allow-get-lock-flags"/, set);
  }
  assert.match(src("src-tauri/build.rs"), /"get_lock_flags"/);
  assert.match(src("src-tauri/src/lib.rs"), /commands::get_lock_flags/);
  // Two yes/no answers, nothing else from the settings.
  const rs = src("src-tauri/src/commands.rs");
  const fn = rs.slice(rs.indexOf("pub fn get_lock_flags"), rs.indexOf("pub fn get_lock_flags") + 300);
  assert.match(fn, /"appLock": s\.app_lock, "privateAnswers": s\.private_answers \}/);
});

// ---- Part 2: the page (needs Playwright) --------------------------------------------

let K = null;
try { await import("playwright"); K = await import("./uikit.mjs"); } catch (e) { K = null; }
if (!K) {
  console.log("skip  the face page (Playwright is not installed - see tests/README.md)");
} else {
  const { base, close } = await K.serve();
  const browser = await K.launch();
  const open = async (face = "redpanda", opts = {}) => {
    const ctx = await browser.newContext({ viewport: { width: 300, height: 300 },
                                           reducedMotion: opts.reduced ? "reduce" : "no-preference" });
    const page = await ctx.newPage();
    if (opts.animal) {
      await page.addInitScript((a) => localStorage.setItem("jarvis.animal.v1", JSON.stringify(a)), opts.animal);
    }
    await page.goto(`${base}/faces.html?mode=display&feed=parent&face=${face}`);
    await page.waitForFunction(() => window.__faceSwitch && window.__faceOpts, null, { timeout: 60000 });
    return { page, done: () => ctx.close() };
  };
  const post = (page, m) => page.evaluate((x) => window.postMessage(x, location.origin), m);
  const opts = (page) => page.evaluate(() => window.__faceOpts);
  // Waits (up to 30 s: a shader can take seconds to build on a busy machine)
  // for a hello to be playing, and returns the switch state AT THAT MOMENT.
  const helloSeen = async (page) => {
    const h = await page.waitForFunction(() => {
      const n = window.__faceSwitch.now();
      // Any moment of the hello (progress 0 up to 1): on a slow machine one
      // frame can jump from "not started" straight to "over".
      return n.phase === "hello" && n.switching ? JSON.parse(JSON.stringify(n)) : false;
    }, null, { timeout: 30000 });
    return h.jsonValue();
  };
  // Holds every request for `glob` until release() - the page's read of the
  // stored options, say, until the test has seen a frame drawn without them.
  const hold = async (page, glob) => {
    let release;
    const gate = new Promise((r) => { release = r; });
    await page.route(glob, async (route) => { await gate; await route.continue(); });
    return { release };
  };

  await check("the pose is handed variety and the owner's switches, eased", async () => {
    const { page, done } = await open("redpanda", { animal: { nods: false, cute_moments: false } });
    await page.waitForTimeout(400);
    const o = await opts(page);
    await done();
    assert.equal(o.variety, 1);
    assert.equal(o.nods, 0);
    assert.equal(o.cute_moments, 0);
    assert.equal(o.acks, 1);
    assert.equal(o.petting, 1);
    assert.equal(o.focus_buddy, 1);
    assert.ok(!("heardN" in o) || o.heardN >= 0);
  });

  await check("a face drawn before the stored switches are read takes them at once, never easing from the defaults", async () => {
    // A slow start: hold the page's read of the stored options back until
    // the face has been drawing for a while (the race that once left a
    // switched-off behaviour at 9% on a busy machine).
    const ctx = await browser.newContext({ viewport: { width: 300, height: 300 } });
    const page = await ctx.newPage();
    await page.addInitScript(() => localStorage.setItem("jarvis.animal.v1",
      JSON.stringify({ nods: false, cute_moments: false, still: true })));
    // Held until the first frame has been drawn (not for a fixed time: on a
    // slow run a fixed 1.5 s could run out before the first frame, and the
    // check then saw the stored values from the start - 2 runs in 13).
    const read = await hold(page, "**/animal-shared.js");
    await page.goto(`${base}/faces.html?mode=display&feed=parent&face=redpanda`, { waitUntil: "commit" });
    await page.waitForFunction(() => window.__faceOpts, null, { timeout: 60000 });
    const early = await opts(page);
    // Every value the pose is handed, frame by frame, until the read lands.
    await page.evaluate(() => {
      window.__nodsSeen = [];
      const tick = () => { if (window.__faceOpts) window.__nodsSeen.push(window.__faceOpts.nods);
                           requestAnimationFrame(tick); };
      requestAnimationFrame(tick);
    });
    await page.waitForTimeout(300);
    read.release();
    await page.waitForFunction(() => window.__faceOpts && window.__faceOpts.nods === 0, null, { timeout: 30000 });
    await page.waitForTimeout(200);
    const seen = await page.evaluate(() => window.__nodsSeen);
    const late = await opts(page);
    await ctx.close();
    assert.equal(early.nods, 1, "drawn before the read, with the defaults");
    assert.equal(late.nods, 0);
    assert.equal(late.cute_moments, 0);
    const between = seen.filter((v) => v > 0 && v < 1);
    assert.deepEqual(between, [], "no eased values on the way from the defaults to the stored switches");
  });

  await check("a fact saved and a long answer ready reach the pose as seconds since, never closer than the pose allows", async () => {
    const { page, done } = await open();
    await post(page, { type: "jarvis-face-moment", kind: "fact" });
    await page.waitForTimeout(100);
    const first = await page.evaluate(() => FACE_MOMENTS.factAt);
    await page.waitForTimeout(200);
    await post(page, { type: "jarvis-face-moment", kind: "fact" });
    await post(page, { type: "jarvis-face-moment", kind: "glow" });
    await page.waitForTimeout(100);
    const second = await page.evaluate(() => FACE_MOMENTS.factAt);
    await page.waitForTimeout(1300);
    await post(page, { type: "jarvis-face-moment", kind: "fact" });
    await page.waitForTimeout(100);
    const third = await page.evaluate(() => FACE_MOMENTS.factAt);
    // The pose's own copy, from the last frame drawn (a frame or two old).
    await page.waitForTimeout(300);
    const o = await opts(page);
    await done();
    assert.ok(first > 0);
    assert.equal(second, first, "a second fact within 1.2 s does not restart the nod");
    assert.ok(third > first + 1200, "one after the gap does");
    assert.ok(o.ackNod >= 0 && o.ackNod < 1.2, `the pose is handed seconds since: ${o.ackNod}`);
    assert.ok(o.ackGlow > 1 && o.ackGlow < 3, `glow ${o.ackGlow}`);
  });

  await check("a video's moment reaches a character as its own reaction, and an animal as the nod and the glow", async () => {
    const wow = { type: "jarvis-face-moment", kind: "cheer", watch: "wow", level: 2 };
    const c = await open("steward");
    await post(c.page, { type: "jarvis-hud-face", state: "idle" });
    await post(c.page, wow);
    await c.page.waitForFunction(() => window.__faceOpts.watch && window.__faceOpts.watch[1] > 0.3, null, { timeout: 20000 });
    const o = await opts(c.page);
    assert.deepEqual([o.watch[0], o.watch[2], o.watch[3]], [2, 2, -1]);
    assert.equal(o.ackVideo, 3, "the nod and the glow are the animals'");
    await post(c.page, { type: "jarvis-face-moment", kind: "watch-end" });
    await c.page.waitForFunction(() => !window.__faceOpts.watch || window.__faceOpts.watch[3] >= 0, null, { timeout: 20000 });
    await post(c.page, { ...wow, kind: "glow", watch: "music" });
    await c.page.waitForTimeout(300);
    assert.equal(await c.page.evaluate(() => FACE_MOMENTS.watch.next), null, "music has none of its own");
    await c.done();
    const a = await open("redpanda");
    await post(a.page, wow);
    await a.page.waitForFunction(() => window.__faceOpts.ackNod < 5 && window.__faceOpts.ackGlow < 5, null, { timeout: 20000 });
    assert.equal((await opts(a.page)).watch, undefined);
    await a.done();
  });

  await check("a chat's laugh reaches an animal once Atlas has stopped talking, with no nod, no glow and no ring", async () => {
    const { page, done } = await open("redpanda");
    await post(page, { type: "jarvis-hud-face", state: "speaking" });
    await page.waitForTimeout(200);
    const before = await page.evaluate(() => [FACE_MOMENTS.factAt, FACE_MOMENTS.glowAt, FACE_MOMENTS.ringAt]);
    await post(page, { type: "jarvis-face-moment", kind: "chat", chat: "laugh", level: 1 });
    await page.waitForTimeout(600);
    assert.equal(await page.evaluate(() => FACE_MOMENTS.watch), null, "not while it talks");
    await post(page, { type: "jarvis-hud-face", state: "idle" });
    await page.waitForFunction(() => window.__faceOpts.watch && window.__faceOpts.watch[1] > 0.1, null, { timeout: 20000 });
    const o = await opts(page);
    assert.deepEqual([o.watch[0], o.watch[2], o.watch[3]], [0, 1, -1]);
    assert.deepEqual(await page.evaluate(() => [FACE_MOMENTS.factAt, FACE_MOMENTS.glowAt, FACE_MOMENTS.ringAt]), before);
    assert.equal(await page.evaluate(() => FACE_MOMENTS.chat), null, "played once");
    await done();
  });

  await check("a to-do ticked off cheers: the nod and the glow together, and one soft ring on the other faces", async () => {
    const { page, done } = await open();
    await post(page, { type: "jarvis-face-moment", kind: "cheer" });
    await page.waitForTimeout(100);
    const got = await page.evaluate(() => {
      const now = performance.now();
      const plain = { theme: { family: "instrument" } };
      return {
        fact: FACE_MOMENTS.factAt, glow: FACE_MOMENTS.glowAt, ring: FACE_MOMENTS.ringAt,
        plainIdle: momentRingAge(now, "idle", plain),
        animal: momentRingAge(now, "idle", { theme: { family: "critter" } }),
        approval: momentRingAge(now, "approval", plain),
        offline: momentRingAge(now, "idle", { theme: { family: "instrument" }, offline: true }),
        later: momentRingAge(now + 1000, "idle", plain),
      };
    });
    await done();
    assert.ok(got.fact > 0 && got.glow > 0 && got.ring > 0, JSON.stringify(got));
    assert.ok(got.plainIdle >= 0 && got.plainIdle < 0.9, `the ring plays on a plain face: ${got.plainIdle}`);
    assert.equal(got.animal, -1, "an animal nods instead of a ring");
    assert.equal(got.approval, -1, "no ring while waiting on you");
    assert.equal(got.offline, -1, "no ring while not connected");
    assert.equal(got.later, -1, "the ring is over in under a second");
  });

  await check("a focus session eases in; its stretch waits for idle", async () => {
    const { page, done } = await open();
    await post(page, { type: "jarvis-hud-face", state: "idle" });
    await post(page, { type: "jarvis-face-moment", kind: "focus", on: true });
    await page.waitForTimeout(1400);
    const on = await opts(page);
    await post(page, { type: "jarvis-hud-face", state: "thinking" });
    await post(page, { type: "jarvis-face-moment", kind: "focus", on: false });
    await page.waitForTimeout(400);
    const busy = await opts(page);
    await post(page, { type: "jarvis-hud-face", state: "idle" });
    await page.waitForTimeout(400);
    const idle = await opts(page);
    await done();
    assert.equal(on.focus, 1);
    assert.ok(!("focusEnd" in busy), "no stretch while Jarvis is busy");
    assert.ok(idle.focusEnd >= 0 && idle.focusEnd < 1, `the stretch, once idle: ${idle.focusEnd}`);
  });

  await check("listening: the owner's pauses are counted; speaking: phrase ends only for a real voice", async () => {
    const { page, done } = await open();
    // (Its own talking gestures held off, so the switch to phrase ends is
    // not kept waiting for one - the next check covers that.)
    await page.evaluate(() => { CritterPose.species.redpanda.gesturing = () => false; });
    await post(page, { type: "jarvis-hud-face", state: "listening" });
    for (let i = 0; i < 26; i++) {
      await post(page, { type: "jarvis-face-voice", mic: i < 16 ? 0.4 : 0 });
      await page.waitForTimeout(60);
    }
    const heard = await opts(page);
    // A typed answer: no real voice as it starts.
    await post(page, { type: "jarvis-hud-face", state: "speaking" });
    await page.waitForTimeout(200);
    const typed = await opts(page);
    await post(page, { type: "jarvis-hud-face", state: "idle" });
    await page.waitForTimeout(200);
    // A spoken one - in the order the app sees it: the face turns to
    // speaking as the answer's text starts streaming, and the voice is
    // heard a moment later.
    await post(page, { type: "jarvis-hud-face", state: "speaking" });
    await page.waitForTimeout(200);
    for (let i = 0; i < 24; i++) {
      await page.evaluate((v) => setSpeechLevel(v), i < 16 ? 0.4 : 0);
      await page.waitForTimeout(60);
    }
    const spoken = await opts(page);
    await done();
    assert.ok(heard.heardN >= 1 && heard.heard < 1.5, JSON.stringify([heard.heardN, heard.heard]));
    assert.ok(!("phraseN" in typed), "a typed answer keeps the gestures' own timing");
    assert.ok(spoken.phraseN >= 1 && spoken.phraseEnd < 1.2, JSON.stringify([spoken.phraseN, spoken.phraseEnd]));
  });

  await check("speaking: phrase gestures switch on at the first real voice, never over a gesture, and off when speaking ends", async () => {
    const { page, done } = await open();
    // Stand in for the panda's own gesture timing, to hold one "playing".
    await page.evaluate(() => { window.__gest = true; CritterPose.species.redpanda.gesturing = () => window.__gest; });
    await post(page, { type: "jarvis-hud-face", state: "speaking" });
    await page.waitForTimeout(250);
    const text = await opts(page);
    const voice = async () => {
      for (let i = 0; i < 6; i++) { await page.evaluate(() => setSpeechLevel(0.4)); await page.waitForTimeout(60); }
    };
    await voice();
    const overGesture = await opts(page);
    await page.evaluate(() => { window.__gest = false; });
    await voice();
    const on = await opts(page);
    await post(page, { type: "jarvis-hud-face", state: "idle" });
    await page.waitForTimeout(200);
    const after = await opts(page);
    await done();
    assert.ok(!("phraseN" in text), "text streaming, nothing heard yet: the gestures' own timing");
    assert.ok(!("phraseN" in overGesture), "not while one of its own gestures plays");
    assert.ok("phraseN" in on && on.phraseN >= 0, "on once a voice is heard and no gesture plays");
    assert.ok(!("phraseN" in after), "off once the speaking stretch ends");
  });

  await check("switching back to a face shown earlier takes today's options at once", async () => {
    const { page, done } = await open("redpanda");
    await page.waitForTimeout(300);
    await page.evaluate(() => window.__faceSwitch.to("pygmyowl"));
    await page.waitForFunction(() => { const n = window.__faceSwitch.now(); return n.face === "pygmyowl" && n.phase === null; },
      null, { timeout: 30000 });
    // "Keep the animal still" turned on while the panda is not shown, and
    // the owl settled into it.
    await page.evaluate(() => applyFaceStill({ still: true }));
    await page.waitForTimeout(1500);
    await page.evaluate(() => {
      window.__stillSeen = [];
      const tick = () => { if (window.__faceOpts) window.__stillSeen.push(window.__faceOpts.still);
                           requestAnimationFrame(tick); };
      requestAnimationFrame(tick);
    });
    await page.evaluate(() => window.__faceSwitch.to("redpanda"));
    await page.waitForFunction(() => { const n = window.__faceSwitch.now(); return n.face === "redpanda" && n.phase === null; },
      null, { timeout: 30000 });
    await page.waitForTimeout(200);
    const seen = await page.evaluate(() => window.__stillSeen);
    await done();
    assert.ok(seen.length > 10, `frames seen: ${seen.length}`);
    assert.deepEqual(seen.filter((v) => v !== 1), [], "the panda came back eased toward Still from where it was left");
  });

  await check("a face that has just opened has not rested yet; one opening straight into waiting on you has nothing to react to", async () => {
    const { page, done } = await open("robot");
    // What the pose is told, frame by frame: seconds in the state (for idle,
    // how long it has rested - the cute moments' and the zip's gate).
    await page.evaluate(() => {
      for (const id of Object.keys(CritterPose.species)) {
        const sp = CritterPose.species[id], p = sp.pose;
        sp.pose = function (...a) { window.__since = [id, a[0], a[2]]; return p.apply(this, a); };
      }
    });
    await page.waitForTimeout(300);
    const idle = await page.evaluate(() => window.__since);
    await post(page, { type: "jarvis-hud-face", state: "approval" });
    await page.waitForTimeout(200);
    await page.evaluate(() => window.__faceSwitch.to("monkey"));
    await page.waitForFunction(() => window.__since && window.__since[0] === "monkey", null, { timeout: 30000 });
    const approval = await page.evaluate(() => window.__since);
    await done();
    assert.equal(idle[1], "idle");
    assert.ok(idle[2] < 5, `rested ${idle[2]} s the moment it opened`);
    assert.equal(approval[1], "approval");
    assert.ok(approval[2] > 1e8, `opened into waiting on you ${approval[2]} s after a change - an arrival reaction`);
  });

  await check("waiting on you, a face switch is only the cross-fade", async () => {
    const { page, done } = await open("redpanda");
    await post(page, { type: "jarvis-hud-face", state: "approval" });
    await page.waitForTimeout(300);
    await page.evaluate(() => window.__faceSwitch.to("seaotter"));
    await page.waitForTimeout(500);
    const mid = await page.evaluate(() => window.__faceSwitch.now());
    const o = await opts(page);
    await done();
    assert.equal(mid.face, "redpanda");
    assert.ok(o.goodbye > 0.2 && o.goodbye < 0.9, `goodbye ${o.goodbye}`);
    assert.ok(+mid.opacity < 0.85 && +mid.opacity > 0.05, `cross-fade ${mid.opacity}`);
  });

  await check("seasonal touches never show under Still while the stored options are still loading", async () => {
    const ctx = await browser.newContext({ viewport: { width: 300, height: 300 } });
    const page = await ctx.newPage();
    await page.addInitScript(() => localStorage.setItem("jarvis.animal.v1",
      JSON.stringify({ still: true, seasonal: true })));
    const read = await hold(page, "**/animal-shared.js");
    await page.goto(`${base}/faces.html?mode=display&feed=parent&face=redpanda`, { waitUntil: "commit" });
    await page.waitForFunction(() => window.__faceOpts, null, { timeout: 60000 });
    await page.waitForTimeout(600);
    await page.evaluate(() => {
      window.__seasonSeen = [];
      const tick = () => { const s = window.__faceSeason; if (s && "hide" in s) window.__seasonSeen.push(s.hide);
                           requestAnimationFrame(tick); };
      requestAnimationFrame(tick);
    });
    read.release();
    await page.waitForFunction(() => window.__faceOpts && window.__faceOpts.still === 1, null, { timeout: 30000 });
    // Enough frames to mean something, however slow the machine is.
    await page.waitForFunction(() => window.__seasonSeen.length > 8, null, { timeout: 30000 });
    const seen = await page.evaluate(() => window.__seasonSeen);
    await ctx.close();
    assert.ok(seen.length > 5, `frames seen: ${seen.length}`);
    assert.deepEqual(seen.filter((h) => h !== 1), [], "the touches eased away under Still instead of never showing");
  });

  await check("the frame pacer draws a stroke, a fact's nod and the focus stretch at the full rate - and no happening a focus session has taken away", async () => {
    const { page, done } = await open();
    await post(page, { type: "jarvis-hud-face", state: "idle" });
    await page.waitForTimeout(300);
    const at = (fn) => page.evaluate(fn);
    const busyNow = () => at(() => window.__faceSwitch.surface.view.busy);
    // Nothing playing: at rest (a happening may play by chance - look for a
    // clock with none).
    await at(() => {
      const s = window.__faceSwitch.surface, sp = CritterPose.species[s.theme.id];
      let t = Math.ceil(s.clock) + 10;
      while (sp.busy("idle", t) || sp.busy("idle", t + 2)) t += 0.5;
      s.clock = t;
    });
    await page.waitForTimeout(120);
    const rest = await busyNow();
    await post(page, { type: "jarvis-face-moment", kind: "fact" });
    await page.waitForTimeout(250);
    const nod = await busyNow();
    // A focus session on, then a clock where an idle happening would play.
    await post(page, { type: "jarvis-face-moment", kind: "focus", on: true });
    await page.waitForTimeout(1600);
    await at(() => {
      const s = window.__faceSwitch.surface, sp = CritterPose.species[s.theme.id];
      let t = Math.ceil(s.clock) + 10;
      while (!(sp.busy("idle", t) && sp.busy("idle", t + 1))) t += 0.25;
      s.clock = t;
    });
    await page.waitForTimeout(250);
    const focused = await busyNow();
    await post(page, { type: "jarvis-face-moment", kind: "focus", on: false });
    await page.waitForTimeout(250);
    const stretch = await busyNow();
    await done();
    assert.equal(rest, false, "at rest");
    assert.equal(nod, true, "a fact's nod");
    assert.equal(focused, false, "a happening a focus session has taken away");
    assert.equal(stretch, true, "the stretch as the session ends");
  });

  await check("a stroke across the Widget's face pets the animal, and it eases off", async () => {
    const { page, done } = await open();
    await page.mouse.move(100, 150);
    await page.mouse.down();
    for (let i = 0; i < 12; i++) { await page.mouse.move(100 + 8 * i, 150); await page.waitForTimeout(40); }
    const on = await opts(page);
    await page.mouse.up();
    await page.waitForTimeout(1400);
    const off = await opts(page);
    await done();
    assert.ok(on.pet > 0.5, `petting ${on.pet}`);
    assert.ok(on.petX > -1 && on.petX < 1);
    assert.equal(off.pet, 0);
  });

  await check("switching: a goodbye, the new face, then its hello - at full opacity", async () => {
    const { page, done } = await open();
    await page.waitForTimeout(300);
    await page.evaluate(() => window.__faceSwitch.to("pygmyowl"));
    await page.waitForTimeout(450);
    const mid = await page.evaluate(() => window.__faceSwitch.now());
    const o1 = await opts(page);
    // The hello's clock starts once the new face has been drawn once.
    // The snapshot is taken by the wait itself, at the moment it sees the hello
    // playing: looking a moment later can find it already over on a slow machine.
    const hello = await helloSeen(page);
    await page.waitForFunction(() => window.__faceSwitch.now().phase === null, null, { timeout: 30000 });
    const end = await page.evaluate(() => window.__faceSwitch.now());
    await done();
    assert.equal(mid.face, "redpanda");
    assert.ok(o1.goodbye > 0.2 && o1.goodbye < 0.9, `goodbye ${o1.goodbye}`);
    assert.equal(mid.opacity, "1");
    assert.equal(hello.face, "pygmyowl");
    assert.ok(hello.switching.hello >= 0 && hello.switching.hello <= 1);
    assert.equal(end.face, "pygmyowl");
    assert.equal(end.opacity, "1");
  });

  await check("the robot is fed like the animals, and switches with a goodbye and a hello", async () => {
    const { page, done } = await open("robot", { animal: { nods: false } });
    await page.waitForTimeout(400);
    const o = await opts(page);
    await page.evaluate(() => window.__faceSwitch.to("monkey"));
    await page.waitForTimeout(450);
    const o1 = await opts(page);
    const hello = await helloSeen(page);
    await done();
    assert.equal(o.variety, 1);
    assert.equal(o.nods, 0);
    assert.equal(o.petting, 1);
    assert.ok(o1.goodbye > 0.2 && o1.goodbye < 0.9, `the robot's goodbye ${o1.goodbye}`);
    assert.equal(hello.face, "monkey");
  });

  await check("under calm motion a character cross-fades; a face that is not one fades; two instruments switch at once", async () => {
    const calm = await open("redpanda", { reduced: true });
    await calm.page.evaluate(() => window.__faceSwitch.to("seaotter"));
    await calm.page.waitForTimeout(500);
    const faded = await calm.page.evaluate(() => window.__faceSwitch.now());
    await calm.done();
    assert.equal(faded.face, "redpanda");
    assert.ok(+faded.opacity < 0.8 && +faded.opacity > 0.1, `cross-fade ${faded.opacity}`);
    const inst = await open("redpanda");
    await inst.page.evaluate(() => window.__faceSwitch.to("arc"));
    await inst.page.waitForFunction(() => window.__faceSwitch.now().face === "arc", null, { timeout: 30000 });
    await inst.page.waitForTimeout(250);
    const arc = await inst.page.evaluate(() => window.__faceSwitch.now());
    await inst.page.waitForFunction(() => window.__faceSwitch.now().phase === null, null, { timeout: 30000 });
    await inst.page.evaluate(() => window.__faceSwitch.to("orbit"));
    const orbit = await inst.page.evaluate(() => window.__faceSwitch.now());
    await inst.done();
    assert.ok(+arc.opacity < 1, `arc fades in: ${arc.opacity}`);
    assert.equal(orbit.face, "orbit", "arc to orbit: at once");
    assert.equal(orbit.phase, null);
  });

  await check("the window's first appearance is worn at once; a later change plays the switch", async () => {
    const ctx = await browser.newContext({ viewport: { width: 300, height: 300 } });
    const page = await ctx.newPage();
    // The Widget's and the floating face's frame: no face in its address.
    await page.goto(`${base}/faces.html?mode=display&feed=parent`);
    await page.waitForFunction(() => window.__faceSwitch, null, { timeout: 60000 });
    await post(page, { type: "jarvis-hud-face", state: "idle", appearance: { face: "pygmyowl", bindings: {} } });
    await page.waitForTimeout(150);
    const first = await page.evaluate(() => window.__faceSwitch.now());
    await post(page, { type: "jarvis-hud-face", state: "idle", appearance: { face: "seaotter", bindings: {} } });
    await page.waitForTimeout(150);
    const later = await page.evaluate(() => window.__faceSwitch.now());
    await ctx.close();
    assert.equal(first.face, "pygmyowl");
    assert.equal(first.phase, null, "no goodbye for the default face the frame started on");
    assert.equal(later.face, "pygmyowl");
    assert.equal(later.phase, "bye", "the owl says goodbye before the otter comes");
  });

  await check("the frame pacer counts a cute moment as busy", async () => {
    const { page, done } = await open();
    await post(page, { type: "jarvis-hud-face", state: "idle" });
    await page.waitForTimeout(300);
    const r = await page.evaluate(() => {
      const s = window.__faceSwitch.surface, sp = CritterPose.species[s.theme.id];
      const m = s.theme.mem.get(s.view);
      // Idle, and rested, for 1000 s (born then too: a face rests only from
      // when it opened).
      m.at = m.born = performance.now() / 1000 - 1000;
      for (let t = Math.ceil(s.clock) + 200; t < s.clock + 3000; t += 0.25) {
        if (sp.busy("idle", t, 1000, m.opts) && !sp.busy("idle", t)) { s.clock = t + 1; return true; }
      }
      return false;
    });
    await page.waitForTimeout(300);
    const busy = await page.evaluate(() => window.__faceSwitch.surface.view.busy);
    await done();
    assert.ok(r, "found a cute moment");
    assert.equal(busy, true);
  });

  await check("attention: as it was for five minutes, then the happenings thin out; a pointer on the face or using Jarvis brings them back", async () => {
    const { page, done } = await open();
    await post(page, { type: "jarvis-hud-face", state: "idle" });
    await page.waitForTimeout(500);
    const fresh = await opts(page);
    assert.equal(fresh.attention, 1, "a page that has only just opened counts as used");
    // The value only moves when the pose is asked for, and on a slow machine (the
    // runner's software WebGL) the page draws a frame every few seconds, while the
    // ease needs 8 or more of them. So this test asks the face's own pose itself,
    // every 20 ms, in the state given - the same call a drawn frame makes - and
    // waits for the value it expects, not for a number of seconds.
    const attnDrive = (page, state, want) => page.evaluate(async ({ state, want }) => {
      const s = window.__faceSwitch.surface;
      VIEW = s.view;
      const end = performance.now() + 30000;
      while (performance.now() < end) {
        s.theme.pose(performance.now() / 1000, state, 0);
        const a = window.__faceOpts.attention;
        if (want === "below1" ? a < 1 : a === want) return a;
        await new Promise((r) => setTimeout(r, 20));
      }
      throw new Error(`attention never became ${want}: ${window.__faceOpts.attention} (pointer on: ${POINTER_ON}, seconds since last used: ${(performance.now() / 1000 - LAST_ACTIVE).toFixed(1)}, state asked: ${state})`);
    }, { state, want });
    // Six minutes on with nothing happening (LAST_ACTIVE is the page's own memory of when it last was).
    // A pointer that headless Chromium reports as already over the face would
    // count as using Jarvis (it did on the runner), so this test says it is not.
    await page.evaluate(() => { POINTER_ON = false; LAST_ACTIVE -= 360; });
    // It starts to ease: the first value below 1 is part way down, never a snap to 0.
    const easing = { attention: await attnDrive(page, "idle", "below1") };
    assert.ok(easing.attention < 1 && easing.attention > 0, `eased, not snapped: ${easing.attention}`);
    await attnDrive(page, "idle", 0);
    const idle = await opts(page);
    assert.equal(idle.attention, 0);
    await page.evaluate(() => { POINTER_ON = true; });
    await attnDrive(page, "idle", 1);
    const pointed = await opts(page);
    await page.evaluate(() => { POINTER_ON = false; });
    await attnDrive(page, "idle", 0);
    const gone = await opts(page);
    // Using Jarvis (a question being asked) counts, and stays for five minutes.
    await attnDrive(page, "listening", 1);
    await attnDrive(page, "idle", 1);
    const used = await opts(page);
    await done();
    assert.equal(pointed.attention, 1);
    assert.equal(gone.attention, 0);
    assert.equal(used.attention, 1);
  });

  await check("a clip's phrase ends are handed to the pose ahead of time, and the finder that listens to the level stays out of it", async () => {
    const { page, done } = await open();
    await page.evaluate(() => { CritterPose.species.redpanda.gesturing = () => false; });
    await post(page, { type: "jarvis-hud-face", state: "speaking" });
    await page.waitForTimeout(200);
    // A clip: sound 0-1.5 s, a pause, sound 1.8-4.0 s. Its ends: 1.5 and 4.0 (2 s apart or more).
    const cued = await page.evaluate(() => {
      const n = 500, level = new Float32Array(n), z = new Float32Array(n);
      for (let i = 0; i < n; i++) level[i] = (i < 150 || (i >= 180 && i < 400)) ? 0.5 : 0;
      const packed = JarvisLipSync.pack({ fps: 100, n, level, open: z, wide: z, round: z });
      window.__faceVoice.cue({ id: 901, n: 1, track: packed, t: 0, at: Date.now(), playing: true, rate: 1 });
      return JarvisLipSync.phraseEnds(JarvisLipSync.unpack(packed));
    });
    assert.equal(cued.length, 2);
    const seen = [];
    for (let i = 0; i < 170; i++) {
      const o = await opts(page);
      seen.push({ due: o.phraseDue, n: o.phraseN, end: o.phraseEnd });
      await page.waitForTimeout(30);
    }
    await done();
    const first = seen.find((x) => typeof x.due === "number");
    assert.ok(first, "an end was handed over ahead of time");
    assert.ok(first.due > 0.5 && first.due <= 0.95, `first seen ${first.due} s before its end`);
    assert.ok(seen.every((x) => typeof x.due !== "number" || x.end === undefined), "the finder is not asked while the clip's ends are handed over");
    assert.ok(seen.every((x) => x.end === undefined || x.end >= 1e8), "the finder never finds an end of its own while the clip's track is used");
    const ns = [...new Set(seen.map((x) => x.n))];
    assert.ok(ns.includes(1) && ns.includes(2), `both ends taken up: ${ns}`);
    assert.ok(seen.some((x) => x.due < 0), "the end is kept after it has passed, for its gesture");
  });

  await browser.close();
  close();
}

if (fails.length) {
  console.log(`\n${fails.length} failed`);
  process.exit(1);
}
console.log("\nall passed");
