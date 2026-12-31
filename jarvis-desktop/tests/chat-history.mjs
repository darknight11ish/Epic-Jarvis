/**
 * The conversation the quickbar sends with each question - src/chat-history.js.
 *
 * Needs no browser. The quickbar used to send the newest question alone, so
 * every follow-up started from nothing; these pin how the conversation is
 * kept inside the model's 16K window, and that the phone keeps it the same
 * way (jarvis-client/.../net/ChatHistory.kt), number for number.
 *
 *   node tests/chat-history.mjs
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import {
  MAX_EXCHANGES,
  MAX_CHARS,
  KEEP_EXCHANGES,
  KEEP_CHARS,
  CONVERSATION_ID,
  PROVENANCE,
  boxTagAfter,
  commitExchange,
  historyChars,
  historyMessages,
  newConversationId,
  sentProvenance,
  userMessage,
} from "../src/chat-history.js";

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

const build = (pairs) => pairs.reduce((w, [q, a]) => commitExchange(w, q, a), []);
const sized = (tag, chars) => [tag, "a".repeat(chars - tag.length)];
const numbered = (n) => Array.from({ length: n }, (_, i) => [`q${i + 1}`, `a${i + 1}`]);

check("a follow-up carries the earlier turns, oldest first, as user/assistant pairs", () => {
  const w = build([["when is the dentist?", "Tuesday at 3."], ["and the vet?", "Friday."]]);
  assert.deepEqual(historyMessages(w), [
    { role: "user", content: "when is the dentist?" },
    { role: "assistant", content: "Tuesday at 3." },
    { role: "user", content: "and the vet?" },
    { role: "assistant", content: "Friday." },
  ]);
});

check("nothing but role and content, and only user and assistant", () => {
  const msgs = historyMessages(build(numbered(3)));
  for (const m of msgs) {
    assert.deepEqual(Object.keys(m).sort(), ["content", "role"]);
    assert.ok(m.role === "user" || m.role === "assistant");
  }
});

/* ── Where the words came from (JARVIS-API.md section 18) ────────────────── */

check("each user turn's provenance is kept and sent again with it, turn after turn", () => {
  let w = commitExchange([], "what does this say?", "It is a receipt.", "pasted");
  w = commitExchange(w, "and the total?", "£12.40.", "typed");
  w = commitExchange(w, "remind me tomorrow", "Done.", "voice");
  const msgs = historyMessages(w);
  assert.deepEqual(msgs.filter((m) => m.role === "user").map((m) => m.provenance),
    ["pasted", "typed", "voice"]);
  // An assistant turn never carries one: the tag is about the owner's words.
  assert.ok(msgs.filter((m) => m.role === "assistant").every((m) => !("provenance" in m)));
  // Still there after the window trims: the tag travels with its own pair.
  let long = w;
  for (let i = 0; i < 12; i++) long = commitExchange(long, `q${i}`, "a", i % 2 ? "clipboard" : "typed");
  for (const ex of long) {
    const sent = historyMessages([ex])[0];
    assert.equal(sent.provenance, ex.provenance, `lost on ${ex.question}`);
  }
});

check("a tag the PC does not know is sent as none - unknown, never guessed", () => {
  const w = commitExchange([], "q", "a", "made-up");
  assert.deepEqual(historyMessages(w)[0], { role: "user", content: "q" });
  assert.deepEqual(userMessage("q", undefined), { role: "user", content: "q" });
  assert.deepEqual(userMessage("q", "shared"), { role: "user", content: "q", provenance: "shared" });
  assert.deepEqual(PROVENANCE,
    ["typed", "voice", "voice_unverified", "shared", "clipboard", "pasted", "picture_caption", "suggestion"]);
});

check("the clipboard prefill is tagged clipboard until the box is empty again, like pasted text", () => {
  let tag = boxTagAfter("typed", "clipboard", "a snippet");
  assert.equal(tag, "clipboard");
  tag = boxTagAfter(tag, "edit", "a snippet, edited");
  assert.equal(tag, "clipboard", "typing around a clipboard snippet made it the owner's own (R3)");
  tag = boxTagAfter(tag, "edit", "");
  assert.equal(tag, "typed", "an emptied box still carried the clipboard tag");
});

