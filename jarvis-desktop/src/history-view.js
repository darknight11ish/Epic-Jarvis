/**
 * Chat history, in the Brain window's History tab - JARVIS-API.md section
 * 18, "Chat history" (backend/chat-history.patch, jarvis_chat_log.py).
 *
 * The PC keeps each conversation - typed, pasted and spoken - encrypted, on
 * the PC, when "Keep chat history on this PC" is on (the owner's default,
 * CLAUDE.md 2026-09-24). This module reads what the PC sends and draws it;
 * brain.js holds the state and calls the four Rust commands
 * (src-tauri/src/brain/history.rs).
 *
 * - The list: title, when, which app, a "voice" mark if anything in it was
 *   said aloud, a "read outside text" mark once Atlas read text that was
 *   not the owner's (a web page, a file, a tool's output). Newest first,
 *   with "Load older".
 * - One conversation, read-only. Where a turn's words came from is said
 *   quietly under it when they were not typed or spoken by the owner.
 * - "About this conversation": a small "i" on each row opens one compact card
 *   with that row's own facts - which app it was had in, started, last used,
 *   the message count, and only the marks it carries (2026-11-15).
 * - Delete ONE, after a confirm. There is no "delete all" here or on the
 *   PC: irreversible bulk actions stay off the API.
 * - The switch and "Delete conversations older than" are drawn by brain.js
 *   with the words below, the same shape as the learning switch.
 *
 * Everything the PC sends goes in as text (`el()` in brain.js uses
 * `textContent`), never as markup: a transcript is the owner's words and
 * the model's, and neither may become an element.
 *
 * @module history-view
 */
import { isSideTalk, SEEN } from "./live-rules.js";
import { renderAnswer } from "./deep.js";
import { DELETE_STAYS, DELETE_STAYS_TICKED } from "./chat-history.js";
// The words both windows say, in ONE place (Gemini ruling, 2026-10-27): the
// HUD's History sidebar reads the same two exports.
import { DELETE_KEEPS_FACTS, deleteWords } from "./history-actions.js";
import { PIN, PIN_BUSY, PINNED_MARK, UNPIN, pinOffered, readPinnedTurns } from "./message-pins.js";

export { DELETE_KEEPS_FACTS };

/* ==========================================================================
   The chat audit (2026-09-28; docs/studio-2026-09-28/chat-audit-*.md) and
   the owner's decisions "History marks Live sessions" and "Chats, after the
   chat audit" (CLAUDE.md). The words below are the phone's too, word for
   word: tools/gen_history_cases.py writes them, with worked examples, into
   tests/fixtures/history-cases.json, and tests/history.mjs holds this file
   to it.
   ========================================================================== */

/** What kind of conversation a row is (the PC's `kind`). "chat" has no tag;
 *  a Live session's length is its own line (liveLine). */
export const KIND_TAG = Object.freeze({
  chat: "", live: "Live", support: "Support chat",
  chatbot: "Chat with an AI", compare: "Comparison",
});
export const KIND_TITLE = Object.freeze({
  chat: "",
  live: "An Atlas Live session: its words and times, never the sound.",
  support: "The record of a customer-support chat Atlas had for you. Read-only.",
  chatbot: "A conversation Atlas had with another AI for you. Its replies are outside text: " +
    "never learned from, never read aloud. Read-only.",
  compare: "Several AIs asked the same question, and the summary. Their replies are outside " +
    "text: never learned from, never read aloud. Read-only.",
});
export const KINDS = Object.freeze(["chat", "live", "support", "chatbot", "compare"]);
/** The kinds "Continue this chat" may carry on (jarvis_chat_log.CONTINUABLE). */
export const CONTINUABLE = Object.freeze(["chat", "live"]);

/** The filter over the list: "" is every kind. */
export const FILTER_LABEL = "Show";
export const FILTERS = Object.freeze([
  ["", "All chats"], ["chat", "Just chats"], ["live", "Live only"], ["support", "Support chats"],
  ["chatbot", "Chats with other AIs"], ["compare", "Comparisons"],
]);
export const FILTER_NONE = "No conversations of that kind are kept.";

/** Who wrote each line of a kept chatbot conversation or comparison. */
export const CHATBOT_WHO = Object.freeze({
  chatbot_jarvis: "Sent by Atlas",
  chatbot_reply: "The other AI (outside text)",
  chatbot_note: "Note",
  chatbot_summary: "Summary (outside text)",
});

export const CONTINUE = "Continue this chat";
export const CONTINUE_TITLE = "Carry on this conversation in the Atlas bar.";
/** Why a kind cannot be continued - jarvis_chat_log.CONTINUE_WHY. The PC
 *  sends its own sentence (`continue_why`); this is for an older PC. */
export const CONTINUE_WHY = Object.freeze({
  support: "A customer-support record can't be continued: it is the company's words and what " +
    "was sent in your name, kept as your record.",
  chatbot: "A chat with another AI can't be continued here: its replies are outside text, not a " +
    "conversation with Atlas.",
  compare: "A comparison can't be continued here: its replies are outside text, not a " +
    "conversation with Atlas.",
});
/* "Fork from here" (JARVIS-API.md section 110; docs/CHAT-TAGS-DESIGN.md "Fork
 * contract"). The words are the phone's, word for word (history-cases.json
 * `words.fork*`); the new title is made by the PC, never here. */
export const FORK = "Fork from here";
export const FORK_TITLE = "Start a new chat that begins with everything up to this message.";
export const FORK_BUSY = "Forking\u2026";
export const FORK_NO = "This chat cannot be forked.";
export const FORK_ERROR_FALLBACK = "Your PC did not fork that chat.";
const FORK_LABELS = Object.freeze({
  user: "Fork from here, after your message",
  assistant: "Fork from here, after Atlas's answer",
});
const FORK_ERRORS = Object.freeze({
  bad_request: "Choose a message in this chat to fork from.",
  bad_upto: "That message is not in this chat, so it was not forked.",
  not_found: "That chat is not kept any more, so it was not forked.",
});

/** The screen-reader name of a fork button; it starts with the visible text. */
export function forkLabel(role) {
  return role === "assistant" ? FORK_LABELS.assistant : FORK_LABELS.user;
}

/** `Forked into "{title}".`; a PC that sent no title (or a hidden one) gets a plain line. */
export function forkDoneWords(title) {
  const t = typeof title === "string" ? title.trim() : "";
  return t ? `Forked into "${t}".` : "Forked into a new chat.";
}

/**
 * The History row for a chat just made by "Fork from here", built from the
 * PC's answer (`{ id, title, turns, tag_id }`) so the new chat can be shown
 * and opened at once, before the list is read again. `sourceRow` (the chat
 * forked from, if its row is loaded) gives the device and the `started` time
 * the fork keeps; `nowSeconds` is the fork's own `updated` (a fork counts as
 * new - the PC stamps it with the moment of the fork). Kind is always "chat".
 */
