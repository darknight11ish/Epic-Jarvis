/**
 * The Undo button under an answer that changed something (the owner's pick of
 * 2026-12-13; src/undo-change.js, src/main.js, src/index.html,
 * src-tauri/src/brain/undo_change.rs; backend jarvis_receipts.py).
 *
 * What must hold:
 * - the three ways an answer names its changes are read, and junk is not:
 *   the route line's `undo`, `: jarvis-undo <id>`, a body's `jarvis_undo`,
 *   and a note job's `receipt`;
 * - a button shows only for a change the PC says can still be undone, and
 *   none when the read fails or the PC has no receipts routes;
 * - Undo sends ONE call, says the card is waiting, and shows the PC's own
 *   sentence once the card is answered - yes or no - and then the button is
 *   gone; a change never asked about (another card was in the way) gets its
 *   button back; "already undone" and "gone" end it too; locked or stale
 *   keep it;
 * - held on a stale link; while locked only "Unlock Jarvis to undo this.";
 * - a new question clears it, and a late answer for the old one changes
 *   nothing;
 * - CONTROL: the two commands are the Jarvis bar's alone, and main.js reads
 *   all three channels.
 *
 * Needs no browser: a tiny stand-in for the few DOM calls it makes.
 */
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import {
  checkIds,
  idFromJob,
  idFromLine,
  idsFromBody,
  idsFromRoute,
  mountUndoChange,
  outcomeFor,
  readAnswer,
  WORDS,
} from "../src/undo-change.js";
import { followNoteAnswer } from "../src/note-capture.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");

const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

/* ── a stand-in for the few DOM calls it makes ────────────────────────── */

class El {
  constructor(tag) {
    this.tag = tag; this.children = []; this.attrs = {}; this.listeners = {};
    this.hidden = false; this.disabled = false; this.className = ""; this._text = ""; this.type = "";
  }
  get textContent() { return this._text; }
  set textContent(v) { this._text = String(v); }
  append(...kids) { this.children.push(...kids); }
  replaceChildren(...kids) { this.children = kids; }
  setAttribute(k, v) { this.attrs[k] = v; }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }
  click() { return Promise.all((this.listeners.click || []).map((fn) => fn())); }
}
const doc = { createElement: (tag) => new El(tag) };

const flush = () => new Promise((r) => setTimeout(r, 0));

function find(el, pred, out = []) {
  if (pred(el)) out.push(el);
  for (const k of el.children || []) find(k, pred, out);
  return out;
}
const buttons = (box) => find(box, (e) => e.tag === "button");
const texts = (box) => find(box, (e) => e.tag === "p").map((p) => p.textContent);

/** A PC that answers reads from `state` and records every call. */
function pc(state) {
  const calls = [];
  const invoke = async (command, args) => {
    calls.push([command, args]);
    if (command === "undo_change_read") {
      if (state.readFails) throw new Error("could not reach the PC");
      if (state.missing) return { available: false, why: "missing" };
      if (state.hidden) return { available: true, hidden: true };
      return {
        available: true,
        hidden: false,
        waiting: state.waiting === true,
        last: state.last || null,
        receipts: (args.ids || []).filter((id) => state.rows[id]).map((id) => ({
          receipt_id: id, ...state.rows[id],
        })),
      };
    }
    if (command === "undo_change_undo") {
      if (state.undoError) throw new Error(state.undoError);
      state.waiting = true;
      return { http: 202, waiting: true, message: "Waiting for your yes on the approval card. Nothing has changed yet." };
    }
    throw new Error(`unexpected ${command}`);
  };
  return { calls, invoke };
}

function mount(state, over = {}) {
  const box = new El("section");
  box.ownerDocument = doc;
  box.hidden = true;
  const { calls, invoke } = pc(state);
  const said = [];
  let ticks = 0;
  const view = mountUndoChange(box, {
    invoke,
    announce: (t) => said.push(t),
    isStale: over.isStale || (() => false),
    wait: async () => {
      ticks += 1;
      if (over.onTick) over.onTick(ticks, state);
      await flush();
    },
    now: over.now || (() => ticks * 2000),
    pollMs: 2000,
    giveUpMs: over.giveUpMs ?? 60000,
  });
  return { box, view, calls, said };
}

/* ── reading the three channels ───────────────────────────────────────── */

await check("the ways an answer names its changes are read, and junk is not", () => {
  assert.equal(idFromLine(": jarvis-undo rc_0123456789ab"), "rc_0123456789ab");
  assert.equal(idFromLine(":jarvis-undo  abcd "), "abcd");
  for (const bad of [": jarvis-undo", ": jarvis-undo ../x", ": jarvis-undo a b", ": jarvis-table abcd", "data: x"]) {
    assert.equal(idFromLine(bad), "", bad);
  }
  assert.deepEqual(idsFromRoute({ undo: ["rc_0001", "rc_0001", "../x", 7, "rc_0002"] }), ["rc_0001", "rc_0002"]);
  assert.deepEqual(idsFromRoute({ undo: "rc_0001" }), []);
  assert.deepEqual(idsFromRoute(null), []);
  assert.deepEqual(idsFromBody({ jarvis_undo: ["rc_0001"] }), ["rc_0001"]);
  assert.deepEqual(idsFromBody({ choices: [] }), []);
  assert.equal(idFromJob({ state: "filed", receipt: "rc_0003" }), "rc_0003");
  assert.equal(idFromJob({ state: "filed" }), "");
  assert.equal(checkIds(Array.from({ length: 9 }, (_, n) => `rc_000${n}`)).length, 5);
});

