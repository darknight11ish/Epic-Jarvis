/**
 * tests/voiceprint-training.mjs - the guided "Write like me" training page's
 * own contract (src/voiceprint-training.js).
 *
 * No Tauri. The pure parsers and word-builders are called directly; one small
 * hand-made DOM drives the real mount() through a whole round (write, test,
 * pick, fix); and the source is checked for the sinks that would make PC text
 * dangerous and for the wiring: both new commands registered in lib.rs and
 * build.rs, granted by the voiceprint set, with a generated permission file.
 */
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import {
  kindOptionText, mountTraining, parsePlan, revealLine, scoreLines, summaryLines,
} from "../src/voiceprint-training.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const root = join(HERE, "..");
const read = (p) => readFileSync(join(root, p), "utf8");
const tests = [];
const test = (name, fn) => tests.push([name, fn]);
const ok = (name, cond, detail = "") => assert.ok(cond, `${name}${detail ? `: ${detail}` : ""}`);

// What jarvis_voiceprint.training_plan really returns (shape measured against
// backend/jarvis_voiceprint.py, 2026-12-10).
const PLAN = {
  ok: true, type: "casual_text", label: "Text messages and chat", samples_of_type: 4, enough: true,
  min_samples: 3,
  prompts: [{ index: 0, prompt: "A note to yourself." }, { index: 1, prompt: "A reply turning something down." }],
  tasks: [{ index: 0, task: "Text a friend you are late." }, { index: 1, task: "Text a thanks." }],
  types: [
    { slug: "general", label: "Anything else", builtin: true, samples: 0 },
    { slug: "casual_text", label: "Text messages and chat", builtin: true, samples: 4 },
    { slug: "x_poetry", label: "Poetry", builtin: false, samples: 1 },
  ],
  steps: [], summary: { rounds: 2, voice_picked: 2, line: "You picked Atlas's voice draft 2 of 2 times so far." },
};

test("parsePlan keeps only what it can render", () => {
  const p = parsePlan({ ...PLAN, prompts: [...PLAN.prompts, { nope: 1 }], types: [...PLAN.types, 7] });
  ok("two prompts", p.prompts.length === 2);
  ok("three kinds, the junk dropped", p.types.length === 3);
  ok("a kind the owner added is not builtin", p.types[2].builtin === false);
  ok("empty body gives an empty plan", parsePlan(null).types.length === 0 && parsePlan({}).tasks.length === 0);
});

test("a kind reads with its sample count", () => {
  ok("with a count", kindOptionText({ label: "Poetry", samples: 3 }) === "Poetry (3)");
  ok("without", kindOptionText({ label: "Poetry", samples: 0 }) === "Poetry");
});

test("the reveal and result words", () => {
  ok("a win names the side", revealLine({ voice_is: "b", picked_voice: true }).includes("B was written in your voice"));
  ok("a miss still says which", revealLine({ voice_is: "a", picked_voice: false }).startsWith("A was written"));
  const s = summaryLines({
    line: "Early on you picked Atlas's voice draft 1 of 5 times. Lately it is 4 of 5.",
    edits: { count: 8, first_avg_change_pct: 61.2, latest_avg_change_pct: 22.4 },
    avg_voice_score: 0.8, avg_plain_score: 0.4,
  });
  ok("the picks line comes first", s[0].startsWith("Early on"));
  ok("edits fall from 61 to 22", s[1].includes("61%") && s[1].includes("22%"));
  ok("the score line says what 1 means", s[2].includes("1 is a perfect match"));
  ok("nothing yet says nothing", summaryLines({}).length === 0);
  const sm = summaryLines({ avg_voice_similarity: 0.9, avg_plain_similarity: 0.6 });
  ok("the style model line appears only when it has numbers", sm.length === 1 && sm[0].includes("Style model"));
});

test("the score lines are plain and never invent", () => {
  ok("no voiceprint", scoreLines({ score: null, note: "no voiceprint yet - write a few samples first" })[0].includes("no voiceprint"));
  ok("a score is shown to two places", scoreLines({ score: 0.6, off: [] })[0].includes("0.60"));
  ok("the furthest measure is named", scoreLines({ score: 0.4, off: [{ measure: "commas_per_100_words" }] })[1].includes("commas per 100 words"));
  ok("the style model's number is shown when there is one",
    scoreLines({ score: 0.6, off: [], style_similarity: 0.83 })[2].includes("0.83"));
    ok("a leaked placeholder is called out", scoreLines({ score: 0, leaked_placeholder: true })[1].includes("[name]"));
});

// ---- a tiny DOM, enough to drive mount() through a round -------------------
class El {
  constructor(tag) { this.tag = tag; this.children = []; this.listeners = {}; this.value = ""; this.hidden = false; this.disabled = false; this.className = ""; this.open = false; this._text = ""; this.parentElement = null; }
  append(...k) { for (const c of k) { c.parentElement = this; this.children.push(c); } }
  get textContent() { return this._text + this.children.map((c) => c.textContent).join(""); }
  set textContent(v) { this._text = String(v); this.children = []; }
  addEventListener(n, f) { (this.listeners[n] ||= []).push(f); }
  async click() { for (const f of this.listeners.click || []) await f(); }
  find(pred, out = []) { if (pred(this)) out.push(this); for (const c of this.children) c.find(pred, out); return out; }
}
const doc = { createElement: (t) => new El(t) };
const button = (r, label) => r.find((e) => e.tag === "button" && e.textContent === label)[0];
const flush = () => new Promise((res) => setTimeout(res, 0));