export function forkedRow(made, sourceRow, nowSeconds) {
  const m = made && typeof made === "object" ? made : {};
  const src = sourceRow && typeof sourceRow === "object" ? sourceRow : {};
  const now = Number.isFinite(nowSeconds) ? nowSeconds : null;
  return {
    id: text(m.id),
    title: text(m.title).trim(),
    started: num(src.started) ?? now,
    updated: now,
    turns: num(m.turns) ?? 0,
    device: text(src.device),
    hasVoice: false,
    tainted: src.tainted === true,
    kind: "chat",
    project: text(src.project) || null,
    tagId: Number.isInteger(m.tag_id) && m.tag_id > 0 ? m.tag_id : null,
  };
}

/** The loaded rows with the forked chat's row first (no second copy). */
export function withForkedRow(rows, row) {
  const rest = (Array.isArray(rows) ? rows : []).filter((c) => c && c.id !== row.id);
  return [row, ...rest];
}

/**
 * The one sentence for a refused fork. A known code (except `bad_request`,
 * whose PC sentence can say more, like "Chat history is off") has its fixed
 * sentence; then the PC's own message; then `bad_request`'s sentence; a
 * `not_forkable` with no message is FORK_NO; else the fallback.
 */
export function forkErrorWords(answer) {
  const a = answer && typeof answer === "object" ? answer : {};
  const code = typeof a.error === "string" ? a.error : "";
  const message = typeof a.message === "string" ? a.message.trim() : "";
  if (message) return message;
  if (code === "not_forkable") return FORK_NO;
  return Object.hasOwn(FORK_ERRORS, code) ? FORK_ERRORS[code] : FORK_ERROR_FALLBACK;
}

/* "New section here" (JARVIS-API.md section 106; docs/OVERNIGHT-TAGS-DESIGN.md
 * section 9.B; fixture `words.mark*`). A divider above one of the owner's own
 * messages in an opened chat of 10 or more messages. View-only: it reaches no
 * model and changes nothing "Continue this chat" carries on. No card. */
export const MARK = "New section here";
export const MARK_LABEL = "New section here, before your message";
export const MARK_DIVIDER = "New section";
export const MARK_REMOVE = "Remove section break";
export const MARK_DONE = "Section break added.";
export const MARK_REMOVED = "Section break removed.";
export const MARK_LIMIT = "You can have at most 20 section breaks in one chat.";
export const MARK_NO = "This chat cannot have section breaks.";
export const MARK_ERROR_FALLBACK = "Your PC did not save that section break.";
export const MARK_BUSY = "Saving\u2026";
export const MARK_MAX = 20;
export const MARK_ERRORS = Object.freeze({
  bad_request: "Choose one of your messages in this chat.",
  not_found: "That chat is not kept any more, so no section break was saved.",
  too_many_marks: MARK_LIMIT,
});

/** The turn numbers of a `marks` array: whole numbers 0 or more, each once, sorted. */
export function readMarks(value) {
  const out = new Set();
  for (const n of Array.isArray(value) ? value : []) {
    if (Number.isInteger(n) && n >= 0) out.add(n);
  }
  return [...out].sort((a, b) => a - b);
}

/**
 * The one sentence for a refused section break (fixture `mark_error_cases`):
 * the PC's non-empty `message` wins; else, for `not_markable`, its `mark_why`
 * then MARK_NO; else the code's sentence; else the fallback.
 */
export function markErrorWords(answer) {
  const a = answer && typeof answer === "object" ? answer : {};
  const code = typeof a.error === "string" ? a.error : "";
  const message = typeof a.message === "string" ? a.message.trim() : "";
  if (message) return message;
  if (code === "not_markable") {
    const why = typeof a.mark_why === "string" ? a.mark_why.trim() : "";
    return why || MARK_NO;
  }
  return Object.hasOwn(MARK_ERRORS, code) ? MARK_ERRORS[code] : MARK_ERROR_FALLBACK;
}

/** The announcement for a successful answer: added or removed. */
export const markDoneWords = (on) => (on ? MARK_DONE : MARK_REMOVED);

/** Whether an owner's message gets the button: the chat is markable, it is
 *  the owner's own message, the PC numbered it and it has no divider yet. */
export function markOffered(markable, role, idx, marks) {
  return markable === true && role === "user" && Number.isInteger(idx) && idx >= 0
    && !marks.includes(idx);
}

export const COPY = "Copy";
export const COPY_TITLE = "Copy this answer.";
export const COPIED = "Copied.";
export const FORGET_RANGE_LINK = "Forget a time frame…";
export const FORGET_RANGE_LINK_TITLE = "Forget what Atlas learned, and delete chats, from some days.";
export const DELETE_SUPPORT =
  "This is the record of a customer-support chat - what the company said and what was sent in " +
  "your name. Delete it anyway?";
export const KEEP_SUPPORT_NOTE =
  "Customer-support chat records are not deleted by this - delete one yourself in History if " +
  "you want it gone.";
export const NO_TITLE = "(no title)";
/** The note under an opened record whose words are outside text, when it is
 *  a customer-support record or a chat with another AI (the second chat
 *  audit, 2026-09-28: the ordinary note named "a web page, a file, an
 *  email" on a record that is none of those). */
export const TAINT_SUPPORT =
  "This record holds the company's words, which are outside text: Atlas never learns from " +
  "them or acts on them.";
export const TAINT_CHATBOT =
  "This record holds another AI's replies, which are outside text: Atlas never learns from " +
  "them or acts on them.";
export const OPEN_IN_HISTORY = "Open in History";
export const OPEN_IN_HISTORY_TITLE = "Read it, or delete it, in History.";

/** What an opened chat says about the facts it taught (section 79), read
 *  only: the ticking and forgetting stay with Delete and the Brain's Memory. */
export function chatFactsTaught(n) {
  if (!n) return "Atlas is not using any fact it learned from this chat.";
  return n === 1 ? "Atlas learned 1 fact from this chat, and still uses it:"
    : `Atlas learned ${n} facts from this chat, and still uses them:`;
}
export function chatFactsTaughtHidden(n) {
  return `Atlas learned ${n} ${n === 1 ? "fact" : "facts"} from this chat. `
    + "Your memory lists are hidden, so they are not shown here.";
}

/** "1 message", "12 messages" - the same word in both apps (never "turns"). */
export function messagesWords(n) {
  const count = Number.isInteger(n) && n > 0 ? n : 0;
  return count === 1 ? "1 message" : `${count} messages`;
}

const DAY_NAMES = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function parts(ms, utc) {
  const d = new Date(ms);
  return utc
    ? { y: d.getUTCFullYear(), m: d.getUTCMonth(), day: d.getUTCDate(), wd: d.getUTCDay(),
      h: d.getUTCHours(), min: d.getUTCMinutes() }
    : { y: d.getFullYear(), m: d.getMonth(), day: d.getDate(), wd: d.getDay(),
      h: d.getHours(), min: d.getMinutes() };
}

