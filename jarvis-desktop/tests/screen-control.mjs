/**
 * screen-control.mjs - "close that", "scroll down", "type ...", "press ..."
 * on Atlas's own windows (src/screen-control.js, backend/jarvis_own_screen.py).
 *
 * Plain Node, no browser: a small stand-in for the page that understands the
 * selectors the module uses.
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as S from "../src/screen-control.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");

const fails = [];
const check = async (name, fn) => {
  try {
    await fn();
    console.log(`ok    ${name}`);
  } catch (e) {
    fails.push(name);
    console.log(`FAIL  ${name}\n      ${e.message}`);
  }
};

/* ── A very small page ───────────────────────────────────────────────── */

function matchesOne(el, selector) {
  const parts = selector.trim().match(/^([a-z]*)((?:#[\w-]+|\.[\w-]+|\[[^\]]+\])*)$/i);
  assert.ok(parts, `the stand-in page cannot read "${selector}"`);
  if (parts[1] && el.tag !== parts[1]) return false;
  for (const bit of parts[2].match(/#[\w-]+|\.[\w-]+|\[[^\]]+\]/g) || []) {
    if (bit[0] === "#") {
      if (el.attrs.id !== bit.slice(1)) return false;
    } else if (bit[0] === ".") {
      if (!String(el.attrs.class || "").split(" ").includes(bit.slice(1))) return false;
    } else {
      const [name, value] = bit.slice(1, -1).split("=");
      if (!(name in el.attrs)) return false;
      if (value !== undefined && el.attrs[name] !== value.replace(/"/g, "")) return false;
    }
  }
  return true;
}

class El {
  constructor(tag, attrs = {}, kids = [], text = "") {
    Object.assign(this, { tag, attrs, kids, text, value: "", maxLength: -1, clicks: 0, events: [] });
    this.disabled = "disabled" in attrs;
    this.readOnly = "readonly" in attrs;
    for (const kid of kids) kid.parent = this;
  }
  matches(sel) { return sel.split(",").some((s) => matchesOne(this, s)); }
  closest(sel) {
    for (let el = this; el; el = el.parent) if (el.matches(sel)) return el;
    return null;
  }
  all() { return this.kids.flatMap((k) => [k, ...k.all()]); }
  querySelectorAll(sel) { return sel === "*" ? this.all() : this.all().filter((e) => e.matches(sel)); }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  getAttribute(name) { return name in this.attrs ? this.attrs[name] : null; }
  get textContent() { return this.text + this.kids.map((k) => k.textContent).join(""); }
  click() { this.clicks += 1; }
  dispatchEvent(event) { this.events.push(event.type); return true; }
}

function page(...kids) {
  const body = new El("body", {}, kids);
  return {
    body,
    activeElement: body,
    scrollingElement: null,
    listeners: {},
    addEventListener(type, fn) { this.listeners[type] = fn; },
    querySelectorAll: (sel) => body.querySelectorAll(sel),
    querySelector: (sel) => body.querySelector(sel),
  };
}

const screenOn = (doc, extra = {}) => S.createScreen({ doc, label: "brain", ...extra });

/* ── The route ───────────────────────────────────────────────────────── */

await check("only the known actions get through the route", () => {
  assert.deepEqual(S.parseScreenRoute(null), []);
  assert.deepEqual(S.parseScreenRoute({ screen_control: "type" }), []);
  assert.deepEqual(S.parseScreenRoute({ screen_control: [
    { action: "approve" }, { action: "scroll", dir: "sideways" }, { action: "type", text: "x".repeat(301) },
  ] }), []);
  assert.deepEqual(
    S.parseScreenRoute({ screen_control: [{ action: "scroll", dir: "down", more: 1 }] }),
    [{ action: "scroll", dir: "down" }],
  );
});

/* ── Pressing ────────────────────────────────────────────────────────── */

await check("a tab is pressed by its words, without its count", () => {
  const tab = new El("button", { role: "tab" }, [], "History 3");
  const got = screenOn(page(tab)).run({ action: "press", name: "history" });
  assert.equal(tab.clicks, 1, got.line);
});

await check("an unmarked button, an approval card and a disabled one are never pressed", () => {
  const plain = new El("button", {}, [], "Approve");
  const inCard = new El("button", { "data-voice-press": "" }, [], "Refresh");
  const card = new El("div", { id: "approval" }, [inCard]);
  const off = new El("button", { "data-voice-press": "" }, [], "Stop");
  off.disabled = true;
  const hands = screenOn(page(plain, card, off));
  for (const name of ["approve", "refresh", "stop"]) {
    const got = hands.run({ action: "press", name });
    assert.equal(got.ok, false, name);
    assert.match(got.line, /Nothing was pressed/);
  }
  assert.equal(plain.clicks + inCard.clicks + off.clicks, 0);
});

await check("two buttons with one name: neither is pressed", () => {
  const a = new El("summary", {}, [], "Advanced");
  const b = new El("summary", {}, [], "Advanced");
  const got = screenOn(page(a, b)).run({ action: "press", name: "advanced" });
  assert.equal(got.ok, false);
  assert.equal(a.clicks + b.clicks, 0);
});

/* ── Typing ──────────────────────────────────────────────────────────── */

await check("typing fills the marked box and sends nothing", () => {
  const box = new El("textarea", { "data-voice-type": "" });
  box.value = "buy";
  const doc = page(box);
  const got = screenOn(doc).run({ action: "type", text: "oat milk" });
  assert.equal(box.value, "buy oat milk", got.line);
  assert.deepEqual(box.events, ["input"]);
  assert.match(got.line, /not been sent/);
});

await check("a password box, an unmarked box and a marked-off box are never typed into", () => {
  const secret = new El("input", { "data-voice-type": "", type: "password" });
  const plain = new El("input", { type: "text" });
  const off = new El("textarea", { "data-voice-type": "", "data-no-voice": "" });
  for (const box of [secret, plain, off]) {
    const doc = page(box);
    doc.activeElement = box;
    assert.equal(screenOn(doc).run({ action: "type", text: "abc" }).ok, false);
    assert.equal(box.value, "");
  }
});

await check("with two boxes and none chosen, it asks instead of guessing", () => {
  const a = new El("textarea", { "data-voice-type": "" });
  const b = new El("textarea", { "data-voice-type": "" });
  const got = screenOn(page(a, b)).run({ action: "type", text: "abc" });
  assert.equal(got.ok, false);
  assert.match(got.line, /tap a text box first/);
});

/* ── Closing and going back ──────────────────────────────────────────── */

await check("close shuts the pop-up first, then the window", () => {
  let windows = 0;
  const x = new El("button", { "data-voice-close": "" }, [], "Close");
  const withPanel = screenOn(page(x), { closeWindow: () => { windows += 1; } });
  withPanel.run({ action: "close" });
  assert.deepEqual([x.clicks, windows], [1, 0]);
  screenOn(page(), { closeWindow: () => { windows += 1; } }).run({ action: "close" });
  assert.equal(windows, 1);
});

/* ── Which window, and the stale link ────────────────────────────────── */

function bus() {
  const ends = [];
  return () => {
    const heard = new Set();
    const end = {
      addEventListener: (_t, fn) => heard.add(fn),
      removeEventListener: (_t, fn) => heard.delete(fn),
      postMessage(data) {
        for (const other of ends) {
          if (other !== end) setTimeout(() => other.heard.forEach((fn) => fn({ data })), 0);
        }
      },
      heard,
    };
    ends.push(end);
    return end;
  };
}

const fake = (label, focusedAt, boxAt, done) => ({
  label, focusedAt, boxAt,
  run: (action) => { done.push([label, action.action]); return { ok: true, line: `${label} did it` }; },
  hasPanel: () => false,
});

await check("the visible window used last does it, else the bar", async () => {
  const join_ = bus();
  const done = [];
  const barEnd = join_();
  S.serveScreen(fake("settings", 100, 0, done), { channel: join_(), isVisible: async () => true });
  S.serveScreen(fake("brain", 200, 0, done), { channel: join_(), isVisible: async () => true });
  S.serveScreen(fake("stories", 999, 999, done), { channel: join_(), isVisible: async () => false });
  const said = [];
  const run = S.createScreenRunner({
    local: fake("quickbar", 500, 500, done), channel: barEnd, stale: () => false,
    say: (l) => said.push(l), waitMs: 20,
  });
  await run({ screen_control: [{ action: "scroll", dir: "down" }] });
  // No box was used in another window: typing goes to the bar's own box.
  await run({ screen_control: [{ action: "type", text: "hi" }] });
  await run({ screen_control: [{ action: "close", name: "story desk" }] });
  assert.deepEqual(done, [["brain", "scroll"], ["quickbar", "type"]]);
  assert.equal(said[2], "the Story desk is not open.");
});

await check("nothing is done while the link is stale", async () => {
  const done = [];
  const said = [];
  const run = S.createScreenRunner({
    local: fake("quickbar", 1, 1, done), channel: bus()(), stale: () => true,
    say: (l) => said.push(l), waitMs: 5,
  });
  await run({ screen_control: [{ action: "scroll", dir: "down" }] });
  assert.deepEqual(done, []);
  assert.deepEqual(said, [S.STALE_LINE]);
});

/* ── The pages' allow-list ───────────────────────────────────────────── */

await check("no password, key or token box is marked for typing", () => {
  for (const file of ["index.html", "settings.html", "brain.html"]) {
    for (const tag of read(`src/${file}`).match(/<(input|textarea)\b[^>]*\bdata-voice-type\b[^>]*>/g) || []) {
      assert.doesNotMatch(tag, /type="password"|id="[^"]*(token|key|secret|pass|code|pin)/i, tag);
    }
  }
});

await check("no approve, deny, delete, send or save button is marked for pressing", () => {
  for (const file of ["index.html", "settings.html", "brain.html"]) {
    for (const tag of read(`src/${file}`).match(/<button\b[^>]*\bdata-voice-press\b[^>]*>/g) || []) {
      assert.doesNotMatch(tag, /id="[^"]*(approve|deny|delete|send|save|forget|pay|install|pair)/i, tag);
    }
  }
});

await check("the bar runs it and the other windows answer it", () => {
  const main = read("src/main.js");
  assert.match(main, /screenFromRoute\(state\.turnRoute\)/);
  assert.match(main, /screenFromRoute\(route\)/);
  for (const file of ["settings.html", "brain.html", "stories.html"]) {
    assert.match(read(`src/${file}`), /screen-target\.js/, file);
  }
  for (const cap of ["settings", "brain", "stories"]) {
    assert.match(read(`src-tauri/capabilities/${cap}.json`), /"screen-close"/, cap);
  }
});

if (fails.length) {
  console.log(`\n${fails.length} failed`);
  process.exit(1);
}
console.log("\nall passed");
