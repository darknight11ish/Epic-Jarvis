/**
 * The four cubs: the cat, the penguin, the axolotl and the dragon (the owner,
 * 2026-12-22: "Add all 4 animals ... make sure they have their own unique
 * really awesome animations").
 *
 * Loaded after critter-pose.js. Each sits on the red panda's skeleton - how it
 * listens, thinks, speaks, waits, sleeps and is stroked is the panda's own
 * pose, read at a clock of its own (OFF: whole seconds, so no two animals
 * blink, breathe or glance together) - and then its own body language is laid
 * on top here. The panda's own idle happenings and cute moments are switched
 * off (`plain`); what a cub does instead is only its own:
 *
 *   cat      washes its face, kneads, bats its orb, turns up one tail-tip
 *            question mark, slow-blinks at you; crouches, wiggles and pounces;
 *            tucks everything in and becomes a loaf.
 *   penguin  keeps its orb on its feet like an egg; waddles, flaps and hops,
 *            shakes itself dry, rocks the egg, bows; toboggans on its belly;
 *            turns a slow circle with its flippers out.
 *   axolotl  never sits: it hangs in water, gills rippling; flutters its gills,
 *            waves, wriggles, blows its orb up like a bubble; loops the loop;
 *            swims a lap round its space.
 *   dragon   wings: stretches them, puffs a ring of its state's light, guards
 *            its orb like treasure, sneezes a spark; flies; chases its tail.
 *
 * The rules are every animal's: nothing under Still or a serious moment,
 * smaller under calm, never while waiting on you or at an error, and the mouth
 * moves only with Atlas's real voice (so the dragon's puff leaves its nose).
 * The phone runs a line-for-line Kotlin copy (CubPose.kt).
 */