await check("a read: rows, whether a card waits, and how the last one ended", () => {
  const got = readAnswer({
    available: true, hidden: false, waiting: false,
    receipts: [{ receipt_id: "rc_0001", undoable: true, undone: false, summary: "Renamed a.md to b.md" }],
    last: { receipt_id: "rc_0001", outcome: "denied", message: "The card was turned down, so nothing was put back." },
  });
  assert.equal(got.rows[0].undoable, true);
  assert.equal(got.rows[0].summary, "Renamed a.md to b.md");
  assert.deepEqual(outcomeFor(got, "rc_0001"), { text: "The card was turned down, so nothing was put back.", again: false });
  assert.equal(outcomeFor({ ...got, waiting: true }, "rc_0001"), null);
  assert.deepEqual(outcomeFor({ ...got, last: { id: "rc_9999", message: "x" } }, "rc_0001"), { text: WORDS.again, again: true });
  assert.equal(readAnswer({ available: false }).available, false);
  assert.equal(readAnswer({ hidden: true }).hidden, true);
  assert.equal(readAnswer(null).available, false);
});

/* ── the button ───────────────────────────────────────────────────────── */

await check("a button shows only for a change the PC says can still be undone", async () => {
  const state = { rows: { rc_0001: { undoable: true, summary: "Renamed a.md to b.md" }, rc_0002: { undoable: false } } };
  const { box, view, calls } = mount(state);
  await view.offer(["rc_0001", "rc_0002", "rc_0003"]);
  assert.equal(box.hidden, false);
  assert.equal(buttons(box).length, 1);
  assert.equal(buttons(box)[0].attrs["data-receipt"], "rc_0001");
  assert.deepEqual(texts(box), ["Renamed a.md to b.md"]);
  assert.deepEqual(calls, [["undo_change_read", { ids: ["rc_0001", "rc_0002", "rc_0003"] }]]);
  // The same ids again ask nothing new.
  await view.offer(["rc_0001"]);
  assert.equal(calls.length, 1);
});

await check("no button when the read fails, the PC has no receipts routes, or nothing is undoable", async () => {
  for (const state of [
    { readFails: true, rows: { rc_0001: { undoable: true } } },
    { missing: true, rows: {} },
    { rows: { rc_0001: { undoable: false, undone: true } } },
  ]) {
    const { box, view } = mount(state);
    await view.offer(["rc_0001"]);
    assert.equal(box.hidden, true, JSON.stringify(state));
    assert.equal(buttons(box).length, 0);
  }
});

await check("Undo: ONE call, the card is waiting, then the PC's own yes - and the button is gone", async () => {
  const state = { rows: { rc_0001: { undoable: true, summary: "Renamed a.md to b.md" } } };
  const { box, view, calls, said } = mount(state, {
    onTick: (n, st) => {
      if (n === 3) {
        st.waiting = false;
        st.last = { receipt_id: "rc_0001", outcome: "undone", message: "Approved. The change was put back." };
        st.rows.rc_0001 = { undoable: false, undone: true };
      }
    },
  });
  await view.offer(["rc_0001"]);
  const press = buttons(box)[0].click();
  await flush();
  assert.equal(buttons(box).length, 0, "no second press while the card waits");
  assert.deepEqual(texts(box), ["Waiting for your yes on the approval card. Nothing has changed yet."]);
  await press;
  assert.equal(calls.filter(([c]) => c === "undo_change_undo").length, 1);
  assert.deepEqual(calls.find(([c]) => c === "undo_change_undo")[1], { id: "rc_0001" });
  assert.deepEqual(texts(box), ["Approved. The change was put back."]);
  assert.equal(buttons(box).length, 0);
  assert.ok(said.includes("Approved. The change was put back."));
  assert.equal(view.view().rows[0].state, "done");
});

await check("a no on the card is shown as the PC says it, and the button is gone", async () => {
  const state = { rows: { rc_0001: { undoable: true } } };
  const { box, view } = mount(state, {
    onTick: (n, st) => {
      if (n === 2) {
        st.waiting = false;
        st.last = { receipt_id: "rc_0001", outcome: "denied", message: "The card was turned down, so nothing was put back." };
      }
    },
  });
  await view.offer(["rc_0001"]);
  await buttons(box)[0].click();
  assert.deepEqual(texts(box), ["The card was turned down, so nothing was put back."]);
  assert.equal(buttons(box).length, 0);
});

