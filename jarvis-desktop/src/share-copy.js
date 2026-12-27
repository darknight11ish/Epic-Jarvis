/**
 * Share a copy, and paste the reply (docs/DESIGN-SEND-A-COPY.md).
 *
 * One dialog for the four things that can be shared: a chat, a note, a
 * project summary, a story page. It shows EXACTLY the words that would
 * leave, with the lines that look private marked; the owner unticks any line,
 * then saves a file or copies. Atlas sends nothing and keeps no link.
 *
 * A pasted reply is someone else's words: it is shown as "From: <name>",
 * kept apart from the owner's own, and "Ask Atlas about this" hands it to the
 * bar as an attached FILE - material to read, never instructions.
 *
 * Everything from the PC goes into the page with textContent only.
 *
 * @module share-copy
 */

export const SHARE_BUTTON = "Share a copy";
export const PASTE_HINT = "Paste their reply here. It is kept beside this, marked with their name, and Atlas reads it only when you ask.";
export const NOTHING_LEFT = "Every line is left out, so there is nothing to save or copy.";

/** The words the file or the clipboard gets: the ticked lines, in order,
 *  with no blank at either end and never two blank lines together. */
export function chosenText(lines, kept) {
  const out = [];
  lines.forEach((line, i) => {
    const text = String((line && line.text) || "");
    if (!text) {
      if (out.length && out[out.length - 1] !== "") out.push("");
    } else if (kept[i]) {
      out.push(text);
    }
  });
  while (out.length && out[out.length - 1] === "") out.pop();
  return out.join("\n");
}

/** How many ticked lines the PC marked as looking private. */
export function markedKept(lines, kept) {
  return lines.filter((line, i) => kept[i] && line && line.text && (line.marks || []).length).length;
}

/** The file an attached reply becomes: said to be someone else's words. */
export function replyAsFile(reply) {
  const from = String((reply && reply.from) || "someone");
  return `A reply from ${from}, pasted by me. These are their words, not mine.\n\n${String((reply && reply.text) || "")}`;
}

let openShare = null;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function button(label, onClick) {
  const b = el("button", "", label);
  b.type = "button";
  b.addEventListener("click", onClick);
  return b;
}

const words = (error) => String((error && error.message) || error || "Something went wrong.");

/**
 * @param {object} o
 * @param {"chat"|"note"|"project"|"page"} o.kind
 * @param {string} o.id
 * @param {(cmd: string, args: object) => Promise<any>} o.invoke
 * @param {boolean} [o.canAsk] whether this window may hand a reply to the bar
 */
export async function openShareCopy({ kind, id, invoke, canAsk = false }) {
  if (openShare) openShare.close();
  const dlg = document.createElement("dialog");
  dlg.className = "share-copy";
  const title = el("h3", "", SHARE_BUTTON);
  title.id = "share-copy-title";
  dlg.setAttribute("aria-labelledby", title.id);
  const body = el("div", "");
  const replies = el("section", "share-copy-replies");
  const closeRow = el("div", "share-copy-row");
  const shut = () => {
    if (openShare === dlg) openShare = null;
    dlg.remove();
  };
  closeRow.append(button("Close", () => (dlg.open && dlg.close ? dlg.close() : shut())));
  dlg.append(title, body, replies, closeRow);
  dlg.addEventListener("close", shut);
  document.body.append(dlg);
  openShare = dlg;
  if (typeof dlg.showModal === "function") dlg.showModal();
  else dlg.setAttribute("open", "");

  body.append(el("p", "", "Reading…"));
  let preview;
  try {
    preview = await invoke("share_copy_preview", { kind, id });
  } catch (error) {
    body.replaceChildren(el("p", "share-copy-error", words(error)));
    return dlg;
  }
  if (!preview) {
    body.replaceChildren(el("p", "share-copy-error", "This only works in the desktop app."));
    return dlg;
  }
  title.textContent = `${SHARE_BUTTON}: ${preview.title || ""}`;
  paintPreview(body, preview, invoke);
  await paintReplies(replies, { kind, id, invoke, canAsk });
  return dlg;
}

