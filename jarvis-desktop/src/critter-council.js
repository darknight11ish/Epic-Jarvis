/**
 * The fifteen characters: ten people and statues, suits and spirits, and five
 * livelier ones (the owner, 2026-12-24: "All fifteen").
 *
 *   serious   the Steward, the Archivist, the Navigator, the Oracle, the Prism,
 *             the Knight, the Breakwater, the Keystone, the Diver, the Moon
 *             Herald, the Olympian, the Vanguard
 *   lighter   the Whiz, the Rainmaker, the Headliner
 *
 * Loaded after critter-pose.js. Each listens, thinks, speaks, waits, nods off,
 * wakes, blinks, nods in your pauses and is stroked with the red panda's own
 * body language, read at a clock of its own (`off`: whole seconds, so no two
 * blink or glance together) - and stands, holds its things and moves as itself.
 * What each does in every state is its `pose()` below; its three moves are the
 * small things it does while resting (the first two are also its rare longer
 * moments, and all three can be asked for by hand). The panda's own idle
 * happenings and cute moments are switched off (`plain`).
 *
 * How the two are put together (targets()): the character's own posture for
 * the state, plus how far the panda has moved from ITS plain pose for that
 * state - a nod, a glance, a lean - so a serious person nods like the animals
 * do without ever curling up like one.
 *
 * The rules are every animal's: nothing under Still or a serious moment,
 * smaller under calm, never while waiting on you or at an error, and the mouth
 * moves only with Atlas's real voice. The orb is a choice here (`opts.orb`,
 * 0..1, off unless given): with it, they hold it where the animals do; without
 * it, their hands do something of their own.
 *
 * What a character wears changes a little of what it draws (`opts.worn`: hair
 * under a hat, spectacles in place of a monocle): each one's worn().
 *
 * The phone runs a line-for-line Kotlin copy (CouncilPose.kt); its fixtures
 * come from this file (tools/gen_critters.py). The PC draws each from a fuller
 * drawing with a few more numbers: fullUniforms().
 *
 * Reacting to a video is WATCH, below. Moving to music is critter-music.js,
 * on top of the finished pose; what it adds here is where the body is over
 * its feet (Dx, Dy, Dz, fL, fR) and `away`.
 */
