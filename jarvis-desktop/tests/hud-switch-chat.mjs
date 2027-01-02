/**
 * An answer stays in the chat it belongs to (bug audit 2026-12-31, desktop
 * finding 2).
 *
 * In the main window, opening another chat, "New chat" or a project while
 * Atlas was still answering put the old answer into the new chat: it was
 * re-sent there with the next question, and drawn there too when no word of it
 * had arrived yet. Waiting messages followed into a project chat.
 *
 *   node tests/hud-switch-chat.mjs
 *
 * Pure Node: the page's own send(), waiting list, History host and project
 * picker are cut out of jarvis_hud.html and run against stand-ins. Not here:
 * the real window.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const PAGE = readFileSync(new URL("../src/jarvis_hud.html", import.meta.url), "utf8").replace(/\r\n/g, "\n");
const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};
function cut(from, to, keepEnd = true) {
  const a = PAGE.indexOf(from);
  const b = PAGE.indexOf(to, a);
  assert.ok(a > 0 && b > a, `the page no longer holds ${from}`);
  return PAGE.slice(a, keepEnd ? b + to.length : b);
}
const CODE = [
  cut("/*FQ-PURE-BEGIN*/", "/*FQ-PURE-END*/"),
  "const FQ = fqCreate(); let SEND_INFLIGHT = null, SEND_RESULT = null, STOP_ASKED = false, ATTACH = null, turnRoute = null, turnButtons = null;",
  cut("async function fqDrain(){", "async function sendOrQueue(){", false),
  cut("async function sendOrQueue(){", "\n}\n"),
  cut("async function send(){", "\n}\n"),
  PAGE.includes("function leaveAnswer(") ? cut("function leaveAnswer(", "\n}\n") : "",
  PAGE.includes("const CHAT_GONE_LINE") ? cut("const CHAT_GONE_LINE", ";\n") : "",
  cut("window.hudHistoryHost = {", "\n};\n"),
  `const resetProject = (function(){ ${cut("  function reset(){\n", "\n  }\n")} return reset; })();`,
  "return { host: window.hudHistoryHost, resetProject, sendOrQueue, FQ, stopAnswer, inflight: () => SEND_INFLIGHT };",
].join("\n");

const tick = (ms = 5) => new Promise((r) => setTimeout(r, ms));
const sse = (text) => `data: ${JSON.stringify({ choices: [{ delta: { content: text } }] })}\n\n`;
const DONE = "data: [DONE]\n\n";

