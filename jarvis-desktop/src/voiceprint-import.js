/**
 * Settings -> How Jarvis talks -> "Write like me" -> how far along each kind of
 * writing is, and "bring in writing you already have".
 *
 * Drawn inside the card by voiceprint-settings.js. The PC owns every fact
 * (jarvis_voiceprint.py, JARVIS-API section 133): it reads the files, strips
 * names and numbers, and holds what it found until the owner says Keep or Skip
 * to each piece. This page only draws and sends one choice per tap. It never
 * names a file: the Windows "Open" dialog runs in Rust (voiceprint.rs).
 *
 * Safety rules (tests/voiceprint-import.mjs checks them): PC text goes in with
 * textContent only; Keep, Skip and the two pickers are held while the event
 * stream is stale (rule 4); there is no keep-all.
 *
 * @module voiceprint-import
 */

export const PROGRESS_TITLE = "How far along each kind is";
export const IMPORT_TITLE = "Bring in writing you already have";
export const IMPORT_DETAIL =
  "Atlas reads only the files you pick, on this PC, and shows you each piece first. " +
  "Only what you keep is saved, with names and numbers removed.";
export const ADDRESS_LABEL = "Your email address (needed for saved mail)";
export const ADDRESS_HINT = "Only mail sent from this address is used.";
export const PICK_FILES = "Pick documents or saved mail";
export const PICK_CHATS = "Pick a ChatGPT or Claude export";
export const CHATS_NOTE =
  "From a chat export, only what you typed is used. That is often questions, so drafts " +
  "may lean that way.";
export const KEEP = "Keep";
export const SKIP = "Skip";
export const STOP = "Stop";
export const STALE = "Waiting for the link to catch up. Nothing can be sent until it does.";
const POLL_MS = 1000;

/** `progress` from `GET /api/voiceprint`, or empty from an older PC. */
export function parseProgress(body) {
  const p = body && typeof body.progress === "object" && body.progress ? body.progress : {};
  const rows = Array.isArray(p.kinds) ? p.kinds : [];
  return {
    next: typeof p.next === "string" ? p.next : "",
    kinds: rows
      .filter((k) => k && typeof k === "object" && typeof k.label === "string")
      .map((k) => ({
        label: k.label,
        samples: Number.isFinite(k.samples) ? k.samples : 0,
        line: String(k.line || ""),
        fill: Math.min(1, Math.max(0, Number(k.fill) || 0)),
      })),
  };
}

/** An import's view in the shape this page draws. */
export function parseImport(body) {
  const b = body && typeof body === "object" ? body : {};
  const item = b.item && typeof b.item === "object" && typeof b.item.id === "string"
    ? {
      id: b.item.id,
      text: String(b.item.text || ""),
      register: String(b.item.register || "general"),
      from: String(b.item.from || ""),
    }
    : null;
  return {
    state: ["reading", "review", "done"].includes(b.state) ? b.state : "idle",
    item,
    words: String(b.words || ""),
    notes: (Array.isArray(b.notes) ? b.notes : []).map(String),
    types: (Array.isArray(b.types) ? b.types : [])
      .filter((t) => t && typeof t.slug === "string")
      .map((t) => ({ slug: t.slug, label: String(t.label || t.slug) })),
  };
}

function node(doc, tag, className, text) {
  const n = doc.createElement(tag);
  if (className) n.className = className;
  if (text !== undefined) n.textContent = text;
  return n;
}

/** The meter, redrawn whole each time the card reads the PC. */
export function drawProgress(root, body, doc) {
  const view = parseProgress(body);
  root.textContent = "";
  if (!view.kinds.length) return;
  root.append(node(doc, "h4", "", PROGRESS_TITLE));
  for (const k of view.kinds) {
    const row = node(doc, "div", "vp-progress");
    const bar = node(doc, "progress");
    bar.max = 1;
    bar.value = k.fill;
    row.append(node(doc, "p", "", `${k.label}: ${k.samples} kept. ${k.line}`), bar);
    root.append(row);
  }
  if (view.next) root.append(node(doc, "p", "quiet", view.next));
}

