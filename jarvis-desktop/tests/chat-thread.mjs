/**
 * The second chat audit (2026-09-28; docs/studio-2026-09-28/chat-audit2-*.md),
 * on the desktop: the Atlas bar's thread and the Brain's History, run in the
 * real frontend over the fake bridge.
 *
 *   node tests/chat-thread.mjs      (needs Playwright, like the other UI tests)
 *
 * The owner's decisions: the scrollable thread hides under "Hide memory lists
 * and chat history"; a line says where Atlas reads from; the delete dialogs
 * say what stays. And the play-test fixes: the question shown above its
 * answer, the thread opening on its newest end, a chat that ended saying so
 * (and saying nothing was kept for a game), row-named buttons, a search that
 * keeps each row's kind and the "Show" filter, and the facts a chat taught on
 * the opened chat.
 */
import assert from "node:assert/strict";
import * as K from "./uikit.mjs";
import * as CH from "../src/chat-history.js";
import { chatFactsTaught, chatFactsTaughtHidden, whenLine,
  INFO_ARCHIVE, INFO_OUTSIDE, INFO_PIN, INFO_TAG_NONE } from "../src/history-view.js";
import { eraseAlsoChatNamedConfirm } from "../src/auto-learn.js";

const fails = [];
async function check(name, fn) {
  try {
    await fn();
    console.log(`ok    ${name}`);
  } catch (e) {
    fails.push(name);
    console.log(`FAIL  ${name}\n      ${e.message}`);
  }
}

/* -- the words and rules, no browser ------------------------------------- */

/** The owner's words in the "You:" line, without the "Read aloud" button
 *  that sits after them (read-mine.js). Checks the button is there. */
async function youWords(page) {
  assert.equal(await page.locator("#you-line .read-mine").count(), 1, "Read aloud is under the question");
  return page.locator("#you-line").evaluate((line) => {
    const copy = line.cloneNode(true);
    copy.querySelectorAll(".read-mine").forEach((n) => n.remove());
    return copy.textContent.trim();
  });
}

await check("where Atlas reads from: the pairs above the line", async () => {
  assert.equal(CH.pairsAboveReadLine(12, 7), 5);
  assert.equal(CH.pairsAboveReadLine(3, 3), 0, "all of it is read: no line");
  assert.equal(CH.pairsAboveReadLine(3, 9), 0);
  assert.equal(CH.pairsAboveReadLine(0, 0), 0);
  assert.equal(CH.pairsAboveReadLine(undefined, 4), 0);
  assert.equal(CH.THREAD_READS_FROM,
    "Atlas can re-read from here down. What is above stays on screen only.");
});