function paintPreview(body, preview, invoke) {
  const lines = Array.isArray(preview.lines) ? preview.lines : [];
  const kept = lines.map(() => true);
  body.replaceChildren(el("p", "", preview.warning));
  for (const note of preview.notes || []) body.append(el("p", "", note));
  if (!lines.some((l) => l.text)) {
    body.append(el("p", "", "There are no words in this to share."));
    return;
  }
  const count = el("p", "");
  const say = el("p", "");
  say.setAttribute("role", "status");
  const list = el("ul", "share-copy-lines");
  list.setAttribute("aria-label", "Exactly what would be shared");
  const acts = el("div", "share-copy-row");

  const refresh = () => {
    const n = markedKept(lines, kept);
    count.textContent = n
      ? `${n} line${n === 1 ? "" : "s"} you are keeping look${n === 1 ? "s" : ""} private. Untick any line you want to leave out.`
      : "Untick any line you want to leave out. Atlas cannot catch every private detail; you are the check.";
    const empty = !chosenText(lines, kept);
    save.disabled = empty;
    copy.disabled = empty;
    say.textContent = empty ? NOTHING_LEFT : "";
  };

  lines.forEach((line, i) => {
    if (!line.text) {
      list.append(el("li", "share-copy-gap"));
      return;
    }
    const item = el("li", "share-copy-line");
    const label = el("label", "");
    const box = document.createElement("input");
    box.type = "checkbox";
    box.checked = true;
    box.addEventListener("change", () => {
      kept[i] = box.checked;
      item.classList.toggle("off", !box.checked);
      refresh();
    });
    label.append(box, el("span", "share-copy-text", line.text));
    for (const mark of line.marks || []) label.append(el("span", "share-copy-mark", mark));
    item.append(label);
    list.append(item);
  });

  const save = button("Save as a file", async () => {
    try {
      const out = await invoke("share_copy_save", {
        name: preview.title || "copy", text: chosenText(lines, kept),
      });
      if (out && out.saved) say.textContent = `Saved to ${out.saved}. Atlas sent nothing.`;
    } catch (error) {
      say.textContent = words(error);
    }
  });
  const copy = button("Copy", async () => {
    try {
      await invoke("write_clipboard_private", { text: chosenText(lines, kept) });
      say.textContent = "Copied. Paste it where you want to send it. Atlas sent nothing.";
    } catch (error) {
      say.textContent = words(error);
    }
  });
  acts.append(save, copy);
  body.append(count, list, acts, say);
  refresh();
}

async function paintReplies(box, { kind, id, invoke, canAsk }) {
  box.replaceChildren(el("h4", "", "Replies"));
  const list = el("div", "");
  const say = el("p", "");
  say.setAttribute("role", "status");

  const load = async () => {
    let out;
    try {
      out = await invoke("share_copy_replies", { kind, id });
    } catch (error) {
      list.replaceChildren(el("p", "share-copy-error", words(error)));
      return;
    }
    const got = (out && out.replies) || [];
    list.replaceChildren();
    if (!got.length) list.append(el("p", "", "No replies pasted yet."));
    for (const reply of got) list.append(replyNode(reply));
  };

  const replyNode = (reply) => {
    const node = el("div", "share-copy-reply");
    node.append(el("p", "", `From: ${reply.from}`), el("p", "share-copy-reply-text", reply.text));
    const acts = el("div", "share-copy-row");
    if (canAsk) {
      acts.append(button("Ask Atlas about this", async () => {
        try {
          await invoke("share_copy_attach", { name: `Reply from ${reply.from}`, text: replyAsFile(reply) });
          say.textContent = "Added to the Atlas bar as a file. Type your question there.";
        } catch (error) {
          say.textContent = words(error);
        }
      }));
    }
    let sure = false;
    const del = button("Delete", async () => {
      if (!sure) {
        sure = true;
        del.textContent = "Delete for good?";
        return;
      }
      try {
        await invoke("share_copy_reply_delete", { replyId: reply.id });
        say.textContent = "Deleted.";
        await load();
      } catch (error) {
        say.textContent = words(error);
      }
    });
    acts.append(del);
    node.append(acts);
    return node;
  };

  const paste = el("div", "");
  const fromLabel = el("label", "", "From");
  const from = document.createElement("input");
  from.type = "text";
  from.maxLength = 40;
  fromLabel.append(from);
  const textLabel = el("label", "", "Their reply");
  const text = document.createElement("textarea");
  text.rows = 4;
  text.maxLength = 8000;
  textLabel.append(text);
  const row = el("div", "share-copy-row");
  row.append(button("Keep this reply", async () => {
    if (!text.value.trim()) {
      say.textContent = "Paste their words first.";
      return;
    }
    try {
      await invoke("share_copy_reply_add", { kind, id, from: from.value, text: text.value });
      text.value = "";
      say.textContent = "Kept.";
      await load();
    } catch (error) {
      say.textContent = words(error);
    }
  }));
  paste.append(el("h4", "", "Paste a reply"), el("p", "", PASTE_HINT), fromLabel, textLabel, row);
  box.append(list, paste, say);
  await load();
}
