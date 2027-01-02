/**
 * The conversation so far, which the quickbar sends along with each question.
 *
 * The quickbar used to send the newest question alone (plus any note or
 * clipboard context for that one turn). Nothing in this repository shows the
 * backend keeping a conversation of its own - requests carry no conversation
 * id, and every backend patch that touches `/api/chat` works on the
 * `messages` array the client sent - so a follow-up reached the model with
 * nothing before it. The HUD window's page already sends its own history
 * (`jarvis_hud.html`, `S.messages.slice(-12)`); this brings the quickbar, and
 * the phone (`jarvis-client/.../net/ChatHistory.kt`), in line. (Since chat
 * history on the PC, section 18, requests DO carry a `conversation_id` - but
 * only so the PC can file what it records; the model still gets only the
 * `messages` sent, so this window's history is still what a follow-up needs.)
 *
 * What is kept: pairs of (the question as sent, the whole answer), plain
 * text, for answers that finished, and where each question's words came
 * from (its `provenance`, below). No system turns, no screenshots, no tool
 * output, no approvals, no ids. A past answer that says "I have proposed
 * that" is only words; approvals are decided by id and nowhere else.
 *
 * Where the words came from (JARVIS-API.md section 18, "Chat history").
 * Every user turn carries a `provenance` - "typed", "voice", "clipboard",
 * "pasted", "picture_caption" - and it is KEPT with the turn and sent again
 * with it on every later request. It used to be plain strings here, so a tag
 * would have fallen off one turn later and the PC could not have told the
 * owner's own words from text pasted in. A turn with no tag is sent with
 * none, which the PC reads as "unknown" and treats as not the owner's own
 * words (fail closed).
 *
 * Which conversation: `newConversationId()` makes the id each request
 * carries as `conversation_id`. A new one on "New conversation", when the
 * chat is cleared (Esc), and when the app starts - so the PC's History list
 * shows one entry per conversation, not one per day.
 *
 * Where: in this window's memory only. Never written to disk. Cleared by
 * "New conversation" and by dismissing the window with Esc - the same moment
 * the answer card itself is cleared.
 *
 * How much. These limits were set for a 16,384-token model
 * (jarvis-primary.Modelfile): 2,048 for the answer, 250 for the SYSTEM
 * prompt and the chat template, 400 for the recalled-facts block, 2,600 for
 * what was then a 13-tool list, and 3,000 for the new question, which left
 * about 8,000. History gets at most MAX_CHARS = 18,000 characters - 6,000
 * tokens even at a pessimistic 3 characters per token - and at most
 * MAX_EXCHANGES = 10 pairs.
 *
 * What is true now (checked 2026-12-13): the everyday lane runs at 196,608
 * tokens (scripts/start-lane.ps1 -ContextLength), and the full tool list is
 * 99 tools, 83,367 characters of JSON, about 27,700 tokens - so the old
 * 2,600 is no longer what the tools cost, and the old 16,384 is no longer the
 * window. The limits here still fit comfortably; they are only far smaller
 * than the window allows. Raising them is the owner's decision (context-size
 * review, weak spot 3), so they are unchanged.
 *
 * When it outgrows either limit, the oldest pairs go until it is down to
 * KEEP_EXCHANGES and KEEP_CHARS, not just one: the model re-reads its whole
 * prompt whenever the START of it changes (Ollama reuses what it has already
 * read only up to the first difference), which costs about 3 seconds at 6,000
 * tokens on this card. Dropping several at once means the start then stays
 * put for several turns. A message is never cut in half.
 *
 * GROWN WITH THE WINDOW (2026-12-13). The everyday lane now loads 196,608
 * tokens, so the ceiling is 60 pairs and 180,000 characters (40 and 120,000
 * after a trim). The PC keeps the owner's own number of them ("Earlier
 * questions Atlas re-reads", 30 unless changed, in Settings -> Limits, chat or
 * Atlas Live; backend/jarvis_agent.py cap_history) and then fits what is left
 * to the loaded window. The budget arithmetic above is the history of these
 * numbers, kept so the reasoning can be followed.
 *
 * These are an UPPER bound. The model really loaded may have far less room
 * (4,096 tokens unless jarvis-primary is the one loaded), so the PC asks
 * Ollama what it has and trims the oldest turns to fit before sending
 * (backend/jarvis_agent.py fit_messages, chat-stream.patch). Only the PC can
 * know that number.
 *
 * Mirrors ChatHistory.kt number for number. Change one, change both.
 */