/**
 * When, the phone's way ("Today 14:05", "Yesterday 09:12", "Sat 12 Sep
 * 18:30", and for another year "Fri 3 Jan 2025"), in this PC's time zone -
 * `utc` for the worked examples only. Both apps, word for word.
 */
export function whenLine(epochSeconds, nowMs = Date.now(), { utc = false } = {}) {
  const t = num(epochSeconds);
  if (t === null || t <= 0) return "";
  const at = parts(t * 1000, utc);
  const now = parts(nowMs, utc);
  const yest = parts(nowMs - 86400000, utc);
  const clock = `${String(at.h).padStart(2, "0")}:${String(at.min).padStart(2, "0")}`;
  const same = (a, b) => a.y === b.y && a.m === b.m && a.day === b.day;
  if (same(at, now)) return `Today ${clock}`;
  if (same(at, yest)) return `Yesterday ${clock}`;
  const day = `${DAY_NAMES[at.wd]} ${at.day} ${MONTH_NAMES[at.m]}`;
  return at.y === now.y ? `${day} ${clock}` : `${day} ${at.y}`;
}

/** A Live session's line: "Live · 12 min · Today 14:05". */
export function liveLine(started, updated, nowMs = Date.now(), opts = {}) {
  const a = num(started);
  const b = num(updated);
  const secs = a !== null && b !== null ? Math.max(0, b - a) : 0;
  const length = secs < 60 ? "under 1 min" : `${Math.round(secs / 60)} min`;
  return `Live · ${length} · ${whenLine(a ?? b, nowMs, opts)}`;
}

/** Section 5's words. The phone says the same (JARVIS-API.md section 18). */
export const SWITCH_LABEL = "Keep chat history on this PC";
export const SWITCH_DETAIL =
  "Your chats, including what you say to Atlas by voice, are kept on this PC, " +
  "encrypted. Nothing is sent anywhere.";
export const OFF_REPLY =
  "Chat history is off. Nothing new is kept. What is already kept stays until you delete it.";
export const ON_REPLY = "Chat history is on.";
export const DENIED_REPLY = "Chat history stays off: the card was denied or ran out of time.";

/** "Delete conversations older than", in the order shown. */
export const KEEP_CHOICES = Object.freeze([
  { days: 0, label: "Never" },
  { days: 30, label: "30 days" },
  { days: 90, label: "90 days" },
  { days: 365, label: "1 year" },
]);

/** One page of the list (the PC's default). */
export const PAGE = 30;

/** Which app a conversation was had in: the row's tag, and its longer
 *  title. The tags are the phone's too (one wording, 2026-09-24). */
export const DEVICE_TAGS = Object.freeze({
  desktop: { tag: "PC", words: "Had in the Atlas bar on this PC." },
  hud: { tag: "HUD", words: "Had in the HUD window on this PC." },
  phone: { tag: "phone", words: "Had on your phone." },
});

/** The row tag for a device; one the PC did not name is "unknown". */
export function deviceTag(device) {
  return DEVICE_TAGS[device] || { tag: "unknown", words: "The PC did not say which app this was had in." };
}

/**
 * How a user turn's words are labelled when they are NOT the owner's own
 * typing or voice. Typed and voice say nothing: they are the usual case, and
 * a label on every line would be noise. Anything the PC does not know
 * (including a missing tag) is "not known where from" - never silence.
 */
export const PROVENANCE_WORDS = Object.freeze({
  typed: "",
  voice: "",
  shared: "shared from another app",
  pasted: "pasted",
  clipboard: "from clipboard",
  picture_caption: "sent with a picture",
  suggestion: "written by the prompt coach",
  voice_unverified: "said aloud, but not confirmed by this PC",
  unknown: "not known where from",
});

/**
 * Who wrote each line of a customer-support chat's record (role "support",
 * jarvis_chat_log.record_support; "Chat with customer support for me").
 * The phone's words too (ChatLog.SUPPORT_WHO).
 */
export const SUPPORT_WHO = Object.freeze({
  support_company: "The company (outside text)",
  support_jarvis: "Sent by Atlas in your name",
  support_owner: "You",
  support_note: "Note",
});

/** The tainted line: under an opened conversation that read outside text,
 *  and the title of each "read outside text" mark. The phone's words too. */
export const TAINT_TITLE =
  "In this conversation Atlas read text that did not come from you - a web " +
  "page, a file, an email or another tool's output - from the marked message on.";

/** Under a question whose answer the PC did not keep (`answer_kept: false`):
 *  a cloud model's answer, or one that did not finish. The PC does not say
 *  which, so neither does this. The phone's ChatLog.NOT_KEPT_LINE. */
export const NOT_KEPT_LINE =
  "Atlas's answer to this was not kept: it came from a cloud model, or it did not finish.";

/* Said with Delete, in both apps (ease-of-use audit 2026-09-27, #7), when
 * there is nothing to offer: the chat taught no fact still in use, or this PC
 * cannot list them. The phone's ChatLog.DELETE_KEEPS_FACTS. Since the chat
 * audit (2026-09-28) it points to "Forget a time frame", not to forgetting
 * "one by one".
 *
 * The words live in `history-actions.js` now (the Gemini ruling of
 * 2026-10-27): the HUD's History sidebar says the same sentence, and a second
 * copy in that file is exactly how the two windows would come to say two
 * things. This re-export keeps every existing importer working. */

/* ── Deleting a chat offers to forget the facts it taught (2026-09-28) ──
 * JARVIS-API.md section 79; the phone's ChatLog, word for word. The list
 * comes from brain_conversation_facts (a read, hidden like every memory
 * list). NOTHING IS TICKED to start with: deleting a chat must never widen
 * into forgetting by itself - the owner ticks each fact to forget. Each
 * ticked fact is then forgotten through the ordinary Forget, one at a time. */

/** Above the list, with how many facts the chat taught. */
export function chatFactsIntro(n) {
  return n === 1
    ? "Atlas learned 1 fact from this chat. It is kept unless you tick it - a ticked fact is forgotten, like Forget in the Brain."
    : `Atlas learned ${n} facts from this chat. They are kept unless you tick them - each ticked fact is forgotten, like Forget in the Brain.`;
}

/** While the memory lists are hidden: the facts are not shown, and kept. */
export function chatFactsHiddenLine(n) {
  return `Atlas learned ${n} ${n === 1 ? "fact" : "facts"} from this chat. `
    + "Your memory lists are hidden, so they are kept. To forget any, show the memory lists first.";
}

/** The Delete button's words, with how many ticked facts go with it. */
export function deleteChatButton(n) {
  if (!n) return "Delete the chat";
  return `Delete the chat and forget ${n} ${n === 1 ? "fact" : "facts"}`;
}

