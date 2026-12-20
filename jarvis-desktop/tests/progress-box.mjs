// The floating progress box's words and its one click (2026-12-13 and
// 2026-12-18). The line under a title is never blank, a long run reads in
// hours, a job that has gone quiet shows the PC's "may be stuck" note, and -
// since 2026-12-18 - a turn item names the real task, says "from Android"
// when it came from the phone, and offers ONE button that opens that
// conversation through the same navigation command the HUD uses.
// Run: node tests/progress-box.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  line, span, fromWords, openable, openConversation, itemNodes,
} from "../src/progress-box.js";

const read = (p) => readFileSync(new URL(p, import.meta.url), "utf8");
const fails = [];
const check = (name, fn) => {
  try { fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};
const checkAsync = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

check("the line under a title is never blank, and a long run reads in hours", () => {
  assert.equal(line({ kind: "job", title: "Checking GitHub for news", seconds: 75 }), "1 min 15 s so far");
  assert.equal(line({ kind: "job", title: "A background job", seconds: null }), "Running now");
  assert.equal(line({}), "Running now");
  assert.equal(line({ step: 3, of: 12, seconds: 9 }), "3 of 12 · 9 s so far");
  assert.equal(span(59), "59 s");
  assert.equal(span(3725), "1 h 2 min");
  assert.equal(span(27 * 86400 + 3 * 3600), "27 days 3 h");
  assert.equal(span(86400), "1 day 0 h");
});

check("only a phone-sourced turn says \"from Android\", first on its line", () => {
  assert.equal(fromWords("phone"), "from Android");
  assert.equal(fromWords("PHONE"), "from Android");
  for (const other of ["desktop", "hud", "", null, undefined, "android", "elsewhere"]) {
    assert.equal(fromWords(other), "", `origin invented for ${JSON.stringify(other)}`);
  }
  assert.equal(line({ title: "GitHub: merging pull request #2191", seconds: 12, device: "phone" }),
    "from Android · 12 s so far");
  assert.equal(line({ title: "GitHub: merging pull request #2191", seconds: 12, device: "desktop" }),
    "12 s so far");
  // No time, no step: still says where it came from instead of only "Running now".
  assert.equal(line({ title: "GitHub: checking CI", device: "phone" }), "from Android");
});

check("only a real conversation id the PC sent is openable", () => {
  assert.equal(openable({ conversation_id: "conv-phone-00000001" }), true);
  for (const bad of [undefined, null, "", "short", "has space 12345", "conv/../../x",
    "x".repeat(65), 12345678]) {
    assert.equal(openable({ conversation_id: bad }), false, `accepted ${JSON.stringify(bad)}`);
  }
});

const asyncChecks = [];
asyncChecks.push(["a valid id invokes the ONE navigation command with exactly that id", async () => {
  const calls = [];
  const result = await openConversation("conv-phone-00000001", async (cmd, args) => {
    calls.push([cmd, args]);
  });
  assert.equal(result, "opened");
  assert.deepEqual(calls, [["open_conversation_window", { conversation: "conv-phone-00000001" }]]);
}]);

asyncChecks.push(["an invalid id never reaches the desktop, and a refused open reports failure", async () => {
  let called = 0;
  const invoke = async () => { called += 1; };
  assert.equal(await openConversation("bad id!", invoke), "invalid");
  assert.equal(await openConversation("", invoke), "invalid");
  assert.equal(called, 0);
  assert.equal(await openConversation("conv-phone-00000001", async () => { throw new Error("no"); }), "failed");
}]);

asyncChecks.push(["without the desktop app there is nothing to invoke", async () => {
  assert.equal(await openConversation("conv-phone-00000001"), "unavailable");
}]);

/* ── the item's DOM: a real button only when the PC named a conversation ─── */

function fakeDoc() {
  function el(tag) {
    return {
      tag, className: "", textContent: "", title: "", type: "", disabled: false,
      hidden: false, max: 0, value: 0, children: [], listeners: {},
      append(...kids) { this.children.push(...kids); },
      addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); },
    };
  }
  return { createElement: el, getElementById: () => null };
}

