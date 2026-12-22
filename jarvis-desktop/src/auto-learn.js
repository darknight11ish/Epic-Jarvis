/**
 * Automatic learning, in the Brain window's Memory tab - JARVIS-API.md
 * section 19, "Automatic learning" (the owner's decision of 2026-09-24).
 *
 * Jarvis saves facts about the owner and their projects from the owner's
 * own words, without a card for each one, and every one of them is listed
 * here with a one-tap Forget. This module holds the words and reads what
 * the PC sends; brain.js holds the state, draws it, and calls the four
 * Rust commands (src-tauri/src/brain/auto_learn.rs) and the existing
 * brain_memory_forget.
 *
 * - "Learn automatically" (on by default) and "Also remember sensitive
 *   topics automatically" (off by default). Turning either ON raises one
 *   approval card; OFF is immediate. The same shape as the learning switch.
 *   Passwords, PINs, account and ID numbers, birthdays, phone numbers and
 *   email addresses wait for a yes even with the
 *   second one on (the owner's decision after the safety research; the PC
 *   enforces it, this window only says so).
 * - "Save facts even when Jarvis had to reword them" (2026-11-02, option C1 of
 *   the memory-card research; off by default). The same shape again: ON is one
 *   approval card (`learning_paraphrase_enable`), OFF is immediate. It relaxes
 *   ONE check - "not in your own words" - and nothing else, and a fact it saves
 *   carries REWORDED_MARK in the list below. The card says, in the owner's own
 *   plain words, that a wrong paraphrase can then be stored and recalled.
 * - "Saved automatically": newest first, the fact, when, a small "said
 *   aloud" mark for voice, REWORDED_MARK for a fact in Jarvis's own words,
 *   Forget on each, and "Load older".
 * - On a `memory_saved` event (`{"ids": [...]}`, never the text) a quiet
 *   line, "Jarvis remembered 2 things", that opens the list. Never a
 *   pop-up, never the fact's words in a notification.
 *
 * Everything the PC sends goes in as text (`el()` in brain.js uses
 * `textContent`), never as markup.
 *
 * @module auto-learn
 */

import { readChatFacts, whenWords } from "./history-view.js";
import { DELETE_STAYS } from "./chat-history.js";
import { cardLines, trueFromLine } from "./memory-words.js";
import { readReplaced } from "./memory-used.js";

/** Section 5's words, word for word. The phone says the same. */
export const AUTO_LABEL = "Learn automatically";
export const AUTO_DETAIL =
  "Jarvis saves facts about you and your projects from what you type or say to it - " +
  "never from web pages, emails, documents or notes. You can forget any of them here.";
export const SENSITIVE_LABEL = "Also remember sensitive topics automatically";
export const SENSITIVE_DETAIL =
  "Health, money, and private details about other people. When this is off, Jarvis " +
  "asks you first. Passwords, PINs, account and ID numbers, birthdays, phone " +
  "numbers and email addresses always wait for your yes.";
/** 2026-11-02, option C1 of the memory-card research: ONE named switch, off by
 *  default, that relaxes ONE check - "not in your own words". The phone says
 *  the same words (net/AutoLearn.kt). */
export const PARAPHRASE_LABEL = "Save facts even when Jarvis had to reword them";
export const PARAPHRASE_DETAIL =
  "When a fact's words are Atlas's own rather than yours, it saves it and marks it " +
  "\"Jarvis's own words\" instead of asking. It may write down something you did " +
  "not say, so every one is listed here with Forget. Nothing else is relaxed.";
/** The mark a fact saved that way carries, in both apps. */
export const REWORDED_MARK = "Jarvis's own words";
export const REWORDED_TITLE =
  "Atlas reworded this in its own words, and you turned on \"Save facts even when " +
  "Jarvis had to reword them\". It may not say what you said - forget it if it does not.";
export const LIST_TITLE = "Saved automatically";