await check("a change never asked about (another card in the way) gets its button back", async () => {
  const state = { rows: { rc_0001: { undoable: true } } };
  const { box, view } = mount(state, {
    onTick: (n, st) => {
      if (n === 2) {
        st.waiting = false;
        st.last = { receipt_id: "rc_other", outcome: "undone", message: "Approved. The change was put back." };
      }
    },
  });
  await view.offer(["rc_0001"]);
  await buttons(box)[0].click();
  assert.deepEqual(texts(box), [WORDS.again]);
  assert.equal(buttons(box).length, 1);
});

await check("already undone and gone end it; locked and stale keep the button", async () => {
  for (const [error, kept] of [[WORDS.already, false], [WORDS.gone, false], [WORDS.locked, true], [WORDS.stale, true]]) {
    const state = { rows: { rc_0001: { undoable: true } }, undoError: error };
    const { box, view } = mount(state);
    await view.offer(["rc_0001"]);
    await buttons(box)[0].click();
    assert.deepEqual(texts(box), [error], error);
    assert.equal(buttons(box).length, kept ? 1 : 0, error);
  }
});

await check("a card nobody answers in time: the button stops asking and says so", async () => {
  const state = { rows: { rc_0001: { undoable: true } } };
  const { box, view } = mount(state, { giveUpMs: 5000 });
  await view.offer(["rc_0001"]);
  await buttons(box)[0].click();
  assert.deepEqual(texts(box), [WORDS.lost]);
  assert.equal(buttons(box).length, 0);
});

await check("held on a stale link; while locked only the unlock line", async () => {
  const state = { rows: { rc_0001: { undoable: true } } };
  const { box, view, calls } = mount(state, { isStale: () => true });
  await view.offer(["rc_0001"]);
  assert.equal(buttons(box)[0].disabled, true);
  await buttons(box)[0].click();
  assert.equal(calls.filter(([c]) => c === "undo_change_undo").length, 0);

  const locked = { hidden: true, rows: { rc_0001: { undoable: true } } };
  const m = mount(locked);
  await m.view.offer(["rc_0001"]);
  assert.deepEqual(texts(m.box), [WORDS.locked]);
  assert.equal(buttons(m.box).length, 0);
  locked.hidden = false;
  await m.view.recheck();
  assert.equal(buttons(m.box).length, 1);
  m.view.hide();
  assert.deepEqual(texts(m.box), [WORDS.locked]);
});

await check("a new question clears it, and a late answer for the old one changes nothing", async () => {
  const state = { rows: { rc_0001: { undoable: true } } };
  let view;
  const m = mount(state, {
    onTick: (n, st) => {
      if (n === 1) view.clear();
      st.waiting = false;
      st.last = { receipt_id: "rc_0001", outcome: "undone", message: "Approved. The change was put back." };
    },
  });
  view = m.view;
  await view.offer(["rc_0001"]);
  await buttons(m.box)[0].click();
  assert.equal(m.box.hidden, true);
  assert.equal(m.box.children.length, 0);
});

await check("a note follow hands its finished job to onFinal", async () => {
  let job = null;
  const text = await followNoteAnswer(
    async () => ({ state: "filed", message: "Renamed it.", receipt: "rc_0007" }),
    "note_0123456789abcdef",
    { pollMs: 0, onFinal: (j) => { job = j; } },
  );
  assert.equal(text, "Renamed it.");
  assert.equal(idFromJob(job), "rc_0007");
});

/* ── CONTROL ──────────────────────────────────────────────────────────── */

await check("CONTROL: the two commands are the Jarvis bar's alone", () => {
  const surfaces = read("src-tauri/permissions/surfaces.toml");
  const set = surfaces.slice(surfaces.indexOf('identifier = "undo-change"'));
  assert.ok(set.includes('"allow-undo-change-read"') && set.includes('"allow-undo-change-undo"'));
  const caps = JSON.parse(read("src-tauri/capabilities/quickbar.json"));
  assert.ok(caps.permissions.includes("undo-change"));
  for (const other of readdirSync(join(HERE, "..", "src-tauri", "capabilities"))) {
    if (other === "quickbar.json") continue;
    assert.ok(!read(`src-tauri/capabilities/${other}`).includes("undo-change"), other);
  }
  const rust = read("src-tauri/src/brain/undo_change.rs");
  assert.ok(rust.includes("if stale(&app)") && rust.includes("if words_hidden(&app)"));
  // Undo only asks for the PC's card: no approve call is made from here.
  assert.ok(!read("src/undo-change.js").includes("approve_"), "nothing here approves");
});

await check("CONTROL: main.js reads all three channels and clears with a new question", () => {
  const main = read("src/main.js");
  for (const needle of [
    "idFromLine(line)", "idsFromBody(chunk)", "idsFromRoute(state.turnRoute)", "idFromJob(job)",
    "undoChangeView.clear()", 'id="undo-change"',
  ]) {
    const where = needle.startsWith("id=") ? read("src/index.html") : main;
    assert.ok(where.includes(needle), needle);
  }
});

if (fails.length) {
  console.log(`\n${fails.length} failed: ${fails.join(", ")}`);
  process.exit(1);
}
console.log("\nall passed");