(function (root) {
  "use strict";
  const C = root.CritterPose, X = C.util;
  const { makePose, clamp, smooth, ease, rx, ry, rz, mul, apply, add: plus, wave, bump, happeningV, cuteAt,
          cuteBusy, cuteOf, cuteQuiet, focusOf, focusEndOf, petOf, optsOf, mods, phaseOf, fullTurn, overlayAt, invRow, TAU,
          switchE, pandaWake, pandaHalf, mouthOf, AWAKE, S_CUTE, S_EVENT,
          noise, breathWave, lifeOf, settleAt, headLook, N_LIFE, N_BREATH, newOf, extras } = X;
  const PANDA = C.species.redpanda;

  // What a character's pose has besides the panda's: its hands (where, how
  // they are turned, how curled), the orb, its
  // own moving part (f0..f3: each drawing says what), and how it is carried.
  const HANDS = ["Lx", "Ly", "Lz", "Rx", "Ry", "Rz", "qL0", "qL1", "qL2", "qL3", "cL", "qR0", "qR1", "qR2", "qR3", "cR"];
  const OWN = HANDS.concat(["ox", "oy", "oz", "orb", "f0", "f1", "f2", "f3", "glow", "slant", "wide", "yaw", "x", "y", "z"]);
  const KEYS = PANDA.KEYS.concat(OWN);
  const SEAT_Y = -0.93, SLOT = 16;
  // The camera (council_frame.sksl): target x, y, z, distance, pitch.
  const CAM = [0, -0.06, 0, 3.25, 0.08];

  /** The kind and seconds of a move asked for by hand (`trick`, the host's), or null. */
  function trickOf(o, t, lens) {
    if (!o.trick || o.trick[0] < 0 || o.trick[0] >= lens.length) return null;
    const x = t - o.trick[1];
    return x >= 0 && x < lens[o.trick[0]] ? [o.trick[0], x] : null;
  }
  /** Up, held, and down again over a move `len` seconds long. */
  function env(x, len) { return smooth(clamp(x / Math.min(0.8, len * 0.25), 0, 1)) * smooth(clamp((len - x) / Math.min(0.9, len * 0.3), 0, 1)); }
  /** Where a slow turn of k cycles a LOOP is, -pi..pi. */
  function around(t, k) { const a = phaseOf(t, k); return a > Math.PI ? a - TAU : a; }
  const isHat = (it) => it === "beanie" || it === "party" || it === "crown" || it === "gradcap" || it === "propeller";

  // Moving a hand (or the orb) toward a place, by k.
  function L3(P, x, y, z, k) { if (k === undefined) k = 1; P.Lx += (x - P.Lx) * k; P.Ly += (y - P.Ly) * k; P.Lz += (z - P.Lz) * k; }
  function R3(P, x, y, z, k) { if (k === undefined) k = 1; P.Rx += (x - P.Rx) * k; P.Ry += (y - P.Ry) * k; P.Rz += (z - P.Rz) * k; }
  function O3(P, x, y, z, k) { if (k === undefined) k = 1; P.ox += (x - P.ox) * k; P.oy += (y - P.oy) * k; P.oz += (z - P.oz) * k; }
  // How a hand is held: the way the fingers point (f), the way the palm faces
  // (n), and the curl (0 flat .. 1 a fist). Kept as a turn (a quaternion), not as
  // two directions, so a hand going from palm-in to palm-out turns over on its
  // way: two opposite directions mixed half and half are no direction at all, and
  // the hand would flip in one frame. Every turn a hand here makes is kept on one
  // side (LEFT, RIGHT: found by trying - no two are more than 180 degrees apart).
  const LEFT = [0.85, -0.51, 0.09, 0.04], RIGHT = [0.06, -0.50, -0.80, 0.32];
  /** The turn whose columns are across (f x n), f and n (squared up to f), on `side`'s side. */
  function held(fx, fy, fz, nx, ny, nz, side) {
    const a = Math.hypot(fx, fy, fz); fx /= a; fy /= a; fz /= a;
    const d = fx * nx + fy * ny + fz * nz; nx -= d * fx; ny -= d * fy; nz -= d * fz;
    const b = Math.hypot(nx, ny, nz); nx /= b; ny /= b; nz /= b;
    const x = fy * nz - fz * ny, y = fz * nx - fx * nz, z = fx * ny - fy * nx, t = x + fy + nz;
    let q;
    if (t > 0) { const s = 2 * Math.sqrt(t + 1); q = [s / 4, (fz - ny) / s, (nx - z) / s, (y - fx) / s]; }
    else if (x > fy && x > nz) { const s = 2 * Math.sqrt(1 + x - fy - nz); q = [(fz - ny) / s, s / 4, (fx + y) / s, (nx + z) / s]; }
    else if (fy > nz) { const s = 2 * Math.sqrt(1 + fy - x - nz); q = [(nx - z) / s, (fx + y) / s, s / 4, (ny + fz) / s]; }
    else { const s = 2 * Math.sqrt(1 + nz - x - fy); q = [(y - fx) / s, (nx + z) / s, (ny + fz) / s, s / 4]; }
    const k = q[0] * side[0] + q[1] * side[1] + q[2] * side[2] + q[3] * side[3] < 0 ? -1 : 1;
    return [q[0] * k, q[1] * k, q[2] * k, q[3] * k];
  }
  // (GG: both hands, the left one mirrored.)
  function GL(P, fx, fy, fz, nx, ny, nz, c, k) {
    if (k === undefined) k = 1;
    const q = held(fx, fy, fz, nx, ny, nz, LEFT);
    P.qL0 += (q[0] - P.qL0) * k; P.qL1 += (q[1] - P.qL1) * k; P.qL2 += (q[2] - P.qL2) * k; P.qL3 += (q[3] - P.qL3) * k; P.cL += (c - P.cL) * k;
  }
  function GR(P, fx, fy, fz, nx, ny, nz, c, k) {
    if (k === undefined) k = 1;
    const q = held(fx, fy, fz, nx, ny, nz, RIGHT);
    P.qR0 += (q[0] - P.qR0) * k; P.qR1 += (q[1] - P.qR1) * k; P.qR2 += (q[2] - P.qR2) * k; P.qR3 += (q[3] - P.qR3) * k; P.cR += (c - P.cR) * k;
  }
  function GG(P, fx, fy, fz, nx, ny, nz, c, k) { GR(P, fx, fy, fz, nx, ny, nz, c, k); GL(P, -fx, fy, fz, -nx, ny, nz, c, k); }

  /* The posture every one of them shares in each state, before its own: hy, hp,
     hr the head (turn, up, tilt), ln and rl the body's lean and roll, eL and eR
     the eyes, br the brows, lx and ly the look. */
  function base(P, st) {
    P.hy = 0; P.hp = 0; P.hr = 0; P.ln = 0; P.rl = 0; P.eL = 0.82; P.eR = 0.82; P.br = 0; P.lx = 0; P.ly = 0; P.glow = 1;
    GR(P, -0.08, -0.98, -0.16, -1, 0, 0, 0.38); GL(P, 0.08, -0.98, -0.16, 1, 0, 0, 0.38);
    if (st === "listening") { P.ln = -0.035; P.hr = 0.10; P.hp = -0.02; P.eL = 1.04; P.eR = 1.04; P.br = 0.55; P.glow = 1.1; }
    if (st === "thinking") { P.hp = 0.05; P.hy = 0.16; P.hr = -0.05; P.lx = 0.55; P.ly = 0.8; P.eL = 0.66; P.eR = 0.66; P.br = -0.15; P.slant = -0.10; P.glow = 1.1; }
    if (st === "speaking") { P.hp = -0.01; P.eL = 0.92; P.eR = 0.92; P.br = 0.2; P.glow = 1.15; }
    if (st === "approval") { P.ln = -0.03; P.hp = -0.01; P.eL = 1; P.eR = 1; P.br = 0.3; P.glow = 1.25; }
    if (st === "error") { P.hp = -0.10; P.hy = 0.05; P.hr = -0.05; P.ly = -0.5; P.eL = 0.72; P.eR = 0.72; P.slant = 0.30; P.br = 0.1; P.glow = 0.9; }
    if (st === "banked") { P.hp = -0.13; P.eL = 0.34; P.eR = 0.34; P.ly = -0.4; P.glow = 0.6; P.br = -0.1; }
    if (st === "standby") { P.hp = -0.26; P.hy = 0.04; P.hr = 0.05; P.ly = -0.3; P.eL = 0; P.eR = 0; P.glow = 0.35; P.br = -0.2; }
  }
  /* The panda's own plain pose in each state, which its movements are measured
     from: head up, head tilt (times play), lean, eyes, eyes with play, look x,
     look y, brows, the orb's glow. (critter-pose.js, stateTargets.) */
  const REST = {
    idle: [0, 0, 0, 1, 0, 0, 0, 0, 0.55], listening: [0.06, 0.26, 0.10, 1, 0.12, 0, 0.1, 0.5, 0.55],
    thinking: [-0.34, 0, 0.06, 1, 0, 0, -0.7, 0.25, 0.95], speaking: [0.03, 0, 0.05, 1, 0, 0, 0, 0.3, 0.6],
    approval: [0.04, 0, 0.10, 1, 0.12, 0, 0, 0.45, 0.9], standby: [-0.40, 0.22, 0.06, 1, 0, 0, 0, 0, 0.15],
    error: [-0.08, -0.12, 0, 0.8, 0, 0, -0.3, -0.25, 0.35], banked: [-0.15, 0, 0, 0.35, 0, 0, -0.2, 0, 0.25],
  };

  const LIST = [];
  const add = (id, K) => LIST.push([id, K]);

  /* ------------------------------------------------------------------ *
   * The fifteen. pose(P, st, t, o, sw, still, q): st the state, o how much of
   * the orb there is, sw the slow rhythms' size, q the moves playing now (four
   * numbers each: which, seconds in, how much of it, and how much it may be).
   *   sh, arm, neck: the shoulder, the upper arm and forearm, the neck.
   *   hands: how big its hands are drawn. orbR: its orb.
   *   turn: which of f0..f3 is a turning part, and after how much it looks the
   *   same again (0: not one).  live: "Alive at rest", how much it sways, turns
   *   after its head, drifts (the ones that float), and each hand moves (0: it
   *   holds something fixed to the body); hang: arms hung straight are let bend a
   *   little with it, or the elbow would snap at the end of its reach.  wave: which hand waves goodbye (0: a nod).
   * ------------------------------------------------------------------ */

  add("steward", {
    off: 257, live: [0.8, 0.9, 0, 0.8, 0.8], sh: [0.205, 1.08, 0], arm: [0.255, 0.245], neck: 1.165, hands: 1.2, orbR: 0.054, turn: [0, TAU, 0, 0], chance: 0.45, wave: 1,
    names: ["Checks the hour", "Gives a small bow", "Straightens a cuff"], lens: [4.6, 3.2, 3.4],
    pose(P, st, t, o, sw, still, q) {
      const S = (k, p) => sw * wave(t, k, p || 0), spin = (k) => around(t, k) * (1 - still);
      // With the orb: one hand behind the back, the other open under the watch.
      L3(P, -0.10, 0.74, 0.175); R3(P, 0.07, 0.735, -0.225);
      L3(P, -0.155, 0.715, 0.165, o); R3(P, 0.255, 0.845, -0.260, o); O3(P, 0.255, 0.985, -0.275);
      P.f0 = 0; P.f1 = spin(8); P.f2 = 0.3; P.f3 = 0;
      GL(P, 0.85, -0.35, 0.2, 0, 0, -1, 0.45); GR(P, -1, -0.10, -0.04, 0, 0.1, 1, 0.16); GR(P, -0.50, 0.22, -0.84, 0.10, 0.96, 0.25, 0.30, o);
      if (st === "listening") O3(P, 0.235, 1.00, -0.285);
      if (st === "thinking") { P.f0 = 0.45; P.f1 = spin(57); P.f2 = 1; R3(P, 0.100, 1.120, -0.265, 1 - o); GR(P, -0.45, 0.85, 0.30, -0.15, -0.35, 1, 0.72, 1 - o); L3(P, 0.055, 0.870, -0.200, 1 - o); GL(P, 1, 0.12, 0, 0, 0, 1, 0.25, 1 - o); }
      if (st === "speaking") { const g = 0.5 + 0.5 * S(212); R3(P, 0.27, 0.86 + 0.05 * g, -0.25, 1 - o); GR(P, 0.10, 0.42, -0.90, -0.35, 0.85, 0.30, 0.14, 1 - o); P.Ry += 0.02 * g * o; L3(P, -0.17, 0.72, 0.12, 1 - o); }
      if (st === "approval") { O3(P, 0.16, 0.985, -0.335, o); R3(P, 0.16, 0.845, -0.315, o); P.f0 = 0.22; P.f2 = 1; R3(P, 0.17, 0.84, -0.30, 1 - o); GR(P, -0.25, 0.25, -0.94, -0.05, 0.97, 0.2, 0.08); }
      if (st === "error") { O3(P, 0.23, 0.93, -0.25, o); R3(P, 0.23, 0.79, -0.235, o); }
      if (st === "standby" || st === "banked") { L3(P, -0.055, 0.725, -0.205); R3(P, 0.055, 0.725, -0.215); O3(P, 0, 0.875, -0.235); P.f2 = 0; GL(P, 0.95, -0.28, -0.1, 0, 0.1, 1, 0.30); GR(P, -0.95, -0.28, -0.1, 0, 0.1, 1, 0.30); L3(P, -0.050, 0.745, -0.180); R3(P, 0.045, 0.735, -0.222); GG(P, -0.72, 0.18, -0.60, 0, 0.95, 0.3, 0.32, o); L3(P, -0.060, 0.745, -0.215, o); R3(P, 0.060, 0.745, -0.215, o); }
      const go = (mv, x, w, W) => {
        if (mv === 0) { const k = w; const q = k * o, r = k * (1 - o); P.f0 += (1 - P.f0) * q; P.f1 += 1.2 * q; P.f2 += (1.2 - P.f2) * q; O3(P, 0.24, 1.04, -0.31, q); R3(P, 0.10, 1.00, -0.27, r); GR(P, -0.88, 0.35, -0.1, -0.1, -0.35, 1, 0.85, r); L3(P, -0.13, 0.72, 0.14, r); P.hp -= 0.10 * k; P.hy += 0.16 * k; P.hr *= 1 - k; P.lx += (0.7 - P.lx) * k; P.ly += (-0.8 - P.ly) * k; }
        if (mv === 1) { const k = w; P.ln -= 0.30 * k; P.hp -= 0.16 * k; P.eL *= 1 - 0.5 * k; P.eR *= 1 - 0.5 * k; R3(P, 0.03, 0.93, -0.215, k * (1 - o)); GR(P, -1, 0.15, 0, 0, 0, 1, 0.08, k * (1 - o)); }
        if (mv === 2) { const k = w; R3(P, 0.10, 0.90, -0.265, k * (1 - o)); L3(P, 0.02, 0.87, -0.285, k * (1 - o)); L3(P, 0.12, 0.84, -0.20, k * o); GR(P, -0.75, -0.10, -0.55, 0, -0.15, 1, 0.55, k * (1 - o)); GL(P, 0.85, 0.35, 0.1, -0.1, 0.25, 1, 0.75, k); P.hp -= 0.13 * k; P.ly += (-0.8 - P.ly) * k; }
      };
      for (let i = 0; i < q.length; i += 4) go(q[i], q[i + 1], q[i + 2], q[i + 3]);
    },
  });

  add("archivist", {
    off: 389, live: [0.9, 0.9, 0, 0, 0], sh: [0.185, 1.075, 0], arm: [0.225, 0.225], neck: 1.195, hands: 1.15, orbR: 0.054, turn: [0, 0, 0, 0], chance: 0.45, wave: 0,
    names: ["Opens the record", "Finds the line", "Looks over the glasses"], lens: [5.2, 3.6, 3.4],
    pose(P, st, t, o, sw, still, q) {
      const S = (k, p) => sw * wave(t, k, p || 0), spin = (k) => around(t, k) * (1 - still);
      P.f3 = 1; let open = 0.12, high = 0;
      P.f2 = 0.12;
      if (st === "listening") { open = 0.30; }
      if (st === "thinking") { open = 1; high = 0.5; P.f2 = 1; P.hp = -0.14 + 0.02 * S(98); P.hy = 0.04 * S(114); P.hr = 0; P.lx = 0.7 * S(179); P.ly = -0.75; }
      if (st === "speaking") { open = 0.62; P.f2 = 0.5; }
      if (st === "approval") { open = 0.85; high = 0.7; P.f2 = 0.9; }
      if (st === "error") { open = 0.4; high = -0.6; }
      if (st === "standby" || st === "banked") { open = 0; high = -0.7; P.f2 = 0; }
      const go = (mv, x, w, W) => {
        if (mv === 0) { const k = w; open += (1 - open) * k; high += (1 - high) * k; P.f2 += (1.5 - P.f2) * k; P.hp -= 0.12 * k; P.ly += (-0.7 - P.ly) * k; P.lx += (0.8 * S(261) - P.lx) * k; P.hy *= 1 - k; }
        if (mv === 1) { const k = w; open += (0.8 - open) * k; P.f2 += (1.2 - P.f2) * k; P.hp -= 0.10 * k; P.hy += 0.12 * k; P.br += 0.6 * k; P.ly += (-0.7 - P.ly) * k; }
        if (mv === 2) { const k = w; P.hp -= 0.15 * k; P.ly += (1 - P.ly) * k; P.lx *= 1 - k; P.br += (1 - P.br) * k; P.hy *= 1 - k; P.ln -= 0.03 * k; }
      };
      for (let i = 0; i < q.length; i += 4) go(q[i], q[i + 1], q[i + 2], q[i + 3]);
      P.f0 = open; P.f1 = high;
      // The palms lie along the covers, fingers round toward the spine, thumbs up.
      const a = 0.08 + 1.16 * open, sa = Math.sin(a), ca = Math.cos(a), cx = sa * 0.150 + ca * 0.056, cz = -0.345 + ca * 0.150 - sa * 0.056, y = 0.800 + 0.10 * high;
      L3(P, -cx, y, cz); R3(P, cx, y, cz); GG(P, -sa, 0.16, -ca, -ca, 0, sa, 0.14);
      O3(P, 0, 1.055 + 0.09 * high + 0.008 * S(196), -0.315);
      if (st === "standby") O3(P, 0, 0.99, -0.30);
    },
    worn(P, it) { P.f3 = isHat(it) ? 0 : it === "glasses" ? 2 : 1; },
  });

  add("navigator", {
    off: 577, live: [1, 1, 0, 1.1, 1], sh: [0.195, 1.06, 0], arm: [0.255, 0.245], neck: 1.165, hands: 1.25, orbR: 0.054, turn: [0, TAU, TAU, 0], chance: 0.45, wave: 1,
    names: ["Charts the whole sky", "Watches the horizon", "Turns the rings"], lens: [6, 4.2, 3.4],
    pose(P, st, t, o, sw, still, q) {
      const S = (k, p) => sw * wave(t, k, p || 0), spin = (k) => around(t, k) * (1 - still);
      L3(P, -0.200, 0.690, -0.120); R3(P, 0.265, 0.885, -0.265); O3(P, 0.265, 1.015 + 0.008 * S(179), -0.280);
      P.f0 = 0; P.f1 = spin(57); P.f2 = -spin(44); P.f3 = 0.10; GR(P, -0.50, 0.22, -0.84, 0.10, 0.96, 0.25, 0.30); GL(P, 0.78, -0.22, -0.58, 0.62, 0, 0.78, 0.30); L3(P, -0.205, 0.715, -0.095);
      if (st === "listening") { P.f3 = 0.3; O3(P, 0.235, 1.03, -0.300); }
      if (st === "thinking") { P.f1 = spin(196); P.f2 = -spin(155); P.f3 = 1; P.hy = 0.20; P.hp = -0.03; P.lx = 0.8; P.ly = -0.3 + 0.2 * S(98); O3(P, 0.255, 1.06, -0.300); R3(P, 0.255, 0.925, -0.285); }
      if (st === "speaking") { P.Ry += 0.03 * S(212); P.oy += 0.03 * S(212); L3(P, -0.225, 0.80 + 0.05 * S(179, 1), -0.235); GL(P, -0.12, 0.40, -0.90, 0.35, 0.85, 0.30, 0.14); P.f3 = 0.4; }
      if (st === "approval") { O3(P, 0.13, 1.00, -0.370); R3(P, 0.14, 0.865, -0.340); P.f3 = 0.6; }
      if (st === "error") { O3(P, 0.245, 0.95, -0.255); R3(P, 0.245, 0.82, -0.245); }
      if (st === "standby" || st === "banked") { O3(P, 0, 0.885, -0.300); R3(P, 0.060, 0.745, -0.265); L3(P, -0.060, 0.745, -0.255); P.f1 = spin(10); P.f2 = 0.8; P.f3 = 0; GG(P, -0.72, 0.18, -0.60, 0, 0.95, 0.3, 0.32); }
      const go = (mv, x, w, W) => {
        if (mv === 0) { const k = w; P.f0 = k; P.f1 += 2.6 * k; P.f2 -= 2.2 * k; P.f3 += (1.3 - P.f3) * k; P.hp += 0.13 * k; P.ly += (0.9 - P.ly) * k; R3(P, 0.330, 1.120, -0.230, k); GR(P, 0.05, 0.62, -0.75, -0.2, 0.72, 0.62, 0.08, k); O3(P, 0.330, 1.27, -0.250, k * 0.9); P.br += 0.4 * k; }
        if (mv === 1) { const k = w; P.hy += (0.55 - P.hy) * k; P.lx += (0.8 - P.lx) * k; P.ly *= 1 - k; P.eL -= 0.28 * k; P.eR -= 0.28 * k; L3(P, -0.105, 1.500, -0.265, k); GL(P, 0.96, 0.06, -0.22, 0.05, -0.95, 0.30, 0.04, k); P.yaw += 0.12 * k; }
        if (mv === 2) { const k = w; P.f1 += 5 * k; P.f2 -= 4 * k; P.hy += 0.16 * k; P.ly -= 0.4 * k; P.f3 += 0.6 * k; }
      };
      for (let i = 0; i < q.length; i += 4) go(q[i], q[i + 1], q[i + 2], q[i + 3]);
    },
  });

  add("oracle", {
    off: 811, hang: 0.05, live: [0.7, 0.6, 0, 0.8, 0.8], sh: [0.330, 1.05, 0], arm: [0.255, 0.245], neck: 1.150, hands: 1.95, orbR: 0.054, turn: [TAU, TAU, 0, 0], chance: 0.45, wave: 1,
    names: ["Turns its stones", "Weighs two answers", "Settles its weight"], lens: [6, 4.6, 2.8],
    pose(P, st, t, o, sw, still, q) {
      const S = (k, p) => sw * wave(t, k, p || 0), spin = (k) => around(t, k) * (1 - still);
      L3(P, -0.385, 0.570, -0.050); R3(P, 0.385, 0.570, -0.050); O3(P, 0, 0.965 + 0.045 * P.f2, -0.180);
      GG(P, -0.05, -1, -0.12, -1, 0, 0, 0.62);
      P.f0 = 0.03 * S(34); P.f1 = 0.03 * S(28, 2); P.f2 = 0.05 + 0.03 * S(130); P.f3 = 0.16 + 0.08 * S(130);
      if (st === "listening") { P.f2 = 0.12; P.f3 = 0.5; P.hr = 0.07; }
      if (st === "thinking") { P.f0 = 0.34 * S(90); P.f1 = -0.38 * S(90, 0.5); P.f2 = 0.42; P.f3 = 1; P.hp = 0; P.hy = 0; P.hr = 0; }
      if (st === "speaking") { P.f3 = 0.6; const g = S(179); R3(P, 0.370, 0.74 + 0.05 * g, -0.210); GR(P, -0.1, 0.35, -0.93, -0.25, 0.9, 0.2, 0.25); }
      if (st === "approval") { P.f3 = 0.9; P.f2 = 0.06; P.f0 = 0; P.f1 = 0; L3(P, -0.290, 0.75, -0.260); R3(P, 0.290, 0.75, -0.260); GG(P, -0.25, 0.30, -0.92, 0, 0.95, 0.3, 0.15); }
      if (st === "error") { P.f0 = 0.14; P.f1 = -0.10; P.f3 = 0.3; }
      if (st === "banked") { P.f3 = 0.08; }
      if (st === "standby") { P.f2 = 0; P.f3 = 0.02; P.f0 = 0; P.f1 = 0; P.hp = -0.16; }
      const go = (mv, x, w, W) => {
        if (mv === 0) { const k = w; P.f2 += (1 - P.f2) * k; P.f0 += -P.f0 * k + fullTurn(x, 0.7, 4.0, 6, W); P.f1 += -P.f1 * k - fullTurn(x, 1.3, 4.0, 6, W); P.f3 += (1.2 - P.f3) * k; P.hy *= 1 - k; P.hr *= 1 - k; }
        if (mv === 1) { const k = w, q = Math.sin(x * 2.1); L3(P, -0.370, 0.80 + 0.07 * q, -0.265, k); R3(P, 0.370, 0.80 - 0.07 * q, -0.265, k); GG(P, -0.15, 0.25, -0.95, 0, 0.97, 0.2, 0.12, k); P.lx += (-0.9 * q - P.lx) * k; P.hr += 0.05 * q * k; }
        if (mv === 2) { const k = w; P.y -= 0.012 * k; P.f2 += (0.02 - P.f2) * k; P.hp -= 0.05 * k; }
      };
      for (let i = 0; i < q.length; i += 4) go(q[i], q[i + 1], q[i + 2], q[i + 3]);
      P.oy = 0.965 + 0.045 * P.f2;
    },
  });

  add("prism", {
    off: 1033, float: 1, live: [0.8, 1.4, 1, 1.5, 1.5], sh: [0.235, 1.09, 0], arm: [0.250, 0.270], neck: 1.170, hands: 1, orbR: 0.054, turn: [0, TAU / 11, 0, 0], chance: 0.45, wave: 1,
    names: ["Unfolds its ring", "Sends light through", "Lines up its facets"], lens: [5.4, 4, 3.4],
    pose(P, st, t, o, sw, still, q) {
      const S = (k, p) => sw * wave(t, k, p || 0), spin = (k) => around(t, k) * (1 - still);
      P.y += 0.045 + 0.014 * S(147); P.f0 = 0.04; P.f1 = spin(11); P.f2 = 0.25; P.f3 = 0;
      L3(P, -0.300, 0.660, -0.120); R3(P, 0.300, 0.660, -0.120);
      L3(P, -0.165, 0.800, -0.290, o); R3(P, 0.165, 0.800, -0.290, o); O3(P, 0, 0.865 + 0.010 * S(212), -0.330);
      GG(P, -0.15, -0.95, -0.25, -1, 0, 0, 0.25); GG(P, -0.62, 0.30, -0.72, -0.35, 0.80, 0.45, 0.30, o);
      if (st === "listening") { P.f0 = 0.30; P.f2 = 0.5; }
      if (st === "thinking") { GG(P, -0.35, 0.92, -0.1, -0.9, -0.3, 0.2, 0.30); P.f0 = 0.62; P.f1 = spin(90); P.f2 = 1.1; P.hp = 0.06; P.ly = 0.5; L3(P, -0.125, 0.92, -0.290); R3(P, 0.125, 0.92, -0.290); O3(P, 0, 1.00, -0.345); }
      if (st === "speaking") { P.f0 = 0.22; P.f2 = 0.6; R3(P, 0.290, 0.86 + 0.05 * S(196), -0.260, 1 - 0.6 * o); }
      if (st === "approval") { P.f0 = 0.35; P.f1 = 0; P.f2 = 0.8; L3(P, -0.200, 0.86, -0.290); R3(P, 0.200, 0.86, -0.290); GG(P, -0.45, 0.35, -0.82, -0.1, 0.92, 0.3, 0.15); O3(P, 0, 0.93, -0.365); }
      if (st === "error") { P.f0 = 0; P.f2 = 0.3; P.f1 = 0.12; }
      if (st === "banked" || st === "standby") { P.f0 = -0.25; P.f1 = 0; P.f2 = 0.05; P.y -= 0.035; L3(P, -0.120, 0.72, -0.200); R3(P, 0.120, 0.72, -0.200); O3(P, 0, 0.80, -0.270); }
      const go = (mv, x, w, W) => {
        if (mv === 0) { const k = w; P.f0 += (1.15 - P.f0) * k; P.f1 += 6 / 11 * fullTurn(x, 0, 5.2, 5.4, W); P.f2 += (1.5 - P.f2) * k; P.f3 += k; L3(P, -0.430, 0.93, -0.160, k); R3(P, 0.430, 0.93, -0.160, k); GG(P, 0.55, 0.80, -0.2, 0, 0.3, -0.95, 0.02, k); P.hp += 0.07 * k; P.y += 0.03 * k; }
        if (mv === 1) { const k = w; P.f2 += (2.4 - P.f2) * k; P.yaw += 0.5 * Math.sin(x * 1.6) * k; P.f0 += 0.25 * k; }
        if (mv === 2) { const k = w; P.hr += 0.22 * W * (bump(x / 1.7) - bump((x - 1.7) / 1.7)); P.f1 += 0.57 * k; P.f0 -= 0.1 * k; }
      };
      for (let i = 0; i < q.length; i += 4) go(q[i], q[i + 1], q[i + 2], q[i + 3]);
    },
  });

  add("knight", {
    off: 1633, both: 1, live: [0.6, 0.6, 0, 0.5, 0.5], sh: [0.265, 1.06, -0.01], arm: [0.260, 0.250], neck: 1.180, hands: 1.3, orbR: 0.054, turn: [0, 0, 0, 0], chance: 0.45, wave: 0,
    names: ["Raises the shield", "Salutes", "Checks the hall"], lens: [4.4, 3.4, 4.6],
    pose(P, st, t, o, sw, still, q) {
      const S = (k, p) => sw * wave(t, k, p || 0), spin = (k) => around(t, k) * (1 - still);
      let up = 0; P.f3 = 1;
      P.slant -= 0.02; P.eL *= 0.9; P.eR *= 0.9;
      if (st === "listening") up = 0.05;
      if (st === "thinking") up = 0.03;
      if (st === "speaking") up = 0.04 + 0.02 * S(212);
      if (st === "approval") up = 0.10;
      if (st === "standby" || st === "banked") P.ln -= 0.02;
      for (let i = 0; i < q.length; i += 4) if (q[i] === 0) { const w = q[i + 2]; up += (0.92 - up) * w; P.eL += 0.3 * w; P.eR += 0.3 * w; P.glow += 0.4 * w; }
      P.f0 = up; P.f1 = 0;
      const y = 0.370 + 0.40 * up + 0.05, z = -0.330 - 0.05 * up;
      L3(P, -0.080, y + 0.418, z + 0.022); R3(P, 0.075, y + 0.426, z + 0.012); GG(P, -0.92, -0.16, -0.36, -0.12, -0.96, 0.22, 0.30);
      if (up > 0.2) { const k = clamp((up - 0.2) / 0.4, 0, 1); GG(P, -0.35, 0.90, -0.2, -0.2, 0, -0.98, 0.85, k); L3(P, -0.120, y + 0.06, z + 0.115, k); R3(P, 0.120, y + 0.12, z + 0.115, k); }
      if (st === "speaking") { R3(P, 0.260, 0.83 + 0.06 * S(196), -0.330, 0.9); GR(P, 0.05, 0.45, -0.89, -0.3, 0.85, 0.4, 0.16); }
      const go = (mv, x, w, W) => {
        if (mv === 1) { const k = w; R3(P, 0.205, 1.420, -0.190, k); GR(P, -0.80, 0.58, -0.05, -0.40, -0.55, 0.72, 0.04, k); P.hp += 0.05 * k; }
        if (mv === 2) { const k = w; P.hy += (0.50 * Math.sin(x * 1.7) - P.hy) * k; P.lx += (0.8 * Math.sin(x * 1.7 + 0.35) - P.lx) * k; }
      };
      for (let i = 0; i < q.length; i += 4) go(q[i], q[i + 1], q[i + 2], q[i + 3]);
      O3(P, 0, y + 0.100, z - 0.045);
    },
    worn(P, it) { P.f3 = isHat(it) && it !== "crown" ? 0 : 1; },
  });

  add("breakwater", {
    off: 1501, live: [1, 0.9, 0, 1, 1], sh: [0.300, 1.150, 0], arm: [0.275, 0.265], neck: 1.245, hands: 1.34, orbR: 0.054, turn: [0, 0, 0, 0], chance: 0.45, wave: 1,
    names: ["Draws an arc", "Grounds the bolt", "Braces for it"], lens: [4.6, 3.4, 3.6],
    pose(P, st, t, o, sw, still, q) {
      const S = (k, p) => sw * wave(t, k, p || 0), spin = (k) => around(t, k) * (1 - still);
      // Feet planted, fists low and a little out.
      L3(P, -0.355, 0.745, -0.090); R3(P, 0.355, 0.745, -0.090); GG(P, -0.12, -0.96, -0.22, -0.95, 0, -0.25, 0.82);
      P.f0 = 0.45 + 0.15 * S(277); P.f1 = 0; P.f2 = 0.25 + 0.1 * S(147); P.slant -= 0.05; P.eL *= 0.95; P.eR *= 0.95; P.hp += 0.02;
      L3(P, -0.185, 0.930, -0.305, o); R3(P, 0.185, 0.930, -0.305, o); GG(P, -0.30, 0.45, -0.84, -0.80, 0.45, 0.30, 0.42, o); O3(P, 0, 0.985 + 0.010 * S(244), -0.330);
      if (st === "listening") { P.f0 = 0.7; P.f2 = 0.7; P.ln -= 0.01; }
      if (st === "thinking") { P.f0 = 1; P.f2 = 0.8; R3(P, 0.085, 1.200, -0.280, 1 - o); GR(P, -0.45, 0.84, -0.1, -0.15, -0.3, 0.94, 0.70, 1 - o); L3(P, 0.050, 0.985, -0.265, 1 - o); GL(P, 0.97, 0.10, 0, 0, 0, 1, 0.45, 1 - o); }
      if (st === "speaking") { const g = S(196); P.f0 = 0.8; R3(P, 0.330, 0.950 + 0.05 * g, -0.290, 1 - o); GR(P, 0.05, 0.50, -0.86, -0.35, 0.80, 0.48, 0.16, 1 - o); P.oy += 0.02 * g; }
      if (st === "approval") { P.f0 = 1; P.f2 = 1; P.f1 = 0.8 * (1 - o); L3(P, -0.200, 1.000, -0.355); R3(P, 0.200, 1.000, -0.355); GG(P, -0.20, 0.40, -0.89, -0.55, 0.78, 0.30, 0.25); O3(P, 0, 1.060, -0.400); }
      if (st === "error") { P.f0 = 0.15; P.f2 = 0.05; }
      if (st === "standby" || st === "banked") { P.f0 = 0.06; P.f2 = 0.03; L3(P, -0.055, 0.800, -0.215); R3(P, 0.060, 0.785, -0.245); GL(P, 0.95, -0.25, -0.1, 0, 0.1, 1, 0.32); GR(P, -0.95, -0.25, -0.1, 0, 0.1, 1, 0.32); O3(P, 0, 0.985, -0.275); }
      const go = (mv, x, w, W) => {
        if (mv === 0) { const k = w, q = 0.5 + 0.5 * Math.sin(x * 1.9 - 1.2); P.f1 += (1 - P.f1) * k; P.f0 += (1.4 - P.f0) * k; P.f2 += (1.2 - P.f2) * k; const hx = 0.135 + 0.165 * q, y = 1.045 + 0.06 * q; L3(P, -hx, y, -0.330, k); R3(P, hx, y, -0.330, k); GG(P, -0.10, 0.55, -0.83, -0.98, 0, 0.15, 0.30, k); P.ly += (-0.4 - P.ly) * k; P.hp -= 0.07 * k; P.hy *= 1 - k; O3(P, 0, y + 0.02, -0.350, k); }
        if (mv === 1) { const up = W * ease(x / 0.8) * (1 - ease((x - 1.0) / 0.36)), hit = W * ease((x - 1.04) / 0.36) * (1 - ease((x - 1.5) / 1.5)); R3(P, 0.330, 1.640, -0.130, up); GR(P, 0, 1, 0, -0.3, 0, -0.95, 0.95, up); R3(P, 0.240, 0.640, -0.260, hit); GR(P, -0.05, -1, -0.1, -1, 0, 0, 0.95, hit); P.f2 += 1.4 * up; P.f0 += 1.3 * hit; P.y -= 0.012 * W * bump((x - 1.05) / 0.4); P.ln += 0.07 * up - 0.08 * hit; P.hp -= 0.12 * hit; O3(P, 0.330, 1.800, -0.130, up); }
        if (mv === 2) { const k = w; L3(P, -0.050, 1.105, -0.310, k); R3(P, 0.070, 1.030, -0.330, k); GG(P, -0.55, 0.82, 0, 0, 0, 1, 0.95, k); P.ln -= 0.07 * k; P.hp -= 0.08 * k; P.f0 += (1.5 - P.f0) * k * (0.6 + 0.4 * Math.sin(x * 17)); P.eL -= 0.2 * k; P.eR -= 0.2 * k; O3(P, 0, 1.290, -0.370, k); }
      };
      for (let i = 0; i < q.length; i += 4) go(q[i], q[i + 1], q[i + 2], q[i + 3]);
    },
  });

  add("keystone", {
    off: 1753, live: [0.9, 0.8, 0, 1, 1], sh: [0.270, 1.140, 0], arm: [0.270, 0.265], neck: 1.245, hands: 1.3, orbR: 0.054, turn: [TAU, 0, 0, 0], chance: 0.45, wave: 1,
    names: ["Lifts the stones", "Turns down into up", "Lets them fall"], lens: [4.8, 4.2, 3.4],
    pose(P, st, t, o, sw, still, q) {
      const S = (k, p) => sw * wave(t, k, p || 0), spin = (k) => around(t, k) * (1 - still);
      P.f3 = 1; P.f0 = spin(57); P.f1 = 0.10 + 0.05 * S(130); P.f2 = 0.015 * S(212); P.slant -= 0.13; P.br -= 0.15; P.eL *= 0.86; P.eR *= 0.86;
      L3(P, -0.350, 0.720, -0.100); R3(P, 0.350, 0.720, -0.100); GG(P, -0.10, -0.97, -0.20, -1, 0, -0.10, 0.86);
      R3(P, 0.300, 0.930, -0.285, o); GR(P, -0.50, 0.22, -0.84, 0.10, 0.96, 0.25, 0.30, o); O3(P, 0.300, 1.080 + 0.012 * S(196), -0.305);
      if (st === "listening") { P.f1 = 0.25; P.hy += 0.05; }
      if (st === "thinking") { P.f0 = spin(130); P.f1 = 0.55; L3(P, -0.075, 1.215, -0.275); GL(P, 0.48, 0.82, -0.1, 0.12, -0.3, 0.94, 0.66); }
      if (st === "speaking") { const g = S(171); P.f1 = 0.3; L3(P, -0.315, 0.950 + 0.05 * g, -0.285); GL(P, -0.05, 0.45, -0.89, 0.32, 0.84, 0.44, 0.16); }
      if (st === "approval") { P.f1 = 0.5; L3(P, -0.225, 0.960, -0.345); R3(P, 0.225, 0.960, -0.345); GG(P, -0.20, 0.28, -0.94, 0, 0.96, 0.28, 0.14); O3(P, 0, 1.040, -0.400); P.f2 = 0.30; }
      if (st === "error") { P.f1 = 0; P.f0 = spin(16); }
      if (st === "standby" || st === "banked") { P.f0 = spin(13); P.f1 = -0.05; L3(P, -0.200, 0.770, -0.190); R3(P, 0.200, 0.770, -0.190); GG(P, -0.80, -0.35, -0.45, -0.45, 0, 0.89, 0.35); O3(P, 0, 0.985, -0.290); }
      const go = (mv, x, w, W) => {
        if (mv === 0) { const k = w; L3(P, -0.400, 1.180, -0.220, k); R3(P, 0.400, 1.180, -0.220, k); GG(P, 0.10, 0.55, -0.83, -0.10, 0.83, 0.55, 0.22, k); P.f1 += (1.3 - P.f1) * k; P.f0 += fullTurn(x, 0, 4.6, 4.8, W); P.f2 += 0.55 * k; P.hp += 0.06 * k; P.ly += (0.5 - P.ly) * k; O3(P, 0.400, 1.340, -0.250, k); }
        if (mv === 1) { const k = w; P.f2 += k; L3(P, -0.150, 1.010, -0.330, k); GL(P, 0.55, 0.25, -0.80, 0.1, 0.95, 0.3, 0.15, k); P.hp -= 0.15 * k; P.ly += (-0.7 - P.ly) * k; P.hy *= 1 - k; P.br += 0.5 * k; }
        if (mv === 2) { const up = W * ease(x / 0.9) * (1 - ease((x - 1.1) / 0.24)), dn = W * ease((x - 1.1) / 0.24) * (1 - ease((x - 1.6) / 1.5)); L3(P, -0.330, 1.100, -0.260, up); R3(P, 0.330, 1.100, -0.260, up); GG(P, -0.05, 0.45, -0.89, 0, 0.89, 0.45, 0.30, up); L3(P, -0.340, 0.640, -0.200, dn); R3(P, 0.340, 0.640, -0.200, dn); GG(P, -0.05, -0.30, -0.95, 0, -0.95, 0.30, 0.04, dn); P.f1 += 0.9 * up - 0.25 * dn; P.y -= 0.012 * W * bump((x - 1.1) / 0.35); P.hp -= 0.08 * dn; O3(P, 0.340, 0.790, -0.220, dn); }
      };
      for (let i = 0; i < q.length; i += 4) go(q[i], q[i + 1], q[i + 2], q[i + 3]);
    },
    worn(P, it) { P.f3 = isHat(it) ? 0 : 1; },
  });

  add("diver", {
    off: 1999, live: [1.2, 1, 1, 1.4, 1.1], sh: [0.235, 1.04, 0], arm: [0.265, 0.255], neck: 1.170, hands: 1.45, orbR: 0.042, turn: [0, 1, 0, 0], chance: 0.45, wave: -1,
    names: ["Raises the lantern", "Taps the glass", "Lets go some air"], lens: [4.4, 3.2, 3.4],
    pose(P, st, t, o, sw, still, q) {
      const S = (k, p) => sw * wave(t, k, p || 0), spin = (k) => around(t, k) * (1 - still);
      const g0 = S(179);
      L3(P, -0.265, 0.755, -0.120); GL(P, 0.72, -0.35, -0.55, 0.62, 0, 0.78, 0.45);
      R3(P, 0.315, 0.840, -0.215); GR(P, -0.15, -0.30, -0.94, 0, -1, 0.25, 0.92);
      P.f0 = 0.22 * g0; P.f1 = spin(225) / TAU; P.f2 = 0.35 + 0.65 * o; P.rl += 0.012 * S(114); P.y += 0.010 * S(114);
      if (st === "listening") { P.f2 = 0.8; P.ln -= 0.02; }
      if (st === "thinking") { P.f1 = spin(427) / TAU; L3(P, -0.085, 1.135, -0.330); GL(P, 0.55, 0.78, -0.1, 0.1, -0.35, 0.95, 0.65); P.f2 = 0.7; }
      if (st === "speaking") { const g = S(212); L3(P, -0.300, 0.860 + 0.05 * g, -0.255); GL(P, -0.05, 0.40, -0.91, 0.35, 0.85, 0.30, 0.20); P.f0 = 0.35 * g0; }
      if (st === "approval") { R3(P, 0.215, 1.020, -0.355); P.f0 = 0.08 * g0; P.f2 = 1.2; L3(P, -0.205, 0.860, -0.310); GL(P, -0.15, 0.30, -0.94, 0, 0.96, 0.3, 0.15); }
      if (st === "error") { R3(P, 0.325, 0.765, -0.170); P.f2 = 0.15; P.f0 = 0.1 * g0; }
      if (st === "standby" || st === "banked") { R3(P, 0.300, 0.740, -0.200); L3(P, -0.265, 0.700, -0.130); P.f0 = 0.06 * S(98); P.f2 = 0.10; P.f1 = spin(100) / TAU; }
      const go = (mv, x, w, W) => {
        if (mv === 0) { const k = w; R3(P, 0.330, 1.310, -0.300, k); P.f0 += 0.5 * Math.sin(x * 3.1) * k; P.f2 += (1.7 - P.f2) * k; P.hy += (0.30 - P.hy) * k; P.hp += 0.07 * k; P.lx += (0.8 - P.lx) * k; }
        if (mv === 1) { const k = w, q = bump((x - 0.8) / 0.35) + bump((x - 1.25) / 0.35) + bump((x - 1.7) / 0.35); L3(P, -0.110, 1.430 - 0.01 * q, -0.375 + 0.045 * q, k); GL(P, 0.42, 0.78, 0.10, 0.05, -0.10, 1, 0.62, k); P.hp += 0.012 * q * k; P.lx *= 1 - k; P.br += 0.5 * k; P.eL += 0.15 * k; P.eR += 0.15 * k; }
        if (mv === 2) { const k = w; P.f1 += 2 * fullTurn(x, 0, 3.2, 3.4, W) / TAU; P.hp += 0.12 * k; P.ly += (0.9 - P.ly) * k; P.lx += (0.6 - P.lx) * k; P.y += 0.03 * k; }
      };
      for (let i = 0; i < q.length; i += 4) go(q[i], q[i + 1], q[i + 2], q[i + 3]);
      O3(P, P.Rx + 0.12 * P.f0, P.Ry - 0.165, P.Rz);
    },
  });

  add("whiz", {
    off: 2569, both: 1, live: [1.2, 1.3, 0, 0.8, 0.8], sh: [0.175, 1.05, 0], arm: [0.235, 0.230], neck: 1.170, hands: 1.2, orbR: 0.044, turn: [0, 0, 0, 0], chance: 0.7, wave: 0,
    names: ["Scans the room", "Has an idea", "Gives it a tap"], lens: [5, 3.2, 3],
    pose(P, st, t, o, sw, still, q) {
      const S = (k, p) => sw * wave(t, k, p || 0), spin = (k) => around(t, k) * (1 - still);
      P.f3 = 1; let y = 0.830, z = -0.275, out = 0.3, dx = 0, tap = 0;
      P.f1 = 0; P.f2 = 0.75; P.hp -= 0.03; P.ly = -0.2;
      if (st === "listening") { out = 1; P.f2 = 1; P.ly = 0; P.hp += 0.03; }
      if (st === "thinking") { y = 0.900; z = -0.300; P.f2 = 1.2; P.hp = -0.12; P.lx = 0.7 * S(244); P.ly = -0.7; P.br = -0.1; }
      if (st === "speaking") { y += 0.035 * S(342); dx = 0.035 * S(171); P.ly = 0; P.hp += 0.02; P.br += 0.3; out = 0.6; }
      if (st === "approval") { y = 0.930; z = -0.330; out = 0.7; P.f2 = 1.1; P.ly = 0; }
      if (st === "error") { y = 0.770; out = 0; P.f2 = 0.12; }
      if (st === "standby" || st === "banked") { y = 0.730; z = -0.225; out = 0; P.f2 = 0.06; }
      const go = (mv, x, w, W) => {
        if (mv === 0) { const k = w, q = Math.sin(x * 1.75); out += (1 - out) * k; y += 0.13 * k; z -= 0.03 * k; P.yaw += 0.30 * q * k; P.hy += 0.25 * q * k; P.f2 += (1.5 - P.f2) * k; P.lx += (0.8 * q - P.lx) * k; P.eL += 0.15 * k; P.eR += 0.15 * k; }
        if (mv === 1) { const k = w; out += (1.3 - out) * k; y += 0.10 * k; P.y += W * (0.055 * bump((x - 0.55) / 0.5) + 0.035 * bump((x - 1.1) / 0.4)); P.br += (1.1 - P.br) * k; P.eL += 0.25 * k; P.eR += 0.25 * k; P.wide += 0.6 * k; P.f2 += (1.6 - P.f2) * k; P.hp += 0.10 * k; P.ly += (0.5 - P.ly) * k; }
        if (mv === 2) { const k = w; tap = W * (bump((x - 0.8) / 0.3) + bump((x - 1.2) / 0.3) + bump((x - 1.6) / 0.3)); y += 0.02 * k - 0.012 * tap; P.f2 *= 1 - 0.8 * k * (1 - ease((x - 1.65) / 0.2)) * (0.65 + 0.35 * Math.sin(x * 13)); P.hp -= 0.08 * k; P.ly += (-0.8 - P.ly) * k; P.br -= 0.2 * k; }
      };
      for (let i = 0; i < q.length; i += 4) go(q[i], q[i + 1], q[i + 2], q[i + 3]);
      P.f0 = out;
      // Both hands keep the sides of the box, so it goes where they go.
      L3(P, dx - 0.150, y, z); R3(P, dx + 0.150, y, z); GG(P, -0.10, 0.42, -0.90, -1, 0.05, 0.05, 0.30);
      if (tap > 0) GR(P, -0.10, 0.42, -0.90, -1, 0.05, 0.05, 0.30 + 0.5 * tap);
      const a = 0.120 + 0.110 * out; O3(P, dx + 0.085, y + 0.020 + 0.90 * (a + 0.035), z - 0.030 + 0.43 * (a + 0.035));
    },
    worn(P, it) { P.f3 = isHat(it) ? 0 : it === "phones" ? 0.45 : it === "leafcrown" ? 0.2 : 1; P.f1 = it === "glasses" ? 1 : 0; },
  });

  add("moonherald", {
    off: 2503, both: 1, float: 1, live: [0.8, 1.2, 1, 0.8, 0.8], sh: [0.165, 1.08, 0], arm: [0.240, 0.235], neck: 1.180, hands: 1.1, orbR: 0.040, turn: [1, TAU, 0, 0], chance: 0.45, wave: 1,
    names: ["Goes through its phases", "Lights its robe", "Turns the crescent"], lens: [6.4, 4.4, 3.6],
    pose(P, st, t, o, sw, still, q) {
      const S = (k, p) => sw * wave(t, k, p || 0), spin = (k) => around(t, k) * (1 - still);
      P.y += 0.055 + 0.016 * S(130); P.f0 = 0; P.f1 = 0.30 + 0.05 * S(81); P.f2 = 0.45 + 0.12 * S(147); P.f3 = 1;
      L3(P, -0.055, 0.835, -0.225); R3(P, 0.060, 0.820, -0.250); GL(P, 0.95, -0.18, -0.1, 0, 0.15, 1, 0.22); GR(P, -0.95, -0.18, -0.1, 0, 0.15, 1, 0.22);
      L3(P, -0.200, 0.790, -0.200, o); GL(P, 0.35, -0.80, -0.45, 0.9, 0.1, 0.3, 0.25, o); R3(P, 0.250, 0.930, -0.285, o); GR(P, -0.50, 0.22, -0.84, 0.10, 0.96, 0.25, 0.30, o); O3(P, 0.250, 1.075 + 0.014 * S(212), -0.305);
      if (st === "listening") { P.f1 = 0.05; P.f2 = 0.8; }
      if (st === "thinking") { P.f0 = 0.20 + 0.05 * S(98); P.f1 = 0.30 + 0.5 * S(57); P.f2 = 1; R3(P, 0.095, 1.140, -0.290, 1 - o); GR(P, -0.40, 0.88, -0.1, -0.2, -0.3, 0.93, 0.55, 1 - o); O3(P, 0.250 + 0.05 * S(179, 1.5708), 1.12, -0.305 + 0.05 * S(179)); }
      if (st === "speaking") { const g = S(196); L3(P, -0.265, 0.900 + 0.05 * g, -0.255); GL(P, -0.15, 0.45, -0.88, 0.3, 0.85, 0.4, 0.12); R3(P, 0.265, 0.900 - 0.05 * g, -0.255, 1 - o); GR(P, 0.15, 0.45, -0.88, -0.3, 0.85, 0.4, 0.12, 1 - o); P.f2 = 0.8; }
      if (st === "approval") { L3(P, -0.185, 0.910, -0.320); R3(P, 0.185, 0.910, -0.320); GG(P, -0.35, 0.25, -0.90, 0, 0.96, 0.28, 0.15); O3(P, 0, 1.010, -0.395); P.f1 = 0; P.f2 = 1; }
      if (st === "error") { P.f0 = 0.10; P.f1 = 0.75; P.f2 = 0.15; }
      if (st === "banked" || st === "standby") { P.f0 = 0.14; P.f1 = 0.9; P.f2 = 0.10; P.y -= 0.030; L3(P, -0.055, 0.790, -0.215); R3(P, 0.060, 0.775, -0.240); GL(P, 0.95, -0.18, -0.1, 0, 0.15, 1, 0.22); GR(P, -0.95, -0.18, -0.1, 0, 0.15, 1, 0.22); O3(P, 0, 0.960, -0.300); }
      const go = (mv, x, w, W) => {
        if (mv === 0) { const k = w; P.f0 += -P.f0 * k + fullTurn(x, 0.4, 5.4, 6.4, W) / TAU; P.hy *= 1 - k; P.f2 += (1 - P.f2) * k; P.lx *= 1 - k; }
        if (mv === 1) { const k = w; L3(P, -0.440, 0.960, -0.110, k); R3(P, 0.440, 0.960, -0.110, k); GG(P, 0.80, 0.45, -0.35, 0, 0.5, -0.86, 0.05, k); P.f2 += (2 - P.f2) * k; P.hp += 0.08 * k; P.y += 0.05 * k; O3(P, 0.480, 1.130, -0.150, k); }
        if (mv === 2) { P.f1 += fullTurn(x, 0, 3.4, 3.6, W); P.ly += (0.8 - P.ly) * w; }
      };
      for (let i = 0; i < q.length; i += 4) go(q[i], q[i + 1], q[i + 2], q[i + 3]);
    },
    worn(P, it) { if (isHat(it)) P.f3 *= 1.06; },
  });

  add("rainmaker", {
    off: 2741, orbL: 1, live: [1.2, 1.2, 0, 1.3, 0.8], sh: [0.150, 1.04, 0], arm: [0.230, 0.225], neck: 1.060, hands: 1.15, orbR: 0.054, turn: [0, 0, 0, 0], chance: 0.7, wave: -1,
    names: ["Opens the umbrella", "Has a small storm", "Clears right up"], lens: [5, 4, 3.4],
    pose(P, st, t, o, sw, still, q) {
      const S = (k, p) => sw * wave(t, k, p || 0), spin = (k) => around(t, k) * (1 - still);
      let rain = 0.30, dark = 0.10;
      P.f3 = 1; P.f0 = 0;
      R3(P, 0.265, 0.745, -0.165); GR(P, -0.10, 0, -1, -1, 0, 0.1, 0.90);
      L3(P, -0.185, 0.745, -0.150); GL(P, 0.30, -0.85, -0.35, 0.85, 0.1, 0.5, 0.30);
      L3(P, -0.225, 0.870, -0.265, o); GL(P, 0.50, 0.22, -0.84, -0.10, 0.96, 0.25, 0.30, o); O3(P, -0.225, 1.010 + 0.010 * S(228), -0.285);
      if (st === "listening") { rain = 0.05; dark = 0; }
      if (st === "thinking") { rain = 0.75; dark = 0.55; L3(P, -0.110, 1.010, -0.255, 1 - o); GL(P, 0.55, 0.75, -0.2, 0.1, -0.3, 0.95, 0.6, 1 - o); }
      if (st === "speaking") { const g = S(244); rain = 0.15; L3(P, -0.240, 0.880 + 0.06 * g, -0.235, 1 - o); GL(P, -0.10, 0.45, -0.89, 0.3, 0.85, 0.4, 0.15, 1 - o); L3(P, -0.225, 0.870 + 0.03 * g, -0.265, o); P.oy += 0.03 * g; }
      if (st === "approval") { rain = 0; dark = 0; L3(P, -0.130, 0.890, -0.310); GL(P, 0.30, 0.25, -0.92, 0, 0.96, 0.28, 0.15); O3(P, -0.120, 1.020, -0.345); }
      if (st === "error") { rain = 1; dark = 1; }
      if (st === "standby" || st === "banked") { rain = 0; dark = 0.25; O3(P, -0.225, 0.960, -0.260); L3(P, -0.225, 0.820, -0.245, o); }
      const go = (mv, x, w, W) => {
        if (mv === 0) { const k = w; P.f0 += ease(k * 1.25 - 0.25); R3(P, 0.215, 0.960, -0.270, k); P.hp += 0.10 * k; P.ly += (0.9 - P.ly) * k; P.lx += (0.4 - P.lx) * k; rain *= 1 - k; dark *= 1 - k; P.wide += 0.6 * k; P.br += 0.4 * k; }
        if (mv === 1) { const k = w; rain += (1 - rain) * k; dark += (1 - dark) * k; P.slant += 0.45 * k; P.rl += 0.035 * Math.sin(x * 15) * k; P.br -= 0.4 * k; L3(P, -0.235, 0.700, -0.100, k * (1 - o)); GL(P, 0.05, -0.95, -0.2, 0.9, 0, 0.3, 0.95, k * (1 - o)); P.glow += 0.8 * W * (bump((x - 1.1) / 0.35) + bump((x - 2.3) / 0.35)); }
        if (mv === 2) { const k = w; rain *= 1 - k; dark *= 1 - k; P.y += 0.03 * W * (bump(x / 0.7) + bump((x - 0.8) / 0.7)); P.wide += 0.9 * k; P.br += 0.5 * k; P.hr += 0.10 * Math.sin(x * 4) * k; }
      };
      for (let i = 0; i < q.length; i += 4) go(q[i], q[i + 1], q[i + 2], q[i + 3]);
      P.f1 = rain; P.f2 = dark;
    },
    worn(P, it) { P.f3 = isHat(it) ? 0 : it === "leafcrown" || it === "phones" ? 0.4 : 1; },
  });

  add("headliner", {
    off: 2917, live: [1.3, 1.2, 0, 0, 0], sh: [0.195, 1.065, 0], arm: [0.255, 0.250], neck: 1.165, hands: 1.2, orbR: 0.054, turn: [0, 0, 0, 0], chance: 0.7, wave: -1,
    names: ["Takes a solo", "One big chord", "Shakes the crest"], lens: [5.2, 3.4, 3],
    pose(P, st, t, o, sw, still, q) {
      const S = (k, p) => sw * wave(t, k, p || 0), spin = (k) => around(t, k) * (1 - still);
      let fret = 0.335, tilt = 0, str = 0.035 * S(359), loud = 0.20, up = 0, mute = 0;
      P.f3 = 1; O3(P, 0, 1.055, -0.165);
      if (st === "listening") { str = 0; loud = 0.1; }
      if (st === "thinking") { fret = 0.30 + 0.06 * S(147); str = 0.02 * S(717); loud = 0.45; P.hp -= 0.04; P.ly = -0.5; }
      if (st === "speaking") { fret = 0.33 + 0.03 * S(212); str = 0.055 * S(831); loud = 0.7; P.hp += 0.02 * S(831); }
      if (st === "approval") { str = 0; loud = 0.5; tilt = 0.08; }
      if (st === "error") { str = 0; loud = 0; mute = 1; }
      if (st === "standby" || st === "banked") { str = 0; loud = 0; tilt = -0.10; mute = 1; }
      const go = (mv, x, w, W) => {
        if (mv === 0) { const k = w; tilt += 0.28 * k; fret += (0.30 + 0.075 * Math.sin(x * 5.3) + 0.02 * Math.sin(x * 11) - fret) * k; str += (0.030 * Math.sin(x * 26) - str) * k; loud += (1.6 - loud) * k; P.ln += 0.10 * k; P.hp += 0.10 * k; P.hr += 0.08 * Math.sin(x * 2.6) * k; P.yaw += 0.20 * Math.sin(x * 1.3) * k; P.br += 0.5 * k; P.wide += 0.4 * k; }
        if (mv === 1) { const k = w; up = W * ease(x / 0.9) * (1 - ease((x - 1.0) / 0.22)); str -= 0.06 * ease((x - 1.1) / 0.15) * k; loud += (1.9 * ease((x - 1.08) / 0.1) - loud) * k; tilt += 0.10 * k; P.hp += 0.10 * up - 0.10 * W * bump((x - 1.0) / 0.6); }
        if (mv === 2) { const k = w; P.hr += 0.22 * Math.sin(x * 8) * k; P.hy += 0.15 * Math.sin(x * 8 + 1) * k; P.hp -= 0.08 * k; loud += 0.4 * k; }
      };
      for (let i = 0; i < q.length; i += 4) go(q[i], q[i + 1], q[i + 2], q[i + 3]);
      P.f0 = 0; P.f1 = tilt; P.f2 = loud;
      // On the guitar: a runs up the neck, b across the strings (gtrAt in its drawing).
      const a = 0.42 + tilt, ca = Math.cos(a), sa = Math.sin(a), b = 0.012 + str - 0.02 * mute;
      R3(P, -0.03 + ca * fret + sa * 0.036, 0.76 + sa * fret - ca * 0.036, -0.172); GR(P, 0.25 * ca - 0.30 * sa, 0.25 * sa + 0.30 * ca, -0.92, -sa, ca, -0.12, 0.72);
      L3(P, -0.03 - ca * 0.055 - sa * b, 0.76 - sa * 0.055 + ca * b, -0.268); GL(P, 0.80, -0.52, 0.10, 0.05, 0.20, 1, 0.42 - 0.32 * mute);
      if (up > 0) { L3(P, -0.400, 1.480, -0.120, up); GL(P, -0.10, 0.95, -0.1, 0.35, 0, -0.93, 0.55, up); }
    },
    worn(P, it) { P.f3 = isHat(it) ? 0 : it === "phones" || it === "leafcrown" ? 0.5 : 1; P.f0 = it === "glasses" ? 1 : 0; },
  });

  add("olympian", {
    off: 3203, live: [0.8, 0.8, 0, 1.1, 0.3], sh: [0.240, 1.080, 0], arm: [0.270, 0.260], neck: 1.190, hands: 1.28, orbR: 0.046, turn: [0, 0, 0, 0], chance: 0.45, wave: -1,
    names: ["Raises the fire", "Grounds the staff", "Shows its mending"], lens: [4.8, 3.4, 4],
    pose(P, st, t, o, sw, still, q) {
      const S = (k, p) => sw * wave(t, k, p || 0), spin = (k) => around(t, k) * (1 - still);
      let lift = 0;
      P.f0 = 0.75 + 0.08 * S(375) + 0.05 * S(831) + 0.15 * o; P.f1 = 0.35 + 0.1 * S(114); P.f3 = 1;
      R3(P, 0.415, 1.000, -0.205); GR(P, -0.05, 0, -1, -1, 0, 0.05, 0.96);
      L3(P, -0.225, 0.800, -0.160); GL(P, 0.78, -0.20, -0.55, 0.62, 0, 0.78, 0.30);
      if (st === "listening") { P.f1 = 0.5; P.f0 += 0.1; }
      if (st === "thinking") { P.f0 += 0.2; P.f1 = 0.9; P.ly = 0.25; P.eL = 0.78; P.eR = 0.78; L3(P, -0.075, 1.195, -0.300); GL(P, 0.50, 0.80, -0.1, 0.1, -0.35, 0.93, 0.60); }
      if (st === "speaking") { const g = S(179); P.f1 = 0.7; L3(P, -0.320, 0.930 + 0.06 * g, -0.265); GL(P, -0.10, 0.45, -0.89, 0.35, 0.82, 0.40, 0.12); }
      if (st === "approval") { P.f0 += 0.3; P.f1 = 1; L3(P, -0.215, 0.950, -0.345); GL(P, 0.05, 0.30, -0.95, 0, 0.95, 0.3, 0.10); }
      if (st === "error") { P.f0 = 0.25; P.f1 = 0.1; }
      if (st === "banked" || st === "standby") { P.f0 = 0.14; P.f1 = 0.05; L3(P, -0.060, 0.850, -0.230); GL(P, 0.95, -0.20, -0.1, 0, 0.1, 1, 0.30); }
      const go = (mv, x, w, W) => {
        if (mv === 0) { const k = w; lift = 0.15 * k; R3(P, 0.430, 1.150, -0.215, k); P.f0 += (1.9 - P.f0) * k; P.f1 += (1 - P.f1) * k; P.hy += (0.32 - P.hy) * k; P.hp += 0.08 * k; P.lx += (0.8 - P.lx) * k; P.ly += (0.5 - P.ly) * k; }
        if (mv === 1) { const q = W * ease(x / 0.85) * (1 - ease((x - 0.88) / 0.17)), a = W * ease((x - 1.02) / 0.1) * (1 - ease((x - 1.3) / 1.6)); lift = 0.10 * q; P.Ry += 0.10 * q; P.f1 += 2 * a; P.f0 += 0.9 * a; P.y -= 0.006 * W * bump((x - 1.02) / 0.3); P.hp -= 0.05 * a; P.br -= 0.2 * a; }
        if (mv === 2) { const k = w; P.f1 += (2.2 - P.f1) * k; L3(P, -0.100, 1.010, -0.265, k); GL(P, 0.88, 0.40, -0.1, 0.0, -0.1, 1, 0.10, k); P.hp -= 0.09 * k; P.ly += (-0.7 - P.ly) * k; }
      };
      for (let i = 0; i < q.length; i += 4) go(q[i], q[i + 1], q[i + 2], q[i + 3]);
      P.f2 = lift;
      O3(P, P.Rx - 0.038, 1.462 + lift, P.Rz - 0.030);
    },
    worn(P, it) { P.f3 = isHat(it) || it === "leafcrown" ? 0 : 1; },
  });

  add("vanguard", {
    off: 3649, live: [0.9, 0.5, 0.4, 0.6, 0.6], sh: [0.215, 1.080, 0], arm: [0.255, 0.250], neck: 1.190, hands: 1.15, orbR: 0.054, turn: [0, TAU / 3, 0, 0], chance: 0.45, wave: 1,
    names: ["Reads the room", "Opens its ring", "Spins its ring"], lens: [4.8, 5, 3.6],
    pose(P, st, t, o, sw, still, q) {
      const S = (k, p) => sw * wave(t, k, p || 0), spin = (k) => around(t, k) * (1 - still);
      P.f0 = 0.10; P.f1 = spin(36); P.f2 = 0.45 + 0.1 * S(147); P.f3 = -1;
      // Above the ring: one hand open at the side, the other flat behind.
      L3(P, -0.090, 0.905, 0.165); GL(P, 0.95, 0, 0.1, 0, 0.1, 1, 0.20); R3(P, 0.085, 0.930, 0.170); GR(P, -0.95, 0, 0.1, 0, 0.1, 1, 0.20);
      R3(P, 0.265, 0.985, -0.260, o); GR(P, -0.50, 0.22, -0.84, 0.10, 0.96, 0.25, 0.30, o); O3(P, 0.265, 1.130 + 0.010 * S(196), -0.280);
      if (st === "listening") { P.f0 = 0.3; P.f2 = 0.8; }
      if (st === "thinking") { P.f1 = spin(179); P.f0 = 0.5; P.f2 = 1; P.f3 = 0.30 + 1.25 * (0.5 + 0.5 * S(147)); R3(P, 0.115, 1.215, -0.290, 1 - o); GR(P, -0.35, 0.90, -0.05, -0.2, -0.25, 0.95, 0.45, 1 - o); }
      if (st === "speaking") { const g = S(212); R3(P, 0.275, 0.990 + 0.045 * g, -0.265, 1 - o); GR(P, 0.05, 0.48, -0.87, -0.3, 0.82, 0.45, 0.10, 1 - o); L3(P, -0.275, 0.990 - 0.045 * g, -0.265, o); GL(P, -0.05, 0.48, -0.87, 0.3, 0.82, 0.45, 0.10, o); P.f2 = 0.9; }
      if (st === "approval") { P.f0 = 0.45; P.f2 = 1; P.f1 = 0; L3(P, -0.200, 0.980, -0.330); R3(P, 0.200, 0.980, -0.330); GG(P, -0.25, 0.28, -0.93, 0, 0.96, 0.28, 0.10); O3(P, 0, 1.060, -0.400); }
      if (st === "error") { P.f0 = 0; P.f2 = 0.2; P.f1 = 0.3; }
      if (st === "standby" || st === "banked") { P.f0 = -0.10; P.f1 = spin(7); P.f2 = 0.06; O3(P, 0.265, 1.085, -0.260); R3(P, 0.265, 0.950, -0.240, o); }
      const go = (mv, x, w, W) => {
        if (mv === 0) { const k = w; P.f3 += (-0.3 + 1.98 * bump((x - 0.3) / 4.1) - P.f3) * ease(W); P.f2 += (1 - P.f2) * k; P.hy *= 1 - k; }
        if (mv === 1) { const k = w; P.f0 += (1.3 - P.f0) * k; P.f2 += (1.4 - P.f2) * k; L3(P, -0.360, 1.010, -0.200, k); R3(P, 0.360, 1.010, -0.200, k); GG(P, 0.60, 0.30, -0.70, 0, -0.90, -0.40, 0.04, k); P.y += 0.05 * k; O3(P, 0.375, 1.140, -0.230, k); }
        if (mv === 2) { P.f1 += 2 * fullTurn(x, 0, 3.4, 3.6, W); P.f0 += 0.35 * w; P.f2 += 0.5 * w; P.lx += (0.7 * Math.sin(x * 3.4) - P.lx) * w; }
      };
      for (let i = 0; i < q.length; i += 4) go(q[i], q[i + 1], q[i + 2], q[i + 3]);
    },
  });

  const unit = (x, y, z) => { const n = Math.hypot(x, y, z) || 1; return [x / n, y / n, z / n]; };
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  /** A line from here along v, with one over its length squared (the shader's segments). */
  const line = (v, k) => [v[0] * k, v[1] * k, v[2] * k, 1 / Math.max((v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) * k * k, 1e-6)];
  /** A turn (not quite of length one, part way between two) as its three axes: across, along the fingers, out of the palm. */
  function axes(w, x, y, z) {
    const n = Math.sqrt(w * w + x * x + y * y + z * z) || 1; w /= n; x /= n; y /= n; z /= n;
    return [1 - 2 * (y * y + z * z), 2 * (x * y + w * z), 2 * (x * z - w * y),
            2 * (x * y - w * z), 1 - 2 * (x * x + z * z), 2 * (y * z + w * x),
            2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y)];
  }
  /**
   * The elbow between shoulder s and hand h, arm lengths a and b: out, down and
   * back. Two places where it would jump in one frame are rounded off: the last
   * 6% of the arm's reach is taken up gradually (a joint going straight snaps),
   * and where the arm points along the way the elbow hangs, the bend shrinks
   * through straight instead of swinging round to the other side.
   */
  function elbow(s, h, a, b, side) {
    const d = sub(h, s), L = Math.sqrt(dot(d, d)) || 1, m = (a + b) * 0.998, s0 = 0.94 * m, l = L < s0 ? L : m - (m - s0) * Math.exp((s0 - L) / (m - s0));
    const u = [d[0] / L, d[1] / L, d[2] / L], k = (a * a - b * b + l * l) / (2 * l), r = Math.sqrt(Math.max(a * a - k * k, 0));
    const w = [side * 0.55, -0.75, 0.45], q = dot(w, u), v = [w[0] - q * u[0], w[1] - q * u[1], w[2] - q * u[2]];
    const n = Math.max(Math.sqrt(dot(v, v)), 0.6), p = [v[0] / n, v[1] / n, v[2] / n], f = k * L / l;
    return [s[0] + u[0] * f + p[0] * r, s[1] + u[1] * f + p[1] * r, s[2] + u[2] * f + p[2] * r];
  }
  // (A turning part is kept as an angle, so it settles the short way round.)
  const HALF = Object.assign({}, pandaHalf);
  for (const k of HANDS.concat(["ox", "oy", "oz"])) HALF[k] = [0.15, 0];
  for (const k of ["slant", "wide"]) HALF[k] = [0.07, 0];

  /* ------------------------------------------------------------------ *
   * Reacting to a video (the owner, 2026-12-24: each of the fifteen in its own
   * way). The PC finds the moments in the captions (jarvis_watch_along.KINDS);
   * a host hands the latest one in as `opts.watch`: [kind, seconds ago, level 0
   * to 3 (0: the owner asked for small ones, so as on Gentle), seconds since it was let go or -1] (watchTell, watchEnd, watchNow).
   *
   * Each of the kinds is a FACE everyone shares (WATCH.all) and something
   * only that character does (WATCH.ways). While Atlas listens, thinks or
   * talks only the face answers; waiting on you, at an error, dozing and asleep
   * nothing does. Gentle keeps the hands where they are and the rest smaller.
   * The mouth stays shut: it moves only with Atlas's voice. The PC's eighth kind,
   * "music", is not here.
   *
   * WHAT YOU TALK ABOUT uses the same way in (2026-12-24, jarvis_chat_react.py): its
   * laugh and its cheer are these two, and "soft" - for a hard day - is the last kind
   * below. No video sends that one.
   *
   * One word is one small change, done by how much of the reaction there is:
   *   key=v  toward v        key+v, key-v  added        key*v  times v
   *   key~size,speed,dying   a sway: size * sin(speed * x) * exp(-dying * x)
   *   key^size,start,long    one bump
   *   key@units,long         turned right round, by a whole unit it repeats after
   *   L:x,y,z  R:..  B:..    a hand's place (B: both, the left one mirrored)
   *   gL:f,f,f,n,n,n,curl    how it is held (GL, GR, GG)
   * q1..q3 are what a character holds: the Whiz's gadget (across, up, back), and
   * the Headliner's strumming hand and the hand on the neck. `brolly` is the
   * Rainmaker's f0, opened by the hand that lifts it.
   *
   * The phone reads the same table (WatchMoves.kt, made by tools/gen_critters.py).
   * ------------------------------------------------------------------ */
  const OPEN_L = "gL:-.12,.62,-.78,.2,.72,.66,.08", ASK_L = "gL:-.10,.45,-.89,.33,.84,.42,.14", ASK_R = "gR:.10,.45,-.89,-.33,.84,.42,.14";
  const CHIN_L = "gL:.45,.84,-.1,.15,-.3,.94,.64", CHIN_R = "gR:-.45,.84,-.1,-.15,-.3,.94,.64", HEART_L = "gL:.96,.20,-.05,0,0,1,.10", HEART_R = "gR:-.96,.20,-.05,0,0,1,.10";
  const WATCH = {
    kinds: ["laugh", "cheer", "wow", "tense", "sad", "think", "question", "soft"],
    // How long it lasts, how fast the face and then the body come in, how long it takes to go.
    times: { laugh: [3.6, 0.35, 0.60, 0.9], cheer: [4, 0.40, 0.75, 0.9], wow: [3, 0.18, 0.46, 0.9], tense: [9, 0.7, 0.95, 1.4],
             sad: [5, 0.9, 1.1, 1.2], think: [4.6, 0.8, 0.95, 1.0], question: [3.4, 0.4, 0.75, 0.9], soft: [7, 1.1, 1.3, 1.6] },
    all: {
      laugh: "wide+1.3 br+.35 eL*.80 eR*.80 hr+.06 hp-.03 hp~.012,13,.8 y~.006,13,.8",
      cheer: "wide+1.1 br+.5 eL+.06 eR+.06 hp+.05 y^.014,.15,.6 y^.009,.8,.55",
      wow: "br+1 eL+.28 eR+.28 ln+.045 hp+.06 wide-.3 hr*.3 y^.020,.05,.5",
      tense: "ln-.05 hp-.02 br+.25 slant+.16 eL+.14 eR+.14 wide-.4 hy*.5",
      sad: "hp-.07 hr+.07 ly-.35 br+.25 slant+.26 eL*.80 eR*.80 wide-.35 ln-.015",
      think: "hr+.11 hp+.02 hp~-.035,1.6,0 br+.15 slant-.06 eL*.88 eR*.88 ly+.2",
      question: "hr-.10 hp+.015 br+.6 eL+.10 eR+.10 lx*.2 ly*.2 wide+.15",
      // (Kind, not sorry for itself: the head to one side, looking at you, a little nearer.)
      soft: "hr+.09 hp-.025 hp~.008,1.2,0 ln+.028 br+.28 slant+.10 eL*.88 eR*.88 lx*.3 ly*.3",
    },
    ways: {
      steward: {
        laugh: "R:.020,1.185,-.300 gR:-.55,.72,.1,-.2,-.2,.95,.85",
        cheer: "L:-.052,.960,-.300 R:.052,.950,-.300 gB:-.30,.80,-.50,-1,.05,.1,.10 Lx~-.034,9,.25 Rx~.034,9,.25",
        wow: "R:.020,.985,-.225 " + HEART_R,
        tense: "L:-.050,.850,-.235 R:.055,.838,-.263 gL:.95,-.2,-.1,0,.1,1,.55 gR:-.95,-.2,-.1,0,.1,1,.55",
        sad: "R:.030,.950,-.215 " + HEART_R + " ln-.05 hp-.05",
        think: "R:.085,1.120,-.265 " + CHIN_R,
        question: "R:.270,.880,-.250 " + ASK_R,
        soft: "R:.030,.950,-.215 " + HEART_R + " ln+.015",
      },
      archivist: {
        laugh: "f0=.75 f1=3.0 f2=.2 hp-.04 ln+.03",
        cheer: "f0=.05 f1=1.0 f1~.45,9,.3 f2=.3",
        wow: "f0=.01 f1=.5 f2=0",
        tense: "f0=0 f1=.55 f2=0 L:-.070,.905,-.318 R:.070,.905,-.318 gB:-.62,.55,-.35,-.35,.1,.93,.20",
        sad: "f0=.04 f1=-.35 f2=0",
        think: "f0=.75 f1=.5 f2=.9 ly=-.5 hp-.06",
        question: "f0=.55 f1=.1 f2=.5 hp-.13 ly=.9 br+.4",
        soft: "f0=.06 f1=.05 f2=0 L:-.070,.905,-.318 R:.070,.905,-.318 gB:-.62,.55,-.35,-.35,.1,.93,.20",
      },
      navigator: {
        laugh: "f3=.75 f3~.35,8,.3",
        cheer: "f1@1,3.2 f3=.95 L:-.330,1.150,-.240 gL:0,.98,-.18,0,-.18,-.98,.04",
        wow: "f3=1.4 L:-.300,.980,-.250 " + OPEN_L,
        tense: "f3=.05 L:-.105,1.500,-.265 gL:.96,.06,-.22,.05,-.95,.30,.04 eL-.30 eR-.30",
        sad: "f3=0 L:-.030,.965,-.235 " + HEART_L,
        think: "f1~.5,.8,0 f3=.7 L:-.085,1.105,-.285 " + CHIN_L,
        question: "f1~.35,1.8,0 f3=.5 L:-.270,.930,-.255 " + ASK_L,
        soft: "f3=.15 L:-.030,.965,-.235 " + HEART_L,
      },
      oracle: {
        laugh: "f2=.22 f2~.13,9,.4 f3=.6",
        cheer: "f0@1,3.4 f2=.55 f3=.9 B:.370,.820,-.265 gB:-.15,.25,-.95,0,.97,.2,.12",
        wow: "f2=1.05 f3=1.1",
        tense: "f0=0 f1=0 f2=0 f3=.85 B:.300,.700,-.230 gB:-.20,-.75,-.63,-1,0,.3,.85",
        sad: "f0=0 f1=0 f2=0 f3=.03 y-.012 hp-.05",
        think: "f0~.30,.7,0 f1~-.30,.7,0 f2=.35 f3=.9",
        question: "f2=.20 f3=.6 R:.370,.840,-.265 gR:-.1,.35,-.93,-.25,.9,.2,.20",
        soft: "f0=0 f1=0 f2=.05 f3=.28 y-.006",
      },
      prism: {
        laugh: "f0=.30 f2=1.0 f2~.45,8,.4",
        cheer: "f0=.75 f1@1,3 f2=1.5 y+.02 B:.370,.900,-.200 gB:.45,.80,-.3,0,.3,-.95,.04",
        wow: "f0=1.12 f2=1.8",
        tense: "f0=-.22 f2=.12 B:.150,.770,-.240 gB:-.62,.30,-.72,-.35,.80,.45,.30",
        sad: "f0=-.15 f2=.06 y-.020",
        think: "f0=.45 f1@1,3.6 f2=.9",
        question: "f0=.28 f2=.6 yaw~.12,1.8,0",
        soft: "f0=-.06 f2=.32 y-.008",
      },
      knight: {
        laugh: "hr~.05,10,.6 rl~.014,10,.6 glow+.4",
        cheer: "R:.205,1.420,-.190 gR:-.80,.58,-.05,-.40,-.55,.72,.04 hp+.04 glow+.2",
        wow: "f0=.60 eL+.1 eR+.1",
        tense: "f0=.92 glow+.5",
        sad: "hp-.11 glow-.35",
        think: "hr+.06 glow+.2",
        question: "f0=.06 hy+.22 hr-.05 glow+.2",
        soft: "hp-.045 glow-.10",
      },
      breakwater: {
        laugh: "f0=.75 f0~.35,8,.4",
        cheer: "f0=1.2 f2=1 R:.330,1.350,-.200 gR:0,1,0,-.3,0,-.95,.95",
        wow: "f0=1.5 f2=1.2 B:.330,1.000,-.290 gB:.12,.62,-.78,-.2,.72,.66,.10",
        tense: "f0=1.0 f0~.3,8,0 L:-.050,1.105,-.310 R:.070,1.030,-.330 gB:-.55,.82,0,0,0,1,.95",
        sad: "f0=.10 f2=.05 R:.040,1.000,-.270 " + HEART_R,
        think: "f0=.8 R:.085,1.200,-.280 " + CHIN_R,
        question: "f0=.7 R:.330,.950,-.290 " + ASK_R,
        soft: "f0=.25 f2=.10 R:.040,1.000,-.270 " + HEART_R,
      },
      keystone: {
        laugh: "f1=.30 f1~.10,9,.3",
        cheer: "f0@1,3.6 f1=.9 B:.400,1.050,-.230 gB:.10,.55,-.83,-.10,.83,.55,.22",
        wow: "f1=1.20 f2+.40 B:.350,.960,-.275 gB:.12,.62,-.78,-.2,.72,.66,.14",
        tense: "f1=-.05 B:.300,.820,-.250 gB:-.10,-.80,-.55,-1,0,-.10,.98",
        sad: "f1=-.04 f2=0 B:.200,.770,-.190 gB:-.80,-.35,-.45,-.45,0,.89,.35",
        think: "f1=.55 L:-.075,1.200,-.285 Ly~-.02,2.4,0 " + CHIN_L,
        question: "f1=.35 L:-.315,.950,-.285 " + ASK_L,
        soft: "f1=.02 f2=0 B:.200,.770,-.190 gB:-.80,-.35,-.45,-.45,0,.89,.35",
      },
      diver: {
        laugh: "f1@1,3.4 hr~.05,9,.6",
        cheer: "f2=1.5 f0~.35,3.4,0 R:.330,1.250,-.300 lx+.5",
        wow: "f1@2,2.6 f0~.4,6,1.0 L:-.300,.990,-.300 " + OPEN_L,
        tense: "f2=1.5 R:.300,1.180,-.320",
        sad: "f2=.10 y-.012 R:.300,.770,-.200",
        think: "f2=.7 L:-.085,1.135,-.330 " + CHIN_L,
        question: "L:-.165,1.395,-.365 gL:.42,.78,.10,.05,-.10,1,.62 Lz^.040,1.0,.35 Lz^.040,1.45,.35",
        soft: "f2=.45 y-.006",
      },
      whiz: {
        laugh: "f0=.7 f0~.3,9,.5 f2=1.0 f2~.2,8,.4",
        cheer: "f0=1.3 f2=1.4 q2+.17 q1~.03,6,0 y^.030,.7,.5",
        wow: "f0=1.35 f2=1.5 q2+.10 q3-.015",
        tense: "f0=0 f2=1.3 q2+.285 q3-.055",
        sad: "f0=0 f2=.25 q2-.06",
        think: "f0=.45 f2=1.1 q2+.09 q3-.025 ly=-.5",
        question: "f0=1 f2=1 q2+.06 yaw~.12,1.8,0",
        soft: "f0=0 f2=.5 q2-.03",
      },
      moonherald: {
        laugh: "f1~.28,5,.5 f2=1",
        cheer: "f2=1.7 y+.03 B:.400,.990,-.140 gB:.80,.45,-.35,0,.5,-.86,.05",
        wow: "f2=1.8 B:.270,.960,-.270 gB:.12,.62,-.78,-.2,.72,.66,.08",
        tense: "f0=.20 f2=.10",
        sad: "f0=.29 f2=.05 y-.020",
        think: "f0=.20 f2=.8 R:.095,1.140,-.290 gR:-.40,.88,-.1,-.2,-.3,.93,.55",
        question: "f1~.2,1.8,0 f2=.8 R:.265,.900,-.255 " + ASK_R,
        soft: "f0=.10 f2=.35 y-.010",
      },
      rainmaker: {
        laugh: "f1=0 f2=0 hr~.07,6,.4",
        cheer: "brolly=1 f1=0 f2=0 R:.215,.960,-.270 hp+.05",
        wow: "f1=0 f2=0 glow+.6 L:-.250,.980,-.250 " + OPEN_L,
        tense: "f1=1 f2=.85",
        sad: "f1=.75 f2=.35",
        think: "f1=.45 f2=.45 L:-.110,1.010,-.255 gL:.55,.75,-.2,.1,-.3,.95,.60",
        question: "f1=.08 f2=0 L:-.240,.900,-.235 " + ASK_L,
        soft: "brolly=1 f1=.12 f2=0 R:.215,.960,-.270",
      },
      headliner: {
        laugh: "f2=.9 q1~.034,9,.2",
        cheer: "f1+.20 f2=1.5 q1~.032,12,0 q2~.060,5.3,0 ln+.05 hp+.05",
        wow: "f2=1.6 L:-.360,1.300,-.180 gL:-.10,.95,-.1,.35,0,-.93,.15",
        tense: "f1-.10 f2=.7 q1~.010,14,0 ln-.03",
        sad: "f1-.06 f2=.25 q1~.030,2.2,0 q2-.04",
        think: "f2=.55 q1~.006,2,0 q2-.03",
        question: "f1+.06 f2=.5 q2+.05",
        soft: "f2=.40 q1~.022,1.8,0",
      },
      olympian: {
        laugh: "f0=1.0 f0~.35,8,.4",
        cheer: "f0=1.7 f1=1 f2=.12 hy+.08",
        wow: "f0=1.9 f1=1.2 L:-.300,.980,-.270 " + OPEN_L,
        tense: "f0=.15 f1=.15",
        sad: "f0=.30 f1=1.6 L:-.100,1.010,-.265 gL:.88,.40,-.1,0,-.1,1,.10",
        think: "f0=1.0 f1=1 L:-.075,1.195,-.300 gL:.50,.80,-.1,.1,-.35,.93,.60",
        question: "f0=.95 f1=.7 L:-.320,.930,-.265 " + ASK_L,
        soft: "f0=.55 f1=1.2 L:-.100,1.010,-.265 gL:.88,.40,-.1,0,-.1,1,.10",
      },
      vanguard: {
        laugh: "f1~.28,8,.4 f2=.9",
        cheer: "f0=.6 f1@2,3.2 f2=1.1 y+.02 B:.360,1.010,-.200 gB:.60,.30,-.70,0,-.90,-.40,.04",
        wow: "f0=1.1 f2=1.3 B:.330,1.030,-.260 gB:.12,.62,-.78,-.2,.72,.66,.10",
        tense: "f0=-.10 f2=.25",
        sad: "f0=-.05 f2=.08 y-.012",
        think: "f2=1 f3=.87 f3~-.75,1.7,0,1.5708",
        question: "f0=.3 f2=.8 R:.275,.990,-.265 " + ASK_R,
        soft: "f0=-.02 f2=.32 y-.006",
      },
    },
  };
  // The table as numbers, nine to a change: what to do, to which key, and the rest.
  const WATCH_KEYS = ["hy", "hp", "hr", "ln", "rl", "eL", "eR", "br", "lx", "ly", "glow", "slant", "wide", "yaw", "x", "y", "f0", "f1", "f2", "f3",
                      "q1", "q2", "q3", "Lx", "Ly", "Lz", "Rx", "Ry", "Rz", "f0"], BROLLY = 29;
  const WATCH_OPS = { "=": 0, "+": 1, "-": 1, "*": 2, "~": 3, "^": 4, "@": 5, L: 6, R: 7, gL: 8, gR: 9 };
  function watchOps(text) {
    const out = [], row = (op, a) => { for (let i = 0; i < 8; i++) a[i] = a[i] || 0; out.push(op, ...a); };
    for (const w of text.split(" ")) {
      const h = /^(g?)([LRB]):(.+)$/.exec(w), m = h || /^([a-zA-Z]+\d?)([=+\-*~^@])(.+)$/.exec(w);
      if (!m) throw new Error("critter-council.js WATCH: " + w);
      const v = (h ? h[3] : m[3]).split(",").map(Number);
      if (h) {
        // (B: both hands. The left one is the right one's mirror.)
        const left = h[1] ? [-v[0], v[1], v[2], -v[3], v[4], v[5], v[6]] : [-v[0], v[1], v[2]];
        if (h[2] !== "R") row(WATCH_OPS[h[1] + "L"], h[2] === "B" ? left : v.slice());
        if (h[2] !== "L") row(WATCH_OPS[h[1] + "R"], v.slice());
      } else {
        const k = m[1] === "brolly" ? BROLLY : WATCH_KEYS.indexOf(m[1]);
        if (k < 0 || v.some((x) => !isFinite(x))) throw new Error("critter-council.js WATCH: " + w);
        row(WATCH_OPS[m[2]], [k, m[2] === "-" ? -v[0] : v[0], ...v.slice(1)]);
      }
    }
    return out;
  }
  const watchTable = (o) => WATCH.kinds.map((k) => watchOps(o[k]));
  C.WATCH = { kinds: WATCH.kinds, times: WATCH.kinds.map((k) => WATCH.times[k]), all: watchTable(WATCH.all), ways: {} };
  for (const id in WATCH.ways) C.WATCH.ways[id] = watchTable(WATCH.ways[id]);

  /**
   * A list of changes, x seconds in. Two goes: the face, the body and what it
   * holds first (`hands` false), by k; then its hands' places, by kL and kR.
   * `turn`: what each turning part repeats after; `go`: 1, less once let go.
   */
  function doWatch(P, ops, x, hands, k, kL, kR, turn, go) {
    for (let i = 0; i < ops.length; i += 9) {
      const op = ops[i], a = ops[i + 2], b = ops[i + 3], c = ops[i + 4], d = ops[i + 5];
      if ((op >= 6 || ops[i + 1] >= 23) !== hands) continue;
      if (op >= 6) {
        const kh = op % 2 ? kR : kL;
        if (op === 6) L3(P, ops[i + 1], a, b, kh); else if (op === 7) R3(P, ops[i + 1], a, b, kh);
        else (op === 8 ? GL : GR)(P, ops[i + 1], a, b, c, d, ops[i + 6], ops[i + 7], kh);
        continue;
      }
      const key = WATCH_KEYS[ops[i + 1]], w = ops[i + 1] >= 26 ? kR : ops[i + 1] >= 23 ? kL : k;
      if (op === 0) P[key] += (a - P[key]) * w;
      else if (op === 1) P[key] += a * w;
      else if (op === 2) P[key] *= 1 + (a - 1) * w;
      else if (op === 3) P[key] += a * Math.sin(b * x + d) * Math.exp(-c * x) * w;
      else if (op === 4) P[key] += a * bump((x - b) / c) * w;
      else P[key] += a * go * turn[key.charCodeAt(1) - 48] * ease(x / b);
    }
  }
  /* What each holds in fixed hands: where they are for its f0..f3 and q1..q3
     (the same sums as in its pose), so the hands go exactly where it goes. */
  const HOLDS = {
    archivist(P, H) {
      const a = 0.08 + 1.16 * P.f0, sa = Math.sin(a), ca = Math.cos(a), cx = sa * 0.150 + ca * 0.056, cz = -0.345 + ca * 0.150 - sa * 0.056, y = 0.800 + 0.10 * P.f1;
      L3(H, -cx, y, cz); R3(H, cx, y, cz); GG(H, -sa, 0.16, -ca, -ca, 0, sa, 0.14); O3(H, 0, 1.055 + 0.09 * P.f1, -0.315);
    },
    knight(P, H) {
      const up = P.f0, y = 0.370 + 0.40 * up + 0.05, z = -0.330 - 0.05 * up, k = smooth(clamp((up - 0.2) / 0.4, 0, 1));
      L3(H, -0.080, y + 0.418, z + 0.022); R3(H, 0.075, y + 0.426, z + 0.012); GG(H, -0.92, -0.16, -0.36, -0.12, -0.96, 0.22, 0.30);
      GG(H, -0.35, 0.90, -0.2, -0.2, 0, -0.98, 0.85, k); L3(H, -0.120, y + 0.06, z + 0.115, k); R3(H, 0.120, y + 0.12, z + 0.115, k); O3(H, 0, y + 0.100, z - 0.045);
    },
    whiz(P, H) { const a = 0.110 * P.f0; L3(H, P.q1, P.q2, P.q3); R3(H, P.q1, P.q2, P.q3); O3(H, P.q1, P.q2 + 0.90 * a, P.q3 + 0.43 * a); },
    headliner(P, H) {
      const a = 0.42 + P.f1, ca = Math.cos(a), sa = Math.sin(a), b = 0.012 + P.q1, fret = 0.335 + P.q2;
      R3(H, -0.03 + ca * fret + sa * 0.036, 0.76 + sa * fret - ca * 0.036, -0.172); GR(H, 0.25 * ca - 0.30 * sa, 0.25 * sa + 0.30 * ca, -0.92, -sa, ca, -0.12, 0.72);
      L3(H, -0.03 - ca * 0.055 - sa * b, 0.76 - sa * 0.055 + ca * b, -0.268); GL(H, 0.80, -0.52, 0.10, 0.05, 0.20, 1, 0.42);
    },
    olympian(P, H) { H.Ry = P.f2; H.oy = P.f2; },
  };
  const HELD = HANDS.concat(["ox", "oy", "oz"]);
  function heldNow(id, P) { if (!HOLDS[id]) return null; const H = {}; for (const k of HELD) H[k] = 0; HOLDS[id](P, H); return H; }
  // The hands the orb takes, for the ones that carry it in a hand: 1 the left, 2 the right.
  const ORB_IN = { steward: 2, navigator: 2, prism: 3, breakwater: 3, keystone: 2, moonherald: 2, rainmaker: 1, vanguard: 2 };

  /** The reaction at clock t: [kind, seconds in, the face's share, the body's, let go or not], or null. */
  function watchAt(o, t) {
    const w = o.watch;
    if (!w) return null;
    const x = t - w[1], T = C.WATCH.times[w[0]];
    if (!(x > 0 && x < T[0])) return null;
    const go = 1 - ease((t - w[3]) / WATCH_REST), out = go * ease((T[0] - x) / T[3]);
    return [w[0], x, out * ease(x / T[1]), out * ease(x / T[2]), go];
  }
  /** Plays it on P (after the character's own pose, before the panda's movements join); how much of the body it has, 0..1. `by`: a move asked for by hand, which goes first. */
  function watched(id, K, P, state, t, o, by) {
    const r = watchAt(o, t);
    if (!r || !AWAKE[state]) return 0;
    const x = r[1], idle = state === "idle", full = o.watch[2] ? clamp(2 * o.life - 1, 0, 1) : 0, lv = 0.70 + 0.10 * o.watch[2];
    const face = r[2] * o.acks * newOf(o) * (1 - by) * (idle ? 1 : 0.55) * (0.65 + 0.35 * full) * lv;
    doWatch(P, C.WATCH.all[r[0]], x, false, face, 0, 0, K.turn, 1);
    const body = idle ? r[3] * o.acks * extras(o) * (1 - by) * (1 - focusOf(o)) * (1 - petOf(o)) : 0;
    if (body <= 0) return 0;
    const ops = C.WATCH.ways[id][r[0]], hands = body * full, orb = ORB_IN[id] || 0;
    const from = heldNow(id, P), lx = P.Rx + 0.12 * P.f0, ly = P.Ry, lz = P.Rz;
    doWatch(P, ops, x, false, body * (0.60 + 0.40 * full) * lv, 0, 0, K.turn, r[4]);
    if (from) { const to = heldNow(id, P); for (const q of HELD) P[q] += to[q] - from[q]; }
    doWatch(P, ops, x, true, 0, orb & 1 ? hands * (1 - o.orb) : hands, orb & 2 ? hands * (1 - o.orb) : hands, K.turn, 1);
    // (The Diver's lamp hangs from the hand that has moved.)
    if (id === "diver") { P.ox += P.Rx + 0.12 * P.f0 - lx; P.oy += P.Ry - ly; P.oz += P.Rz - lz; }
    return body;
  }
  /** How much its small moves at rest wait: while it reacts, and for a moment after, so that none is picked up again half way through. */
  function watchHush(o, t) {
    if (!o.watch) return 0;
    const x = t - o.watch[1], T = C.WATCH.times[o.watch[0]][0];
    return x > 0 ? o.acks * extras(o) * ease(x / 0.3) * (1 - ease((x - T - WATCH_AFTER) / 1)) : 0;
  }
  /** Whether it is moving for a video now, for the frame pacer: not while a held breath is only held. */
  function watchBusy(o, t) {
    if (!o.watch || o.acks <= 0) return false;
    const x = t - o.watch[1], T = C.WATCH.times[o.watch[0]], g = t - o.watch[3];
    if (g > 0) return g < WATCH_REST;
    return x > 0 && x < T[0] && (!/^(tense|soft)$/.test(C.WATCH.kinds[o.watch[0]]) || x < 2 || x > T[0] - T[3]);
  }

  /* The host's side: one record per face page, handed back each time.
     A new moment while one is still playing lets that one go first (WATCH_REST),
     so a skip through a video never makes it jump. `now` is any clock in seconds. */
  const WATCH_REST = 0.5, WATCH_AFTER = 2.5, WATCH_KEEP = WATCH_AFTER + 1.5;
  /** Where the record is now: the one waiting takes over once the one before has gone. */
  C.watchStep = (r, now) => (r && r.next && now - r.gone >= WATCH_REST ? { i: r.next.i, level: r.next.level, at: Math.max(r.next.at, r.gone + WATCH_REST), gone: -1, next: null, chat: r.next.chat } : r);
  /** A moment of `kind` (WATCH.kinds; any other changes nothing), 1 to 3 strong. `chat`: of a chat, not a video, so an animal is handed it too. */
  C.watchTell = (r, now, kind, level, chat) => {
    const i = WATCH.kinds.indexOf(kind), n = { i, level: level === 0 || level === 2 || level === 3 ? level : 1, at: now, gone: -1, next: null, chat: !!chat };
    if (i < 0) return r;
    r = C.watchStep(r, now);
    if (!r || now - r.at >= C.WATCH.times[r.i][0] || (r.gone >= 0 && now - r.gone >= WATCH_REST)) return n;
    return { i: r.i, level: r.level, at: r.at, gone: r.gone >= 0 ? r.gone : now, next: n, chat: r.chat };
  };
  /** The video was paused, stopped or skipped, or its reactions switched off: whatever plays is let go. */
  C.watchEnd = (r, now) => { r = C.watchStep(r, now); return r && { i: r.i, level: r.level, at: r.at, gone: r.gone >= 0 ? r.gone : now, next: null, chat: r.chat }; };
  /** What the pose is handed (`opts.watch`), or null. */
  C.watchNow = (r, now) => (r && now - r.at < C.WATCH.times[r.i][0] + WATCH_KEEP ? [r.i, now - r.at, r.level, r.gone >= 0 ? now - r.gone : -1] : null);

  /* A chat's moment waiting to play. A laugh belongs AFTER the joke: it waits until
     Atlas has stopped talking (or writing) for CHAT_REST; the soft look comes at once.
     One nobody saw arrive, one still waiting after CHAT_LATE, and one overtaken by
     your next question, a card or an error is dropped. */
  const CHAT_REST = 0.35, CHAT_LATE = 90, CHAT_SEEN = 3, CHAT_THINK = 1.5;
  /** `d`: {kind, level, at, quiet, seen}. What to do with it now: "play", "wait" or "drop". */
  C.chatStep = (d, state, now) => {
    if (now - d.at > CHAT_LATE || (!d.seen && now - d.at > CHAT_SEEN)) return "drop";
    d.seen = true;
    if (d.kind === "soft") return AWAKE[state] ? "play" : "drop";
    if (state === "speaking") { d.quiet = -1; return "wait"; }
    if (state === "thinking") return now - d.at < CHAT_THINK ? "wait" : "drop";
    if (state !== "idle" && state !== "listening") return "drop";
    if (d.quiet < 0) d.quiet = now;
    return now - d.quiet >= CHAT_REST ? "play" : "wait";
  };

  function makeOne(id, K) {
    const half = Object.assign({}, HALF), cute = [K.lens[0], K.lens[1]];
    K.turn.forEach((T, i) => { if (T) half["f" + i] = [0.18, 0, "short"]; });

    function targets(state, t, amp, look, since, o) {
      if (typeof since !== "number") since = 1e9;
      o = optsOf(o, t);
      // (A video's nod and glow are the animals': these fifteen have the reaction instead.)
      const acks = { plain: 1, cute: 0 };
      if (o.ackVideo & 1) acks.nodAt = -1e9;
      if (o.ackVideo & 2) acks.glowAt = -1e9;
      const P = PANDA.stateTargets(state, t, amp, look, since, Object.assign({}, o, acks));
      for (const k of OWN) P[k] = 0;
      P.q1 = P.q2 = P.q3 = 0;
      const m = mods(o), q = [], lens = K.lens;
      let mw = 0, asked = 0;
      const play = (mv, x, W) => { if (W > 0) { const w = env(x, lens[mv]) * W; q.push(mv, x, w, W); mw = Math.max(mw, w); } };
      if (state === "idle") {
        // Its moves: one asked for by hand, one of its rare longer moments, or
        // now and then one of the three - thinned while Atlas is not being
        // used, and none in a focus session or while stroked.
        const by = trickOf(o, t, lens), own = by ? 1 - cuteQuiet(by[1], lens[by[0]]) : 1;
        const cu = cuteAt(t, since, S_CUTE, cute), cw = cu[0] >= 0 ? cuteOf(o) : 0;
        const ev = happeningV(t, SLOT, 0.5, 5.5, S_EVENT, K.chance, 3, o.attention);
        // (None of its own accord while it moves to music: `music`, 0..1.)
        const quiet = 1 - clamp(o.music || 0, 0, 1), w = m[0] * (1 - focusOf(o)) * (1 - focusEndOf(t, o)) * (1 - petOf(o)), rest = 1 - watchHush(o, t);
        asked = 1 - own;
        if (by) play(by[0], by[1], w);
        if (cu[0] >= 0) play(cu[0], cu[1], cw * own * quiet * rest);
        if (ev[0] >= 0 && ev[1] >= 0 && ev[1] < lens[ev[0]])
          // (Played at its full size or not at all: a hand has to arrive where it is going.)
          play(ev[0], ev[1], own * quiet * rest * w * clamp(ev[3] / 0.75, 0, 1) * (1 - cw * (cu[0] >= 0 ? cuteQuiet(cu[1], cute[cu[0]]) : 0)));
      }
      base(P, state);
      P.orb = o.orb;
      K.pose(P, state, t, o.orb, m[2], o.still, q);
      mw = Math.max(mw, watched(id, K, P, state, t, o, asked));
      if (K.worn) K.worn(P, o.worn);

      // The panda's own movements, on top.
      const R = REST[state] || REST.idle, keep = 1 - 0.8 * mw, eye = R[3] + R[4] * m[3];
      const pw = state === "standby" ? 0 : clamp(look.w || 0, 0, 1);
      P.headYaw = P.hy + P.headYaw * keep;
      P.headPitch = P.hp + (P.headPitch - R[0]) * keep;
      P.headRoll = -P.hr + (P.headRoll - R[1] * m[3]) * keep;
      P.lean = -P.ln + 0.6 * (P.lean - R[2]);
      P.bodyRoll = -P.rl + 0.6 * P.bodyRoll;
      P.eyeL *= P.eL / eye; P.eyeR *= P.eR / eye;
      P.brow = P.br + 0.8 * (P.brow - R[7]);
      P.lookX = P.lookX * (1 - 0.8 * mw * (1 - pw)) + P.lx * (1 - pw);
      P.lookY = P.lookY * (1 - 0.8 * mw * (1 - pw)) + (P.ly - R[6]) * (1 - pw);
      P.glow += 0.8 * (P.orbGlow - R[8]);
      // Alive at rest (critter-pose.js): standing, not posed. The weight moves
      // from foot to foot with the head level over it, the body turns a little
      // way after the head, the chest lifts, and a free hand rides the breath.
      const a = lifeOf(state, o);
      if (a > 0) {
        const V = K.live, at = V[0], s = settleAt(t, N_LIFE), sH = settleAt(t - 0.45, N_LIFE), f = settleAt(t, N_LIFE + 1), fH = settleAt(t - 0.45, N_LIFE + 1);
        const b = breathWave(t, 256, N_BREATH), late = breathWave(t - 0.35, 256, N_BREATH), h = a * (1 - mw);
        P.bodyRoll += a * at * 0.030 * s; P.headRoll += a * at * (0.045 * noise(t, N_LIFE + 11, 8) - 0.034 * sH); P.headYaw += a * 0.04 * noise(t, N_LIFE + 13, 4);
        P.lean += a * at * 0.020 * f; P.headPitch += a * (0.028 * fH + 0.020 * late);
        P.yaw += a * V[1] * (0.18 * headLook(state, t - 0.5, o) + 0.09 * noise(t, N_LIFE + 2, 8));
        P.y += a * 0.005 * b;
        if (V[2] > 0) { P.y += a * V[2] * 0.016 * breathWave(t, 128, N_LIFE + 3); P.x += a * V[2] * 0.024 * settleAt(t, N_LIFE + 4); P.bodyRoll += a * V[2] * 0.020 * settleAt(t - 0.5, N_LIFE + 4); }
        // (What it holds in both hands goes with both of them; the orb goes with the hand under it.)
        const two = K.both ? 1 : 0, l = N_LIFE + 5, r = two ? l : N_LIFE + 8;
        const dl = [0.018 * noise(t - 0.2, l, 4), 0.016 * late + 0.030 * noise(t - 0.2, l + 1, 4), 0.022 * noise(t - 0.2, l + 2, 4)];
        const dr = [0.018 * noise(t - 0.2, r, 4), 0.016 * late + 0.030 * noise(t - 0.2, r + 1, 4), 0.022 * noise(t - 0.2, r + 2, 4)];
        const kl = h * V[3], kr = h * V[4], w = two ? 0 : 0.014 * late, up = K.hang || 0;
        P.Lx += kl * (dl[0] - w); P.Ly += kl * (dl[1] + up); P.Lz += kl * dl[2];
        P.Rx += kr * (dr[0] + w); P.Ry += kr * (dr[1] + up); P.Rz += kr * dr[2];
        const n = K.orbL ? dl : dr, ko = K.orbL ? kl : kr;
        P.ox += ko * n[0]; P.oy += ko * n[1]; P.oz += ko * n[2];
      }
      // Goodbye: a small wave with a free hand, or a nod when both are busy.
      if (o.goodbye > 0) {
        const wv = switchE(o, state) * (AWAKE[state] ? 1 : 0) * bump(clamp(o.goodbye / 0.6, 0, 1)), s = 0.05 * Math.sin(TAU * 1.6 * o.goodbye);
        if (K.wave > 0) { R3(P, 0.34 + s, 1.22, -0.24, wv); GR(P, s, 0.98, -0.18, 0, -0.18, -0.98, 0.04, wv); }
        else if (K.wave < 0) { L3(P, -0.34 + s, 1.22, -0.24, wv); GL(P, s, 0.98, -0.18, 0, -0.18, -0.98, 0.04, wv); }
        else P.headPitch -= 0.14 * wv;
      }
      if (K.turn[0]) P.f0 *= TAU / K.turn[0];
      if (K.turn[1]) P.f1 *= TAU / K.turn[1];
      if (K.turn[2]) P.f2 *= TAU / K.turn[2];
      if (K.turn[3]) P.f3 *= TAU / K.turn[3];
      return P;
    }
    const inner = makePose(targets, KEYS, half, pandaWake, true);
    function pose(state, prev, since, t, amp, look, hist, opts) {
      const o = Object.assign({}, optsOf(opts, t + K.off));
      if (opts && opts.trick) o.trick = [opts.trick[0], t + K.off - opts.trick[1]];
      return inner(state, prev, since, t + K.off, amp, look, hist, o);
    }

    /** The body's turn, and where a point of the body is in the picture's space. */
    const turned = (P) => mul(ry(-P.yaw), mul(rx(-P.lean), rz(-P.bodyRoll)));
    const headTurn = (P) => mul(ry(-P.headYaw), mul(rx(P.headPitch), rz(-P.headRoll)));
    // (Dx, Dy, Dz: where moving to music has it, over feet that stay put. critter-music.js)
    const seat = (P) => [P.x + (P.Dx || 0), SEAT_Y + P.y + P.bob + (P.Dy || 0), P.z + (P.Dz || 0)];
    /** A foot beside where the body would carry it (x, y, z), and how far its toes are up. */
    function foot(P, M, f) {
      if (!f || K.float) return [0, 0, 0, 0];
      const D = [P.Dx, P.Dy, P.Dz];
      return [f[0] - dot(D, invRow(M, 0)), f[1] - P.Dy, f[2] - dot(D, invRow(M, 2)), f[3]];
    }
    const breath = (P) => clamp(0.5 + (P.breath - 1) / 0.036, 0, 1);

    function uniforms(P, mouth) {
      const M = turned(P), H = mul(M, headTurn(P)), pos = seat(P), br = breath(P), mo = mouthOf(P, mouth), s = K.hands;
      const on = clamp(P.orb, 0, 1), hL = [P.Lx, P.Ly, P.Lz], hR = [P.Rx, P.Ry, P.Rz], mid = sub(hR, hL);
      const fx = (v, T) => (T ? v * T / TAU : v);
      const U = {
        uBodyPos: pos, uBodyR0: invRow(M, 0), uBodyR1: invRow(M, 1), uBodyR2: invRow(M, 2),
        uNeck: plus(pos, apply(M, [0, K.neck + 0.004 * br, 0])),
        uHeadR0: invRow(H, 0), uHeadR1: invRow(H, 1), uHeadR2: invRow(H, 2),
        uEyes: [clamp(P.eyeL, 0, 1.3), clamp(P.eyeR, 0, 1.3), P.brow, P.slant],
        uFace: [mo[0], P.wide + 0.8 * (mo[1] - mo[2]), Math.max(P.glow, 0), br],
        uLook: [clamp(P.lookX, -1, 1), clamp(P.lookY, -1, 1)],
        uFx: [fx(P.f0, K.turn[0]), fx(P.f1, K.turn[1]), fx(P.f2, K.turn[2]), fx(P.f3, K.turn[3])],
        // Below the hands there is nothing between them: which hand a point is nearer to.
        uMid: [mid[0], mid[1], mid[2], 0.5 * dot(mid, plus(hL, hR))],
        uOrb: [...plus(pos, apply(M, [P.ox, P.oy, P.oz])), on > 0.02 ? K.orbR * on : -9],
        uOrbGlow: [on * (0.55 + 0.4 * P.glow) * (0.4 + 0.6 * smooth(clamp((P.glow - 0.3) / 0.4, 0, 1)))],
        // Moving to music (critter-music.js): the feet, and the thing in its hands put away for an instrument.
        uFootL: foot(P, M, P.fL), uFootR: foot(P, M, P.fR), uAway: [P.away || 0],
      };
      hand(U, "L", -1, hL, axes(P.qL0, P.qL1, P.qL2, P.qL3), P.cL, br, s);
      hand(U, "R", 1, hR, axes(P.qR0, P.qR1, P.qR2, P.qR3), P.cR, br, s);
      return U;
    }
    /** The PC's fuller drawing takes these as well: each hand's place, the way its fingers point and their curl, and its palm. */
    function fullUniforms(P, mouth) {
      const U = uniforms(P, mouth);
      for (const [S, a, c] of [["L", axes(P.qL0, P.qL1, P.qL2, P.qL3), P.cL], ["R", axes(P.qR0, P.qR1, P.qR2, P.qR3), P.cR]]) {
        U["uGrip" + S] = U["uHand" + S].slice(0, 3); U["uFing" + S] = [a[3], a[4], a[5], c]; U["uPalm" + S] = [a[6], a[7], a[8]];
      }
      return U;
    }
    /** One arm and hand: the elbow, the two bones, the hand's own frame (over its size), its fingers and its thumb. */
    function hand(U, S, side, h, A, c, br, s) {
      const sh = [side * K.sh[0], K.sh[1] + 0.005 * br, K.sh[2]], e = elbow(sh, h, K.arm[0], K.arm[1], side);
      U["uEl" + S] = e;
      U["uUp" + S] = line(sub(sh, e), 1); U["uFore" + S] = line(sub(h, e), 0.76);
      U["uHand" + S] = [h[0], h[1], h[2], 2.24 * (1 - c)];
      U["uHand" + S + "0"] = [A[0] * side / s, A[1] * side / s, A[2] * side / s];
      U["uHand" + S + "1"] = [A[3] / s, A[4] / s, A[5] / s];
      U["uHand" + S + "2"] = [A[6] / s, A[7] / s, A[8] / s];
      const a = 0.10 + 1.45 * c, b = 0.22 + 2.95 * c;
      U["uCurl" + S] = [0.0325 * Math.cos(a), 0.0325 * Math.sin(a), 0.0299 * Math.cos(b), 0.0299 * Math.sin(b)];
      U["uThumb" + S] = line([0.0250 - 0.006 * c, 0.0350, 0.0100 + 0.012 * c], 1);
      U["uTip" + S] = line([0.0060 - 0.046 * c, 0.0290, 0.0050 + 0.022 * c], 1);
    }

    /** Where a point of its head is on screen (head units), as overlay()'s x and y. */
    function point(P, h, view) {
      const M = turned(P), n = plus([0, K.neck, 0], apply(headTurn(P), [h[0] * 0.40, h[1] * 0.40, h[2] * 0.40]));
      return overlayAt(P, plus(seat(P), apply(M, n)), CAM, view);
    }
    const overlay = (P, view) => point(P, [0.45, 0.92, 0.0], view);
    function busy(state, t, since, opts) {
      const u = t + K.off;
      if (AWAKE[state] && opts && opts.watch && watchBusy(optsOf(opts, u), u)) return true;
      if (state === "idle" && opts && opts.trick && opts.trick[1] < K.lens[opts.trick[0]]) return true;
      if (state !== "idle") return false;
      const ev = happeningV(u, SLOT, 0.5, 5.5, S_EVENT, K.chance, 3, opts ? optsOf(opts, u).attention : 1);
      return ev[0] >= 0 && ev[1] >= 0 && ev[1] < K.lens[ev[0]] && ev[3] > 0 || cuteBusy(u, since, opts, S_CUTE, cute);
    }
    C.species[id] = { KEYS, stateTargets: (s, t, a, l, n, o) => targets(s, t + K.off, a, l, n, optsOf(o, t + K.off)), pose, uniforms, fullUniforms, mouth: mouthOf,
                      overlay, point, busy, gesturing: (t) => PANDA.gesturing(t + K.off), tricks: K.names, trickLens: K.lens, HELLO_S: X.HELLO_S, GOODBYE_S: X.GOODBYE_S,
                      council: true };
  }
  for (const [id, K] of LIST) makeOne(id, K);
  // For critter-music.js, which moves these same bodies to a beat.
  C.councilUtil = { L3, R3, O3, GL, GR, GG, HANDS, TURN: Object.fromEntries(LIST.map(([id, K]) => [id, K.turn])),
                    ARM: Object.fromEntries(LIST.map(([id, K]) => [id, { sh: K.sh, arm: K.arm }])) };

  /**
   * How a character is framed when its picture is `size` wide (CSS pixels, the
   * phone's dp): [zoom, how far up the middle of the frame moves]. They stand
   * where the animals sit, so in a small round window a whole figure would
   * leave a face a few pixels wide: under 200 the frame closes in, from the
   * waist up at 120 to the head and shoulders at 44. Hats stay inside it.
   */
  C.councilFrame = (size) => {
    const k = clamp(Math.log(200 / Math.max(size, 1)) / Math.log(200 / 44), 0, 1), z = 1 + 1.6 * k;
    return [z, Math.max(0, 0.945 - 1 / z)];
  };
})(typeof globalThis !== "undefined" ? globalThis : this);