/** The approval-card actions each switch's ON raises (jarvis-framework.toml). */
export const AUTO_ACTION = "learning_auto_enable";
export const SENSITIVE_ACTION = "learning_sensitive_enable";
export const PARAPHRASE_ACTION = "learning_paraphrase_enable";

/** One page of the list (the PC's default). */
export const PAGE = 30;

/** What each switch says, by which one it is. `where` is APPROVE_WHERE.
 *  `off` is said only when the PC's OFF answer carried no sentence of its
 *  own (the PC's `message` wins, FIXLIST 5). */
export const SWITCHES = Object.freeze({
  auto: {
    label: AUTO_LABEL,
    detail: AUTO_DETAIL,
    action: AUTO_ACTION,
    command: "brain_memory_learning_auto",
    field: "auto",
    waitingField: "autoWaiting",
    lastField: "autoLast",
    waiting: (where) => `Waiting for your approval to turn on learning automatically. Approve it ${where}.`,
    on: "Atlas now saves facts from your own words automatically. You can forget any of them here.",
    off: "\"Learn automatically\" is off. Every fact waits for your yes.",
  },
  sensitive: {
    label: SENSITIVE_LABEL,
    detail: SENSITIVE_DETAIL,
    action: SENSITIVE_ACTION,
    command: "brain_memory_learning_sensitive",
    field: "sensitive",
    waitingField: "sensitiveWaiting",
    lastField: "sensitiveLast",
    waiting: (where) =>
      `Waiting for your approval to remember sensitive topics automatically. Approve it ${where}.`,
    on: "Atlas now saves sensitive topics automatically too.",
    off: "Sensitive topics wait for your yes again.",
  },
  paraphrase: {
    label: PARAPHRASE_LABEL,
    detail: PARAPHRASE_DETAIL,
    action: PARAPHRASE_ACTION,
    command: "brain_memory_learning_paraphrase",
    field: "paraphrase",
    waitingField: "paraphraseWaiting",
    lastField: "paraphraseLast",
    waiting: (where) =>
      `Waiting for your approval to save facts in Jarvis's own words. Approve it ${where}.`,
    on: "Atlas now saves a fact in its own words, marked \"Jarvis's own words\" here.",
    off: "A fact in Jarvis's own words waits for your yes again.",
  },
});

/** Under the sensitive switch while "Learn automatically" is off. */
export const SENSITIVE_NEEDS_AUTO =
  "\"Learn automatically\" is off, so this changes nothing until it is on.";

/** The button in the waiting line: OFF while an ON card waits withdraws
 *  the card (the PC's own rule), and is never held on a stale link. */
export const CANCEL_LABEL = "Cancel the request";
export const CANCEL_TITLE =
  "Withdraws the approval card. It stays off, and approving the card later changes nothing.";

/**
 * How the newest ON card ended (`auto_last` / `sensitive_last`, `{outcome,
 * why, message, at}`), in the "last setting card" words both apps use
 * (WORDING.md). `why` is the PC's reason for the record and is kept out of
 * this line (FIXLIST 28); a refused or failed card says the PC's own plain
 * `message` when it sent one.
 */
export function lastLine(which, last) {
  const sw = SWITCHES[which];
  const l = last && typeof last === "object" ? last : null;
  if (!sw || !l) return "";
  const message = text(l.message).trim();
  switch (l.outcome) {
    case "enabled":
      return `Approved: "${sw.label}" is on now.`;
    case "denied":
      return `You said no, so "${sw.label}" stays off.`;
    case "timed_out":
      return "Nobody answered the card in time, so nothing changed.";
    case "withdrawn":
      return "You turned it off while the card waited, so approving it changed nothing.";
    case "refused":
      return message || "Your PC's settings do not let this be approved, so it stayed off.";
    case "failed":
      return message || "Your PC could not turn it on, so it stayed off.";
    default:
      return "";
  }
}

