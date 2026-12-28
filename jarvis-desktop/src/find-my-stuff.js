/**
 * find-my-stuff.js - "Search my stuff" inside Find anything (2026-12-27;
 * backend jarvis_unified_search.py, src-tauri/src/search_everywhere.rs).
 *
 * The finder above lists screens and settings as you type, on this device.
 * This asks the PC to search the owner's own things: old chats (by meaning
 * too), saved facts, notes and files, and with "Deeper" also email notes,
 * screenshots, photos and recordings. The answer is shown and nothing else:
 * it never goes into the chat or to a model.
 *
 * Everything drawn here is other people's words as much as the owner's, so it
 * is set with textContent only.
 *
 * @module find-my-stuff
 */

/** The words on screen. */
export const FIND_WORDS = Object.freeze({
  button: "Search my stuff",
  searching: "Searching…",
  none: "Nothing matched.",
  type_first: "Type what you are looking for first.",
  everything: "Everything",
});

/** The date filter: label and how many days back (0: any time). */
export const SINCE_CHOICES = Object.freeze([
  ["Any time", 0],
  ["Past week", 7],
  ["Past month", 31],
  ["Past year", 366],
]);

/** Why one result is here, in words. */
export function whyLine(item) {
  const words = Array.isArray(item.matched) && item.matched.length
    ? `matched “${item.matched.join(" ")}”` : "matched your words";
  if (item.why === "meaning") return "close in meaning";
  if (item.why === "both") return `${words} and close in meaning`;
  if (item.why === "name") return "matched the file name";
  return words;
}

/** "Old chats · 3 Mar 2026 · close in meaning". */
export function metaLine(item) {
  const parts = [item.label || item.type];
  if (item.when > 0) {
    parts.push(new Date(item.when * 1000).toLocaleDateString(undefined, {
      day: "numeric", month: "short", year: "numeric",
    }));
  }
  parts.push(whyLine(item));
  return parts.join(" · ");
}

/** What was left out, and how far the meaning search has got. */
export function noteLine(answer) {
  const out = [];
  const results = Array.isArray(answer.results) ? answer.results : [];
  if (answer.ok === false) return String(answer.why || "That could not be searched.");
  if (!results.length) out.push(FIND_WORDS.none);
  const meaning = answer.meaning || {};
  if (meaning.on && meaning.total > meaning.ready) {
    out.push(`Older chats are still being read for meaning (${meaning.ready} of ${meaning.total}).`);
  }
  for (const row of answer.types || []) {
    // "Turn on Deeper" is what the box beside the button already says.
    if (row.why_not && !/deeper search/i.test(row.why_not)) {
      out.push(`${row.label}: ${row.why_not}`);
    }
  }
  return out.join(" ");
}

/** The kinds that came back, in the order the PC lists them. */
export function kindsIn(answer) {
  const seen = new Set((answer.results || []).map((r) => r.type));
  return (answer.types || []).filter((row) => seen.has(row.id));
}

/** The second line of a result: its words, else where it is. */
export function detailLine(item) {
  return item.snippet || (item.open && item.open.path) || "";
}

/**
 * @param {object} deps
 * @param {(command: string, args: object) => Promise<any>} deps.invoke
 * @param {(place: "history"|"memory") => void} deps.openPlace
 * @param {(line: string) => void} deps.announce
 * @param {() => void} deps.resize re-measure the bar
 */
export function mountFindMyStuff(deps) {
  const $ = (id) => document.getElementById(id);
  const dom = {
    search: $("palette-search"), go: $("find-go"), deep: $("find-deep"),
    box: $("find-results"), kind: $("find-kind"), since: $("find-since"),
    note: $("find-note"), list: $("find-list"), local: $("palette-list"),
    empty: $("palette-empty"),
  };
  if (!dom.go || !dom.box || !dom.search) return null;
  let answer = null;
  let turn = 0;

  for (const [label, days] of SINCE_CHOICES) {
    const option = document.createElement("option");
    option.value = String(days);
    option.textContent = label;
    dom.since.append(option);
  }

  function reset() {
    turn += 1;
    answer = null;
    dom.box.hidden = true;
    dom.list.replaceChildren();
    dom.note.textContent = "";
    dom.go.disabled = false;
  }

  function row(item) {
    const li = document.createElement("li");
    li.className = "find-row";
    const open = item.open || {};
    const place = open.kind === "chat" ? "history" : open.kind === "fact" ? "memory" : "";
    const body = document.createElement(place ? "button" : "div");
    body.className = "find-row-body";
    if (place) {
      body.type = "button";
      body.addEventListener("click", () => deps.openPlace(place));
    }
    for (const [cls, text] of [
      ["palette-row-title", item.title],
      ["palette-row-about", detailLine(item)],
      ["find-row-meta", metaLine(item)],
    ]) {
      if (!text) continue;
      const line = document.createElement("span");
      line.className = cls;
      line.textContent = text;
      body.append(line);
    }
    li.append(body);
    return li;
  }

  function paintList() {
    const want = dom.kind.value;
    const shown = (answer?.results || []).filter((r) => !want || r.type === want);
    dom.list.replaceChildren(...shown.map(row));
    deps.resize();
  }

  function paint() {
    const kinds = kindsIn(answer);
    const keep = dom.kind.value;
    dom.kind.replaceChildren();
    for (const [value, label] of [["", FIND_WORDS.everything], ...kinds.map((k) => [k.id, k.label])]) {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = label;
      dom.kind.append(option);
    }
    dom.kind.value = kinds.some((k) => k.id === keep) ? keep : "";
    dom.note.textContent = noteLine(answer);
    paintList();
    const n = (answer.results || []).length;
    deps.announce(n ? `${n} of your things found` : FIND_WORDS.none);
  }

  async function run() {
    const query = dom.search.value.trim();
    dom.box.hidden = false;
    dom.local.hidden = true;
    dom.empty.hidden = true;
    if (!query) {
      dom.note.textContent = FIND_WORDS.type_first;
      deps.resize();
      return;
    }
    const mine = (turn += 1);
    const days = Number(dom.since.value) || 0;
    dom.go.disabled = true;
    dom.note.textContent = FIND_WORDS.searching;
    dom.list.replaceChildren();
    deps.resize();
    let got;
    try {
      got = await deps.invoke("unified_search", {
        query,
        deep: dom.deep.checked,
        since: days ? Math.floor(Date.now() / 1000) - days * 86400 : null,
      });
    } catch (error) {
      got = { ok: false, why: String(error?.message || error) };
    }
    if (mine !== turn) return; // closed, or searched again, while waiting
    dom.go.disabled = false;
    if (got && got.available === false) got = { ok: false, why: got.why };
    answer = got || { ok: false };
    paint();
  }

  dom.go.addEventListener("click", run);
  dom.kind.addEventListener("change", paintList);
  dom.since.addEventListener("change", run);
  dom.deep.addEventListener("change", () => { if (answer) run(); });
  // Typing again goes back to the finder's own list; these results are stale.
  dom.search.addEventListener("input", reset);
  dom.search.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && event.ctrlKey) {
      event.preventDefault();
      run();
    }
  });

  return { run, reset };
}
