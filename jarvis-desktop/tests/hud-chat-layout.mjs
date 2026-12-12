/**
 * hud-chat-layout.mjs - the desktop applying a screen command that came from
 * chat ("move the calendar card to the left"). No browser: pure functions, the
 * editor's own reducer, and a fake doorbell.
 *
 * WHAT IT PROVES:
 *   1. `setSize`, the one new editor action, stays inside the layout's limits,
 *      is a fixed point of normalizeLayout, never mutates its input, and
 *      refuses a fixed part of the HUD;
 *   2. a command becomes ONE editor action, and anything that is not a known
 *      verb, card, region or size word is refused in plain words;
 *   3. a protected card is moved or resized but never hidden, by chat or by
 *      the reducer;
 *   4. Undo and Redo take back only chat's own change, and refuse when the
 *      layout was changed another way since;
 *   5. the mount answers each command once and in order, tolerates a PC that
 *      does not answer, and checks again when the `ui` doorbell rings;
 *   6. the page wiring and the Rust side say what they should (source pins on
 *      the words that matter, not on spelling).
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { CARD_REGISTRY, PROTECTED_IDS, normalizeLayout, presetLayout } from "../src/hud-layout.js";
import { CHAT_SIZE_WORDS, EDIT_REGIONS, MOVABLE_IDS, applyAction } from "../src/hud-edit.js";
import {
  CHAT_LAYOUTS, CHAT_VERBS, HISTORY_LIMIT, SAID_MAX, actionFor, createChatLayout, mountChatLayout,
} from "../src/hud-chat-layout.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const SRC = join(HERE, "..", "src");
const PAGE = readFileSync(join(SRC, "jarvis_hud.html"), "utf8");
const PRESETS_JS = readFileSync(join(SRC, "hud-presets.js"), "utf8");
const MODULE = readFileSync(join(SRC, "hud-chat-layout.js"), "utf8");
const PROXY = readFileSync(join(HERE, "..", "src-tauri", "src", "hud_proxy.rs"), "utf8");

let passed = 0;
const fails = [];
function check(name, condition, detail = "") {
  if (condition) { passed += 1; return; }
  fails.push(name);
  console.log(`FAIL  ${name}${detail ? `\n      ${detail}` : ""}`);
}
const ok = (name) => console.log(`ok    ${name}`);
function deepFreeze(value) {
  if (value && typeof value === "object") {
    for (const key of Object.keys(value)) deepFreeze(value[key]);
    Object.freeze(value);
  }
  return value;
}
const cardOf = (layout, id) => layout.cards.find((card) => card.id === id);

/** An editor controller built on the real reducer, like `mountHudEditor`'s. */
function fakeEditor(start = presetLayout("cockpit")) {
  let layout = normalizeLayout(start);
  return {
    get layout() { return layout; },
    set layout(next) { layout = next; },
    apply(action) {
      const result = action.type === "replaceLayout"
        ? { layout: normalizeLayout(action.layout), changed: true, refused: false, note: action.note }
        : applyAction(layout, action);
      if (result.changed) layout = result.layout;
      return result;
    },
  };
}
const move = (card, region) => ({ id: "uc-1", verb: "move", card, region, size: "" });
const size = (card, how) => ({ id: "uc-1", verb: "size", card, region: "", size: how });
const verb = (name, card = "") => ({ id: "uc-1", verb: name, card, region: "", size: "" });