/** The "are you sure?" before deleting, with the ticked facts named. */
export function deleteAndForgetQuestion(c, facts) {
  const n = facts.length;
  if (!n) {
    return `Delete this conversation?\n\n${c.title || "(no title)"}\n\n`
      + `It is removed from this PC. This cannot be undone. ${DELETE_STAYS}`;
  }
  const list = facts.map((f) => `- ${f.text}`).join("\n");
  return `Delete this conversation and forget ${n} ${n === 1 ? "fact" : "facts"}?\n\n`
    + `${c.title || "(no title)"}\n\nForget:\n${list}\n\n`
    + "The chat is removed from this PC and cannot be brought back. A forgotten fact is not used again; it stays in Atlas's history until you erase its words. "
    + DELETE_STAYS_TICKED;
}

/** Delete now raises the PC's own approval card (2026-12-08): the chat stays
 *  until a person approves it, so nothing is said to be deleted yet. */
export function deleteWaitingWords(facts = 0) {
  if (facts) {
    return "Waiting for your OK on the approval card. The chat stays until you approve it. "
      + `The ${facts === 1 ? "fact" : `${facts} facts`} you ticked will be forgotten with it, and not before.`;
  }
  return "Waiting for your OK on the approval card. The chat stays until you approve it, and no facts were forgotten yet.";
}

/** The card was denied, ran out, or could not be used. */
export const DELETE_NOT_DONE = "That conversation was not deleted, and no facts were forgotten.";

/** What happened, in one sentence. */
export function deleteDoneWords({ gone = false, forgot = 0, failed = 0 } = {}) {
  const chat = gone ? "That conversation was already deleted." : "Deleted from this PC.";
  if (!forgot && !failed) return chat;
  const done = forgot ? ` Forgot ${forgot} ${forgot === 1 ? "fact" : "facts"}.` : "";
  const bad = failed
    ? ` ${failed} ${failed === 1 ? "fact" : "facts"} could not be forgotten - try Forget on ${failed === 1 ? "it" : "them"} in the Brain.`
    : "";
  return chat + done + bad;
}

/**
 * brain_conversation_facts's answer, read: {available, facts: [{id, text}],
 * hiddenCount, why}. An older PC (`available: false`) or anything odd is
 * "nothing to offer", and Delete asks exactly as it always did.
 */
export function readChatFacts(v) {
  const o = v && typeof v === "object" ? v : {};
  if (o.available === false) return { available: false, facts: [], hiddenCount: 0, why: text(o.why) };
  const facts = (Array.isArray(o.facts) ? o.facts : [])
    .filter((f) => f && Number.isInteger(f.id) && f.id > 0 && typeof f.text === "string" && f.text.trim())
    .map((f) => ({ id: f.id, text: f.text.trim() }));
  const hiddenCount = o.hidden === true ? Math.max(0, num(o.hidden_count) || 0) : 0;
  return { available: true, facts, hiddenCount, why: "" };
}

const num = (v) => (typeof v === "number" && Number.isFinite(v) ? v : null);
const text = (v) => (typeof v === "string" ? v : "");

/** The words under a user turn, or "" for the owner's own typing or voice. */
export function provenanceWords(tag) {
  const t = text(tag);
  if (Object.prototype.hasOwnProperty.call(PROVENANCE_WORDS, t)) return PROVENANCE_WORDS[t];
  return PROVENANCE_WORDS.unknown;
}

/** The label a keep-days value is shown with; an unknown one is said as it is. */
export function keepLabel(days) {
  const hit = KEEP_CHOICES.find((c) => c.days === days);
  return hit ? hit.label : `${days} days`;
}

/**
 * Whether choosing `to` deletes something now, and so asks first: any
 * limit, when there was none ("Never") or a longer one. Going back to
 * "Never", or to a longer limit, deletes nothing. The phone's
 * `ChatLog.keepNeedsConfirm`.
 */
export function keepNeedsConfirm(from, to) {
  if (!Number.isFinite(to) || to === 0) return false;
  return !Number.isFinite(from) || from === 0 || to < from;
}

/** The question asked (`window.confirm`) before such a change. Both apps. */
export function keepConfirm(to) {
  return `Delete every conversation older than ${keepLabel(to).toLowerCase()} from your PC now, ` +
    `and from then on? This cannot be undone. ${DELETE_STAYS}`;
}

/**
 * The next list read, with the older pages already loaded kept under it.
 * The fresh first page replaces the newest rows; the rows "Load older"
 * brought in stay when they are older than everything on that page (a
 * conversation that moved up is not shown twice). A first page that was
 * not full means there is nothing older, so nothing older is kept.
 * Returns `{rows, more}`.
 */
export function refreshRows(shown, page, pageSize, moreBefore) {
  const fresh = Array.isArray(page) ? page : [];
  const full = fresh.length >= pageSize;
  if (!full) return { rows: fresh, more: false };
  const edge = olderThan(fresh);
  const ids = new Set(fresh.map((c) => c.id));
  const older = (Array.isArray(shown) ? shown : []).filter(
    (c) => !ids.has(c.id) && edge !== null && c.updated !== null && c.updated < edge
  );
  return { rows: [...fresh, ...older], more: older.length ? moreBefore : true };
}

/**
 * `GET /api/history`'s answer, read. `available: false` is an older backend
 * (Rust answers `{available: false, why}` for a 404). `hidden` is "Windows
 * Hello for memory lists and chat history" holding the list back (Rust
 * took the conversations out, and kept how many there were).
 */
export function readHistory(answer) {
  const a = answer && typeof answer === "object" ? answer : {};
  if (a.available === false) {
    return { available: false, why: text(a.why).trim(), conversations: [] };
  }
  const list = Array.isArray(a.conversations) ? a.conversations : [];
  const enabled = a.enabled === true;
  return {
    available: true,
    why: "",
    enabled,
    // Recording only when the PC says so: a missing field is not "yes".
    recording: a.recording === true,
    whyNot: text(a.why_not).trim(),
    waiting: a.waiting === true,
    keepDays: num(a.keep_days) ?? 0,
    // The undo window for deleting a chat (section 18.11): 0, 10 or 60. A PC
    // older than it does not say, and deletes at once, so 0 then.
    undoMinutes: [0, 10, 60].includes(num(a.undo_minutes)) ? num(a.undo_minutes) : 0,
    encrypted: a.encrypted === true,
    hidden: a.hidden === true,
    hiddenCount: num(a.hidden_count) ?? 0,
    conversations: list
      .filter((c) => c && typeof c.id === "string" && c.id)
      .map((c) => ({
        id: c.id,
        title: text(c.title).trim(),
        started: num(c.started),
        updated: num(c.updated),
        turns: num(c.turns) ?? 0,
        device: text(c.device),
        hasVoice: c.has_voice === true,
        tainted: c.tainted === true,
        kind: readKind(c.kind),
        project: text(c.project) || null,
        // Chat tags (docs/CHAT-TAGS-DESIGN.md): the tag's id, or null when
        // untagged - and from a PC that has no tags yet.
        tagId: Number.isInteger(c.tag_id) && c.tag_id > 0 ? c.tag_id : null,
        // Put away from the live list (the owner's ask of 2026-10-29). The
        // PC always sends it on a conversation row; an older PC sends nothing,
        // and its chats are all live (`false`).
        archived: c.archived === true,
        // Pinned to the top (the pin, 2026-10-27 - JARVIS-API.md section
        // 18.3). The row itself has no Pin button in this window; the card
        // "About this conversation" says it, so the flag is read here rather
        // than dropped. An older PC sends nothing, which reads as not pinned.
        pinned: c.pinned === true,
      })),
  };
}