/**
 * The last-card line to show under a switch now, or "". Nothing while a
 * card waits (the waiting line says it); "Approved" only while the switch
 * is on, and every other ending only while it is off - so a line never
 * contradicts the switch it sits under.
 */
export function lastLineNow(which, v) {
  const sw = SWITCHES[which];
  if (!sw || !v) return "";
  const last = v[sw.lastField];
  if (!last || v[sw.waitingField]) return "";
  const on = v[sw.field] === true;
  if ((last.outcome === "enabled") !== on) return "";
  return lastLine(which, last);
}

/** Said when an ON card left the queue and the switch is still off, from
 *  a PC that did not say how the card ended. */
export function stillOffLine(which) {
  const sw = SWITCHES[which];
  return sw ? `"${sw.label}" stays off. The card was not approved.` : "";
}

/** Under the automatic-learning rows while "Learn automatically" is off.
 *
 *  2026-11-09: it used to end "Start background learning above to use this",
 *  because the button was on this pane. The button moved to Settings,
 *  Learning (Brain IA audit, recommendation 1), so the desktop sentence names
 *  the place the control now lives. The phone still draws that button on its
 *  own Memory plate (net/AutoLearn.kt, MemoryCountsPlate.kt), so its words
 *  still say "above" - the two sentences differ because the two screens do.
 */
export const LEARNING_OFF_NOTE =
  "Background learning is off, so nothing is saved automatically. Turn it on in Settings, Learning to use this.";

/** The quiet line on a `memory_saved` event: "Jarvis remembered 2 things". */
export function rememberedLine(n) {
  const count = Number.isInteger(n) && n > 0 ? n : 0;
  if (!count) return "";
  return `Atlas remembered ${count} ${count === 1 ? "thing" : "things"}`;
}

/**
 * The ids a `memory_saved` frame carries - `{"ids": [int, ...]}` and
 * nothing else (section 4, L10). Anything that is not a whole number is
 * dropped; a frame with none is not a save.
 */
export function savedIds(data) {
  const ids = data && Array.isArray(data.ids) ? data.ids : [];
  return ids.filter((id) => Number.isInteger(id));
}

/** The small mark for a fact learned from something said aloud. */
export const VOICE_MARK = "said aloud";
export const VOICE_TITLE = "Learned from something you said aloud to Atlas.";

/** Where a fact was learned, in the row's words - History's device names
 *  (WORDING.md: PC, HUD, phone), as the phone says them. Unknown says
 *  nothing. */
const DEVICE_WORDS = Object.freeze({
  desktop: "from the PC",
  hud: "from the HUD",
  phone: "from the phone",
});

/**
 * The confirm before Forget, for every fact - this list and "What Jarvis
 * knows about you" alike, so both kinds are forgotten the same way. The
 * owner kept the question (decision 24); the words are both apps'.
 */
export function forgetQuestion(f) {
  return (
    `Stop recalling this?\n\n${f.text}\n\n` +
    "Atlas keeps a record that it once knew this, but will not use it again. " +
    "This cannot be undone."
  );
}

/** Said after a Forget went through. */
export const FORGOTTEN = "Forgotten. Jarvis will not use it again.";

/**
 * "Erase the words" (the owner's decision, 2026-09-24): the second action
 * beside Forget. It wipes the fact's words from the PC for good and keeps
 * only its dates (brain_memory_erase -> POST /api/memory/erase). The
 * question is both apps' words, word for word (the phone's
 * `MemoryErase.CONFIRM`); here the fact's own words follow it, because a
 * Windows dialog has no row above it to say which fact.
 */
export const ERASE_LABEL = "Erase the words";
export const ERASE_TITLE =
  "Wipe this fact's words from your PC for good. Only its dates stay. There is no undo.";
export const ERASE_CONFIRM =
  "Erase the words of this fact from your PC for good? Atlas keeps only the date it " +
  "was saved, so its history shows something was erased here. This cannot be undone.";
