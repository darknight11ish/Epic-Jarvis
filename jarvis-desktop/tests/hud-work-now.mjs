/**
 * "Working now" on the main HUD (2026-12-18).
 *
 * The owner's ask: when Atlas is doing GitHub work from a phone (Android)
 * conversation, the desktop main HUD must say so - not sit at "standing by" -
 * and offer a one-click way to open that conversation. The floating "Atlas is
 * working" box already had the same problem; it is covered by
 * tests/progress-box.mjs.
 *
 * WHAT THIS PROVES, from the real page and the real block lifted out of it:
 *
 *   1. The strip exists in the markup, hidden by default, in the stage above
 *      the offline banner, and it is a real status region with a real
 *      <button> - not a div with an onclick, not out of the tab order.
 *   2. It is fed ONLY by the server's activity state: the stream's `activity`
 *      frame (`{value: {...}}`) and the `hello` snapshot (`activity`), never
 *      by a timer, never by anything this page invents.
 *   3. The words are the PC's: `task` (the short fixed label), else the
 *      scrubbed `detail`, else the generic state word. `device: "phone"`
 *      adds "from Android" and nothing else adds an origin. Idle and paused
 *      hide it, so the resting HUD is unchanged.
 *   4. "Open conversation" appears only for a valid conversation id that is
 *      NOT the chat already open in this window. A click reads the existing
 *      `/api/history/conversation?id=` through the page's own `jfetch`,
 *      switches to Talk, and hands the conversation to the page's own
 *      `hudHistoryHost.open()` - the same read and the same open the History
 *      sidebar uses. No new route.
 *   5. Every failure is said in words and leaves the button usable: a brand
 *      new chat that is not saved yet (404), hidden history (423 or the
 *      `hidden` flag), an archived chat, no host, a dropped connection.
 *   6. The three copies of jarvis_hud.html stay byte-identical, and Studio's
 *      grid has a row for the strip (Edit HUD hides it).
 *
 * Pure Node - no Playwright. the block is lifted verbatim and run against a
 * fake document/window, the same shape tests/hud-connect.mjs uses.
 *
 *     node tests/hud-work-now.mjs
 */
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const HERE = dirname(fileURLToPath(import.meta.url));
const DESKTOP = join(HERE, "..");
const REPO = join(DESKTOP, "..");
const read = (p) => readFileSync(p, "utf8");
const HUD = read(join(DESKTOP, "src", "jarvis_hud.html"));
/* The desktop shell's own injected stylesheet: Studio's grid placement for
 * the strip lives here, not in the vendored page (the Wave-10 rule). */
const LINK_CSS = read(join(DESKTOP, "src", "hud-link.css"));

const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

/* ── the block, lifted exactly as the page writes it ─────────────────────── */

const START = "/* == hud-work-now start == */";
const END = "/* == hud-work-now end == */";
function block() {
  const at = HUD.indexOf(START);
  const end = HUD.indexOf(END);
  assert.ok(at > 0 && end > at, "the hud-work-now block is missing from the page");
  return HUD.slice(HUD.indexOf("\n", at) + 1, end);
}
const BODY = block();

/* ── a fake document: only the nodes this block touches ──────────────────── */

const IDS = ["work-now", "work-now-task", "work-now-from", "work-now-open", "work-now-note"];

function fakeNode(id, hidden) {
  return {
    id, hidden, textContent: "", disabled: false, listeners: {},
    addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); },
    async click() {
      for (const fn of this.listeners.click || []) {
        await fn({ preventDefault() {}, stopPropagation() {} });
      }
    },
  };
}

function fakeDoc() {
  const nodes = {};
  for (const id of IDS) nodes[id] = fakeNode(id, id !== "work-now-task");
  nodes["work-now"].hidden = true;
  nodes["work-now-open"].hidden = true;
  nodes["work-now-from"].hidden = true;
  nodes["work-now-note"].hidden = true;
  return {
    nodes,
    readyState: "complete",
    getElementById: (id) => nodes[id] || null,
    addEventListener() {},
  };
}

