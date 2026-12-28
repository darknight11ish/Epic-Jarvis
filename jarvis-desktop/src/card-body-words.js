/**
 * An approval card's details as words, never as code (the owner's pick of
 * 2026-12-27). The desktop's copy of the phone's `CardBodyWords`
 * (net/CardWords.kt) and of the HUD's `apprDetailWords`: a `{from, to, why}`
 * reads as one sentence, any other object as one "Label: value" line a field.
 *
 * One difference from the phone, on purpose: nothing is ever dropped. Nested
 * values are said too, and anything that cannot be said in words is left to
 * the caller to show as it came.
 */

const SENTENCE_KEYS = new Set(["from", "to", "why", "reason"]);

/** "first_name" -> "First name". */
export function fieldLabel(key) {
  const words = String(key || "").split(/[ _-]+/).filter(Boolean).join(" ");
  return words ? words.replace(/^./, (c) => c.toUpperCase()) : "";
}

function fieldWords(value) {
  if (value === null || value === undefined) return "";
  if (typeof value !== "object") return String(value).trim();
  if (Array.isArray(value)) return value.map(fieldWords).filter(Boolean).join(", ");
  return Object.entries(value)
    .map(([k, v]) => {
      const words = fieldWords(v);
      if (!words) return "";
      return fieldLabel(k) ? `${fieldLabel(k)}: ${words}` : words;
    })
    .filter(Boolean)
    .join("; ");
}

function objectWords(obj) {
  const fields = [];
  for (const [k, v] of Object.entries(obj)) {
    const words = fieldWords(v);
    if (words) fields.push([String(k).trim().toLowerCase(), words]);
  }
  if (!fields.length) return "";
  const oneSentence = fields.every(([k]) => SENTENCE_KEYS.has(k))
    && fields.some(([k]) => k === "from" || k === "to");
  if (oneSentence) {
    return fields.map(([k, v]) => (k === "why" || k === "reason") ? `(${v})` : `${k} ${v}`)
      .join(" ").replace(/^./, (c) => c.toUpperCase());
  }
  return fields.map(([k, v]) => (fieldLabel(k) ? `${fieldLabel(k)}: ${v}` : v)).join("\n");
}

function listWords(list) {
  return list.map((v) => {
    if (Array.isArray(v)) return listWords(v);
    if (v && typeof v === "object") return objectWords(v);
    return fieldWords(v);
  }).filter(Boolean).join("\n");
}

/**
 * `value` (an object, a list, or a string holding JSON) in plain words, or ""
 * when it is not that: ordinary text, or machine text that cannot be read. On
 * "" the caller shows what it already had, so nothing is ever hidden.
 */
export function detailWords(value) {
  let data = value;
  if (typeof value === "string") {
    const text = value.trim();
    const shaped = (text.startsWith("{") && text.endsWith("}"))
      || (text.startsWith("[") && text.endsWith("]"));
    if (!shaped) return "";
    try { data = JSON.parse(text); } catch { return ""; }
  }
  if (Array.isArray(data)) return listWords(data);
  if (data && typeof data === "object") return objectWords(data);
  return "";
}
