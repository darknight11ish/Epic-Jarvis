/**
 * help-page.js - Brain -> Help (the owner's screen rework of 2026-12-30,
 * picture "2-help"): "Start here", "Everything Atlas can do", "Tutorials and the
 * FAQ" and "Rules", in one place.
 *
 * It draws the two tabs that had no home ("Start here" and "Rules") and the
 * searchable list on "Everything Atlas can do". The tutorials and the FAQ are
 * still tutorials.js's. Everything here reads files that ship with the app
 * (features.json, built-in-rules.json); a row only opens where a thing already
 * is.
 */

import { rowCard, setRowWord } from "./page-rows.js";
import { featureRow, matching } from "./features-list.js";

const settings = (place) => ({ window: "settings", place });
const tab = (key, card) => ({ window: "help", tab: key, card });

/** The four cards of "Start here", in the picture's order. */
export const HELP_CARDS = [
  {
    id: "help-find",
    title: "Find something",
    rows: [
      // Drawn as a real box (below); "Type here" is its own placeholder.
      { id: "search", label: "Search everything Atlas can do", word: "Type here", to: tab("everything") },
      { id: "ask", label: "Ask in chat: how do I ...", word: "Say it", to: null },
    ],
  },
  {
    id: "help-start",
    title: "Start here",
    rows: [
      { id: "set-up", label: "Set up Atlas", word: "Open", to: settings("first-run") },
      { id: "first-things", label: "First things to try", word: "Open", to: tab("tutorials") },
    ],
  },
  {
    id: "help-wrong",
    title: "Something is wrong",
    rows: [
      { id: "connected", label: "Is the PC connected?", word: "Check", to: { window: "check" } },
      { id: "crashes", label: "Hang and crash notes", word: "Open", to: settings("crash-notes") },
      { id: "logs", label: "Startup and logs", word: "Open", to: settings("startup-logs") },
    ],
  },
  {
    id: "help-about",
    title: "About Atlas",
    rows: [
      { id: "rules", label: "Atlas's rules", word: "Open", to: tab("rules") },
      { id: "built", label: "What's built and tested", word: "Open", to: settings("atlas-status") },
      { id: "new", label: "What's new", word: "Open", to: tab("tutorials", ".whats-new") },
    ],
  },
];

/** The most results shown under the box on "Start here". */
export const SEARCH_LIMIT = 8;

function node(tag, className, text) {
  const n = document.createElement(tag);
  if (className) n.className = className;
  if (text !== undefined) n.textContent = text;
  return n;
}

async function readJson(name) {
  const answer = await fetch(name, { cache: "no-store" });
  if (!answer.ok) throw new Error(`${name} could not be read (${answer.status})`);
  return answer.json();
}

function searchBox(placeholder) {
  const input = node("input", "field search");
  input.type = "search";
  input.placeholder = placeholder;
  input.spellcheck = false;
  input.autocomplete = "off";
  input.setAttribute("aria-label", "Search everything Atlas can do");
  return input;
}

/** A box and the features it matches. With no words, `all` says what to show. */
function finder(load, { placeholder, all, limit }) {
  const wrap = node("div", "help-finder");
  const input = searchBox(placeholder);
  const list = node("div", "help-results");
  const said = node("p", "note");
  said.setAttribute("role", "status");
  wrap.append(input, said, list);
  const paint = async () => {
    let entries;
    try {
      entries = await load();
    } catch {
      said.textContent = "The feature list could not be read.";
      return;
    }
    const query = input.value.trim();
    list.replaceChildren();
    if (!query && !all) {
      said.textContent = "";
      return;
    }
    const found = matching(entries, query);
    for (const e of found.slice(0, limit || found.length)) list.append(featureRow(e));
    said.textContent = !found.length
      ? "Nothing matches. Try another word."
      : limit && found.length > limit
        ? `${found.length} features match. The first ${limit} are shown.`
        : query
          ? `${found.length} ${found.length === 1 ? "feature matches" : "features match"}.`
          : "";
  };
  input.addEventListener("input", paint);
  return { wrap, paint };
}

let drawn = false;

/**
 * Draws the tabs once. `open(to)` takes a row to its place; `check()` returns
 * the words for "Is the PC connected?".
 */
export function showHelp({ start, everything, rules }, { open, check }) {
  if (drawn) return;
  drawn = true;
  let entries = null;
  const features = async () => (entries ||= await readJson("features.json"));

  const handle = (to) => {
    if (to.window === "check") {
      setRowWord(start, "connected", check());
      return;
    }
    open(to);
  };
  for (const spec of HELP_CARDS) start.append(rowCard(spec, handle));

  // "Search everything Atlas can do": the row becomes a box with its results.
  const row = start.querySelector('.page-row[data-row="search"]');
  const small = finder(features, { placeholder: "Type here", all: false, limit: SEARCH_LIMIT });
  const label = node("div", "page-row");
  label.dataset.row = "search";
  label.append(node("span", "page-row-label", "Search everything Atlas can do"));
  row.replaceWith(label);
  label.after(small.wrap);

  const big = finder(features, { placeholder: "Search every feature", all: true });
  everything.append(big.wrap);
  big.paint();

  readJson("built-in-rules.json")
    .then((data) => {
      for (const group of data.groups) {
        const card = node("div", "card card-wide");
        card.append(node("h2", "", group.title));
        for (const rule of group.rules) {
          const item = node("details", "feat-item");
          item.append(node("summary", "feat-title", rule.title), node("p", "feat-value", rule.what));
          card.append(item);
        }
        rules.append(card);
      }
    })
    .catch(() => {
      rules.append(node("p", "note", "The rules could not be read. Ask in chat: what are your rules?"));
    });
}

export const RULES_NOTE =
  "The rules Atlas is built to follow. Rules you gave Atlas yourself are not here: say " +
  "\"show my rules\" for those. In chat you can ask \"what are your rules?\" or \"who decided that?\".";
