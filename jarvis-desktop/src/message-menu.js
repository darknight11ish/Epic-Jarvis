/**
 * The press-and-hold menu on a chat message (the owner, 2026-12-27): right-click
 * or hold the mouse on a message for Reply, Edit, Copy, Copy message, Share and
 * "Flag as inaccurate". The phone's is MessageHoldMenu.kt, with the same words.
 *
 * The page behind is blurred; darkening it too is the owner's own switch
 * (Settings -> Appearance), off to begin with. Nothing here sends anything:
 * Reply and Edit put words in the typing box, Copy and Share stay on this PC,
 * and Flag only marks the answer when its own Send is pressed.
 *
 * @module message-menu
 */

export const WORDS = {
  label: "Message options",
  reply: "Reply",
  edit: "Edit",
  copy: "Copy",
  copyAll: "Copy message",
  share: "Share",
  flag: "Flag as inaccurate",
  why: "What was wrong?",
  said: "What should I have said? (optional)",
  send: "Send",
  justWrong: "Just mark it wrong",
  cancel: "Cancel",
  howFar:
    "Your PC keeps this. A wrong fact with your fix becomes a card to update memory; " +
    "\"too long\" or \"misunderstood\" with words, a card about how you like things. " +
    "It does not retrain the model.",
};

/** The PC's five reasons, word for word (jarvis_feedback.REASONS). */
export const REASONS = [
  ["wrong_fact", "wrong fact"],
  ["outdated", "outdated"],
  ["misunderstood", "misunderstood"],
  ["too_long", "too long"],
  ["too_sensitive", "too sensitive"],
];
export const CORRECTION_MAX = 500;
export const DIM_KEY = "jarvis.menu.dim";
export const HOLD_MS = 500;

export function darkenOn(storage = globalThis.localStorage) {
  try {
    return storage?.getItem(DIM_KEY) === "1";
  } catch {
    return false;
  }
}

/** What Reply puts in the box: the message quoted, then what was already typed. */
export function replyDraft(part, typed) {
  const quote = String(part).trim().split("\n").map((l) => `> ${l}`).join("\n");
  return `${quote}\n\n${typed || ""}`;
}

/**
 * The rows for one message. `own` is the owner's own message (it can be
 * edited, never flagged); `selected` is the words highlighted inside it.
 */
export function menuItems({ own = false, selected = "", canReply = true, canFlag = false }) {
  return [
    canReply && "reply",
    own && canReply && "edit",
    selected && "copy",
    "copyAll",
    "share",
    !own && canFlag && "flag",
  ].filter(Boolean);
}

let open = null;

export function closeMessageMenu() {
  if (!open) return;
  const { backdrop, back } = open;
  open = null;
  backdrop.remove();
  back?.focus?.();
}

function el(doc, tag, cls, text) {
  const node = doc.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
}

/**
 * Open the menu for `message` = {text, own, selected, canReply, canFlag}.
 * `actions` = {reply(text), edit(text), copy(text), share(text),
 * flag(reason, correction)} - flag answers with a sentence to show.
 */
export function openMessageMenu(doc, message, actions) {
  closeMessageMenu();
  const backdrop = el(doc, "div", "msg-menu-backdrop");
  if (darkenOn(doc.defaultView?.localStorage)) backdrop.classList.add("darken");
  const card = el(doc, "div", "msg-menu");
  card.setAttribute("role", "menu");
  card.setAttribute("aria-label", WORDS.label);
  backdrop.append(card);

  const run = {
    reply: () => actions.reply(message.text),
    edit: () => actions.edit(message.text),
    copy: () => actions.copy(message.selected),
    copyAll: () => actions.copy(message.text),
    share: () => actions.share(message.text),
  };
  card.append(el(doc, "p", "msg-menu-preview", message.text.slice(0, 120)));
  for (const id of menuItems(message)) {
    const button = el(doc, "button", "msg-menu-item", WORDS[id]);
    button.type = "button";
    button.setAttribute("role", "menuitem");
    button.dataset.item = id;
    button.addEventListener("click", () => {
      if (id === "flag") {
        askWhy(doc, card, actions);
        return;
      }
      closeMessageMenu();
      run[id]();
    });
    card.append(button);
  }

  backdrop.addEventListener("mousedown", (event) => {
    if (event.target === backdrop) closeMessageMenu();
  });
  backdrop.addEventListener("keydown", (event) => {
    // The bar's own Esc ends the chat; in this menu it only closes the menu.
    event.stopPropagation();
    if (event.key === "Escape") {
      event.preventDefault();
      closeMessageMenu();
      return;
    }
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    const items = [...card.querySelectorAll(".msg-menu-item")];
    const at = items.indexOf(doc.activeElement);
    if (at < 0) return;
    event.preventDefault();
    items[(at + (event.key === "ArrowDown" ? 1 : items.length - 1)) % items.length].focus();
  });

  open = { backdrop, back: doc.activeElement };
  doc.body.append(backdrop);
  card.querySelector(".msg-menu-item")?.focus();
}

