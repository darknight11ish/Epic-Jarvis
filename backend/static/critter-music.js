/**
 * Moving to the music you play (the owner, 2026-12-24: "Continue to build it
 * but make it a toggle that is defaulted to on"). For the fifteen characters
 * (critter-council.js): each can tap a foot, play along or dance, in its own
 * way.
 *
 * Runs AFTER the pose has eased: easing would blunt a beat and land it a sixth
 * of a second late. So everything here is worked out fresh from where in the
 * song we are, and only its share (0..1 each of tap, play, dance) eases in and
 * out. A foot in the air comes down exactly on a beat; a nod is lowest on one.
 *
 * It hears nothing itself. The beat comes from the device (music.rs on the PC,
 * MusicEar.kt on the phone) as a speed and the time of one beat, never sound.
 *
 * Three parts, all pure:
 *   groove(id, P, w, m)  the pose with its share of each way of moving;
 *   clockStep(...)       a beat clock that follows reports without ever jumping;
 *   movesStep(...)       which way, how much of it now, and the whole turns.
 * The phone runs a line-for-line Kotlin copy (MusicMoves.kt), held to this file
 * by tools/gen_music_golden.py.
 */
(function (root) {
  "use strict";
  const C = root.CritterPose, U = C && C.councilUtil;
  if (!U) return;
  const { L3, R3, O3, GL, GR, GG, HANDS, TURN } = U, PI = Math.PI, TAU = 2 * PI, S = Math.sin, K = Math.cos;
  const cl = (x, a, b) => Math.min(b, Math.max(a, x));
  const ease = (x) => { x = cl(x, 0, 1); return x * x * (3 - 2 * x); };

  // In the air between beats, down on the beat. p: how far through the beat.
  const lift = (p) => Math.pow(S(PI * cl((p - 0.36) / 0.64, 0, 1)), 1.15);
  // The give in the knees just after a beat.
  const down = (p) => ease(p / 0.14) * (1 - ease((p - 0.14) / 0.62));
  const nod = (p) => 0.5 + 0.5 * K(TAU * p);
  const hit = (p) => Math.exp(-p * 5) * ease(p / 0.04) + (1 - ease(p / 0.04)) * Math.exp(-5);
  // Side to side: -1 on even beats, 1 on odd ones, staying a moment at each.
  const side = (b) => { const n = Math.floor(b), q = ease((b - n - 0.30) / 0.70); return (mod(n, 2) ? 1 : -1) * (1 - 2 * q); };
  const mod = (n, k) => ((n % k) + k) % k;

  /** Where in the song: b beats since it began, e how lively it is (0..1). */
  function beat(b, bpm, e) { const n = Math.floor(b), p = b - n; return { b, n, p, hit: hit(p), bpm, e, bar: 4 }; }
  /** Half as many beats, for the heavy and the slow. */
  function half(m) { return beat(m.b / 2, m.bpm / 2, m.e); }

  function footL(P, y, toe, x) { P.fL = [x || 0, y, 0, toe || 0]; }
  function footR(P, y, toe, x) { P.fR = [x || 0, y, 0, toe || 0]; }
  /** Steps from foot to foot: sx how far over, h how high a foot goes, dip how deep the knees give. */
  function steps(P, m, sx, h, dip, out) {
    const a = side(m.b), u = lift(m.p), left = mod(m.n, 2) === 1;
    P.Dx = sx * a; P.Dy = -dip * down(m.p); P.Dz = 0;
    footL(P, left ? h * u : 0, left ? 0.12 * u : 0, -out); footR(P, left ? 0 : h * u, left ? 0 : 0.12 * u, out);
    P.rl += -0.35 * sx * a; P.hr += 0.5 * sx * a;
  }
  function tap(P, m, right, k, head, every) {
    const q = every > 1 ? m.b / every - Math.floor(m.b / every) : m.p;
    if (right) footR(P, 0, k * lift(q)); else footL(P, 0, k * lift(q));
    P.hp -= head * nod(q) * (0.5 + 0.5 * m.e); P.Dy = -0.006 * down(q);
  }
  /** One full turn in the last part of a phrase, starting and ending at rest. q: how far through the phrase. */
  function spin(q, from) { const a = TAU * ease((q - from) / (1 - from)); return a > PI ? a - TAU : a; }

  /* How the hands go on each instrument (critters/wear/band.sksl takes its place from the hands). */
  function fiddle(P, m, y) {
    const s = side(m.b), k = 0.5 + 0.5 * s;   // the bow changes way on every beat
    R3(P, 0.325, y - 0.005, -0.355); GR(P, -0.55, 0.72, 0.42, -0.45, 0.15, -0.88, 0.62);
    const n = Math.hypot(0.80, 0.42, 0.30), u = (0.130 + 0.190 * k) / n;
    L3(P, 0.130 - 0.80 * u, y + 0.040 - 0.42 * u + 0.012, -0.315 - 0.30 * u); GL(P, 0.62, 0.20, -0.75, 0.45, -0.75, 0.30, 0.55);
    P.hr += 0.13; P.hy += 0.20; P.hp -= 0.06; P.lx = 0.6; P.ly = -0.5; P.eL *= 0.7; P.eR *= 0.7;
    P.Dx = 0.020 * S(PI * m.b / 2); P.rl -= 0.02 * S(PI * m.b / 2); footL(P, 0, 0.22 * lift(m.p)); O3(P, -0.42, 1.30 + 0.02 * m.hit, -0.05);
  }
  function pipe(P, m, neck) {
    const y = neck + 0.14, i = mod(m.n, 4), sw = S(PI * m.b / 2), up = 0.22 * lift(m.p);
    L3(P, -0.040, y - 0.150, -0.318); R3(P, 0.040, y - 0.245, -0.352);
    GL(P, 0.93, 0.10, -0.35, 0.35, 0, 0.93, 0.30 + (i % 2 ? up : 0)); GR(P, -0.93, 0.10, -0.35, -0.35, 0, 0.93, 0.30 + (i % 2 ? 0 : up));
    P.hp -= 0.05; P.eL *= 0.45; P.eR *= 0.45; P.wide = -0.6; P.rl += 0.025 * sw; P.Dx = 0.022 * sw; P.away = 1; O3(P, 0.36, 1.40 + 0.02 * m.hit, -0.08); footR(P, 0, 0.22 * lift(m.p));
  }
  function squeeze(P, m, y) {
    // Out for two beats and in for two, breathing with the bar.
    const u = 0.5 - 0.5 * K(PI * m.b / 2), x = 0.105 + 0.125 * u;
    L3(P, -x, y + 0.015 * u, -0.300); R3(P, x, y + 0.015 * u, -0.300);
    GL(P, 0.25, 0.10, -0.96, 0.96, 0, 0.25, 0.45 + 0.15 * m.hit); GR(P, -0.25, 0.10, -0.96, -0.96, 0, 0.25, 0.45 + 0.15 * m.hit);
    P.hr += 0.05 * side(m.b); P.rl += 0.02 * side(m.b); P.hp -= 0.04 * nod(m.p); footL(P, 0, 0.40 * lift(m.p)); P.Dy = -0.008 * down(m.p);
  }
  function lyre(P, m) {
    const pl = Math.max(ease((m.p - 0.45) / 0.5), 1 - ease(m.p / 0.2));
    R3(P, 0.165, 0.945, -0.330); GR(P, -0.55, 0.55, -0.62, -0.80, -0.20, 0.55, 0.62);
    L3(P, -0.125 + 0.110 * pl, 1.080 + 0.03 * side(m.b), -0.395); GL(P, 0.80, 0.25, -0.35, 0.35, -0.10, 0.93, 0.35 + 0.25 * pl);
    P.away = 1; P.hy = 0.10; P.hp -= 0.07; P.lx = 0.2; P.ly = -0.6; P.Dx = 0.018 * S(PI * m.b / 2); P.rl -= 0.02 * S(PI * m.b / 2);
    footL(P, 0, 0.24 * lift(m.p)); P.f1 = 0.5 + 0.7 * m.hit; O3(P, 0.44, 1.40 + 0.02 * m.hit, -0.05);
  }
  const FRET = [0.34, 0.27, 0.30, 0.24];
  function guitar(P, m, tilt) {
    const str = 0.050 * K(PI * m.b * (m.bpm < 80 ? 1 : 2)), n = mod(Math.floor(m.b / 4), 4), was = FRET[(n + 3) % 4];
    const fr = was + (FRET[n] - was) * ease((m.b / 4 - Math.floor(m.b / 4)) * 10), a = 0.42 + tilt, ca = K(a), sa = S(a);
    P.f1 = tilt; P.f2 = 0.45 + 1.1 * m.hit * (0.5 + 0.5 * m.e);
    R3(P, -0.03 + ca * fr + sa * 0.036, 0.76 + sa * fr - ca * 0.036, -0.172); GR(P, 0.25 * ca - 0.30 * sa, 0.25 * sa + 0.30 * ca, -0.92, -sa, ca, -0.12, 0.72);
    const b = 0.012 + str; L3(P, -0.03 - ca * 0.055 - sa * b, 0.76 - sa * 0.055 + ca * b, -0.268); GL(P, 0.80, -0.52, 0.10, 0.05, 0.20, 1, 0.42);
  }
  const MEL = [0, 0.5, 0.8, 0.35, 1, 0.6, 0.2, 0.7];
  // The Vanguard's poses: left hand, right hand, turn, tilt. Each is held and the next snapped to.
  const SNAP = [[-0.46, 1.16, -0.14, 0.24, 0.88, -0.30, 0.18, 0.07], [-0.30, 0.82, -0.28, 0.46, 1.16, -0.14, -0.18, -0.07],
                [-0.36, 1.36, -0.18, 0.36, 1.36, -0.18, 0, 0], [-0.20, 0.98, -0.34, 0.20, 0.98, -0.34, 0, 0.10]];

  /* Each one's own way. tap leaves the hands to what they were doing. inst: an
     instrument drawn over it (the others play what they already hold). spin:
     [beats in a phrase, where in it the turn starts]. notch: a turning part that
     moves on by one of its own repeats every beat, [play, dance] how quickly. */
  const HOW = {
    steward: { inst: "fiddle", plays: "a violin", dances: "a neat two-step",
      tap(P, m) { tap(P, m, 1, 0.34, 0.03, 1); }, play(P, m) { fiddle(P, m, 1.135); },
      dance(P, m) { steps(P, m, 0.050, 0.045, 0.014, 0.012); const a = side(m.b); P.yaw += 0.10 * a; L3(P, -0.100, 0.760, 0.170); GL(P, 0.85, -0.35, 0.2, 0, 0, -1, 0.45); R3(P, 0.290 + 0.02 * a, 0.930 + 0.02 * m.hit, -0.270); GR(P, 0.20, 0.35, -0.91, -0.2, 0.92, 0.33, 0.12); P.hp += 0.03; } },
    archivist: { inst: "pipe", plays: "a wooden pipe", dances: "a slow sway with the book held close",
      tap(P, m) { tap(P, m, 0, 0.30, 0.04, 1); }, play(P, m) { pipe(P, m, 1.195); P.f2 = 0; },
      dance(P, m) { const h = half(m); steps(P, h, 0.055, 0.030, 0.014, 0); P.f0 = 0; P.f1 = 0.55; P.f2 = 0; L3(P, -0.070, 0.905, -0.318); R3(P, 0.070, 0.905, -0.318); GG(P, -0.62, 0.55, -0.35, -0.35, 0.1, 0.93, 0.20); O3(P, 0.30, 1.36 + 0.02 * m.hit, -0.10); P.yaw += 0.30 * S(PI * h.b); P.eL *= 0.55; P.eR *= 0.55; P.hp -= 0.05; } },
    navigator: { inst: "squeezebox", plays: "a squeezebox", dances: "a sailor's dance, arms out wide", spin: [8, 0.70],
      tap(P, m) { tap(P, m, 0, 0.42, 0.05, 1); }, play(P, m) { squeeze(P, m, 0.925); O3(P, 0.40, 1.30 + 0.015 * m.hit, -0.04); P.f3 = 0.5 + 0.5 * m.hit; },
      dance(P, m) { steps(P, m, 0.055, 0.075, 0.030, 0.010); const a = side(m.b); L3(P, -0.480, 1.150 - 0.05 * a, -0.130); R3(P, 0.480, 1.150 + 0.05 * a, -0.130); GL(P, -0.80, 0.55, -0.2, 0, 0.3, -0.95, 0.10 + 0.55 * m.hit); GR(P, 0.80, 0.55, -0.2, 0, 0.3, -0.95, 0.10 + 0.55 * m.hit); O3(P, 0.37, 1.52, 0.02); P.f3 = 0.4 + 0.8 * m.hit; P.wide += 0.3; } },
    oracle: { plays: "its own stones, knocked together", dances: "a heavy stomp that lifts its stones",
      tap(P, m) { tap(P, m, 1, 0.22, 0.03, 2); P.f2 += 0.22 * lift(m.p); },
      play(P, m) { const odd = mod(m.n, 2) === 1, q = odd ? m.p : 1, c = odd ? 1 - ease(m.p / 0.55) : ease((m.p - 0.25) / 0.72), x = 0.235 - 0.125 * c, h = odd ? m.hit : 0; L3(P, -x, 0.900, -0.330); R3(P, x, 0.900, -0.330); GG(P, -0.12, 0.12, -0.98, -0.98, 0, 0.12, 0.92); P.f2 = 0.10 + 0.55 * lift(m.p); P.f3 = 0.35 + 0.9 * h; footR(P, 0.030 * (odd ? lift(m.p) : 0)); P.Dy = -0.012 * down(q); P.f0 = 0.10 * side(m.b); P.f1 = -0.10 * side(m.b); O3(P, 0, 0.965 + 0.045 * P.f2, -0.180); },
      dance(P, m) { const h = half(m); steps(P, h, 0.040, 0.080, 0.022, 0.012); const a = side(h.b), u = Math.max(0, a), v = Math.max(0, -a); P.f2 = 0.12 + 0.75 * lift(h.p); P.f0 = 0.16 * a; P.f1 = -0.16 * a; P.f3 = 0.3 + 0.9 * h.hit; L3(P, -0.385, 0.640 + 0.13 * u, -0.150 - 0.10 * u); R3(P, 0.385, 0.640 + 0.13 * v, -0.150 - 0.10 * v); O3(P, 0, 0.965 + 0.045 * P.f2, -0.180); } },
    prism: { float: 1, plays: "its own ring, one facet to a beat", dances: "a turn that lets the light go round", spin: [8, 0.50], notch: [0.35, 0.5],
      tap(P, m) { P.Dy = 0.016 * lift(m.p); P.f2 += 0.7 * m.hit; P.hr += 0.05 * side(m.b); },
      play(P, m) { const r = mod(m.n, 2), u = 0.07 * lift(m.p); P.f0 = 0.62; P.f2 = 0.5 + 1.5 * m.hit; P.Dy = 0.012 * lift(m.p); L3(P, -0.300, 0.985 + (r ? u : 0), -0.265); R3(P, 0.300, 0.985 + (r ? 0 : u), -0.265); GG(P, 0.25, 0.15, -0.95, 0, -0.98, -0.15, 0.10); P.hy += 0.16 * side(m.b); P.hp -= 0.04; },
      dance(P, m) { const w = S(PI * m.b); P.Dx = 0.045 * S(PI * m.b / 2); P.Dy = 0.030 * lift(m.p); P.f0 = 0.75 + 0.20 * m.hit; P.f2 = 0.7 + 1.2 * m.hit; L3(P, -0.400, 1.000 + 0.09 * w, -0.170); R3(P, 0.400, 1.000 - 0.09 * w, -0.170); GG(P, 0.70, 0.60, -0.3, 0, 0.4, -0.9, 0.05); P.rl += 0.05 * S(PI * m.b / 2); O3(P, 0, 1.76, 0); } },
    knight: { plays: "drums on its shield", dances: "a march on the spot, knees high",
      tap(P, m) { tap(P, m, 0, 0.30, 0.035, 1); },
      play(P, m) { const r = mod(m.n, 2), u = lift(m.p), y = 0.852 + 0.40 * P.f0, uL = r ? u : 0, uR = r ? 0 : u; L3(P, -0.115, y + 0.150 * uL, -0.350); R3(P, 0.115, y + 0.150 * uR, -0.350); GL(P, -0.12, -0.10 + 0.5 * uL, -0.98, 0, -0.98, 0.1, 0.80); GR(P, 0.12, -0.10 + 0.5 * uR, -0.98, 0, -0.98, 0.1, 0.80); P.hp -= 0.05 * nod(m.p); P.Dy = -0.006 * down(m.p); },
      dance(P, m) { steps(P, m, 0.028, 0.105, 0.030, 0); P.hy *= 0.2; P.hp += 0.03; P.ln += 0.01; P.f0 = Math.max(P.f0, 0.05 + 0.03 * lift(m.p)); P.glow += 0.4 * m.hit; const y = 0.42 + 0.40 * P.f0; L3(P, -0.080, y + 0.418, -0.310); R3(P, 0.075, y + 0.426, -0.320); } },
    breakwater: { plays: "the spark between its hands, like a string", dances: "fists up, sparks on the beat",
      tap(P, m) { tap(P, m, 1, 0.36, 0.045, 1); },
      play(P, m) { const now = MEL[mod(m.n, 8)], was = MEL[mod(m.n + 7, 8)], v = was + (now - was) * ease(m.p / 0.30), x = 0.120 + 0.170 * v, y = 1.030 + 0.055 * v; P.f1 = 0.75 + 0.25 * m.hit; P.f0 = 0.7 + m.hit; P.f2 = 0.5 + 0.8 * m.hit; L3(P, -x, y, -0.335); R3(P, x, y, -0.335); GG(P, -0.10, 0.55, -0.83, -0.98, 0, 0.15, 0.22 + 0.22 * m.hit); P.hp -= 0.06; P.ly = -0.4; P.hy = 0.06 * side(m.b); O3(P, 0.40, 1.62, -0.05); P.Dy = -0.008 * down(m.p); },
      dance(P, m) { steps(P, m, 0.055, 0.060, 0.030, 0.020); const r = mod(m.n, 2), u = 1 - ease(m.p / 0.62), w = ease((m.p - 0.62) / 0.38), a = r ? u : w, b = r ? w : u; L3(P, -0.340, 0.980 + 0.460 * b, -0.200 + 0.03 * b); R3(P, 0.340, 0.980 + 0.460 * a, -0.200 + 0.03 * a); GG(P, -0.05, 0.98, -0.15, -0.35, 0, -0.93, 0.92); P.f0 = 0.5 + 1.1 * m.hit; P.f2 = 0.3 + m.hit; O3(P, 0, 1.92, -0.05); P.hy *= 0.4; } },
    keystone: { plays: "the floating stones, as drums", dances: "a dance that barely moves, and still counts",
      tap(P, m) { tap(P, m, 1, 0.34, 0.045, 1); },
      play(P, m) { const r = mod(m.n, 2), u = lift(m.p), uL = r ? u : 0, uR = r ? 0 : u; P.f1 = 0.62 + 0.35 * m.hit; P.f0 += 0.25 * S(PI * m.b / 2); L3(P, -0.255, 0.930 + 0.130 * uL, -0.330); R3(P, 0.255, 0.930 + 0.130 * uR, -0.330); GL(P, 0.10, -0.05 + 0.5 * uL, -0.98, 0, -0.98, 0.1, 0.10); GR(P, -0.10, -0.05 + 0.5 * uR, -0.98, 0, -0.98, 0.1, 0.10); P.hp -= 0.06 * nod(m.p); P.Dy = -0.007 * down(m.p); P.f2 = 0.10 * lift(m.p); O3(P, 0.44, 1.42, -0.05); },
      dance(P, m) { const h = half(m); steps(P, h, 0.045, 0.028, 0.014, 0.008); const a = side(h.b); P.hp -= 0.07 * nod(m.p); P.f1 = 0.30 + 0.45 * m.hit; P.f2 = 0.06 * S(PI * m.b); L3(P, -0.330, 0.780 + 0.035 * a, -0.190); R3(P, 0.300, 1.020 - 0.02 * a, -0.260); GL(P, -0.10, -0.90, -0.40, -0.9, 0.1, -0.1, 0.75); GR(P, -0.25, 0.90, -0.3, -0.4, -0.2, 0.9, 0.25 + 0.60 * (mod(h.n, 2) ? h.hit : 0)); P.yaw += 0.10 * a; O3(P, 0.300, 1.260, -0.270); } },
    diver: { plays: "the lantern, rung like a ship's bell", dances: "a slow dance, as if under water",
      tap(P, m) { tap(P, m, 0, 0.28, 0.03, 2); },
      play(P, m) { const h = half(m), back = lift(h.p), ring = Math.exp(-h.p * 3.2) * ease(h.p / 0.04); R3(P, 0.150, 1.170, -0.370); GR(P, -0.15, -0.30, -0.94, 0, -1, 0.25, 0.92); P.f0 = -0.30 * ring * K(h.p * 14); L3(P, 0.040 - 0.150 * back, 1.010 + 0.02 * back, -0.390); GL(P, 0.80, 0.10, -0.58, -0.2, -0.97, -0.1, 0.95); P.f2 = 0.5 + 1.3 * ring; P.hp -= 0.05; P.Dx = 0.012 * side(h.b); O3(P, P.Rx + 0.12 * P.f0, P.Ry - 0.165, P.Rz); },
      dance(P, m) { const h = half(m), a = S(PI * h.b), b = K(PI * h.b); P.Dx = 0.060 * a; P.Dy = 0.018 * (1 + S(TAU * h.b)); footL(P, 0.07 * Math.max(0, a)); footR(P, 0.07 * Math.max(0, -a)); P.rl -= 0.09 * a; P.yaw += 0.22 * b; P.hr += 0.07 * a; L3(P, -0.390, 0.960 + 0.13 * b, -0.170 - 0.05 * a); GL(P, -0.75, 0.30, -0.55, 0.1, -0.95, 0.1, 0.15); R3(P, 0.370, 0.960 - 0.11 * b, -0.230); P.f0 = 0.55 * a; O3(P, P.Rx + 0.12 * P.f0, P.Ry - 0.165, P.Rz); } },
    whiz: { plays: "the scanner, as a beat machine", dances: "every step it knows, all at once",
      tap(P, m) { tap(P, m, 1, 0.50, 0.07, 1); },
      play(P, m) { const r = mod(m.n, 2), u = 0.55 * lift(m.p), y = 0.880 - 0.012 * m.hit; L3(P, -0.150, y, -0.290); R3(P, 0.150, y, -0.290); GL(P, 0.10, 0.42, -0.90, 1, 0.05, 0.05, 0.25 + (r ? u : 0)); GR(P, -0.10, 0.42, -0.90, -1, 0.05, 0.05, 0.25 + (r ? 0 : u)); P.f0 = 0.35 + 0.65 * lift(m.p); P.f2 = 0.5 + 1.3 * m.hit; P.hp -= 0.10 * nod(m.p); P.ly = -0.6; P.Dx = 0.018 * side(m.b); P.Dy = -0.012 * down(m.p); const a = 0.155 + 0.110 * P.f0; O3(P, 0.085, y + 0.020 + 0.90 * a, -0.320 + 0.43 * a); footR(P, 0, 0.30 * lift(m.p)); },
      dance(P, m) { const a = side(m.b), u = lift(m.p); steps(P, m, 0.070, 0.110, 0.035, 0.020); P.Dy += 0.045 * u; P.fL[1] += 0.030 * u; P.fR[1] += 0.030 * u; P.yaw += 0.30 * a; const x = 0.055 * a, y = 0.930 + 0.070 * u; L3(P, x - 0.150, y, -0.300); R3(P, x + 0.150, y, -0.300); GG(P, -0.10, 0.42, -0.90, -1, 0.05, 0.05, 0.30); P.f0 = 0.4 + 0.8 * u; P.f2 = 0.6 + 0.9 * m.hit; P.wide += 0.7; P.br += 0.5; P.hp += 0.05; const e = 0.155 + 0.110 * P.f0; O3(P, x + 0.085, y + 0.020 + 0.90 * e, -0.330 + 0.43 * e); } },
    moonherald: { float: 1, inst: "drum", plays: "a moon drum", dances: "a waltz, turning on nothing", spin: [16, 0.85],
      tap(P, m) { P.Dx = 0.012 * side(m.b); P.Dy = 0.012 * lift(m.p); P.f1 += 0.16 * side(m.b); P.f2 += 0.5 * m.hit; },
      play(P, m) { const u = lift(m.p); L3(P, -0.185, 0.985, -0.300); GL(P, 0.45, 0.55, -0.70, 0.80, -0.10, 0.55, 0.62); R3(P, 0.050 + 0.045 * u, 1.060 + 0.045 * u, -0.385 - 0.055 * u); GR(P, -0.62, 0.74, 0.10, -0.10, 0.05, 1, 0.10); P.hy -= 0.10; P.lx = -0.4; P.ly = -0.5; P.ln += 0.01; P.f1 += 0.12 * side(m.b); P.f2 = 0.6 + 0.9 * m.hit; P.Dx = 0.015 * side(m.b); P.Dy = 0.010 * lift(m.p); O3(P, 0.42, 1.40, -0.05); },
      dance(P, m) { const w = S(TAU * m.b / 4), v = S(TAU * m.b / 8); P.Dx = 0.050 * v; P.Dy = 0.025 * (1 + w); P.rl += 0.06 * v; L3(P, -0.400, 1.060 + 0.05 * w, -0.120); R3(P, 0.400, 0.960 - 0.05 * w, -0.150); GL(P, -0.85, 0.35, -0.3, 0, 0.4, -0.9, 0.06); GR(P, 0.85, 0.15, -0.4, 0, 0.6, -0.8, 0.06); P.f1 += 0.22 * w; P.f2 = 1 + 0.8 * m.hit; O3(P, 0.440, 1.120 - 0.05 * w, -0.170); } },
    rainmaker: { plays: "its umbrella on the ground, with rain in time", dances: "a hop in the puddles, umbrella up",
      tap(P, m) { tap(P, m, 0, 0.46, 0.05, 1); },
      play(P, m) { const r = lift(m.p); R3(P, 0.265, 0.745 + 0.070 * r, -0.180); P.f1 = 0.10 + 0.9 * m.hit; P.f2 = 0.15; L3(P, -0.250, 0.930 + 0.06 * side(m.b), -0.240); GL(P, -0.15, 0.55, -0.82, 0.35, 0.75, 0.5, 0.15); P.wide += 0.3; P.Dy = -0.012 * down(m.p); footL(P, 0, 0.30 * r); P.hr += 0.05 * side(m.b); O3(P, -0.30, 1.10, -0.26); },
      dance(P, m) { const a = side(m.b), u = lift(m.p); steps(P, m, 0.065, 0.080, 0.035, 0.015); P.Dy += 0.035 * u; P.fL[1] += 0.025 * u; P.fR[1] += 0.025 * u; P.f0 = 1; R3(P, 0.215 + 0.03 * a, 0.960, -0.270); L3(P, -0.330, 0.990 + 0.07 * a, -0.180); GL(P, -0.70, 0.60, -0.35, 0.2, 0.5, -0.8, 0.10); P.f1 = 0; P.f2 = 0; P.wide += 0.9; P.br += 0.5; P.yaw += 0.20 * a; O3(P, -0.36, 1.13 + 0.07 * a, -0.20); } },
    headliner: { plays: "their guitar, strummed on every beat", dances: "a headbang that throws the crest about",
      tap(P, m) { tap(P, m, 1, 0.50, 0.08, 1); },
      play(P, m) { guitar(P, m, 0.10 + 0.10 * m.e); P.hp -= 0.10 * nod(m.p) - 0.03; footR(P, 0, 0.45 * lift(m.p)); P.Dy = -0.014 * down(m.p); P.wide += 0.3; },
      dance(P, m) { guitar(P, m, 0.14 + 0.10 * S(PI * m.b / 4)); const a = side(m.b), u = lift(m.p), left = mod(m.n, 2) === 1; P.hp += 0.06 - 0.24 * nod(m.p) * (0.55 + 0.45 * m.e); P.hr += 0.09 * a; P.hy += 0.10 * S(PI * m.b / 2); P.Dx = 0.045 * a; P.Dy = -0.035 * down(m.p) + 0.020 * u; footL(P, left ? 0.055 * u : 0, left ? 0.1 * u : 0, -0.045); footR(P, left ? 0 : 0.055 * u, left ? 0 : 0.1 * u, 0.045); P.ln += 0.06 * S(PI * m.b / 2); P.yaw += 0.16 * a; P.f2 = 1 + 0.8 * m.hit; } },
    olympian: { inst: "lyre", plays: "a golden lyre", dances: "an old line dance, one arm out",
      tap(P, m) { tap(P, m, 0, 0.32, 0.035, 1); }, play(P, m) { lyre(P, m); P.f0 = 0; },
      dance(P, m) { const a = side(m.b); steps(P, m, 0.055, 0.070, 0.026, 0); L3(P, -0.480, 1.110 + 0.03 * a, -0.120); GL(P, -0.90, 0.20, -0.3, 0, -0.95, -0.2, 0.15); P.hy = 0.25 * side(m.b / 4); P.f0 = 0.75 + 0.8 * m.hit; P.f1 = 0.5 + 0.8 * m.hit; P.hp += 0.03; } },
    vanguard: { plays: "its ring, touched like glass", dances: "a snap from pose to pose", notch: [0.4, 0.22],
      tap(P, m) { tap(P, m, 1, 0.34, 0.03, 1); },
      play(P, m) { const r = mod(m.n, 2), u = 0.075 * lift(m.p); P.f0 = 0.55; P.f2 = 0.5 + 1.1 * m.hit; L3(P, -0.330, 1.010 + (r ? u : 0), -0.255); R3(P, 0.330, 1.010 + (r ? 0 : u), -0.255); GG(P, 0.15, 0.10, -0.98, 0, -0.99, -0.1, 0.06); P.hy += 0.14 * side(m.b); O3(P, 0, 1.92, 0); },
      dance(P, m) { const i = mod(m.n, 4), a = SNAP[(i + 3) % 4], b = SNAP[i], k = ease(m.p / (0.0025 * m.bpm)), v = (j) => a[j] + (b[j] - a[j]) * k, u = 0.055 * lift(m.p); L3(P, v(0), v(1), v(2)); R3(P, v(3), v(4), v(5)); GG(P, 0.10, 0.75, -0.65, 0, 0.65, 0.75, 0.06); P.yaw += v(6); P.hy = -0.8 * v(6); P.hr = v(7); P.Dx = 0.22 * v(6); P.Dy = -0.020 * down(m.p); P.f0 = 0.30 + 0.30 * m.hit; P.f2 = 0.6 + m.hit; if (i % 2) footL(P, u); else footR(P, u); O3(P, 0, 1.92, 0); } },
  };

  // The eased pose's numbers under the names critter-council.js's own poses use, and back.
  const OWN = ["yaw", "wide", "glow", "f0", "f1", "f2", "f3", "ox", "oy", "oz"].concat(HANDS);
  const ALL = OWN.concat(["hy", "hp", "hr", "ln", "rl", "eL", "eR", "br", "lx", "ly", "Dx", "Dy", "Dz", "away"]);
  const clone = (Q) => Object.assign({}, Q, { fL: Q.fL.slice(), fR: Q.fR.slice() });

  /**
   * The pose `P` with its share of moving to the music. w: {tap, play, dance}
   * 0..1 each; m: beat(); x: {turn, notch, size} - the whole turns movesStep()
   * keeps, and how big the steps are (1, or less for Movement: Gentle).
   */
  function groove(id, P, w, m, x) {
    const how = HOW[id], T = TURN[id], f = (i) => (T[i] ? T[i] / TAU : 1);
    if (!how || !(w.tap > 0.001 || w.play > 0.001 || w.dance > 0.001 || x.turn || x.notch)) return P;
    let Q = { hy: P.headYaw, hp: P.headPitch, hr: -P.headRoll, ln: -P.lean, rl: -P.bodyRoll, eL: P.eyeL, eR: P.eyeR, br: P.brow, lx: P.lookX, ly: P.lookY,
              Dx: 0, Dy: 0, Dz: 0, away: 0, fL: [0, 0, 0, 0], fR: [0, 0, 0, 0] };
    for (const k of OWN) Q[k] = P[k];
    for (let i = 0; i < 4; i++) Q["f" + i] *= f(i);
    for (const k of ["tap", "play", "dance"]) {
      const s = w[k];
      if (!(s > 0.001)) continue;
      const N = clone(Q);
      how[k](N, m);
      if (s >= 0.999) { Q = N; continue; }
      for (const q of ALL) Q[q] += (N[q] - Q[q]) * s;
      for (let i = 0; i < 4; i++) { Q.fL[i] += (N.fL[i] - Q.fL[i]) * s; Q.fR[i] += (N.fR[i] - Q.fR[i]) * s; }
    }
    // Outside the share: a whole turn is only ever a whole one (movesStep).
    Q.yaw += x.turn; if (how.notch) Q.f1 += x.notch * T[1];
    const z = x.size; Q.Dx *= z; Q.Dy *= z;
    for (let i = 1; i < 4; i++) { Q.fL[i] *= z; Q.fR[i] *= z; }
    const out = Object.assign({}, P, { headYaw: Q.hy, headPitch: Q.hp, headRoll: -Q.hr, lean: -Q.ln, bodyRoll: -Q.rl, eyeL: Q.eL, eyeR: Q.eR, brow: Q.br, lookX: Q.lx, lookY: Q.ly,
                                       Dx: Q.Dx, Dy: Q.Dy, Dz: Q.Dz, away: Q.away, fL: Q.fL, fR: Q.fR });
    for (const k of OWN) out[k] = Q[k];
    for (let i = 0; i < 4; i++) out["f" + i] /= f(i);
    return out;
  }

  /* ---- the clock ---- */
  const FRESH_S = 6;       // a beat report older than this is no news of a song
  /**
   * One step of the beat clock. c: {b, bpm, e, on}; r: the newest report, {bpm,
   * at, e} with `at` the time (seconds, same clock as `now`) of any one beat, or
   * null. It follows by going a little quicker or slower, never by jumping -
   * unless nobody is moving yet (`free`), when it may start anywhere.
   */
  function clockStep(c, r, now, dt, free) {
    const on = !!r && now - r.heard < FRESH_S;
    if (!on) return { b: c.b + dt * c.bpm / 60, bpm: c.bpm, e: c.e, on: false };
    const want = (now - r.at) * r.bpm / 60, k = 1 - Math.exp(-dt / 0.6);
    const bpm = free ? r.bpm : c.bpm + (r.bpm - c.bpm) * k, e = c.e + (r.e - c.e) * (free ? 1 : 1 - Math.exp(-dt / 4));
    if (free) return { b: want - Math.floor(want), bpm, e, on: true };
    const step = dt * bpm / 60; let d = want - c.b - step; d -= Math.round(d);
    return { b: c.b + step * (1 + cl(d * 1.6, -0.35, 0.35)), bpm, e, on: true };
  }

  /* ---- which way, and how much ---- */
  const LIVELY = { whiz: 1, rainmaker: 1, headliner: 1 };
  /** What Atlas would do: quick songs are for dancing, slow ones for playing or a tapping foot; it thinks again every sixteen beats. */
  function choose(id, b, e) {
    const i = Math.floor(b / 16), x = S((i * 3.1 + id.length) * 127.1 + 11.7) * 43758.5453, r = x - Math.floor(x), v = e + (LIVELY[id] ? 0.18 : 0);
    return v > 0.62 ? (r < 0.68 ? "dance" : "play") : v > 0.42 ? (r < 0.4 ? "dance" : r < 0.75 ? "play" : "tap") : r < 0.5 ? "play" : "tap";
  }
  const REST = Object.freeze({ tap: 0, play: 0, dance: 0, turn: 0, notch: 0, whirl: false, step: false, mode: "" });
  /** One step of the shares. want: "tap", "play", "dance" or ""; out: seconds a full share takes to go. */
  function movesStep(s, id, m, dt, want, out) {
    const how = HOW[id], go = (v, k) => (want === k ? Math.min(1, v + dt / 0.9) : Math.max(0, v - dt / out));
    const n = { tap: go(s.tap, "tap"), play: go(s.play, "play"), dance: go(s.dance, "dance"), turn: s.turn, notch: 0, whirl: s.whirl, step: s.step, mode: want };
    if (how.spin) {
      const q = m.b / how.spin[0] - Math.floor(m.b / how.spin[0]);
      if (n.dance < 0.999) n.whirl = false; else if (q < how.spin[1]) n.whirl = true;
      // Called off half way round: it carries on to face you the short way.
      n.turn = n.whirl ? spin(q, how.spin[1]) : Math.abs(s.turn) < 0.001 ? 0 : s.turn * Math.exp(-dt / 0.25);
    }
    if (how.notch) {
      // (On and off only when a step is complete: that is the same picture as none.)
      if (m.p > 0.55) n.step = n.play >= 0.999 || n.dance >= 0.999;
      n.notch = n.step ? ease(m.p / (n.dance > n.play ? how.notch[1] : how.notch[0])) : 0;
    }
    return n;
  }

  C.music = { HOW, groove, beat, clockStep, movesStep, choose, REST, FRESH_S,
              START: Object.freeze({ b: 0, bpm: 110, e: 0.5, on: false }) };
})(typeof globalThis !== "undefined" ? globalThis : this);
