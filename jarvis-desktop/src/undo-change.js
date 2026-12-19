/**
 * The Undo button under an answer that changed something (the owner's pick of
 * 2026-12-13; backend jarvis_receipts.py; JARVIS-API.md section 132;
 * src-tauri/src/brain/undo_change.rs). It replaces the Brain's empty
 * "Changes you can still undo" shelf.
 *
 * An answer names the receipts it made in one of three ways, all read here:
 *  - a quick answer: `undo` (a list of receipt ids) on its route line;
 *  - a model turn: `: jarvis-undo <id>` lines in the stream (a `stream:
 *    false` body carries `jarvis_undo`);
 *  - a note change approved after the answer went out: `receipt` on the
 *    note job's follow (note-capture.js `followNoteAnswer`'s `onFinal`).
 *
 * The bar then reads those receipts (`undo_change_read`) and shows Undo only
 * for the ones the PC says can still be undone. Pressing Undo asks the PC
 * (`undo_change_undo`), which raises ONE `undo_action` approval card; nothing
 * here approves it, and nothing is put back until the owner says yes on that
 * card. This polls how the card ended and shows the PC's own sentence -
 * "Approved. The change was put back.", "The card was turned down, so nothing
 * was put back." - and the button goes away. One Undo per change: after the
 * PC has answered, yes or no, there is no second button for it.
 *
 * Held on a stale link (the button is greyed and Rust refuses too), and while
 * Jarvis is locked or the private lists are hidden (Rust does not ask the PC;
 * the line says to unlock). Nothing here is stored or read aloud.
 *
 * @module undo-change
 */

/** The button's own words. The PC's sentences are shown as they come. */
export const WORDS = Object.freeze({
  title: "Undo this change",
  undo: "Undo",
  changed: "This answer changed something.",
  asking: "Asking the PC for the approval card...",
  waiting: "Waiting for your yes on the approval card. Nothing has changed yet.",
  undone: "Approved. The change was put back.",
  lost: "Could not find out how the Undo card ended. Check the approval card.",
  again: "Another Undo card was waiting, so this change was not asked about. You can press Undo again.",
  locked: "Unlock Jarvis to undo this.",
  stale: "The connection to Jarvis is catching up, so nothing can be sent until it does.",
  gone: "This change can no longer be undone - Jarvis no longer has its record.",
  already: "This change was already undone.",
});

/** At most this many changes are offered under one answer. */
export const MAX_IDS = 5;

/** How often the card's outcome is read while it waits. */
export const POLL_MS = 2000;

/** A card can wait fifteen minutes; after a little longer the button stops
 *  asking and says so. */
export const GIVE_UP_MS = 16 * 60 * 1000;

const ID = /^[A-Za-z0-9_-]{4,64}$/;

/** The ids, checked, without repeats, at most MAX_IDS. */
export function checkIds(list) {
  const out = [];
  for (const raw of Array.isArray(list) ? list : []) {
    const id = typeof raw === "string" ? raw.trim() : "";
    if (ID.test(id) && !out.includes(id)) out.push(id);
    if (out.length >= MAX_IDS) break;
  }
  return out;
}

/** `: jarvis-undo <id>` -> the id, or "". */
export function idFromLine(line) {
  const m = /^:\s*jarvis-undo\s+(\S+)\s*$/.exec(typeof line === "string" ? line.trim() : "");
  return m && ID.test(m[1]) ? m[1] : "";
}

/** The route line's `undo` list, checked. */
export function idsFromRoute(route) {
  return checkIds(route && route.undo);
}

/** A `stream: false` body's `jarvis_undo` list, checked. */
export function idsFromBody(body) {
  return checkIds(body && typeof body === "object" ? body.jarvis_undo : null);
}

/** A note job's `receipt` once the PC filed it, or "". */
export function idFromJob(job) {
  const id = job && typeof job.receipt === "string" ? job.receipt.trim() : "";
  return ID.test(id) ? id : "";
}

const text = (v) => (typeof v === "string" ? v.trim() : "");

/** `undo_change_read`'s answer, read: which of the ids can still be undone,
 *  whether an Undo card waits, and how the last one ended. */
export function readAnswer(body) {
  if (!body || typeof body !== "object" || body.available === false) {
    return { available: false, hidden: false, rows: [], waiting: false, last: null };
  }
  if (body.hidden === true) {
    return { available: true, hidden: true, rows: [], waiting: false, last: null };
  }
  const rows = (Array.isArray(body.receipts) ? body.receipts : [])
    .filter((r) => r && ID.test(text(r.receipt_id)))
    .map((r) => ({
      id: text(r.receipt_id),
      undoable: r.undoable === true,
      undone: r.undone === true,
      summary: text(r.summary).slice(0, 200),
    }));
  const l = body.last && typeof body.last === "object" ? body.last : null;
  const last = l ? { id: text(l.receipt_id), outcome: text(l.outcome), message: text(l.message) } : null;
  return { available: true, hidden: false, rows, waiting: body.waiting === true, last };
}

/**
 * How an Undo card for `id` ended, from a fresh read, or null while it is
 * still waiting (or the read cannot tell yet). `again` is true when this
 * change was never asked about (another card was in the way), so its button
 * comes back.
 */
export function outcomeFor(read, id) {
  if (!read || !read.available || read.hidden || read.waiting) return null;
  if (read.last && read.last.id === id) {
    return { text: read.last.message || WORDS.undone, again: false };
  }
  const row = read.rows.find((r) => r.id === id);
  if (row && row.undone) return { text: WORDS.already, again: false };
  return { text: WORDS.again, again: true };
}