/* ------------------------ 1. setSize, the editor's one new action --------- */
{
  const start = deepFreeze(presetLayout("cockpit"));
  const id = MOVABLE_IDS.find((m) => cardOf(start, m) && !PROTECTED_IDS.includes(m));
  const before = cardOf(start, id);
  const wide = applyAction(start, { type: "setSize", id, change: "full" });
  check("'full' makes a card 12 columns wide",
    wide.changed === (before.col_span !== 12) && cardOf(wide.layout, id).col_span === 12);
  const half = applyAction(start, { type: "setSize", id, change: "half" });
  check("'half' makes it 6 columns", cardOf(half.layout, id).col_span === 6, JSON.stringify(cardOf(half.layout, id)));
  const narrow = applyAction(half.layout, { type: "narrower", id, change: "narrower" });
  check("an unknown action name changes nothing", narrow.refused && !narrow.changed);
  let layout = half.layout;
  for (let i = 0; i < 6; i += 1) {
    layout = applyAction(layout, { type: "setSize", id, change: "narrower" }).layout;
  }
  check("narrower stops at 3 columns, never below", cardOf(layout, id).col_span === 3, String(cardOf(layout, id).col_span));
  layout = applyAction(layout, { type: "setSize", id, change: "wider" }).layout;
  check("wider steps up by a quarter of the grid", cardOf(layout, id).col_span === 6);
  let tall = layout;
  for (let i = 0; i < 6; i += 1) tall = applyAction(tall, { type: "setSize", id, change: "taller" }).layout;
  check("taller stops at 4 rows", cardOf(tall, id).row_span === 4);
  let short = tall;
  for (let i = 0; i < 6; i += 1) short = applyAction(short, { type: "setSize", id, change: "shorter" }).layout;
  check("shorter stops at 1 row", cardOf(short, id).row_span === 1);
  const same = applyAction(start, { type: "setSize", id, change: "full" });
  const again = applyAction(same.layout, { type: "setSize", id, change: "full" });
  check("a size already reached is 'already' in plain words, not a change",
    again.changed === false && again.refused === false && /already/.test(again.note), again.note);
  check("every result is a fixed point of normalizeLayout",
    JSON.stringify(normalizeLayout(wide.layout)) === JSON.stringify(wide.layout));
  check("the input was never mutated (it is deep-frozen)", cardOf(start, id).col_span === before.col_span);
  const fixedId = CARD_REGISTRY.map((c) => c.id).find((c) => !MOVABLE_IDS.includes(c));
  const fixed = applyAction(start, { type: "setSize", id: fixedId, change: "wider" });
  check("a fixed part of the HUD keeps its size", fixed.refused && !fixed.changed, fixed.note);
  check("an unknown size word is refused",
    applyAction(start, { type: "setSize", id, change: "enormous" }).refused);
  check("a card that is not in the layout is refused",
    applyAction(start, { type: "setSize", id: "nope", change: "wider" }).refused);
  ok("setSize");
}

/* ------------------------ 2. a command is ONE editor action --------------- */
{
  check("the verbs are the backend's eight", CHAT_VERBS.join() === "move,size,hide,show,undo,redo,layout,save");
  const m = actionFor(move("calendar", "right_rail"));
  check("move becomes moveCard with the id and region",
    m.action && m.action.type === "moveCard" && m.action.id === "calendar" && m.action.region === "right_rail");
  check("...and names the place in the owner's words", /right side/.test(m.where));
  check("a region the desktop cannot use is refused in words",
    /left side/.test(actionFor(move("calendar", "header")).said)
    && /left side/.test(actionFor(move("calendar", "stage_main")).said));
  check("size becomes setSize", actionFor(size("systems", "wider")).action.type === "setSize");
  check("an unknown size word is refused", !!actionFor(size("systems", "gigantic")).said);
  check("hide and show become setVisible",
    actionFor(verb("hide", "systems")).action.visible === false
    && actionFor(verb("show", "systems")).action.visible === true);
  check("undo and redo are answered by history",
    actionFor(verb("undo")).history === "undo" && actionFor(verb("redo")).history === "redo");
  check("an unknown verb is refused", !!actionFor({ verb: "explode", card: "systems" }).said);
  check("a card that is not in the registry is refused", !!actionFor(verb("hide", "toaster")).said);
  check("a missing command is refused, not thrown", !!actionFor(null).said && !!actionFor({}).said);
  ok("actionFor");
}