/** "Flag as inaccurate": ask right away what was wrong. */
function askWhy(doc, card, actions) {
  card.setAttribute("role", "dialog");
  card.setAttribute("aria-label", WORDS.why);
  card.replaceChildren(el(doc, "p", "msg-menu-title", WORDS.why));
  let reason = "";
  const chips = el(doc, "div", "msg-menu-reasons");
  for (const [id, label] of REASONS) {
    const chip = el(doc, "button", "msg-menu-chip", label);
    chip.type = "button";
    chip.setAttribute("aria-pressed", "false");
    chip.addEventListener("click", () => {
      reason = reason === id ? "" : id;
      for (const other of chips.children) {
        other.setAttribute("aria-pressed", String(other === chip && reason === id));
      }
    });
    chips.append(chip);
  }
  const box = el(doc, "input", "msg-menu-said");
  box.type = "text";
  box.maxLength = CORRECTION_MAX;
  box.setAttribute("aria-label", WORDS.said);
  box.placeholder = WORDS.said;
  const note = el(doc, "p", "msg-menu-note", WORDS.howFar);
  note.setAttribute("role", "status");
  const row = el(doc, "div", "msg-menu-buttons");
  const press = (words, fn) => {
    const button = el(doc, "button", "msg-menu-item", words);
    button.type = "button";
    button.addEventListener("click", fn);
    row.append(button);
    return button;
  };
  const submit = async (why, correction) => {
    for (const b of row.children) b.disabled = true;
    const said = await actions.flag(why, correction);
    note.textContent = said;
    row.replaceChildren();
    press("Close", closeMessageMenu).focus();
  };
  press(WORDS.send, () => submit(reason, box.value.trim()));
  press(WORDS.justWrong, () => submit("", ""));
  press(WORDS.cancel, closeMessageMenu);
  card.append(chips, box, note, row);
  chips.firstElementChild.focus();
}

/**
 * Right-click, the menu key, or holding the mouse still on a message.
 * `find(target)` answers the message under the pointer, or null.
 */
export function bindMessageMenu(root, find, actions) {
  const doc = root.ownerDocument;
  const show = (target) => {
    const message = find(target);
    if (!message || !message.text) return false;
    const selection = doc.defaultView.getSelection();
    const inside = selection && message.node && selection.rangeCount &&
      message.node.contains(selection.anchorNode) ? String(selection).trim() : "";
    openMessageMenu(doc, { ...message, selected: inside }, actions(message));
    return true;
  };
  root.addEventListener("contextmenu", (event) => {
    if (show(event.target)) event.preventDefault();
  });
  let timer = null;
  let from = null;
  const stop = () => {
    clearTimeout(timer);
    timer = null;
  };
  root.addEventListener("mousedown", (event) => {
    stop();
    if (event.button !== 0 || event.target.closest("button, a, input, textarea, summary")) return;
    from = [event.clientX, event.clientY];
    timer = setTimeout(() => show(event.target), HOLD_MS);
  });
  root.addEventListener("mousemove", (event) => {
    if (timer && Math.hypot(event.clientX - from[0], event.clientY - from[1]) > 6) stop();
  });
  for (const kind of ["mouseup", "mouseleave", "wheel"]) root.addEventListener(kind, stop);
}