export const MAX_EXCHANGES = 60;

/**
 * The tags the PC knows (section 18). "shared" is the phone's Share sheet
 * and never comes from this app; it is listed so the list is the whole list.
 */
export const PROVENANCE = Object.freeze([
  "typed",
  "voice",
  // Said while Atlas Live runs with no trained voice: nobody checked who.
  "voice_unverified",
  "shared",
  "clipboard",
  "pasted",
  "picture_caption",
  // The prompt coach wrote some or all of the words (2026-12-23).
  "suggestion",
]);

/** `tag` if the PC knows it, else null - sent as no tag at all ("unknown"). */
export function knownProvenance(tag) {
  return PROVENANCE.includes(tag) ? tag : null;
}

/**
 * A fresh conversation id: 8-64 characters of [A-Za-z0-9_-], which is what
 * the PC accepts (anything else it ignores). A random UUID where the page
 * has one, else 32 random hex characters - never `Math.random`, so two
 * windows cannot pick the same id.
 */
export function newConversationId(cryptoImpl = globalThis.crypto) {
  if (cryptoImpl && typeof cryptoImpl.randomUUID === "function") {
    return cryptoImpl.randomUUID();
  }
  const bytes = new Uint8Array(16);
  cryptoImpl.getRandomValues(bytes);
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

/** What the PC accepts as a conversation id (section 18). */
export const CONVERSATION_ID = /^[A-Za-z0-9_-]{8,64}$/;
export const MAX_CHARS = 180000;
export const KEEP_EXCHANGES = 40;
export const KEEP_CHARS = 120000;

/** Total characters in a window of `{ question, answer }` pairs. */
export function historyChars(window) {
  return window.reduce((n, ex) => n + ex.question.length + ex.answer.length, 0);
}

function fits(window, maxExchanges, maxChars) {
  return window.length <= maxExchanges && historyChars(window) <= maxChars;
}

function isBlank(text) {
  return typeof text !== "string" || !text.trim();
}

/**
 * `window` with one more finished turn on the end, trimmed if it has grown
 * past the limits. Never changes `window` itself. A blank question or answer
 * is not a turn worth replaying, so `window` comes back unchanged.
 *
 * `provenance` is where the question's words came from; it stays with the
 * pair for as long as the pair is kept. A tag the PC does not know is kept
 * as none.
 *
 * The newest pair is the last to go: it is kept alone if it is bigger than
 * KEEP_CHARS but inside MAX_CHARS, and dropped only when it is too big to
 * send at all.
 */
export function commitExchange(window, question, answer, provenance) {
  if (isBlank(question) || isBlank(answer)) return window;
  const tag = knownProvenance(provenance);
  const next = [...window, tag ? { question, answer, provenance: tag } : { question, answer }];
  if (fits(next, MAX_EXCHANGES, MAX_CHARS)) return next;
  while (next.length > 1 && !fits(next, KEEP_EXCHANGES, KEEP_CHARS)) next.shift();
  return fits(next, MAX_EXCHANGES, MAX_CHARS) ? next : [];
}

/**
 * The window as OpenAI-shaped messages, oldest first: a user turn and an
 * assistant turn per pair, `role` and `content` only - plus, on a user turn,
 * the `provenance` it was first sent with. The PC takes that tag off before
 * anything reaches a model. The caller puts the new question (and any
 * system turns that belong to it alone) after these.
 */
export function historyMessages(window) {
  const out = [];
  for (const ex of window) {
    out.push(userMessage(ex.question, ex.provenance));
    out.push({ role: "assistant", content: ex.answer });
  }
  return out;
}

/** One user turn, with its tag when it has one the PC knows. */
export function userMessage(content, provenance) {
  const tag = knownProvenance(provenance);
  return tag ? { role: "user", content, provenance: tag } : { role: "user", content };
}

/* ==========================================================================
   The chat audit (2026-09-28) and the owner's decisions "Chats, after the
   chat audit" (CLAUDE.md): "Continue this chat", and a new conversation
   after 30 quiet minutes. The phone's ChatHistory.kt does the same, and
   both are held to the worked examples tools/gen_history_cases.py writes
   (tests/fixtures/history-cases.json).
   ========================================================================== */

/** A new conversation starts after this long with nothing said. The old one
 *  stays in History, and "Continue this chat" brings it back. This is the
 *  DEFAULT and stays the default: it is what a missing or unreadable stored
 *  choice reads as ([storedIdleNewMs]), never "never". */
export const IDLE_NEW_MS = 30 * 60 * 1000;

/* --------------------------------------------------------------------------
   "A new conversation after ..." (the owner's setting): the ONE timing the
   audit of 2026-10-08 found the owner could not change anywhere. It was this
   constant and nothing else, in each client - so the choice lives in each
   app's own settings, and nothing about it reaches the PC (no route, no
   card). The owner's decision of 2026-09-28 is unchanged: 30 quiet minutes
   is the default, the old conversation stays in History, and Continue brings
   it back. "never" changes only WHEN a conversation ends - it does not stop
   the owner's own "New conversation" from ending one.
   -------------------------------------------------------------------------- */

/** The row's own words, on both apps (settings.html's card, the phone's
 *  Settings row): what the choice does, and what "Never" means. */
export const IDLE_NEW_TITLE = "A new conversation starts after";
export const IDLE_NEW_DETAIL =
  "The next message starts a new conversation after this long with nothing said. " +
  "The old one stays in History, and Continue brings it back.";
/** What a choice of "Never" means, said plainly - it is the Never row's own
 *  line too, so the sentence has one source. */
export const IDLE_NEW_NEVER = "A conversation then only ends when you start a new one.";
export const IDLE_NEW_TAIL = "Saved on this app. Your phone keeps its own choice of the same five.";

/** The five choices, in the order the row offers them. `ms` is what
 *  `idleExpired` compares against; "never" is `Infinity`, so no amount of
 *  quiet ever starts a new conversation. The phone offers the same five
 *  (ChatHistory.kt's IDLE_NEW_CHOICES), with the same ids and numbers. */
export const IDLE_NEW_CHOICES = Object.freeze([
  Object.freeze({
    id: "30m", ms: IDLE_NEW_MS, label: "30 minutes (default)", wait: "30 quiet minutes",
    why: "What Atlas has always done. The same words in both apps.",
  }),
  Object.freeze({
    id: "10m", ms: 10 * 60 * 1000, label: "10 minutes", wait: "10 quiet minutes",
    why: "A fresh conversation sooner, after a short break.",
  }),
  Object.freeze({
    id: "1h", ms: 60 * 60 * 1000, label: "1 hour", wait: "1 quiet hour",
    why: "Carry on through an hour of quiet before a new conversation starts.",
  }),
  Object.freeze({
    id: "4h", ms: 4 * 60 * 60 * 1000, label: "4 hours", wait: "4 quiet hours",
    why: "Most of a working day between messages still counts as one chat.",
  }),
  Object.freeze({
    id: "never", ms: Infinity, label: "Never", wait: "no quiet at all",
    why: IDLE_NEW_NEVER,
  }),
]);

/** The choice a missing or unreadable stored value reads as. */
export const IDLE_NEW_DEFAULT = "30m";

/** Where this PC keeps the choice. Per device: the phone keeps its own. */
export const IDLE_NEW_KEY = "jarvis.chat.idleNew";

/** `id` when it really is one of the five, else the default - so a value from
 *  a newer build, an empty string or `null` can never select "never". */
export function idleNewChoice(id) {
  return IDLE_NEW_CHOICES.some((c) => c.id === id) ? id : IDLE_NEW_DEFAULT;
}

/** The threshold for a choice: `IDLE_NEW_MS` for anything that is not one of
 *  the five. Never "never" by accident. */
export function idleNewMsFor(id) {
  const found = IDLE_NEW_CHOICES.find((c) => c.id === id);
  return found ? found.ms : IDLE_NEW_MS;
}

/** The choice saved on this PC, or the default. A storage that cannot be read
 *  (or holds something this build does not know) reads as 30 minutes. */
export function storedIdleNewChoice(storage = globalThis.localStorage) {
  try {
    return idleNewChoice(storage.getItem(IDLE_NEW_KEY));
  } catch {
    return IDLE_NEW_DEFAULT;
  }
}

/** The threshold the Atlas bar compares against - the stored choice, or the
 *  30-minute default. */
export function storedIdleNewMs(storage = globalThis.localStorage) {
  return idleNewMsFor(storedIdleNewChoice(storage));
}

/** Saves `id` (anything unknown becomes the default) and answers with what was
 *  really saved. A storage that cannot be written leaves the default standing. */
export function saveIdleNewChoice(id, storage = globalThis.localStorage) {
  const choice = idleNewChoice(id);
  try {
    storage.setItem(IDLE_NEW_KEY, choice);
  } catch {
    /* no storage: this visit keeps the choice in memory, the default stands next time */
  }
  return choice;
}

/** Said, quietly, when it happens. */
export const IDLE_NEW_LINE =
  "It's been a while, so this is a new conversation. The last one is in History.";
/** The same, for a temporary chat or a game: there is no "last one in
 *  History" - it was never kept (the second chat audit, 2026-09-28). */
export const IDLE_NEW_LINE_TEMPORARY = "It's been a while, so this is a new conversation.";
/** The same in Incognito, which stays on: only the conversation is new. */
export const IDLE_NEW_LINE_INCOGNITO =
  "It's been a while, so this is a new conversation. Incognito is still on.";
/** The button beside the line above: the chat that just ended, back. */
export const CARRY_ON_LAST = "Carry on the last chat";
export const CARRY_ON_LAST_TITLE = "Carry on the conversation that ended after 30 quiet minutes.";
/** The tooltip above, in whatever wait the owner chose: the same sentence for
 *  the 30-minute default, and one that says the real wait for the others.
 *  "Never" ends a chat only when the owner starts a new one, so it says that
 *  instead of naming a wait. */
export function carryOnLastTitle(thresholdMs = IDLE_NEW_MS) {
  if (thresholdMs === IDLE_NEW_MS) return CARRY_ON_LAST_TITLE;
  const c = IDLE_NEW_CHOICES.find((x) => x.ms === thresholdMs);
  if (!c) return CARRY_ON_LAST_TITLE;
  if (!Number.isFinite(c.ms)) return "Carry on the last conversation. It ends only when you start a new one.";
  return `Carry on the conversation that ended after ${c.wait}.`;
}

/* The Atlas bar's words for the chat it is in - the phone's Home says the
   same (tools/gen_history_cases.py). */
export const EARLIER_CHATS = "Earlier chats";
export const EARLIER_CHATS_TITLE = "Your kept chats, in History.";
/** "3 older questions were not loaded - ..." - with the count (the second
 *  chat audit, 2026-09-28: it used to say "Older messages" and no number). */
export function continuedTrimmed(n) {
  const count = Number.isInteger(n) && n > 0 ? n : 0;
  return `${count === 1 ? "1 older question was" : `${count} older questions were`} not loaded ` +
    "- Atlas reads back only the newest ones.";
}
/** "2 earlier questions were left out: ..." - a pair whose answer was not
 *  kept is not carried on, and now says so. */
export function continuedSkipped(n) {
  const count = Number.isInteger(n) && n > 0 ? n : 0;
  return count === 1
    ? "1 earlier question was left out: its answer was not kept."
    : `${count} earlier questions were left out: their answers were not kept.`;
}
export const CONTINUED_TAINTED =
  "Atlas read outside text earlier in this chat, so writing notes and some other actions ask " +
  "you first.";
export const CONTINUED_NOTHING =
  "None of its answers were kept, so Atlas has nothing to read back. New questions are still " +
  "filed with this chat.";
export const CONTINUED_TEMPORARY_OFF = "Incognito is off: a continued chat is kept.";
/** Chat history is off, or cannot keep anything right now: what was said in
 *  this chat can be read, but what is said from now on is not filed with it
 *  (the owner, 2026-09-29). Both apps, the same words. */
export const CONTINUED_HISTORY_OFF =
  "Chat history is off, so new messages in this chat will not be kept.";
export const CONTINUED_HISTORY_STUCK =
  "Chat history cannot keep anything right now, so new messages in this chat will not be kept.";
/** The line to add when the PC says (`history` on the conversation it sent:
 *  {enabled, recording, why_not}) that new messages will not be kept; null
 *  when they will be, or when the PC does not say (an older PC, or an answer
 *  that is not clear - never a guess). */
export function continuedHistoryLine(history) {
  if (!history || typeof history !== "object" || Array.isArray(history)) return null;
  if (history.enabled === false) return CONTINUED_HISTORY_OFF;
  if (history.enabled === true && history.recording === false) return CONTINUED_HISTORY_STUCK;
  return null;
}
/** Does a finished question and answer join the scrollable thread, and what
 *  the model is re-sent? Not a crisis turn (the owner, 2026-09-29): its help
 *  answer shows once, on screen, and is gone from the thread with the next
 *  question. The PC still keeps the chat in History, as "A difficult moment". */
export function keepsInThread(crisis) {
  return crisis !== true;
}
/** Is this turn a crisis turn? `X-Jarvis-Route`'s `wellbeing: "crisis"`, the
 *  one flag the PC already sends (docs/JARVIS-API.md section 38). */
export function crisisRoute(route) {
  return Boolean(route && typeof route === "object" && route.wellbeing === "crisis");
}
export const CONTINUE_BUSY = "Wait for the answer to finish, then continue the chat.";
/** Atlas Live is on here: its words are filed in its own chat. */
export const CONTINUE_LIVE = "Atlas Live is on here. End Live first, then continue the chat.";
export const CHAT_GONE =
  "That chat was deleted, so this is a new conversation. Nothing from it is sent to Atlas again.";
export const MOVED_HERE = "Carrying on the same chat here.";
export const ESC_LABEL = "Esc: end chat";
export const ENDED_SAVED = "Chat ended. Kept chats are in Brain > History.";
/** A temporary chat or a game ends: nothing was kept, so it does not point
 *  to History (the second chat audit, 2026-09-28). */
export const ENDED_TEMPORARY = "Chat ended. It was an incognito chat, so nothing was kept.";
export const NEW_CONVERSATION = "New conversation.";

/** Live started in the middle of a chat carries it on (the owner's decision,
 *  2026-12-24). The phone's `ChatHistory.liveCarriedLine` says the same. */
export function liveCarriedLine(question) {
  const q = String(question ?? "").replace(/\s+/g, " ").trim();
  const short = q.length > 60 ? `${q.slice(0, 59).trimEnd()}…` : q;
  return short ? `Carrying on "${short}" in Live.` : "Carrying on this chat in Live.";
}
export const LIVE_START_NEW = "Start new instead";
/** A temporary chat is never carried into Live, and the owner is told. */
export const LIVE_TEMPORARY_NOTE = "The temporary chat was not carried into Live.";

/** "Carrying on "<title>"." */
export function continuedLine(title) {
  return `Carrying on "${String(title || "").trim() || "(no title)"}".`;
}

/** The most finished pairs the bar's thread shows - the whole conversation
 *  in practice; only a very long one loses its oldest pairs from view. */
export const THREAD_MAX = 100;

/** `thread` with one more finished pair on the end, capped at THREAD_MAX.
 *  Unlike commitExchange, nothing is trimmed to fit the model: this is what
 *  is shown, not what is sent. */
export function addToThread(thread, question, answer) {
  const q = String(question || "");
  const a = String(answer || "");
  if (!q.trim() || !a.trim()) return Array.isArray(thread) ? thread : [];
  return [...(Array.isArray(thread) ? thread : []), { question: q, answer: a }].slice(-THREAD_MAX);
}

/**
 * One finished answer replaced - the newest pair matching BOTH the question
 * and the exact words it showed - or the same list untouched. The one way a
 * shown answer changes: a note's "Waiting for your approval card." becoming
 * what really happened (note-capture.js `followNoteAnswer`). Same rule as the
 * phone's `ChatHistory.settle`.
 */
export function settleAnswer(list, question, from, to) {
  if (!Array.isArray(list) || !from || !to || from === to) return list;
  for (let i = list.length - 1; i >= 0; i -= 1) {
    if (list[i] && list[i].question === question && list[i].answer === from) {
      const next = list.slice();
      next[i] = { ...next[i], answer: to };
      return next;
    }
  }
  return list;
}

/** The line drawn in the thread where what Atlas reads back begins: the
 *  thread shows the whole conversation, but only the newest questions go to
 *  the model with the next one (the second chat audit, 2026-09-28). Both apps. */
export const THREAD_READS_FROM = "Atlas can re-read from here down. What is above stays on screen only.";

/** How many of the thread's first pairs are above the line: the thread
 *  holds `threadLen` pairs and the model is re-sent the newest `windowLen`
 *  of them. 0 means all of it is read, so no line is drawn. */
export function pairsAboveReadLine(threadLen, windowLen) {
  const t = Number.isInteger(threadLen) && threadLen > 0 ? threadLen : 0;
  const w = Number.isInteger(windowLen) && windowLen > 0 ? windowLen : 0;
  return Math.max(0, t - Math.min(t, w));
}

/** What the facts a chat taught, and the backups, are told when a chat is
 *  deleted (the second chat audit, 2026-09-28): the same sentences in every
 *  delete dialog, on both apps. */
export const DELETE_STAYS =
  "Facts Atlas learned stay. Copies in older backups stay until they age out.";
/** The same, when the owner is also ticking facts to forget. */
export const DELETE_STAYS_TICKED =
  "Facts you did not tick stay. Copies in older backups stay until they age out.";

/** The thread's fold: "Earlier in this chat · 3 questions". */
export function threadSummary(n) {
  return n === 1 ? "Earlier in this chat · 1 question" : `Earlier in this chat · ${n} questions`;
}

/** Where the Brain leaves the ids of chats it deleted, for the Atlas bar:
 *  the chat it is in, deleted, must stop being sent (the chat audit,
 *  2026-09-28). Ids only, never a word; read once and dropped. */
export const CHAT_GONE_KEY = "jarvis.chat.gone";

/** Leave `ids` for the Atlas bar (a `storage` event reaches it). */
export function tellChatsGone(ids, storage = globalThis.localStorage) {
  const list = (Array.isArray(ids) ? ids : [ids]).filter((id) => CONVERSATION_ID.test(String(id)));
  if (!list.length || !storage) return;
  try {
    storage.setItem(CHAT_GONE_KEY, JSON.stringify({ ids: list, at: Date.now() }));
  } catch {
    /* no storage: the bar finds out when the PC starts a new History entry */
  }
}

/**
 * What the PC says about ONE chat's delete (`chat_delete_state`, or
 * `GET /api/conversations/clear?id=`). `known` is false for an older PC or an
 * answer that cannot be read: then nothing is claimed either way.
 */
export function readDeleteState(v) {
  const o = v && typeof v === "object" ? v : {};
  const known = typeof o.deleted === "boolean";
  const count = (n) => (Number.isInteger(n) && n > 0 ? n : 0);
  return {
    known,
    deleted: known && o.deleted,
    waiting: known && o.waiting === true,
    forgot: count(o.forgot),
    failed: count(o.not_forgot),
  };
}

export const DELETE_ASK_MS = 3000;
/** A card stops waiting after 15 minutes; a little more than that. */
export const DELETE_ASK_MOST = 320;

/**
 * Ask until the approval card of one delete is settled. Resolves to the PC's
 * answer - `deleted` true, or false when the card was denied or ran out - or
 * to null when the PC cannot say. A read that fails is only asked again: "the
 * PC did not answer" is never "deleted", and never "not deleted".
 */
export async function watchDelete(read, {
  wait = () => new Promise((done) => setTimeout(done, DELETE_ASK_MS)), most = DELETE_ASK_MOST,
} = {}) {
  for (let i = 0; i < most; i += 1) {
    await wait();
    let got;
    try {
      got = readDeleteState(await read());
    } catch {
      continue;
    }
    if (!got.known) return null;
    if (!got.waiting) return got;
  }
  return null;
}

/** The ids the Brain left, once, while fresh (a minute). */
export function takeChatsGone(storage = globalThis.localStorage, freshMs = 60_000) {
  try {
    const left = JSON.parse(storage.getItem(CHAT_GONE_KEY) || "null");
    if (left) storage.removeItem(CHAT_GONE_KEY);
    if (!left || Date.now() - Number(left.at) >= freshMs || !Array.isArray(left.ids)) return [];
    return left.ids.filter((id) => typeof id === "string");
  } catch {
    return [];
  }
}

/** Whether the next question starts a new conversation: there is one going,
 *  and nothing was said in it for `thresholdMs` - the owner's own choice from
 *  Settings ("A new conversation after ..."), or `IDLE_NEW_MS` (30 minutes)
 *  when nothing is passed. `Infinity` ("never") is a real threshold and never
 *  expires; anything that is not a number at all falls back to the default.
 *  A `lastAtMs` that is not a real time still never expires. */
export function idleExpired(lastAtMs, nowMs, hasConversation, thresholdMs = IDLE_NEW_MS) {
  const limit = typeof thresholdMs === "number" && !Number.isNaN(thresholdMs) && thresholdMs >= 0
    ? thresholdMs
    : IDLE_NEW_MS;
  return Boolean(hasConversation) && Number.isFinite(lastAtMs) && lastAtMs > 0
    && nowMs - lastAtMs >= limit;
}

const SIDE_TALK_SHOWN = "(not for Atlas)";

function sideTalk(answer) {
  const a = String(answer || "").trim().toLowerCase().replace(/\.+$/, "").trim();
  return a === "[not for me]" || a === SIDE_TALK_SHOWN.toLowerCase();
}

/**
 * "Continue this chat": the kept messages of a History conversation, as
 * this window's `conversation` - each question whose answer was kept, with
 * that answer, oldest first; a question whose answer was not kept
 * (`answer_kept: false`), or with no answer after it, is skipped, and so is
 * a Live side remark. Then only the newest pairs that fit MAX_EXCHANGES and
 * MAX_CHARS - the limits a live chat keeps to. `trimmed`: older pairs were
 * left out, and the bar says so. A support or chatbot row is never loaded.
 * Takes the PC's turns as they come (`answer_kept`) or as history-view.js
 * reads them (`answerKept`).
 */
export function continueWindow(turns) {
  const pairs = [];
  let pending = null;
  let skipped = 0;
  // Shared text right before the owner's own question is never a question
  // of its own (outside text goes back only with the answer it got).
  const unanswered = (p) => p !== null && p.provenance !== "shared";
  for (const t of Array.isArray(turns) ? turns : []) {
    if (!t || typeof t !== "object") continue;
    const words = typeof t.text === "string" ? t.text : "";
    if (t.role === "user") {
      // A question with no answer after it (the next turn is a question, or
      // the chat ends) was never answered: left out, and counted.
      if (unanswered(pending)) skipped += 1;
      const notKept = t.answer_kept === false || t.answerKept === false;
      if (notKept && words.trim()) skipped += 1;
      pending = !notKept && words.trim() ? t : null;
    } else if (t.role === "assistant") {
      if (pending && words.trim() && !sideTalk(words)) {
        const tag = knownProvenance(pending.provenance);
        pairs.push(tag ? { question: pending.text, answer: words, provenance: tag }
          : { question: pending.text, answer: words });
      } else if (unanswered(pending) && !words.trim()) {
        skipped += 1;
      }
      pending = null;
    } else {
      if (unanswered(pending)) skipped += 1;
      pending = null;
    }
  }
  if (unanswered(pending)) skipped += 1;
  let trimmedCount = 0;
  while (pairs.length && !fits(pairs, MAX_EXCHANGES, MAX_CHARS)) {
    pairs.shift();
    trimmedCount += 1;
  }
  return { window: pairs, trimmed: trimmedCount > 0, trimmedCount, skipped };
}

/**
 * The tag on the words in the box, after one thing happened to the box.
 * The quickbar keeps one tag for its box and moves it here, so every rule is
 * in one place and tested without a browser (tests/chat-history.mjs):
 *
 * - `"clipboard"`: the clipboard hotkey put a short snippet in the box. It
 *   stays "clipboard" until the box is empty again, however much is typed
 *   around it - the same rule as pasted text. (It used to become "typed"
 *   after one keystroke, so adding a "?" to a copied web page made the
 *   whole snippet count as the owner's own words - red-team R3.)
 * - `"paste"`: a `paste` or `drop` event on the box. It stays "pasted" until
 *   the box is empty again, however much is typed around it.
 * - `"edit"`: the owner changed the text by hand (an `input` event that was
 *   not a paste or a drop). An emptied box starts again as "typed"; an
 *   edited voice transcript is now the owner's typing.
 * - `"clear"`: the app emptied the box (sent, dismissed).
 *
 * @param {string} tag   the box's tag now
 * @param {string} what  one of the four above
 * @param {string} value the box's text after it happened
 */
export function boxTagAfter(tag, what, value = "") {
  if (what === "clipboard") return "clipboard";
  if (what === "paste") return "pasted";
  if (what === "clear") return "typed";
  if (what === "edit") {
    if (!value) return "typed";
    if (tag === "voice") return "typed";
  }
  return knownProvenance(tag) || "typed";
}

/**
 * The tag a turn is sent with. Words sent alongside a picture are a
 * "picture_caption" - unless they were pasted or came from the clipboard,
 * which stays said: those are not the owner's own words either way, and the
 * less trusted tag wins.
 */
export function sentProvenance(tag, hasPicture) {
  const known = knownProvenance(tag);
  if (!known) return null;
  if (hasPicture && (known === "typed" || known === "voice" || known === "suggestion")) {
    return "picture_caption";
  }
  return known;
}

/** Tags of words the owner typed or said, or a suggestion built only from them. */
const CLEAN_FOR_COACH = Object.freeze(["typed", "voice", "suggestion"]);

/**
 * The tag for words the prompt coach wrote or added to: "suggestion" only when
 * the box AND every earlier turn the coach was shown (`turns`, the thread's
 * pairs) were the owner's own words. Anything else keeps the less trusted tag,
 * or becomes "pasted": the rewrite may carry their words. The PC decides
 * whether "suggestion" counts as the owner's (off unless they turn it on).
 */
export function coachedTag(boxTag, turns = []) {
  if (!CLEAN_FOR_COACH.includes(boxTag)) return knownProvenance(boxTag) || "pasted";
  const shown = Array.isArray(turns) ? turns.slice(-6) : [];
  return shown.every((t) => t && CLEAN_FOR_COACH.includes(t.provenance)) ? "suggestion" : "pasted";
}
