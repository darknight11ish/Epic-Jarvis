/**
 * story-tree.js - the story tree: a seed that grows into a tree as a person's story does.
 *
 *   window.StoryTree.draw(svgElement, tree, { animate, small, who, from })
 *
 * `tree` is what the PC sends (jarvis_story_people.tree): stage 0-7, name, say, seed and the
 * counts roots (things known), branches (recordings), leaves (words), blossoms (pages read to
 * them), fruit (pages agreed), and fullness (0 to 1, from how long the story is). The stage says
 * which parts the tree has; fullness says how big and full they are. `kind` is the tree the person
 * chose (orange, avocado, coffee, blossom, oak, willow, maple); "atlas" or nothing is a tree of its
 * own from the seed. The
 * drawing is the same for the same tree and seed every time.
 *
 * Plain SVG built with createElementNS: no innerHTML, no style attributes, no libraries.
 * `animate` grows it from the stage last seen (or `from`) and then lets it sway a little.
 * With reduced motion, or the Motion setting holding cards still, it is simply shown still.
 * `small` is the cheap thumbnail. The phone's StoryTree.kt is the same recipe - change both.
 */
(function () {
  "use strict";

  const NS = "http://www.w3.org/2000/svg";
  const GROW_MS = 2600;
  const GROUND = 318;
  const MID = 200;

  /* ---- numbers that change with the stage (0 to 7), blended in between ---- */
  const HEIGHT = [0, 40, 66, 112, 148, 170, 180, 192];
  const WIDTH = [0, 4, 6, 10, 17, 24, 28, 33];
  const LEAVES = [0, 0, 0, 80, 150, 260, 270, 300];
  const CLUMP = [0, 0, 8, 23, 28, 32, 34, 36];
  const ROOTS = [6, 16, 34, 46, 56, 64, 68, 74];
  const HILL = [0.0, 0.0, 0.1, 0.35, 0.6, 0.85, 0.95, 1];

  /* How much of the growth past a seedling-with-a-recording (stage 2) the shortest story gets. */
  const LEAST = 0.3;
  /* 1, the full-sized tree, when the PC does not say (an older one). */
  const share = (fullness) => LEAST + (1 - LEAST) * (Number.isFinite(fullness) ? clamp(fullness, 0, 1) : 1);

  const PALETTES = {
    light: {
      sky: "#ffe9b8", orb: "#ffd66b", orbHalo: "#ffe7a3", star: "#d9a94a",
      far: "#c9ddb4", grass: "#93bd6b", grassD: "#6f9f55", grassL: "#b5d488",
      soil: "#a87750", soilD: "#8a5d3e", soilL: "#c59a70", pebble: "#e0c9a6",
      root: "#f1dfbd", rootD: "#c9a97e", seed: "#a8692f", seedL: "#e1a95f", seedD: "#70431d",
      wood: "#8a5f3d", woodD: "#65422a", woodL: "#b58a60",
      sprout: "#6fa847", sproutL: "#a9d566",
      shade: "#3d6f42",
    },
    dark: {
      sky: "#3a4a78", orb: "#f3efd2", orbHalo: "#8c93c4", star: "#dfe3ff",
      far: "#23403a", grass: "#3f7652", grassD: "#2c5a41", grassL: "#62996a",
      soil: "#55392c", soilD: "#3d2a23", soilL: "#77533d", pebble: "#8a6e57",
      root: "#cfb590", rootD: "#8f7558", seed: "#b97a3c", seedL: "#efb96d", seedD: "#7a4a22",
      wood: "#8d6547", woodD: "#664531", woodL: "#bb9068",
      sprout: "#72b85a", sproutL: "#b4e07a",
      shade: "#1f4a3c",
    },
  };
  /* Each person gets one of these families of leaf colour: back, mid, mid-light, light. */
  const FOLIAGE = {
    light: [
      ["#3f7a43", "#5b9a4a", "#80b552", "#b4d367"],   // meadow
      ["#2f7560", "#48957a", "#6fb394", "#a5d5ac"],   // sage
      ["#587b2d", "#7c9c34", "#a6b93f", "#d3d566"],   // olive
      ["#2f7a4f", "#45a05b", "#6fc06a", "#aadd7f"],   // spring
    ],
    dark: [
      ["#2c6446", "#43895a", "#66ac66", "#9ccf7a"],
      ["#24605a", "#38847a", "#58a793", "#92cdb0"],
      ["#4b6430", "#708c3c", "#98ac4a", "#c4c86a"],
      ["#22684a", "#349058", "#59b56a", "#96d884"],
    ],
  };
  const BLOSSOMS = [
    ["#f6a9c4", "#fbd2df", "#e9779f"],   // pink
    ["#fdf3ec", "#ffffff", "#f1b9a4"],   // white
    ["#f9b79a", "#fdd9c6", "#ea8a69"],   // peach
    ["#c9b0ee", "#e4d7f8", "#9d7bd0"],   // lilac
  ];
  const FRUIT = [
    { body: "#d8433b", light: "#ff8a6d", dark: "#9d2a2e", shape: "apple" },
    { body: "#f0922b", light: "#ffc466", dark: "#c0641a", shape: "round" },
    { body: "#8d4a9e", light: "#c184d0", dark: "#5e2b70", shape: "plum" },
    { body: "#c22a4a", light: "#f36b7f", dark: "#861632", shape: "cherry" },
    { body: "#e0b12e", light: "#ffe27a", dark: "#a8781a", shape: "pear" },
  ];

  /* The trees a person can choose. Each keeps a little of the person's own habit from the seed.
   * One that `bears` is a fruit tree: it shows a little ripe fruit once in leaf, and more for every
   * page agreed. `squat` is how tall it grows next to the others. */
  const KINDS = {
    orange: {                     // a round, dark glossy crown
      leaf: 0, wide: 1.08, climb: 0.02, girth: 1, bloom: 1, thick: 0.86, bears: true,
      fruit: { body: "#f28c1b", light: "#ffc25c", dark: "#b85c0c", shape: "round" },
      light: ["#2c5c2e", "#3b7a37", "#549744", "#7db65a"], dark: ["#21492c", "#2f6338", "#468049", "#6ea262"],
    },
    avocado: {                    // tall, with big light leaves and dark fruit
      leaf: 4, wide: 0.96, climb: 0.14, girth: 1.05, bloom: ["#e9ee9a", "#f6f8c8", "#c3cc5a"], thick: 0.82, bears: true,
      fruit: { body: "#34461f", light: "#86a04c", dark: "#1b260f", shape: "avocado" },
      light: ["#5d8f3e", "#7aac49", "#9cc658", "#c2dd78"], dark: ["#47703a", "#5f8d45", "#7fa955", "#a6c573"],
    },
    coffee: {                     // a low, bushy shrub with clusters of red coffee cherries
      leaf: 0, wide: 1.18, climb: 0.06, girth: 0.8, bloom: 1, thick: 0.84, bears: true, squat: 0.76,
      fruit: { body: "#c62f2a", light: "#ff7d68", dark: "#7d1a1c", shape: "beans" },
      light: ["#1f4d33", "#2b6a3f", "#3f8a4c", "#66a85d"], dark: ["#193f2d", "#245839", "#377447", "#5c9459"],
    },
    oak: {                        // broad and sturdy: lobed leaves, acorns
      leaf: 5, wide: 1.08, climb: -0.12, girth: 1.65, bloom: 1, thick: 0.98,
      fruit: { body: "#b9833f", light: "#e4b877", dark: "#6f4a22", shape: "acorn" },
      light: ["#2f5e33", "#44793a", "#66963f", "#93b653"], dark: ["#23503a", "#356d43", "#52914f", "#83b566"],
    },
    willow: {                     // long hanging strands of narrow leaves, catkins
      leaf: 2, wide: 1.04, climb: 0.16, girth: 1.05, bloom: ["#f2df6b", "#fbf0b0", "#cfae38"], hangs: true, thick: 0.62,
      fruit: { body: "#d9cf5a", light: "#f7f0a8", dark: "#9a8f2e", shape: "catkin" },
      light: ["#6c8a3c", "#8cab47", "#b0c95e", "#d6e48c"], dark: ["#4a6436", "#678841", "#8aa957", "#b5cc7c"],
    },
    maple: {                      // pointed leaves in autumn colours, winged seeds
      leaf: 6, wide: 1.06, climb: 0.04, girth: 1.05, bloom: 1, thick: 0.92,
      fruit: { body: "#c08a4a", light: "#ecc68a", dark: "#7f5427", shape: "key" },
      light: ["#9d3522", "#c75224", "#e47f2a", "#f4ae44"], dark: ["#7c2c20", "#a54424", "#cb6a2b", "#e59743"],
    },
    blossom: {                    // a pink flowering cherry
      leaf: 1, wide: 1.14, climb: -0.03, girth: 0.9, bloom: 1, thick: 0.86, bears: true,
      fruit: { body: "#c22a4a", light: "#f36b7f", dark: "#861632", shape: "cherry" },
      light: ["#c4668a", "#e288a7", "#f4b0c8", "#fcd9e4"], dark: ["#8d4766", "#b16389", "#d587a8", "#eeb2c8"],
    },
  };

  /* ---- small maths ---- */
  function random(seed) {
    let a = (Number(seed) >>> 0) || 1;
    return function () {
      a = (a + 0x6d2b79f5) >>> 0;
      let t = a;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const smooth = (v) => { const t = clamp(v, 0, 1); return t * t * (3 - 2 * t); };
  const lerp = (a, b, t) => a + (b - a) * t;
  const at = (table, g) => {
    const i = Math.floor(clamp(g, 0, 7));
    return i >= 7 ? table[7] : lerp(table[i], table[i + 1], g - i);
  };
  const n1 = (v) => Math.round(v * 10) / 10;
  const count = (v, most) => clamp(Math.floor(Number(v) || 0), 0, most);
  /* A table's number at growth g, with everything past stage 2 cut down to `k` of itself. */
  const grown = (table, g, k) => (g <= 2 ? at(table, g) : table[2] + (at(table, g) - table[2]) * k);

  /* A cubic curve as four [x, y] points. */
  function bez(c, t) {
    const u = 1 - t;
    const a = u * u * u, b = 3 * u * u * t, d = 3 * u * t * t, e = t * t * t;
    return [a * c[0][0] + b * c[1][0] + d * c[2][0] + e * c[3][0],
      a * c[0][1] + b * c[1][1] + d * c[2][1] + e * c[3][1]];
  }
  function normal(c, t) {
    const p = bez(c, Math.max(0, t - 0.01)), q = bez(c, Math.min(1, t + 0.01));
    const dx = q[0] - p[0], dy = q[1] - p[1];
    const l = Math.hypot(dx, dy) || 1;
    return [-dy / l, dx / l];
  }

  /* A smooth path through points (Catmull-Rom as cubics), open or closed. */
  function through(pts, closed, cmds) {
    const n = pts.length;
    const get = (i) => (closed ? pts[(i + n) % n] : pts[clamp(i, 0, n - 1)]);
    cmds.push(["M", pts[0][0], pts[0][1]]);
    for (let i = 0; i < (closed ? n : n - 1); i += 1) {
      const a = get(i - 1), b = get(i), c = get(i + 1), d = get(i + 2);
      cmds.push(["C", b[0] + (c[0] - a[0]) / 6, b[1] + (c[1] - a[1]) / 6,
        c[0] - (d[0] - b[0]) / 6, c[1] - (d[1] - b[1]) / 6, c[0], c[1]]);
    }
    if (closed) cmds.push(["Z"]);
    return cmds;
  }

  /* A tapering limb along curve `c`: width w0 at the start, w1 at the tip, round at the tip. */
  function limb(c, w0, w1, flare, steps) {
    const left = [], right = [];
    for (let i = 0; i <= steps; i += 1) {
      const t = i / steps;
      const p = bez(c, t), nm = normal(c, t);
      const w = lerp(w0, w1, Math.pow(t, 0.75)) / 2 + flare * Math.pow(1 - t, 7);
      left.push([p[0] + nm[0] * w, p[1] + nm[1] * w]);
      right.push([p[0] - nm[0] * w, p[1] - nm[1] * w]);
    }
    const cmds = through(left, false, []);
    const tip = bez(c, 1), before = bez(c, 0.96);
    const l = Math.hypot(tip[0] - before[0], tip[1] - before[1]) || 1;
    const fx = tip[0] + ((tip[0] - before[0]) / l) * w1, fy = tip[1] + ((tip[1] - before[1]) / l) * w1;
    const end = right[right.length - 1];
    cmds.push(["Q", fx, fy, end[0], end[1]]);
    right.reverse();
    through(right, false, []).slice(1).forEach((s) => cmds.push(s));
    cmds.push(["Z"]);
    return cmds;
  }

  /* One leaf from its stalk (x, y) pointing along `a`. Seven shapes. */
  function leaf(x, y, a, len, kind) {
    const wide = [0.62, 0.86, 0.36, 0.72, 0.56, 0.68, 1][kind];
    const ux = Math.cos(a), uy = Math.sin(a);
    const P = (u, v) => [x + ux * u * len - uy * v * len, y + uy * u * len + ux * v * len];
    const h = wide / 2;
    let left, right, tip = P(1, 0);
    if (kind === 5) {                       // oak, three lobes a side
      const out = [["M", x, y]];
      const Q = (a1, b1) => out.push(["Q", a1[0], a1[1], b1[0], b1[1]]);
      Q(P(0.08, h * 1.4), P(0.3, h * 0.55));
      Q(P(0.42, h * 2.1), P(0.62, h * 0.8));
      Q(P(1.02, h * 1.9), P(1.04, 0));
      Q(P(1.02, -h * 1.9), P(0.62, -h * 0.8));
      Q(P(0.42, -h * 2.1), P(0.3, -h * 0.55));
      Q(P(0.08, -h * 1.4), [x, y]);
      out.push(["Z"]);
      return out;
    }
    if (kind === 6) {                       // maple, five points
      const half = [[0.3, 0.55], [0.4, 0.22], [0.7, 0.48], [0.68, 0.17], [1.08, 0]];
      const all = half.concat(half.slice(0, 4).reverse().map((q) => [q[0], -q[1]]));
      return [["M", x, y]].concat(all.map((q) => ["L", ...P(q[0], q[1] * h * 2)]), [["Z"]]);
    }
    if (kind === 1) {                       // round
      left = [P(0.05, h * 1.25), P(0.85, h * 1.2)]; right = [P(0.85, -h * 1.2), P(0.05, -h * 1.25)];
    } else if (kind === 2) {                // willow, a little curled
      tip = P(1.15, 0.14);
      left = [P(0.25, h * 1.3), P(0.7, h * 1.3)]; right = [P(0.75, -h * 0.5), P(0.25, -h)];
    } else if (kind === 3) {                // heart
      left = [P(-0.2, h * 1.7), P(0.6, h * 1.25)]; right = [P(0.6, -h * 1.25), P(-0.2, -h * 1.7)];
    } else if (kind === 4) {                // teardrop, heavy at the far end
      left = [P(0.35, h * 0.55), P(0.85, h * 1.9)]; right = [P(0.85, -h * 1.9), P(0.35, -h * 0.55)];
    } else {                                // almond
      left = [P(0.2, h * 1.35), P(0.7, h * 1.05)]; right = [P(0.7, -h * 1.05), P(0.2, -h * 1.35)];
    }
    return [["M", x, y], ["C", left[0][0], left[0][1], left[1][0], left[1][1], tip[0], tip[1]],
      ["C", right[0][0], right[0][1], right[1][0], right[1][1], x, y], ["Z"]];
  }

  /* A soft mass of foliage with a scalloped, leafy edge. */
  function blob(x, y, r, wobble, turn) {
    const n = wobble.length;
    const P = (i, k) => {
      const a = turn + (i / n) * Math.PI * 2;
      return [x + Math.cos(a) * r * k, y + Math.sin(a) * r * k * 0.84];
    };
    const first = P(0, wobble[0]);
    const cmds = [["M", first[0], first[1]]];
    for (let i = 0; i < n; i += 1) {
      const c = P(i + 0.5, (wobble[i] + wobble[(i + 1) % n]) * 0.5 * 1.24);
      const e = P(i + 1, wobble[(i + 1) % n]);
      cmds.push(["Q", c[0], c[1], e[0], e[1]]);
    }
    cmds.push(["Z"]);
    return cmds;
  }

  /* ---- the recipe: everything to paint, back to front ---- */
  function build(tree, g, opts) {
    const small = !!(opts && opts.small);
    const theme = opts && opts.dark ? "dark" : "light";
    const P = PALETTES[theme];
    g = clamp(Number.isFinite(g) ? g : 0, 0, 7);
    const seed = (Number(tree && tree.seed) >>> 0) || 1;
    const stream = (salt) => random((seed ^ Math.imul(salt, 0x9e3779b1)) >>> 0);
    const look = stream(1);
    let greens = FOLIAGE[theme][Math.floor(look() * 4)];
    let bloom = BLOSSOMS[Math.floor(look() * 4)];
    let fruit = FRUIT[Math.floor(look() * 5)];
    let mainLeaf = Math.floor(look() * 5);
    const lean = (look() - 0.5) * 30;
    const sway = look() < 0.5 ? -1 : 1;
    // the tree's habit: how wide it spreads, how steeply its limbs climb, how much its trunk turns
    let wideK = 0.8 + look() * 0.42;
    let climb = (look() - 0.4) * 0.46;
    const crook = look() < 0.5 ? -1 : 1;
    // a chosen tree takes its own shape and colours; "atlas" keeps what the seed gave
    const name = String((tree && tree.kind) || "");
    const chosen = Object.prototype.hasOwnProperty.call(KINDS, name) ? KINDS[name] : null;
    if (chosen) {
      greens = chosen[theme];
      bloom = Array.isArray(chosen.bloom) ? chosen.bloom : BLOSSOMS[chosen.bloom];
      fruit = chosen.fruit;
      mainLeaf = chosen.leaf;
      wideK = chosen.wide + (wideK - 1.01) * 0.3;
      climb = chosen.climb + (climb - 0.046) * 0.3;
    }

    const groups = [];
    let shapes = null;
    const group = (name, pivot, turn) => {
      shapes = [];
      groups.push({ name, pivot: pivot || null, turn: turn === undefined ? -1 : turn, shapes });
    };
    const path = (cmds, fill, op, stroke, width) =>
      shapes.push({
        d: cmds, fill: fill || null, op: op === undefined ? 1 : op, stroke: stroke || null, w: width || 0,
      });
    const oval = (cx, cy, rx, ry, fill, op, turn) => {
      if (rx <= 0.05 || op <= 0.005) return;
      const k = 0.5523, c = Math.cos(turn || 0), s = Math.sin(turn || 0);
      const Q = (x, y) => [cx + x * c - y * s, cy + x * s + y * c];
      const pt = [[rx, 0], [rx, ry * k], [rx * k, ry], [0, ry], [-rx * k, ry], [-rx, ry * k], [-rx, 0],
        [-rx, -ry * k], [-rx * k, -ry], [0, -ry], [rx * k, -ry], [rx, -ry * k]].map((q) => Q(q[0], q[1]));
      const cmds = [["M", pt[0][0], pt[0][1]]];
      for (let i = 0; i < 4; i += 1) {
        const a = pt[i * 3 + 1], b = pt[i * 3 + 2], e = pt[(i * 3 + 3) % 12];
        cmds.push(["C", a[0], a[1], b[0], b[1], e[0], e[1]]);
      }
      cmds.push(["Z"]);
      path(cmds, fill, op);
    };
    const line = (cmds, stroke, width, op) => path(cmds, null, op, stroke, width);

    /* -- sky: a soft glow, and a sun or a moon -- */
    group("sky");
    const skyR = lerp(92, 164, smooth(g / 7));
    const skyY = lerp(262, 160, smooth(g / 6));
    [1, 0.88, 0.76, 0.64, 0.52, 0.4].forEach((k) => oval(MID, skyY, skyR * k,
      Math.min(skyR * k * 0.96, 156 * k), P.sky, theme === "dark" ? 0.07 : 0.11));
    const orbX = sway > 0 ? 56 : 344;
    oval(orbX, 58, 24, 24, P.orbHalo, 0.28);
    if (theme === "dark") {
      path([["M", orbX - 2, 45], ["C", orbX + 17, 45, orbX + 17, 72, orbX - 2, 72],
        ["C", orbX + 7, 65, orbX + 7, 52, orbX - 2, 45], ["Z"]], P.orb, 0.95);
    } else {
      oval(orbX, 58, 13, 13, P.orb, 0.95);
    }
    const stars = stream(2);
    for (let i = 0; i < (small ? 0 : 12); i += 1) {
      const x = 30 + stars() * 340, y = 24 + stars() * 130, r = 0.8 + stars() * 1.2;
      if (theme === "dark" && Math.abs(x - orbX) > 28) {
        path([["M", x, y - r * 2], ["Q", x, y, x + r * 2, y], ["Q", x, y, x, y + r * 2],
          ["Q", x, y, x - r * 2, y], ["Q", x, y, x, y - r * 2], ["Z"]], P.star, 0.55);
      }
    }

    /* -- ground: far hill, soil cut away, grass on top -- */
    group("ground");
    const hill = at(HILL, g);
    path([["M", 30, GROUND + 4], ["C", 70, GROUND - 34 - hill * 6, 120, GROUND - 30, 164, GROUND - 10],
      ["C", 222, GROUND - 40 - hill * 8, 320, GROUND - 36, 372, GROUND + 4], ["Z"]], P.far, 0.75);
    const top = [["M", 22, GROUND + 8], ["C", 70, GROUND - 8, 140, GROUND - 6, MID, GROUND - 7],
      ["C", 262, GROUND - 6, 330, GROUND - 6, 378, GROUND + 8]];
    path(top.concat([["C", 384, 356, 344, 388, 276, 390], ["C", 228, 396, 150, 394, 106, 389],
      ["C", 46, 384, 16, 352, 22, GROUND + 8], ["Z"]]), P.soil, 1);
    path([["M", 30, 352], ["C", 92, 340, 150, 364, 214, 356], ["C", 280, 348, 330, 364, 372, 346],
      ["C", 364, 374, 334, 388, 276, 390], ["C", 228, 396, 150, 394, 106, 389], ["C", 68, 386, 40, 374, 30, 352],
      ["Z"]], P.soilD, 0.8);
    const bits = stream(3);
    for (let i = 0; i < (small ? 5 : 26); i += 1) {
      const x = 46 + bits() * 308, y = 332 + bits() * 50, r = 1 + bits() * 3;
      oval(x, y, r * 1.35, r, i % 3 === 0 ? P.pebble : P.soilL, i % 3 === 0 ? 0.55 : 0.8, bits() - 0.5);
    }

    /* -- roots: one for each thing known, more spread as it grows -- */
    group("roots");
    const rr = stream(4);
    const known = count(tree && tree.roots, 40);
    const nRoots = clamp(3 + Math.ceil(known / 2), 3, 9);
    const part = share(tree && tree.fullness);
    const reach = grown(ROOTS, g, part);
    const baseW = grown(WIDTH, g, part) * (chosen ? lerp(1, chosen.girth, smooth((g - 2) / 2)) : 1);
    const start = lerp(345, GROUND - 3, smooth(g));
    for (let i = 0; i < nRoots; i += 1) {
      const side = i % 2 === 0 ? -1 : 1;
      const spread = ((Math.floor(i / 2) + 0.35 + rr() * 0.5) / Math.ceil(nRoots / 2));
      const wig = rr() - 0.5, deep = rr();
      const born = i < 3 ? (i === 0 ? 0 : 0.5) : 0.8 + (i - 3) * 0.35;
      const s = smooth((g - born + 0.5) / 1.2);
      if (s <= 0) continue;
      const len = reach * (0.75 + deep * 0.5) * s;
      const ex = MID + side * len * (0.25 + spread * 1.45);
      const ey = Math.min(384, start + len * (0.95 - spread * 0.62) + 6);
      const x0 = MID + side * baseW * 0.22 * spread;
      const c = [[x0, start], [x0 + side * len * 0.45 * spread, start + 8 + wig * 8],
        [lerp(x0, ex, 0.65) + wig * 24, lerp(start, ey, 0.55) + 10], [ex, ey]];
      const w = clamp(baseW * 0.3, 1.2, 8) * (1 - spread * 0.35);
      path(limb(c, w, 0.6, 0, small ? 6 : 10), P.root, 0.92);
      if (!small && g > 1.4) {
        for (let k = 0; k < 2; k += 1) {
          const t = 0.45 + k * 0.25;
          const p = bez(c, t), dir = k === 0 ? side : -side;
          const l = len * 0.24;
          line([["M", p[0], p[1]], ["Q", p[0] + dir * l * 0.7, p[1] + l * 0.2,
            p[0] + dir * l, Math.min(386, p[1] + l * 0.8)]], P.rootD, 1.1, 0.85);
        }
      }
    }

    /* -- the grass lies over the top of the roots -- */
    group("turf");
    path(top.concat([["C", 352, GROUND + 22, 292, GROUND + 6, 246, GROUND + 10],
      ["C", 206, GROUND + 14, 170, GROUND + 6, 130, GROUND + 11], ["C", 90, GROUND + 16, 50, GROUND + 8,
        22, GROUND + 8], ["Z"]]), P.grass, 1);
    line(top, P.grassL, 2.4, 0.9);
    const gr = stream(5);
    for (let i = 0; i < (small ? 6 : 24); i += 1) {
      const x = 34 + gr() * 332, h = 4 + gr() * 8, tilt = (gr() - 0.5) * 7, dy = gr() * 7;
      const k = Math.abs(x - MID) / 178;
      const y = GROUND - 5 + k * k * 12 + dy;
      if (g < 1 && Math.abs(x - MID) < 26) continue;
      path([["M", x - 3.2, y + 1], ["Q", x - 2, y - h * 0.5, x - 3 + tilt * 0.5, y - h * 0.8],
        ["Q", x - 0.5, y - h * 0.5, x + tilt, y - h], ["Q", x + 1, y - h * 0.4, x + 3.4, y + 1], ["Z"]],
      i % 3 === 0 ? P.grassL : P.grassD, 0.95);
    }
    for (let i = 0; i < (small ? 0 : 7); i += 1) {
      const x = 46 + gr() * 308, y = GROUND + 1 + gr() * 7, born = 1 + gr() * 5;
      const s = smooth(g - born);
      if (Math.abs(x - MID) < 34 || s <= 0) continue;
      for (let k = 0; k < 5; k += 1) {
        const a = (k / 5) * Math.PI * 2 + i;
        oval(x + Math.cos(a) * 2.3 * s, y + Math.sin(a) * 1.8 * s, 1.9 * s, 1.5 * s, bloom[i % 2], 0.95);
      }
      oval(x, y, 1.3 * s, 1.1 * s, "#f6c94a", 1);
    }

    /* -- the seed: whole at first, then an empty husk that fades away -- */
    group("seed");
    const husk = 1 - smooth((g - 1.6) / 1.2);
    if (husk > 0) {
      const sy = 345, turn = -0.5 * sway;
      const split = smooth(g);
      const k = lerp(1.25, 0.8, split);
      oval(MID, sy + 2, 30, 24, P.soilD, 0.6 * husk);
      oval(MID, sy, 22, 20, P.seedL, 0.16 * husk);
      oval(MID, sy, 13.5 * k, 18 * k * 0.86, P.seedD, husk, turn);
      oval(MID - 0.8, sy - 1, 11.8 * k, 14 * k, P.seed, husk, turn);
      oval(MID - 4.5 * k, sy - 5 * k, 3.4 * k, 6.5 * k, P.seedL, 0.9 * husk, turn + 0.25);
      line([["M", MID + 2 * sway, sy - 15 * k], ["Q", MID + 8 * sway, sy - 2, MID + 3 * sway, sy + 13 * k]],
        P.seedD, 1.3, 0.8 * husk);
      if (g < 1) {
        line([["M", MID, sy - 14 * k], ["Q", MID - 7 * sway, sy - 24, MID - 1, sy - 29 - g * 6]],
          P.sproutL, 4.2, 1);
        oval(MID - 1, sy - 30 - g * 6, 3.4, 4.2, P.sproutL, 1);
        path([["M", 162, GROUND - 3], ["C", 176, GROUND - 6, 180, GROUND - 17, MID, GROUND - 17],
          ["C", 221, GROUND - 17, 225, GROUND - 6, 240, GROUND - 3], ["Q", MID, GROUND + 4, 162, GROUND - 3], ["Z"]],
        P.soil, 1 - g);
        path([["M", 178, GROUND - 9], ["Q", 186, GROUND - 16, 198, GROUND - 15],
          ["Q", 188, GROUND - 11, 178, GROUND - 9], ["Z"]], P.soilL, 1 - g);
        [[170, 0], [232, 1], [216, 2]].forEach((o) => oval(o[0], GROUND - 4, 3.6 - o[1] * 0.6, 2.6, P.soilD, 1 - g));
      }
    }

    /* -- the trunk -- */
    group("wood");
    const H = grown(HEIGHT, g, part) * (chosen && chosen.squat ? lerp(1, chosen.squat, smooth((g - 2) / 2)) : 1);
    const W = baseW;
    const green = 1 - smooth((g - 2) / 1.1);          // a soft stem turns to bark
    const tw = stream(6);
    const bend1 = crook * (14 + tw() * 24), bend2 = -crook * (8 + tw() * 26);
    const k = smooth(g / 5);
    const trunk = [[MID, GROUND + 1],
      [MID + bend1 * k - lean * 0.2 * k, GROUND - H * 0.36],
      [MID + bend2 * k + lean * 0.6 * k, GROUND - H * 0.68],
      [MID + lean * k, GROUND - H]];
    if (g > 0.3) {
      const young = smooth((g - 0.3) / 0.7);
      const c = g >= 1 ? trunk : [trunk[0], bez(trunk, young * 0.33), bez(trunk, young * 0.66), bez(trunk, young)];
      const tip = Math.max(2.2, W * 0.16);
      const flare = W * 0.36 * smooth((g - 2.5) / 2);
      if (green < 1) {
        path(limb(c, W, tip, flare, small ? 10 : 18), P.wood, 1);
        // shade down one side, light down the other
        const shift = (dx) => c.map((p, i) => [p[0] + dx * (1 - i * 0.22), p[1]]);
        path(limb(shift(W * 0.2 * sway), W * 0.42, tip * 0.2, flare * 0.55, small ? 8 : 14), P.woodD, 0.75);
        path(limb(shift(-W * 0.24 * sway), W * 0.16, 0.3, 0, small ? 8 : 14), P.woodL, 0.8);
      }
      if (green > 0) path(limb(c, W, tip, 0, small ? 8 : 14), P.sprout, green);
      if (!small && g > 3.4) {
        const bark = stream(7);
        const op = smooth(g - 3.4) * 0.7;
        for (let i = 0; i < 9; i += 1) {
          const t = 0.06 + bark() * 0.5, off = (bark() - 0.5) * 0.55;
          const p = bez(trunk, t), q = bez(trunk, t + 0.07 + bark() * 0.07), nm = normal(trunk, t);
          const d = off * lerp(W, W * 0.3, t);
          line([["M", p[0] + nm[0] * d, p[1] + nm[1] * d],
            ["Q", (p[0] + q[0]) / 2 + nm[0] * d * 1.35, (p[1] + q[1]) / 2, q[0] + nm[0] * d, q[1] + nm[1] * d]],
          P.woodD, 1.2, op);
        }
      }
    }

    // grass in front of the foot of the trunk, so it stands in the ground and not on it
    if (g > 1.5) {
      const foot = W / 2 + W * 0.36 * smooth((g - 2.5) / 2);
      const s = smooth(g - 1.5);
      [-1.15, -0.55, 0.2, 0.7, 1.2].forEach((o, i) => {
        const x = MID + o * foot, y = GROUND + 1.5 + (i % 2) * 2, h = (6 + (i % 3) * 3) * s;
        path([["M", x - 5, y + 1], ["Q", x - 3, y - h * 0.5, x - 5, y - h * 0.8],
          ["Q", x - 1, y - h * 0.5, x + 1, y - h], ["Q", x + 1.5, y - h * 0.4, x + 5, y - h * 0.7],
          ["Q", x + 3, y - h * 0.3, x + 5, y + 1], ["Q", x, y + 3, x - 5, y + 1], ["Z"]],
            i % 2 ? P.grass : P.grassD, 1);
      });
    }

    /* -- the limbs: one main branch for each recording -- */
    const br = stream(8);
    const recs = count(tree && tree.branches, 9);
    const nMain = recs || 2;                          // two small ones before the first recording
    const clumps = [];
    const limbs = [];
    const first = br() < 0.5 ? -1 : 1;
    for (let i = 0; i < nMain; i += 1) {
      const f = nMain === 1 ? 0.5 : i / (nMain - 1);
      const side = i % 2 === 0 ? first : -first;
      const t = 0.4 + 0.46 * f + (br() - 0.5) * 0.06;
      const rise = lerp(0.3, 0.96, f) + climb + (br() - 0.5) * 0.28;   // radians above flat
      const lenK = lerp(0.62, 0.42, f) + br() * 0.12;
      const bow = 0.3 + br() * 0.5;
      const extra = [br(), br(), br()];
      const born = 1.9 + (i / nMain) * 1.5;
      const s = smooth((g - born) / 1.5);
      const root = bez(trunk, t);
      const len = H * lenK * (recs === 0 ? 0.7 : 1) * s;
      const ex = root[0] + side * Math.cos(rise) * len * 1.18 * wideK;
      const ey = root[1] - Math.sin(rise) * len;
      const c = [root,
        [root[0] + side * len * 0.34 * wideK, root[1] - len * 0.08 * bow],
        [lerp(root[0], ex, 0.72) + side * len * 0.06, lerp(root[1], ey, 0.5) + len * 0.08 * (extra[0] - 0.5)],
        [ex, ey]];
      if (s > 0) {
        const w = Math.max(1.4, W * lerp(0.52, 0.36, f) * (0.35 + 0.65 * s));
        limbs.push({ c, w, side, len, s, extra, i });
        clumps.push({ x: ex, y: ey, r: 1, g: i, s });
        const m = bez(c, 0.62);
        clumps.push({ x: m[0] + side * 3, y: m[1] - len * 0.2, r: 0.82, g: i, s });
      }
    }
    limbs.forEach((l) => {
      path(limb(l.c, l.w, 1.2, 0, small ? 6 : 10), P.wood, 1);
      if (!small && l.w > 4) {
        const top2 = l.c.map((p, j) => [p[0], p[1] - l.w * 0.2 * (1 - j * 0.25)]);
        path(limb(top2, l.w * 0.2, 0.2, 0, 8), P.woodL, 0.65);
      }
      // two twigs off each limb
      for (let j = 0; j < 2; j += 1) {
        const t = j === 0 ? 0.42 : 0.68;
        const p = bez(l.c, t);
        const up = j === 0 ? 1 : -0.35;
        const tl = l.len * (0.28 + l.extra[j + 1] * 0.16);
        const e = [p[0] + l.side * tl * (j === 0 ? 0.25 : 0.85), p[1] - tl * (up > 0 ? 0.95 : -0.12)];
        const c = [p, [p[0] + l.side * tl * 0.2, p[1] - tl * 0.3 * up],
          [lerp(p[0], e[0], 0.7), lerp(p[1], e[1], 0.75)], e];
        path(limb(c, Math.max(1.1, l.w * 0.42), 0.7, 0, small ? 4 : 7), P.wood, 1);
        if (l.len > 24) clumps.push({ x: e[0], y: e[1], r: 0.7, g: l.i, s: l.s });
      }
    });
    // the crown over the top of the trunk
    if (g > 1.9) {
      const s = smooth((g - 1.9) / 1.4);
      const tip = bez(trunk, 1);
      const spread = H * 0.2 * wideK;
      clumps.push({ x: tip[0], y: tip[1] - 2, r: 1.08, g: nMain, s });
      [[-1, 0.62, 0.9], [1, 0.55, 0.9], [-0.45, -0.18, 0.82], [0.5, -0.12, 0.8]].forEach((o, j) => {
        const born = smooth((g - 3.2 - j * 0.2) / 1.3);
        if (born <= 0) return;
        const x = tip[0] + o[0] * spread * born, y = tip[1] + o[1] * spread;
        line([["M", bez(trunk, 0.86)[0], bez(trunk, 0.86)[1]], ["Q", tip[0], y + 8, x, y]], P.wood, 2.2, born);
        clumps.push({ x, y, r: o[2], g: nMain, s: born });
      });
    }

    // however wide the habit, the crown stays inside the picture
    clumps.forEach((c) => { c.x = clamp(c.x, 60, 340); c.y = Math.max(c.y, 56); });

    /* -- the youngest leaves, on the stem of a seedling and a sprout -- */
    const baby = 1 - smooth((g - 3.1) / 0.8);
    if (g > 0.35 && baby > 0) {
      group("baby", [MID, GROUND], 0);
      const grow = smooth((g - 0.35) / 0.65);
      const tip = bez(trunk, g >= 1 ? 1 : smooth((g - 0.3) / 0.7));
      const size = lerp(25, 29, smooth(g - 1)) * grow * lerp(0.6, 1, baby);
      const pair = (x, y, len, a, kind, fill, light) => {
        [-1, 1].forEach((side) => {
          const ang = side < 0 ? Math.PI + a : -a;
          path(leaf(x, y, ang, len, kind), fill, baby);
          line([["M", x, y], ["Q", x + Math.cos(ang) * len * 0.45, y + Math.sin(ang) * len * 0.45 - 1,
            x + Math.cos(ang) * len * 0.8, y + Math.sin(ang) * len * 0.8]], light, 1.1, baby * 0.9);
        });
      };
      pair(tip[0], tip[1] + 1, size, 0.42, 1, P.sprout, P.sproutL);
      const two = smooth((g - 1.25) / 0.75);
      if (two > 0) {
        const m = bez(trunk, 0.58);
        pair(m[0], m[1], 24 * two, 0.2, mainLeaf, greens[2], greens[3]);
        path(leaf(tip[0], tip[1], -1.75, 17 * two, mainLeaf), P.sproutL, baby);
        path(leaf(tip[0], tip[1], -1.2, 13 * two, mainLeaf), P.sprout, baby);
      }
    }

    /* -- the canopy: soft masses behind, then every leaf, blossom and fruit -- */
    const radius = grown(CLUMP, g, part);
    const words = count(tree && tree.leaves, 400);
    const total = Math.round((at(LEAVES, g) + Math.min(words, 400) * 0.3 * smooth((g - 2.5) / 2.5)) * part
      * (chosen ? chosen.thick * (small ? 0.85 : 1) : 1));
    const owners = nMain + 1;
    const fill = small ? 0.34 : 1;
    const nLeaf = Math.round(total * fill);
    const soft = smooth((g - 2.6) / 1.8);
    const spots = stream(9);
    const wob = [];
    const turns = [];
    for (let i = 0; i < 48; i += 1) {
      wob.push([0, 1, 2, 3, 4, 5, 6, 7, 8, 9].map(() => 0.86 + spots() * 0.28));
      turns.push(spots() * Math.PI * 2);
    }
    // the back of the crown, behind everything that sways
    group("back");
    if (soft > 0) {
      clumps.forEach((c, i) => {
        path(blob(c.x, c.y + radius * 0.2, radius * c.r * 0.98 * c.s, wob[i % 48], turns[i % 48]), P.shade,
          0.26 * soft);
      });
    }
    const lf = stream(10);
    const made = [];
    for (let i = 0; i < nLeaf; i += 1) {
      const u = lf(), v = lf(), w = lf(), z = lf(), q = lf();
      if (!clumps.length) continue;
      const c = clumps[i % clumps.length];
      const a = u * Math.PI * 2, d = Math.sqrt(v) * radius * c.r * 1.08 * c.s;
      const x = c.x + Math.cos(a) * d, y = c.y + Math.sin(a) * d * 0.84;
      const out = Math.atan2(y - c.y + 6, x - c.x) + (w - 0.5) * 1.5;
      const height = (y - c.y) / (radius || 1) + (x - c.x) * sway * 0.35 / (radius || 1);
      let tone = height < -0.45 ? 3 : height < 0 ? 2 : height < 0.55 ? 1 : 0;
      if (z > 0.86) tone = Math.min(3, tone + 1);
      else if (z < 0.14) tone = Math.max(0, tone - 1);
      const kind = chosen || q < 0.72 ? mainLeaf : (mainLeaf + 1 + Math.floor(q * 50) % 2) % 5;
      const size = (7.5 + w * 5) * (small ? 1.75 : 1) * (kind >= 5 ? 1.25 : 1) * lerp(0.75, 1, smooth((g - 3) / 2))
        * smooth((total * fill - i) / 14 + 0.35) * clamp(c.s * 1.6, 0, 1);
      made.push({ g: c.g, tone, x, y, a: out, size, kind, vein: !small && i % 6 === 0 && tone > 1 });
    }

    const nBloom = clamp(count(tree && tree.blossoms, 400), 0, 24);
    const bloomS = smooth(g - 4.4);
    // in blossom the whole crown is dusted too; a grown tree keeps only a little
    const full = smooth((g - 5.1) / 0.9);
    const fading = smooth(g - 6.1);
    const dust = Math.round((small ? 45 : 84) * full * (1 - 0.72 * fading) * part);
    const flowers = [];
    // a cluster of four for every page read to them
    for (let page = 0; page < nBloom && clumps.length && bloomS > 0; page += 1) {
      const heart = stream(1000 + page);
      const c = clumps[(page * 5 + 1) % clumps.length];
      const a = heart() * Math.PI * 2, d = Math.sqrt(heart()) * radius * c.r * 0.8 * c.s;
      for (let j = 0; j < (small ? 1 : 4); j += 1) {
        const u = heart(), v = heart(), w = heart();
        flowers.push({
          g: c.g, x: c.x + Math.cos(a) * d + (u - 0.5) * 14, y: c.y + Math.sin(a) * d * 0.8 + (v - 0.5) * 12,
          s: (3.3 + w * 1.5) * bloomS * (small ? 2 : 1), turn: u * 6, tone: w > 0.62 ? 1 : 0,
        });
      }
    }
    const bl = stream(11);
    for (let i = 0; i < dust && clumps.length; i += 1) {
      const u = bl(), v = bl(), w = bl();
      const c = clumps[(i * 3) % clumps.length];
      const a = u * Math.PI * 2, d = (0.25 + 0.8 * Math.sqrt(v)) * radius * c.r * c.s;
      flowers.push({ g: c.g, x: c.x + Math.cos(a) * d, y: c.y + Math.sin(a) * d * 0.8,
        s: (2.6 + w * 1.7) * full * (small ? 1.8 : 1), turn: w * 6, tone: w > 0.55 ? 1 : 0 });
    }

    const bears = !!(chosen && chosen.bears);
    const agreed = count(tree && tree.fruit, 400);
    const nFruit = clamp(bears && g > 3 ? agreed + 3 : agreed, 0, 24);
    const ripe = smooth(g - 6);
    let fruitS = nFruit ? (0.45 * smooth(g - 5.1) + 0.55 * ripe) : 0;
    if (bears) fruitS = Math.max(fruitS, 0.72 * smooth(g - 3));
    const fr = stream(12);
    const fruits = [];
    for (let i = 0; i < nFruit && clumps.length; i += 1) {
      const u = fr(), v = fr();
      const c = clumps[(i * 3 + 2) % clumps.length];
      // spread round each clump by the golden angle, so two fruit never sit on each other
      const a = i * 2.39996 + u * 0.6, d = (0.35 + v * 0.5) * radius * c.r * c.s;
      fruits.push({ g: c.g, x: c.x + Math.cos(a) * d, y: c.y + Math.abs(Math.sin(a)) * d * 0.7 + 3 });
    }

    const pivots = [];
    for (let owner = 0; owner < owners; owner += 1) {
      const mine = clumps.map((c, i) => ({ c, i })).filter((e) => e.c.g === owner);
      if (!mine.length) continue;
      const pivot = owner < nMain ? (limbs.find((l) => l.i === owner) || limbs[0]).c[0] : bez(trunk, 0.8);
      pivots[owner] = pivot;
      group("crown" + owner, pivot, owner);
      if (soft > 0) {
        mine.forEach((e) => {
          const r = radius * e.c.r * e.c.s;
          path(blob(e.c.x, e.c.y, r * 0.86, wob[(e.i + 7) % 48], turns[e.i % 48] + 1), greens[0], 0.82 * soft);
          path(blob(e.c.x - r * 0.16 * sway, e.c.y - r * 0.2, r * 0.6, wob[(e.i + 13) % 48], turns[e.i % 48] + 2),
            greens[1], 0.66 * soft);
          path(blob(e.c.x - r * 0.28 * sway, e.c.y - r * 0.38, r * 0.3, wob[(e.i + 19) % 48], turns[e.i % 48] + 3),
            greens[2], 0.5 * soft);
        });
      }
      const pink = full * (1 - fading);
      if (pink > 0.02) {
        mine.forEach((e) => {
          const r = radius * e.c.r * e.c.s;
          path(blob(e.c.x - r * 0.12 * sway, e.c.y - r * 0.24, r * 0.66, wob[(e.i + 23) % 48], turns[e.i % 48] + 4),
            bloom[0], 0.82 * pink);
          path(blob(e.c.x - r * 0.24 * sway, e.c.y - r * 0.4, r * 0.38, wob[(e.i + 29) % 48], turns[e.i % 48] + 5),
            bloom[1], 0.85 * pink);
        });
      }
      const own = made.filter((l) => l.g === owner).sort((a, b) => a.tone - b.tone);
      own.forEach((l) => {
        if (l.size < 0.8) return;
        const x = l.x - Math.cos(l.a) * l.size * 0.5, y = l.y - Math.sin(l.a) * l.size * 0.5;
        path(leaf(x, y, l.a, l.size, l.kind), greens[l.tone], 1);
        if (l.vein) {
          line([["M", x, y], ["L", x + Math.cos(l.a) * l.size * 0.72, y + Math.sin(l.a) * l.size * 0.72]],
            greens[l.tone - 2], 0.7, 0.75);
        }
      });
      // a willow: strands that hang from its bigger masses, narrow leaves down each
      if (chosen && chosen.hangs && soft > 0) {
        // about the same number of strands however many masses there are
        const each = clamp(Math.round((small ? 8 : 24) / clumps.filter((c) => c.r >= 0.8).length), 1, 4);
        mine.filter((e) => e.c.r >= 0.8).forEach((e) => {
          const hang = stream(2000 + e.i);
          const r = radius * e.c.r * e.c.s;
          for (let k = 0; k < each; k += 1) {
            const x = e.c.x + (k - (each - 1) / 2) * r * 0.55 + (hang() - 0.5) * 5;
            const y = e.c.y + r * (0.1 + hang() * 0.3);
            const endX = clamp(x + (x < MID ? -1 : 1) * (2 + hang() * 8), 30, 370);
            const endY = Math.min(GROUND - 6, y + r * (2 + hang() * 1.8) * soft);
            const c = [[x, y], [x + (endX - x) * 0.7, y + (endY - y) * 0.15],
              [endX, y + (endY - y) * 0.55], [endX, endY]];
            line([["M", c[0][0], c[0][1]], ["C", c[1][0], c[1][1], c[2][0], c[2][1], c[3][0], c[3][1]]],
              greens[1], 1.1, 0.9 * soft);
            const n = small ? 2 : 5;
            for (let j = 1; j <= n; j += 1) {
              const p = bez(c, j / n);
              path(leaf(p[0], p[1], Math.PI / 2 + (j % 2 ? 0.45 : -0.45), (small ? 14 : 11) * soft, 2),
                greens[1 + ((j + k) % 3)], 1);
            }
          }
        });
      }
      flowers.filter((f) => f.g === owner).forEach((f) => {
        if (small) {
          oval(f.x, f.y, f.s, f.s, bloom[f.tone], 1);
          return;
        }
        const cmds = [];
        for (let p = 0; p < 5; p += 1) {
          const a = f.turn + (p / 5) * Math.PI * 2;
          const b = a - 0.62, c = a + 0.62, R = f.s * 1.75;
          cmds.push(["M", f.x, f.y], ["C", f.x + Math.cos(b) * R, f.y + Math.sin(b) * R,
            f.x + Math.cos(c) * R, f.y + Math.sin(c) * R, f.x, f.y], ["Z"]);
        }
        path(cmds, bloom[f.tone], 1);
        oval(f.x, f.y, f.s * 0.36, f.s * 0.36, f.tone ? bloom[2] : "#f5c542", 1);
      });
    }

    // fruit last, so no leaf of a neighbouring limb hides one; it swings with its own limb
    for (let owner = 0; owner < owners; owner += 1) {
      if (!pivots[owner] || !fruits.some((f) => f.g === owner)) continue;
      group("fruit" + owner, pivots[owner], owner);
      fruits.filter((f) => f.g === owner).forEach((f) => {
        const r = (small ? 10 : 8.2) * fruitS;
        if (r < 0.5) return;
        const x = f.x, y = f.y;
        const own = bears || ripe > 0.5;
        const skin = own ? fruit.body : greens[3];
        const glint = own ? fruit.light : "#e4efa6";
        const rim = own ? fruit.dark : greens[1];
        const ball = (cx, cy, rr0) => {
          oval(cx, cy, rr0 * 1.12, rr0 * 1.12, rim, 1);
          oval(cx - rr0 * 0.1, cy - rr0 * 0.1, rr0 * 0.93, rr0 * 0.93, skin, 1);
          oval(cx - rr0 * 0.36, cy - rr0 * 0.4, rr0 * 0.26, rr0 * 0.34, glint, 0.95, 0.6);
        };
        line([["M", x, y - r * 0.7], ["Q", x + 1, y - r * 1.5, x + 3 * fruitS, y - r * 1.8]], P.woodD, 1.3, 1);
        if (fruit.shape === "avocado") {
          oval(x, y + r * 0.35, r * 0.98, r * 1.04, rim, 1);
          oval(x, y - r * 0.45, r * 0.62, r * 0.82, rim, 1);
          oval(x - r * 0.08, y + r * 0.28, r * 0.8, r * 0.88, skin, 1);
          oval(x - r * 0.06, y - r * 0.42, r * 0.46, r * 0.66, skin, 1);
          oval(x - r * 0.34, y + r * 0.02, r * 0.18, r * 0.36, glint, 0.9, 0.5);
        } else if (fruit.shape === "beans") {
          [[-0.55, -0.15], [0.4, 0], [-0.2, 0.6], [0.55, 0.78]].forEach((o) => {
            oval(x + o[0] * r, y + o[1] * r, r * 0.5, r * 0.56, rim, 1);
            oval(x + o[0] * r - r * 0.06, y + o[1] * r - r * 0.08, r * 0.36, r * 0.42, skin, 1);
          });
        } else if (fruit.shape === "acorn") {
          oval(x, y + r * 0.2, r * 0.74, r * 0.98, rim, 1);
          oval(x - r * 0.06, y + r * 0.16, r * 0.6, r * 0.84, skin, 1);
          oval(x, y - r * 0.5, r * 0.86, r * 0.46, rim, 1);
          oval(x - r * 0.3, y + r * 0.1, r * 0.16, r * 0.34, glint, 0.9, 0.3);
        } else if (fruit.shape === "catkin") {
          [[-0.55, 0.25, 0.3], [0.45, 0.55, -0.2]].forEach((o) => {
            const cx = x + o[0] * r, cy = y + o[1] * r;
            oval(cx, cy, r * 0.42, r * 1.2, rim, 1, o[2]);
            oval(cx - r * 0.06, cy - r * 0.06, r * 0.3, r * 1.04, skin, 1, o[2]);
            oval(cx - r * 0.12, cy - r * 0.45, r * 0.12, r * 0.3, glint, 0.95, o[2]);
          });
        } else if (fruit.shape === "key") {
          [-1, 1].forEach((side) => {
            path(leaf(x, y - r * 0.5, Math.PI / 2 - side * 0.7, r * 2.1, 4), rim, 1);
            path(leaf(x, y - r * 0.5, Math.PI / 2 - side * 0.7, r * 1.85, 4), skin, 1);
            oval(x + side * r * 0.2, y - r * 0.32, r * 0.3, r * 0.3, rim, 1);
          });
        } else if (fruit.shape === "cherry") {
          line([["M", x + 3 * fruitS, y - r * 1.8], ["Q", x - r, y - r * 0.8, x - r * 0.7, y]], P.woodD, 1, 1);
          line([["M", x + 3 * fruitS, y - r * 1.8], ["Q", x + r, y - r * 0.6, x + r * 0.75, y + r * 0.4]],
            P.woodD, 1, 1);
          ball(x - r * 0.7, y + r * 0.1, r * 0.66);
          ball(x + r * 0.75, y + r * 0.45, r * 0.66);
        } else if (fruit.shape === "pear") {
          oval(x, y - r * 0.28, r * 0.68, r * 0.86, rim, 1);
          ball(x, y + r * 0.22, r);
          oval(x - r * 0.08, y - r * 0.34, r * 0.54, r * 0.7, skin, 1);
        } else if (fruit.shape === "plum") {
          oval(x, y, r * 0.98, r * 1.2, rim, 1, 0.25);
          oval(x - r * 0.08, y - r * 0.08, r * 0.82, r * 1.04, skin, 1, 0.25);
          oval(x - r * 0.36, y - r * 0.45, r * 0.22, r * 0.4, glint, 0.9, 0.6);
        } else {
          ball(x, y, r);
          if (fruit.shape === "apple") oval(x, y - r * 0.92, r * 0.34, r * 0.2, rim, 1);
        }
        if (!small) path(leaf(x + 1, y - r * 1.35, -0.45, r * 1.15, 0), greens[2], 1);
      });
    }

    /* -- a grown tree: a few petals and a first fallen fruit on the grass -- */
    if (g > 5.4 && !small) {
      group("fallen");
      const fall = stream(13);
      const n = Math.round(14 * smooth(g - 5.4));
      for (let i = 0; i < n; i += 1) {
        const x = 62 + fall() * 276, y = GROUND - 1 + fall() * 9, turn = fall() * 3;
        oval(x, y, 3.2, 1.5, bloom[i % 2], 0.9, turn);
      }
    }
    return { groups, stage: Math.floor(g + 1e-6) };
  }

  /* ---- painting ---- */
  function toD(cmds) {
    let out = "";
    for (const c of cmds) {
      out += c[0];
      for (let i = 1; i < c.length; i += 1) out += (i > 1 ? " " : "") + n1(c[i]);
    }
    return out;
  }

  function el(name, attrs) {
    const node = document.createElementNS(NS, name);
    for (const key in attrs) node.setAttribute(key, attrs[key]);
    return node;
  }

  function isDark() {
    const root = document.documentElement;
    const theme = root.getAttribute("data-theme");
    if (theme) return theme !== "paper";
    // no theme named: go by the window's own colour
    const bg = getComputedStyle(root).getPropertyValue("--bg-window").trim();
    const m = bg.match(/^rgba?\(\s*(\d+)[, ]+(\d+)[, ]+(\d+)/);
    if (m) return 0.2126 * m[1] + 0.7152 * m[2] + 0.0722 * m[3] < 140;
    return window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)").matches : true;
  }

  function held() {
    const root = document.documentElement;
    const style = root.getAttribute("data-motion");
    const off = (root.getAttribute("data-motion-off") || "").split(" ");
    if (style === "still" || (style === "custom" && off.includes("cards"))) return true;
    return !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  }

  function paint(holder, scene, sway) {
    while (holder.firstChild) holder.removeChild(holder.firstChild);
    for (const group of scene.groups) {
      const g = el("g", { "data-part": group.name });
      for (const s of group.shapes) {
        const attrs = { d: toD(s.d), fill: s.fill || "none" };
        if (s.stroke) {
          attrs.stroke = s.stroke;
          attrs["stroke-width"] = n1(s.w);
          attrs["stroke-linecap"] = "round";
        }
        if (s.op < 0.995) attrs.opacity = Math.round(s.op * 1000) / 1000;
        g.appendChild(el("path", attrs));
      }
      if (sway && group.turn >= 0 && group.pivot) {
        const turn = group.turn;
        const px = n1(group.pivot[0]), py = n1(group.pivot[1]);
        const a = 0.55 + (turn % 3) * 0.2;
        g.appendChild(el("animateTransform", {
          attributeName: "transform", type: "rotate", dur: (6 + (turn % 4) * 0.9) + "s",
          begin: -(turn * 1.3) + "s", repeatCount: "indefinite", calcMode: "spline",
          values: `0 ${px} ${py};${a} ${px} ${py};0 ${px} ${py};${-a} ${px} ${py};0 ${px} ${py}`,
          keySplines: "0.37 0 0.63 1;0.37 0 0.63 1;0.37 0 0.63 1;0.37 0 0.63 1",
        }));
      }
      holder.appendChild(g);
    }
  }

  const running = new WeakMap();

  /* The stage this computer last showed for a tree, so that growing is seen once. */
  function seen(seed, stage) {
    try {
      const key = "jarvis.storytree." + seed;
      const before = localStorage.getItem(key);
      if (stage !== undefined) localStorage.setItem(key, String(stage));
      return before === null ? null : Number(before);
    } catch {
      return null;
    }
  }

  function label(tree, who) {
    const stage = String((tree && tree.name) || "A seed");
    const name = String(who || "").trim();
    return (name ? `${name}'s story tree: ` : "Story tree: ") + stage.charAt(0).toLowerCase() + stage.slice(1);
  }

  function draw(svg, tree, options) {
    const opts = options || {};
    const t = tree || {};
    const stage = clamp(Math.floor(Number(t.stage) || 0), 0, 7);
    const small = !!opts.small;
    const moving = !!opts.animate && !held();
    const look = { small, dark: typeof opts.dark === "boolean" ? opts.dark : isDark() };
    const old = running.get(svg);
    if (old) cancelAnimationFrame(old);
    running.delete(svg);

    while (svg.firstChild) svg.removeChild(svg.firstChild);
    svg.setAttribute("viewBox", "0 0 400 400");
    svg.setAttribute("preserveAspectRatio", "xMidYMax meet");
    svg.setAttribute("role", "img");
    svg.setAttribute("aria-label", label(t, opts.who));
    const title = el("title", {});
    title.textContent = label(t, opts.who);
    const desc = el("desc", {});
    desc.textContent = String(t.say || "");
    const holder = el("g", {});
    svg.append(title, desc, holder);

    let from = null;
    if (opts.animate && !small) {
      const before = seen(t.seed, stage);
      from = Number.isFinite(opts.from) ? opts.from : before;
    }
    const sway = moving && !small;
    if (!(sway && from !== null && from < stage && typeof requestAnimationFrame === "function")) {
      paint(holder, build(t, stage, look), sway);
      return;
    }
    let began = null;
    const pace = window.__atlasPacer?.();
    paint(holder, build(t, from, look), false);
    const step = (now) => {
      if (began === null) began = now;
      const p = clamp((now - began) / GROW_MS, 0, 1);
      if (p >= 1) {
        running.delete(svg);
        paint(holder, build(t, stage, look), true);
        return;
      }
      // Every screen refresh; 60 a second when that is picked or under battery saver.
      if (!pace || pace(now)) {
        paint(holder, build(t, lerp(from, stage, smooth(p)), look), false);
      }
      running.set(svg, requestAnimationFrame(step));
    };
    running.set(svg, requestAnimationFrame(step));
  }

  const height = (g, fullness) => grown(HEIGHT, g, share(fullness));
  window.StoryTree = Object.freeze({ draw, build, label, path: toD, height });
})();
