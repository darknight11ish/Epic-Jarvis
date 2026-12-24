/**
 * The owner's own character (the owner, 2026-12-24, "Build it into Atlas"):
 * one more face, `made`, put together from parts.
 *
 * WHAT COMES FROM WHERE. The PC works out everything about the mix
 * (backend/jarvis_face_made.py drawing(): which parts, what numbers, how it
 * stands, which moves) and sends it with the rest of what a face wears. The
 * drawing of every part is here (critters-made-gen.js, from
 * critters/made/kit.sksl). This file joins the chosen parts into one drawing and
 * stands the character up: its stances and its fourteen moves.
 *
 * It moves as the fifteen characters do, on their own frame
 * (critter-council.js makeCouncil), so everything they keep it keeps too: rest,
 * calm, serious, kept still, nods in your pauses, petting, sleep.
 *
 * A NEW SHAPE is a new drawing for the graphics card to build, so the last one
 * stays on screen until it is ready. A new color, size, pattern, stance or move
 * is a number, and shows at once.
 *
 * The phone runs a line-for-line Kotlin copy (MadeFace.kt), held to this file by
 * critter-made-golden.json (tools/gen_critters.py).
 */
(function (root) {
  "use strict";
  const C = root.CritterPose, U = C.util, { ease, bump, fullTurn, clamp, wave } = U, S = Math.sin;
  const { L3, R3, O3, GL, GR, GG } = C.hand;

  // Each move: its seconds, and what it does. x seconds in, w how much of it, W how much it may be, B the build
  // (how wide the chest and the middle are, how long the legs, how big the head). In jarvis_face_made.MOVES' order.
  const MOVES = {
    wave: [3.2, (P, x, w) => { const s = 0.06 * S(x * 8.5); R3(P, 0.33 + s, 1.27, -0.22, w); GR(P, 1.6 * s, 0.98, -0.16, 0, -0.16, -0.98, 0.05, w); P.hr += 0.09 * w; P.hy += 0.10 * w; P.br += 0.35 * w; }],
    bow: [3.2, (P, x, w) => { P.ln -= 0.32 * w; P.hp -= 0.18 * w; P.eL *= 1 - 0.5 * w; P.eR *= 1 - 0.5 * w; R3(P, 0.03, 0.95, -0.225, w); GR(P, -1, 0.15, 0, 0, 0, 1, 0.08, w); L3(P, -0.36, 0.82, 0.06, w); GL(P, -0.45, -0.80, -0.2, 0.5, -0.2, -0.9, 0.10, w); }],
    salute: [3, (P, x, w, W, B) => { R3(P, 0.185 * (0.6 + 0.4 * B[3]), 1.21 + 0.235 * B[3], -0.205, w); GR(P, -0.80, 0.58, -0.05, -0.40, -0.55, 0.72, 0.04, w); P.hp += 0.05 * w; P.hy *= 1 - w; P.hr *= 1 - w; }],
    stretch: [4.2, (P, x, w) => { L3(P, -0.20, 1.60, -0.02, w); R3(P, 0.20, 1.62, -0.02, w); GG(P, -0.25, 0.95, 0, 0.1, 0.1, -1, 0.30, w); P.hp += 0.16 * w; P.ln += 0.05 * w; P.hr += 0.10 * S(x * 1.5) * w; P.rl += 0.05 * S(x * 1.5) * w; P.eL *= 1 - 0.75 * w; P.eR *= 1 - 0.75 * w; P.y += 0.010 * w; }],
    look: [4.6, (P, x, w, W, B) => { const q = S(x * 1.6 - 0.3); P.hy += (0.52 * q - P.hy) * w; P.lx += (0.9 * S(x * 1.6) - P.lx) * w; P.yaw += 0.16 * q * w; P.br += 0.3 * w; R3(P, 0.178, 1.225 + 0.235 * B[3], -0.215 - 0.02 * (B[3] - 1), w); GR(P, -0.90, 0.30, -0.12, -0.10, -0.80, 0.55, 0.06, w); }],
    shrug: [2.8, (P, x, w) => { L3(P, -0.36, 0.98, -0.20, w); R3(P, 0.36, 0.98, -0.20, w); GG(P, 0.55, 0.30, -0.75, 0, 0.95, 0.25, 0.10, w); P.hr += 0.16 * w; P.br += 0.7 * w; P.y += 0.012 * w; P.hp -= 0.02 * w; }],
    dance: [5.6, (P, x, w) => { const a = S(x * 5.6), b = Math.abs(a); P.x += 0.035 * a * w; P.y += (0.018 * b - 0.008) * w; P.rl += 0.055 * a * w; P.hr -= 0.10 * a * w; P.yaw += 0.14 * S(x * 2.8) * w; L3(P, -0.27, 0.98 + 0.09 * a, -0.24, w); R3(P, 0.27, 0.98 - 0.09 * a, -0.24, w); GG(P, -0.25, 0.70, -0.66, -0.9, 0, 0.3, 0.75, w); P.wide += 0.6 * w; P.br += 0.3 * w; }],
    hop: [2.4, (P, x, w, W) => { const k = W * (bump((x - 0.35) / 0.62) + 0.7 * bump((x - 1.02) / 0.54)); P.y += 0.10 * k; P.ln -= 0.03 * k; L3(P, -0.30, 0.92 + 0.22 * k, -0.16, w); R3(P, 0.30, 0.92 + 0.22 * k, -0.16, w); GG(P, 0.25, 0.30 - k, -0.85, -0.6, 0.5, 0.3, 0.30, w); P.eL += 0.15 * k; P.eR += 0.15 * k; P.wide += 0.6 * w; P.br += 0.6 * w; }],
    spin: [3, (P, x, w, W) => { P.yaw += fullTurn(x, 0.35, 2.3, 3, W); P.y += 0.012 * w; L3(P, -0.36, 0.80, -0.08, w); R3(P, 0.36, 0.80, -0.08, w); GG(P, 0.55, -0.70, -0.35, 0.2, -0.4, -0.9, 0.10, w); }],
    heart: [3.6, (P, x, w) => { R3(P, -0.035, 1.015, -0.232, w); GR(P, -0.96, 0.22, 0.05, -0.05, -0.05, 1, 0.08, w); P.hp -= 0.09 * w; P.hr += 0.10 * w; P.eL *= 1 - 0.35 * w; P.eR *= 1 - 0.35 * w; P.wide += 0.3 * w; }],
    think: [4, (P, x, w, W, B) => { R3(P, 0.075, 1.205 - 0.03 * (B[3] - 1), -0.245 * (0.5 + 0.5 * B[3]), w); GR(P, -0.45, 0.85, 0.30, -0.15, -0.35, 1, 0.72, w); L3(P, 0.045, 0.925, -0.235, w); GL(P, 1, 0.12, 0, 0, 0, 1, 0.25, w); P.hy += (0.18 - P.hy) * w; P.hp += 0.06 * w; P.lx += (0.6 - P.lx) * w; P.ly += (0.8 - P.ly) * w; P.br += 0.2 * w; }],
    clap: [3, (P, x, w) => { const k = 0.5 + 0.5 * Math.cos(x * 13); L3(P, -0.040 - 0.075 * k, 1.03, -0.330, w); R3(P, 0.040 + 0.075 * k, 1.03, -0.330, w); GG(P, -0.10, 0.80, -0.55, -0.98, 0, 0.1, 0.08, w); P.wide += 0.7 * w; P.br += 0.4 * w; P.hp += 0.02 * S(x * 13) * w; }],
    flex: [3.6, (P, x, w) => { L3(P, -0.36, 1.38, -0.10, w); R3(P, 0.36, 1.38, -0.10, w); GG(P, -0.35, 0.90, 0, -0.9, -0.3, 0.2, 0.95, w); P.hy += 0.30 * S(x * 1.7) * w; P.wide += 0.5 * w; P.br += 0.3 * w; P.ln += 0.02 * w; }],
    nod: [2.4, (P, x, w) => { P.hp -= 0.13 * bump(((x - 0.2) % 0.8) / 0.8) * w; P.br += 0.3 * w; P.wide += 0.4 * w; }],
  };

  // How it stands when nothing else is going on. `out`: how far wide sleeves and middles push the arms.
  const STANCES = {
    easy(P, out) { L3(P, -0.265 - out, 0.700, -0.075); R3(P, 0.265 + out, 0.700, -0.075); GL(P, 0.10, -0.97, -0.20, 0.96, 0, -0.2, 0.30); GR(P, -0.10, -0.97, -0.20, -0.96, 0, -0.2, 0.30); },
    calm(P, out) { const z = -out * 0.6; L3(P, -0.050, 0.770, -0.215 + z * 1.6); R3(P, 0.050, 0.755, -0.245 + z * 1.6); GL(P, 0.95, -0.25, -0.1, 0, 0.1, 1, 0.30); GR(P, -0.95, -0.25, -0.1, 0, 0.1, 1, 0.30); },
    proud(P, out) { L3(P, -0.205 - out * 0.8, 0.800, -0.100); R3(P, 0.205 + out * 0.8, 0.800, -0.100); GL(P, 0.80, -0.25, -0.45, 0.45, 0, 0.88, 0.55); GR(P, -0.80, -0.25, -0.45, -0.45, 0, 0.88, 0.55); P.hp += 0.03; },
    formal(P, out) { L3(P, -0.070 - out * 0.3, 0.760, 0.190 + out); R3(P, 0.070 + out * 0.3, 0.745, 0.205 + out); GL(P, 0.90, -0.35, 0.1, 0, 0, -1, 0.40); GR(P, -0.90, -0.35, 0.1, 0, 0, -1, 0.40); },
    crossed(P, out) { const z = -out * 0.6; L3(P, 0.125, 0.955, -0.200 + z); R3(P, -0.130, 0.985, -0.232 + z); GL(P, 0.93, 0.22, 0.30, -0.2, -0.1, 0.97, 0.20); GR(P, -0.93, 0.22, 0.30, 0.2, -0.1, 0.97, 0.20); },
    shy(P, out) { const z = -out * 0.6; L3(P, -0.030, 0.800, -0.240 + z * 1.5); R3(P, 0.035, 0.835, -0.262 + z * 1.5); GL(P, 0.75, 0.50, -0.2, 0.2, -0.1, 0.97, 0.60); GR(P, -0.75, 0.30, -0.2, -0.2, -0.1, 0.97, 0.55); P.hp -= 0.07; P.hr += 0.07; P.ly -= 0.2; },
  };

  /** One mix's table, as makeCouncil wants it. */
  function character(d) {
    const B = d.build, out = d.out, z = -out * 0.6, free = d.stance === "easy" || d.stance === "proud" ? 1 : 0;
    // Its own three first, which it does by itself; then every one there is, so any can be asked for.
    const mv = d.moves.concat(Object.keys(MOVES)).map((k) => MOVES[k]);
    return {
      off: 4099, live: [1, 1, 0, 1, 1], hang: 0.008, sh: [0.198 * B[0], 1.072, 0], arm: [0.255, 0.245], neck: 1.165, hands: 1.2, orbR: 0.054, turn: [0, 0, 0, 0], chance: 0.5, wave: 1,
      names: d.moves.concat(Object.keys(MOVES)), lens: mv.map((q) => q[0]),
      pose(P, st, t, o, sw, still, q) {
        const W = (k, p) => sw * wave(t, k, p || 0);
        P.y += 0.6 * (B[2] - 1);
        STANCES[d.stance](P, out);
        // With the orb: over one open hand.
        R3(P, 0.255 + out, 0.865, -0.270, o); GR(P, -0.50, 0.22, -0.84, 0.10, 0.96, 0.25, 0.30, o); O3(P, 0.255 + out, 1.005 + 0.010 * W(196), -0.285);
        if (st === "listening") P.hr += 0.02;
        if (st === "thinking") MOVES.think[1](P, 0, 1 - o, 1, B);
        if (st === "speaking") { const g = W(212); R3(P, 0.285 + out, 0.905 + 0.05 * g, -0.265, 1 - o); GR(P, 0.05, 0.45, -0.89, -0.35, 0.85, 0.35, 0.14, 1 - o); L3(P, -0.285 - out, 0.890 - 0.05 * g, -0.255, o + (1 - o) * 0.85 * free); if (free) GL(P, -0.05, 0.45, -0.89, 0.35, 0.85, 0.35, 0.14); else GL(P, -0.05, 0.45, -0.89, 0.35, 0.85, 0.35, 0.14, o); P.Ry += 0.02 * g * o; }
        if (st === "approval") { L3(P, -0.205 - out * 0.5, 0.930, -0.330); R3(P, 0.205 + out * 0.5, 0.930, -0.330); GG(P, -0.25, 0.28, -0.93, 0, 0.96, 0.28, 0.10); O3(P, 0, 1.030, -0.385); }
        if (st === "error") { L3(P, -0.245 - out, 0.715, -0.110); R3(P, 0.245 + out, 0.715, -0.110, 1 - o); }
        if (st === "standby" || st === "banked") { L3(P, -0.050, 0.765, -0.215 + z * 1.6); R3(P, 0.050, 0.750, -0.245 + z * 1.6); GL(P, 0.95, -0.25, -0.1, 0, 0.1, 1, 0.30); GR(P, -0.95, -0.25, -0.1, 0, 0.1, 1, 0.30); O3(P, 0, 0.915, -0.280 + z); }
        for (let i = 0; i < q.length; i += 4) { mv[q[i]][1](P, q[i + 1], q[i + 2], q[i + 3], B); O3(P, P.Rx, P.Ry + 0.14, P.Rz - 0.015, q[i + 2] * o); }
      },
    };
  }

  /* ---- the drawing ---- */
  const num = (v) => { const s = String(Math.round(v * 1e4) / 1e4); return s.includes(".") ? s : s + ".0"; };
  /** The chosen parts as one drawing, without the end both kinds add. */
  function body(d, steps, q) {
    const K = root.JARVIS_MADE_PARTS, P = K.parts;
    return K.head + (steps ? `const int MARCH_STEPS = ${steps};\n` : "") + `const float4 SPAN = float4(${d.span.map(num).join(", ")});\nconst float SHADOW = ${num(d.shadow)};\nconst float GLOVE = ${num(d.glove)};\n`
      + K.frame + K.toon + (q.head === "person" ? K.human : "") + P.frame + P.paint + P["hair " + q.hair] + P["hairpaint " + q.hairpaint] + P["whiskers " + q.whiskers]
      + P["head " + q.head] + P["top " + q.top] + P["low " + q.low] + P["back " + q.back] + P["backpaint " + q.backpaint] + P.join;
  }
  /** Its whole drawing, marched in `steps` steps; the caller adds its own head and main. */
  const source = (d, steps) => body(d, steps, d.parts) + root.JARVIS_MADE_PARTS.tail;
  /** What it wears, over the first drawing. Its legs and back are left out: nothing worn is near them, and
      it keeps this one inside Android's limit too. `item` is the thing's own text (critters-wear-gen.js). */
  function wearing(d, item) {
    const K = root.JARVIS_MADE_PARTS;
    return body(d, 0, { ...d.parts, low: "none", back: "none", backpaint: "cloth" }) + K.parts["wear " + d.parts.head] + K.parts["wear shared"] + item + K.wearTail;
  }
  /** What makes two mixes the same drawing: the parts, and how far they reach. */
  const keyOf = (d) => [...Object.values(d.parts), ...d.span, d.shadow].join("-");
  const sound = (d) => !!d && !!d.parts && !!d.u && Array.isArray(d.build) && Array.isArray(d.moves) && !!STANCES[d.stance] && d.moves.every((k) => MOVES[k]);

  let now = null, said = "", shapes = [];
  /** The mix to draw from here on (jarvis_face_made.drawing()); false: not one this copy knows. */
  function set(d) {
    if (!sound(d)) return false;
    const text = JSON.stringify(d);
    if (text === said) return true;
    said = text; now = d;
    C.makeCouncil("made", character(d));
    C.species.made.own = d.moves.length;       // how many of its moves are its own
    // Its small flat figure, and where it is at home (face-scene.js).
    if (root.JarvisScene) { root.JarvisScene.FUR.made = d.flat; root.JarvisScene.HOME.made = d.home; }
    const key = keyOf(d);
    shapes = [{ key, d }, ...shapes.filter((s) => s.key !== key)].slice(0, 3);
    return true;
  }
  /**
   * Its frame at `size` wide: the characters' (councilFrame), pulled back or in
   * so that a tall or a short one still fills it, and following the head up as
   * it closes in.
   */
  function frame(size) {
    const [z, up] = C.councilFrame(size), k = (z - 1) / 1.6, d = now;
    if (!d) return [z, up];
    return [z * d.frame[0], (1 - k) * d.frame[1] * 0.9 + k * (up + 0.6 * (d.build[2] - 1) + 0.10 * (d.build[3] - 1))];
  }

  root.CritterMade = { set, frame, source, wearing, character, keyOf, MOVES, STANCES,
    get now() { return now; },
    /** The last few shapes, newest first: until a new one is built the one before it stays up. */
    get shapes() { return shapes; } };
  // Something to draw before the PC has been heard: the first of the ten.
  if (root.JARVIS_MADE_PARTS && root.JARVIS_MADE_PARTS.first) set(root.JARVIS_MADE_PARTS.first);
})(typeof globalThis !== "undefined" ? globalThis : this);