/** A row's kind; anything the PC did not send (an older PC) is a chat. */
export function readKind(kind) {
  return KINDS.includes(kind) ? kind : "chat";
}

/** `GET /api/history/conversation`'s answer, read. */
export function readConversation(answer) {
  const a = answer && typeof answer === "object" ? answer : {};
  const turns = Array.isArray(a.turns) ? a.turns : [];
  const kind = readKind(a.kind);
  // An older PC sends no `continuable`: what it kept is a chat, unless a
  // row says it is a support or chatbot record.
  const others = turns.some((t) => t && (t.role === "support" || t.role === "chatbot"));
  const continuable = typeof a.continuable === "boolean"
    ? a.continuable : CONTINUABLE.includes(kind) && !others;
  return {
    id: text(a.id),
    title: text(a.title).trim(),
    tainted: a.tainted === true,
    kind,
    started: num(a.started),
    updated: num(a.updated),
    continuable,
    continueWhy: continuable ? "" : text(a.continue_why).trim() || CONTINUE_WHY[kind] || CONTINUE_WHY.support,
    // "Fork from here": only the PC's explicit `true` offers the button; an
    // older PC sends neither field, so nothing is offered and nothing said.
    forkable: a.forkable === true,
    // Branch chats (JARVIS-API section 18.12).
    branchOf: a.branch_of && typeof a.branch_of === "object" && a.branch_of.id
      ? { id: String(a.branch_of.id), title: text(a.branch_of.title), fresh: Number(a.branch_of.new) || 0 }
      : null,
    mergedBack: Number(a.merged_back) || 0,
    forkWhy: a.forkable === true ? "" : typeof a.forkable === "boolean" ? text(a.fork_why).trim() || FORK_NO : "",
    // Whether the PC keeps this chat put away (2026-10-29). The conversation
    // read carries it too; only the PC's `true` says so, and an older PC sends
    // nothing.
    archived: a.archived === true,
    // "New section here": only the PC's explicit `true` offers the button; an
    // older PC sends none of the three, so nothing is drawn.
    marks: readMarks(a.marks),
    markable: a.markable === true,
    markWhy: typeof a.mark_why === "string" ? a.mark_why.trim() : "",
    // Pinned messages (section 18.8): the turn numbers pinned in this chat.
    // An older PC sends none, so nothing reads as pinned.
    pinnedTurns: readPinnedTurns(a.pinned_turns),
    turns: turns
      .filter((t) => t && (t.role === "user" || t.role === "assistant" || t.role === "support"
        || t.role === "chatbot"))
      .map((t) => ({
        role: t.role,
        // Atlas Live's side-talk marker, in a chat kept before side remarks
        // stopped being kept at all (the owner's answer of 2026-09-28): shown
        // as "(not for Atlas)", never the raw marker (live-rules.js).
        text: t.role === "assistant" && isSideTalk(text(t.text)) ? SEEN.not_for_me : text(t.text),
        at: num(t.at),
        // Only user turns carry one. Missing on a user turn is "unknown".
        provenance: t.role === "user" ? text(t.provenance) || "unknown"
          : t.role === "support" ? text(t.provenance) || "support_note"
            : t.role === "chatbot" ? text(t.provenance) || "chatbot_note" : "",
        readOutside: t.read_outside === true,
        // The turn's number, what "Fork from here" sends as `upto`.
        idx: Number.isInteger(t.idx) && t.idx >= 0 ? t.idx : null,
        // Only the PC's "false" says so; an older PC sends nothing.
        answerKept: t.answer_kept !== false,
      })),
  };
}

/**
 * The next page added under the rows already shown. A conversation that
 * moved (it got a new turn, so it is newer now) is not shown twice.
 */
export function addPage(rows, page) {
  const seen = new Set(rows.map((r) => r.id));
  return [...rows, ...page.filter((c) => !seen.has(c.id))];
}

/** The `before` for "Load older": the oldest `updated` shown, or null. */
export function olderThan(rows) {
  const times = rows.map((r) => r.updated).filter((t) => t !== null);
  return times.length ? Math.min(...times) : null;
}

/** When, in plain words: "just now", "5 min ago", "3 h ago", or the date
 *  with its weekday ("Tue 22 Sept 2026"). The Brain's memory lists still use
 *  it; History itself uses the phone's whenLine since the chat audit
 *  (2026-09-28), so a chat's date and time read the same in both apps. */
export function whenWords(epochSeconds, nowMs = Date.now()) {
  const t = num(epochSeconds);
  if (t === null || t <= 0) return "";
  const s = Math.max(0, Math.round(nowMs / 1000 - t));
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  const d = new Date(t * 1000);
  const day = d.toLocaleDateString("en-GB", { weekday: "short" });
  const date = d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
  return `${day} ${date}`;
}

/** One row's meta line: when it was last added to, and how many messages -
 *  a Live session's length and start first ("Live · 12 min · Today 14:05"). */
export function rowMeta(c, nowMs = Date.now(), opts = {}) {
  const lead = c.kind === "live" ? liveLine(c.started, c.updated, nowMs, opts)
    : whenLine(c.updated ?? c.started, nowMs, opts);
  return [lead, messagesWords(c.turns)].filter(Boolean).join(" · ");
}

/* ==========================================================================
   "About this conversation" - the one compact card a History row opens.

   The owner's ask of 2026-11-15: "does chat history have in both jarvis
   desktop and app have an info menu that i can click show (or a symbol or
   something) on each conversation that i can look at? that includes info like
   if the chat was on which device (phone or laptop) and more? without this
   being overwhelming". The answer is a small "i" on each row and this card
   behind it: the row's OWN facts, one line each, and nothing the row does not
   carry - a chat with no voice, no taint, no tag, no pin and no archive says
   only its device, its two dates and its message count.

   The words live HERE, not in brain.js, because the phone shows the same card
   with the same words (jarvis-client; the phone half mirrors these strings
   exactly), and because a Node suite can pin every line without a browser.
   The builder reuses `deviceTag`, `messagesWords` and `whenLine` above - the
   row's and the phone's own wording - rather than a second copy of any.

   WHY THE TAG HAS A SWITCH. A tag's NAME is only known when this window may
   read the tag list at all: while "Hide memory lists and chat history" (or App
   lock) is on, the PC sends no tag names and this window must not imply one,
   so `tagsKnown: false` leaves the line out entirely rather than say "not
   filed" about a chat it cannot see the filing of. With the list readable,
   every row says which it is: "Filed under: Work" or "Not filed under a tag."

   NO DOM, NO IMPORTS: pure, so the test pins the words with no page.
   ========================================================================== */

