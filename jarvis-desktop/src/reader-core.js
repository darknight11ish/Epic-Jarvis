/**
 * The Reader's plain logic (reader.html): cutting text into sentences, the
 * place remembered for each text, and what a note or a question is made of.
 * No DOM and no Tauri, so tests/reader-core.mjs runs it in node.
 */

/** The longest text the Reader takes. Longer is refused in words, never cut. */
export const TEXT_MAX = 200000;
/** The longest piece the voice is asked for at once. */
export const PIECE_MAX = 280;
/** How many remembered places are kept. */
export const PLACES_KEPT = 20;

const SHORT_FORM = /\b(?:Mr|Mrs|Ms|Dr|St|Jr|Sr|vs|Capt|Prof|Mt|Lt|Col|Gen|Sgt|Rev|Fr|Gov)\.$/;

export function tooLong(text) {
  return text.length > TEXT_MAX
    ? `That is ${text.length.toLocaleString("en-US")} characters. The Reader takes up to ` +
      `${TEXT_MAX.toLocaleString("en-US")}; nothing was loaded. Split it and read it in parts.`
    : "";
}

/**
 * `[{from, to, text}]` for each sentence. The same rules as the PC's Story
 * desk (`jarvis_story_desk._pieces`): no cut inside "3.50" or "a.m.", after
 * "Mr." or "Capt.", or before a small letter. A line break always ends one.
 */
export function sentences(text, limit = PIECE_MAX) {
  const out = [];
  let lineStart = 0;
  for (const line of text.split("\n")) {
    const found = [];
    for (const m of line.matchAll(/[^.!?…]+(?:[.!?…]+["'”’)]*)?|[.!?…]+/g)) {
      let a = m.index;
      const b = a + m[0].length;
      const last = found[found.length - 1];
      if (last && b - last[0] <= limit) {
        const before = line.slice(last[0], last[1]);
        const next = line.slice(a, b);
        if (SHORT_FORM.test(before)
          || (line[a - 1] === "." && (!/\s/.test(line[a]) || /^\s*\p{Ll}/u.test(next)))
          || !/[\p{L}\p{N}]/u.test(next)) {
          last[1] = b;
          continue;
        }
      }
      while (b - a > limit) {
        const space = line.lastIndexOf(" ", a + limit);
        const cut = space > a + limit / 2 ? space : a + limit;
        found.push([a, cut]);
        a = cut;
      }
      found.push([a, b]);
    }
    for (let [a, b] of found) {
      while (a < b && /\s/.test(line[a])) a += 1;
      while (b > a && /\s/.test(line[b - 1])) b -= 1;
      const words = line.slice(a, b);
      if (/[\p{L}\p{N}]/u.test(words)) {
        out.push({ from: lineStart + a, to: lineStart + b, text: words });
      }
    }
    lineStart += line.length + 1;
  }
  return out;
}

/** A short key for a text: the words themselves are never stored. */
export function placeKey(text) {
  let h1 = 0x811c9dc5;
  let h2 = 0x01000193;
  for (let i = 0; i < text.length; i += 1) {
    const c = text.charCodeAt(i);
    h1 = Math.imul(h1 ^ c, 0x01000193) >>> 0;
    h2 = Math.imul(h2 ^ c, 0x85ebca6b) >>> 0;
  }
  return `${text.length.toString(36)}-${h1.toString(36)}-${h2.toString(36)}`;
}

/** The kept list `[[key, index]]`, newest first, with this place put at the top. */
export function rememberPlace(places, key, index) {
  const rest = (Array.isArray(places) ? places : []).filter((p) => p && p[0] !== key);
  if (!index) return rest.slice(0, PLACES_KEPT);
  return [[key, index], ...rest].slice(0, PLACES_KEPT);
}

export function placeFor(places, key, count) {
  const found = (Array.isArray(places) ? places : []).find((p) => p && p[0] === key);
  return found && found[1] > 0 && found[1] < count ? found[1] : 0;
}

/** The sentence with a few around it, for "Ask about this". */
export function passageAround(pieces, index, around = 3) {
  return pieces.slice(Math.max(0, index - around), index + around + 1)
    .map((p, i) => (i + Math.max(0, index - around) === index ? `>> ${p.text} <<` : p.text))
    .join("\n");
}

/** A note: the quoted sentence, then the owner's own words if any. */
export function noteText(sentence, words) {
  const quote = `“${sentence}”`;
  const own = String(words || "").trim();
  return own ? `${quote}\n\n${own}` : quote;
}