/** A fake window with the host/fetch/view seams the block uses. */
function fakeWin(doc, options = {}) {
  const state = {
    conversation: "conv-desktop-00000001",
    calls: [],
    reply: options.reply || null,
    fail: options.fail || false,
  };
  const win = {
    jfetch: async (url, init) => {
      state.calls.push(["fetch", url, init]);
      if (state.fail) throw new Error("connection dropped");
      const reply = state.reply || {
        ok: true, status: 200,
        json: async () => ({ id: "conv-phone-00000001", title: "Phone chat", turns: [] }),
      };
      return typeof reply === "function" ? reply() : reply;
    },
    setView: (v) => state.calls.push(["view", v]),
    hudHistoryHost: {
      current: () => state.conversation,
      open: (conv) => { state.calls.push(["open", conv]); state.conversation = conv.id; },
    },
  };
  new Function("window", "document", BODY)(win, doc);
  return { win, state };
}

const PHONE = {
  value: {
    state: "working",
    detail: "Using github_merge_pr...",
    task: "GitHub: merging pull request #2191",
    conversation_id: "conv-phone-00000001",
    device: "phone",
  },
};

/* ── 1. the page, and where the strip lives ──────────────────────────────── */

await check("the strip is in the stage, above the offline banner, and hidden at rest", async () => {
  const stage = HUD.indexOf('<main id="stage">');
  const work = HUD.indexOf('<div id="work-now" hidden>');
  const banner = HUD.indexOf('<div id="banner">');
  assert.ok(stage > 0 && work > stage && banner > work,
    "the strip is not in #stage between the top and the offline banner");
  const markup = HUD.slice(work, HUD.indexOf("</div>", HUD.indexOf('id="work-now-note"')));
  assert.match(markup, /id="work-now-live" role="status" aria-live="polite" aria-atomic="true"/,
    "the strip is not a polite, atomic status region");
  assert.match(markup, /<button type="button" id="work-now-open" hidden/,
    "the Open conversation control is not a real, initially hidden button");
  assert.doesNotMatch(markup, /onclick=/i, "an inline handler appeared in the strip");
  assert.doesNotMatch(HUD, /<button[^>]*id="work-now-open"[^>]*tabindex/,
    "Open conversation was taken out of the tab order");
});

