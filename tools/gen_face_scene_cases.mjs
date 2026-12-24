/**
 * What the desktop's scene drawing (jarvis-desktop/src/face-scene.js) does,
 * written down for the phone's test (SceneScriptTest.kt): the same functions,
 * the same moments, the same canvas calls.
 *
 *   node tools/gen_face_scene_cases.mjs            write the cases
 *   node tools/gen_face_scene_cases.mjs --check    fail if they are out of date
 *
 * A place makes thousands of canvas calls, so a case keeps how many of each
 * there were, a weighted sum of every number passed, and the words (colours)
 * in order as a running number. Drawings that are text (the helpers, the pet)
 * are kept whole.
 */
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import "../jarvis-desktop/src/face-scene.js";

const OUT = join(dirname(fileURLToPath(import.meta.url)), "..", "jarvis-client", "app", "src", "test", "resources", "face-scene.json");
const J = globalThis.JarvisScene;

/** A canvas that only counts. */
function canvas() {
  const log = { calls: 0, sum: 0, words: 0, n: 0 };
  const number = (v) => { log.n = (log.n + 1) % 997; log.sum += v * (1 + log.n / 100); };
  // Colours only: a number inside a word may differ in its last digit.
  const word = (v) => { for (const c of v.replace(/[0-9.]+/g, "")) log.words = (log.words * 31 + c.charCodeAt(0)) % 1000003; for (const d of v.startsWith("#") ? [] : v.match(/[0-9.]+/g) || []) number(Number(d)); };
  const count = (name, args) => { log.calls++; word(name); for (const a of args.flat()) typeof a === "number" ? number(a) : typeof a === "string" ? word(a) : 0; };
  const props = { globalAlpha: 1 };
  const g = new Proxy({}, {
    get: (_, k) => k in props ? props[k] : (...a) => {
      count(k, a);
      return k.startsWith("create") ? { addColorStop: (at, c) => count("stop", [at, c]) } : undefined;
    },
    set: (_, k, v) => { props[k] = v; count(k, typeof v === "object" ? [] : [v]); return true; },
  });
  return [g, log];
}
const kept = (l) => [l.calls, Number(l.sum.toPrecision(12)), l.words];
const drawn = (f) => { const [g, l] = canvas(); f(g); return kept(l); };

const cases = { places: {}, holidays: {}, over: {}, lens: [], minutes: 0, project: {}, dates: {}, svg: {}, pick: [] };
for (const id of Object.keys(J.P)) cases.places[id] = [drawn((g) => J.P[id].far(g, 560)), drawn((g) => J.P[id].live(g, 560, 1.3)), drawn((g) => J.P[id].live(g, 560, 47.9))];
for (const id of J.HOLIDAYS) cases.holidays[id] = [1.3, 33.7].flatMap((t) => [drawn((g) => J.H[id].back(g, 560, t)), drawn((g) => J.H[id].front(g, 560, t))]);
for (const [face, trick] of [["axolotl", null], ["axolotl", [3, 1.2]], ["dragon", [1, 1.9]], ["dragon", [3, 1.4]], ["penguin", [2, 0.8]]])
  cases.over[face + (trick ? " " + trick.join(" ") : "")] = drawn((g) => J.over(g, face, trick, { head: () => [0.52, 0.31], hot: "#ffb070" }, 300, 2.7));
cases.lens = [[1, 0], [1, 0.42], [0.6, 0.8]].map(([k, open]) => drawn((g) => J.lens(g, 100, 120, 14, k, open, 3.1)));
cases.minutes = drawn((g) => J.minutes(g, 300, 0.8, 5.5));
for (const f of Object.keys(J.HOME)) cases.project[f] = J.project(f, [0.21, -0.33, -0.4], 0.3, -0.1, 0.9);
for (const y of [2026, 2027, 2028, 2033]) cases.dates[y] = J.HOLIDAYS.map((id) => J.dateOf(id, y));
cases.today = [[2026, 12, 25], [2026, 12, 26], [2027, 3, 28]].map(([y, m, d]) => [y, m, d, J.holiday(y, m, d, {})]);
cases.off = J.holiday(2026, 12, 25, { christmas: false });
const pose = { t: 2.3, walk: 1, dir: -1, eye: 1, lx: .4, ly: 0, hand: "both", carry: "", happy: false };
for (const k of Object.keys(J.KINDS).filter((k) => k !== "mix")) cases.svg["helper " + k] = J.helper(k, J.TINT[k], pose);
const pet = { t: 1.7, push: 0.3, sleep: 0.4, lx: -0.9, ly: 0.3, eye: 1, happy: true };
for (const f of Object.keys(J.FUR)) { cases.svg["wrap " + f] = J.wrap(f, pet); cases.svg["hug " + f] = J.hug(f, 46, 46, 12, pet); }
cases.svg.crew = J.crew(9.2, 3, "mix", true, 2, false);
const states = ["waiting", "working", "needs_you", "stuck", "done", "failed", "stopped"], looks = ["fox", "moth", "sprout", "box", "drop"];
for (const st of states) cases.svg["agents " + st] = J.agents(9.2, [{ look: looks[states.indexOf(st) % 5], state: st }], false);
cases.svg["agents five"] = J.agents(3.4, looks.map((look, i) => ({ look, state: states[i] })), false);
cases.svg["agents still"] = J.agents(3.4, looks.slice(0, 3).map((look, i) => ({ look, state: states[i + 1] })), true);

const text = JSON.stringify(cases, null, 1) + "\n";
if (process.argv.includes("--check")) {
  let have = ""; try { have = readFileSync(OUT, "utf8"); } catch { /* none yet */ }
  if (have !== text) { console.log("face-scene.json (the phone's test cases) is out of date: run  node tools/gen_face_scene_cases.mjs"); process.exit(1); }
  console.log("the phone's scene cases are what the desktop draws");
} else { writeFileSync(OUT, text); console.log(`wrote ${Object.keys(cases.places).length} places, ${J.HOLIDAYS.length} holidays, ${Object.keys(cases.svg).length} pictures (${text.length >> 10} KB)`); }
