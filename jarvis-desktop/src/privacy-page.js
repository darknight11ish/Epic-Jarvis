/**
 * privacy-page.js - Brain -> Privacy (the owner's screen rework of 2026-12-30,
 * picture "1-privacy").
 *
 * One place to see the main privacy controls: what may leave the PC, what
 * Atlas remembers and what it may do. It is not every record Atlas keeps on
 * this PC. It adds no ability: every row opens the card where that thing is
 * already changed, and the few states it shows ("On", "Off") come from reads
 * this window already makes elsewhere. A state it cannot read stays "Open"
 * rather than a guess.
 */

import { rowCard, setRowWord } from "./page-rows.js";
import { readAuto } from "./auto-learn.js";
import { readHistory } from "./history-view.js";

const settings = (place) => ({ window: "settings", place });
const brain = (view, card) => ({ window: "brain", view, card });

/** The four cards, in the picture's order. */
export const PRIVACY_CARDS = [
  {
    id: "privacy-out",
    title: "What can leave this PC",
    rows: [
      { id: "can-go-out", label: "What can go out", word: "Open", to: settings("reach") },
      { id: "left-pc", label: "What left this PC", word: "Open", to: brain("trust", "trust-outside-card") },
      { id: "web-search", label: "Web search", word: "Open", to: settings("web-search") },
    ],
  },
  {
    id: "privacy-remembers",
    title: "What Atlas remembers",
    rows: [
      { id: "learning", label: "Learning from your words", word: "Open", to: settings("learning") },
      { id: "sensitive", label: "Sensitive topics by themselves", word: "Open", to: settings("learning") },
      { id: "history", label: "Chat history", word: "Open", to: brain("history", "history-settings") },
      { id: "forget", label: "Forget a time frame", word: "Open", to: brain("history", "forget-range-card") },
    ],
  },
  {
    id: "privacy-may",
    title: "What Atlas may do",
    rows: [
      { id: "access", label: "Access at a glance", word: "Open", to: settings("permissions") },
      { id: "asks-first", label: "What asks first", word: "Open", to: settings("asks-first") },
      { id: "reach", label: "What Atlas can reach", word: "Open", to: settings("reach") },
      // The phone's "App control" is an Android ability; on the PC the matching
      // card is the one about Atlas clicking and typing in other programs.
      { id: "hands-off", label: "Hands off, you take over", word: "Open", to: settings("hands-off") },
    ],
  },
  {
    id: "privacy-locks",
    title: "Locks and your copies",
    rows: [
      { id: "protected", label: "Protected from Atlas", word: "Open", to: settings("protection") },
      { id: "security", label: "Security", word: "Open", to: settings("security") },
      { id: "backups", label: "Backups", word: "Open", to: settings("backup") },
    ],
  },
];

export const PRIVACY_NOTE =
  "This page gathers the main privacy controls and links. It is not a complete list of " +
  "every record Atlas keeps on your PC: other records Atlas writes by itself are not " +
  "shown here. Nothing is changed on this page. Each line opens the place where it is " +
  "changed, and every switch also stays where it was.";

/** The words for the learning rows, from the PC's learning status. */
export function learningWords(status) {
  // Only a real status counts: with none, readAuto would answer from nothing.
  if (!status || status.available === false || typeof status.auto !== "boolean") {
    return { learning: "Open", sensitive: "Open" };
  }
  const v = readAuto(null, status);
  return {
    learning: v.learning === null ? "Open" : v.learning ? "On" : "Off",
    sensitive: v.sensitive ? "On" : "Off",
  };
}

/** The word for the chat history row, from the history list's answer. */
export function historyWord(answer) {
  if (!answer || typeof answer.enabled !== "boolean") return "Open";
  const h = readHistory(answer);
  if (!h.available) return "Open";
  if (!h.enabled) return "Not kept";
  return h.encrypted ? "Kept, encrypted" : "Kept";
}

let drawn = false;

/** Draws the page once and reads the states again each time it is shown. */
export async function showPrivacy(root, { invoke, open }) {
  if (!drawn) {
    drawn = true;
    for (const spec of PRIVACY_CARDS) root.append(rowCard(spec, open));
    const note = document.createElement("p");
    note.className = "note card-wide page-note";
    note.textContent = PRIVACY_NOTE;
    root.append(note);
  }
  if (!invoke) return;
  const [learn, hist] = await Promise.allSettled([
    invoke("brain_memory_learning_status"),
    invoke("brain_history_list", { before: null, limit: 1, kind: null, tag: null, archived: false }),
  ]);
  const words = learningWords(learn.status === "fulfilled" ? learn.value : null);
  setRowWord(root, "learning", words.learning);
  setRowWord(root, "sensitive", words.sensitive);
  setRowWord(root, "history", hist.status === "fulfilled" ? historyWord(hist.value) : "Open");
}