await check("CSS: hidden at rest and in Edit HUD; the shell gives Studio its own row", async () => {
  assert.match(HUD, /#work-now\[hidden\]\{display:none;\}/);
  assert.match(HUD, /body\[data-hud-edit="on"\] #work-now\{display:none !important;\}/,
    "the live strip is not hidden while editing the HUD");
  // Studio's grid placement belongs to the shell's stylesheet; the vendored
  // page's own split-stage grid stays the original 7-row one Wave 10 pinned
  // (hud-studio-layout.mjs).
  assert.doesNotMatch(HUD, /html\[data-hud-shell="split-stage"\] #work-now/,
    "the Studio placement for #work-now was written into the vendored page");
  assert.match(LINK_CSS, /#stage > #work-now\{\s*grid-column:1 \/ -1; grid-row:7; justify-self:center;/,
    "hud-link.css has no deliberate Studio row for #work-now");
  for (const [sel, row] of [
    ['#stage > #banner', 8],
    ['#stage > #model-warn', 9],
  ]) {
    assert.match(LINK_CSS, new RegExp(`${sel}\\{[^}]*grid-row:${row};`),
      `Studio's ${sel} is not on row ${row} in hud-link.css`);
  }
});

await check("the event stream calls onActivity for activity and hello; no timer polls for it", async () => {
  const sse = HUD.slice(HUD.indexOf("es.addEventListener(\"activity\""),
    HUD.indexOf("es.addEventListener(\"wellbeing\""));
  assert.match(sse, /if \(typeof onActivity === "function"\) onActivity\(d\);/,
    "the activity listener does not call onActivity");
  const hello = HUD.slice(HUD.indexOf('es.addEventListener("hello"'),
    HUD.indexOf('es.addEventListener("approval"'));
  assert.match(hello, /if \(d\.activity && typeof onActivity === "function"\) onActivity\(d\.activity\);/,
    "hello's activity snapshot is not fed to onActivity");
  assert.match(BODY, /window\.onActivity = setActivity;/,
    "the block does not install the onActivity handler the stream calls");
  // The only read this block makes is the existing conversation read.
  const fetches = [...BODY.matchAll(/"(\/api\/[^"]*)"/g)].map((m) => m[1]);
  assert.deepEqual(fetches, ["/api/history/conversation?id="],
    `the block reads something unexpected: ${JSON.stringify(fetches)}`);
  assert.doesNotMatch(BODY, /setInterval|setTimeout\s*\(/, "the strip polls on a timer");
});

await check("the three copies of the HUD page are one file", async () => {
  const files = [
    join(DESKTOP, "src", "jarvis_hud.html"),
    join(REPO, "backend", "jarvis_hud.html"),
    join(REPO, "jarvis-backend", "jarvis_hud.html"),
  ];
  const hashes = files.map((f) => createHash("sha256").update(readFileSync(f)).digest("hex"));
  assert.equal(new Set(hashes).size, 1,
    `the HUD copies differ: ${files.map((f, i) => `${f} ${hashes[i].slice(0, 8)}`).join(", ")}`);
});

/* ── 2. the words the PC sent, and nothing invented ──────────────────────── */

await check("a phone-sourced GitHub turn says the real task and where it came from", async () => {
  const doc = fakeDoc();
  const { win } = fakeWin(doc);
  win.onActivity(PHONE);
  const now = win.__hudWorkNow.current();
  assert.equal(now.state, "working");
  assert.equal(now.task, "GitHub: merging pull request #2191");
  assert.equal(now.device, "phone");
  assert.equal(now.conversationId, "conv-phone-00000001");
  assert.equal(win.__hudWorkNow.fromWords(now.device), "from Android");
  await win.__hudWorkNow.paint();
  assert.equal(doc.nodes["work-now"].hidden, false, "the strip stayed hidden");
  assert.equal(doc.nodes["work-now-task"].textContent, "GitHub: merging pull request #2191");
  assert.equal(doc.nodes["work-now-from"].textContent, "from Android");
  assert.equal(doc.nodes["work-now-from"].hidden, false);
  assert.equal(doc.nodes["work-now-open"].hidden, false, "Open conversation is not offered");
});

await check("a bare hello snapshot is read the same as an event's value wrapper", async () => {
  const doc = fakeDoc();
  const { win } = fakeWin(doc);
  win.onActivity(PHONE.value);
  assert.equal(win.__hudWorkNow.current().task, "GitHub: merging pull request #2191");
  assert.equal(doc.nodes["work-now"].hidden, false);
});

await check("task falls back to the scrubbed detail, then to the state word - never invented", async () => {
  const doc = fakeDoc();
  const { win } = fakeWin(doc);
  await win.__hudWorkNow.setActivity({ state: "working", detail: "Using calculator...", task: "" });
  assert.equal(win.__hudWorkNow.current().task, "Using calculator...");
  await win.__hudWorkNow.setActivity({ state: "speaking", detail: "", task: "" });
  assert.equal(win.__hudWorkNow.current().task, "Reading an answer aloud");
  await win.__hudWorkNow.setActivity({ state: "thinking", detail: "", task: "" });
  assert.equal(win.__hudWorkNow.current().task, "Thinking about your message");
});

await check("only a phone source becomes \"from Android\"", async () => {
  const doc = fakeDoc();
  const { win } = fakeWin(doc);
  for (const device of ["desktop", "hud", "", "android", "something-else"]) {
    await win.__hudWorkNow.setActivity({ ...PHONE.value, device });
    assert.equal(win.__hudWorkNow.fromWords(win.__hudWorkNow.current().device), "",
      `device ${JSON.stringify(device)} was given an origin`);
    assert.equal(doc.nodes["work-now-from"].hidden, true);
  }
});

await check("an invalid conversation id is dropped, not used as a link", async () => {
  const doc = fakeDoc();
  const { win } = fakeWin(doc);
  for (const bad of ["short", "has space 12345", "conv/../../etc/passwd", "x".repeat(65), "<script>"]) {
    await win.__hudWorkNow.setActivity({ ...PHONE.value, conversation_id: bad });
    assert.equal(win.__hudWorkNow.current().conversationId, "", `accepted ${bad}`);
    assert.equal(doc.nodes["work-now-open"].hidden, true, `offered Open for ${bad}`);
  }
});

await check("idle and paused hide the strip; idle clears the note too", async () => {
  const doc = fakeDoc();
  const { win } = fakeWin(doc);
  await win.__hudWorkNow.setActivity(PHONE.value);
  assert.equal(doc.nodes["work-now"].hidden, false);
  await win.__hudWorkNow.setActivity({ state: "idle", detail: "", task: "", conversation_id: "", device: "" });
  assert.equal(doc.nodes["work-now"].hidden, true, "the strip is still up while idle");
  assert.equal(win.__hudWorkNow.current(), null);
  await win.__hudWorkNow.setActivity({ state: "paused", detail: "Paused with 2 steps not run." });
  assert.equal(doc.nodes["work-now"].hidden, true, "a paused state is not shown as working");
  assert.equal(win.__hudWorkNow.current(), null);
});

await check("the conversation already open in this window gets no Open button", async () => {
  const doc = fakeDoc();
  const { win, state } = fakeWin(doc);
  state.conversation = "conv-phone-00000001";
  await win.__hudWorkNow.setActivity(PHONE.value);
  assert.equal(doc.nodes["work-now"].hidden, false);
  assert.equal(doc.nodes["work-now-open"].hidden, true,
    "Open conversation is offered for the chat already on screen");
  // Another window's desktop turn: shown, and it DOES get the button.
  state.conversation = "conv-other-000000001";
  await win.__hudWorkNow.setActivity({ ...PHONE.value, conversation_id: "conv-desktop-00000002", device: "desktop" });
  assert.equal(doc.nodes["work-now-open"].hidden, false);
  assert.equal(doc.nodes["work-now-from"].hidden, true);
});

/* ── 3. one click opens the right thread, through the existing History road ─ */

await check("a click reads /api/history/conversation, switches to Talk and opens the thread here", async () => {
  const doc = fakeDoc();
  const { win, state } = fakeWin(doc);
  win.onActivity(PHONE);
  assert.equal(doc.nodes["work-now-open"].hidden, false);
  await doc.nodes["work-now-open"].click();
  const fetched = state.calls.find((c) => c[0] === "fetch");
  assert.ok(fetched, "nothing was read");
  assert.equal(fetched[1], "/api/history/conversation?id=conv-phone-00000001");
  assert.equal(fetched[2].headers["X-Jarvis-Client"], "hud");
  const view = state.calls.find((c) => c[0] === "view");
  assert.deepEqual(view, ["view", "talk"], "the page did not switch to the conversation view");
  const opened = state.calls.find((c) => c[0] === "open");
  assert.ok(opened && opened[1].id === "conv-phone-00000001",
    "the conversation was not handed to the page's own history host");
  assert.equal(doc.nodes["work-now-note"].hidden, true, "a note was left behind after a clean open");
  assert.equal(state.conversation, "conv-phone-00000001");
  assert.equal(doc.nodes["work-now-open"].hidden, true,
    "Open conversation is still offered after the thread became this window's chat");
});

await check("a chat not saved yet (404) says so and keeps the button usable", async () => {
  for (const status of [404, 500]) {
    const doc = fakeDoc();
    const { win, state } = fakeWin(doc, {
      reply: { ok: false, status, json: async () => ({ error: "no such conversation" }) },
    });
    win.onActivity(PHONE);
    await doc.nodes["work-now-open"].click();
    assert.match(doc.nodes["work-now-note"].textContent, /not saved yet/i,
      `a ${status} did not say the chat is not saved yet`);
    assert.equal(doc.nodes["work-now-note"].hidden, false);
    assert.equal(doc.nodes["work-now-open"].disabled, false, "the button stayed disabled");
    assert.ok(!state.calls.some((c) => c[0] === "open"));
    assert.ok(!state.calls.some((c) => c[0] === "view"));
  }
});

await check("hidden history says so (423 and the hidden flag), and opens nothing", async () => {
  const cases = [
    { reply: { ok: false, status: 423, json: async () => ({ error: "hidden" }) }, word: /history is hidden/i },
    { reply: { ok: true, status: 200, json: async () => ({ id: "conv-phone-00000001", hidden: true, turns: [] }) }, word: /history is hidden/i },
    { reply: { ok: true, status: 200, json: async () => ({ id: "conv-phone-00000001", available: false, turns: [] }) }, word: /history is hidden/i },
  ];
  for (const c of cases) {
    const doc = fakeDoc();
    const { win, state } = fakeWin(doc, c);
    win.onActivity(PHONE);
    await doc.nodes["work-now-open"].click();
    assert.match(doc.nodes["work-now-note"].textContent, c.word);
    assert.ok(!state.calls.some((x) => x[0] === "open"), "a hidden chat was opened");
    assert.equal(doc.nodes["work-now-open"].disabled, false);
  }
});

await check("an archived chat is not silently carried on from here", async () => {
  const doc = fakeDoc();
  const { win, state } = fakeWin(doc, {
    reply: { ok: true, status: 200, json: async () => ({ id: "conv-phone-00000001", archived: true, turns: [] }) },
  });
  win.onActivity(PHONE);
  await doc.nodes["work-now-open"].click();
  assert.match(doc.nodes["work-now-note"].textContent, /archived/i);
  assert.ok(!state.calls.some((c) => c[0] === "open"));
});

await check("a dropped connection or missing host is said in words; the button comes back", async () => {
  const doc = fakeDoc();
  const { win } = fakeWin(doc, { fail: true });
  win.onActivity(PHONE);
  await doc.nodes["work-now-open"].click();
  assert.match(doc.nodes["work-now-note"].textContent, /could not be opened/i);
  assert.equal(doc.nodes["work-now-open"].disabled, false);

  const doc2 = fakeDoc();
  const { win: win2 } = fakeWin(doc2);
  delete win2.hudHistoryHost;
  win2.onActivity(PHONE);
  await doc2.nodes["work-now-open"].click();
  assert.match(doc2.nodes["work-now-note"].textContent, /cannot open a conversation on its own/i);
  assert.equal(doc2.nodes["work-now-open"].disabled, false);
});

await check("a conversation with no usable id still names the work, with no Open button", async () => {
  const doc = fakeDoc();
  const { win } = fakeWin(doc);
  win.onActivity({ value: { ...PHONE.value, conversation_id: "" } });
  assert.equal(doc.nodes["work-now"].hidden, false);
  assert.equal(doc.nodes["work-now-task"].textContent, "GitHub: merging pull request #2191");
  assert.equal(doc.nodes["work-now-open"].hidden, true);
});

console.log(fails.length
  ? `\n${fails.length} failed: ${fails.join(", ")}`
  : "\nHUD working now: the real task and parent conversation on the main screen, one click to open it");
process.exit(fails.length ? 1 : 0);