/** The card's heading and its one button, word for word in both apps. */
export const INFO_TITLE = "About this conversation";
export const INFO_CLOSE = "Close";
/** The two dates, each one label plus the PC's own time words. */
export const INFO_STARTED = "Started: ";
export const INFO_USED = "Last used: ";
/** Said only when the row carries the mark it describes. */
export const INFO_VOICE = "Some of it was said aloud.";
export const INFO_OUTSIDE =
  "It read text that did not come from you: a web page, a file, an email or another tool's output.";
export const INFO_PIN = "Pinned to the top.";
export const INFO_ARCHIVE = "In Archived.";
/** The tag line, filed or not (both apps). */
export const INFO_TAG_FILED = "Filed under: ";
export const INFO_TAG_NONE = "Not filed under a tag.";
/** In place of a date the PC did not send - never a guess, never silence. */
export const INFO_NODATE = "The PC did not say when.";

/** "Filed under: Work" - the tag's name as the PC spells it, never re-worded. */
export function filedUnderWords(name) {
  return `${INFO_TAG_FILED}${text(name).trim()}`;
}

/**
 * The card for ONE conversation row: `{ title, close, lines }`.
 *
 * `lines` is exactly the facts the row holds, in the order the card shows
 * them: the device, "Started", "Last used" (left out when it is the same
 * minute as Started), the message count, then only the marks it has - said
 * aloud, read outside text, the tag, pinned, archived. Nothing is fetched and
 * nothing is written: the row already holds all of it.
 *
 * `nowMs` is the clock `whenLine` reads ("Today 14:05"); tests pass it so the
 * words do not drift with the day. `tagName`/`tagsKnown` decide the tag line -
 * see the block comment above.
 */
export function chatInfoCard(c, nowMs = Date.now(), { tagName = "", tagsKnown = false } = {}) {
  const row = c && typeof c === "object" ? c : {};
  const started = whenLine(row.started, nowMs);
  const used = whenLine(row.updated, nowMs);
  const lines = [
    deviceTag(row.device).words,
    `${INFO_STARTED}${started || INFO_NODATE}`,
  ];
  // One line per fact: a chat used in the minute it started has ONE time, not
  // the same words twice under two labels.
  if (used !== started) lines.push(`${INFO_USED}${used || INFO_NODATE}`);
  lines.push(messagesWords(row.turns));
  if (row.hasVoice === true) lines.push(INFO_VOICE);
  if (row.tainted === true) lines.push(INFO_OUTSIDE);
  if (tagsKnown) lines.push(text(tagName).trim() ? filedUnderWords(tagName) : INFO_TAG_NONE);
  if (row.pinned === true) lines.push(INFO_PIN);
  if (row.archived === true) lines.push(INFO_ARCHIVE);
  return { title: INFO_TITLE, close: INFO_CLOSE, lines };
}

/**
 * The line that says why nothing new is being kept although the switch is
 * on, or "". The PC's own `why_not` is shown as it is - "plainly", section
 * 4 - with a plain fallback when it sent none. With the switch off, the
 * switch already says so, and a second "it is off" would only be noise.
 */
export function notRecordingLine(v) {
  if (!v || !v.available || v.recording || !v.enabled) return "";
  return v.whyNot || "Nothing new is being kept right now, and the PC did not say why.";
}

/**
 * The confirm shown before deleting ONE conversation (brain.js asks it with
 * `window.confirm`, like Forget on a fact). Composed by `history-actions.js`
 * so the HUD's sidebar says the SAME three sentences in its own box - it
 * cannot use `window.confirm`, and a second copy of these words is how the two
 * windows would come to say two things.
 */
export function deleteQuestion(c, note = "", minutes = 0) {
  return deleteWords(c.title, note, minutes);
}

/**
 * What a `keep_days` change did, from the PC's reply: how many were deleted
 * by it (`deleted`), or the PC's own `message` when it sent one.
 */
export function keepReply(days, out) {
  const said = out && text(out.message).trim();
  if (said) return said;
  const n = out && num(out.deleted);
  const label = keepLabel(days);
  if (days === 0) return "Conversations are kept until you delete them.";
  const rule = `Conversations older than ${label.replace(/^1 year$/, "a year")} are deleted.`;
  if (n === null) return rule;
  return n === 0
    ? `${rule} None were old enough to go yet.`
    : `${rule} ${n} ${n === 1 ? "was" : "were"} deleted just now.`;
}

/* ==========================================================================
   "Search what was said" and "Find in this chat" (JARVIS-API.md section 71;
   the owner's choice of 2026-09-28, under their answer of 2026-09-27: "A
   search box in History for the owner's own old chats is allowed now
   (shown on screen only; nothing saved, nothing handed to the AI)").

   The search box asks the PC (`brain_history_search`), which opens each
   kept conversation in memory for that one search and keeps nothing. This
   window keeps nothing either: the words typed are not stored anywhere, and
   the results are dropped when the box is cleared. "Find in this chat" is
   done here, over the conversation already open - it asks the PC nothing.
   The phone says the same words (net/ChatLog.kt).
   ========================================================================== */

export const SEARCH_PLACEHOLDER = "Search what was said…";
export const SEARCH_LABEL = "Search what was said in your chats";
/** Under the box while a search is shown. */
export const SEARCH_NOTE =
  "Searched on your PC, in your kept chats only. Nothing is saved and nothing is sent to the AI.";
export const SEARCHING = "Searching…";
export const SEARCH_NONE = "No kept conversation has all of those words.";
/** An older PC: the box narrows the loaded list by title, and says so. The
 *  Rust sends this sentence (brain/history.rs SEARCH_UPDATE). */
export const TITLES_ONLY =
  "This PC's Atlas can only search titles. To search what was said, update it by running " +
  "apply-patches.ps1 on the PC.";
/** The shortest search sent to the PC; a shorter one filters titles only. */
export const SEARCH_MIN = 2;

export const FIND_LABEL = "Find in this chat";
export const FIND_PLACEHOLDER = "Find in this chat…";
export const FIND_NONE = "Not in this chat.";

/** "Found in 3 messages", or "" when the PC gave no count. */
export function hitsWords(n) {
  if (!Number.isFinite(n) || n <= 0) return "";
  return `found in ${n} ${n === 1 ? "message" : "messages"}`;
}

/** "3 of 7", "1 match", or the "not in this chat" line. */
export function findCountWords(current, total) {
  if (!total) return FIND_NONE;
  if (total === 1) return "1 match";
  return `${current + 1} of ${total}`;
}

/** The last line under the results: more than shown, or stopped early. */
export function searchMoreWords(v) {
  if (!v) return "";
  if (v.more) return "Showing the newest matches only. Add another word to narrow it down.";
  if (v.partial) {
    return `Stopped after the newest ${v.searched} conversations to stay quick. ` +
      "Add another word to narrow it down.";
  }
  return "";
}

