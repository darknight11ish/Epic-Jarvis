/** mode-look.mjs - a mode's own movement and colours (src/mode-look.js). Plain Node. */
import assert from "node:assert/strict";
import * as L from "../src/mode-look.js";

const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

function world(motion = "standard", theme = "paper", follow = false) {
  const store = new Map();
  const w = { motion, theme, follow };
  w.deps = {
    storage: {
      getItem: (k) => store.get(k) ?? null,
      setItem: (k, v) => store.set(k, v),
      removeItem: (k) => store.delete(k),
    },
    readMotion: () => ({ style: w.motion, off: [] }),
    saveMotionStyle: (s) => { w.motion = s; return true; },
    invoke: async (cmd, args) => {
      if (cmd === "get_theme_prefs") return { theme: w.theme, follow_system: w.follow };
      if (cmd === "set_theme") w.theme = args.theme;
      if (cmd === "set_theme_follow_system") w.follow = args.follow;
      return null;
    },
  };
  return w;
}
const apply = (w, look) => L.applyModeLook(L.parseModeLook({ mode_look: { apply: look } }), w.deps);
const undo = (w) => L.applyModeLook(L.parseModeLook({ mode_look: { undo: true } }), w.deps);

await check("applies, then undo puts back what was there", async () => {
  const w = world("lively", "paper", true);
  assert.equal(await apply(w, { motion: "calm", theme: "reactor" }), "");
  assert.deepEqual([w.motion, w.theme, w.follow], ["calm", "deep-space", false]);
  await undo(w);
  assert.deepEqual([w.motion, w.theme, w.follow], ["lively", "paper", true]);
});

await check("switching modes restores first, so undo goes back to before any mode", async () => {
  const w = world("standard", "paper");
  await apply(w, { motion: "calm", theme: "reactor" });
  await apply(w, { motion: "standard" });
  assert.deepEqual([w.motion, w.theme], ["standard", "paper"]);
  await undo(w);
  assert.deepEqual([w.motion, w.theme], ["standard", "paper"]);
});

await check("still movement and high contrast are never replaced", async () => {
  const w = world("still", "high-contrast");
  await apply(w, { motion: "calm", theme: "reactor" });
  assert.deepEqual([w.motion, w.theme], ["still", "high-contrast"]);
});

await check("a change made while the mode is on stays", async () => {
  const w = world("standard", "paper");
  await apply(w, { motion: "calm", theme: "reactor" });
  w.motion = "liquid";
  w.theme = "paper";
  await undo(w);
  assert.deepEqual([w.motion, w.theme], ["liquid", "paper"]);
});

await check("only fixed values are read", async () => {
  assert.equal(L.parseModeLook({}), null);
  assert.equal(L.parseModeLook({ mode_look: "x" }), null);
  assert.deepEqual(L.parseModeLook({ mode_look: { apply: { motion: "custom", theme: "neon" } } }),
    { apply: {} });
});

if (fails.length) { console.log(`\n${fails.length} failed`); process.exit(1); }
