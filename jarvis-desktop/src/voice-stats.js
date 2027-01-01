/**
 * "How Atlas is doing": the voice and Live timing page (2026-12-31; backend
 * jarvis_speed.stats, GET /api/voice-stats). Numbers only - the PC works out
 * the totals, and this draws them. The words for a person are made here.
 */

export const MISSING =
  "Your PC's Atlas cannot show this yet - run apply-patches.ps1 on the PC.";

export const DELETE_ASK =
  "Delete the whole timing history on your PC? It also empties the speed lines " +
  "and token counts Atlas works out from it. This cannot be undone.";

export const TURN_ON = "Turn on usage history";
export const TURN_OFF = "Turn off usage history";

/** The opt-in block: the PC's own words for what is kept, and the switch. */
function recordingBlock(host, recording, { el, button, onRecording }) {
  if (!recording || typeof recording.on !== "boolean") return;
  const state = recording.waiting
    ? "Waiting for your approval. Nothing is recorded until you approve the card."
    : recording.on
      ? "Usage history is on."
      : "Usage history is off. Nothing is recorded.";
  host.append(el("p", "model-speed", state), el("p", "model-speed", recording.explain || ""));
  if (recording.waiting) return;
  const row = el("div", "row-actions");
  row.append(
    button(recording.on ? TURN_OFF : TURN_ON, async () => {
      await onRecording(!recording.on);
    }, { live: !recording.on }),
  );
  host.append(row);
}

const num = (v) => (typeof v === "number" && Number.isFinite(v) ? v : null);

/** "1.2 s", or a dash when there is nothing to show. */
export function seconds(ms) {
  const v = num(ms);
  return v === null ? "–" : `${(v / 1000).toFixed(1)} s`;
}

/** "Wed 29" from "2026-12-29". */
export function dayLabel(date) {
  const [y, m, d] = String(date).split("-").map(Number);
  if (!y || !m || !d) return String(date);
  const day = new Date(Date.UTC(y, m - 1, d, 12));
  return `${["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][day.getUTCDay()]} ${d}`;
}

/** The figures at the top: label, this week, the week before. */
export function headline(view) {
  const now = (view && view.this) || {};
  const was = (view && view.before) || {};
  const count = (v) => (num(v) === null ? "0" : String(v));
  return [
    ["Questions answered", count(now.answers), count(was.answers)],
    ["Asked by voice", count(now.spoken), count(was.spoken)],
    ["Typed", count(now.typed), count(was.typed)],
    ["In Atlas Live", count(now.live), count(was.live)],
    ["Wait for the first sound", seconds(now.total_first_sound_ms ?? now.first_sound_ms),
      seconds(was.total_first_sound_ms ?? was.first_sound_ms)],
    ["Wait for the first word (no tools)", seconds(now.first_word_ms), seconds(was.first_word_ms)],
    ["Whole answer (no tools)", seconds(now.answer_ms), seconds(was.answer_ms)],
    ["Speech that became no question", count(now.missed), count(was.missed)],
  ];
}

/**
 * The page. `el(tag, className, text)` and `button(label, onClick, opts)` are
 * the Brain window's own, so the buttons grey out on a stale link like every
 * other. `onDelete` runs after the owner says yes.
 */
export function renderStats(
  host,
  view,
  { el, button, onDelete, onRecording = async () => {}, ask = (q) => window.confirm(q) },
) {
  host.replaceChildren();
  recordingBlock(host, view && view.recording, { el, button, onRecording });
  if (!view || view.available !== true) {
    host.append(el("p", "empty", (view && view.why) || MISSING));
    return;
  }
  host.append(el("p", "model-speed", view.sentence || ""));

  const table = el("table", "stats-table");
  const head = el("tr");
  for (const words of ["", "Last 7 days", "7 days before"]) head.append(el("th", "", words));
  table.append(head);
  for (const [label, now, was] of headline(view)) {
    const row = el("tr");
    row.append(el("th", "", label), el("td", "", now), el("td", "", was));
    table.append(row);
  }
  host.append(table);

  const days = Array.isArray(view.by_day) ? view.by_day : [];
  const most = Math.max(1, ...days.map((d) => num(d.answers) || 0));
  const bars = el("div", "stats-days");
  for (const d of days) {
    const col = el("div", "stats-day");
    const bar = el("div", "stats-bar");
    bar.style.height = `${Math.round(((num(d.answers) || 0) / most) * 60)}px`;
    col.append(
      el("span", "stats-count", String(num(d.answers) || 0)),
      bar,
      el("span", "stats-date", d.today ? "Today so far" : dayLabel(d.date)),
    );
    bars.append(col);
  }
  host.append(el("h4", "", "Answers a day"), bars);

  const list = (title, rows) => {
    if (!rows.length) return;
    const ul = el("ul", "stats-list");
    for (const words of rows) ul.append(el("li", "", words));
    host.append(el("h4", "", title), ul);
  };
  const steps = (rows) =>
    (Array.isArray(rows) ? rows : []).map(
      (s) => `${s.label}: ${seconds(s.median_ms)} (middle of ${s.turns})`,
    );
  list("Where a spoken question's time goes, on this PC", steps(view.stages));
  const phone = view.phone || {};
  if (num(phone.turns)) {
    list("As the phone saw it, in Atlas Live", [
      `From you finishing to the first sound: ${seconds(phone.first_sound_ms)} (middle of ${phone.turns})`,
      ...steps(phone.stages),
    ]);
  }
  list(
    "Speech that became no question, last 7 days",
    (Array.isArray(view.missed) ? view.missed : []).map((m) => `${m.label}: ${m.count}`),
  );

  host.append(
    el("p", "model-speed",
      view.records_start ? `Records start on ${view.records_start}.` : "Nothing is recorded yet."),
    el("p", "model-speed", view.note || ""),
  );
  const row = el("div", "row-actions");
  row.append(
    button("Delete the timing history", async () => {
      if (ask(DELETE_ASK)) await onDelete();
    }, { danger: true, live: true }),
  );
  host.append(row);
}