function readParts(parts) {
  return (Array.isArray(parts) ? parts : [])
    .filter((p) => p && typeof p.text === "string")
    .map((p) => ({ text: p.text, hit: p.hit === true }));
}

/**
 * `GET /api/history/search`'s answer, read. `available: false` is an
 * older PC (Rust answers `{available: false, why}` for a 404 or 501).
 * `queryOk: false` is a search the PC would not run (too short or too
 * long), with its sentence in `why`.
 */
export function readSearch(answer) {
  const a = answer && typeof answer === "object" ? answer : {};
  if (a.available === false) {
    return { available: false, why: text(a.why).trim() || TITLES_ONLY, conversations: [] };
  }
  const list = Array.isArray(a.conversations) ? a.conversations : [];
  return {
    available: true,
    queryOk: a.query_ok !== false,
    why: text(a.why).trim(),
    whyNot: text(a.why_not).trim(),
    more: a.more === true,
    partial: a.partial === true,
    searched: num(a.searched) ?? 0,
    conversations: list
      .filter((c) => c && typeof c.id === "string" && c.id)
      .map((c) => {
        const s = c.snippet && typeof c.snippet === "object" ? c.snippet : {};
        return {
          id: c.id,
          title: text(c.title).trim(),
          started: num(c.started),
          updated: num(c.updated),
          turns: num(c.turns) ?? 0,
          device: text(c.device),
          hasVoice: c.has_voice === true,
          tainted: c.tainted === true,
          // The kind, so a search result is tagged like a list row, and
          // deleting a support record from one still asks its own question
          // (the second chat audit, 2026-09-28, desktop worst-three #2).
          kind: readKind(c.kind),
          project: text(c.project) || null,
          tagId: Number.isInteger(c.tag_id) && c.tag_id > 0 ? c.tag_id : null,
          // Search still finds archived chats (the PC did not narrow it), so
          // each result says whether it is put away - and then is not carried
          // on from here (2026-10-29). A result keeps its pin too, so the
          // card says the same thing about a chat found either way.
          archived: c.archived === true,
          pinned: c.pinned === true,
          hits: num(c.hits) ?? 0,
          snippet: {
            role: ["user", "assistant", "title"].includes(s.role) ? s.role : "user",
            at: num(s.at),
            before: s.before === true,
            after: s.after === true,
            parts: readParts(s.parts),
          },
        };
      }),
  };
}

/**
 * Draws a snippet's parts into `box`: plain text, and each matched word in
 * a `<mark>`. Text only (`el` sets `textContent`), so nothing the PC sends
 * becomes markup. "…" where the PC cut the message.
 */
export function renderSnippet(box, snippet, { el }) {
  box.replaceChildren();
  const who = snippet.role === "assistant" ? "Atlas: " : snippet.role === "title" ? "" : "You: ";
  if (who) box.append(el("span", "search-who", who));
  if (snippet.before) box.append("…");
  for (const p of snippet.parts) {
    box.append(p.hit ? el("mark", "search-hit", p.text) : document.createTextNode(p.text));
  }
  if (snippet.after) box.append("…");
}

/** The words to find, as one pattern: each word of `needle`, any case. */
function findPattern(needle) {
  const words = String(needle || "").trim().split(/\s+/).filter((w) => w.length >= 1);
  if (!words.length) return null;
  const escaped = words
    .sort((a, b) => b.length - a.length)
    .map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  return new RegExp(escaped.join("|"), "giu");
}

/**
 * Where `needle`'s words are in an open conversation: `[{turn, start,
 * end}]`, in reading order. Any of the words counts (the search found the
 * conversation because every word is SOMEWHERE in it; each place is worth
 * stepping to). Offsets are into each turn's text as the PC sent it.
 */
export function findMatches(conv, needle) {
  const rx = findPattern(needle);
  if (!rx || !conv || !Array.isArray(conv.turns)) return [];
  const out = [];
  conv.turns.forEach((t, turn) => {
    const s = text(t.text);
    rx.lastIndex = 0;
    let m;
    while ((m = rx.exec(s)) !== null) {
      if (!m[0].length) { rx.lastIndex += 1; continue; }
      out.push({ turn, start: m.index, end: m.index + m[0].length });
    }
  });
  return out;
}

/** One turn's text with its matches marked; the current one is `.find-current`. */
function markedText(el, s, matches, current) {
  const p = el("p", "history-text");
  if (!matches.length) {
    p.textContent = s;
    return p;
  }
  let at = 0;
  for (const m of matches) {
    if (m.start > at) p.append(document.createTextNode(s.slice(at, m.start)));
    const mark = el("mark", m === current ? "find-hit find-current" : "find-hit", s.slice(m.start, m.end));
    p.append(mark);
    at = m.end;
  }
  if (at < s.length) p.append(document.createTextNode(s.slice(at)));
  return p;
}

/**
 * Draws one conversation, read-only, into `box`. `helpers.el` is brain.js's
 * text-only element builder; `helpers.onCopy(text, button)`, when given,
 * puts a Copy on each of Atlas's answers. `find`, when given, is
 * `{matches, current}` from findMatches(): those places are marked, the
 * current one apart.
 *
 * Atlas's answers (and a chatbot record's lines) are drawn from their
 * markdown with the bar's own renderer (markdown.js: everything escaped
 * first, links made plain words - deep.js renderAnswer), so History shows
 * what the bar showed, not "**" and "#". While "Find in this chat" has
 * words in it, the words are shown plain, with the matches marked.
 */