asyncChecks.push(["a clickable item carries a real <button>; a plain one carries none", async () => {
  const doc = fakeDoc();
  const [clickable] = itemNodes([{
    kind: "answer", title: "GitHub: merging pull request #2191", seconds: 12,
    device: "phone", conversation_id: "conv-phone-00000001",
  }], doc);
  const head = clickable.children[0];
  const button = head.children.find((n) => n.tag === "button");
  assert.ok(button, "no button on a turn the PC placed in a conversation");
  assert.equal(button.type, "button");
  assert.equal(button.textContent, "Open conversation");
  assert.equal(clickable.children[1].textContent, "from Android · 12 s so far");
  assert.equal(clickable.children[1].className, "line");

  const [plain] = itemNodes([{ kind: "job", title: "Checking GitHub for news", seconds: 75 }], doc);
  assert.equal(plain.children[0].children.filter((n) => n.tag === "button").length, 0,
    "a job with no conversation offered Open conversation");
}]);

asyncChecks.push(["without the desktop app, a click says so plainly and leaves the button usable", async () => {
  const doc = fakeDoc();
  const [li] = itemNodes([{
    kind: "answer", title: "GitHub: merging pull request #2191",
    conversation_id: "conv-phone-00000001", device: "phone",
  }], doc);
  const button = li.children[0].children.find((n) => n.tag === "button");
  const note = { textContent: "", hidden: true };
  const keep = globalThis.document;
  globalThis.document = { getElementById: (id) => (id === "say" ? note : null) };
  try {
    await button.listeners.click[0]({ preventDefault() {}, stopPropagation() {} });
    assert.equal(button.disabled, false, "the button stayed disabled after a failed open");
    assert.match(note.textContent, /needs the Atlas desktop app/i);
    assert.equal(note.hidden, false);
  } finally {
    if (keep === undefined) delete globalThis.document;
    else globalThis.document = keep;
  }
}]);

/* ── the box's promises in its own source ────────────────────────────────── */

check("the note is drawn, and only a stuck one in the warning colour", () => {
  const js = read("../src/progress-box.js");
  assert.match(js, /item\.note/);
  assert.match(js, /item\.stuck \? "line stuck" : "line"/);
  assert.match(read("../src/progress-box.css"), /\.stuck \{ color: var\(--warn\); \}/);
});

check("the box reads the theme and opens a conversation - nothing else, no fetch", () => {
  const js = read("../src/progress-box.js");
  const invokes = [...js.matchAll(/TAURI\.core\.invoke\("([^"]+)"/g)].map((m) => m[1]);
  assert.deepEqual(invokes.sort(), ["get_theme", "open_conversation_window"],
    `the box invokes something unexpected: ${JSON.stringify(invokes)}`);
  assert.doesNotMatch(js, /(^|[^.\w])fetch\s*\(/m, "the box fetches something itself");
  assert.doesNotMatch(js, /open_jarvis_area|new_chat_window/, "the box holds a broader navigation command");
});

check("the box's capability is ONLY the one narrow conversation door", () => {
  const cap = JSON.parse(read("../src-tauri/capabilities/progress-box.json"));
  assert.ok(cap.permissions.includes("progress-box-open"),
    "progress-box.json does not grant progress-box-open");
  assert.ok(!cap.permissions.includes("hud-nav"), "the progress box was given the whole hud-nav set");
  const toml = read("../src-tauri/permissions/surfaces.toml");
  const at = toml.indexOf('identifier = "progress-box-open"');
  assert.ok(at > 0, "surfaces.toml has no progress-box-open set");
  const rest = toml.slice(at);
  const end = rest.indexOf("[[set]]", 1);
  const body = end > 0 ? rest.slice(0, end) : rest;
  const perms = [...body.matchAll(/"(allow-[a-z0-9-]+)"/g)].map((m) => m[1]);
  assert.deepEqual(perms, ["allow-open-conversation-window"],
    `progress-box-open holds more than one door: ${JSON.stringify(perms)}`);
});

check("the markup has the one status line under the list, and no inline scripts", () => {
  const html = read("../src/progress-box.html");
  assert.match(html, /<p id="say" class="line say" role="status" hidden><\/p>/);
  assert.match(html, /id="list"/);
  assert.doesNotMatch(html, /<script(?![^>]*\bsrc=)/, "progress-box.html gained an inline script");
});

for (const [name, fn] of [...asyncChecks]) await checkAsync(name, fn);

console.log(fails.length
  ? `\n${fails.length} failed: ${fails.join(", ")}`
  : "\nprogress-box: the real task, its origin, and one click back to the conversation");
process.exit(fails.length ? 1 : 0);