export function eraseQuestion(f) {
  return `${ERASE_CONFIRM}\n\n${f.text}`;
}

/**
 * "Also delete the chat it came from" (the owner's decision, 2026-09-27):
 * a second, separate yes/no asked right after the main erase confirm above
 * - there is no checkbox in a native `window.confirm`, so the option is a
 * second "are you sure?" of its own. The phone asks the same question as a
 * real checkbox instead (`MemoryErase.ALSO_CHAT_LABEL`) - a real dialog can
 * hold one - so the words differ, but the choice and its effect are the
 * same. Answering "Cancel" here still erases the fact's words; it only
 * skips deleting the chat too.
 *
 * The first and last lines say so in so many words (play tester,
 * 2026-09-27): owners read this dialog's Cancel as "cancel the erase",
 * because a Windows dialog cannot rename its OK and Cancel buttons.
 */
export const ERASE_ALSO_CHAT_CONFIRM =
  "The fact's words will be erased either way.\n\n" +
  "Also delete the chat this fact came from? That whole conversation will be deleted " +
  "from History too, on this PC. This cannot be undone either. " + DELETE_STAYS + "\n\n" +
  "OK: delete that chat too.\nCancel: keep the chat.";

/** Said after an erase went through. */
export const ERASED = "Erased.";

/** Said after an erase that also deleted the chat it came from. */
export const ERASED_AND_CHAT_DELETED = "Erased, and the chat it came from is deleted too.";

/** Said after an erase when no chat is on record for the fact (a card
 *  accepted by hand, an older fact, or a chat already deleted) - honest,
 *  rather than a bare "Erased." (the chat audit, 2026-09-28). The phone's
 *  MemoryErase says the same. */
export const ERASED_NO_CHAT = "Erased. No chat was on record for this fact, so no chat was deleted.";

/**
 * What to say after an erase, from the PC's own reply - because "Erased." is
 * only true when the PC says the file was rebuilt.
 *
 * `POST /api/memory/erase` erases the row, the word index and the vector, and
 * then rebuilds the file (`optimize`, VACUUM, checkpoint). The rebuild needs
 * no other program holding memory.db, and it is that last step which decides
 * whether the words are gone from the DISK rather than merely unreachable:
 * measured 2026-10-16, another connection open across the erase left 21
 * occurrences of the erased words in memory.db and its -wal, and a second
 * erase, once the reader had gone, left none.
 *
 * The PC is honest about that: it answers `file_clean: false` and puts the
 * explanation in `note` - "Another part of Jarvis was reading the memory file
 * at that moment, so it could not be rebuilt: an older copy of these words may
 * stay in memory.db or memory.db-wal until the fact is erased again." Both
 * apps used to print their own "Erased." and never read either field, so the
 * one case where the promise was not kept was the one case the owner was told
 * nothing about.
 *
 * So: `file_clean` false -> the PC's own sentence, word for word. There is no
 * sentence invented here on purpose - the PC owns the words for its own state,
 * the same way ERASED_NO_CHAT came from the chat audit. `normal` is what the
 * caller would have said (ERASED, ERASED_NO_CHAT, ERASED_AND_CHAT_DELETED),
 * and it is used for every other reply, including a `file_clean` the PC did
 * not send (an older PC) - which is the behaviour that shipped before.
 */
export function eraseSaid(reply, normal) {
  const note = reply && typeof reply.note === "string" ? reply.note.trim() : "";
  if (reply && reply.file_clean === false && note) {
    return note;
  }
  return normal;
}

/** The chat named, with when (the chat audit, 2026-09-28): the phone's
 *  checkbox says the same sentence. */
export function eraseChatNamed(chat, when = "") {
  const title = chat && typeof chat.title === "string" && chat.title.trim()
    ? chat.title.trim() : "its title is hidden";
  return `Also delete the chat it came from: "${title}" (${when || "date unknown"})?`;
}