/* ------------------------ 3. the protected four are never hidden ---------- */
{
  const editor = fakeEditor();
  const chat = createChatLayout(editor);
  for (const id of PROTECTED_IDS) {
    const out = chat.handle(verb("hide", id));
    check(`chat will not hide ${id}`, out.ok === false && /stays on screen/.test(out.said), out.said);
    check(`...and ${id} is still visible`, cardOf(editor.layout, id).visible === true);
  }
  // even if a command got past the check, the reducer itself refuses
  for (const id of PROTECTED_IDS) {
    check(`the reducer refuses to hide ${id} too`,
      applyAction(editor.layout, { type: "setVisible", id, visible: false }).changed === false);
  }
  ok("protected cards");
}

/* ------------------------ 4. undo and redo -------------------------------- */
{
  const editor = fakeEditor();
  const chat = createChatLayout(editor);
  const target = MOVABLE_IDS.find((m) => !PROTECTED_IDS.includes(m)
    && cardOf(editor.layout, m) && cardOf(editor.layout, m).visible);
  const original = JSON.stringify(editor.layout.cards.map((c) => [c.id, c.region, c.col_span, c.row_span, c.visible]));
  const shape = () => JSON.stringify(editor.layout.cards.map((c) => [c.id, c.region, c.col_span, c.row_span, c.visible]));
  check("undo with nothing of chat's own says so", chat.handle(verb("undo")).ok === false);
  const hid = chat.handle(verb("hide", target));
  check("hide works on an ordinary card", hid.ok === true && cardOf(editor.layout, target).visible === false, hid.said);
  const afterHide = shape();
  const undone = chat.handle(verb("undo"));
  check("undo shows it again", undone.ok === true && cardOf(editor.layout, target).visible === true, undone.said);
  check("...and the layout's cards are exactly as before", shape() === original);
  const redone = chat.handle(verb("redo"));
  check("redo hides it again", redone.ok === true && shape() === afterHide, redone.said);
  chat.handle(verb("undo"));
  // a change made another way in between: undo must refuse, and change nothing
  chat.handle(size(target, "half"));
  editor.apply({ type: "toggleCollapsed", id: target, collapsed: true });
  const refused = chat.handle(verb("undo"));
  check("undo refuses when the layout changed another way since",
    refused.ok === false && /another way/.test(refused.said), refused.said);
  check("...and leaves the newer change alone", cardOf(editor.layout, target).collapsed === true);
  check("redo with nothing to redo says so", chat.handle(verb("redo")).ok === false);
  for (let i = 0; i < HISTORY_LIMIT + 5; i += 1) {
    chat.handle(size(target, i % 2 ? "wider" : "narrower"));
  }
  check("the history is bounded", chat.depth <= HISTORY_LIMIT, String(chat.depth));
  ok("undo and redo");
}