/** An error from `undo_change_undo` that is not the PC's answer about the
 *  change (locked, stale, unreachable): the button stays. */
function keepsButton(said) {
  return said !== WORDS.gone && said !== WORDS.already;
}

/**
 * Mounts the Undo rows in `box`. `invoke(command, args)` is the strict Tauri
 * call (main.js `invokeStrict`); `isStale()` says whether the link is stale;
 * `announce(text)` speaks to a screen reader (never aloud); `onChange()` lets
 * the window fit its height. Returns `{ offer, clear, recheck, hide, view }`.
 */
export function mountUndoChange(box, {
  invoke,
  isStale = () => false,
  announce = () => {},
  onChange = () => {},
  now = () => Date.now(),
  wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms)),
  pollMs = POLL_MS,
  giveUpMs = GIVE_UP_MS,
} = {}) {
  const d = box.ownerDocument || (typeof document !== "undefined" ? document : null);
  let ids = [];
  /** id -> { summary, state: "offer"|"busy"|"waiting"|"done", note } */
  let rows = new Map();
  let hidden = false;
  let generation = 0;

  box.setAttribute("aria-label", WORDS.title);

  function show(on) {
    if (box.hidden === !on) return;
    box.hidden = !on;
    onChange();
  }

  function paint() {
    const kids = [];
    if (hidden) {
      const p = d.createElement("p");
      p.className = "undo-change-note";
      p.textContent = WORDS.locked;
      kids.push(p);
    } else {
      for (const [id, row] of rows) {
        const line = d.createElement("div");
        line.className = "undo-change-row";
        const said = d.createElement("p");
        said.className = "undo-change-text";
        said.setAttribute("role", "status");
        if (row.state === "offer") {
          said.textContent = row.note || row.summary || WORDS.changed;
          const button = d.createElement("button");
          button.type = "button";
          button.className = "text-button undo-change-undo";
          button.textContent = WORDS.undo;
          button.disabled = isStale();
          button.setAttribute("data-receipt", id);
          button.addEventListener("click", () => press(id));
          line.append(said, button);
        } else {
          said.textContent = row.note;
          line.append(said);
        }
        kids.push(line);
      }
    }
    box.replaceChildren(...kids);
    show(kids.length > 0);
  }

  async function read(list) {
    return readAnswer(await invoke("undo_change_read", { ids: list }));
  }

  async function load() {
    if (!ids.length) return;
    const mine = generation;
    let got;
    try {
      got = await read(ids);
    } catch {
      // A read that failed offers nothing: no button the PC has not vouched for.
      return;
    }
    if (mine !== generation) return;
    hidden = got.hidden;
    if (!got.hidden) {
      for (const r of got.rows) {
        if (r.undoable && !rows.has(r.id)) rows.set(r.id, { summary: r.summary, state: "offer", note: "" });
      }
    }
    paint();
  }

  async function follow(id, mine) {
    const started = now();
    for (;;) {
      await wait(pollMs);
      if (mine !== generation) return;
      if (now() - started > giveUpMs) return settle(id, { text: WORDS.lost, again: false });
      let got;
      try {
        got = await read([id]);
      } catch {
        continue;
      }
      if (mine !== generation) return;
      const out = outcomeFor(got, id);
      if (out) return settle(id, out);
    }
  }

  function settle(id, out) {
    const row = rows.get(id);
    if (!row) return;
    row.state = out.again ? "offer" : "done";
    row.note = out.text;
    announce(out.text);
    paint();
  }

  async function press(id) {
    const row = rows.get(id);
    if (!row || row.state !== "offer" || isStale()) return;
    const mine = generation;
    row.state = "busy";
    row.note = WORDS.asking;
    paint();
    let out;
    try {
      out = await invoke("undo_change_undo", { id });
    } catch (error) {
      if (mine !== generation) return;
      const said = text(String(error && error.message ? error.message : error)) || WORDS.lost;
      row.state = keepsButton(said) ? "offer" : "done";
      row.note = said;
      announce(said);
      paint();
      return;
    }
    if (mine !== generation) return;
    row.state = "waiting";
    row.note = text(out && out.message) || WORDS.waiting;
    announce(row.note);
    paint();
    await follow(id, mine);
  }

  return {
    /** The answer named these changes: offer Undo for those still undoable. */
    offer(list) {
      const fresh = checkIds([...ids, ...checkIds(list)]);
      if (fresh.length === ids.length) return Promise.resolve();
      ids = fresh;
      return load();
    },
    /** Read again (the bar was shown again, or unlocked). Rows already
     *  answered keep their words. */
    recheck() {
      if (!ids.length) return Promise.resolve();
      return load();
    },
    /** The private lists went hidden: say so now, without asking the PC. */
    hide() {
      if (!ids.length) return;
      hidden = true;
      paint();
    },
    /** A new question, or the conversation ended. */
    clear() {
      generation += 1;
      ids = [];
      rows = new Map();
      hidden = false;
      box.replaceChildren();
      show(false);
    },
    /** For the tests: what is drawn now. */
    view() {
      return {
        hidden: box.hidden,
        rows: [...rows].map(([id, r]) => ({ id, state: r.state, note: r.note })),
        locked: hidden,
      };
    },
  };
}