/**
 * The second question when the PC named the chat (GET
 * /api/memory/fact-chat): the same shape as ERASE_ALSO_CHAT_CONFIRM, with
 * the chat's title and when in it, so the owner knows which chat goes.
 */
export function eraseAlsoChatNamedConfirm(chat, when = "", others = 0) {
  // The chat's OTHER facts (the second chat audit, 2026-09-28, desktop B1):
  // deleting the chat forgets none of them, and the dialog now says so, with
  // how many; and every delete dialog says what backups keep.
  const n = Number.isInteger(others) && others > 0 ? others : 0;
  const stays = n
    ? `${n === 1 ? "1 other fact" : `${n} other facts`} Atlas learned in that chat ` +
      `${n === 1 ? "stays" : "stay"}. ${DELETE_STAYS.replace("Facts Jarvis learned stay. ", "")}`
    : DELETE_STAYS;
  const support = chat && chat.kind === "support"
    ? "\n\nThis is the record of a customer-support chat - what the company said and what was " +
      "sent in your name."
    : "";
  return "The fact's words will be erased either way.\n\n" +
    `${eraseChatNamed(chat, when)} That whole conversation will be deleted from History too, ` +
    `on this PC. This cannot be undone either. ${stays}${support}\n\n` +
    "OK: delete that chat too.\nCancel: keep the chat.";
}

/** How many OTHER facts Jarvis is using that this chat taught (the second
 *  chat audit, 2026-09-28, desktop B1): "Erase the words" with its chat
 *  deletes the chat and forgets none of them, and the question now says how
 *  many stay. `invoke` rejects on failure; a read that failed says 0 - the
 *  dialog then names no number, only the general sentence. While the memory
 *  lists are hidden the count is what the PC said, less this fact. */
export async function otherFactsInChat(invoke, chat, factId) {
  try {
    const got = readChatFacts(await invoke("brain_conversation_facts", { conversationId: chat.id }));
    if (!got.available) return 0;
    if (got.hiddenCount) return Math.max(0, got.hiddenCount - 1);
    return got.facts.filter((x) => x.id !== Number(factId)).length;
  } catch {
    return 0;
  }
}

/** brain_fact_chat's answer: the chat ({id, title, updated}), null when
 *  none is on record, or undefined from a PC that cannot say. */
export function readFactChat(v) {
  if (!v || typeof v !== "object" || v.available === false) return undefined;
  const c = v.conversation;
  if (!c || typeof c !== "object" || typeof c.id !== "string") return null;
  return { id: c.id, title: typeof c.title === "string" ? c.title : "",
    updated: Number.isFinite(c.updated) ? c.updated : null,
    // The kind, so a support record still asks its own question (B2).
    kind: typeof c.kind === "string" ? c.kind : "chat" };
}

/**
 * An erased fact's `erased_at` (unix seconds, a column of every fact row),
 * or null for a fact that still has its words. Only a real number counts.
 */
export function erasedAt(f) {
  const v = f && f.erased_at;
  return typeof v === "number" && Number.isFinite(v) && v > 0 ? v : null;
}

/** What an erased fact shows instead of its words: "Erased on 24 September 2026". */
export function erasedLine(seconds) {
  const when = new Date(seconds * 1000);
  return `Erased on ${when.toLocaleDateString(undefined,
    { day: "numeric", month: "long", year: "numeric" })}`;
}

/** Under "Saved automatically": History and this list are separate. */
export const HISTORY_NOTE =
  "Deleting a conversation from History does not forget facts learned from it - use Forget here.";

/** One line saying what the two buttons on a fact do (the phone says the same). */
export const FORGET_ERASE_NOTE =
  "Forget hides a fact but keeps its words as history. Erase the words removes them for good.";

/** The list with nothing in it, and the line added while the switch is off. */
export const EMPTY = "Nothing has been saved automatically yet.";
export const AUTO_OFF = "\"Learn automatically\" is off.";