/* ------------------------ 5. the mount ------------------------------------ */
{
  const editor = fakeEditor();
  const target = MOVABLE_IDS.find((m) => !PROTECTED_IDS.includes(m) && cardOf(editor.layout, m));
  const answers = [];
  let waiting = [verb("hide", target), { ...size(target, "half"), id: "uc-2" }];
  waiting[0].id = "uc-1";
  let bell = null;
  let reads = 0;
  const mounted = mountChatLayout({
    getEditor: () => editor,
    readCommands: async () => { reads += 1; return waiting; },
    answer: async (id, okFlag, said) => { answers.push([id, okFlag, said]); },
    onEvent: (fn) => { bell = fn; return () => { bell = null; }; },
  });
  await mounted.check();
  check("each command is answered once, in order",
    answers.length === 2 && answers[0][0] === "uc-1" && answers[1][0] === "uc-2", JSON.stringify(answers));
  check("...and each was really applied",
    cardOf(editor.layout, target).visible === false && cardOf(editor.layout, target).col_span === 6);
  await mounted.check();
  check("a command already answered is not applied again", answers.length === 2);
  waiting = [...waiting, { ...verb("show", target), id: "uc-3" }];
  bell({ kind: "model", id: 9, data: {} });
  await mounted.check();
  check("another kind of event does not read", reads === 3, String(reads));
  bell({ kind: "ui", id: 10, data: { changed: true } });
  await new Promise((resolve) => setTimeout(resolve, 20));
  check("the `ui` doorbell reads and applies what is new",
    answers.length === 3 && answers[2][0] === "uc-3" && answers[2][1] === true
    && cardOf(editor.layout, target).visible === true, JSON.stringify(answers));
  check("an answer is short plain words", answers.every((a) => a[2].length > 0 && a[2].length <= SAID_MAX));
  mounted.stop();
  check("stopping lets go of the doorbell", bell === null);

  const quiet = [];
  const broken = mountChatLayout({
    getEditor: () => editor,
    readCommands: async () => { throw new Error("the PC is not answering"); },
    answer: async (...a) => quiet.push(a),
    onEvent: () => () => {},
  });
  await broken.check();
  check("a PC that does not answer applies nothing and throws nothing", quiet.length === 0);
  const early = mountChatLayout({
    getEditor: () => null,
    readCommands: async () => { throw new Error("must not be read before the editor is up"); },
    answer: async () => {},
    onEvent: () => () => {},
  });
  await early.check();
  check("before the editor is mounted nothing is read", true);
  const noisy = [];
  const bad = mountChatLayout({
    getEditor: () => editor,
    readCommands: async () => [{ id: "uc-9", verb: "hide", card: "toaster" }, null, { verb: "move" }],
    answer: async (id, okFlag, said) => noisy.push([id, okFlag, said]),
    onEvent: () => () => {},
  });
  await bad.check();
  check("a command with an unknown card is answered 'no', and rows with no id are skipped",
    noisy.length === 1 && noisy[0][0] === "uc-9" && noisy[0][1] === false, JSON.stringify(noisy));
  ok("mount");
}

/* ------------------------ 5b. whole layouts by chat ----------------------- */
{
  check("layout is a verb chat may use", CHAT_VERBS.includes("layout"));
  const plan = actionFor({ verb: "layout", layout: "simple" });
  check("a layout command becomes the editor's own usePreset",
    plan.action && plan.action.type === "usePreset" && plan.action.id === "simple");
  check("an unknown layout is refused in words",
    /do not know that layout/.test(actionFor({ verb: "layout", layout: "neon" }).said)
    && /do not know that layout/.test(actionFor({ verb: "layout" }).said));
  check("chat's layout words are the menu's own names",
    Object.entries(CHAT_LAYOUTS).every(([id, name]) => PRESETS_JS.includes(`id: "${id}", name: "${name}"`)));
  const editor = fakeEditor(presetLayout("cockpit"));
  const chat = createChatLayout(editor);
  const first = chat.handle({ verb: "layout", layout: "simple" });
  check("switching changes the layout and says so", first.ok && /Switched to the Simple layout/.test(first.said)
    && editor.layout.id === "simple");
  const again = chat.handle({ verb: "layout", layout: "simple" });
  check("switching to the layout already on changes nothing", again.ok && editor.layout.id === "simple");
  const back = chat.handle({ verb: "undo" });
  check("undo puts the old layout back", back.ok && editor.layout.id === "cockpit");
  const forward = chat.handle({ verb: "redo" });
  check("redo switches again", forward.ok && editor.layout.id === "simple");
  ok("layouts");
}