/** The page, with an /api/chat whose answers the test hands over piece by piece. */
function world({ wasDeleted = null, reopen = null } = {}) {
  const log = [];            // what is drawn in the chat on screen
  const requests = [];       // every /api/chat body, with its stream
  const els = {};
  const el = (id) => (els[id] ||= {
    id, value: "", textContent: "", style: {}, dataset: {}, hidden: false, scrollTop: 0, scrollHeight: 0,
    classList: { toggle() {}, add() {}, remove() {} }, innerHTML: "",
  });
  Object.defineProperty(el("log"), "textContent", { set() { log.length = 0; }, get: () => "" });
  let n = 1;
  const S = {
    messages: [], dropped: 0, conversationId: "chat-A", inputTag: "typed", online: true, lane: "auto",
    project: null, state: "idle", stepData: [],
  };
  const env = {
    S, $: el, performance: { now: () => 0 },
    document: { getElementById: el, querySelectorAll: () => [], querySelector: () => null },
    window: { ...(wasDeleted ? { hudHistory: { wasDeleted } } : {}), ...(reopen ? { __jarvisArchivedContinue: "chat-A" } : {}) },
    answerMarkAsk: () => false, fqPaint() {}, renderLanes() {}, paintCloud() {}, traceFor: async () => null, attachRecall() {}, showTrace() {},
    reactor: { set(s) { S.state = s; } }, sampleReply: () => "sample",
    windowForPrompt: (m) => ({ window: m.slice() }), promptWindow: () => ({ window: S.messages.slice() }), attachClear() {},
    newConversationId: () => `new-${n++}`, projectChat: { leaveQuietly() {}, resetOffer() {} },
    formatAnswer() {}, offerSpeakButton() {}, followWaitingNote() {}, offerChoices() {}, offerAnswerButtons() {},
    offerCloud() {}, paintAnswerSteps() {}, loadChatTools: async () => {}, offerFollowUps() {}, apprEscape: String,
    addMessage(role, text) {
      const bubble = { role, textContent: text, parentElement: { dataset: {} }, appendChild() {} };
      log.push(bubble);
      return bubble;
    },
    jfetch(path, init) {
      if (reopen && path === "/api/history/archive") return reopen;
      assert.equal(path, "/api/chat", `an unexpected request: ${path}`);
      let push, close, fail;
      const stream = new ReadableStream({ start(c) {
        push = (t) => c.enqueue(new TextEncoder().encode(t)); close = () => c.close(); fail = (e) => c.error(e);
      } });
      const req = { body: JSON.parse(init.body), push, close, signal: init.signal };
      init.signal.addEventListener("abort", () => { const e = new Error("aborted"); e.name = "AbortError"; fail(e); });
      requests.push(req);
      const ready = req.held = {};
      const answer = { ok: true, body: stream, headers: { get: (h) => (h === "Content-Type" ? "text/event-stream" : null) } };
      return new Promise((resolve) => { ready.answer = () => resolve(answer); });
    },
  };
  // import("./face-tuning.js") has no page to load from here.
  const code = CODE.replace(/import\(/g, "fakeImport(");
  env.fakeImport = () => Promise.reject(new Error("not here"));
  const page = new Function(...Object.keys(env), code)(...Object.values(env));
  const type = (text) => { el("input").value = text; return page.sendOrQueue(); };
  const finish = async (req, text) => { req.held.answer(); await tick(); req.push(sse(text)); req.push(DONE); req.close(); await tick(); };
  return { ...page, box: () => el("input").value, S, log, requests, type, finish, words: () => S.messages.map((m) => m.content), shown: () => log.map((b) => b.textContent) };
}
const CHAT_B = { id: "chat-B", turns: [{ role: "user", text: "b-q" }, { role: "assistant", text: "b-a" }] };
const WAYS = {
  "opening another chat": { go: (w) => w.host.open(CHAT_B), before: ["b-q", "b-a"] },
  "New chat": { go: (w) => w.host.newChat(), before: [] },
  "choosing a project": { go: (w) => w.resetProject(), before: [] },
};

for (const [way, { go, before }] of Object.entries(WAYS)) {
  await check(`${way} before the first word: the old answer is neither kept nor drawn there`, async () => {
    const w = world();
    void w.type("a-q");
    await tick();
    go(w);
    await w.finish(w.requests[0], "ANSWER FOR A");
    assert.deepEqual(w.words(), before);
    assert.ok(!w.shown().includes("ANSWER FOR A"), `drawn in the new chat: ${w.shown()}`);
  });

  await check(`${way} half way through: the next question carries nothing of the old chat`, async () => {
    const w = world();
    void w.type("a-q");
    await tick();
    w.requests[0].held.answer();
    await tick();
    w.requests[0].push(sse("ANSWER "));
    await tick();
    go(w);
    void w.type("next");
    await tick();
    assert.equal(w.requests.length, 2, "the new chat had to wait for the old chat's answer");
    w.requests[0].push(sse("FOR A") + DONE);
    w.requests[0].close();
    await tick();
    assert.deepEqual(w.requests[1].body.messages.map((m) => m.content), [...before, "next"]);
    assert.equal(w.requests[1].body.conversation_id, w.S.conversationId);
    assert.equal(w.requests[1].signal.aborted, false, "the old answer ending cut the new one off");
    await w.finish(w.requests[1], "answer for the new chat");
    assert.deepEqual(w.words(), [...before, "next", "answer for the new chat"]);
  });

  await check(`${way}: the old answer is left to finish, so the PC keeps it in its own chat`, async () => {
    const w = world();
    void w.type("a-q");
    await tick();
    go(w);
    assert.equal(w.requests[0].signal.aborted, false, "the old answer was thrown away");
    assert.equal(w.requests[0].body.conversation_id, "chat-A");
  });

  await check(`${way}: messages waiting for the old chat are not sent into the new one`, async () => {
    const w = world();
    void w.type("a-q");
    await tick();
    await w.type("waiting for A");
    assert.equal(w.FQ.items.length, 1);
    go(w);
    await w.finish(w.requests[0], "ANSWER FOR A");
    await tick();
    assert.equal(w.FQ.items.length, 0);
    assert.equal(w.requests.length, 1, "the waiting message went into the new chat");
  });
}

await check("leaving before the question has even gone out: it still goes to its own chat", async () => {
  let go;
  const w = world({ reopen: new Promise((r) => { go = r; }) });
  void w.type("a-q");
  await tick();
  w.host.open(CHAT_B);
  go({ ok: true });
  await tick();
  assert.equal(w.requests[0].body.conversation_id, "chat-A");
  assert.deepEqual(w.requests[0].body.messages.map((m) => m.content), ["a-q"]);
});

await check("a failed old answer leaves the new chat's words and screen alone", async () => {
  const w = world();
  void w.type("same words");
  await tick();
  w.host.newChat();
  void w.type("same words");
  await tick();
  w.requests[0].held.answer();
  await tick();
  w.requests[0].close();            // no [DONE]: cut off
  await tick();
  assert.deepEqual(w.words(), ["same words"], "the new chat lost its question");
  assert.deepEqual(w.shown(), ["same words"], "an error about the old chat was drawn in the new one");
  assert.ok(w.inflight(), "the new chat's answer is no longer the running one");
});

await check("a message typed in the new chat while its answer runs waits, and goes there", async () => {
  const w = world();
  void w.type("a-q");
  await tick();
  w.host.open(CHAT_B);
  void w.type("one");
  await tick();
  await w.type("two");
  await w.finish(w.requests[0], "ANSWER FOR A");
  assert.equal(w.requests.length, 2, "the old answer ending let a waiting message jump in");
  assert.equal(w.requests[1].signal.aborted, false);
  await w.finish(w.requests[1], "1");
  await tick();
  assert.deepEqual(w.requests[2].body.messages.map((m) => m.content), ["b-q", "b-a", "one", "1", "two"]);
});

await check("leaving while the waiting list is being handed over stops that list only", async () => {
  const w = world();
  void w.type("a1");
  await tick();
  await w.type("a2");
  await w.type("a3");
  await w.finish(w.requests[0], "r1");
  await tick();
  assert.equal(w.requests.length, 2, "a2 went out");
  w.host.newChat();
  void w.type("b1");
  await tick();
  assert.equal(w.requests.length, 3, "the new chat waited for the old list");
  await w.type("b2");
  await w.finish(w.requests[1], "r2");
  assert.equal(w.requests.length, 3);
  await w.finish(w.requests[2], "rb1");
  await tick();
  assert.deepEqual(w.requests[3].body.messages.map((m) => m.content), ["b1", "rb1", "b2"]);
});

await check("a chat that was deleted is not carried on: the question starts a new one, and it says so", async () => {
  const asked = [];
  const w = world({ wasDeleted: async (id) => { asked.push(id); return id === "chat-A" && asked.length > 1; } });
  void w.type("q1");
  await tick();
  assert.deepEqual(asked, [], "an empty chat cannot have been deleted");
  await w.finish(w.requests[0], "a1");
  void w.type("q2");                 // the PC says: still there
  await tick();
  assert.equal(w.requests[1].body.conversation_id, "chat-A");
  await w.finish(w.requests[1], "a2");
  void w.type("q3");                 // ... and now it is not
  await tick();
  assert.deepEqual(w.requests[2].body.messages.map((m) => m.content), ["q3"], "the deleted chat's words were sent again");
  assert.notEqual(w.requests[2].body.conversation_id, "chat-A");
  assert.match(w.shown()[0], /^That chat was deleted, so this is a new conversation\./);
  assert.ok(w.inflight(), "Stop has nothing to stop");
  await w.finish(w.requests[2], "a3");
  assert.deepEqual(w.words(), ["q3", "a3"]);
});

await check("moving to another chat while the PC is being asked sends nothing, and gives the words back", async () => {
  let answer;
  const w = world({ wasDeleted: () => new Promise((r) => { answer = r; }) });
  w.S.messages.push({ role: "user", content: "old" }, { role: "assistant", content: "old answer" });
  void w.type("private to A");
  await tick();
  w.host.open(CHAT_B);
  answer(false);
  await tick();
  assert.equal(w.requests.length, 0);
  assert.equal(w.box(), "private to A");
  assert.deepEqual(w.words(), ["b-q", "b-a"]);
});

await check("staying in the chat is as before: kept, drawn, and waiting messages follow", async () => {
  const w = world();
  void w.type("q1");
  await tick();
  await w.type("q2");
  await w.finish(w.requests[0], "a1");
  await tick();
  await w.finish(w.requests[1], "a2");
  assert.deepEqual(w.words(), ["q1", "a1", "q2", "a2"]);
  assert.deepEqual(w.shown(), ["q1", "a1", "q2", "a2"]);
  assert.equal(w.inflight(), null);
});

await check("Stop still stops the answer on screen and holds the list", async () => {
  const w = world();
  void w.type("q1");
  await tick();
  w.requests[0].held.answer();
  await tick();
  await w.type("q2");
  w.stopAnswer();
  await tick();
  assert.equal(w.requests[0].signal.aborted, true);
  assert.equal(w.FQ.pause, "stopped");
  assert.deepEqual(w.words(), []);
});

// The Cloud button is one tap for one message (batch 2): it used to stay on,
// and every later message went out without being shown.
await check("the Cloud button covers the next message only", async () => {
  const w = world();
  w.S.lane = "jarvis-escalate";
  void w.type("first");
  await tick();
  await w.finish(w.requests[0], "from the cloud");
  await tick();
  void w.type("second");
  await tick();
  assert.equal(w.requests[0].body.auto, false, "the tapped message did not go to the cloud");
  assert.equal(w.requests[1].body.auto, true, "the next message went to the cloud with no tap");
  assert.equal(w.requests[1].body.lane, null);
});

// The process would otherwise wait two minutes for a watchdog of a turn a test left open.
console.log(fails.length ? `\n${fails.length} failed: ${fails.join(", ")}` : "\nan answer stays in its own chat: all checks passed");
process.exit(fails.length ? 1 : 0);