const num = (v) => (typeof v === "number" && Number.isFinite(v) ? v : null);
const text = (v) => (typeof v === "string" ? v : "");

/** `auto_last` / `sensitive_last`: `{outcome, why, message}` or null. */
function readLast(v) {
  if (!v || typeof v !== "object") return null;
  const outcome = text(v.outcome).trim();
  if (!outcome) return null;
  return { outcome, why: text(v.why).trim(), message: text(v.message).trim() };
}

/** A PC without automatic learning at all: the phone's words. */
export const AUTO_MISSING = "Your PC's Jarvis does not have automatic learning yet.";

/**
 * The switches and the list, read together.
 *
 * `status` is `GET /api/memory/learning` (`{enabled, auto, auto_sensitive,
 * auto_waiting, sensitive_waiting, auto_last, sensitive_last, why}`), which the
 * switches are drawn from; Rust answers `{available: false}` when the route
 * is missing (an older PC), and `null` means it could not be read. Then the
 * switches fall back to `auto` / `auto_sensitive` on the list itself, and
 * when neither is there, `switches` is false and `why` says so.
 *
 * `answer` is `GET /api/memory/auto`. `available: false` is a PC without it
 * (Rust answers that for a 404). `hidden` is "Windows Hello for memory lists
 * and chat history" holding the list back (Rust took the facts out, and
 * kept how many there were).
 *
 * A switch is on only when the PC says `true`: a missing field is not "yes".
 */
export function readAuto(answer, status = null) {
  const a = answer && typeof answer === "object" ? answer : {};
  const s = status && typeof status === "object" && status.available !== false
    && typeof status.auto === "boolean" ? status : null;
  const listed = a.available !== false;
  const from = s || (listed ? a : null);
  const list = listed && Array.isArray(a.facts) ? a.facts : [];
  return {
    available: listed,
    switches: from !== null,
    why: from || listed ? "" : AUTO_MISSING,
    auto: Boolean(from) && from.auto === true,
    sensitive: Boolean(from) && from.auto_sensitive === true,
    // 2026-11-02: the third switch, off unless the PC says exactly true.
    paraphrase: Boolean(from) && from.paraphrase === true,
    // Only the learning route says these; the queue says it too (brain.js).
    autoWaiting: Boolean(s) && s.auto_waiting === true,
    sensitiveWaiting: Boolean(s) && s.sensitive_waiting === true,
    paraphraseWaiting: Boolean(s) && s.paraphrase_waiting === true,
    learning: s && typeof s.enabled === "boolean" ? s.enabled : null,
    // How the newest ON card of each switch ended, or null.
    autoLast: s ? readLast(s.auto_last) : null,
    sensitiveLast: s ? readLast(s.sensitive_last) : null,
    paraphraseLast: s ? readLast(s.paraphrase_last) : null,
    // The settings file was damaged: the PC's sentence (it then treats
    // "Learn automatically" as off), shown under that switch (FIXLIST 1).
    fileWhy: s ? text(s.why).trim() : "",
    hidden: listed && a.hidden === true,
    hiddenCount: num(a.hidden_count) ?? 0,
    facts: list
      .filter((f) => f && Number.isInteger(f.id))
      .map((f) => ({
        id: f.id,
        text: text(f.text),
        savedAt: num(f.saved_at),
        provenance: text(f.provenance),
        // 2026-11-02: saved under "Save facts even when Jarvis had to reword
        // them" - the words are Jarvis's, not the owner's. A flag only.
        reworded: f.reworded === true,
        // Topic controls: the id of the topic this fact is filed under (0 for
        // none, then absent); brain.js looks it up to tag a topic that is not used.
        ...(Number.isInteger(f.topic) && f.topic > 0 ? { topic: f.topic } : {}),
        device: text(f.device),
        // Memory idea 3: how often the owner has said it again since, or 0.
        saidAgain: saidAgainCount(f.said_again),
        // Memory idea 4 (I10): "YYYY-MM-DD" when the owner's own words gave
        // the day it became true ("moved to Leeds in 2021"), else "".
        trueFrom: text(f.true_from),
        // 2026-12-13: the owner's own words this fact was learned from
        // ("Your words"), when the PC kept them - "" otherwise - and whether
        // the owner asked Atlas not to bring it up ("Kept quiet").
        said: text(f.said).trim(),
        quiet: f.quiet === true,
        // 2026-12-22: the fact this one corrected at once; absent for most.
        ...(readReplaced(f.replaced) ? { replaced: readReplaced(f.replaced) } : {}),
      })),
  };
}