/**
 * The bring-in block. `invoke` is the raw bridge (the two pickers stay open as
 * long as the owner likes), `call` the card's 30 s bound.
 */
export function mountImport(root, {
  invoke, call, isStale = () => false, problemWords, document: doc = globalThis.document,
  onChanged = () => {},
} = {}) {
  if (!root || !doc) return null;
  root.textContent = "";
  const addressLine = node(doc, "label", "field");
  const address = node(doc, "input");
  address.type = "email";
  address.placeholder = ADDRESS_HINT;
  addressLine.append(node(doc, "span", "", ADDRESS_LABEL), address);
  const files = node(doc, "button", "btn", PICK_FILES);
  const chats = node(doc, "button", "btn", PICK_CHATS);
  const words = node(doc, "p", "vp-said", "");
  const notes = node(doc, "div", "vp-notes");
  const review = node(doc, "div", "vp-review");
  root.append(node(doc, "h4", "", IMPORT_TITLE), node(doc, "p", "quiet", IMPORT_DETAIL),
              addressLine, files, chats, node(doc, "p", "quiet", CHATS_NOTE),
              words, notes, review);

  let timer = null;
  const live = () => {
    try { return !isStale(); } catch { return false; }
  };
  const syncLive = () => {
    const on = live();
    for (const b of [files, chats, ...review.querySelectorAll("button")]) {
      b.disabled = !on;
      b.title = on ? "" : STALE;
    }
  };

  const draw = (view) => {
    words.textContent = view.state === "idle" ? "" : view.words;
    notes.textContent = "";
    for (const line of view.notes) notes.append(node(doc, "p", "quiet", line));
    review.textContent = "";
    if (view.item) {
      const item = view.item;
      const kind = node(doc, "select");
      for (const t of view.types) {
        const option = node(doc, "option", "", t.label);
        option.value = t.slug;
        kind.append(option);
      }
      kind.value = item.register;
      const send = async (action, body) => {
        if (!live()) { words.textContent = STALE; return; }
        for (const b of review.querySelectorAll("button")) b.disabled = true;
        try {
          draw(parseImport(await call("voiceprint_action", { action, body })));
          if (action === "import_keep") onChanged();
        } catch (e) {
          words.textContent = problemWords(e);
          syncLive();
        }
      };
      const keep = node(doc, "button", "btn", KEEP);
      keep.addEventListener("click", () => send("import_keep", { id: item.id, register: kind.value }));
      const skip = node(doc, "button", "btn", SKIP);
      skip.addEventListener("click", () => send("import_skip", { id: item.id }));
      const stop = node(doc, "button", "btn small", STOP);
      stop.addEventListener("click", () => send("import_stop", {}));
      review.append(node(doc, "p", "quiet", `From: ${item.from}`),
                    node(doc, "p", "vp-piece", item.text), kind, keep, skip, stop);
    }
    syncLive();
    if (view.state === "reading" && !timer) {
      timer = setTimeout(() => { timer = null; refresh(); }, POLL_MS);
    }
  };

  /** `quiet` on the first look: an older PC, or one reached from here that
   *  is not this computer, refuses - which is nothing to report until the
   *  owner presses a button. */
  const refresh = async ({ quiet = false } = {}) => {
    try {
      draw(parseImport(await call("voiceprint_import_status")));
    } catch (e) {
      if (!quiet) words.textContent = problemWords(e);
    }
  };

  const pick = async (source) => {
    if (!live()) { words.textContent = STALE; return; }
    try {
      const body = await invoke("voiceprint_import_start", { source, address: address.value });
      if (body && body.cancelled) return;
      draw(parseImport(body));
    } catch (e) {
      words.textContent = problemWords(e);
    }
  };
  files.addEventListener("click", () => pick("files"));
  chats.addEventListener("click", () => pick("chats"));

  refresh({ quiet: true });
  return { refresh, syncLive };
}