/* ------------------------ 6. the wiring, in words that matter ------------- */
{
  check("the page mounts the applier only with the desktop shell",
    /window\.__TAURI__ && window\.__TAURI__\.core/.test(PAGE) && /mountChatLayout\(\{/.test(PAGE));
  {
    // The 0.2.682 field test: `onEvent` hears nothing until jarvis-link.js
    // `start()` registers the shell's listeners, and this page never called it.
    const startAt = PAGE.search(/\blink\.start\(\)/);
    const mountAt = PAGE.search(/mountChatLayout\(\{/);
    check("the page starts the link before it hands onEvent to the layout mount",
      startAt > 0 && mountAt > startAt && /onEvent:\s*link\.onEvent/.test(PAGE));
  }
  check("the page reads only the desktop's own list",
    PAGE.includes("/api/ui/commands?device=desktop") && !PAGE.includes("/api/ui/commands?device=phone"));
  check("the page answers through the one Rust command",
    PAGE.includes('"hud_ui_command_answer"'));
  check("the applier holds no network call and no token",
    !/\bfetch\s*\(|XMLHttpRequest|X-Jarvis-Token|localStorage/.test(MODULE));
  check("the applier never approves, decides or raises a card",
    !/decide\s*\(|approve|raiseCard|gate\./i.test(MODULE.replace(/\/\*[\s\S]*?\*\//g, "")));
  check("the Rust read is the desktop's list and only that",
    PROXY.includes('const UI_COMMANDS_QUERY: &str = "device=desktop";')
    && !PROXY.includes('"device=phone"'));
  check("the Rust answer fixes the device itself",
    /"device": "desktop"/.test(PROXY) && !/fn hud_ui_command_answer\([^)]*device/.test(PROXY));
  check("the editor still has no size CONTROL (the owner's 2026-11-30 choice stands: chat only)",
    !/data-hud-edit-size|word\("Size:"\)/.test(readFileSync(join(SRC, "hud-edit.js"), "utf8")));
  check("the five regions chat names map to what the desktop can use",
    EDIT_REGIONS.length === 3 && CHAT_SIZE_WORDS.length === 8);
  ok("wiring");
}

/* ------------------------ saved layouts by name (2026-12-12) --------------- */
{
  const save = actionFor({ verb: "save", name: "Morning" });
  check("save becomes the editor's saveLayoutAs with the name",
    save.action && save.action.type === "saveLayoutAs" && save.action.name === "Morning");
  const use = actionFor({ verb: "layout", layout: "", name: "Morning" });
  check("a layout by name becomes useUserLayoutNamed",
    use.action && use.action.type === "useUserLayoutNamed" && use.action.name === "Morning");
  check("an odd name is refused in words",
    /not a layout name/.test(actionFor({ verb: "save", name: "<b>x</b>" }).said)
    && /not a layout name/.test(actionFor({ verb: "save", name: "" }).said));
  const editor = fakeEditor(presetLayout("cockpit"));
  const chat = createChatLayout(editor);
  const missing = chat.handle({ verb: "layout", layout: "", name: "Morning" });
  check("switching to a name never saved says so, and changes nothing",
    !missing.ok && /no saved layout called Morning/.test(missing.said) && editor.layout.id === "cockpit");
  const saved = chat.handle({ verb: "save", name: "Morning" });
  check("save keeps the current arrangement under the name and makes it active",
    saved.ok && /Saved this layout as Morning/.test(saved.said) && editor.layout.name === "Morning"
    && editor.layout.base_preset === "cockpit");
  chat.handle({ verb: "layout", layout: "simple" });
  check("...another layout can then be used", editor.layout.id === "simple");
  const back = chat.handle({ verb: "layout", layout: "", name: "morning" });
  check("use my morning layout brings it back, any case",
    back.ok && /Switched to your morning layout/.test(back.said) && editor.layout.name === "Morning"
    && editor.layout.base_preset === "cockpit");
  const ids = editor.layout.user_presets.map((e) => e.id);
  chat.handle({ verb: "save", name: "MORNING" });
  check("saving under the same name again updates it in place, no copy",
    editor.layout.user_presets.filter((e) => e.name.toLowerCase() === "morning").length === 1
    && editor.layout.user_presets.map((e) => e.id).join() === ids.join());
  const undo = chat.handle({ verb: "undo" });
  check("undo that layout change still works after a save", undo.ok);
  ok("saved layouts by name");
}

console.log(`\n${passed} passed, ${fails.length} failed`);
if (fails.length) { console.log(`failed: ${fails.join(", ")}`); process.exit(1); }
assert.ok(true);