/* "Your words" and "Kept quiet" (2026-12-13; JARVIS-API.md section 19).
 * The phone says the same words. */
export const SAID_LABEL = "Your words";
/** `Your words: "..."` under a fact, or "" when the PC kept no words or they
 *  are the fact itself, word for word (nothing new to show). */
export function saidLine(f) {
  const said = f && typeof f.said === "string" ? f.said.trim() : "";
  if (!said || said === String((f && f.text) || "").trim()) return "";
  return `${SAID_LABEL}: \u201c${said}\u201d`;
}
export const QUIET_MARK = "Kept quiet";
export const QUIET_MARK_TITLE =
  "You asked Atlas not to bring this up. It uses it only when your question mentions it.";
export const UNQUIET_LABEL = "Bring it up again";
export const UNQUIET_TITLE =
  "Let Atlas use this whenever it helps, not only when your question mentions it.";
export const UNQUIET_DONE = "Done. Atlas can bring this up again when it helps.";
export const QUIET_LIST_TITLE = "Kept quiet";
export const QUIET_LIST_NOTE =
  "Facts you asked Atlas not to bring up. It uses them only when your question mentions them.";
export const QUIET_EMPTY = "Nothing is kept quiet.";
export const QUIET_MISSING = "Your PC's Atlas cannot list these yet.";

/**
 * `GET /api/memory/auto?quiet=1` (brain_memory_auto_list with quiet: true).
 * Only an answer that says `quiet_list: true` is the "Kept quiet" list: an
 * older PC ignores `quiet=1` and sends the ordinary list, which must never
 * be shown as quiet. `hidden` is Windows Hello holding the list back.
 */
export function readQuiet(answer) {
  const a = answer && typeof answer === "object" ? answer : {};
  const available = a.available !== false && a.quiet_list === true;
  const list = available && Array.isArray(a.facts) ? a.facts : [];
  return {
    available,
    hidden: available && a.hidden === true,
    hiddenCount: num(a.hidden_count) ?? 0,
    facts: list
      .filter((f) => f && Number.isInteger(f.id))
      .map((f) => ({
        id: f.id,
        text: text(f.text),
        savedAt: num(f.saved_at),
        said: text(f.said).trim(),
        quiet: true,
      })),
  };
}

/** `said_again.count` from the PC (memory idea 3), or 0 for anything else. */
function saidAgainCount(v) {
  const n = v && typeof v === "object" ? v.count : null;
  return Number.isInteger(n) && n > 0 ? n : 0;
}

/** "said again once" / "said again 3 times" - the phone says the same. */
export function saidAgainWords(n) {
  if (!Number.isInteger(n) || n <= 0) return "";
  return n === 1 ? "said again once" : `said again ${n} times`;
}

/** One row's meta line: when it was saved, where, how often said again,
 *  and "true from 1 January 2021" when the owner's words gave that day. */
export function factMeta(f, nowMs = Date.now()) {
  const parts = [whenWords(f.savedAt, nowMs), DEVICE_WORDS[f.device] || "",
    saidAgainWords(f.saidAgain), trueFromLine(f.trueFrom)];
  return parts.filter(Boolean).join(" · ");
}

