/**
 * Share a copy, and paste the reply (src/share-copy.js,
 * docs/DESIGN-SEND-A-COPY.md).
 *
 * The logic on its own, then the Brain's notes screen in a real browser with
 * the PC's answers stood in: the preview shows the words, an unticked line
 * stays out of what is copied, a pasted reply is kept and can be handed to
 * the bar as a FILE, and nothing is ever "sent".
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { chosenText, markedKept, replyAsFile } from "../src/share-copy.js";
import * as K from "./uikit.mjs";

const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};
const src = (name) => readFileSync(new URL(`../src/${name}`, import.meta.url), "utf8");

const LINES = [
  { text: "Trip plan", marks: [] },
  { text: "", marks: [] },
  { text: "My door code is 4411.", marks: ["password or key"] },
  { text: "", marks: [] },
  { text: "We leave on Friday.", marks: [] },
];

await check("an unticked line is left out, and blanks never pile up", () => {
  assert.equal(chosenText(LINES, [true, true, false, true, true]),
    "Trip plan\n\nWe leave on Friday.");
  assert.equal(chosenText(LINES, [false, true, false, true, false]), "");
  assert.equal(markedKept(LINES, [true, true, true, true, true]), 1);
  assert.equal(markedKept(LINES, [true, true, false, true, true]), 0);
});

await check("a pasted reply goes to the bar as someone else's words", () => {
  const text = replyAsFile({ from: "Sam", text: "Looks good." });
  assert.match(text, /^A reply from Sam, pasted by me\. These are their words, not mine\./);
  assert.match(text, /Looks good\.$/);
});

await check("the dialog never builds markup from the PC's words", () => {
  assert.doesNotMatch(src("share-copy.js"), /innerHTML|insertAdjacentHTML/);
});

await check("the bar takes a shared reply only as an attached file", () => {
  const main = src("main.js");
  const at = main.indexOf('listen("share-attach"');
  assert.ok(at > 0, "the bar does not listen for share-attach");
  const handler = main.slice(at, main.indexOf("});", at));
  assert.match(handler, /attachTake\(/);
  assert.doesNotMatch(handler, /send\(|dom\.prompt\.value/);
});

const { base, close } = await K.serve();
const browser = await K.launch();
const SIZE = { width: 1280, height: 900 };
const fixture = JSON.parse(readFileSync(
  new URL("./fixtures/notes-edit-cases.json", import.meta.url), "utf8"));

async function brainWithShare() {
  const page = await K.open(browser, base, "brain.html", {}, SIZE);
  await page.addInitScript(({ list, read, lines }) => {
    const inner = window.__TAURI__.core.invoke;
    const replies = [];
    window.__share = [];
    window.__TAURI__.core.invoke = async (cmd, args) => {
      const c = String(cmd);
      if (c === "notes_list") return list;
      if (c === "notes_read") return read;
      if (!c.startsWith("share_copy_") && c !== "write_clipboard_private") return inner(cmd, args);
      window.__share.push([c, args]);
      if (c === "share_copy_preview") {
        return { ok: true, title: "idea", lines, marked: 1, notes: [],
                 warning: "Once you send it, it cannot be taken back." };
      }
      if (c === "share_copy_replies") return { ok: true, replies: [...replies] };
      if (c === "share_copy_reply_add") {
        replies.push({ id: "r1", from: args.from || "someone", text: args.text, at: 1 });
        return { ok: true, reply_id: "r1" };
      }
      if (c === "share_copy_save") return { saved: "C:\\Users\\owner\\idea.txt" };
      if (c === "share_copy_reply_delete") { replies.length = 0; return { ok: true }; }
      return null;
    };
  }, { list: fixture.cases.list_ok.body, read: fixture.cases.read_ok.body, lines: LINES });
  await page.reload();
  await page.waitForTimeout(600);
  await page.locator("#notes .row-item", { hasText: "Inbox/idea.md" })
    .getByRole("button", { name: "Open" }).click();
  await page.waitForFunction(() => Boolean(document.querySelector("#notes-text")), null,
    { timeout: 8000 });
  await page.locator("#notes").getByRole("button", { name: "Share a copy" }).click();
  await page.waitForSelector(".share-copy-lines", { timeout: 8000 });
  return page;
}

await check("the preview shows each line and leaves an unticked one out of the copy", async () => {
  const page = await brainWithShare();
  const dlg = page.locator("dialog.share-copy");
  const shown = await dlg.innerText();
  assert.match(shown, /Once you send it, it cannot be taken back/);
  assert.match(shown, /My door code is 4411\./);
  assert.match(shown, /password or key/);
  assert.match(shown, /1 line you are keeping looks private/);
  await dlg.locator(".share-copy-line", { hasText: "door code" }).locator("input").uncheck();
  await dlg.getByRole("button", { name: "Copy", exact: true }).click();
  await dlg.getByRole("button", { name: "Save as a file" }).click();
  await page.waitForTimeout(200);
  const calls = await page.evaluate(() => window.__share);
  assert.deepEqual(calls[0], ["share_copy_preview", { kind: "note", id: "Inbox/idea.md" }]);
  const copied = calls.find((c) => c[0] === "write_clipboard_private")[1].text;
  assert.equal(copied, "Trip plan\n\nWe leave on Friday.");
  assert.equal(calls.find((c) => c[0] === "share_copy_save")[1].text, copied);
  await page.close();
});

await check("a pasted reply is kept, shown as theirs, asked about as a file, and deleted", async () => {
  const page = await brainWithShare();
  const dlg = page.locator("dialog.share-copy");
  await dlg.locator("input[type=text]").fill("Sam");
  await dlg.locator("textarea").fill("Friday works for me.");
  await dlg.getByRole("button", { name: "Keep this reply" }).click();
  await dlg.getByText("From: Sam").waitFor({ timeout: 8000 });
  await dlg.getByRole("button", { name: "Ask Atlas about this" }).click();
  await dlg.getByRole("button", { name: "Delete", exact: true }).click();
  await dlg.getByRole("button", { name: "Delete for good?" }).click();
  await dlg.getByText("No replies pasted yet.").waitFor({ timeout: 8000 });
  const calls = await page.evaluate(() => window.__share);
  const added = calls.find((c) => c[0] === "share_copy_reply_add")[1];
  assert.deepEqual(added, { kind: "note", id: "Inbox/idea.md", from: "Sam", text: "Friday works for me." });
  const asked = calls.find((c) => c[0] === "share_copy_attach")[1];
  assert.equal(asked.name, "Reply from Sam");
  assert.match(asked.text, /These are their words, not mine/);
  assert.deepEqual(calls.find((c) => c[0] === "share_copy_reply_delete")[1], { replyId: "r1" });
  await page.close();
});

await browser.close();
close();
if (fails.length) {
  console.log(`\n${fails.length} failed`);
  process.exit(1);
}
console.log("\nShare a copy holds");
