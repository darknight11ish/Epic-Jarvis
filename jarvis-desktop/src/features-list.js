/**
 * features-list.js - the rows of "Everything Atlas can do", shared by the page
 * of that name (features.js) and Brain -> Help (help-page.js), so the two can
 * never draw one feature two ways. No invoke(), and nothing but
 * features.json's own words.
 */

/**
 * The marker for a feature that belongs to the OTHER app, and only that one:
 * a feature of this app's own (or one both have) carries no marker at all.
 */
const OTHER_TAG = { phone: "on your phone" };

/** One field of an opened row: a label and the sentence from the file. */
function field(label, value) {
  const row = document.createElement("div");
  row.className = "feat-field";
  const name = document.createElement("span");
  name.className = "feat-label";
  // textContent everywhere: this is a data file, and the CSP-safe, escape-free
  // way to put its words on the page is to never parse them as markup.
  name.textContent = label;
  const text = document.createElement("p");
  text.className = "feat-value";
  text.textContent = value;
  row.appendChild(name);
  row.appendChild(text);
  return row;
}

/** One feature: a <details> row that extends to the four fields. */
export function featureRow(entry) {
  const item = document.createElement("details");
  item.className = "feat-item";
  item.dataset.id = entry.id;

  const summary = document.createElement("summary");
  summary.className = "feat-title";
  summary.textContent = entry.title;
  const tag = OTHER_TAG[entry.surface] || "";
  if (tag) {
    const chip = document.createElement("span");
    chip.className = "feat-tag";
    chip.textContent = tag;
    summary.appendChild(chip);
  }
  item.appendChild(summary);

  const opened = document.createElement("div");
  opened.className = "feat-opened";
  opened.appendChild(field("What it does", entry.what));
  opened.appendChild(field("How to reach it", entry.where));
  opened.appendChild(field("Asks first", entry.asks));
  // A feature with no real limit draws no line at all, rather than an empty
  // one that reads as a missing answer (the design note's empty `limit`).
  if (entry.limit) opened.appendChild(field("One limit", entry.limit));
  item.appendChild(opened);
  return item;
}

/** The groups, in the file's order, each with this surface's features first. */
export function grouped(entries) {
  const order = [];
  const buckets = new Map();
  for (const entry of entries) {
    if (!buckets.has(entry.group)) {
      buckets.set(entry.group, []);
      order.push(entry.group);
    }
    buckets.get(entry.group).push(entry);
  }
  for (const [name, rows] of buckets) {
    buckets.set(name, [
      ...rows.filter((e) => e.surface !== "phone"),
      ...rows.filter((e) => e.surface === "phone"),
    ]);
  }
  return order.map((name) => [name, buckets.get(name)]);
}

/** The features whose words hold every word of `query`; all of them for none. */
export function matching(entries, query) {
  const words = String(query || "").toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return entries;
  return entries.filter((e) => {
    const text = `${e.title} ${e.what} ${e.where} ${e.group}`.toLowerCase();
    return words.every((w) => text.includes(w));
  });
}
