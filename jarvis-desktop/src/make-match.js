/**
 * make-match.js - "Make your own": which way of building an idea asks for, what
 * is in the way, and the sentence for the chat box.
 *
 * The rule and every word come from backend/jarvis_make_your_own.py, through
 * the generated make-your-own.json (tools/gen_make_your_own.py).
 * tests/make-your-own.mjs holds these functions to the PC's own answers
 * (tests/fixtures/make-cases.json). No DOM, no IPC, no network.
 */

export function normalise(text) {
  return String(text ?? "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
}

/** The idea as one line, at most `max` characters. */
export function clean(idea, max) {
  return String(idea ?? "").split(/\s+/).filter(Boolean).join(" ").slice(0, max).trim();
}

const has = (hay, phrase) => ` ${hay} `.includes(` ${normalise(phrase)} `);

const starts = (hay, way) => way.starters.some((s) => {
  const lead = normalise(s);
  return hay === lead || hay.startsWith(`${lead} `);
});

export function wayFor(data, idea) {
  const hay = normalise(idea);
  const opened = data.ways.find((way) => starts(hay, way));
  if (opened) return opened;
  let best = data.other;
  let bestScore = 0;
  for (const way of data.ways) {
    let score = 0;
    for (const w of way.words) if (has(hay, w)) score += normalise(w).split(" ").length;
    if (way.names.some((w) => has(hay, w))) score += data.named;
    if (score > bestScore) {
      best = way;
      bestScore = score;
    }
  }
  return best;
}

export function blockedFor(data, idea) {
  const hay = normalise(idea);
  return data.blocked.filter((b) => b.words.some((w) => has(hay, w))).map((b) => b.why);
}

function stripLead(text, leads) {
  const ordered = [...leads].sort((a, b) => b.length - a.length);
  let out = text;
  for (;;) {
    const low = out.toLowerCase();
    const lead = ordered.find((l) => low === l || low.startsWith(`${l} `));
    if (!lead) return out;
    out = out.slice(lead.length).trim();
  }
}

export function boxFor(data, idea, way) {
  const said = clean(idea, data.max_idea);
  if (!said) return "";
  if (starts(normalise(said), way)) return said;
  if (!way.box.includes("{idea}")) return "";
  const rest = stripLead(stripLead(said, data.fillers), way.drop).replace(/[ .!?]+$/, "");
  return rest ? way.box.split("{idea}").join(rest) : "";
}

export function plan(data, idea) {
  const said = clean(idea, data.max_idea);
  const way = wayFor(data, said);
  return {
    way: way.id,
    title: way.title,
    how: way.how,
    needs: way.needs,
    blocked: blockedFor(data, said),
    example: way.example,
    box: boxFor(data, said, way),
  };
}

/**
 * Draws one plan into `into`, with textContent only (no markup from the idea).
 * Shared by the Make your own page and the walkthrough, so both say it alike.
 */
export function drawPlan(into, data, result) {
  into.replaceChildren();
  const add = (tag, text, cls) => {
    const el = document.createElement(tag);
    el.textContent = text;
    if (cls) el.className = cls;
    into.appendChild(el);
    return el;
  };
  add("h2", result.title);
  add("p", `${data.how_label}: ${result.how}`, "make-how");
  add("p", `${data.needs_label}: ${result.needs}`, "make-needs");
  for (const why of result.blocked) add("p", `${data.blocked_label}: ${why}`, "make-blocked");
  if (result.example && result.example !== result.box) {
    add("p", `${data.try_label}: “${result.example}”`, "make-try");
  }
}