(function (root) {
  "use strict";
  const C = root.CritterPose, X = C.util;
  const { makePose, clamp, ease, rx, ry, rz, mul, apply, add, wave, bump, envAHR, happeningV, playingV, cuteAt,
          cuteBusy, cuteOf, cuteQuiet, focusOf, focusEndOf, petOf, optsOf, mods, noise, fullTurn, overlayAt, invRow, TAU,
          switchE, extrasOf, pandaWake, pandaHalf, S_CUTE, S_EVENT,
          breathWave, lifeOf, settleAt, above, headLook, sitting, tailLife, N_LIFE, N_BREATH } = X;
  const PANDA = C.species.redpanda;

  // What a cub's pose has besides the panda's: the whole body turned (turn),
  // tipped forward (tip) and carried (posX, posY, posZ); its feet; its wings,
  // flippers or gills (fanL, fanR: 0 folded .. 1 wide) and the glow of a trick.
  const OWN = ["turn", "tip", "posX", "posY", "posZ", "footL", "footR", "footOut", "hang", "fanL", "fanR", "glow", "live"];
  const KEYS = PANDA.KEYS.concat(OWN);
  const HALF = Object.assign({}, pandaHalf);
  for (const k of ["fanL", "fanR", "footL", "footR", "hang"]) HALF[k] = [0.2, 1];
  // The whole-body turn settles round the short way (critter-pose.js's CUT).
  const SEAT_Y = -0.90;
  // (`live`: how much of "Alive at rest" there is - it also lifts the tail's wave
  // up and down the picture, where it shows, as well as round behind; TAIL_UP.)
  const TAIL_UP = 0.13;

  const SLOT = 16;
  /** The kind and seconds of a happening asked for by hand (`trick`, the host's), or null. */
  function trickOf(o, t, lens) {
    if (!o.trick || o.trick[0] < 0 || o.trick[0] >= lens.length) return null;
    const x = t - o.trick[1];
    return x >= 0 && x < lens[o.trick[0]] ? [o.trick[0], x] : null;
  }

  /* ---- the cat ------------------------------------------------------- */
  const CAT = {
    off: 640, names: ["Wash", "Knead", "Bat the orb", "Tail question", "Slow blink", "Pounce", "Loaf"],
    kinds: [18, 22, 22, 20, 18], lens: [5.2, 5.0, 4.6, 3.2, 3.4, 4.8, 8.0],
    rest(P, state, t, m) {
      const sw = m[2];
      if (state === "thinking") {
        // The orb drifts in a small circle, out of reach, and it watches; the
        // tail keeps time like a clock.
        const a = X.phaseOf(t, 256);
        P.orbX += 0.10 * sw * Math.cos(a); P.orbY += 0.05 * sw * Math.sin(a);
        P.lookX = 0.7 * sw * Math.cos(a); P.lookY = -0.45 + 0.3 * sw * Math.sin(a);
        P.pawLy -= 0.10; P.pawRy -= 0.10; P.pawLz += 0.04; P.pawRz += 0.04;
        P.tailCurl = 0.25;
        const s = sw * 0.55, w = (d) => s * wave(t - d, 512, 0);
        P.tailSwing = w(0); P.tail2 = w(0.12); P.tail3 = w(0.24); P.tail4 = w(0.36); P.tail5 = w(0.48);
      } else if (state === "listening") {
        P.tailCurl = 0.35; P.tail5 += 0.35 * m[3];
      }
    },
    // Alive at rest: the tail never quite settles, its tip curling and
    // uncurling, and an ear turns now and then to something you cannot hear.
    live(P, state, t, a, late) {
      tailLife(P, t, 1.1 * a);
      P.tailCurl -= a * (0.14 + 0.12 * noise(t, N_LIFE + 7, 8)); P.tail5 += a * 0.55 * noise(t, N_LIFE + 8, 2);
      P.earTwL += a * 0.34 * above(noise(t, N_LIFE + 9, 2)); P.earTwR -= a * 0.34 * above(noise(t, N_LIFE + 10, 2));
      P.headRoll += a * 0.030 * noise(t, N_LIFE + 11, 8);
    },
    act(P, k, x, w, t) {
      if (k === 0) {
        // Washes: three small licks at a lifted paw, then over the ear, twice.
        const e = w * envAHR(x, 0.6, 3.6, 0.8), rub = w * envAHR(x - 1.9, 0.4, 2.0, 0.5), s = Math.sin(TAU * 1.15 * (x - 1.9));
        P.pawRx += (0.10 - P.pawRx) * e + rub * (0.30 + 0.05 * s); P.pawRy += (0.72 - P.pawRy) * e + rub * (0.32 + 0.14 * s);
        P.pawRz += (-0.62 - P.pawRz) * e + rub * 0.12;
        P.headPitch -= e * (0.12 + 0.05 * (1 - rub) * Math.sin(TAU * 1.8 * x)); P.headRoll += rub * (0.20 + 0.05 * s);
        P.earR -= rub * (0.7 + 0.5 * s); P.eyeL *= 1 - 0.75 * e; P.eyeR *= 1 - 0.85 * e;
      } else if (k === 1) {
        // Kneads: one paw and then the other, pressing down and forward.
        const e = w * envAHR(x, 0.6, 3.4, 0.9), s = Math.sin(TAU * 0.95 * x);
        P.orbY += 0.16 * e; P.orbZ -= 0.02 * e;
        P.pawLy += e * (-0.13 + 0.10 * s); P.pawRy += e * (-0.13 - 0.10 * s); P.pawLz -= e * (0.10 + 0.06 * s); P.pawRz -= e * (0.10 - 0.06 * s);
        P.bodyRoll += 0.035 * e * s; P.headRoll -= 0.05 * e * s; P.headPitch -= 0.05 * e;
        P.eyeL *= 1 - 0.7 * e; P.eyeR *= 1 - 0.7 * e; P.earL -= 0.15 * e; P.earR -= 0.15 * e;
      } else if (k === 2) {
        // Bats its orb: it swings like a toy on a string, tapped back each way.
        const e = w * envAHR(x, 0.4, 3.2, 0.9), s = Math.sin(TAU * 0.75 * x), hit = Math.max(0, s), hitL = Math.max(0, -s);
        P.orbX += 0.20 * e * s; P.orbY += e * (0.20 + 0.10 * s * s); P.orbZ -= 0.10 * e;
        P.pawRx += 0.10 * e * hit; P.pawRy += e * (0.05 + 0.26 * hit); P.pawRz -= 0.12 * e * hit;
        P.pawLx -= 0.10 * e * hitL; P.pawLy += e * (0.05 + 0.26 * hitL); P.pawLz -= 0.12 * e * hitL;
        P.lookX += (0.8 * s - P.lookX) * e; P.lookY += (-0.3 - P.lookY) * e; P.headYaw += 0.16 * e * s; P.headRoll += 0.08 * e * s; P.brow += 0.2 * e;
      } else if (k === 3) {
        // The tail comes up and its tip curls over: a question mark.
        const e = w * envAHR(x, 0.8, 1.3, 0.9);
        P.tailCurl -= 0.75 * e; P.tail4 -= 0.5 * e; P.tail5 -= 1.5 * e; P.headRoll += 0.16 * e; P.brow += 0.25 * e; P.earL += 0.4 * e;
      } else if (k === 4) {
        // A slow blink, straight at you: how a cat says it is content.
        const e = w * envAHR(x, 0.5, 1.9, 0.8), b = envAHR(x - 0.5, 0.7, 0.5, 0.8);
        P.lookX -= P.lookX * e; P.lookY -= P.lookY * e; P.headYaw -= P.headYaw * e; P.headPitch += 0.04 * e;
        P.eyeL *= 1 - 0.97 * w * b; P.eyeR *= 1 - 0.97 * w * b;
      } else if (k === 5) {
        // Crouches, wiggles, and pounces on its orb, which hops away and back.
        const c = w * envAHR(x, 0.7, 1.2, 0.25), hop = w * bump((x - 2.0) / 0.75), land = w * envAHR(x - 2.55, 0.12, 0.7, 0.9);
        P.lean += 0.26 * c + 0.12 * land; P.posY -= 0.05 * c + 0.03 * land; P.headPitch += 0.18 * c; P.earL += 0.7 * c; P.earR += 0.7 * c; P.eyeL += 0.14 * c; P.eyeR += 0.14 * c;
        P.bodyRoll += 0.075 * w * envAHR(x - 0.8, 0.3, 0.7, 0.2) * Math.sin(TAU * 2.4 * x); P.tailCurl -= 0.5 * c;
        P.orbY += 0.05 * c + 0.36 * w * bump((x - 2.1) / 1.1); P.orbZ -= 0.10 * (c + land);
        P.posY += 0.20 * hop; P.posZ -= 0.10 * hop; P.tip += 0.16 * hop; P.footL += 0.05 * hop; P.footR += 0.05 * hop;
        P.pawLy += 0.30 * hop; P.pawRy += 0.30 * hop; P.pawLx -= 0.12 * hop; P.pawRx += 0.12 * hop; P.pawLz -= 0.14 * hop; P.pawRz -= 0.14 * hop;
        P.lookX -= P.lookX * c; P.lookY += (-0.6 - P.lookY) * c + 0.9 * w * bump((x - 2.1) / 1.1);
      } else {
        // The loaf: paws tucked, everything in, the orb warm underneath.
        const e = w * envAHR(x, 1.4, 4.9, 1.6);
        P.posY -= 0.05 * e; P.pawLx += 0.02 * e; P.pawRx -= 0.02 * e; P.pawLy -= 0.17 * e; P.pawRy -= 0.17 * e; P.pawLz += 0.18 * e; P.pawRz += 0.18 * e;
        P.orbY += 0.14 * e; P.orbZ -= 0.10 * e; P.footOut -= 0.05 * e; P.footL -= 0.02 * e; P.footR -= 0.02 * e;
        P.tailCurl += (1 - P.tailCurl) * e; P.headPitch -= 0.10 * e; P.breath += 0.015 * e; P.eyeL *= 1 - 0.72 * e; P.eyeR *= 1 - 0.72 * e; P.earL -= 0.2 * e; P.earR -= 0.2 * e;
      }
    },
  };

  /* ---- the penguin --------------------------------------------------- */
  const PENGUIN = {
    off: 1411, names: ["Waddle", "Flap and hop", "Shake dry", "Rock the egg", "Bow", "Belly slide", "Slow turn"],
    kinds: [26, 18, 16, 22, 18], lens: [4.6, 3.2, 2.6, 4.4, 3.4, 5.2, 7.0],
    rest(P, state, t, m) {
      // Its orb is its egg, on its feet - lifted between its flippers to think.
      const up = state === "thinking" ? 1 : state === "approval" ? 0.45 : 0, sw = m[2];
      P.orbX = 0; P.orbY = 0.135 + (P.orbY - 0.135) * up; P.orbZ = -0.47 - 0.10 * up; P.orbR = Math.max(P.orbR, 0.105);
      const f = { idle: 0.06, listening: 0.30, thinking: 0, speaking: 0.18, approval: 0.10, standby: 0, error: 0.02, banked: 0 }[state];
      P.fanL = f + sw * 0.03 * wave(t, 205, 0); P.fanR = f + sw * 0.03 * wave(t, 205, 1.2);
      if (state === "thinking") {
        const r = sw * wave(t, 256, 0);   // heel to toe
        P.lean += 0.05 * r; P.footL += 0.012 * (1 - r); P.footR += 0.012 * (1 - r); P.bodyRoll += 0.02 * sw * wave(t, 128, 0);
      } else if (state === "speaking") {
        P.fanR += 2.0 * (P.pawRy - 0.30);   // the panda's lifted paw, as a flipper
      }
    },
    // Alive at rest: it never stands quite still - it rocks from foot to foot,
    // a flipper easing out on the high side for balance.
    live(P, state, t, a, late, b, orbY) {
      const r = (d) => breathWave(t - d, 118, N_LIFE + 7);
      P.orbY = orbY + a * 0.006 * late;   // (its egg stays on its feet)
      P.bodyRoll += a * 0.030 * r(0); P.headRoll -= a * 0.030 * r(0.45);
      P.footL += a * 0.022 * above(r(0)); P.footR += a * 0.022 * above(-r(0));
      P.fanL += a * (0.07 * late + 0.16 * above(r(0.3)) + 0.05 * noise(t, N_LIFE + 8, 4)); P.fanR += a * (0.07 * late + 0.16 * above(-r(0.3)) + 0.05 * noise(t, N_LIFE + 9, 4));
      tailLife(P, t, 0.7 * a);
    },
    act(P, k, x, w, t) {
      const S = (f) => Math.sin(TAU * f * x);
      if (k === 0) {
        // Waddles a few steps out and back, rocking from foot to foot.
        const e = w * envAHR(x, 0.5, 3.2, 0.7), s = S(1.5);
        P.bodyRoll += 0.13 * e * s; P.headRoll -= 0.10 * e * s; P.footL += 0.09 * e * Math.max(0, s); P.footR += 0.09 * e * Math.max(0, -s);
        P.posX += 0.17 * w * Math.sin(TAU * clamp((x - 0.3) / 4.0, 0, 1)); P.turn += 0.22 * w * Math.cos(TAU * clamp((x - 0.3) / 4.0, 0, 1)) * envAHR(x, 0.6, 3.0, 0.8);
        P.fanL += 0.30 * e; P.fanR += 0.30 * e; P.orbY += 0.02 * e * Math.abs(s);
      } else if (k === 1) {
        // Flaps hard, and gets about as far off the ground as you would expect.
        const e = w * envAHR(x, 0.3, 1.5, 0.6), f = 0.5 + 0.5 * S(4.2), h = w * bump((x - 1.0) / 0.55) + 0.7 * w * bump((x - 1.65) / 0.5);
        P.fanL += e * (0.30 + 0.65 * f); P.fanR += e * (0.30 + 0.65 * f); P.posY += 0.14 * h; P.footL += -0.03 * h; P.footR += -0.03 * h;
        P.breath -= 0.02 * h; P.headPitch += 0.14 * e; P.brow += 0.3 * e; P.orbY -= 0.10 * h;
      } else if (k === 2) {
        // Shakes itself dry: a quick turn-and-turn that runs down from the head.
        const e = w * envAHR(x, 0.25, 1.1, 0.7), s = S(4.5), s2 = Math.sin(TAU * 4.5 * (x - 0.07));
        P.headRoll += 0.16 * e * s; P.headYaw += 0.12 * e * s; P.turn += 0.10 * e * s2; P.fanL += e * (0.34 + 0.12 * s2); P.fanR += e * (0.34 - 0.12 * s2);
        P.eyeL *= 1 - 0.85 * e; P.eyeR *= 1 - 0.85 * e;
      } else if (k === 3) {
        // Looks down and rocks its egg, side to side.
        const e = w * envAHR(x, 0.8, 2.5, 0.9), s = S(0.55);
        P.headPitch -= 0.26 * e; P.lookX += (0.4 * s - P.lookX) * e; P.lookY += (-0.9 - P.lookY) * e; P.orbX += 0.07 * e * s; P.bodyRoll += 0.05 * e * s;
        P.fanL += 0.16 * e; P.fanR += 0.16 * e; P.lean += 0.05 * e; P.eyeL *= 1 - 0.35 * e; P.eyeR *= 1 - 0.35 * e; P.glow += 0.4 * e;
      } else if (k === 4) {
        // A small proud bow, chest out first.
        const u = w * bump(x / 1.0), d = w * envAHR(x - 0.9, 0.5, 0.6, 0.9);
        P.headPitch += 0.16 * u - 0.10 * d; P.breath += 0.03 * u; P.lean += 0.30 * d - 0.05 * u; P.fanL += 0.5 * d; P.fanR += 0.5 * d; P.eyeL *= 1 - 0.8 * d; P.eyeR *= 1 - 0.8 * d;
      } else if (k === 5) {
        // Flops onto its belly, slides round in a circle, and pops back up.
        const d = w * envAHR(x, 0.7, 3.1, 0.8);
        P.tip += 1.18 * d; P.headPitch += 0.80 * d; P.posY += -0.10 * d + 0.16 * w * bump(x / 0.7) + 0.12 * w * bump((x - 3.9) / 0.8);
        P.turn += fullTurn(x, 0.7, 3.0, 5.2, w); P.posZ += 0.30 * d;
        P.fanL += d * (0.55 + 0.10 * S(1.3)); P.fanR += d * (0.55 - 0.10 * S(1.3)); P.footL += 0.05 * d * S(1.6); P.footR -= 0.05 * d * S(1.6);
        P.brow += 0.4 * d; P.lookX -= P.lookX * d; P.lookY += (0.3 - P.lookY) * d; P.orbY += (0.62 - P.orbY) * d; P.orbZ -= 0.17 * d;
      } else {
        // A slow turn on the spot, flippers out, showing off.
        const e = w * envAHR(x, 0.8, 4.8, 1.2), s = S(1.6);
        P.turn += fullTurn(x, 0.8, 5.0, 7.0, w); P.bodyRoll += 0.07 * e * s; P.footL += 0.06 * e * Math.max(0, s); P.footR += 0.06 * e * Math.max(0, -s); P.fanL += 0.45 * e; P.fanR += 0.45 * e; P.headPitch += 0.10 * e;
      }
    },
  };

  /* ---- the axolotl --------------------------------------------------- */
  const AXOLOTL = {
    off: 2203, names: ["Gill flutter", "Wave", "Wriggle", "Bubble", "Peek", "Loop the loop", "Swim a lap"],
    kinds: [26, 18, 20, 20, 16], lens: [3.2, 3.6, 4.0, 4.6, 3.8, 4.2, 6.4],
    rest(P, state, t, m) {
      // It hangs in water: a slow rise and fall, a slow drift, feet trailing.
      // Waiting on you, or something wrong: all but still.
      const sw = m[2] * (state === "approval" || state === "error" ? 0.35 : 1), a = state === "standby" ? 0.5 : 1;
      P.posY += (state === "standby" ? 0.02 : 0.10) + 0.035 * a * sw * wave(t, 171, 0); P.posX += 0.022 * a * sw * wave(t, 98, 1.0);
      P.bodyRoll += 0.035 * a * sw * wave(t, 128, 0.5); P.tip += 0.05 + 0.03 * a * sw * wave(t, 171, 1.3);
      P.hang += 0.055 + 0.02 * sw * wave(t, 171, 2.0); P.footL += 0.018 * sw * wave(t, 256, 0); P.footR += 0.018 * sw * wave(t, 256, 2.6);
      P.pawLx -= 0.05; P.pawRx += 0.05;
      // The gills sway always, and open with its attention.
      const g = { idle: 0.25, listening: 1.0, thinking: 0.35, speaking: 0.5, approval: 0.85, standby: -0.35, error: -0.2, banked: -0.15 }[state];
      P.earL = g + 0.16 * sw * wave(t, 299, 0); P.earR = g + 0.16 * sw * wave(t, 299, 0.9);
      const s = (d) => sw * (0.5 * wave(t - d, 230, 0));   // the finned tail never stops
      P.tailSwing += s(0); P.tail2 += s(0.2); P.tail3 += s(0.4); P.tail4 += s(0.6); P.tail5 += s(0.8); P.tailCurl = 0.10 + 0.05 * sw * wave(t, 87, 0);
      if (state === "listening") P.glow += 0.5; else if (state === "thinking") P.glow += 0.35 + 0.25 * sw * wave(t, 424, 0);
    },
    // Alive at rest: hung in water, nothing about it moves as one piece. The
    // swell lifts the body; the arms and feet are dragged after it, floating up
    // as it sinks; it drifts, banks into the drift and turns a little with it;
    // the gills ripple one behind another (uFan, axolotl.sksl's gills()) and a
    // wave runs all the way down the tail.
    afloat: true,
    live(P, state, t, a, late, b) {
      const up = (d) => wave(t - d, 171, 0) * (1 + 0.25 * noise(t - d, N_LIFE, 16)), drag = (d) => 0.75 * (up(d + 0.9) - up(d));
      const x = (d) => settleAt(t - d, N_LIFE + 1), z = settleAt(t, N_LIFE + 2), bz = N_LIFE + 3;
      P.posY += a * 0.024 * up(0); P.posX += a * 0.040 * x(0); P.posZ += a * 0.050 * z;
      P.bodyRoll += a * (0.055 * x(0.5) + 0.020 * z); P.turn += a * (0.15 * x(0.8) + 0.12 * noise(t, N_LIFE + 4, 8)); P.tip += a * 0.045 * up(0.8);
      P.headRoll -= a * 0.050 * x(1.0); P.headYaw -= a * 0.05 * x(0.4); P.headPitch += a * (0.040 * up(0.5) + 0.012 * late); P.breath += a * 0.012 * b;
      const arm = (d, n) => 0.062 * drag(d) + 0.036 * noise(t, n, 4);
      P.pawLy += a * (0.075 + arm(0.15, bz + 2)); P.pawRy += a * (0.075 + arm(0.40, bz + 3));
      P.pawLx -= a * (0.080 + 0.050 * drag(0.35) + 0.030 * noise(t, bz + 4, 4)); P.pawRx += a * (0.080 + 0.050 * drag(0.60) + 0.030 * noise(t, bz + 5, 4));
      P.pawLz += a * 0.035 * noise(t, bz + 6, 4); P.pawRz += a * 0.035 * noise(t, bz + 7, 4);
      P.footL += a * (0.034 * drag(0.3) + 0.032 * breathWave(t, 190, bz + 8)); P.footR += a * (0.034 * drag(0.5) - 0.032 * breathWave(t - 0.4, 190, bz + 8)); P.footOut += a * 0.014 * (1 + drag(0.4));
      P.orbY += a * 0.016 * up(0.7); P.orbX -= a * 0.016 * x(0.6);
      const g = (d) => breathWave(t - d, 205, bz + 10);
      P.earL += a * (0.26 * g(0) + 0.30 * drag(0.3)); P.earR += a * (0.26 * g(0.5) + 0.30 * drag(0.45));
      P.earTwL += a * 0.16 * g(0.9); P.earTwR -= a * 0.16 * g(1.3);
      P.fanL += a * g(0.3); P.fanR += a * g(1.5);
      const w = (d) => a * (0.42 * breathWave(t - d, 180, bz + 11) - 0.12 * x(0.6 + d));
      P.tailSwing += w(0); P.tail2 += w(0.45); P.tail3 += w(0.9); P.tail4 += w(1.35); P.tail5 += w(1.8);
      P.tailCurl += a * 0.09 * (1 + noise(t, bz + 13, 4));
    },
    act(P, k, x, w, t) {
      const S = (f, d) => Math.sin(TAU * f * (x - (d || 0)));
      if (k === 0) {
        // The gills flare and ripple, lit from inside.
        const e = w * envAHR(x, 0.5, 1.7, 0.9);
        P.earL += e * (0.6 + 0.35 * S(2.2)); P.earR += e * (0.6 + 0.35 * S(2.2, 0.12)); P.glow += 1.1 * e; P.headPitch += 0.08 * e; P.brow += 0.3 * e;
      } else if (k === 1) {
        const e = w * envAHR(x, 0.5, 2.1, 0.9), s = S(1.4);
        P.pawRx += e * (0.17 + 0.07 * s); P.pawRy += 0.36 * e; P.pawRz += 0.08 * e; P.headRoll -= 0.16 * e; P.bodyRoll -= 0.06 * e; P.lookX -= P.lookX * e; P.lookY -= P.lookY * e; P.footR += 0.05 * e;
      } else if (k === 2) {
        // A wriggle that starts at the head and runs out through the tail.
        const e = w * envAHR(x, 0.5, 2.5, 0.9);
        P.headRoll += 0.20 * e * S(1.3); P.bodyRoll -= 0.16 * e * S(1.3, 0.1); P.posX += 0.05 * e * S(1.3, 0.05);
        P.tailSwing += 1.0 * e * S(1.3, 0.2); P.tail2 += 1.1 * e * S(1.3, 0.28); P.tail3 += 1.2 * e * S(1.3, 0.36); P.tail4 += 1.3 * e * S(1.3, 0.44); P.tail5 += 1.4 * e * S(1.3, 0.52);
        P.earL += 0.3 * e * S(1.3, 0.1); P.earR -= 0.3 * e * S(1.3, 0.1); P.footL += 0.05 * e * S(1.3); P.footR -= 0.05 * e * S(1.3);
      } else if (k === 3) {
        // Its orb swells between its hands like a bubble, wobbles, and settles.
        const e = w * envAHR(x, 1.7, 1.2, 0.9), j = e * 0.05 * S(2.4);
        P.orbR *= 1 + 1.15 * e + j; P.orbY += 0.12 * e; P.orbZ -= 0.16 * e; P.orbGlow -= 0.15 * e;
        P.pawLx -= 0.13 * e; P.pawRx += 0.13 * e; P.pawLy += 0.12 * e; P.pawRy += 0.12 * e; P.pawLz -= 0.12 * e; P.pawRz -= 0.12 * e;
        P.lookX -= P.lookX * e; P.lookY += (-0.7 - P.lookY) * e; P.headPitch += 0.05 * e; P.eyeL += 0.18 * e; P.eyeR += 0.18 * e; P.brow += 0.4 * e;
      } else if (k === 4) {
        // Sinks almost out of sight, and floats back up to see if you noticed.
        const e = w * envAHR(x, 0.9, 0.9, 1.3);
        P.posY -= 0.62 * e; P.eyeL += 0.1 * e; P.eyeR += 0.1 * e; P.lookY += 0.6 * e; P.headPitch += 0.10 * e; P.pawLy += 0.18 * e; P.pawRy += 0.18 * e;
      } else if (k === 5) {
        // Loops the loop, tail last.
        const e = w * envAHR(x, 0.5, 2.6, 0.9);
        P.tip += fullTurn(x, 0.6, 2.5, 4.2, w); P.posZ += 0.55 * e; P.posY += 0.10 * w * bump((x - 0.6) / 2.6) - 0.05 * w * bump(x / 0.7); P.pawLy += 0.12 * e; P.pawRy += 0.12 * e; P.pawLx -= 0.08 * e; P.pawRx += 0.08 * e;
        P.earL -= 0.7 * e; P.earR -= 0.7 * e; P.hang += 0.05 * e; P.brow += 0.3 * e;
      } else {
        // A lap of its space: off to one side, round behind, and home.
        const u = ease((x - 0.3) / 5.6), a = TAU * u, e = w * envAHR(x, 0.6, 4.8, 0.9);
        P.posX += 0.40 * w * Math.sin(a); P.posZ += 0.75 * w * (1 - Math.cos(a)) * 0.5; P.posY += 0.10 * w * Math.sin(2 * a) + 0.05 * e;
        P.turn -= 0.85 * w * Math.cos(a) * e; P.tip += 0.45 * e; P.headPitch += 0.35 * e; P.bodyRoll -= 0.14 * e * Math.sin(a + 0.6);
        const s = (d) => 0.9 * e * S(1.2, d); P.tailSwing += s(0); P.tail2 += s(0.1); P.tail3 += s(0.2); P.tail4 += s(0.3); P.tail5 += s(0.4); P.footL += 0.06 * e * S(1.2); P.footR -= 0.06 * e * S(1.2); P.earL -= 0.4 * e; P.earR -= 0.4 * e;
      }
    },
  };

  /* ---- the dragon ---------------------------------------------------- */
  const DRAGON = {
    off: 3001, names: ["Stretch wings", "Puff a ring", "Guard the orb", "Sneeze", "Wing shrug", "Fly", "Chase its tail"],
    kinds: [20, 24, 20, 14, 22], lens: [3.8, 3.6, 5.0, 3.0, 2.2, 5.4, 4.6],
    rest(P, state, t, m) {
      const sw = m[2], f = { idle: 0.10, listening: 0.45, thinking: 0.18, speaking: 0.30, approval: 0.38, standby: -0.05, error: 0.02, banked: 0 }[state];
      P.fanL = f + 0.035 * sw * wave(t, 256, 0); P.fanR = f + 0.035 * sw * wave(t, 256, 0.4); P.tailCurl -= 0.1;
      if (state === "thinking") {
        // It warms the orb with its breath: a slow glow at its nose, and the
        // orb answers a moment later.
        const b = 0.5 + 0.5 * wave(t, 205, 0), b2 = 0.5 + 0.5 * wave(t - 0.5, 205, 0);
        P.glow += 0.9 * sw * b * b; P.orbGlow += 0.25 * sw * b2 * b2; P.orbY -= 0.05; P.orbZ -= 0.03;
      }
    },
    // Alive at rest: its wings breathe - opening on the breath, one a little
    // after the other, and easing out on the high side - and its tail is slow
    // and heavy.
    live(P, state, t, a, late) {
      const s = settleAt(t - 0.3, N_LIFE);
      P.fanL += a * (0.06 + 0.11 * late + 0.10 * above(s) + 0.05 * noise(t, N_LIFE + 7, 4)); P.fanR += a * (0.06 + 0.11 * breathWave(t - 0.5, 256, N_BREATH) + 0.10 * above(-s) + 0.05 * noise(t, N_LIFE + 8, 4));
      tailLife(P, t, 1.2 * a); P.tailCurl -= a * (0.08 + 0.07 * noise(t, N_LIFE + 9, 8));
    },
    act(P, k, x, w, t) {
      const S = (f) => Math.sin(TAU * f * x);
      if (k === 0) {
        const e = w * envAHR(x, 0.9, 1.2, 1.1);
        P.fanL += 0.95 * e + 0.05 * e * S(3); P.fanR += 0.95 * e + 0.05 * e * S(3); P.lean -= 0.08 * e; P.headPitch += 0.14 * e; P.eyeL *= 1 - 0.6 * e; P.eyeR *= 1 - 0.6 * e; P.breath += 0.03 * e; P.earL -= 0.3 * e; P.earR -= 0.3 * e;
      } else if (k === 1) {
        // A breath in, chin up, and out through the nose: a ring of light
        // (the host draws the ring - see fx()).
        const i = w * envAHR(x, 0.8, 0.2, 0.3), o = w * envAHR(x - 0.9, 0.5, 0.8, 1.0);
        P.breath += 0.035 * i - 0.015 * o; P.headPitch += 0.16 * i + 0.10 * o; P.lean -= 0.04 * i - 0.03 * o; P.glow += 1.3 * o; P.eyeL *= 1 - 0.4 * o; P.eyeR *= 1 - 0.4 * o; P.lookY += 0.7 * o; P.fanL += 0.15 * i; P.fanR += 0.15 * i;
      } else if (k === 2) {
        // Mine: hugs its orb, tail round it, and looks both ways.
        const e = w * envAHR(x, 0.7, 3.3, 0.9), s = Math.sin(TAU * clamp((x - 0.7) / 3.2, 0, 1));
        P.orbY += 0.05 * e; P.orbZ += 0.03 * e; P.pawLx += 0.03 * e; P.pawRx -= 0.03 * e; P.pawLy += 0.03 * e; P.pawRy += 0.03 * e; P.pawLz -= 0.06 * e; P.pawRz -= 0.06 * e;
        P.tailCurl += (1 - P.tailCurl) * e; P.lean += 0.08 * e; P.headYaw += (0.42 * s - P.headYaw) * e; P.lookX += (0.9 * s - P.lookX) * e; P.lookY -= P.lookY * e;
        P.eyeL *= 1 - 0.42 * e; P.eyeR *= 1 - 0.42 * e; P.brow -= 0.2 * e; P.fanL += 0.35 * e; P.fanR += 0.35 * e;
      } else if (k === 3) {
        // It is coming... it is coming... and out: one spark, and its wings pop open.
        const a = w * envAHR(x, 1.0, 0.15, 0.12), z = w * envAHR(x - 1.2, 0.07, 0.12, 0.9);
        P.headPitch += 0.20 * a - 0.30 * z; P.lean += -0.06 * a + 0.12 * z; P.eyeL *= 1 - 0.8 * Math.max(a, z); P.eyeR *= 1 - 0.8 * Math.max(a, z); P.earL -= 0.5 * a - 0.5 * z; P.earR -= 0.5 * a - 0.5 * z;
        P.fanL += 0.1 * a + 0.9 * z; P.fanR += 0.1 * a + 0.9 * z; P.posY += 0.05 * z; P.glow += 1.6 * z; P.orbGlow += 0.5 * z;
      } else if (k === 4) {
        const e = w * bump(x / 0.8) + 0.7 * w * bump((x - 0.8) / 0.8); P.fanL += 0.45 * e; P.fanR += 0.45 * e; P.posY += 0.012 * e;
      } else if (k === 5) {
        // Flies: a crouch, a jump, wings beating, a hover that sways, and down.
        const c = w * bump(x / 0.7), e = w * envAHR(x - 0.55, 0.9, 2.4, 1.0), b = S(2.6), land = w * bump((x - 4.75) / 0.6);
        P.posY += -0.05 * c - 0.03 * land + e * (0.27 + 0.03 * -b); P.posZ += 0.55 * e; P.posX += 0.10 * e * S(0.36); P.bodyRoll += 0.09 * e * S(0.36);
        P.fanL += e * (0.25 + 0.80 * b); P.fanR += e * (0.25 + 0.80 * b); P.hang += 0.05 * e; P.footL -= 0.02 * e; P.footR -= 0.02 * e; P.tip += 0.12 * e; P.tailCurl -= 0.5 * e; P.headPitch += 0.06 * e; P.brow += 0.4 * e; P.lookX -= 0.6 * P.lookX * e;
      } else {
        // Sees its own tail, and goes after it: once round, twice as surprised.
        const see = w * envAHR(x, 0.4, 0.6, 0.3), e = w * envAHR(x - 0.9, 0.3, 2.0, 0.6);
        P.lookX += (1 - P.lookX) * see; P.lookY += (-0.6 - P.lookY) * see; P.headYaw += 0.35 * see + 0.35 * e; P.turn += fullTurn(x, 1.0, 2.5, 4.6, w);
        P.tailCurl -= 0.5 * e; P.fanL += 0.35 * e; P.fanR += 0.35 * e; P.footL += 0.06 * e * Math.max(0, S(2.2)); P.footR += 0.06 * e * Math.max(0, -S(2.2)); P.posY += 0.03 * e * Math.abs(S(2.2)); P.brow += 0.35 * (see + e);
      }
    },
  };

  /** A point's place once the whole body is turned, tipped and carried. */
  function carry(P) {
    const W = mul(ry(-P.turn), rx(-P.tip)), pivot = [0, SEAT_Y + 0.42, 0], to = [P.posX, pivot[1] + P.posY, P.posZ];
    return { W, at: (v) => add(to, apply(W, [v[0] - pivot[0], v[1] - pivot[1], v[2] - pivot[2]])) };
  }

  function makeCub(id, K, cam, flippers) {
    function targets(state, t, amp, look, since, o) {
      if (typeof since !== "number") since = 1e9;
      o = optsOf(o, t);
      const P = PANDA.stateTargets(state, t, amp, look, since, Object.assign({}, o, { plain: 1, cute: 0 }));
      for (const k of OWN) P[k] = 0;
      const m = mods(o);
      K.rest(P, state, t, m);
      // Alive at rest (critter-pose.js): what every one of them does, then its own.
      const a = lifeOf(state, o);
      P.live = a;
      if (a > 0) {
        const b = breathWave(t, 256, N_BREATH), late = breathWave(t - 0.35, 256, N_BREATH), orbY = P.orbY;
        if (!K.afloat) {
          sitting(P, state, t, o, a, b, late);
          const s = settleAt(t, N_LIFE); P.footL += a * 0.012 * above(s); P.footR += a * 0.012 * above(-s);
        }
        else P.twist += a * 0.10 * headLook(state, t - 0.45, o);
        K.live(P, state, t, a, late, b, orbY);
      }
      // Its own happenings, one a slot, thinned while Atlas is not being used;
      // none in a focus session, while stroked, or over a cute moment.
      const by = trickOf(o, t, K.lens);
      if (state === "idle") {
        const cu = cuteAt(t, since, S_CUTE, [K.lens[5], K.lens[6]]), cw = cu[0] >= 0 ? cuteOf(o) : 0;
        const ev = happeningV(t, SLOT, 0.5, 5.5, S_EVENT, 0.7, K.kinds, o.attention);
        const w = m[0] * (1 - focusOf(o)) * (1 - focusEndOf(t, o)) * (1 - petOf(o));
        // One asked for by hand: whatever was playing gives way to it.
        const own = by ? 1 - cuteQuiet(by[1], K.lens[by[0]]) : 1;
        if (by) K.act(P, by[0], by[1], w, t);
        {
          if (cw * own > 0) K.act(P, 5 + cu[0], cu[1], cw * own, t);
          const q = own * w * ev[3] * (1 - cw * (cu[0] >= 0 ? cuteQuiet(cu[1], K.lens[5 + cu[0]]) : 0));
          if (ev[0] >= 0 && ev[1] >= 0 && q > 0 && ev[1] < K.lens[ev[0]]) K.act(P, ev[0], ev[1], q, t);
        }
      }
      return P;
    }
    const inner = makePose(targets, KEYS, HALF, pandaWake);
    function pose(state, prev, since, t, amp, look, hist, opts) {
      const o = Object.assign({}, optsOf(opts, t + K.off));
      if (opts && opts.trick) o.trick = [opts.trick[0], t + K.off - opts.trick[1]];
      return inner(state, prev, since, t + K.off, amp, look, hist, o);
    }
    function uniforms(P, mouth) {
      let Q = P;
      if (flippers) {
        // A flipper swings from the shoulder, down by the side to straight out and up.
        const at = (s, f) => { const a = -1.28 + 1.75 * f; return [s * (0.29 + 0.31 * Math.cos(a)), 0.46 + 0.31 * Math.sin(a), -0.07 - 0.06 * Math.max(0, f)]; };
        const L = at(-1, P.fanL), R = at(1, P.fanR), h = clamp((P.orbY - 0.135) / 0.445, 0, 1);
        const mixTo = (v, x, y, z) => [v[0] + (x - v[0]) * h, v[1] + (y - v[1]) * h, v[2] + (z - v[2]) * h];
        const a = mixTo(L, -0.16, P.orbY - 0.02, P.orbZ + 0.04), b = mixTo(R, 0.16, P.orbY - 0.02, P.orbZ + 0.04);
        Q = Object.assign({}, P, { pawLx: a[0], pawLy: a[1], pawLz: a[2], pawRx: b[0], pawRy: b[1], pawRz: b[2] });
      }
      const U = PANDA.uniforms(Q, mouth), { W, at } = carry(P);
      const turn = (R0, R1, R2) => { U[R0] = apply(W, U[R0]); U[R1] = apply(W, U[R1]); U[R2] = apply(W, U[R2]); };
      turn("uBodyR0", "uBodyR1", "uBodyR2"); turn("uHeadR0", "uHeadR1", "uHeadR2");
      for (const k of ["uBodyPos", "uNeck", "uShL", "uShR", "uPawL", "uPawR"]) U[k] = at(U[k]);
      for (const k of ["uOrb", "uTail0", "uTail1", "uTail2", "uTail3", "uTail4", "uTail5"]) U[k] = [...at(U[k]), U[k][3]];
      const sw = [P.tailSwing, P.tail2, P.tail3, P.tail4, P.tail5];
      for (let i = 1; i < 6; i++) { const T = U["uTail" + i], y = P.live * TAIL_UP * 0.2 * i * sw[i - 1]; for (let j = 0; j < 3; j++) T[j] += y * U.uBodyR1[j]; }
      U.uFeet = [P.footL, P.footR, P.footOut, P.hang];
      U.uFan = [clamp(P.fanL, flippers ? -0.6 : -1, 1.4), clamp(P.fanR, flippers ? -0.6 : -1, 1.4), clamp(P.glow, 0, 2), 0];
      return U;
    }
    /** Where a point of its head is on screen (head units), as overlay()'s x and y. */
    function point(P, h, view) {
      const B = mul(ry(-P.twist), mul(rz(-P.bodyRoll), rx(-P.lean)));
      return overlayAt(P, carry(P).at(add([0, SEAT_Y + P.bob, 0], apply(B, X.onHead(P, h[0], h[1], h[2])))), cam, view);
    }
    const overlay = (P, view) => point(P, [0.3, 0.92, 0.0], view);
    function busy(state, t, since, opts) {
      const u = t + K.off;
      if (state === "idle" && opts && opts.trick && opts.trick[1] < K.lens[opts.trick[0]]) return true;
      return state === "idle" && (playingV(happeningV(u, SLOT, 0.5, 5.5, S_EVENT, 0.7, K.kinds, opts ? optsOf(opts, u).attention : 1))
        || cuteBusy(u, since, opts, S_CUTE, [K.lens[5], K.lens[6]]));
    }
    C.species[id] = { KEYS, stateTargets: (s, t, a, l, n, o) => targets(s, t + K.off, a, l, n, optsOf(o, t + K.off)), pose, uniforms, mouth: X.mouthOf,
                      overlay, point, busy, gesturing: (t) => PANDA.gesturing(t + K.off), tricks: K.names, trickLens: K.lens, HELLO_S: X.HELLO_S, GOODBYE_S: X.GOODBYE_S };
  }
  makeCub("cat", CAT, [0, -0.08, 0, 3.35, 0], false);
  makeCub("penguin", PENGUIN, [0, -0.10, 0, 3.35, 0], true);
  makeCub("axolotl", AXOLOTL, [0, -0.10, 0, 3.35, 0], false);
  makeCub("dragon", DRAGON, [0, -0.06, 0, 3.35, 0], false);
})(typeof globalThis !== "undefined" ? globalThis : this);
