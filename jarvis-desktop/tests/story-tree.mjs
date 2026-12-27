/**
 * story-tree.mjs - src/story-tree.js, the growing story tree. Plain Node with a
 * small stand-in for the page, so it checks the recipe and what is put on the
 * page. It does not see the drawing or watch it move.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import vm from "node:vm";

const SOURCE = readFileSync(join(dirname(fileURLToPath(import.meta.url)), "..", "src", "story-tree.js"), "utf8");

const fails = [];
const check = (name, fn) => {
  try {
    fn();
    console.log(`ok    ${name}`);
  } catch (e) {
    fails.push(name);
    console.log(`FAIL  ${name}\n      ${e.message}`);
  }
};

function page({ reduced = false, attrs = {} } = {}) {
  const node = (name) => ({
    name, attrs: {}, children: [], textContent: "",
    setAttribute(k, v) { this.attrs[k] = String(v); },
    appendChild(c) { this.children.push(c); return c; },
    append(...c) { this.children.push(...c); },
    removeChild(c) { this.children.splice(this.children.indexOf(c), 1); },
    get firstChild() { return this.children[0] || null; },
  });
  const frames = [];
  const saved = {};
  const window = { matchMedia: (q) => ({ matches: q.includes("reduced-motion") && reduced }) };
  const context = vm.createContext({
    window,
    document: {
      createElementNS: (ns, name) => node(name),
      documentElement: { getAttribute: (k) => (k in attrs ? attrs[k] : null) },
    },
    getComputedStyle: () => ({ getPropertyValue: () => "" }),
    localStorage: { getItem: (k) => saved[k] ?? null, setItem: (k, v) => { saved[k] = String(v); } },
    requestAnimationFrame: (f) => frames.push(f),
    cancelAnimationFrame: () => {},
  });
  vm.runInContext(SOURCE, context);
  return { T: window.StoryTree, svg: () => node("svg"), frames, saved };
}

const all = (n) => [n, ...n.children.flatMap(all)];
const named = (n, name) => all(n).filter((e) => e.name === name);
const tree = (stage, more = {}) => ({
  stage, stages: 8, name: "A sapling", say: "The first page is begun.", seed: 123456789,
  roots: 9, branches: 3, leaves: 120, blossoms: 4, fruit: 3, ...more,
});
const FULL = { roots: 500, branches: 40, leaves: 400, blossoms: 400, fruit: 400 };
const plain = (v) => JSON.parse(JSON.stringify(v));
const { T } = page();
const shapes = (t, g, o) => plain(T.build(t, g, o || {})).groups
  .flatMap((x) => x.shapes.map((s) => ({ ...s, part: x.name })));
const points = (s) => s.d.flatMap((c) => {
  const out = [];
  for (let i = 1; i + 1 < c.length; i += 2) out.push([c[i], c[i + 1]]);
  return out;
});
const SEEDS = [1, 2, 3, 77, 808, 4242, 918273, 123456789, 3000000000, 4294967295];

check("the same tree draws the same every time", () => {
  for (let s = 0; s <= 7; s += 1) assert.deepEqual(shapes(tree(s), s), shapes(tree(s), s));
});
check("another person's seed is another tree", () => {
  assert.notDeepEqual(shapes(tree(7), 7), shapes(tree(7, { seed: 5 }), 7));
});
check("everything stays inside the picture and is a real number", () => {
  for (const seed of SEEDS) {
    for (const counts of [{}, FULL, { roots: 0, branches: 0, leaves: 0, blossoms: 0, fruit: 0 }, { branches: 1 }]) {
      for (let g = 0; g <= 7; g += 0.5) {
        for (const s of [1, 0].flatMap((fullness) => shapes(tree(7, { seed, fullness, ...counts }), g))) {
          assert.ok(s.op >= 0 && s.op <= 1, `opacity ${s.op}`);
          for (const [x, y] of points(s)) {
            assert.ok(Number.isFinite(x) && Number.isFinite(y), `not a number in ${s.part}`);
            assert.ok(x >= 0 && x <= 400 && y >= 0 && y <= 400, `${s.part} at ${x},${y} seed ${seed} g ${g}`);
          }
        }
      }
    }
  }
});
check("it only grows: height and the trunk top never go back", () => {
  for (let g = 0.1; g <= 7; g += 0.1) assert.ok(T.height(g) >= T.height(g - 0.1) - 1e-9);
  for (const seed of SEEDS) {
    let top = 400;
    for (let s = 1; s <= 7; s += 1) {
      const wood = shapes(tree(s, { seed }), s).filter((x) => x.part === "wood").flatMap(points);
      const now = Math.min(...wood.map((p) => p[1]));
      assert.ok(now <= top + 0.01, `stage ${s} is lower than the one before (seed ${seed})`);
      top = now;
    }
  }
});
check("a longer story makes a bigger, fuller tree at the same stage", () => {
  // words in one, two and three long chapters, then a full book
  const sizes = [35, 1500, 3000, 4500, 12000].map((w) => Math.min(1, Math.sqrt(w / 12000)));
  for (const seed of SEEDS) {
    for (let s = 3; s <= 7; s += 1) {
      let top = 400, painted = 0;
      for (const fullness of sizes) {
        const all = shapes(tree(s, { seed, fullness }), s);
        const now = Math.min(...all.filter((x) => x.part === "wood").flatMap(points).map((p) => p[1]));
        assert.ok(now < top - 1, `stage ${s} seed ${seed} fullness ${fullness} is no taller`);
        assert.ok(all.length >= painted, `stage ${s} seed ${seed} fullness ${fullness} has less on it`);
        top = now;
        painted = all.length;
      }
    }
  }
});
check("a short story only ever grows from stage to stage", () => {
  for (const f of [0, 0.05, 0.5]) {
    for (let g = 0.1; g <= 7; g += 0.1) assert.ok(T.height(g, f) >= T.height(g - 0.1, f) - 1e-9, `${g} ${f}`);
  }
});
check("a tree from an older PC, with no fullness, is drawn full size", () => {
  assert.deepEqual(shapes(tree(6), 6), shapes(tree(6, { fullness: 1 }), 6));
});
const FRUITS = ["orange", "avocado", "coffee", "blossom"];
const KINDS = [...FRUITS, "oak", "willow", "maple"];
check("a chosen tree looks like what was chosen, and Atlas's choice is as it was", () => {
  const drawn = KINDS.map((kind) => JSON.stringify(shapes(tree(7, { kind }), 7)));
  assert.equal(new Set(drawn).size, KINDS.length);
  for (const other of ["atlas", "", "pine", "constructor", undefined]) {
    assert.deepEqual(shapes(tree(7, { kind: other }), 7), shapes(tree(7), 7), `${other}`);
  }
});
check("every chosen tree stays in the picture, stays cheap and still grows with length", () => {
  for (const kind of KINDS) {
    for (const seed of SEEDS) {
      for (let g = 0; g <= 7; g += 0.5) {
        for (const s of [1, 0].flatMap((fullness) => shapes(tree(7, { seed, kind, fullness, ...FULL }), g))) {
          for (const [x, y] of points(s)) {
            assert.ok(x >= 0 && x <= 400 && y >= 0 && y <= 400, `${kind} ${s.part} at ${x},${y} seed ${seed} g ${g}`);
          }
        }
      }
      for (let stage = 0; stage <= 7; stage += 1) {
        const p = page();
        const big = p.svg();
        p.T.draw(big, tree(stage, { seed, kind, ...FULL }), { animate: true });
        assert.ok(all(big).length < 1500, `${kind} stage ${stage} seed ${seed}: ${all(big).length}`);
        const little = p.svg();
        p.T.draw(little, tree(stage, { seed, kind, ...FULL }), { small: true });
        assert.ok(all(little).length < 750, `small ${kind} stage ${stage}: ${all(little).length}`);
      }
      const top = (fullness) => Math.min(...shapes(tree(7, { seed, kind, fullness }), 7)
        .filter((x) => x.part === "wood").flatMap(points).map((q) => q[1]));
      assert.ok(top(1) < top(0.1) - 10, `${kind} seed ${seed}`);
    }
  }
});
check("a fruit tree shows fruit once in leaf, and more for agreed pages", () => {
  const fruit = (kind, stage, agreed) => shapes(tree(stage, { kind, fruit: agreed }), stage)
    .filter((s) => s.part.startsWith("fruit")).length;
  for (const kind of FRUITS) {
    assert.equal(fruit(kind, 3, 0), 0, `${kind} is a sapling`);
    assert.ok(fruit(kind, 5, 0) > 0, `${kind} in leaf has fruit`);
    assert.ok(fruit(kind, 7, 6) > fruit(kind, 7, 0), `${kind} gets more`);
  }
  for (const kind of ["atlas", "oak", "willow", "maple"]) assert.equal(fruit(kind, 7, 0), 0, kind);
});
check("a chosen tree only ever grows from stage to stage", () => {
  for (const kind of KINDS) {
    for (const fullness of [0, 0.35, 1]) {
      let top = 400;
      for (let s = 1; s <= 7; s += 1) {
        const now = Math.min(...shapes(tree(s, { kind, fullness }), s).filter((x) => x.part === "wood")
          .flatMap(points).map((q) => q[1]));
        assert.ok(now <= top + 0.01, `${kind} stage ${s} fullness ${fullness}`);
        top = now;
      }
    }
  }
});
check("one main branch for each recording, and fruit only for agreed pages", () => {
  const crowns = (n) => plain(T.build(tree(7, { branches: n }), 7, {})).groups
    .filter((x) => x.name.startsWith("crown"));
  assert.equal(crowns(5).length, 6);              // five limbs and the top
  assert.equal(crowns(1).length, 2);
  assert.ok(!shapes(tree(7, { fruit: 0 }), 7).some((s) => s.part.startsWith("fruit")));
  assert.ok(shapes(tree(7), 7).some((s) => s.part.startsWith("fruit")));
});
check("fewer than 1,500 nodes at the most, and a thumbnail is much cheaper", () => {
  for (const seed of SEEDS) {
    for (let s = 0; s <= 7; s += 1) {
      const p = page();
      const big = p.svg();
      p.T.draw(big, tree(s, { seed, ...FULL }), { animate: true });
      assert.ok(all(big).length < 1500, `stage ${s} seed ${seed}: ${all(big).length}`);
      const little = p.svg();
      p.T.draw(little, tree(s, { seed, ...FULL }), { small: true });
      assert.ok(all(little).length < 750, `small stage ${s}: ${all(little).length}`);
    }
  }
});
check("it says whose tree it is and how far on, and never a percent", () => {
  const p = page();
  const s = p.svg();
  p.T.draw(s, tree(3), { who: "Nana" });
  assert.equal(named(s, "title")[0].textContent, "Nana's story tree: a sapling");
  assert.equal(named(s, "desc")[0].textContent, "The first page is begun.");
  assert.equal(s.attrs.role, "img");
  assert.equal(s.attrs["aria-label"], "Nana's story tree: a sapling");
  assert.equal(p.T.label({ name: "In leaf" }), "Story tree: in leaf");
});
check("no style attributes, no innerHTML, only plain SVG", () => {
  const p = page();
  const s = p.svg();
  p.T.draw(s, tree(7), { animate: true });
  for (const n of all(s)) {
    assert.ok(["svg", "g", "path", "title", "desc", "animateTransform"].includes(n.name), n.name);
    assert.ok(!("style" in n.attrs));
  }
  assert.ok(!/\.innerHTML|setAttribute\(["']style|\.style\.|<style/.test(SOURCE));
});
check("it sways when it may, and is still when asked or with reduced motion", () => {
  const sways = (options, draw) => {
    const p = page(options);
    const s = p.svg();
    p.T.draw(s, tree(5), draw);
    return named(s, "animateTransform").length;
  };
  assert.ok(sways({}, { animate: true }) > 0);
  assert.equal(sways({}, {}), 0);
  assert.equal(sways({}, { animate: true, small: true }), 0);
  assert.equal(sways({ reduced: true }, { animate: true }), 0);
  assert.equal(sways({ attrs: { "data-motion": "still" } }, { animate: true }), 0);
  assert.equal(sways({ attrs: { "data-motion": "custom", "data-motion-off": "cards" } }, { animate: true }), 0);
});
check("it grows from the stage last seen, once, and ends on the new one", () => {
  const p = page();
  const s = p.svg();
  p.T.draw(s, tree(2), { animate: true });
  assert.equal(p.frames.length, 0, "the first sight is not a growth");
  p.T.draw(s, tree(5), { animate: true });
  assert.equal(p.frames.length, 1);
  let now = 1000;
  while (p.frames.length) p.frames.shift()((now += 100));
  assert.ok(now - 1000 >= 2000 && now - 1000 <= 3200, `took ${now - 1000} ms`);
  const still = p.svg();
  p.T.draw(still, tree(5), { animate: true });
  assert.equal(p.frames.length, 0, "seen already");
  assert.equal(all(s).length, all(still).length);
  assert.equal(p.saved["jarvis.storytree.123456789"], "5");
});
check("with reduced motion a new stage is simply shown", () => {
  const p = page({ reduced: true });
  p.T.draw(p.svg(), tree(6), { animate: true, from: 1 });
  assert.equal(p.frames.length, 0);
});
check("the light and dark themes are different colours", () => {
  const fills = (theme) => {
    const p = page({ attrs: { "data-theme": theme } });
    const s = p.svg();
    p.T.draw(s, tree(5), {});
    return named(s, "path").map((n) => n.attrs.fill).join();
  };
  assert.notEqual(fills("paper"), fills("deep-space"));
  assert.equal(fills("high-contrast"), fills("deep-space"));
});
check("odd values do not break it", () => {
  const p = page();
  for (const t of [undefined, {}, { stage: 99, seed: -5, branches: -3 }, { stage: "x", leaves: "y" }]) {
    p.T.draw(p.svg(), t, { animate: true });
  }
});

if (fails.length) {
  console.log(`\n${fails.length} failed`);
  process.exit(1);
}
console.log("\nall passed");