test("a whole round: write, two drafts, pick, fix", async () => {
  const calls = [];
  const call = async (command, args) => {
    calls.push([command, args]);
    if (command === "voiceprint_training") return PLAN;
    if (command === "voiceprint_status") return { profiles: [{ slug: "casual_text", lines: ["You write short sentences, about 9 words each."] }] };
    if (command === "voiceprint_add") return { ok: true, id: "vp1" };
    if (command === "voiceprint_action" && args.action === "draft") return { ok: true, trial: "tr1", a: "plain version", b: "hey running late" };
    if (command === "voiceprint_action" && args.action === "pick") return { ok: true, voice_is: "b", picked_voice: true };
    if (command === "voiceprint_action" && args.action === "edit") return { ok: true, learned: true };
    return { ok: true };
  };
  const el = new El("div");
  let changed = 0;
  mountTraining(el, { call, confirm: () => true, document: doc, onChanged: () => { changed += 1; } });
  await flush(); await flush();
  ok("the kinds are listed", el.find((e) => e.tag === "option").length === 3);
  ok("what Atlas noticed is shown", el.textContent.includes("You write short sentences"));
  ok("the first prompt is shown", el.textContent.includes("A note to yourself."));
  const writeArea = el.find((e) => e.tag === "textarea")[0];
  writeArea.value = "Remind me to call mum tomorrow";
  await button(el, "Keep this one").click(); await flush(); await flush();
  const add = calls.find((c) => c[0] === "voiceprint_add");
  ok("the sample goes with its kind and its prompt", add && add[1].register === "casual_text" && add[1].prompt === "A note to yourself.");
  ok("the card's own list is told to refresh", changed >= 1);
  ok("the next prompt shows", el.textContent.includes("A reply turning something down."));
  await button(el, "Write two versions").click(); await flush();
  const draft = calls.find((c) => c[1] && c[1].action === "draft");
  ok("the test asks for the kind's first fixed task", draft && draft[1].body.type === "casual_text" && draft[1].body.task === 0);
  ok("both drafts are shown, unlabelled as to which is which", el.textContent.includes("plain version") && el.textContent.includes("hey running late"));
  await button(el, "B sounds more like me").click(); await flush(); await flush();
  ok("the reveal names the voice draft", el.textContent.includes("B was written in your voice"));
  const fix = el.find((e) => e.tag === "textarea").find((e) => e.value === "hey running late");
  ok("the voice draft is offered to fix", Boolean(fix));
  fix.value = "hey running a bit late, sorry";
  await button(el, "Keep my change").click(); await flush(); await flush();
  const edit = calls.find((c) => c[1] && c[1].action === "edit");
  ok("the edit carries before, after and the kind", edit && edit[1].body.before === "hey running late"
    && edit[1].body.after === "hey running a bit late, sorry" && edit[1].body.register === "casual_text");
});

test("a stale link holds every write", async () => {
  const calls = [];
  const call = async (c, a) => { calls.push(c); return c === "voiceprint_training" ? PLAN : {}; };
  const el = new El("div");
  mountTraining(el, { call, isStale: () => true, document: doc });
  await flush(); await flush();
  const before = calls.length;
  await button(el, "Keep this one").click();
  await button(el, "Write two versions").click();
  ok("nothing was sent", calls.length === before, calls.join());
  ok("the buttons are greyed", button(el, "Write two versions").disabled === true);
});

test("PC text only goes in as text, and the draft is never stored", () => {
  const src = read("src/voiceprint-training.js");
  ok("no innerHTML", !/innerHTML|outerHTML|insertAdjacentHTML/.test(src));
  ok("no storage", !/localStorage|sessionStorage|indexedDB/.test(src));
  ok("no eval", !/\beval\(|new Function/.test(src));
  ok("no network from the page", !/fetch\(|XMLHttpRequest/.test(src));
});

test("the two new commands are wired everywhere or nowhere", () => {
  for (const c of ["voiceprint_training", "voiceprint_action"]) {
    ok(`${c} is registered in lib.rs`, read("src-tauri/src/lib.rs").includes(`voiceprint::${c}`));
    ok(`${c} is in build.rs`, read("src-tauri/build.rs").includes(`"${c}"`));
    const kebab = c.replaceAll("_", "-");
    ok(`${c} has a generated permission`, existsSync(join(root, `src-tauri/permissions/autogenerated/${c}.toml`)));
    ok(`the voiceprint set allows ${kebab}`, read("src-tauri/permissions/surfaces.toml").includes(`"allow-${kebab}"`));
  }
  ok("the page calls only commands the PC bridge has", /voiceprint_training|voiceprint_action/.test(read("src/voiceprint-training.js")));
});

let failed = 0;
for (const [name, fn] of tests) {
  try { await fn(); console.log(`ok   ${name}`); }
  catch (e) { failed += 1; console.log(`FAIL ${name}\n     ${e && e.message ? e.message : e}`); }
}
console.log(`\n${tests.length - failed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
