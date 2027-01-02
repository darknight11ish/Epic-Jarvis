/**
 * "Delete the chat and forget 2 facts" really forgets them (bug audit
 * 2026-12-31, desktop finding 3).
 *
 * The PC answers every delete with "waiting for your approval card". The Brain
 * stopped there and dropped the ticks, so the facts were never forgotten. Now
 * the ticked ids go WITH the delete and the PC does both on the one yes
 * (backend/test_self_portrait.py holds that half); this window follows the
 * card and says what happened.
 *
 *   node tests/chat-delete-facts.mjs
 *
 * Pure Node: brain.js's own finishDelete() and followDelete() against a
 * stand-in PC that answers as the real route does.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as CH from "../src/chat-history.js";
import * as HV from "../src/history-view.js";

const BRAIN = readFileSync(new URL("../src/brain.js", import.meta.url), "utf8").replace(/\r\n/g, "\n");
const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};
const fn = (name) => {
  const a = BRAIN.indexOf(`async function ${name}(`);
  return a < 0 ? "" : BRAIN.slice(a, BRAIN.indexOf("\n}\n", a) + 2);
};
const CODE = `${fn("followDelete")}\n${fn("finishDelete")}\nreturn finishDelete;`;
const CHAT = { id: "conv-0001", title: "Dentist" };

/** `card`: what the owner does with the card, after `after` looks at it. */
function world({ card = "approve", after = 2, old = false } = {}) {
  const calls = [], toasts = [], gone = [];
  let looks = 0, asked = null;
  const chats = { rows: [{ id: CHAT.id }, { id: "conv-0002" }], search: {}, deleting: {}, openId: CHAT.id, open: {} };
  const autoL = { rows: [{ id: 41 }, { id: 42 }] };
  async function invoke(cmd, args) {
    calls.push([cmd, args]);
    if (cmd === "brain_history_delete") {
      asked = args;
      return card === "already gone" ? { ok: true, gone: true } : { ok: true, waiting: true, id: args.id };
    }
    if (cmd === "chat_delete_state") {
      if (old) return { available: false };
      looks += 1;
      if (looks <= after) return { deleted: false, waiting: true, forgot: 0, not_forgot: 0 };
      const yes = card === "approve";
      return { deleted: yes, waiting: false, forgot: yes ? (asked.forget || []).length : 0, not_forgot: 0 };
    }
    return { ok: true };
  }
  const env = {
    ...HV, invoke, chats, autoL, toast: (t) => toasts.push(t), paintHistory() {}, refreshMemory() {},
    loadHistory: async () => {}, errorText: String, tellChatsGone: (ids) => gone.push(...ids),
    watchDelete: (read) => CH.watchDelete(read, { wait: () => new Promise((r) => setTimeout(r, 1)) }),
    setTimeout: () => 0,
  };
  const finishDelete = new Function(...Object.keys(env), CODE)(...Object.values(env));
  const names = () => calls.map((c) => c[0]);
  return { calls, names, toasts, gone, chats, autoL, finishDelete, settle: () => new Promise((r) => setTimeout(r, 60)) };
}

await check("the ticked facts go to the PC with the delete, and nowhere before the card", async () => {
  const w = world();
  await w.finishDelete(CHAT, [42]);
  assert.deepEqual(w.calls[0], ["brain_history_delete", { id: "conv-0001", forget: [42] }]);
  assert.ok(!w.names().includes("brain_memory_forget"), "a fact was forgotten before the card was answered");
  assert.equal(w.toasts.length, 1);
  assert.match(w.toasts[0], /The fact you ticked will be forgotten with it, and not before/);
  assert.deepEqual(w.gone, [], "the windows were told before the chat was gone");
  assert.equal(w.chats.rows.length, 2, "the row left before the chat was gone");
});

await check("approved: said how many were forgotten, and every window is told the chat is gone", async () => {
  const w = world();
  await w.finishDelete(CHAT, [42]);
  await w.settle();
  assert.equal(w.toasts.at(-1), "Deleted from this PC. Forgot 1 fact.");
  assert.deepEqual(w.gone, ["conv-0001"]);
  assert.deepEqual(w.chats.rows.map((r) => r.id), ["conv-0002"]);
  assert.equal(w.chats.openId, null);
  assert.deepEqual(w.autoL.rows.map((r) => r.id), [41]);
  assert.ok(!w.names().includes("brain_memory_forget"), "the PC forgets it; a second Forget is not sent");
});

await check("denied: nothing deleted, nothing forgotten, nobody told, and it is said", async () => {
  const w = world({ card: "deny" });
  await w.finishDelete(CHAT, [41, 42]);
  await w.settle();
  assert.equal(w.toasts.at(-1), HV.DELETE_NOT_DONE);
  assert.deepEqual(w.gone, []);
  assert.equal(w.chats.rows.length, 2);
  assert.equal(w.autoL.rows.length, 2);
  assert.ok(!w.names().includes("brain_memory_forget"));
});

await check("a chat that was already gone raises no card: each ticked fact is forgotten here", async () => {
  const w = world({ card: "already gone" });
  await w.finishDelete(CHAT, [41, 42]);
  assert.deepEqual(w.calls.filter((c) => c[0] === "brain_memory_forget").map((c) => c[1].id), [41, 42]);
  assert.deepEqual(w.gone, ["conv-0001"]);
});

await check("a PC that cannot say claims nothing", async () => {
  const w = world({ old: true });
  await w.finishDelete(CHAT, []);
  await w.settle();
  assert.deepEqual(w.gone, []);
  assert.equal(w.toasts.length, 1);
  assert.equal(w.toasts[0], HV.deleteWaitingWords());
});

await check("a read that fails is asked again, never taken for an answer", async () => {
  let n = 0;
  const got = await CH.watchDelete(async () => {
    n += 1;
    if (n < 3) throw new Error("the PC is busy");
    return { deleted: true, waiting: false, forgot: 2, not_forgot: 1 };
  }, { wait: async () => {} });
  assert.deepEqual(got, { known: true, deleted: true, waiting: false, forgot: 2, failed: 1 });
  assert.equal(await CH.watchDelete(async () => ({ deleted: false, waiting: true }), { wait: async () => {}, most: 5 }), null);
  for (const odd of [null, "x", {}, { deleted: "yes" }, { available: false }]) {
    assert.equal(CH.readDeleteState(odd).known, false);
    assert.equal(CH.readDeleteState(odd).deleted, false);
  }
});

await check("the words: the plain delete's are unchanged, and two facts read as two", async () => {
  assert.match(HV.deleteWaitingWords(), /no facts were forgotten yet/);
  assert.match(HV.deleteWaitingWords(2), /The 2 facts you ticked will be forgotten with it, and not before/);
});

if (fails.length) {
  console.log(`\n${fails.length} failed: ${fails.join(", ")}`);
  process.exit(1);
}
console.log("\ndelete a chat and forget its facts: all checks passed");