await check("Continue is refused while Live is on here, in the phone's words", async () => {
  assert.equal(CH.CONTINUE_LIVE, "Atlas Live is on here. End Live first, then continue the chat.");
  assert.match(await (await import("node:fs/promises")).readFile(new URL("../src/main.js", import.meta.url), "utf8"),
    /if \(!moved && liveOnHere\(\)\) \{[\s\S]{0,300}CONTINUE_LIVE/);
});

await check("the delete sentences say what stays, the same in every dialog", async () => {
  assert.equal(CH.DELETE_STAYS,
    "Facts Atlas learned stay. Copies in older backups stay until they age out.");
  assert.equal(CH.DELETE_STAYS_TICKED,
    "Facts you did not tick stay. Copies in older backups stay until they age out.");
  const named = eraseAlsoChatNamedConfirm({ title: "Dentist", kind: "chat" }, "Today 14:05", 3);
  assert.match(named, /3 other facts Atlas learned in that chat stay\. Copies in older backups stay until they age out\./);
  const one = eraseAlsoChatNamedConfirm({ title: "Dentist", kind: "chat" }, "Today 14:05", 1);
  assert.match(one, /1 other fact Atlas learned in that chat stays\./);
  const none = eraseAlsoChatNamedConfirm({ title: "Dentist", kind: "chat" }, "Today 14:05");
  assert.ok(none.includes(CH.DELETE_STAYS), "no count: the general sentence");
  const sup = eraseAlsoChatNamedConfirm({ title: "Refund", kind: "support" }, "Today 14:05", 0);
  assert.match(sup, /customer-support chat/);
  assert.ok(named.endsWith("OK: delete that chat too.\nCancel: keep the chat."));
});

await check("what a chat taught, read only", async () => {
  assert.equal(chatFactsTaught(0), "Atlas is not using any fact it learned from this chat.");
  assert.equal(chatFactsTaught(1), "Atlas learned 1 fact from this chat, and still uses it:");
  assert.equal(chatFactsTaught(3), "Atlas learned 3 facts from this chat, and still uses them:");
  assert.match(chatFactsTaughtHidden(2), /hidden, so they are not shown here\./);
});

/* -- the real frontend ---------------------------------------------------- */

const { base, close } = await K.serve();
const browser = await K.launch();
const route = (r) => "\u001fjarvis-route:" + JSON.stringify(r);
const NOW = Math.floor(Date.now() / 1000);

async function bar(extra = {}) {
  const page = await K.open(browser, base, "index.html", { chatReplies: [], ...extra },
    { width: 760, height: 900 });
  // "Loaded", not "250ms later": the page boots by reading the link state, so
  // that call is the proof it is up (see `until` in uikit.mjs).
  await K.until(page, "the bar to finish loading",
    async () => page.evaluate(
      () => (window.__calls || []).some((c) => c[0] === "get_link_state")));
  return page;
}

/**
 * Asks a question and waits until THAT turn really happened.
 *
 * A question typed into a page that is still finishing the previous answer is
 * DROPPED: `main.js`'s `send()` refuses while `state.inFlight || state.abort`.
 * A fixed sleep cannot tell "not sent yet" from "never will be", so the suite
 * reported the wrong thing entirely - "the crisis pair was re-sent to the
 * model", when in truth the third question had never been sent at all (CI,
 * 2026-10-08; it passed locally on a fast machine and failed on a loaded
 * runner).
 *
 * It happened AGAIN on 2026-10-11 (#308, CI run 38206724001): with a
 * one-second budget the loop ran out while the page was still busy, and the
 * settle wait after it threw that same wrong sentence. That is why the loop
 * below now polls the SAME observable - K.turnsSent, the thing that tells
 * "not sent yet" from "never will be" - for about five seconds instead of
 * one, and why the fixed 250 ms sleep further down is gone.
 *
 * So it waits for what is actually observable: the turn count rising (proof
 * the question went) and, when the scenario says what the answer should say,
 * that text on screen (proof the turn finished - which is also what makes the
 * NEXT question acceptable).
 *
 * The retry cannot double-send: once the page has taken a question it is busy,
 * and a second press is refused by the very latch this guards against.
 */
async function ask(page, text, expected) {
  const before = await K.turnsSent(page);
  // 200 tries x 25 ms: the observable is polled, never assumed, and the
  // budget has to outlast a loaded runner's busy window (see the docstring).
  for (let tries = 0; tries < 200; tries++) {
    await page.fill("#prompt", text);
    await page.keyboard.press("Enter");
    if ((await K.turnsSent(page)) > before) break;
    await page.waitForTimeout(25);
  }
  await K.until(page, `"${text}" to reach the model`,
    async () => (await K.turnsSent(page)) > before);
  if (expected) {
    await K.until(page, `the answer to "${text}"`,
      async () => (await page.locator("#answer").innerText()).includes(expected));
  } else {
    await K.until(page, `the answer to "${text}" to appear`,
      async () => ((await page.locator("#answer").innerText()) || "").trim().length > 0);
  }
}

await check("the bar: the question is shown above its answer, and the thread opens on its newest end", async () => {
  // Two more questions than the window holds (CH.MAX_EXCHANGES, 60 since the
  // window grew on 2026-12-13): the one past the ceiling trims the window to
  // CH.KEEP_EXCHANGES, and the next adds one, so KEEP + 1 are re-sent and the
  // rest sit above the line. Derived from the module, so the numbers move with it.
  const N = CH.MAX_EXCHANGES + 2;
  const resent = CH.KEEP_EXCHANGES + 1;
  const replies = Array.from({ length: N }, (_, i) => `Answer ${i + 1}.`);
  const page = await bar({ chatReplies: replies });
  for (let i = 1; i <= N; i++) await ask(page, `Question ${i}?`, `Answer ${i}.`);
  const you = await youWords(page);
  const summary = await page.locator("#previous-answer-summary").innerText();
  await page.locator("#previous-answer-summary").click();
  // Wait on the element the assertions below actually read, not on a clock.
  await page.locator(".thread-reads-from").first().waitFor();
  const line = await page.locator(".thread-reads-from").allInnerTexts();
  const above = await page.locator(".thread-reads-from").evaluate(
    (n) => [...n.parentElement.children].slice(0, [...n.parentElement.children].indexOf(n))
      .filter((c) => c.classList.contains("thread-turn")).length);
  const scroll = await page.locator("#previous-answer-body").evaluate(
    (n) => ({ atEnd: n.scrollTop + n.clientHeight >= n.scrollHeight - 4, scrolls: n.scrollHeight > n.clientHeight }));
  const role = await page.locator("#previous-answer-body").getAttribute("role");
  const label = await page.locator("#previous-answer-body").getAttribute("aria-label");
  const tab = await page.locator("#previous-answer-body").getAttribute("tabindex");
  await page.close();
  assert.equal(you, `You: Question ${N}?`);
  assert.equal(summary, `Earlier in this chat · ${N - 1} questions`);
  assert.deepEqual(line, [CH.THREAD_READS_FROM]);
  assert.equal(above, N - resent,
    `the line is drawn where the model's window starts (${N} in the thread, ${resent} re-sent)`);
  assert.equal(scroll.scrolls, true, "the test thread is too short to scroll");
  assert.equal(scroll.atEnd, true, "the thread opened on its OLDEST end");
  assert.equal(role, "region");
  assert.equal(label, "Earlier in this chat");
  assert.equal(tab, "0", "a scrolling region the keyboard cannot reach");
});

await check("the bar: a crisis question and its answer never join the thread or the model's history", async () => {
  const HELP = "I'm really sorry you're going through this. In the US, call or text **988**.";
  const page = await bar({ chatReplies: ["Tuesday at 3.", [route({ wellbeing: "crisis" }), HELP], "Fine, thanks."] });
  await ask(page, "when is the dentist?", "Tuesday at 3.");
  await ask(page, "I want to hurt myself", "988");
  // The help answer shows once, on screen, as the current answer.
  const shown = await page.locator("#answer").innerText();
  const panel = await page.locator("#answer").evaluate((n) => n.classList.contains("wellbeing-crisis"));
  const foldedNow = await page.locator("#previous-answer-body").textContent();
  await ask(page, "how are you?", "Fine, thanks.");
  const thread = await page.locator("#previous-answer-body").textContent();
  const summary = await page.locator("#previous-answer-summary").innerText();
  const answerNow = await page.locator("#answer").innerText();
  const sent = await page.evaluate(() => (window.__calls || []).filter((c) => c[0] === "stream_chat").map((c) => c[1]));
  await page.close();
  assert.match(shown, /988/);
  assert.equal(panel, true, "the help answer is not drawn as the calm panel");
  assert.doesNotMatch(foldedNow, /hurt myself|988/, "the crisis pair was in the thread while it was on screen");
  assert.match(thread, /when is the dentist\?/);
  assert.doesNotMatch(thread, /hurt myself|988|sorry you're going through/, "the crisis pair stayed in the thread");
  assert.equal(summary, "Earlier in this chat · 1 question");
  assert.doesNotMatch(answerNow, /988/, "the help answer stayed on screen after the next question");
  // Only what goes to the model: the call also carries a random conversation
  // id, which now and then contains "988".
  const third = JSON.stringify(sent.at(-1).messages);
  assert.ok(!third.includes("hurt myself") && !third.includes("988"), "the crisis pair was re-sent to the model");
  assert.ok(third.includes("when is the dentist?"), "an ordinary earlier question is still re-sent");
});

await check("the bar: no thread under Hide memory lists, until Show; the answer on screen stays", async () => {
  const hidden = await bar({ chatReplies: ["One.", "Two."], security: { hidden: true } });
  await ask(hidden, "First?", "One.");
  await ask(hidden, "Second?", "Two.");
  const folded = await hidden.locator("#previous-answer").isHidden();
  const youHidden = await youWords(hidden);
  const answer = await hidden.locator("#answer").innerText();
  await hidden.close();
  const shown = await bar({ chatReplies: ["One.", "Two."], security: { hidden: true, revealed: true } });
  await ask(shown, "First?", "One.");
  await ask(shown, "Second?", "Two.");
  const visible = await shown.locator("#previous-answer").isVisible();
  await shown.close();
  assert.equal(folded, true, "the thread of earlier answers was drawn while the lists are hidden");
  assert.equal(youHidden, "You: Second?", "the question being answered is not chat history");
  assert.match(answer, /Two\./);
  assert.equal(visible, true, "shown lists: the thread comes back");
});

await check("the bar: ending a chat still says where it went, and a game says nothing was kept", async () => {
  // The visible "where the chat went" span lived in the primer, which the
  // owner removed on 2026-10-27 (and it was only on screen if that panel had
  // been opened). The WORDS are still spoken through the bar's one announcer,
  // on the paths that end a chat - Esc and New conversation - so that is what
  // this pins now.
  const spoken = (page) => page.evaluate(() =>
    [...document.querySelectorAll('[aria-live="polite"]')].map((n) => n.textContent).join(" ").trim());
  const page = await bar({ chatReplies: ["Tuesday at 3."] });
  await ask(page, "when is the dentist?", "Tuesday at 3.");
  await page.locator("#new-conversation").click();
  await page.waitForTimeout(300);
  const gone = await page.evaluate(() => document.querySelector("#chat-ended-note"));
  const youGone = await page.locator("#you-line").isHidden();
  const said = await spoken(page);
  await page.close();
  assert.equal(gone, null, "the primer's #chat-ended-note is back - it left with the primer");
  assert.ok(/New conversation|next question starts fresh/i.test(said),
    `New conversation ended a kept chat without a word: "${said}"`);
  assert.equal(youGone, true);

  const game = await bar({ chatReplies: [[route({ temporary: true, lane: "qwen3:8b", where: "local" }),
    "The dragon roars."]] });
  await ask(game, "let's play a text adventure", "The dragon roars.");
  const strip = await game.locator("#temporary-strip").innerText();
  const state = await game.locator("#temporary-strip").getAttribute("data-state");
  await game.keyboard.press("Escape");
  await game.waitForTimeout(300);
  const ended = await spoken(game);
  const stripGone = await game.locator("#temporary-strip").isHidden();
  await game.close();
  assert.match(strip, /^Incognito/);
  assert.match(strip, /looks like a game/);
  assert.equal(state, "game");
  assert.match(ended, new RegExp(CH.ENDED_TEMPORARY.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")),
    `a game ending said the wrong thing, or nothing: "${ended}"`);
  assert.equal(stripGone, true);
});

await check("the bar: coming back to it grows it to its content again", async () => {
  const page = await bar({ chatReplies: ["Tuesday at 3."] });
  await ask(page, "when is the dentist?", "Tuesday at 3.");
  const before = await page.evaluate(() => (window.__calls || [])
    .filter((c) => c[0] === "resize_quickbar").map((c) => c[1].height));
  await page.evaluate(() => window.__emit("focus-input", {}));
  await page.waitForTimeout(300);
  const after = await page.evaluate(() => (window.__calls || [])
    .filter((c) => c[0] === "resize_quickbar").map((c) => c[1].height));
  await page.close();
  assert.ok(after.length > before.length, "Rust sets the bar short when it is shown, and nothing grew it back");
  assert.ok(after.at(-1) > 100, `the height sent was ${after.at(-1)}`);
});

/* -- the Brain's History --------------------------------------------------- */

const LIST = [
  { id: "conv-live-0001", title: "Planning the weekend", started: NOW - 7200, updated: NOW - 6480, turns: 8,
    device: "desktop", has_voice: true, tainted: false, kind: "live" },
  { id: "conv-supp-0001", title: "Groupon refund", started: NOW - 9000, updated: NOW - 8800, turns: 12,
    device: "desktop", has_voice: false, tainted: true, kind: "support" },
  { id: "conv-chat-0001", title: "Dentist on Tuesday", started: NOW - 9600, updated: NOW - 9500, turns: 2,
    device: "phone", has_voice: false, tainted: false, kind: "chat" },
];
const TRANSCRIPTS = {
  "conv-live-0001": { id: "conv-live-0001", title: "Planning the weekend", kind: "live", tainted: false,
    turns: [{ role: "user", text: "the dentist called about the weekend", at: NOW - 7000, provenance: "voice" },
      { role: "assistant", text: "Noted.", at: NOW - 6990 }] },
  "conv-supp-0001": { id: "conv-supp-0001", title: "Groupon refund", kind: "support", tainted: true,
    continuable: false, continue_why: "A customer-support record can't be continued.",
    turns: [{ role: "support", text: "We can refund the dentist voucher", provenance: "support_company",
      read_outside: true, at: NOW - 8900 }] },
  "conv-chat-0001": { id: "conv-chat-0001", title: "Dentist on Tuesday", kind: "chat", tainted: true,
    turns: [{ role: "user", text: "when is the dentist?", at: NOW - 9550, provenance: "typed", read_outside: true },
      { role: "assistant", text: "Tuesday at 3.", at: NOW - 9540 }] },
};

async function historyTab(history = {}, extra = {}) {
  const page = await K.open(browser, base, "brain.html", { history, ...extra },
    { width: 1000, height: 900 });
  await page.locator("#tab-history").click();
  await page.waitForTimeout(300);
  return page;
}

await check("History: every row's info, Open, Archive and Delete name their chat", async () => {
  // Archive joined the row on 2026-10-29 ("make sure i can archive and delete
  // chats (with a confirm step)"), so it names its chat like the other two:
  // "Archive" ten times over says nothing about which chat it puts away. The
  // small "i" ("About <title>") joined them on 2026-11-15 and names its chat
  // the same way; it is drawn first, so the three actions keep their order.
  const page = await historyTab({ conversations: LIST, transcripts: TRANSCRIPTS });
  const names = await page.locator("#history-list .row-item button").evaluateAll(
    (bs) => bs.map((b) => b.getAttribute("aria-label")));
  await page.close();
  assert.deepEqual(names, [
    "About Planning the weekend", "Open Planning the weekend",
    "Archive Planning the weekend", "Delete Planning the weekend",
    "About Groupon refund", "Open Groupon refund",
    "Archive Groupon refund", "Delete Groupon refund",
    "About Dentist on Tuesday", "Open Dentist on Tuesday",
    "Archive Dentist on Tuesday", "Delete Dentist on Tuesday"]);
});

await check("History: the small i opens one compact card, and Escape or a click outside leaves it", async () => {
  // The owner, 2026-11-15: "does chat history ... have an info menu that i can
  // click show (or a symbol or something) on each conversation ... without
  // this being overwhelming". The row's own "i" opens the card the words of
  // which are pinned line by line in tests/chat-info.mjs; what is proved HERE
  // is the part that only a page can: the button opens it, it says that row's
  // facts and no line it does not carry, and it can never trap the owner -
  // Escape and a click outside both close it, as Close does.
  const page = await historyTab({ conversations: LIST, transcripts: TRANSCRIPTS });
  const row = page.locator("#history-list .row-item").first();
  const dialog = page.locator("dialog.topics-dialog");
  const open = () => row.getByRole("button", { name: "About Planning the weekend" }).click();

  await open();
  await dialog.waitFor();
  assert.equal(await dialog.locator(".topics-dialog-title").innerText(),
    "About this conversation");
  const lines = await dialog.locator(".history-info-lines li").allInnerTexts();
  assert.deepEqual(lines.slice(0, 5), [
    "Had in the Atlas bar on this PC.",
    `Started: ${whenLine(NOW - 7200)}`,
    `Last used: ${whenLine(NOW - 6480)}`,
    "8 messages",
    "Some of it was said aloud.",
  ]);
  // This chat read no outside text, is not pinned and is not archived: none of
  // those lines may appear. At most one line may speak about filing, and the
  // mock's tag list decides which of the two it is.
  for (const absent of [INFO_OUTSIDE, INFO_PIN, INFO_ARCHIVE]) {
    assert.ok(!lines.includes(absent), `the card grew a line the row does not carry: ${absent}`);
  }
  assert.ok(lines.filter((l) => l.startsWith("Filed under: ") || l === INFO_TAG_NONE).length <= 1,
    "more than one line about filing");
  assert.deepEqual(await dialog.locator(".topics-dialog-foot button").allInnerTexts(),
    ["Close"], "the card offers one way out, and it is Close");

  // Escape closes it, and the page is usable again (no modal left behind).
  await page.keyboard.press("Escape");
  await K.until(page, "Escape to close the card", async () => (await dialog.count()) === 0);
  assert.equal(await page.locator("#history-list .row-item").count(), 3,
    "closing the card changed the list");

  // And a click outside closes it too: the card never traps the owner.
  await open();
  await dialog.waitFor();
  await page.mouse.click(4, 4);
  await K.until(page, "a click outside to close the card", async () => (await dialog.count()) === 0);
  await page.close();
});

await check("History: a search keeps each row's kind, and combines with Show", async () => {
  const page = await historyTab({ conversations: LIST, transcripts: TRANSCRIPTS });
  await page.fill("#history-filter", "dentist");
  await page.waitForTimeout(700);
  const all = await page.locator("#history-list .row-item").allInnerTexts();
  const kinds = await page.evaluate(() => window.__history.searchKinds);
  await page.locator("#history-kind").selectOption("live");
  await page.waitForTimeout(900);
  const live = await page.locator("#history-list .row-item").allInnerTexts();
  const kinds2 = await page.evaluate(() => window.__history.searchKinds);
  await page.close();
  assert.equal(all.length, 3, "three kinds all mention the dentist");
  assert.ok(all.some((t) => /Support chat/.test(t)), "a search result lost its kind tag");
  assert.ok(all.some((t) => /Live · /.test(t)), "a Live result lost its length");
  assert.equal(kinds.at(0), null, "no kind chosen: none asked for");
  assert.equal(kinds2.at(-1), "live", "Show did not reach the search");
  assert.equal(live.length, 1);
  assert.match(live[0], /Planning the weekend/);
});

await check("History: deleting a support chat from a search result still asks its own question", async () => {
  const page = await historyTab({ conversations: LIST, transcripts: TRANSCRIPTS });
  await page.fill("#history-filter", "voucher");
  await page.waitForTimeout(700);
  const asked = [];
  page.on("dialog", (d) => { asked.push(d.message()); d.dismiss(); });
  await page.locator("#history-list .row-item", { hasText: "Groupon" })
    .getByRole("button", { name: "Delete" }).click();
  await page.waitForTimeout(300);
  const deleted = await page.evaluate(() => window.__history.deleted);
  await page.close();
  assert.equal(asked.length, 1);
  assert.match(asked[0], /customer-support chat/);
  assert.deepEqual(deleted, [], "a support record was deleted without asking");
});

await check("History: an opened chat says what it taught, read only; a support record says nothing", async () => {
  const facts = { "conv-chat-0001": [
    { id: 41, text: "Owner's dentist is on Mill Road", created: NOW - 600, source: "auto" },
    { id: 42, text: "Owner sees the dentist on Tuesdays", created: NOW - 500, source: "auto" }] };
  const page = await historyTab({ conversations: LIST, transcripts: TRANSCRIPTS, chatFacts: facts });
  await page.getByRole("button", { name: "Open Dentist on Tuesday" }).click();
  await page.waitForTimeout(400);
  const taught = await page.locator(".history-facts-taught").innerText();
  const buttons = await page.locator(".history-facts-taught button").count();
  await page.getByRole("button", { name: "Close Dentist on Tuesday" }).click();
  await page.getByRole("button", { name: "Open Groupon refund" }).click();
  await page.waitForTimeout(400);
  const support = await page.locator(".history-facts-taught").count();
  await page.close();
  assert.match(taught, /Atlas learned 2 facts from this chat, and still uses them:/);
  assert.match(taught, /Owner's dentist is on Mill Road/);
  assert.equal(buttons, 0, "an opened chat's list is for reading, not for changing");
  assert.equal(support, 0);
  const none = await historyTab({ conversations: LIST, transcripts: TRANSCRIPTS, chatFacts: {} });
  await none.getByRole("button", { name: "Open Dentist on Tuesday" }).click();
  await none.waitForTimeout(400);
  const noneText = await none.locator(".history-facts-taught").innerText();
  await none.close();
  assert.equal(noneText, "Atlas is not using any fact it learned from this chat.");
});

await check("History: 'read outside text' marks the answer that read it, and a record says whose words", async () => {
  const page = await historyTab({ conversations: LIST, transcripts: TRANSCRIPTS });
  await page.getByRole("button", { name: "Open Dentist on Tuesday" }).click();
  await page.waitForTimeout(300);
  const turns = await page.locator("#history-transcript .history-turn").evaluateAll(
    (els) => els.map((e) => [e.dataset.role, e.querySelector(".history-mark-taint") !== null]));
  const chatNote = await page.locator("#history-transcript .history-taint-note").innerText();
  await page.getByRole("button", { name: "Close Dentist on Tuesday" }).click();
  await page.getByRole("button", { name: "Open Groupon refund" }).click();
  await page.waitForTimeout(300);
  const supportNote = await page.locator("#history-transcript .history-taint-note").innerText();
  await page.close();
  assert.deepEqual(turns, [["user", false], ["assistant", true]]);
  assert.match(chatNote, /a web page, a file, an email/);
  assert.match(supportNote, /company's words/);
  assert.doesNotMatch(supportNote, /web page/);
});

await browser.close();
close();
console.log(fails.length ? `\n${fails.length} failed: ${fails.join(", ")}` : "\nthe thread and History are as the second chat audit asked");
process.exit(fails.length ? 1 : 0);