check("a paste or a drop tags the box pasted until it is empty again", () => {
  let tag = boxTagAfter("typed", "paste", "hello");
  assert.equal(tag, "pasted");
  tag = boxTagAfter(tag, "edit", "hello and more typing");
  assert.equal(tag, "pasted", "typing around pasted text made it the owner's own");
  tag = boxTagAfter(tag, "edit", "");
  assert.equal(tag, "typed", "an emptied box still carried the old tag");
  assert.equal(boxTagAfter("clipboard", "paste", "x"), "pasted");
  assert.equal(boxTagAfter("pasted", "clear"), "typed");
  // An edited voice transcript is the owner's typing now.
  assert.equal(boxTagAfter("voice", "edit", "fixed a word"), "typed");
});

check("words sent with a picture are its caption, unless pasted or from the clipboard", () => {
  assert.equal(sentProvenance("typed", true), "picture_caption");
  assert.equal(sentProvenance("voice", true), "picture_caption");
  assert.equal(sentProvenance("voice_unverified", true), "voice_unverified");
  assert.equal(sentProvenance("pasted", true), "pasted");
  assert.equal(sentProvenance("clipboard", true), "clipboard");
  assert.equal(sentProvenance("typed", false), "typed");
  assert.equal(sentProvenance("nonsense", false), null);
});

check("a conversation id is one the PC accepts, and a new one each time", () => {
  const a = newConversationId();
  const b = newConversationId();
  assert.match(a, CONVERSATION_ID);
  assert.notEqual(a, b);
  // Without randomUUID (an older WebView): 32 random hex characters.
  const fallback = newConversationId({
    getRandomValues: (arr) => { arr.fill(171); return arr; },
  });
  assert.equal(fallback, "ab".repeat(16));
  assert.match(fallback, CONVERSATION_ID);
});

check("a blank question or answer is not kept, and the window is never mutated", () => {
  const w = build([["q", "a"]]);
  const frozen = JSON.stringify(w);
  assert.equal(commitExchange(w, "  ", "answer"), w);
  assert.equal(commitExchange(w, "question", ""), w);
  assert.equal(commitExchange(w, "question", " \n "), w);
  commitExchange(w, "another", "one");
  assert.equal(JSON.stringify(w), frozen, "commitExchange changed the window it was given");
});

check("up to the limit, short turns are all kept", () => {
  const w = build(numbered(MAX_EXCHANGES));
  assert.equal(w.length, MAX_EXCHANGES);
  assert.equal(w[0].question, "q1");
});

check("one turn past the limit drops the oldest down to the lower mark, not just one", () => {
  const w = build(numbered(MAX_EXCHANGES + 1));
  assert.equal(w.length, KEEP_EXCHANGES);
  const first = MAX_EXCHANGES + 2 - KEEP_EXCHANGES;
  assert.deepEqual(
    w.map((e) => e.question),
    Array.from({ length: KEEP_EXCHANGES }, (_, i) => `q${first + i}`)
  );
});

check("the character limit trims too, down to the lower mark", () => {
  const each = MAX_CHARS / 6;
  const w6 = build(Array.from({ length: 6 }, (_, i) => sized(`q${i + 1}`, each)));
  assert.equal(w6.length, 6);
  assert.equal(historyChars(w6), MAX_CHARS);
  const w7 = commitExchange(w6, "q7", "a".repeat(each - 2));
  assert.deepEqual(w7.map((e) => e.question), ["q4", "q5", "q6", "q7"]);
  assert.ok(historyChars(w7) <= KEEP_CHARS);
});

check("after a trim the start stays put for several turns (prompt cache)", () => {
  let w = build(numbered(MAX_EXCHANGES + 1));
  const first = w[0];
  for (let i = 0; i < 4; i++) {
    w = commitExchange(w, `more${i}`, "ok");
    assert.equal(w[0], first, `turn ${i} moved the start`);
  }
  assert.equal(w.length, KEEP_EXCHANGES + 4);
});