export function renderTranscript(box, conv, { el, onCopy = null, onReadMine = null, onReadMinePaint = null, fork = null, mark = null, pick = null, pin = null }, find = null) {
  box.replaceChildren();
  if (conv.tainted) {
    box.append(el("p", "history-taint-note",
      conv.kind === "support" ? TAINT_SUPPORT
        : conv.kind === "chatbot" || conv.kind === "compare" ? TAINT_CHATBOT : TAINT_TITLE));
  }
  if (!conv.turns.length) {
    box.append(el("p", "empty", "Nothing was kept from this conversation."));
    return;
  }
  const matches = find && Array.isArray(find.matches) ? find.matches : [];
  const current = matches.length ? matches[Math.max(0, Math.min(matches.length - 1, find.current || 0))] : null;
  // "read outside text" belongs to the ANSWER that read it, not to the
  // owner's own question beside "You" (desktop C1): each user turn that read
  // outside text marks the answer after it, or itself when there is none.
  const markAt = new Set();
  conv.turns.forEach((t, i) => {
    if (t.role === "user" && t.readOutside) {
      markAt.add(conv.turns[i + 1] && conv.turns[i + 1].role === "assistant" ? i + 1 : i);
    }
  });
  const list = el("ol", "history-turns");
  conv.turns.forEach((t, index) => {
    const item = el("li", "history-turn");
    item.dataset.role = t.role;
    // Branch chats: a tick box beside each message while picking.
    if (pick && (t.role === "user" || t.role === "assistant") && Number.isInteger(t.idx)) {
      const label = el("label", "history-pick");
      const tick = el("input");
      tick.type = "checkbox";
      tick.checked = pick.picked.has(t.idx);
      tick.dataset.fkey = `pick:${conv.id}:${t.idx}`;
      tick.addEventListener("change", () => pick.onToggle(t.idx, tick.checked));
      label.append(tick, el("span", "", t.role === "user" ? "Pick this question" : "Pick this answer"));
      item.append(label);
    }
    // A section break sits ABOVE its turn: a heading landmark with its own
    // Remove (the same tap, both directions).
    if (mark && Number.isInteger(t.idx) && mark.marks.includes(t.idx)) {
      const brk = el("div", "history-section-break");
      brk.setAttribute("role", "heading");
      brk.setAttribute("aria-level", "3");
      brk.dataset.idx = String(t.idx);
      brk.append(el("span", "history-section-break-text", MARK_DIVIDER));
      const rm = el("button", "btn ghost small history-newsection-remove", mark.busy ? MARK_BUSY : MARK_REMOVE);
      rm.type = "button";
      rm.dataset.fkey = `unmark:${conv.id}:${t.idx}`;
      rm.setAttribute("aria-label", MARK_REMOVE);
      if (typeof mark.decorate === "function") mark.decorate(rm);
      if (mark.busy) rm.disabled = true;
      rm.addEventListener("click", () => mark.onMark(t.idx, false));
      brk.append(rm);
      item.append(brk);
    }
    const head = el("div", "history-turn-head");
    const support = t.role === "support";
    const chatbot = t.role === "chatbot";
    head.append(el("span", "history-who", support
      ? SUPPORT_WHO[t.provenance] || SUPPORT_WHO.support_note
      : chatbot ? CHATBOT_WHO[t.provenance] || CHATBOT_WHO.chatbot_note
        : t.role === "user" ? "You" : "Atlas"));
    const when = whenLine(t.at);
    if (when) head.append(el("span", "history-when", when));
    const from = t.role === "user" ? provenanceWords(t.provenance) : "";
    if (from) head.append(el("span", "history-from", from));
    // A support chat's record is outside text as a whole (its taint note
    // says so above); only the company's own lines carry the mark - and a
    // chatbot record's replies and summary.
    const marked = support ? t.provenance === "support_company"
      : chatbot ? t.provenance === "chatbot_reply" || t.provenance === "chatbot_summary" : true;
    const outsideHere = support || chatbot ? t.readOutside && marked : markAt.has(index);
    if (outsideHere) {
      const mark = el("span", "history-mark history-mark-taint", "read outside text");
      mark.title = TAINT_TITLE;
      head.append(mark);
    }
    const answer = t.role === "assistant";
    if (answer && typeof onCopy === "function" && text(t.text).trim()) {
      const copy = el("button", "btn ghost small history-copy", COPY);
      copy.type = "button";
      copy.title = COPY_TITLE;
      copy.addEventListener("click", () => onCopy(text(t.text), copy));
      head.append(copy);
    }
    // "Read aloud" on the owner's own messages (read-mine.js).
    if (t.role === "user" && typeof onReadMine === "function" && text(t.text).trim()) {
      const say = el("button", "btn ghost small history-readmine", "Read aloud");
      say.type = "button";
      const key = `${conv.id}:${t.idx ?? index}`;
      say.addEventListener("click", () => onReadMine(text(t.text), say, key));
      if (typeof onReadMinePaint === "function") onReadMinePaint(say, key);
      head.append(say);
    }
    // "Fork from here" on the owner's messages and on Atlas's kept answers.
    if (fork && fork.forkable && (t.role === "user" || t.role === "assistant") && t.idx !== null
      && t.idx !== undefined) {
      const busyHere = fork.busy && fork.busy.idx === t.idx;
      const fb = el("button", "btn ghost small history-fork", busyHere ? FORK_BUSY : FORK);
      fb.type = "button";
      fb.dataset.fkey = `fork:${conv.id}:${t.idx}`;
      fb.dataset.title = FORK_TITLE;
      fb.title = FORK_TITLE;
      fb.setAttribute("aria-label", busyHere ? FORK_BUSY : forkLabel(t.role));
      if (fork.busy) fb.dataset.busy = "true";
      if (typeof fork.decorate === "function") fork.decorate(fb);
      if (fork.busy) fb.disabled = true;
      fb.addEventListener("click", () => fork.onFork(t.idx, fb));
      head.append(fb);
    }
    // "New section here" on the owner's own messages, when the PC says the
    // chat is markable (10 or more messages, a chat or Live session).
    if (mark && mark.markable && markOffered(true, t.role, t.idx, mark.marks)) {
      const busyHere = mark.busy && mark.busy.idx === t.idx;
      const mb = el("button", "btn ghost small history-newsection", busyHere ? MARK_BUSY : MARK);
      mb.type = "button";
      mb.dataset.fkey = `mark:${conv.id}:${t.idx}`;
      mb.setAttribute("aria-label", busyHere ? MARK_BUSY : MARK_LABEL);
      if (typeof mark.decorate === "function") mark.decorate(mb);
      if (mark.busy) mb.disabled = true;
      mb.addEventListener("click", () => mark.onMark(t.idx, true));
      head.append(mb);
    }
    // Pinned messages (section 18.8): "Pinned" beside a pinned turn, and one
    // Pin / Unpin on every kept message - the owner's and Atlas's alike.
    if (pin && pinOffered(t.role, t.idx)) {
      const on = pin.pinned.includes(t.idx);
      if (on) head.append(el("span", "history-mark history-mark-pinned", PINNED_MARK));
      const busyHere = pin.busy && pin.busy.idx === t.idx;
      const pb = el("button", "btn ghost small history-pin", busyHere ? PIN_BUSY : on ? UNPIN : PIN);
      pb.type = "button";
      pb.dataset.fkey = `${on ? "unpin" : "pin"}:${conv.id}:${t.idx}`;
      pb.setAttribute("aria-pressed", on ? "true" : "false");
      pb.setAttribute("aria-label", on ? "Unpin this message" : "Pin this message");
      if (typeof pin.decorate === "function") pin.decorate(pb);
      if (pin.busy) pb.disabled = true;
      pb.addEventListener("click", () => pin.onPin(t.idx, !on));
      head.append(pb);
    }
    item.append(head);
    // The turn's own number, so an opened pin can be scrolled to.
    if (Number.isInteger(t.idx)) item.dataset.idx = String(t.idx);
    const mine = matches.filter((m) => m.turn === index);
    if ((answer || chatbot) && !mine.length && !(find && find.needle)) {
      const body = el("div", "history-text history-md");
      renderAnswer(body, text(t.text));
      item.append(body);
    } else {
      item.append(markedText(el, text(t.text), mine, current));
    }
    if (t.role === "user" && t.answerKept === false) {
      item.append(el("p", "history-not-kept", NOT_KEPT_LINE));
    }
    list.append(item);
  });
  box.append(list);
}