/** The next page added under the rows already shown, never one twice. */
export function addPage(rows, page) {
  const seen = new Set(rows.map((r) => r.id));
  return [...rows, ...page.filter((f) => !seen.has(f.id))];
}

/** The `before` for "Load older": the oldest `saved_at` shown, or null. */
export function olderThan(rows) {
  const times = rows.map((r) => r.savedAt).filter((t) => t !== null);
  return times.length ? Math.min(...times) : null;
}

/**
 * The next list read, with the older pages already loaded kept under it -
 * history-view.js's `refreshRows`, by `saved_at`. A first page that was not
 * full means there is nothing older, so nothing older is kept (a fact
 * forgotten elsewhere drops out). Returns `{rows, more}`.
 */
export function refreshRows(shown, page, pageSize, moreBefore) {
  const fresh = Array.isArray(page) ? page : [];
  if (fresh.length < pageSize) return { rows: fresh, more: false };
  const edge = olderThan(fresh);
  const ids = new Set(fresh.map((f) => f.id));
  const older = (Array.isArray(shown) ? shown : []).filter(
    (f) => !ids.has(f.id) && edge !== null && f.savedAt !== null && f.savedAt < edge
  );
  return { rows: [...fresh, ...older], more: older.length ? moreBefore : true };
}

/**
 * The reason line on a card that stayed a card (section 2): the PC's own
 * plain words - "from pasted text", "about health, a sensitive topic", "not
 * in your own words" - under `auto_reason` on its `/api/memory/pending` row. Nothing
 * when the PC sent none (absent or ""). Trimmed and without a trailing full
 * stop, as the phone shows it. The PC's "it sounds older" warning, which it
 * adds to the same field, is NOT part of this line: memory-words.js's
 * cardLines gives it a line of its own (the memory review's I9).
 */
export function cardReason(p) {
  return cardLines(p).reason || "";
}

/* ==========================================================================
   A learning fault: ONE banner with "Retry now" (2026-11-09)

   When one of automatic learning's batch checks fails - a damaged
   auto-learning.json, no local model, a cloud model name, a missing
   jarvis_intake.py - the PC used to write the same reason onto every fact in
   the pass, so one broken check looked like up to 200 decisions. The PC now
   records ONE fault (`GET /api/memory/fault`) and leaves the cards it parked
   out of the pending read; both apps draw its own sentence and one button.

   THIS WINDOW INVENTS NO WORD OF IT. `headline` and `reason` are the PC's
   own text; `outcome` after a retry is the PC's own sentence. The only words
   here are the button's, which the phone uses too. Nothing here approves,
   saves or decides anything: the retry only asks the PC to re-run its check.
   ========================================================================== */

/** The one button on the fault banner. The phone says the same two words. */
export const FAULT_RETRY_LABEL = "Retry now";

/** What the button does, as a tooltip - plain, and true. */
export const FAULT_RETRY_TITLE =
  "Re-runs the check that failed. It approves nothing and saves nothing - " +
  "your facts still wait where they were.";

/**
 * The active fault, or null.
 *
 * `GET /api/memory/fault` answers `{active, reason, headline, count, since,
 * at, tries, last_try_at, last_result, recorded, why}`. Only an `active` of
 * exactly true is a fault: a missing field is not one, and a PC that could
 * not read its own record says so in `why` rather than pretending. The
 * headline is the PC's own sentence; if an older PC sends none, its `reason`
 * is shown instead so the banner still explains itself.
 */
export function readFault(v) {
  if (!v || typeof v !== "object" || v.active !== true) return null;
  const reason = text(v.reason).trim();
  const headline = text(v.headline).trim();
  if (!reason && !headline) return null;
  return {
    reason,
    headline: headline || reason,
    count: Number.isInteger(v.count) && v.count > 0 ? v.count : 0,
    tries: Number.isInteger(v.tries) && v.tries > 0 ? v.tries : 0,
    lastResult: text(v.last_result).trim(),
    recorded: v.recorded === true,
  };
}