check("one big answer is kept alone rather than lost, if it fits at all", () => {
  const w = build([sized("q1", 500), sized("q2", 500)]);
  const [q, a] = sized("big", MAX_CHARS - 500);
  assert.deepEqual(commitExchange(w, q, a).map((e) => e.question), ["big"]);
});

check("a turn too big to send at all leaves no history", () => {
  const [q, a] = sized("huge", MAX_CHARS + 1);
  assert.deepEqual(commitExchange(build([["q1", "a1"]]), q, a), []);
});

check("whatever is committed, neither limit is ever exceeded", () => {
  let w = [];
  const sizes = [10, 50000, 40, 90000, 1, 179999, 3000, 25000, 25000, 25000, 200000, 7];
  sizes.forEach((n, i) => {
    w = commitExchange(w, `q${i}`, "a".repeat(n));
    assert.ok(w.length <= MAX_EXCHANGES, `too many after ${i}`);
    assert.ok(historyChars(w) <= MAX_CHARS, `too long after ${i}`);
  });
});

check("the budget arithmetic in the header still adds up", () => {
  // The everyday lane's 196,608 tokens, minus answer 2,048, system and rules
  // 2,000, recalled facts 1,000, the full tool list 7,500 and the new question
  // 3,000. History at 3 chars/token must fit.
  const room = 196608 - 2048 - 2000 - 1000 - 7500 - 3000;
  assert.ok(MAX_CHARS / 3 <= room);
  // And today's (2026-12-13): the everyday lane's 196,608 window minus the
  // same answer, system, facts and question, and the full ~27,700-token tool
  // list. History still fits, with a great deal to spare.
  const roomNow = 196608 - 2048 - 250 - 400 - 27700 - 3000;
  assert.ok(MAX_CHARS / 3 <= roomNow);
  assert.ok(KEEP_CHARS < MAX_CHARS && KEEP_EXCHANGES < MAX_EXCHANGES);
});

check("the phone keeps the conversation by the same numbers", () => {
  const kt = readFileSync(
    fileURLToPath(
      new URL(
        "../../jarvis-client/app/src/main/java/com/jarvis/client/net/ChatHistory.kt",
        import.meta.url
      )
    ),
    "utf8"
  );
  const constant = (name) => {
    const m = kt.match(new RegExp(`const val ${name} = ([0-9_]+)`));
    assert.ok(m, `ChatHistory.kt has no ${name}`);
    return Number(m[1].replace(/_/g, ""));
  };
  assert.equal(constant("MAX_EXCHANGES"), MAX_EXCHANGES);
  assert.equal(constant("MAX_CHARS"), MAX_CHARS);
  assert.equal(constant("KEEP_EXCHANGES"), KEEP_EXCHANGES);
  assert.equal(constant("KEEP_CHARS"), KEEP_CHARS);
});

{
  // Live carrying a chat on (2026-12-25): the phone says the same line.
  const { liveCarriedLine, LIVE_START_NEW, LIVE_TEMPORARY_NOTE } = await import(
    "../src/chat-history.js"
  );
  assert.equal(liveCarriedLine("  plan the\n zib picnic "), 'Carrying on "plan the zib picnic" in Live.');
  assert.equal(liveCarriedLine(""), "Carrying on this chat in Live.");
  assert.equal(liveCarriedLine("z".repeat(80)), `Carrying on "${"z".repeat(59)}…" in Live.`);
  const kt = readFileSync(
    new URL("../../jarvis-client/app/src/main/java/com/jarvis/client/net/ChatHistory.kt", import.meta.url),
    "utf8",
  );
  for (const words of [LIVE_START_NEW, LIVE_TEMPORARY_NOTE, "Carrying on this chat in Live."]) {
    assert.ok(kt.includes(words), `the phone says: ${words}`);
  }
}

if (fails.length) {
  console.log(`\n${fails.length} failed`);
  process.exit(1);
}
console.log("\nthe conversation is kept to budget");
